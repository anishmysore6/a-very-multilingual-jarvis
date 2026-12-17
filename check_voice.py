"""
check_voice.py - Test the microphone and Whisper WITHOUT the window.

Run this before using voice in main.py. Each round it:
  1. records 5 seconds from your microphone,
  2. measures how loud your voice and the background are,
  3. checks whether it heard the wake word "Jarvis",
  4. transcribes what you said and shows the detected language.

Nothing is saved to disk.
"""

import sys
import time

try:
    import numpy as np
    import sounddevice as sd
    import faster_whisper  # noqa: F401
except ImportError as error:
    print(f"FAIL: the '{error.name}' package is missing. In PyCharm's terminal run:")
    print("      pip install -r requirements.txt")
    sys.exit(1)

from config import LANGUAGE_NAMES, ensure_data_folders, load_settings
from listener import (SAMPLE_RATE, WAKE_PROMPT, find_wake_word, load_whisper,
                      quick_transcribe, strip_wake_word, transcribe_with_language,
                      wake_word_end_time)

ensure_data_folders()
settings, _ = load_settings()
aliases = tuple(w.lower() for w in settings["wake_word_aliases"])
wake_size = settings["wake_model"]

# --- Microphone -------------------------------------------------------------
try:
    mic = sd.query_devices(kind="input")
    print(f"Microphone: {mic['name']}")
except Exception as error:
    print(f"FAIL: no microphone found ({error}). Check Windows Settings > Privacy > Microphone.")
    sys.exit(1)

# --- Whisper models -----------------------------------------------------------
print("\nLoading Whisper (a model that isn't downloaded yet takes a few minutes)...")
start = time.time()
wake_model, _ = load_whisper(wake_size, settings["whisper_device"])
main_model, device = load_whisper(settings["whisper_model"], settings["whisper_device"])
print(f"OK: Whisper {wake_size} (wake word) + {settings['whisper_model']} loaded on "
      f"{'GPU' if device == 'cuda' else 'CPU'} in {time.time() - start:.0f} s")
if device == "cpu" and settings["whisper_device"] != "cpu":
    import listener
    print(f"  GPU not used. Reason: {listener.gpu_problem}")
    print("  See README: 'Faster speech on the GPU'.")
print(f"Words accepted as 'Jarvis' besides close spellings: {list(aliases) or 'none'}")

# --- Test rounds --------------------------------------------------------------
print("\nTry sentences like:")
print("   Jarvis, what time is it?")
print("   Jarvis, bugün hava nasıl?")
print("   Jarvis, ¿qué puedes hacer?")
print("   Jarvis, आज मौसम कैसा है?        (Hindi)")
print("   Jarvis, quelle heure est-il ?   (French)")
print("   Jarvis, wie spät ist es?        (German)")
print("   Jarvis, 今天天气怎么样？          (Chinese)")
print("   Jarvis, 今日は何曜日ですか？      (Japanese)")
print("   Jarvis, ಇವತ್ತು ಹವಾಮಾನ ಹೇಗಿದೆ?    (Kannada)")
print(f"Languages switched on: {', '.join(settings['languages'])}")

while True:
    answer = input("\nPress Enter to record 5 seconds (or type q to quit): ").strip().lower()
    if answer == "q":
        break

    print("Recording... speak now")
    try:
        audio = sd.rec(int(5 * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="float32")
        sd.wait()
    except Exception as error:
        print(f"FAIL: could not record ({error})")
        continue
    audio = audio[:, 0]
    print("Done.")

    # Loudness: quietest 20% of 30 ms blocks = background, loudest 10% = your voice.
    blocks = audio[: len(audio) // 480 * 480].reshape(-1, 480)
    levels = np.sort(np.sqrt(np.mean(blocks ** 2, axis=1)))
    background = float(np.mean(levels[: len(levels) // 5]))
    voice = float(np.mean(levels[-len(levels) // 10:]))
    print(f"Background level: {background:.4f}   Voice level: {voice:.4f}   "
          f"(current mic_min_level: {settings['mic_min_level']})")
    if voice < 0.01:
        print("  Your voice is very quiet. Speak closer, or raise the microphone volume "
              "in Windows Settings > System > Sound > Input.")
    suggested = round(max(background * 3, 0.008), 4)
    if suggested != settings["mic_min_level"]:
        print(f"  Suggested mic_min_level for this room: {suggested}")
    if suggested > voice / 2:
        print("  The background is almost as loud as your voice. Move somewhere quieter "
              "or speak closer to the microphone.")

    # Wake word (fast model, with the "Jarvis" hint)
    start = time.time()
    quick, words = quick_transcribe(wake_model, audio)
    wake = find_wake_word(quick, aliases) is not None
    print(f"Wake word check ({time.time() - start:.1f} s): heard \"{quick}\" -> "
          f"Jarvis {'DETECTED' if wake else 'not detected'}")
    if not wake and quick:
        first = quick.split()[0].strip(",.!?").lower()
        print(f"  If you DID say Jarvis and this keeps happening, add \"{first}\" to "
              f"wake_word_aliases in jarvis_data/settings.json")

    # Cut "Jarvis" off before guessing the language - same as main.py does it
    request = audio
    end = wake_word_end_time(words, aliases) if wake else None
    if end and len(audio) - int((end + 0.05) * SAMPLE_RATE) > int(0.4 * SAMPLE_RATE):
        request = audio[int((end + 0.05) * SAMPLE_RATE):]
        print(f"  Cut \"Jarvis\" off the first {end:.2f} s before guessing the language")

    # How sure is Whisper about the language? (top guesses among your languages)
    enabled = tuple(settings["languages"])
    _, info = main_model.transcribe(request, vad_filter=True)
    chances = dict(info.all_language_probs or [])
    top = sorted(enabled, key=lambda code: chances.get(code, 0.0), reverse=True)[:3]
    print("Whisper's language guesses: " + ", ".join(
        f"{LANGUAGE_NAMES[code]} {chances.get(code, 0.0):.0%}" for code in top))

    # Full request (main model) - same as main.py does it
    forced = settings.get("speech_language", "auto")
    forced = forced if forced in enabled else None
    start = time.time()
    text, language = transcribe_with_language(main_model, request,
                                              prompt=WAKE_PROMPT if (wake and request is audio) else None,
                                              languages=enabled, forced=forced)
    label = f" (HEAR is set to {LANGUAGE_NAMES[forced]})" if forced else ""
    print(f"Transcription ({time.time() - start:.1f} s): [{LANGUAGE_NAMES[language]}]{label} {text}")
    if wake:
        print(f"Request without the wake word: {strip_wake_word(text, aliases)}")

