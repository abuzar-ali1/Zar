"""Speech to text with faster-whisper, running on the CPU."""
from __future__ import annotations

import numpy as np

from .config import DATA, SETTINGS


class Transcriber:
    def __init__(self, model_name: str | None = None):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(
            model_name or SETTINGS["whisper_model"],
            device="cpu",
            compute_type="int8",
            cpu_threads=4,
            download_root=str(DATA / "models" / "whisper"),
        )
        # A short hint makes Whisper spell the wake word and common words right
        self.prompt = ("Zar, open Chrome. Zar, ask ChatGPT. Zar, ask Claude. Zar, play it on YouTube. "
                       "Zar, open WhatsApp. Yes. No. Sir.")

    def transcribe(self, audio: np.ndarray) -> str:
        segments, _ = self.model.transcribe(
            audio,
            language=SETTINGS["language"],
            beam_size=1,
            vad_filter=False,
            condition_on_previous_text=False,
            initial_prompt=self.prompt,
            without_timestamps=True,
        )
        return " ".join(s.text.strip() for s in segments).strip()
