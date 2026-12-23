"""Zar's voice.

Main voice: Piper, a neural voice that runs offline on this laptop (~0.3 s per
sentence). Optional: Microsoft's online voices (edge-tts) - nicer but slow on a
weak connection. Last resort: the built-in Windows voice.
"""
from __future__ import annotations

import asyncio
import re
import threading

import numpy as np
import sounddevice as sd

from .config import DATA, SETTINGS

PIPER_DIR = DATA / "models" / "piper"


def _clean(text: str) -> str:
    # Remove markdown and symbols that sound silly when read aloud
    text = re.sub(r"[*_`#>]+", "", text)
    text = re.sub(r"https?://\S+", "the link", text)
    return text.replace("—", ", ").replace("–", ", ").strip()


class Speaker:
    def __init__(self):
        self.stop_event = threading.Event()
        self.speaking = threading.Event()
        self._lock = threading.Lock()
        self.piper = None
        if SETTINGS["tts_engine"] == "piper":
            try:
                from piper_tts import PiperVoice, SynthesisConfig
                self.piper = PiperVoice.load(str(PIPER_DIR / f"{SETTINGS['piper_voice']}.onnx"))
                self.piper_cfg = SynthesisConfig(length_scale=SETTINGS["piper_speed"])
                list(self.piper.synthesize("Ready.", self.piper_cfg))  # warm-up: first call is slow
            except Exception:
                self.piper = None

    def stop(self):
        self.stop_event.set()
        sd.stop()

    def _play(self, samples: np.ndarray, rate: int):
        sd.play(samples, rate)
        duration = len(samples) / rate
        waited = 0.0
        # Wait in small steps so the stop hotkey works instantly
        while waited < duration + 0.15 and not self.stop_event.is_set():
            sd.sleep(50)
            waited += 0.05
        sd.stop()

    # Engines -------------------------------------------------------------------
    def _piper(self, text: str):
        # Piper makes one chunk per sentence: start speaking the first one right away
        for chunk in self.piper.synthesize(text, self.piper_cfg):
            if self.stop_event.is_set():
                return
            self._play(chunk.audio_int16_array, chunk.sample_rate)

    async def _edge_bytes(self, text: str) -> bytes:
        import edge_tts
        com = edge_tts.Communicate(text, SETTINGS["tts_voice"], rate=SETTINGS["tts_rate"])
        out = bytearray()
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                out.extend(chunk["data"])
        return bytes(out)

    def _edge(self, text: str):
        import miniaudio
        mp3 = asyncio.run(asyncio.wait_for(self._edge_bytes(text), timeout=8))
        decoded = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16,
                                   nchannels=1, sample_rate=24000)
        self._play(np.frombuffer(decoded.samples, dtype=np.int16), 24000)

    def _windows(self, text: str):
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", 185)
        engine.say(text)
        engine.runAndWait()

    def say(self, text: str):
        text = _clean(text)
        if not text:
            return
        with self._lock:
            self.stop_event.clear()
            self.speaking.set()
            try:
                engines = [self._piper] if self.piper else []
                engines += [self._edge, self._windows]
                for engine in engines:
                    try:
                        engine(text)
                        return
                    except Exception:
                        if self.stop_event.is_set():
                            return
            finally:
                self.speaking.clear()

    def beep(self, kind: str = "listen"):
        """Short sounds so you know Zar heard you, without words."""
        freq, dur = {"listen": (880, 0.08), "ok": (660, 0.06), "deny": (220, 0.12)}[kind]
        t = np.linspace(0, dur, int(24000 * dur), False)
        tone = (0.2 * np.sin(2 * np.pi * freq * t) * np.hanning(len(t))).astype(np.float32)
        sd.play(tone, 24000)
        sd.wait()
