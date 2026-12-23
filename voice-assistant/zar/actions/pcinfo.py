"""Zar's knowledge of this PC: Chrome profiles, installed apps, drives, websites,
plus a memory of things you tell Zar to remember."""
from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from ..config import DATA
from .registry import action

CHROME_EXE = next((p for p in (
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / r"Google\Chrome\Application\chrome.exe",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / r"Google\Chrome\Application\chrome.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / r"Google\Chrome\Application\chrome.exe",
) if p.exists()), None)
CHROME_STATE = Path(os.environ.get("LOCALAPPDATA", "")) / r"Google\Chrome\User Data\Local State"

WEBSITES = {
    "chatgpt": "https://chatgpt.com/", "chat gpt": "https://chatgpt.com/", "claude": "https://claude.ai/new",
    "gemini": "https://gemini.google.com/", "youtube": "https://www.youtube.com/", "gmail": "https://mail.google.com/",
    "google": "https://www.google.com/", "google drive": "https://drive.google.com/", "drive": "https://drive.google.com/",
    "facebook": "https://www.facebook.com/", "instagram": "https://www.instagram.com/",
    "linkedin": "https://www.linkedin.com/", "twitter": "https://x.com/", "x": "https://x.com/",
    "whatsapp web": "https://web.whatsapp.com/", "google docs": "https://docs.google.com/",
    "google sheets": "https://sheets.google.com/", "canva": "https://www.canva.com/",
    "github": "https://github.com/", "netflix": "https://www.netflix.com/",
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


# Chrome profiles -------------------------------------------------------------
def chrome_profiles() -> list[dict]:
    try:
        state = json.loads(CHROME_STATE.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for folder, info in state.get("profile", {}).get("info_cache", {}).items():
        out.append({"folder": folder, "name": info.get("name", ""), "account": info.get("gaia_name", ""),
                    "email": info.get("user_name", ""), "active": info.get("active_time", 0)})
    return out


def _sound(s: str) -> str:
    """Rough 'sounds like' form, so speech-to-text spellings still match ('abuserily' ~ 'abuzarali')."""
    s = _norm(s).replace("z", "s").replace("y", "i").replace("ee", "i").replace("ph", "f")
    s = re.sub(r"(.)\1+", r"\1", s)             # double letters
    return s[0] + re.sub(r"[aeiou]", "", s[1:]) if s else s  # keep the first letter, drop other vowels


def _newest_per_name(found: list[dict]) -> list[dict]:
    """Two profiles with the very same name: keep the one used most recently."""
    best: dict[str, dict] = {}
    for p in found:
        k = _norm(p["name"])
        if k not in best or p["active"] > best[k]["active"]:
            best[k] = p
    return list(best.values())


def find_profiles(query: str) -> list[dict]:
    """Profiles whose name, account name, email or folder matches what was said (fuzzy)."""
    q = _norm(query)
    profiles = chrome_profiles()
    if not q:
        return []
    by_folder = [p for p in profiles if q == _norm(p["folder"])]
    if by_folder:
        return by_folder
    by_name = [p for p in profiles if q == _norm(p["name"])]  # the profile's own name wins
    if by_name:
        return _newest_per_name(by_name)
    exact = [p for p in profiles if q in {_norm(p["account"]), _norm(p["email"].split("@")[0])}]
    if exact:
        return _newest_per_name(exact)

    def score(p):
        fields = [x for x in (p["name"], p["account"], p["email"].split("@")[0]) if x]
        return max(max(difflib.SequenceMatcher(None, q, _norm(x)).ratio(),
                       difflib.SequenceMatcher(None, _sound(q), _sound(x)).ratio()) for x in fields)
    scored = sorted(((score(p), p) for p in profiles), key=lambda t: -t[0])
    best = scored[0][0] if scored else 0
    found = _newest_per_name([p for s, p in scored if s >= 0.6 and s >= best - 0.05])
    if len(found) > 1:
        # Prefer the profile whose own name (not just the Google account behind it) sounds closest
        def name_score(p):
            return max(difflib.SequenceMatcher(None, q, _norm(p["name"])).ratio(),
                       difflib.SequenceMatcher(None, _sound(q), _sound(p["name"])).ratio())
        top = max(name_score(p) for p in found)
        found = [p for p in found if name_score(p) >= top - 0.05]
    return found


def _describe(p: dict) -> str:
    return f"{p['name']} ({p['email'] or p['account']}, folder '{p['folder']}')"


@action("Open Google Chrome in a specific Chrome profile (person/account), optionally at a website. "
        "Use this whenever he names a Chrome profile, e.g. 'open my Abuzar Ali profile', 'open Work profile'. "
        "If more than one profile matches, ask him which one (say the emails) and call again with the folder name.",
        docs={"profile": "Profile name, account name, email or folder as he said it (e.g. 'Abuzar Ali', 'Work', 'Profile 7')",
              "url": "Website to open in that profile, or empty for a new tab"})
def open_chrome_profile(ctx, profile: str, url: str) -> str:
    if CHROME_EXE is None:
        return "Google Chrome isn't installed."
    matches = find_profiles(profile)
    if not matches:
        return "No Chrome profile matches. Profiles: " + "; ".join(_describe(p) for p in chrome_profiles())
    if len(matches) > 1:
        return ("Several profiles match - ask him which one: " + "; ".join(_describe(p) for p in matches))
    p = matches[0]
    if url and not url.startswith(("http://", "https://")):
        url = WEBSITES.get(url.lower().strip(), "https://" + url)
    args = [str(CHROME_EXE), f"--profile-directory={p['folder']}"] + ([url] if url else [])
    subprocess.Popen(args)
    return f"Opened Chrome as {p['name']}" + (f" at {url}" if url else "") + "."


# Whole-PC overview -----------------------------------------------------------
def installed_apps() -> list[str]:
    from .system import _start_menu_shortcuts
    skip = ("uninstall", "readme", "help", "documentation", "website", "release notes", "license")
    return sorted({n for n in _start_menu_shortcuts() if not any(s in n for s in skip)})


@action("Get an overview of this PC: installed apps, Chrome profiles, drives and free space, main folders. "
        "Use it when you're unsure what exists on the PC before acting.",
        enums={"topic": ["everything", "apps", "chrome_profiles", "drives"]})
def pc_overview(ctx, topic: str) -> str:
    parts = []
    if topic in ("everything", "chrome_profiles"):
        parts.append("Chrome profiles: " + "; ".join(_describe(p) for p in chrome_profiles()))
    if topic in ("everything", "drives"):
        drives = []
        for letter in "CDEFGH":
            root = f"{letter}:\\"
            if os.path.exists(root):
                u = shutil.disk_usage(root)
                drives.append(f"{letter}: {u.free // 2**30} GB free of {u.total // 2**30} GB")
        parts.append("Drives: " + ", ".join(drives))
        parts.append("Folders: Desktop, Documents, Downloads, Pictures, Music, Videos in " + str(Path.home()))
    if topic in ("everything", "apps"):
        parts.append("Installed apps: " + ", ".join(installed_apps())[:4000])
    return "\n".join(parts)


# Memory ------------------------------------------------------------------------
MEMORY_FILE = DATA / "memory.json"


def memories() -> list[str]:
    try:
        return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


@action("Remember a fact he tells you for the future (e.g. his CRM/CMS link, which Chrome profile is his main one, "
        "names, preferences). Save it in his words, short and clear. Never save passwords or card numbers.")
def remember(ctx, fact: str) -> str:
    if re.search(r"pass ?word|pin\b|otp|cvv|card number", fact, re.I):
        return "Refused: never store passwords, PINs, codes or card numbers. Tell him so."
    items = memories()
    items.append(fact.strip())
    MEMORY_FILE.write_text(json.dumps(items, indent=1, ensure_ascii=False), encoding="utf-8")
    return "Remembered."


@action("Forget a remembered fact (matching words are enough).")
def forget(ctx, fact: str) -> str:
    items = memories()
    keep = [m for m in items if _norm(fact) not in _norm(m)]
    MEMORY_FILE.write_text(json.dumps(keep, indent=1, ensure_ascii=False), encoding="utf-8")
    return f"Forgot {len(items) - len(keep)} item(s)."
