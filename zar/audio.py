"""Microphone capture plus the noise filter (Silero VAD).

Only stretches of human speech come out of here; fans, music beats, typing and
silence are dropped before anything else runs.
"""
from __future__ import annotations

import collections
import queue
import threading
import time

import numpy as np
import sounddevice as sd
import torch
from silero_vad import load_silero_vad

from .config import SETTINGS

SAMPLE_RATE = 16000
CHUNK = 512  # 32 ms, the size Silero expects at 16 kHz

torch.set_num_threads(2)


class SpeechListener:
    """Reads the microphone and puts finished utterances (float32 arrays) on a queue."""

    def __init__(self, out_queue: "queue.Queue[np.ndarray]"):
        self.out = out_queue
        self.vad = load_silero_vad(onnx=True)
        self.enabled = threading.Event()      # listening switched on
        self.paused = threading.Event()       # temporarily deaf (while Zar talks)
        self._raw: "queue.Queue[np.ndarray]" = queue.Queue()
        self._stream = None
        self._thread = None
        self._stop = threading.Event()

    # Microphone ---------------------------------------------------------
    def _callback(self, indata, frames, time_info, status):
        if self.enabled.is_set() and not self.paused.is_set():
            self._raw.put(indata[:, 0].copy())

    def start(self):
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32",
            blocksize=CHUNK, device=SETTINGS["mic_device"], callback=self._callback,
        )
        self._stream.start()
        self._thread = threading.Thread(target=self._run, name="vad", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._stream:
            self._stream.stop()
            self._stream.close()

    def flush(self):
        """Throw away audio captured so far (used right after Zar stops speaking)."""
        while not self._raw.empty():
            try:
                self._raw.get_nowait()
            except queue.Empty:
                break
        self.vad.reset_states()

    # Segmenting ---------------------------------------------------------
    def _run(self):
        threshold = SETTINGS["vad_threshold"]
        silence_chunks_to_end = int(SETTINGS["silence_end_ms"] / 32)
        max_chunks = int(SETTINGS["max_utterance_seconds"] * SAMPLE_RATE / CHUNK)
        preroll = collections.deque(maxlen=10)  # ~320 ms before speech starts
        speech: list[np.ndarray] = []
        silent = 0
        speaking = False

        while not self._stop.is_set():
            try:
                chunk = self._raw.get(timeout=0.2)
            except queue.Empty:
                continue
            if len(chunk) != CHUNK:
                continue
            prob = float(self.vad(torch.from_numpy(chunk), SAMPLE_RATE))

            if not speaking:
                preroll.append(chunk)
                if prob >= threshold:
                    speaking = True
                    speech = list(preroll)
                    silent = 0
                continue

            speech.append(chunk)
            silent = silent + 1 if prob < threshold - 0.15 else 0
            if silent >= silence_chunks_to_end or len(speech) >= max_chunks:
                audio = np.concatenate(speech)
                speaking = False
                preroll.clear()
                speech = []
                self.vad.reset_states()
                # Ignore clicks and coughs shorter than ~0.4 s of real speech
                if len(audio) >= int(0.4 * SAMPLE_RATE) + silence_chunks_to_end * CHUNK:
                    self.out.put(audio)


def record_seconds(seconds: float) -> np.ndarray:
    """Plain blocking recording, used by voice enrollment."""
    audio = sd.rec(int(seconds * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1,
                   dtype="float32", device=SETTINGS["mic_device"])
    sd.wait()
    return audio[:, 0]


def trim_silence(audio: np.ndarray, vad=None) -> np.ndarray:
    """Keep only the speech part of a recording."""
    vad = vad or load_silero_vad(onnx=True)
    keep = []
    for i in range(0, len(audio) - CHUNK, CHUNK):
        c = audio[i:i + CHUNK]
        if float(vad(torch.from_numpy(c), SAMPLE_RATE)) >= 0.5:
            keep.append(c)
    vad.reset_states()
    return np.concatenate(keep) if keep else np.zeros(0, dtype=np.float32)
