# J.A.R.V.I.S. — a fully local voice assistant

First of all, if you don't know how to setup/run ollama, please refer to the Ollama guide, which is also in this repository, before following this README

ENGR-126 · Vibe Coding with AI · VCU College of Engineering · Project 19

JARVIS is a voice assistant that runs **entirely on your own laptop**. You say "Jarvis" (or type, or click TALK), and it listens, thinks, and answers out loud, in many languages. It can also open a short list of websites and programs that **you** approve. No cloud services, no accounts, and no audio ever saved to disk.

| Job | Tool used | Where it runs |
|-----|-----------|---------------|
| Thinking and answering | **Gemma 4** through **Ollama** | Local |
| Hearing you (wake word and speech to text) | **faster-whisper** (Whisper) | Local, GPU or CPU |
| Speaking | **Piper** voices | Local, offline after the first download |
| Window | **tkinter** HUD with an animated reactor | Local |

> The project is built in stages. Stages 1–4 (chat, voice in, voice out, approved actions) are done. The window has a WEBCAM status row and the config creates `music` and `documents` folders, but **webcam, music, timers, to-do lists, document reading, and email drafting are not connected yet**. JARVIS says so honestly if you ask for them.

## What it can do

- **Chat** with Gemma 4, replies stream in and are spoken sentence by sentence, so it starts talking after the first sentence.
- **Wake word**: say "Jarvis" and, after a beep, speak your request. Nothing is sent to Gemma until you actually make a request.
- **Type or talk**: use the text box, the TALK button, or the wake word.
- **21 languages**: English, Turkish, Spanish, Hindi, Bengali, Marathi, Telugu, Tamil, Malayalam, Kannada, Gujarati, Punjabi, Urdu, French, German, Italian, Portuguese, Russian, Arabic, Chinese, and Japanese. It hears your language, answers in the same one, and speaks with a matching voice. Gujarati and Punjabi have no offline voice yet, so those replies are text only.
- **Approved actions**: open a website or start a program from your approved lists, with the result checked by Python.
- **Optional royal titles** ("Your Majesty", "Majesteleri", "Su Majestad", and so on) in every reply, only at the start of a conversation, or never.
- **HUD window**: an animated reactor that changes color and speed with its state (standby, listening, processing, speaking, executing), a system status panel, a communication log, and a system activity log.

## Safety: Gemma can ask, Python decides

Gemma 4 can only **request** an action. Python runs it:

1. Is it a real tool? JARVIS has exactly two: `open_website` and `open_program`. There is no tool for running commands, code, or touching files, so Gemma cannot ask for those at all.
2. Is the name on the approved list in `settings.json`? If not, it's refused.
3. Python runs it and **verifies** it worked (the browser accepted the address, or the program's process started).
4. The green or red line in the **SYSTEM ACTIVITY** panel and the sentence JARVIS speaks are built from the **real result**, in your language, not from Gemma's own words.
5. If Gemma *claims* it did something without actually asking for a tool ("I've opened YouTube"), that answer is blocked and Gemma gets one more try. If it happens again, JARVIS says honestly that it can't do that.

Programs are started from a list, never through a shell, so nothing extra can be smuggled in. JARVIS only creates or changes files inside the `jarvis_data/` folder.

## Requirements

- **Windows 10/11** (the SETTINGS button, DPI fix, and fonts are Windows-oriented)
- **Python 3.11** (the checks warn if you use another version)
- **A microphone and speakers or headphones**
- **[Ollama](https://ollama.com)** installed and running (it listens on `http://localhost:11434`)
- A **Gemma 4** model pulled in Ollama:

| Model | Size | Notes |
|-------|------|-------|
| `gemma4:26b` | ≈18 GB | Smartest, recommended. Only about 4B parameters work per word, so it's nearly as fast as e4b. Needs about 32 GB RAM. |
| `gemma4:12b` | ≈8 GB | A good middle choice |
| `gemma4:e4b` | ≈10 GB | Small "edge" model, limited knowledge |
| `gemma4:e2b` | smallest | Fastest, knows the least |

  Example: `ollama pull gemma4:26b`. JARVIS uses the smartest one installed, in the order 26b, 12b, e4b, latest, e2b, unless you name one in `settings.json`.
- An **internet connection for the first run only**, to download the Whisper models and Piper voices (about 60 MB per voice language).
- An NVIDIA GPU is **optional** (faster speech recognition).

## Setup

1. Put all the `.py` files in one folder. Name the requirements file `requirements.txt` (it's `requirements_1.txt` in the upload) and rename `main_1c022f.py` to `main.py`.
2. Install the packages in PyCharm's terminal:

   ```
   pip install -r requirements.txt
   ```

   This installs `ollama`, `faster-whisper`, `sounddevice`, `numpy`, and `piper-tts`. Optional extras are listed below.

3. Make sure Ollama is running and you've pulled a Gemma 4 model.
4. **Test each stage** before using the window (see "Check scripts" below), then run:

   ```
   python main.py
   ```

   or right-click `main.py` in PyCharm and choose **Run 'main'**.

The first launch creates `jarvis_data/` with `settings.json`, the model folders, and the `music`, `documents`, and `drafts` folders.

## Using JARVIS

| Control | What it does |
|---------|--------------|
| **Text box + SEND** (or Enter) | Type a request |
| **🎤 TALK** | Record one request without saying the wake word |
| **HEAR: AUTO ▾** | Choose which language Whisper listens for, or let it guess (AUTO) |
| **STOP** | Silence JARVIS and cancel the current request immediately |
| **WAKE WORD: ON/OFF** | Listen for "Jarvis" continuously |
| **VOICE: ON/OFF** | Read replies out loud or stay silent |
| **RECONNECT** | Retry the connection to Ollama |
| **SETTINGS** | Open `settings.json` in your editor. Restart JARVIS after saving. |

The left panel shows the reactor and **SYSTEM STATUS** (language, model, speech, voice, microphone, wake word, webcam). The right side has the **SYSTEM ACTIVITY** log (tool results verified by Python) and the **COMMUNICATION LOG** (the conversation).

**Voice flow:** say "Jarvis" → beep → say your request → the language is detected → Gemma answers → JARVIS speaks. Typed text gets its language from simple rules (the writing system, special letters, and common words).

### Try saying

- "Jarvis, what time is it?"
- "Jarvis, bugün hava nasıl?"
- "Jarvis, ¿qué puedes hacer?"
- "Jarvis, open YouTube."
- "Jarvis, hesap makinesini aç."
- "Jarvis, what can you open for me?"

## Settings (`jarvis_data/settings.json`)

Created automatically on first run. Missing keys are filled in with defaults, and a broken file falls back to the defaults with a warning, so it can't crash JARVIS.

| Setting | What it does |
|---------|--------------|
| `approved_websites` | Name → web address. JARVIS can only open these. |
| `approved_programs` | Name → program file. JARVIS can only start these. Use a full path for programs Windows can't find by name, for example `"Spotify": "%APPDATA%\\Spotify\\Spotify.exe"`. |
| `gemma_model` | `""` = smartest installed, or name one such as `"gemma4:e4b"` |
| `languages` | Languages switched on. Removing ones you don't use makes language detection more accurate and startup faster. English is always kept. |
| `title_mode` | `"off"` (default), `"first"` (once per conversation), or `"always"` (every reply) |
| `speak_replies` | Read replies aloud (the VOICE button changes this too) |
| `speech_language` | `"auto"` or a code such as `"tr"` (the HEAR button changes this too) |
| `whisper_model` | Model for your requests: `"small"` (default) or `"medium"` (better Turkish, slower) |
| `whisper_device` | `"auto"` (GPU if it works, else CPU) or `"cpu"` |
| `wake_model` | Model used only to spot "Jarvis": `"tiny"` (fastest) or `"base"` (default, more accurate, ≈145 MB) |
| `wake_word_enabled` | Listen for "Jarvis" as soon as JARVIS starts |
| `wake_word_aliases` | Words Whisper writes instead of "Jarvis" for your voice (default `["service"]`) |
| `mic_min_level` | Quietest sound counted as speech (default 0.008). Lower = more sensitive. |
| `piper_voices` | Voice per language (see below) |
| `animations` | Set to `false` if the window ever feels slow (shows a still reactor) |
| `music_folder`, `documents_folder` | Folders for later stages |

Fixed model settings (reply length, history length, keep-alive) are constants at the top of `config.py`: Gemma stays loaded for 60 minutes after the last request, replies are limited to 350 tokens, and the last 12 messages are sent back each time.

## Check scripts

Run these from PyCharm or a terminal **before** the window, to test one stage at a time:

| Script | Tests | Notes |
|--------|-------|-------|
| `check_setup.py` | Stage 1: Python version, the `ollama` library, the Ollama connection, which Gemma model is used, one question in each language, and whether the royal title was used correctly | |
| `check_voice.py` | Stage 2: records 5 seconds, measures voice and background loudness, suggests a `mic_min_level`, checks whether "Jarvis" was heard, shows Whisper's language guesses and the transcription | Type `q` to quit. Nothing is saved. |
| `check_speech.py` | Stage 3: downloads the Piper voices, speaks one sentence in every enabled language, and shows preparation time | Needs speakers |
| `check_tools.py` | Stage 4: runs the tools directly (approved, not approved, missing, and fake tools), then sends spoken-style requests to Gemma in English, Turkish, and Spanish | **Opens a browser tab, Notepad, and Calculator.** It asks for confirmation first. |

## Faster speech on the GPU

Speech recognition runs on the CPU by default if the GPU can't be used. To use an NVIDIA GPU (about a 1 GB download), run this separately:

```
pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
```

Then keep `"whisper_device": "auto"` in `settings.json`. If the GPU still isn't used, `check_voice.py` and the SYSTEM STATUS panel print the reason (for example, a missing `cublas64_12.dll`).

## Voices

JARVIS uses one Piper voice per language. The defaults are in `config.py`, and you can change any of them in `piper_voices` in `settings.json`. An empty entry (`""`) means "pick automatically". A voice from another Hugging Face repository is written `voice-name@owner/repo`. If a voice can't be loaded, JARVIS tries the next one on its list. Voices are stored in `jarvis_data/models/piper/` after the first download.

Default English voice: `en_GB-alan-medium`. Other examples: `en_US-ryan-medium`, `tr_TR-fahrettin-medium`, `es_ES-davefx-medium`, `fr_FR-siwis-medium`, `de_DE-thorsten-medium`.

Optional extras for some languages (run separately):

```
pip install "piper-tts[ja]"     # Japanese voice
pip install "piper-tts[zh]"     # Chinese voice
```

## Files

```
main.py                 starts JARVIS
config.py               languages, titles, model choice, default settings
brain.py                talks to Gemma 4; runs and verifies tools; blocks false action claims
tools.py                the only actions JARVIS can take (open_website, open_program)
listener.py             microphone, wake word, Whisper speech recognition
speaker.py              Piper voices; speaks sentence by sentence
language.py             detects the language of typed text
gui.py                  the HUD window
hud.py                  the animated reactor and theme colors
check_setup.py          test Stage 1 (no window)
check_voice.py          test Stage 2 (no window)
check_speech.py         test Stage 3 (no window)
check_tools.py          test Stage 4 (no window)
requirements.txt        Python packages
jarvis_data/            created on first run
  settings.json         your editable settings
  models/whisper/       Whisper models
  models/piper/         Piper voices
  music/  documents/  drafts/   for later stages
```

## Adding a language

1. Add a row for it in `LANGUAGES` in `config.py` (name, how Gemma is told to answer, royal title, separator).
2. Add its phrases in `tools.py` (`PHRASES`).
3. Add its voices in `speaker.py` (`VOICE_CHOICES`).
4. Add a few hints in `language.py` so typed text is detected.
5. Add its code to `languages` in `settings.json`.

Use the codes Whisper uses, so spoken language is detected with them too.

## Troubleshooting

- **"FAIL: the 'ollama' library is missing"** (or another package): run `pip install -r requirements.txt` in the PyCharm terminal.
- **Can't connect to Ollama**: make sure Ollama is running, then click **RECONNECT**. Check with `ollama list` that a Gemma 4 model is installed.
- **First reply is slow**: Gemma 4 is loading into memory. It stays loaded for 60 minutes. A smaller model is faster.
- **JARVIS doesn't react to "Jarvis"**: run `check_voice.py`. If Whisper keeps writing another word, add it (lowercase) to `wake_word_aliases`. If your voice is too quiet, raise the microphone volume in *Windows Settings → System → Sound → Input*, or lower `mic_min_level`.
- **It hears background noise as speech**: raise `mic_min_level` to the value `check_voice.py` suggests, or move somewhere quieter.
- **Wrong language detected**: switch off languages you don't use in `languages`, or set the HEAR button to a specific language. Larger `whisper_model` (`"medium"`) also helps Turkish.
- **No sound**: check that VOICE is ON, run `check_speech.py`, and make sure your speakers are the Windows default output. Some languages have no voice and are shown as text only.
- **GPU not used**: see "Faster speech on the GPU".
- **Window feels slow**: set `"animations": false`.
- **Changed `settings.json` but nothing happened**: restart JARVIS after saving.
- **Tool says "not on my approved list"**: add the website or program to `approved_websites` / `approved_programs`, then restart.
