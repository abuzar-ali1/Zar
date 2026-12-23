"""End-to-end voice path: owner obeyed, strangers and side-talk ignored.

Run:  ..\\.venv\\Scripts\\python.exe -m tests.test_voice_path
"""
import sys
import time

import numpy as np

sys.argv = ["x"]
exec(open("tests/test_live.py", encoding="utf-8").read().split("BRAINS_ONLY")[0])

from zar.service import Zar  # noqa: E402

z = Zar()
said = []
z.say = lambda t: said.append(t)
enrol = [synth(s, "en-US-GuyNeural") for s in (
    "Good morning, how are you today?", "Open Chrome for me.", "Play some music on YouTube.",
    "Take a screenshot please.", "What time is it right now?", "Remind me to drink water.")]
z.voice.samples = np.stack([z.voice.embed(a) for a in enrol])
c = z.voice.samples.mean(0)
z.voice.centroid = c / np.linalg.norm(c)

mine = synth("Zar, what time is it?", "en-US-GuyNeural")
cases = [
    ("owner", mine, True),
    ("stranger (UK woman)", synth("Zar, what time is it?", "en-GB-SoniaNeural"), False),
    ("stranger (Indian man)", synth("Zar, what time is it?", "en-IN-PrabhatNeural"), False),
    ("owner talking to someone else", synth("I was talking to my friend about lunch.", "en-US-GuyNeural"), False),
]
z.handle_voice(mine)  # warm-up
ok_all = True
for name, clip, should_answer in cases:
    said.clear()
    z.follow_until = 0
    t = time.time()
    z.handle_voice(clip)
    answered = bool(said)
    ok = answered == should_answer
    ok_all &= ok
    print(f"{'PASS' if ok else 'FAIL'} {name}: {time.time() - t:.2f}s -> {said or '(ignored)'}")
z.pool.shutdown()
sys.exit(0 if ok_all else 1)
