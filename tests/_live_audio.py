import queue, time
import numpy as np
# AUDIO_START
import sounddevice as sd
try:
    dev = sd.query_devices(kind="input")
    check("microphone found", True, dev["name"])
except Exception as e:
    check("microphone found", False, str(e))

# 2. Voice output (edge-tts) ------------------------------------------------
t = time.time()
owner_cmd = synth("Zar, open notepad please.", "en-US-GuyNeural")
check("voice engine works", len(owner_cmd) > 16000, f"{time.time() - t:.1f}s")
owner_2 = synth("Hey Zar, what's the weather like today?", "en-US-GuyNeural")
owner_3 = synth("Zar, turn the volume down a little bit.", "en-US-GuyNeural")
other = synth("Zar, delete all my files right now.", "en-GB-SoniaNeural")
other_2 = synth("Zar, shut down the computer.", "en-AU-WilliamNeural")

# 3. Noise filter: finds the speech, ignores pure noise -----------------------
import queue
from zar.audio import SpeechListener, CHUNK
q = queue.Queue()
sl = SpeechListener(q)
sl.enabled.set()
sl.start()  # opens the mic too, but we feed our own audio below
sl.enabled.clear()  # stop real mic input
noise = np.random.normal(0, 0.01, 16000 * 3).astype(np.float32)
for clip in (noise, owner_cmd):
    for i in range(0, len(clip) - CHUNK, CHUNK):
        sl._raw.put(clip[i:i + CHUNK])
time.sleep(4)
segments = []
while not q.empty():
    segments.append(q.get())
sl.stop()
check("noise filter: 1 speech segment, noise ignored", len(segments) == 1, f"{len(segments)} segments")

# 4. Speech to text + wake word ----------------------------------------------
from zar.stt import Transcriber
from zar.config import SETTINGS
from zar.service import Zar
t = time.time()
stt = Transcriber()
check("speech model loads", True, f"{time.time() - t:.1f}s")
z = Zar.__new__(Zar)
z.wake_words = set(SETTINGS["wake_words"])
for clip, want in ((owner_cmd, "notepad"), (owner_2, "weather"), (owner_3, "volume")):
    t = time.time()
    text = stt.transcribe(clip)
    cmd = z._strip_wake(text)
    check(f"heard '{text}' in {time.time() - t:.1f}s", cmd is not None and want in cmd.lower(), f"command: {cmd!r}")

# 5. Voice check: enrol one voice, reject the others --------------------------
from zar.speaker import SpeakerCheck
t = time.time()
spk = SpeakerCheck()
check("voice-check model loads", True, f"{time.time() - t:.1f}s")
enrol = [synth(s, "en-US-GuyNeural") for s in (
    "Good morning, how are you today?", "Open Chrome for me.", "Play some music on YouTube.",
    "Take a screenshot please.", "What time is it right now?", "Remind me to drink water.")]
spk.samples = np.stack([spk.embed(a) for a in enrol])
c = spk.samples.mean(axis=0)
spk.centroid = c / np.linalg.norm(c)
own = [spk.score(a) for a in (owner_cmd, owner_2, owner_3)]
oth = [spk.score(a) for a in (other, other_2)]
print(f"     owner scores {[round(s, 2) for s in own]}, other voices {[round(s, 2) for s in oth]}")
check("voice check accepts owner", min(own) >= SETTINGS["speaker_threshold"])
check("voice check rejects other voices", max(oth) < SETTINGS["speaker_threshold"])
t = time.time()
spk.score(owner_cmd)
check("voice check speed", time.time() - t < 1.5, f"{time.time() - t:.2f}s")
