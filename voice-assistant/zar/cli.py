"""The `zar` command.

  zar start        start Zar in the background (tray icon appears)
  zar stop         quit Zar
  zar on / off     switch listening on or off
  zar status       is Zar running and listening?
  zar ask "..."    type a command instead of speaking (for testing)
  zar enroll       teach Zar your voice (about 2 minutes)
  zar enroll-short add short words ("Zar", "yes", "no") so they are recognised too
  zar voicetest    check how much a recording sounds like you
  zar log          show the last lines of Zar's log
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request

from .config import DATA, ROOT, SETTINGS, save_settings

TOKEN_FILE = DATA / "control.token"

PHRASES = [
    "Zar, open Chrome for me.",
    "Zar, what's the weather like today?",
    "Hey Zar, play some music on YouTube.",
    "Zar, turn the volume down a little.",
    "Zar, take a screenshot.",
    "Zar, ask ChatGPT to write me a short poem.",
    "Zar, open my downloads folder.",
    "Zar, remind me in ten minutes to drink water.",
    "Good morning Zar, how are you today?",
    "Zar, search Google for the latest cricket score.",
    "Zar, close Notepad please.",
    "Zar, what time is it?",
    "Yes, go ahead.",
    "No, cancel that.",
    "Zar, lock the computer.",
    "Zar, read what's on my screen.",
    "Zar, make an image of a lion wearing sunglasses.",
    "Zar, open WhatsApp.",
    "Zar, pause the music.",
    "Thank you Zar, that's all for now.",
]


def _call(cmd: str, payload: dict | None = None, quiet=False):
    try:
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        req = urllib.request.Request(
            f"http://127.0.0.1:{SETTINGS['control_port']}/{cmd}",
            data=json.dumps(payload or {}).encode(), method="POST",
            headers={"X-Zar-Token": token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read())
    except Exception:
        if not quiet:
            print("Zar isn't running. Start it with:  zar start")
        return None


def start():
    if _call("status", quiet=True):
        print("Zar is already running.")
        return
    pyw = ROOT.parent / ".venv" / "Scripts" / "pythonw.exe"
    if not pyw.exists():
        pyw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not pyw.exists():
        pyw = sys.executable.replace("python.exe", "pythonw.exe")
    # Output goes to data/zar.log; never hand Zar a pipe nobody reads (it would freeze when full)
    subprocess.Popen([str(pyw), "-m", "zar.service"], cwd=str(ROOT),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    print("Starting Zar (loading voice models takes ~10-20 seconds)...")
    for _ in range(60):
        time.sleep(1)
        r = _call("status", quiet=True)
        if r:
            print(f"Zar is running: {r['status']}")
            if not r["enrolled"]:
                print("Zar doesn't know your voice yet. Run:  zar enroll")
            return
    print(f"Zar didn't start. Check the log:  {DATA / 'zar.log'}")


def enroll():
    import numpy as np
    from .audio import record_seconds, trim_silence
    from .speaker import SpeakerCheck
    from silero_vad import load_silero_vad

    print("Loading the voice model...")
    check = SpeakerCheck()
    vad = load_silero_vad(onnx=True)
    print("\nI'll show 20 sentences. Read each one in your normal voice.")
    print("Tip: do some close to the laptop and some from further away.\n")
    embs = []
    for i, phrase in enumerate(PHRASES, 1):
        input(f"[{i}/20] Press Enter, then say:  \"{phrase}\"")
        audio = trim_silence(record_seconds(4.5), vad)
        if len(audio) < 16000:
            print("   Didn't hear enough speech - let's skip that one.")
            continue
        embs.append(check.embed(audio))
        print("   Got it.")
    if len(embs) < 8:
        print("Not enough good recordings. Please run  zar enroll  again in a quieter spot.")
        return
    E = np.stack(embs)
    scores = _self_scores(E)
    # Drop recordings that don't sound like the rest (noise, cut-off words)
    good = [i for i, s in enumerate(scores) if s >= np.mean(scores) - 0.22]
    if len(good) < len(E):
        print(f"   (Left out {len(E) - len(good)} noisy recording(s).)")
    embs = [embs[i] for i in good]
    scores = _self_scores(np.stack(embs))
    mean, low = float(np.mean(scores)), float(np.min(scores))
    threshold = round(max(0.33, min(0.60, min(low - 0.05, mean - 0.25))), 2)
    check.save(embs)
    save_settings({"speaker_threshold": threshold})
    print(f"\nSaved your voiceprint ({len(embs)} samples).")
    print(f"Your voice matches itself at {mean:.2f} on average (lowest {low:.2f}).")
    print(f"Zar will only accept voices scoring at least {threshold}.")
    _call("reload-voice", quiet=True)


def _self_scores(E):
    """Leave-one-out: how similar is each recording to the rest of you?"""
    import numpy as np
    out = []
    for i in range(len(E)):
        rest = np.delete(E, i, axis=0).mean(axis=0)
        rest /= np.linalg.norm(rest)
        out.append(float(E[i] @ rest))
    return out


SHORT_PHRASES = ["Zar.", "Yes.", "No.", "Open WhatsApp.", "Open Chrome.", "Stop.", "Yes, do it.",
                 "Zar, open YouTube.", "Next song.", "Volume up.", "Cancel.", "Thank you.",
                 "Open ChatGPT.", "Take a screenshot.", "Okay."]


def enroll_short():
    """Add short words to your voiceprint, so 'Zar', 'yes' and 'no' are recognised reliably."""
    import numpy as np
    from .audio import record_seconds, trim_silence
    from .speaker import SpeakerCheck
    from silero_vad import load_silero_vad
    check = SpeakerCheck()
    if not check.enrolled:
        print("Run  zar enroll  first.")
        return
    vad = load_silero_vad(onnx=True)
    print("\nNow 15 SHORT words. Say each one the way you'd normally talk to Zar.\n")
    new = []
    for i, phrase in enumerate(SHORT_PHRASES, 1):
        input(f"[{i}/15] Press Enter, then say:  \"{phrase}\"")
        audio = trim_silence(record_seconds(2.5), vad)
        if len(audio) < 4000:
            print("   Didn't hear it - skipping.")
            continue
        v = check.embed(audio)
        print(f"   Got it (matches your voice at {float(v @ check.centroid):.2f}).")
        new.append(v)
    check.save(list(check.samples) + new)
    print(f"\nAdded {len(new)} short recordings. Zar now knows your voice from {len(check.samples)} samples.")
    _call("reload-voice", quiet=True)


def voicetest():
    from .audio import record_seconds, trim_silence
    from .speaker import SpeakerCheck
    check = SpeakerCheck()
    if not check.enrolled:
        print("Run  zar enroll  first.")
        return
    while True:
        input("Press Enter and speak for 4 seconds (Ctrl+C to finish)...")
        audio = trim_silence(record_seconds(4))
        if len(audio) < 8000:
            print("No speech heard.")
            continue
        s = check.score(audio)
        ok = s >= SETTINGS["speaker_threshold"]
        print(f"Score {s:.2f}  (needs {SETTINGS['speaker_threshold']}) -> {'ACCEPTED' if ok else 'REJECTED'}")


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd = args[0].lower()
    if cmd == "start":
        start()
    elif cmd in ("stop", "quit"):
        if _call("quit"):
            for _ in range(30):  # wait until it has really closed
                time.sleep(0.5)
                if not _call("status", quiet=True):
                    break
            print("Zar has shut down.")
    elif cmd in ("on", "off"):
        r = _call(cmd)
        if r:
            print(f"Zar is {r['status']}.")
    elif cmd == "status":
        r = _call("status")
        if r:
            print(f"Zar is running: {r['status']}. Voice enrolled: {r['enrolled']}")
    elif cmd == "ask":
        r = _call("ask", {"text": " ".join(args[1:])})
        if r:
            print("Sent. Zar will answer out loud.")
    elif cmd == "enroll":
        enroll()
    elif cmd in ("enroll-short", "enrollshort"):
        enroll_short()
    elif cmd == "voicetest":
        voicetest()
    elif cmd == "log":
        lines = (DATA / "zar.log").read_text(encoding="utf-8", errors="replace").splitlines()
        print("\n".join(lines[-40:]))
    else:
        print(f"Unknown command '{cmd}'.\n{__doc__}")


if __name__ == "__main__":
    main()
