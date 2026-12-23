"""Zar's main program: tray icon, hotkeys, control server and the listening loop."""
from __future__ import annotations

import json
import logging
import queue
import random
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import DATA, SETTINGS

LOG_FILE = DATA / "zar.log"
ACTIONS_LOG = DATA / "actions.log"
TOKEN_FILE = DATA / "control.token"

logging.basicConfig(filename=LOG_FILE, level=logging.INFO,
                    format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("zar")

YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "go", "haan", "han", "ji", "correct", "absolutely", "please"}
NO = {"no", "nope", "nah", "cancel", "stop", "dont", "nahi", "nahin", "wait", "never",
      "not", "cannot", "cant", "wont", "shouldnt"}


def yes_or_no(text: str) -> bool | None:
    """True = yes, False = no, None = unclear. Any refusal word wins, so "do not do it" is a no."""
    low = text.lower().replace("\u2019", "'")  # speech-to-text may write a curly apostrophe
    words = set(re.findall(r"[a-z']+", low))
    if words & NO or any(w.endswith("n't") for w in words):
        return False
    if words & YES or "go ahead" in low or "do it" in low:
        return True
    return None


GREETINGS = ["Yes, sir?", "At your service, sir.", "I'm listening, sir.", "Go ahead, sir.", "Sir?"]


class Zar:
    def __init__(self):
        from .audio import SpeechListener
        from .speaker import SpeakerCheck
        from .stt import Transcriber
        from .tts import Speaker
        from .actions.browser import Browser
        from .brain import Brain

        self.status = "starting"
        self.utterances: queue.Queue = queue.Queue()
        self.typed: queue.Queue = queue.Queue()
        self.speech_out: queue.Queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.quit_event = threading.Event()
        self.follow_until = 0.0
        from concurrent.futures import ThreadPoolExecutor
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt")

        self.tts = Speaker()
        self.listener = SpeechListener(self.utterances)
        self.voice = SpeakerCheck()
        self.stt = Transcriber()
        self.browser = Browser()
        self.brain = Brain(self)
        self.wake_words = set(SETTINGS["wake_words"])
        self.tray = None

    # Things actions and the brain can call -------------------------------------
    def say(self, text: str):
        log.info("ZAR: %s", text)
        print(f"Zar: {text}", flush=True)
        self.listener.paused.set()
        try:
            self.tts.say(text)
        finally:
            time.sleep(0.15)
            self.listener.flush()
            self.listener.paused.clear()
        self.follow_until = time.time() + SETTINGS["follow_up_seconds"]

    def say_async(self, text: str):
        """Speak while the work carries on (e.g. "Opening it now, sir")."""
        threading.Thread(target=self.say, args=(text,), daemon=True).start()

    def notify(self, text: str):
        """For reminders: queued so it never talks over itself."""
        self.speech_out.put(text)

    def cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def log_action(self, name: str, args: dict):
        with open(ACTIONS_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "action": name, "args": args})[:2000] + "\n")

    def confirm(self, question: str) -> bool:
        """Ask out loud and wait for the owner's own voice to say yes or no."""
        self.say(question)
        deadline = time.time() + 10
        while time.time() < deadline and not self.cancelled():
            try:
                kind, payload = self._next_input(timeout=0.3)
            except queue.Empty:
                continue
            if kind == "typed":
                text = payload
            else:
                if SETTINGS["speaker_check"] and not self.voice.enrolled:
                    continue  # unknown voice can never approve anything
                ok, score = self.voice.is_owner(payload)
                # "Yes"/"no" are very short, so voice matching is less sure: allow a slightly lower score
                if not ok and score < SETTINGS["speaker_threshold"] - 0.12:
                    log.info("confirm: ignored other voice (%.2f)", score)
                    continue
                text = self.stt.transcribe(payload)
            log.info("confirm answer: %s", text)
            answer = yes_or_no(text)
            if answer is not None:
                return answer
            self.say("Sorry sir, was that a yes or a no?")
            deadline = time.time() + 8
        self.say("No answer, so I'll leave it, sir.")
        return False

    # Input ---------------------------------------------------------------------
    def _next_input(self, timeout: float):
        try:
            return "typed", self.typed.get_nowait()
        except queue.Empty:
            pass
        return "voice", self.utterances.get(timeout=timeout)

    def _strip_wake(self, text: str) -> str | None:
        """Return the command after 'Zar', '' if only 'Zar' was said, None if not addressed."""
        clean = re.sub(r"[^\w\s']", " ", text.lower()).split()
        while clean and clean[0] in ("hey", "hi", "ok", "okay", "hello", "yo", "oh"):
            clean = clean[1:]
        if clean and clean[0] in self.wake_words:
            # cut the original text after the wake word(s) to keep capitals/punctuation,
            # e.g. "Hello sir, Zar. Open Chrome" -> "Open Chrome"
            rest = text
            skip = {"hey", "hi", "ok", "okay", "hello", "yo", "oh"} | self.wake_words
            while True:
                m = re.match(r"[\s,.!?]*([\w']+)[\s,.!?]*", rest)
                if not m or m.group(1).lower() not in skip:
                    break
                rest = rest[m.end():]
            return rest.strip(" ,.!?")
        return None

    # Main loop -----------------------------------------------------------------
    def worker(self):
        while not self.quit_event.is_set():
            try:
                self.say(self.speech_out.get_nowait())
            except queue.Empty:
                pass
            try:
                kind, payload = self._next_input(timeout=0.3)
            except queue.Empty:
                continue
            self.cancel_event.clear()
            try:
                if kind == "typed":
                    self.handle_command(payload)
                else:
                    self.handle_voice(payload)
            except Exception:
                log.exception("worker error")
                self.say("Sorry sir, something went wrong there.")

    def handle_voice(self, audio):
        if SETTINGS["speaker_check"] and not self.voice.enrolled:
            log.info("voice ignored: not enrolled yet")
            return
        t0 = time.time()
        # Check the voice and turn speech into text at the same time (saves ~1 s).
        # The text of a voice that isn't yours is thrown away unused.
        stt_job = self.pool.submit(self.stt.transcribe, audio)
        ok, score = self.voice.is_owner(audio[: 16000 * 5])  # first 5 s is plenty to recognise you
        if not ok:
            if score >= SETTINGS["speaker_threshold"] - 0.15:
                text = stt_job.result()
                # Just "Zar" on its own is too short to recognise a voice reliably, and it is
                # harmless (it only makes Zar listen), so accept it with a lower bar. The command
                # that follows still needs the full voice check.
                if score >= SETTINGS["speaker_threshold"] - 0.12 and self._strip_wake(text) == "":
                    log.info("wake word accepted (short clip, score %.2f): %s", score, text)
                    self._wake()
                    return
                # Near miss: note what was said (kept only in the local log) to help tune strictness
                log.info("ignored voice, near miss (score %.2f): %s", score, text)
            else:
                log.info("ignored other voice (score %.2f)", score)
                stt_job.cancel()
            return
        text = stt_job.result()
        log.info("heard (voice %.2f, %.2fs): %s", score, time.time() - t0, text)
        if not text:
            return
        command = self._strip_wake(text)
        addressed = command is not None or time.time() < self.follow_until
        if command is None:
            if addressed or not SETTINGS["wake_word_required"]:
                command = text  # follow-up reply, or "talk without Zar" mode
            else:
                return  # not talking to Zar
        if command == "":
            self._wake()
            return
        print(f"You: {command}", flush=True)
        self.handle_command(command, addressed=addressed)

    def _wake(self):
        """Owner said just 'Zar': answer so he knows Zar is listening."""
        self.say(random.choice(GREETINGS))  # also opens the follow-up window

    def handle_command(self, command: str, addressed: bool = True):
        from .config import save_settings
        from .fastpath import try_fast
        low = command.lower().strip(" .!?")
        if re.search(r"\b(wake ?word|name) mode\b|\bonly (when|if) i say (your name|zar)\b", low):
            SETTINGS["wake_word_required"] = True
            save_settings({"wake_word_required": True})
            self.say("Got it, sir. I'll only respond when you say Zar.")
            return
        if re.search(r"\b(always listen|conversation mode|listen to everything|without (saying )?(your name|zar))\b", low):
            SETTINGS["wake_word_required"] = False
            save_settings({"wake_word_required": False})
            self.say("Done, sir. I'm listening to everything you say now, no need to call my name.")
            return
        if re.fullmatch(r"(go to sleep|sleep mode|stop listening|turn off|zar off)", low):
            self.say("Going quiet, sir. Press control alt Z when you need me.")
            self.set_listening(False)
            return
        if re.fullmatch(r"(stop|cancel|never ?mind|shut up|be quiet)", low):
            self.tts.stop()
            self.say(random.choice(["Okay sir.", "Fine, I'll zip it, sir."]))
            return
        # Without "Zar", the brain first decides whether he's even talking to Zar (~1 s)
        reply = try_fast(self, command) if addressed else None
        if reply is None:
            if addressed:
                self.tts.beep("ok")  # instant "got it" while the brain thinks
            reply = self.brain.handle(command, addressed=addressed)
        if reply:
            self.say(reply)

    # Controls ------------------------------------------------------------------
    def set_listening(self, on: bool):
        if on:
            self.listener.flush()
            self.listener.enabled.set()
            self.status = "listening" if (self.voice.enrolled or not SETTINGS["speaker_check"]) else "needs-enroll"
        else:
            self.listener.enabled.clear()
            self.status = "off"
        self._update_tray()
        log.info("listening %s", on)

    def toggle(self):
        on = not self.listener.enabled.is_set()
        self.set_listening(on)
        self.tts.beep("ok" if on else "deny")

    def emergency_stop(self):
        self.cancel_event.set()
        self.tts.stop()
        log.info("emergency stop")

    def quit(self):
        self.quit_event.set()
        self.emergency_stop()
        self.listener.stop()
        if self.tray:
            self.tray.stop()

    # Tray icon -----------------------------------------------------------------
    def _icon_image(self):
        from PIL import Image, ImageDraw
        color = {"listening": (40, 190, 90), "off": (130, 130, 130)}.get(self.status, (230, 160, 30))
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((4, 4, 60, 60), fill=color)
        d.text((24, 20), "Z", fill="white")
        return img

    def _update_tray(self):
        if self.tray:
            self.tray.icon = self._icon_image()
            self.tray.title = f"Zar - {self.status}"

    def run_tray(self):
        import pystray
        menu = pystray.Menu(
            pystray.MenuItem("Listening", lambda: self.toggle(),
                             checked=lambda item: self.listener.enabled.is_set(), default=True),
            pystray.MenuItem("Stop talking / cancel", lambda: self.emergency_stop()),
            pystray.MenuItem("Quit Zar", lambda: self.quit()),
        )
        self.tray = pystray.Icon("Zar", self._icon_image(), f"Zar - {self.status}", menu)
        self.tray.run()

    # Control server (for the `zar` command) -------------------------------------
    def start_control_server(self):
        token = secrets.token_hex(16)
        TOKEN_FILE.write_text(token, encoding="utf-8")
        zar = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _reply(self, code, data):
                body = json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                if self.headers.get("X-Zar-Token") != token:
                    return self._reply(403, {"error": "bad token"})
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length) or b"{}")
                cmd = self.path.strip("/")
                if cmd == "status":
                    return self._reply(200, {"status": zar.status, "enrolled": zar.voice.enrolled})
                if cmd == "on":
                    zar.set_listening(True)
                elif cmd == "off":
                    zar.set_listening(False)
                elif cmd == "stop":
                    zar.emergency_stop()
                elif cmd == "quit":
                    threading.Timer(0.3, zar.quit).start()
                elif cmd == "ask":
                    zar.typed.put(body.get("text", ""))
                elif cmd == "reload-voice":
                    from .config import load_settings
                    SETTINGS.update(load_settings())  # new strictness from `zar enroll`
                    zar.voice.load()
                    zar.set_listening(zar.listener.enabled.is_set())
                else:
                    return self._reply(404, {"error": "unknown command"})
                return self._reply(200, {"ok": True, "status": zar.status})

        server = ThreadingHTTPServer(("127.0.0.1", SETTINGS["control_port"]), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    # Start -----------------------------------------------------------------------
    def run(self):
        import keyboard
        self.start_control_server()
        keyboard.add_hotkey(SETTINGS["hotkey_toggle"], self.toggle)
        keyboard.add_hotkey(SETTINGS["hotkey_stop"], self.emergency_stop)
        self.listener.start()
        self.set_listening(True)
        threading.Thread(target=self.worker, name="worker", daemon=True).start()
        if self.status == "needs-enroll":
            self.notify("Hello sir, I'm Zar. I don't know your voice yet, so please run zar enroll first.")
        else:
            hour = time.localtime().tm_hour
            part = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
            self.notify(random.choice([
                f"Good {part}, sir. Zar is online and at your service.",
                f"Good {part}, sir. Systems up, coffee not included. What are we doing today?",
                f"Zar reporting for duty, sir. Good {part}.",
            ]))
        print("Zar is running. Say 'Zar' then your command. Ctrl+Alt+Z on/off, Ctrl+Alt+X stop.", flush=True)
        self.run_tray()  # blocks until Quit


def main():
    Zar().run()


if __name__ == "__main__":
    main()
