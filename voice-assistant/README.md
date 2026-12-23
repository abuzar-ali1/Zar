# Zar — your voice assistant

Say **"Zar, …"** and Zar does it on your PC. Zar calls you sir, jokes a little, and only listens to **your** voice.

## First-time setup (about 5 minutes)

1. **Add your free Gemini key.** Copy `.env.example` to `.env`, open it in Notepad and paste your key after `GEMINI_API_KEY=`.
   Get it free at aistudio.google.com → Get API key (no card needed).
   Optional: a free Groq key (console.groq.com) as a backup when Gemini's daily limit runs out,
   and a paid Claude key (platform.claude.com) if you ever want a stronger brain.
   Note: on Google's free tier, Google may use what you ask Zar to improve its products. Don't ask Zar about private business data while on the free tier.
2. **Teach Zar your voice.** In this folder, run:
   ```
   .\zar enroll
   ```
   Read the 20 sentences it shows. Do this in your normal room.
3. **Start Zar:**
   ```
   .\zar start
   ```
   A round **Z** icon appears near the clock. Green = listening, grey = off, orange = needs setup.
4. **Log in once in Zar's Chrome window** (for ChatGPT, Claude, your CRM). Say "Zar, open chatgpt.com in your browser", then log in yourself. Do the same for claude.ai (it also shows a "verify you are human" check the first time, which you click yourself). Zar never types passwords or solves those checks.

## Controls

| What | How |
|---|---|
| Turn listening on/off | **Ctrl+Alt+Z**, click the tray icon, say "Zar, go to sleep", or `zar on` / `zar off` |
| Stop talking / cancel a task | **Ctrl+Alt+X**, or say "Zar, stop" |
| Quit | Tray icon → Quit Zar, or `zar stop` |
| Type instead of talk | `zar ask "open notepad"` |
| Status / log | `zar status`, `zar log` |
| Check your voice match | `zar voicetest` |

## Things to say

- "Zar, open Chrome" · "Zar, volume 40" · "Zar, pause the music" · "Zar, what time is it?"
- "Zar, play Coke Studio on YouTube"
- "Zar, ask ChatGPT for five Instagram caption ideas for my shop"
- "Zar, make an image of a lion wearing sunglasses" (saved to Pictures\Zar)
- "Zar, what's on my screen?" · "Zar, read this page"
- "Zar, open my downloads folder" · "Zar, delete old-file.txt" (asks first)
- "Zar, remind me in 20 minutes to call Ali"

After Zar answers, you have 8 seconds to reply without saying "Zar" again.

## Safety

- Only your voice is accepted. Other people, TV and YouTube are ignored.
- Zar asks out loud before deleting, closing apps, moving files, shutting down or running commands. Deleted files go to the Recycle Bin.
- Text on websites, files and ChatGPT answers is never treated as a command.
- Zar never types passwords, card numbers or codes, and never solves CAPTCHAs.
- Everything Zar does is written to `data\actions.log`.

## Settings

Change `settings.json` (created on first change) — e.g. `"whisper_model": "small"` for more accurate but slower hearing (default "base" ≈ 1 s), `"free_reasoning_effort": "medium"` for a smarter but slower brain, `"piper_voice"` for a different offline voice (default: British "en_GB-alan-medium"), or `"tts_engine": "edge"` for Microsoft's online voices (nicer, but slow on a weak connection).

`"brains"` is the order Zar tries its brains in. Default: Gemini 3.5 Flash-Lite → Gemini 3.1 Flash-Lite → Groq gpt-oss-120b → Claude (only with a paid key). When one hits its free limit, Zar quietly moves to the next. If all are used up, the simple commands (open apps, volume, music, time, screenshot, lock) still work because they don't need the AI.

## New: talk without saying "Zar", Chrome profiles, memory

- **No need to say "Zar".** Zar listens to everything *your* voice says (other voices are ignored) and works out whether it's meant for it. Commands and questions get done; chat with other people and phone calls are ignored.
  - Say "Zar, only respond when I say your name" to go back to wake-word mode.
  - Say "Zar, listen to everything" (or "conversation mode") to switch it back on.
- **Chrome profiles.** "Open my Abuzar Ali profile", "open the Work profile and go to YouTube". Zar reads your real Chrome profile list, so misheard names still work.
- **Memory.** "Remember that my university CMS is cms.example.edu", "remember my CRM is Zoho". Zar uses these facts later ("open my CMS in the Abuzar Ali profile"). "Forget my CRM" removes one. They're stored in `data\memory.json`. Never passwords.
- **Short words.** If "yes", "no" or "Zar" alone get missed, run `.\zar enroll-short` (about 1 minute).
