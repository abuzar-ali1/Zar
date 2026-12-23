"""Voice check: does this audio sound like the owner?

Uses SpeechBrain's ECAPA speaker model to turn a voice into a 192-number
"voiceprint", then compares it with the owner's saved voiceprints.
Everything stays on this laptop.
"""
from __future__ import annotations

import numpy as np
import torch

from .config import DATA, SETTINGS

VOICEPRINT_FILE = DATA / "voiceprint.npz"
MODEL_DIR = DATA / "models" / "spkrec-ecapa"


class SpeakerCheck:
    def __init__(self):
        from speechbrain.inference.speaker import EncoderClassifier
        try:
            from speechbrain.utils.fetching import LocalStrategy
            extra = {"local_strategy": LocalStrategy.COPY}  # Windows: no symlinks needed
        except ImportError:
            extra = {}
        self.model = EncoderClassifier.from_hparams(
            source="speechbrain/spkrec-ecapa-voxceleb",
            savedir=str(MODEL_DIR),
            run_opts={"device": "cpu"},
            **extra,
        )
        self.samples: np.ndarray | None = None
        self.centroid: np.ndarray | None = None
        self.load()

    # Voiceprints ---------------------------------------------------------
    def embed(self, audio: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            emb = self.model.encode_batch(torch.from_numpy(audio).float().unsqueeze(0))
        v = emb.squeeze().cpu().numpy()
        return v / (np.linalg.norm(v) + 1e-9)

    def load(self):
        if VOICEPRINT_FILE.exists():
            data = np.load(VOICEPRINT_FILE)
            self.samples = data["samples"]
            c = self.samples.mean(axis=0)
            self.centroid = c / np.linalg.norm(c)

    def save(self, embeddings: list[np.ndarray]):
        np.savez(VOICEPRINT_FILE, samples=np.stack(embeddings))
        self.load()

    @property
    def enrolled(self) -> bool:
        return self.centroid is not None

    # Checking ------------------------------------------------------------
    def score(self, audio: np.ndarray) -> float:
        """Similarity to the owner: about 0.6-0.9 for you, under 0.3 for most other people."""
        if not self.enrolled:
            return 1.0
        v = self.embed(audio)
        to_centroid = float(v @ self.centroid)
        # Best match against individual samples helps with different moods / rooms
        best_single = float(np.max(self.samples @ v))
        return max(to_centroid, 0.5 * (to_centroid + best_single))

    def is_owner(self, audio: np.ndarray) -> tuple[bool, float]:
        if not SETTINGS["speaker_check"] or not self.enrolled:
            return True, 1.0
        s = self.score(audio)
        threshold = SETTINGS["speaker_threshold"]
        # Utterances arrive with ~0.9 s of silence around them. Very short speech (one or two
        # words) gives a less certain voiceprint, so the bar is a little lower for it.
        if len(audio) / 16000 - 0.9 < 1.2:
            threshold -= 0.08
        return s >= threshold, s
