"""Settings for Zar. Edit settings.json to change behaviour; secrets go in .env."""
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

load_dotenv(ROOT / ".env")

# Keep every downloaded AI model on the same drive as Zar (not on C:)
os.environ.setdefault("HF_HOME", str(DATA / "models" / "hf"))
os.environ.setdefault("TORCH_HOME", str(DATA / "models" / "torch"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
# Speech models already downloaded: start without checking the internet for updates (faster, works offline)
if (DATA / "models" / "whisper" / "models--Systran--faster-whisper-base").exists():
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

DEFAULTS = {
    # Brain: tried in this order. Brains without a key in .env are skipped.
    "brains": [
        "gemini:gemini-3.1-flash-lite",   # free, fastest (about 1 second)
        "gemini:gemini-3.5-flash-lite",   # free, its own daily limit (about 3-4 seconds)
        "groq:openai/gpt-oss-120b",       # free backup (can't see the screen)
        "claude:claude-haiku-5-5",        # paid, only used if ANTHROPIC_API_KEY is set
    ],
    "free_reasoning_effort": "minimal",  # Gemini/Groq thinking: minimal (fastest), low, medium, high
    "effort": "low",                 # Claude thinking effort: low = fastest
    "max_tokens": 4096,
    "history_idle_reset_seconds": 300,  # forget the conversation after 5 quiet minutes
    "history_max_messages": 40,

    # Wake word and listening
    "wake_words": ["zar", "zaar", "zarr", "czar", "tsar", "sar", "sir", "zara", "zah", "jar", "saar", "zor"],
    "wake_word_required": False,     # False = Zar listens to everything YOU say (no need to say "Zar")
    "follow_up_seconds": 8,          # after Zar speaks, you can reply without saying "Zar"
    "vad_threshold": 0.5,
    "silence_end_ms": 550,           # how long a pause ends a sentence (lower = faster, may cut you off)
    "max_utterance_seconds": 15,
    "mic_device": None,              # None = Windows default microphone

    # Voice check (only your voice)
    "speaker_check": True,
    "speaker_threshold": 0.45,       # set by `zar enroll`; higher = stricter

    # Speech to text
    "whisper_model": "base",         # "base" ~1.1 s, "small" ~3.7 s but more accurate
    "language": "en",

    # Voice replies
    "tts_engine": "piper",           # "piper" = fast offline voice, "edge" = online voice
    "piper_voice": "en_GB-alan-medium",
    "piper_speed": 0.92,             # lower = faster speech
    "tts_voice": "en-GB-RyanNeural", # used by "edge"
    "tts_rate": "+8%",

    # Controls
    "hotkey_toggle": "ctrl+alt+z",
    "hotkey_stop": "ctrl+alt+x",
    "control_port": 47800,

    # Browser for Chrome, ChatGPT, Claude and websites
    "browser_channel": "chrome",     # "chrome" or "msedge"
}

SETTINGS_FILE = ROOT / "settings.json"


def load_settings() -> dict:
    settings = dict(DEFAULTS)
    if SETTINGS_FILE.exists():
        settings.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    return settings


def save_settings(changes: dict) -> None:
    current = {}
    if SETTINGS_FILE.exists():
        current = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    current.update(changes)
    SETTINGS_FILE.write_text(json.dumps(current, indent=2), encoding="utf-8")


SETTINGS = load_settings()


def has_api_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
