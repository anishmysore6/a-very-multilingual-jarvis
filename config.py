"""
config.py - All of JARVIS's settings in one place.

Fixed settings (model names, titles) live here as constants.
Settings you may want to change without touching code (approved websites,
programs, folders) live in jarvis_data/settings.json, which is created
automatically the first time JARVIS runs.
"""

import json
from pathlib import Path

# ---------------------------------------------------------------------------
# Folders. JARVIS only ever creates or changes files inside DATA_DIR.
# ---------------------------------------------------------------------------
APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "jarvis_data"
SETTINGS_FILE = DATA_DIR / "settings.json"

# ---------------------------------------------------------------------------
# Ollama / Gemma 4
# ---------------------------------------------------------------------------
OLLAMA_HOST = "http://localhost:11434"   # Ollama's default local address
# Gemma 4 models, smartest first. Jarvis uses the first one that is installed
# (or the one named in settings.json "gemma_model").
#   gemma4:26b - ~18 GB, knows the most; only ~4B parameters work per word,
#                so it is nearly as fast as e4b (needs 32 GB RAM)
#   gemma4:12b - ~8 GB, a good middle choice
#   gemma4:e4b - ~10 GB download, small "edge" model, limited knowledge
#   gemma4:e2b - smallest and fastest, knows the least
MODEL_PREFERENCE = ["gemma4:26b", "gemma4:12b", "gemma4:e4b", "gemma4:latest", "gemma4:e2b"]
RECOMMENDED_MODEL = "gemma4:26b"

# Keep Gemma 4 loaded in memory this long after the last request. Ollama's
# default is 5 minutes; after that the next reply is slow while it reloads.
KEEP_ALIVE = "60m"

# Longest reply Gemma may write (in tokens). Short answers are faster.
MAX_REPLY_TOKENS = 350

# How many past messages (user + Jarvis) to send back to the model each time.
# Small models get confused by very long histories, so we keep it short.
MAX_HISTORY_MESSAGES = 12

# ---------------------------------------------------------------------------
# Languages. To add a language: add a row here, add its phrases in tools.py,
# its voices in speaker.py, and a few hints in language.py.
#   native   - name shown in the window
#   model    - how Gemma 4 is told which language (and script) to answer in
#   title    - royal title
#   sep      - what goes between the title and the sentence
# The codes are the ones Whisper uses, so speech is detected with them too.
# ---------------------------------------------------------------------------
LANGUAGES = {
    "en": {"native": "English",   "model": "English",                                   "title": "Your Majesty",   "sep": ", "},
    "tr": {"native": "Türkçe",    "model": "Turkish",                                   "title": "Majesteleri",    "sep": ", "},
    "es": {"native": "Español",   "model": "Spanish",                                   "title": "Su Majestad",    "sep": ", "},
    # --- Indian languages ---
    "hi": {"native": "हिन्दी",      "model": "Hindi, written in Devanagari script",       "title": "महाराज",          "sep": ", "},
    "bn": {"native": "বাংলা",      "model": "Bengali, written in Bengali script",        "title": "মহারাজ",          "sep": ", "},
    "mr": {"native": "मराठी",      "model": "Marathi, written in Devanagari script",     "title": "महाराज",          "sep": ", "},
    "te": {"native": "తెలుగు",     "model": "Telugu, written in Telugu script",          "title": "మహారాజా",         "sep": ", "},
    "ta": {"native": "தமிழ்",      "model": "Tamil, written in Tamil script",            "title": "மகாராஜா",         "sep": ", "},
    "ml": {"native": "മലയാളം",    "model": "Malayalam, written in Malayalam script",    "title": "മഹാരാജാവേ",       "sep": ", "},
    "kn": {"native": "ಕನ್ನಡ",      "model": "Kannada, written in Kannada script",        "title": "ಮಹಾಪ್ರಭು",         "sep": ", "},
    "gu": {"native": "ગુજરાતી",    "model": "Gujarati, written in Gujarati script",      "title": "મહારાજ",          "sep": ", "},
    "pa": {"native": "ਪੰਜਾਬੀ",      "model": "Punjabi, written in Gurmukhi script",       "title": "ਮਹਾਰਾਜ",          "sep": ", "},
    "ur": {"native": "اردو",       "model": "Urdu, written in Urdu (Nastaliq) script",   "title": "جہاں پناہ",       "sep": "، "},
    # --- other languages ---
    "fr": {"native": "Français",  "model": "French",                                    "title": "Votre Majesté",  "sep": ", "},
    "de": {"native": "Deutsch",   "model": "German",                                    "title": "Eure Majestät",  "sep": ", "},
    "it": {"native": "Italiano",  "model": "Italian",                                   "title": "Vostra Maestà",  "sep": ", "},
    "pt": {"native": "Português", "model": "Portuguese",                                "title": "Vossa Majestade", "sep": ", "},
    "ru": {"native": "Русский",   "model": "Russian",                                   "title": "Ваше Величество", "sep": ", "},
    "ar": {"native": "العربية",    "model": "Arabic (Modern Standard Arabic)",          "title": "جلالتك",          "sep": "، "},
    "zh": {"native": "中文",       "model": "Mandarin Chinese, written in Simplified Chinese characters",
           "title": "陛下", "sep": "，"},
    "ja": {"native": "日本語",     "model": "Japanese",                                  "title": "陛下",            "sep": "、"},
}

# The nine languages switched on before more were added (used to upgrade old settings).
OLD_DEFAULT_LANGUAGES = ["en", "tr", "es", "hi", "fr", "de", "zh", "ja", "kn"]

# Shortcuts used around the program.
TITLES = {code: info["title"] for code, info in LANGUAGES.items()}
TITLE_SEPARATORS = {code: info["sep"] for code, info in LANGUAGES.items()}
LANGUAGE_NAMES = {code: info["native"] for code, info in LANGUAGES.items()}
LANGUAGE_NAMES_FOR_MODEL = {code: info["model"] for code, info in LANGUAGES.items()}

# ---------------------------------------------------------------------------
# Default editable settings (written to settings.json on first run)
# ---------------------------------------------------------------------------
DEFAULT_SETTINGS = {
    # Name -> web address. Jarvis can ONLY open websites on this list.
    "approved_websites": {
        "Wikipedia": "https://www.wikipedia.org",
        "YouTube": "https://www.youtube.com",
        "Google": "https://www.google.com",
        "VCU": "https://www.vcu.edu",
    },
    # Name -> program file. Jarvis can ONLY start programs on this list.
    # Use a full path for programs Windows can't find by name, for example
    # "Spotify": "%APPDATA%\\Spotify\\Spotify.exe"
    "approved_programs": {
        "Notepad": "notepad.exe",
        "Calculator": "calc.exe",
        "Paint": "mspaint.exe",
    },
    # Which Gemma 4 model to use. "" = the smartest one installed
    # (gemma4:26b, then 12b, e4b, e2b). Or name one, e.g. "gemma4:e4b".
    "gemma_model": "",
    "music_folder": str(DATA_DIR / "music"),
    "documents_folder": str(DATA_DIR / "documents"),
    # Speech recognition. "auto" uses the NVIDIA GPU if it works (see README),
    # otherwise the CPU. "cpu" forces the CPU. Larger model: "medium"
    # (better Turkish, slower).
    "whisper_model": "small",
    "whisper_device": "auto",
    # Animated HUD reactor. Set to false if the window ever feels slow.
    "animations": True,
    # Royal title ("Your Majesty" / "Majesteleri" / "Su Majestad"):
    #   "always" - every reply (what the Project 19 spec asks for in the demo)
    #   "first"  - only once, at the start of a conversation
    #   "off"    - never
    "title_mode": "off",
    # Jarvis reads its replies out loud (the VOICE button switches this too).
    "speak_replies": True,
    # Language Whisper should hear: "auto" (Whisper guesses) or a code like
    # "tr". The HEAR button in the window switches this too.
    "speech_language": "auto",
    # Languages Jarvis listens for and speaks. Removing ones you don't use
    # makes spoken-language detection more accurate and startup faster.
    "languages": list(LANGUAGES),
    # Piper voice per language. Other options are listed in the README.
    # A voice from another Hugging Face repo is written "voice-name@owner/repo".
    "piper_voices": {
        "en": "en_GB-alan-medium",
        "tr": "tr_TR-fahrettin-medium",
        "es": "es_ES-davefx-medium",
        "hi": "hi_IN-pratham-medium",
        "fr": "fr_FR-siwis-medium",
        "de": "de_DE-thorsten-medium",
        "zh": "zh_CN-huayan-medium",
        "ja": "",                       # empty = pick automatically
        "kn": "kn_IN-syspin_male-medium@micahchoo/piper-kn",
        "bn": "",
        "mr": "",
        "te": "",
        "ta": "ta_IN-rasa_male-medium@tinisoft/piper-ta_IN-rasa_male-medium",
        "ml": "",
        "gu": "",                       # no offline voice exists yet (text only)
        "pa": "",                       # no offline voice exists yet (text only)
        "ur": "",
        "it": "it_IT-paola-medium",
        "pt": "pt_BR-faber-medium",
        "ru": "ru_RU-dmitri-medium",
        "ar": "ar_JO-kareem-medium",
    },
    # Listen for "Jarvis" as soon as JARVIS starts.
    "wake_word_enabled": True,
    # Whisper model used only to spot "Jarvis": "tiny" (fastest) or "base"
    # (more accurate, ~145 MB).
    "wake_model": "base",
    # Words Whisper writes instead of "Jarvis" for your voice. If check_voice.py
    # keeps showing another word (like "Service"), add it here in lowercase.
    "wake_word_aliases": ["service"],
    # Quietest sound counted as speech (0.0 - 1.0). check_voice.py suggests a
    # value for your microphone. Lower = more sensitive.
    "mic_min_level": 0.008,
}


def ensure_data_folders():
    """Create jarvis_data/ and its subfolders if they don't exist yet."""
    for folder in (DATA_DIR, DATA_DIR / "music", DATA_DIR / "documents", DATA_DIR / "drafts"):
        folder.mkdir(parents=True, exist_ok=True)


def load_settings():
    """
    Load settings.json, creating it from DEFAULT_SETTINGS if it is missing.

    Returns (settings_dict, warning_or_None). A broken settings file never
    crashes JARVIS: we fall back to the defaults and report a warning instead.
    """
    if not SETTINGS_FILE.exists():
        SETTINGS_FILE.write_text(json.dumps(DEFAULT_SETTINGS, indent=2), encoding="utf-8")
        return dict(DEFAULT_SETTINGS), None

    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        return dict(DEFAULT_SETTINGS), f"settings.json could not be read ({error}); using defaults."

    # Files made before the speed update saved "cpu" only because that was the
    # old default, so switch them to "auto" (GPU if it works, else CPU).
    if "animations" not in saved and saved.get("whisper_device") == "cpu":
        saved["whisper_device"] = "auto"

    # Voices for newly added languages go into an older piper_voices list.
    old_voices = saved.get("piper_voices")
    voices_added = False
    if isinstance(old_voices, dict):
        for code, voice in DEFAULT_SETTINGS["piper_voices"].items():
            if code not in old_voices:
                old_voices[code] = voice
                voices_added = True

    # Files that still list exactly the old nine languages get all the new ones.
    if saved.get("languages") == OLD_DEFAULT_LANGUAGES:
        saved["languages"] = list(LANGUAGES)
        voices_added = True

    # Fill in any keys added in later versions so old files keep working,
    # and save them back so every option is visible in settings.json.
    settings = dict(DEFAULT_SETTINGS)
    settings.update(saved)

    # Only known language codes; English is always kept as a fallback.
    languages = [code for code in settings.get("languages", []) if code in LANGUAGES]
    settings["languages"] = languages if "en" in languages else ["en"] + languages

    if settings.keys() != saved.keys() or voices_added:
        try:
            SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        except OSError:
            pass   # not critical; the settings still work for this run
    return settings, None

