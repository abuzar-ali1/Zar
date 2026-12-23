"""Quick checks that need no microphone, no internet and no API key.

Run:  ..\\.venv\\Scripts\\python.exe -m tests.test_basic
"""
from __future__ import annotations

import json
import re
import sys

from zar.actions import ACTIONS
from zar import fastpath
from zar.config import SETTINGS

failures = 0


def check(name, cond, detail=""):
    global failures
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        failures += 1


# 1. Every action has a valid strict schema --------------------------------------
for a in ACTIONS.values():
    d = a.tool_definition()
    s = d["input_schema"]
    ok = (s["type"] == "object" and s["additionalProperties"] is False
          and set(s["required"]) == set(s["properties"]) and len(d["description"]) > 10)
    check(f"schema {a.name}", ok, json.dumps(s))
check("action count >= 30", len(ACTIONS) >= 30, str(len(ACTIONS)))

# 2. Risky actions always ask first ------------------------------------------------
for name in ("delete_file", "close_app", "run_powershell", "move_file"):
    check(f"{name} asks first", ACTIONS[name].confirm is not None)
check("shutdown asks", ACTIONS["power"].confirm({"command": "shutdown"}) is not None)
check("lock doesn't ask", ACTIONS["power"].confirm({"command": "lock"}) is None)

# 3. Fast path matching (no actions are run: we only test the patterns) -------------
def matched(text):
    t = fastpath.normalize(text)
    for rx, fn in fastpath.COMPILED:
        m = rx.match(t)
        if m:
            return fn.__name__, m
    return None, None

cases = {
    "Open Chrome.": "_open", "open notepad please": "_open", "launch spotify": "_open",
    "What time is it?": "_time", "time": "_time", "volume up": "_volume", "Louder!": "_volume",
    "set volume to 40%": "_set_volume", "volume 70": "_set_volume", "mute": "_mute",
    "pause the music": "_media", "next song": "_media", "take a screenshot": "_screenshot",
    "lock the computer": "_lock", "thank you": "_thanks", "what's the date today": "_date",
}
for text, want in cases.items():
    got, _ = matched(text)
    check(f"fast '{text}' -> {want}", got == want, str(got))

for text in ("open chrome and search for cats", "what's the weather in Lahore",
             "write an email to my boss", "delete my downloads folder"):
    got, m = matched(text)
    goes_to_brain = got is None or (got == "_open" and re.search(r"\b(and|then|search|play|with)\b", m.group("app")))
    check(f"brain handles '{text}'", bool(goes_to_brain), str(got))

# 3b. Actually RUN every fast command, with the real PC actions swapped for recorders
calls = []
originals = {}
for name, act in ACTIONS.items():
    originals[name] = act.func
    act.func = (lambda n: (lambda ctx, **kw: calls.append((n, kw)) or "ok"))(name)
try:
    for text, want_action in {"Open the Chrome.": ("open_app", {"name": "chrome"}),
                              "open my notepad": ("open_app", {"name": "notepad"}),
                              "volume up": ("change_volume", {"direction": "up", "percent": 10}),
                              "set volume to 40": ("set_volume", {"level": 40}),
                              "mute": ("mute", {"state": "mute"}),
                              "pause the music": ("media", {"command": "play_pause"}),
                              "take a screenshot": ("take_screenshot", {}),
                              "lock the computer": ("power", {"command": "lock"})}.items():
        calls.clear()
        reply = fastpath.try_fast(None, text)
        check(f"runs '{text}'", calls == [want_action] and "sir" in reply.lower(), f"{calls} / {reply}")
    for text in ("what time is it", "what's the date today", "thank you"):
        reply = fastpath.try_fast(None, text)
        check(f"answers '{text}'", bool(reply) and "sir" in reply.lower(), str(reply))
finally:
    for name, f in originals.items():
        ACTIONS[name].func = f

# 4. Wake word detection ------------------------------------------------------------
from zar.service import Zar
z = Zar.__new__(Zar)
z.wake_words = set(SETTINGS["wake_words"])
wake_cases = {
    "Zar, open Chrome.": "open Chrome",
    "Hey Zar what's the time?": "what's the time",
    "Czar, play some music.": "play some music",
    "Zar.": "",
    "Sir.": "",
    "Hello, Sir. Zar.": "",
    "Sir, Zar, open the Chrome.": "open the Chrome",
    "Zar? Open Chrome": "Open Chrome",
    "Okay Zar, lock the PC": "lock the PC",
    "I told him to open the door": None,
    "Can you pass the water?": None,
}
for text, want in wake_cases.items():
    got = z._strip_wake(text)
    check(f"wake '{text}'", got == want, repr(got))

# 4b. Yes/no answers before risky actions: any refusal must win -----------------------
from zar.service import yes_or_no
answers = {
    "Yes.": True, "Yes please": True, "Go ahead": True, "Do it.": True, "Okay": True, "Haan ji": True,
    "No.": False, "No, go ahead and cancel": False, "Don't do it": False, "Don\u2019t do it": False,
    "Do not do it": False, "Please do not": False, "Not okay": False, "Absolutely not": False,
    "Not sure": False, "You shouldn't do it": False, "Never mind": False,
    "What did you say?": None, "": None,
}
for text, want in answers.items():
    got = yes_or_no(text)
    check(f"answer '{text}' -> {want}", got is want, repr(got))

# 5. Safety text present in the brain's instructions ------------------------------
from zar.brain import PERSONALITY
for phrase in ("sir", "information only", "Never type passwords", "CAPTCHA"):
    check(f"personality mentions '{phrase}'", phrase in PERSONALITY)

print(f"\n{'ALL PASSED' if not failures else f'{failures} FAILED'}")
sys.exit(1 if failures else 0)
