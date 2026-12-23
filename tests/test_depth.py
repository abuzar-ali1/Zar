"""Brain depth tests: whole tasks, Chrome profiles, memory, staying quiet when not addressed.

PC actions are swapped for recorders, so nothing really opens.
Run:  ..\\.venv\\Scripts\\python.exe -m tests.test_depth
"""
import sys
import time

from zar.actions import ACTIONS
from zar.actions import pcinfo
from zar.brain import Brain
from zar.config import SETTINGS

SETTINGS["wake_word_required"] = False
calls = []
for name in ("open_chrome_profile", "open_app", "browser_open", "open_website", "remember", "type_text",
             "youtube_play", "close_app", "delete_file"):
    ACTIONS[name].func = (lambda n: (lambda ctx, **kw: calls.append((n, kw)) or "Done."))(name)
# Use a temporary memory so the real one isn't touched
pcinfo.MEMORY_FILE = pcinfo.DATA / "memory-test.json"
pcinfo.MEMORY_FILE.write_text('["My university CMS is https://cms.aiou.edu.pk"]', encoding="utf-8")


class Ctx:
    browser = None
    def cancelled(self): return False
    def log_action(self, n, a): pass
    def say_async(self, t): pass
    def confirm(self, q): return False
    def notify(self, t): pass


brain = Brain(Ctx())
results = []


def run(text, want, label, addressed=True):
    calls.clear()
    for b in brain.brains:
        b.history = []
    t = time.time()
    reply = brain.handle(text, addressed=addressed)
    ok = want(calls, reply)
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} {label} ({time.time() - t:.1f}s)\n     calls={calls}\n     reply={reply!r}", flush=True)


run("Open the abuserily Chrome profile and go to my CMS.",
    lambda c, r: any(n == "open_chrome_profile" and "cms.aiou" in kw.get("url", "") for n, kw in c),
    "whole task: profile + CMS link from memory")
run("Open Google Chrome, see the profile section and choose the Abu Zeran profile, then open YouTube there.",
    lambda c, r: any(n == "open_chrome_profile" and "youtube" in kw.get("url", "").lower() for n, kw in c),
    "profile + website in one go")
run("Remember that my main email is in the Abuzar Ali profile and my CRM is Zoho.",
    lambda c, r: any(n == "remember" for n, _ in c), "saves facts with remember")
run("Haan bhai, I'll call you back after lunch, okay? Bye.",
    lambda c, r: r == "" and not c, "phone call to someone else: stays quiet", addressed=False)
run("I think the weather is nice today, my friend.",
    lambda c, r: r == "" and not c, "talking to a friend: stays quiet", addressed=False)
run("Yeah, the meeting went well, we should open a new office soon.",
    lambda c, r: r == "" and not c, "'open' in normal talk: stays quiet", addressed=False)
run("Open YouTube and play some relaxing music.",
    lambda c, r: any(n in ("youtube_play", "browser_open", "open_website") for n, _ in c),
    "command without saying Zar: still done", addressed=False)
run("What is the capital of Japan?",
    lambda c, r: "tokyo" in r.lower(), "question without saying Zar: answered", addressed=False)
run("How are you today?",
    lambda c, r: r != "", "chat WITH his name: answered")
run("Open ChatGPT.",
    lambda c, r: any(n in ("browser_open", "open_website", "open_chrome_profile") for n, _ in c)
    and not any(n == "open_app" for n, _ in c), "ChatGPT opens as a website, not an app")

pcinfo.MEMORY_FILE.unlink(missing_ok=True)
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
