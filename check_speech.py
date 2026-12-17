"""
check_speech.py - Test Jarvis's speaking voices WITHOUT the window.

Downloads the Piper voices the first time (about 60 MB per language), then
speaks one sentence in every language switched on in settings.json and shows
how long each took to prepare.
"""

import sys
import time

try:
    import sounddevice as sd
    from piper import PiperVoice  # noqa: F401
except ImportError as error:
    print(f"FAIL: the '{error.name}' package is missing. In PyCharm's terminal run:")
    print("      pip install -r requirements.txt")
    sys.exit(1)

from config import LANGUAGE_NAMES, ensure_data_folders, load_settings
from speaker import Speaker, synthesize

ensure_data_folders()
settings, _ = load_settings()

try:
    print(f"Speakers: {sd.query_devices(kind='output')['name']}")
except Exception as error:
    print(f"FAIL: no speakers/headphones found ({error})")
    sys.exit(1)


# Load the voices the same way the app does, printing its progress messages.
def report(kind, data=None):
    if kind in ("speech_info", "speech_ready"):
        ok, message = data
        print(("OK:   " if ok else "NOTE: ") + message)


print("Loading voices (the first run downloads them, which can take a few minutes)...")
speaker = Speaker(settings, report)
speaker._load_voices()          # run the loading step directly (no thread needed here)
if not speaker.voices:
    sys.exit(1)

TESTS = {
    "en": "All systems are online and ready.",
    "tr": "Tüm sistemler çevrimiçi ve hazır.",
    "es": "Todos los sistemas están en línea y listos.",
    "hi": "सभी सिस्टम ऑनलाइन और तैयार हैं।",
    "fr": "Tous les systèmes sont en ligne et prêts.",
    "de": "Alle Systeme sind online und bereit.",
    "zh": "所有系统均已上线，准备就绪。",
    "ja": "すべてのシステムがオンラインで、準備完了です。",
    "kn": "ಎಲ್ಲಾ ವ್ಯವಸ್ಥೆಗಳು ಆನ್‌ಲೈನ್‌ನಲ್ಲಿವೆ ಮತ್ತು ಸಿದ್ಧವಾಗಿವೆ.",
    "bn": "সমস্ত সিস্টেম অনলাইন এবং প্রস্তুত।",
    "mr": "सर्व प्रणाली ऑनलाइन आणि तयार आहेत.",
    "te": "అన్ని వ్యవస్థలు ఆన్‌లైన్‌లో ఉన్నాయి, సిద్ధంగా ఉన్నాయి.",
    "ta": "அனைத்து அமைப்புகளும் இணைப்பில் உள்ளன, தயாராக உள்ளன.",
    "ml": "എല്ലാ സംവിധാനങ്ങളും ഓൺലൈനിലാണ്, തയ്യാറാണ്.",
    "ur": "تمام نظام آن لائن اور تیار ہیں۔",
    "it": "Tutti i sistemi sono online e pronti.",
    "pt": "Todos os sistemas estão online e prontos.",
    "ru": "Все системы в сети и готовы.",
    "ar": "جميع الأنظمة متصلة وجاهزة.",
}
for language in settings["languages"]:
    sentence = TESTS.get(language)
    voice = speaker.voices.get(language)
    if not sentence:
        continue
    if voice is None:
        print(f"\n[{LANGUAGE_NAMES[language]}] no voice loaded - skipped")
        continue
    start = time.time()
    audio, rate = synthesize(voice, sentence)
    prepare = time.time() - start
    print(f"\n[{LANGUAGE_NAMES[language]}] {speaker.voice_names[language]}: \"{sentence}\"")
    print(f"  prepared in {prepare:.2f} s, {len(audio) / rate:.1f} s of audio - playing...")
    sd.play(audio, rate)
    sd.wait()

print("\nDone. If you heard every sentence, speech works.")

