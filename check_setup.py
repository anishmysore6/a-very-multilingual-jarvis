"""
check_setup.py - Run this BEFORE main.py to test Stage 1 without the GUI.

It checks: Python version, the ollama library, the Ollama connection,
which Gemma 4 model is used, and one question in each language
(including whether the correct royal title was used).
"""

import sys
import threading
import time

print(f"Python version: {sys.version.split()[0]}")
if sys.version_info[:2] != (3, 11):
    print("  WARNING: this project is tested with Python 3.11. "
          "Pick the 3.11 interpreter in PyCharm if later stages fail to install.")

try:
    import ollama  # noqa: F401
except ImportError:
    print("FAIL: the 'ollama' library is missing. In PyCharm's terminal run:")
    print("      pip install -r requirements.txt")
    sys.exit(1)

from brain import Brain
from config import TITLES, load_settings
from language import detect_text_language

settings, _ = load_settings()
title_mode = settings.get("title_mode", "off")
print(f"Royal title setting: {title_mode}")
brain = Brain(title_mode=title_mode, model_choice=settings.get("gemma_model", ""))
ok, message = brain.connect()
print(("OK:   " if ok else "FAIL: ") + message)
if not ok:
    sys.exit(1)

TESTS = {
    "en": "Hello Jarvis, introduce yourself in one sentence.",
    "tr": "Merhaba Jarvis, kendini bir cümleyle tanıt.",
    "es": "Hola Jarvis, preséntate en una frase.",
    "hi": "नमस्ते Jarvis, एक वाक्य में अपना परिचय दो।",
    "fr": "Bonjour Jarvis, présente-toi en une phrase.",
    "de": "Hallo Jarvis, stell dich bitte in einem Satz vor.",
    "zh": "你好 Jarvis，用一句话介绍一下你自己。",
    "ja": "こんにちは Jarvis、一文で自己紹介してください。",
    "kn": "ನಮಸ್ಕಾರ Jarvis, ಒಂದು ವಾಕ್ಯದಲ್ಲಿ ನಿನ್ನನ್ನು ಪರಿಚಯಿಸಿಕೊ.",
    "bn": "নমস্কার Jarvis, এক বাক্যে নিজের পরিচয় দাও।",
    "mr": "नमस्कार Jarvis, एका वाक्यात तुझी ओळख करून दे.",
    "te": "నమస్కారం Jarvis, ఒక వాక్యంలో నిన్ను నువ్వు పరిచయం చేసుకో.",
    "ta": "வணக்கம் Jarvis, ஒரு வாக்கியத்தில் உன்னை அறிமுகப்படுத்திக்கொள்.",
    "ml": "നമസ്കാരം Jarvis, ഒരു വാക്യത്തിൽ സ്വയം പരിചയപ്പെടുത്തൂ.",
    "gu": "નમસ્તે Jarvis, એક વાક્યમાં તમારો પરિચય આપો.",
    "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ Jarvis, ਇੱਕ ਵਾਕ ਵਿੱਚ ਆਪਣੀ ਜਾਣ-ਪਛਾਣ ਕਰਾਓ।",
    "ur": "السلام علیکم Jarvis، ایک جملے میں اپنا تعارف کرائیں۔",
    "it": "Ciao Jarvis, presentati in una frase.",
    "pt": "Olá Jarvis, apresente-se em uma frase.",
    "ru": "Привет, Jarvis, представься одним предложением.",
    "ar": "مرحبا Jarvis، عرّف بنفسك في جملة واحدة.",
}

all_passed = True
for expected_language in settings["languages"]:
    prompt = TESTS[expected_language]
    language = detect_text_language(prompt, settings["languages"])
    print(f"\nYou ({language}): {prompt}")
    if language != expected_language:
        print(f"  NOTE: typed-language detection said '{language}', expected "
              f"'{expected_language}'")
        all_passed = False
    start = time.time()
    status, reply = brain.ask(prompt, language, threading.Event(), on_token=lambda piece: None)
    seconds = time.time() - start
    brain.history.clear()   # keep each test independent

    if status != "ok":
        print(f"FAIL: {reply}")
        all_passed = False
        continue

    title = TITLES[language]
    title_used = title.lower() in reply.lower()
    expected = title_mode != "off"     # each test is a fresh conversation
    print(f"JARVIS: {reply}")
    print(f"  time: {seconds:.1f} s   title '{title}' used: {'yes' if title_used else 'no'}"
          f"   ({'correct' if title_used == expected else 'WRONG for this setting'})")
    if title_used != expected:
        all_passed = False

print("\nStage 1 check:", "PASSED" if all_passed else "finished with problems (see above)")

