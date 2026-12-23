"""Instant commands that skip the AI: faster (under a second) and always the same.

Anything not matched here goes to the brain.
"""
from __future__ import annotations

import datetime as dt
import random
import re

from .actions import ACTIONS

OK = ["Done, sir.", "Right away, sir.", "Consider it done, sir.", "On it, sir.", "As you wish, sir."]


def _run(ctx, action_name, **args):
    return ACTIONS[action_name].func(ctx, **args)


def _open(ctx, m):
    app = re.sub(r"^(the|my|a)\s+", "", m.group("app").strip())
    _run(ctx, "open_app", name=app)
    return random.choice([f"Opening {app}, sir.", f"{app.title()} coming right up, sir.",
                          f"Here's {app}, sir."])


def _profile(ctx, m):
    """'open my Abuzar Ali profile' -> straight into that Chrome profile, if only one matches."""
    from .actions.pcinfo import find_profiles
    who = re.sub(r"^(the|my)\s+", "", m.group("p").strip())
    who = re.sub(r"\b(google )?chrome\b", "", who).strip()
    matches = find_profiles(who)
    if len(matches) != 1:
        return None  # none or several: let the brain ask which one
    _run(ctx, "open_chrome_profile", profile=matches[0]["folder"], url="")
    return f"Opening Chrome as {matches[0]['name']}, sir."


def _time(ctx, m):
    now = dt.datetime.now()
    line = f"It's {now:%I:%M %p}, sir.".replace(" 0", " ")
    if now.hour >= 23 or now.hour < 4:
        line += random.choice([" Shouldn't you be asleep?", " Burning the midnight oil, I see."])
    return line


def _date(ctx, m):
    return f"Today is {dt.datetime.now():%A, %d %B}, sir."


def _volume(ctx, m):
    word = m.group(1)
    if word in ("up", "louder"):
        _run(ctx, "change_volume", direction="up", percent=10)
        return random.choice(["Louder it is, sir.", "Turning it up, sir."])
    _run(ctx, "change_volume", direction="down", percent=10)
    return random.choice(["Quieter, sir.", "Turning it down, sir."])


def _set_volume(ctx, m):
    _run(ctx, "set_volume", level=int(m.group(1)))
    return f"Volume at {m.group(1)}, sir."


def _mute(ctx, m):
    _run(ctx, "mute", state="unmute" if m.group(1) == "unmute" else "mute")
    return random.choice(OK)


def _media(ctx, m):
    word = m.group(1)
    cmd = {"pause": "play_pause", "play": "play_pause", "resume": "play_pause",
           "next": "next", "skip": "next", "previous": "previous"}[word]
    _run(ctx, "media", command=cmd)
    return random.choice(OK)


def _screenshot(ctx, m):
    _run(ctx, "take_screenshot")
    return "Screenshot saved in Pictures, Zar folder, sir."


def _lock(ctx, m):
    _run(ctx, "power", command="lock")
    return "Locking up, sir. I'll guard the place."


def _thanks(ctx, m):
    return random.choice(["Always a pleasure, sir.", "Anytime, sir.",
                          "You're welcome, sir. I accept payment in compliments."])


RULES = [
    (r"^(?:please )?(?:open|switch to|go to|use) (?:the |my )?(?:google )?(?:chrome )?(?P<p>[\w .@-]{2,40}?) (?:chrome )?profile(?: (?:in|on|of) (?:google )?chrome)?(?: please)?$", _profile),
    (r"^(?:please )?(?:open|launch|start) (?P<app>[\w .+-]{2,30}?)(?: please)?$", _open),
    (r"^(?:what(?:'s| is) the )?time(?: is it)?(?: now)?$|^what time is it(?: now)?$", _time),
    (r"^(?:what(?:'s| is) )?(?:the )?(?:date|day)(?: today)?$|^what(?:'s| is) today(?:'s date)?$", _date),
    (r"^(?:turn )?(?:the )?volume (up|down)$|^(louder|quieter)$", _volume),
    (r"^(?:set )?(?:the )?volume (?:to )?(\d{1,3})(?: percent)?$", _set_volume),
    (r"^(mute|unmute)(?: the)?(?: sound| volume| pc)?$", _mute),
    (r"^(pause|play|resume|next|skip|previous)(?: the)?(?: song| music| track| video)?$", _media),
    (r"^(?:take a )?screenshot$", _screenshot),
    (r"^lock(?: the)?(?: pc| computer| screen| laptop)?$", _lock),
    (r"^(?:thanks|thank you)(?: zar)?$", _thanks),
]
COMPILED = [(re.compile(p), f) for p, f in RULES]


def normalize(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"[^\w\s'%+.-]", "", t)
    t = t.strip(" .")
    t = re.sub(r"\s+", " ", t)
    return t.replace(" percent", "").replace("%", "")


def try_fast(ctx, text: str) -> str | None:
    t = normalize(text)
    for rx, fn in COMPILED:
        m = rx.match(t)
        if m:
            # Don't fast-path "open X and do Y": let the brain handle multi-step requests
            if fn is _open and re.search(r"\b(and|then|search|play|with)\b", m.group("app")):
                return None
            return fn(ctx, m)
    return None
