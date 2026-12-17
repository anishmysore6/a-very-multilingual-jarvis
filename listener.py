"""
listener.py - Microphone, "Jarvis" wake word and Whisper speech recognition (Stage 2).

How it works, step by step:
  1. A background thread reads the microphone in small 30 ms blocks.
  2. A loudness detector (SpeechSegmenter) cuts the audio into separate
     spoken phrases. Silence is never transcribed.
  3. Each short phrase goes to a TINY Whisper model on this laptop. If the
     first words sound like "Jarvis", the wake word was heard. Nothing is sent
     to Gemma 4 at this point - the spec says not to.
  4. After a beep, the request is recorded until you stop talking, then the
     SMALL Whisper model turns it into text and picks English, Turkish or
     Spanish.
  5. The text goes back to the window, which sends it to Gemma 4.

Audio is never saved to disk; it only lives in memory while being processed.
"""

import difflib
import os
import re
import threading
import time
import warnings
from collections import deque
from pathlib import Path

import numpy as np

from config import DATA_DIR, LANGUAGES

# Hide harmless download warnings from the Hugging Face library on Windows
# ("symlinks", "unauthenticated requests"). Must be set before it is imported.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")
warnings.filterwarnings("ignore", module="huggingface_hub")

SAMPLE_RATE = 16000                      # Whisper expects 16 kHz audio
BLOCK_SECONDS = 0.03                     # read the mic 30 ms at a time
BLOCK = int(SAMPLE_RATE * BLOCK_SECONDS)
SUPPORTED_LANGUAGES = tuple(LANGUAGES)    # all languages Jarvis knows (config.py)
WAKE_WORD = "jarvis"
# A hint given to Whisper so it expects the name "Jarvis" instead of
# guessing a common word that sounds similar (like "Service").
WAKE_PROMPT = "Jarvis."
MODELS_DIR = DATA_DIR / "models" / "whisper"   # Whisper models are stored here


# ---------------------------------------------------------------------------
# Wake word matching
# ---------------------------------------------------------------------------
def is_wake_word(word, index, aliases=()):
    """Does this word (at this position) sound like "Jarvis"?
    Whisper often hears it as "Javis", "Jervis" or "Charvis", so any word at
    least 75% similar counts. aliases are extra words from settings.json that
    Whisper uses for YOUR voice (e.g. "service"); being ordinary words, they
    only count as the FIRST word."""
    word = word.lower()
    if word.startswith("jarv") or difflib.SequenceMatcher(None, word, WAKE_WORD).ratio() >= 0.75:
        return True
    return index == 0 and word in aliases


def find_wake_word(text, aliases=()):
    """
    Return the (start, end) position of "Jarvis" within the first two words
    of text, or None. "Hey Jarvis" works; "I told Jarvis..." doesn't.
    """
    for index, match in enumerate(re.finditer(r"\w+", text)):
        if index > 1:
            break
        if is_wake_word(match.group(), index, aliases):
            return match.span()
    return None


def wake_word_end_time(words, aliases=()):
    """From Whisper's word timings [(word, start, end), ...], return when
    "Jarvis" ENDS in seconds, or None. Used to cut "Jarvis" off the audio
    before Whisper guesses the language of the rest."""
    position = 0
    for word, _start, end in words:
        cleaned = re.sub(r"\W", "", word)
        if not cleaned:
            continue
        if position > 1:
            break
        if is_wake_word(cleaned, position, aliases):
            return end
        position += 1
    return None


def strip_wake_word(text, aliases=()):
    """'Jarvis, what time is it?' -> 'what time is it?'"""
    span = find_wake_word(text, aliases)
    if span is None:
        return text.strip()
    rest = text[span[1]:].lstrip(" ,.!-").strip()
    return rest if re.search(r"\w", rest) else ""   # "Jarvis?" -> nothing left


# ---------------------------------------------------------------------------
# Whisper helpers (also used by check_voice.py)
# ---------------------------------------------------------------------------
gpu_problem = None   # why the GPU couldn't be used (shown in the window), if it failed


def _add_nvidia_dll_folders():
    """
    The pip packages nvidia-cublas-cu12 and nvidia-cudnn-cu12 put their DLL
    files in site-packages/nvidia/<name>/bin. Windows doesn't look there on
    its own, so we add those folders to the search path.
    """
    try:
        import nvidia
    except ImportError:
        return
    for base in list(getattr(nvidia, "__path__", [])):
        for name in ("cublas", "cudnn", "cuda_runtime", "cuda_nvrtc"):
            folder = Path(base) / name / "bin"
            if folder.is_dir():
                os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
                if hasattr(os, "add_dll_directory"):
                    os.add_dll_directory(str(folder))


def _warm_up(model):
    """Run one tiny transcription. On the GPU this is where missing NVIDIA
    files show up, so a failure here means 'use the CPU instead'. It also
    makes the first real request faster."""
    segments, _ = model.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), language="en")
    list(segments)   # transcription only really runs when we read the results


def load_whisper(size, device="auto"):
    """
    Load and test a Whisper model.

    device: "auto" = GPU if it works, else CPU;  "cuda" = GPU (falls back to
    CPU if it fails);  "cpu" = CPU only.

    Uses the copy in jarvis_data/models/whisper if it is there (works offline);
    otherwise downloads it once (needs internet).
    Returns (model, device_actually_used).
    """
    global gpu_problem
    from faster_whisper import WhisperModel

    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    candidates = ["cpu"]
    if device in ("auto", "cuda"):
        _add_nvidia_dll_folders()
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                candidates = ["cuda", "cpu"]
            else:
                gpu_problem = "no CUDA GPU detected"
        except Exception as error:
            gpu_problem = str(error)

    last_error = None
    for dev in candidates:
        # int8 on the CPU; int8_float16 on the GPU (fast, uses little VRAM).
        compute_type = "int8_float16" if dev == "cuda" else "int8"
        model = None
        for local_only in (True, False):     # try the saved copy first
            try:
                model = WhisperModel(size, device=dev, compute_type=compute_type,
                                     download_root=str(MODELS_DIR),
                                     local_files_only=local_only)
                break
            except Exception as error:
                last_error = error
        if model is None:
            if dev == "cuda":
                gpu_problem = str(last_error)
            continue
        try:
            _warm_up(model)
        except Exception as error:
            last_error = error
            if dev == "cuda":
                gpu_problem = str(error)     # e.g. "cublas64_12.dll is not found"
            continue
        model.jarvis_device = dev            # remembered for transcribe_with_language
        return model, dev
    raise RuntimeError(f"could not load Whisper '{size}': {last_error}")


# If Whisper gives the language you were just using at least this chance,
# Jarvis keeps that language (accents often make Whisper lean to English).
STICKY_LANGUAGE_CHANCE = 0.2


def transcribe_with_language(model, audio, prompt=None, languages=SUPPORTED_LANGUAGES,
                             forced=None, previous=None):
    """
    Turn audio into text in one of Jarvis's languages. Returns (text, language).

    forced:   a language code from the HEAR button; Whisper is TOLD the language,
              so it can't mistake it (most reliable).
    previous: the language of the conversation so far; kept if Whisper thinks
              it's reasonably likely (STICKY_LANGUAGE_CHANCE).
    Otherwise Whisper guesses. If it picks a language that isn't switched on
    (e.g. Azerbaijani for Turkish, Urdu for Hindi), the most likely of OUR
    languages is used. Either way the audio is then transcribed in that language.
    prompt is an optional hint (WAKE_PROMPT when the audio starts with "Jarvis").
    """
    # The GPU is fast enough for the more careful beam search (5 guesses at
    # once). On the CPU, 1 guess is about twice as fast with similar results.
    beam_size = 5 if getattr(model, "jarvis_device", "cpu") == "cuda" else 1
    options = dict(beam_size=beam_size, vad_filter=True,
                   condition_on_previous_text=False, initial_prompt=prompt)

    if forced in languages:
        segments, info = model.transcribe(audio, language=forced, **options)
        language = forced
    else:
        segments, info = model.transcribe(audio, **options)
        chances = dict(info.all_language_probs or [])
        language = info.language
        # (Never sticks to English: accents already pull Whisper toward English.)
        if previous in languages and previous not in ("en", language) and \
                chances.get(previous, 0.0) >= STICKY_LANGUAGE_CHANCE:
            language = previous
        elif language not in languages:
            language = max(languages, key=lambda code: chances.get(code, 0.0))
        if language != info.language:
            segments, info = model.transcribe(audio, language=language, **options)

    joiner = "" if language in ("zh", "ja") else " "     # no spaces in Chinese/Japanese
    text = joiner.join(segment.text.strip() for segment in segments).strip()
    return text, language


def quick_transcribe(model, audio):
    """Fast, rough English transcription - only used to spot the wake word.
    Returns (text, words) where words = [(word, start_seconds, end_seconds)]."""
    segments, _ = model.transcribe(audio, language="en", beam_size=1,
                                   condition_on_previous_text=False,
                                   word_timestamps=True,
                                   initial_prompt=WAKE_PROMPT)
    texts, words = [], []
    for segment in segments:
        texts.append(segment.text.strip())
        for word in (segment.words or []):
            words.append((word.word, word.start, word.end))
    return " ".join(texts).strip(), words


# ---------------------------------------------------------------------------
# Cutting the microphone stream into phrases
# ---------------------------------------------------------------------------
class SpeechSegmenter:
    """
    Feed it 30 ms blocks of audio with add(). It returns a finished phrase
    (one numpy array) when someone has spoken and then gone quiet, else None.

    "Loud" means louder than both min_level and 3x the background noise,
    which it keeps measuring while nobody is talking.
    """

    def __init__(self, min_level, end_silence, max_length, pre_roll=0.3):
        self.min_level = min_level
        self.end_blocks = int(end_silence / BLOCK_SECONDS)   # quiet time that ends a phrase
        self.max_blocks = int(max_length / BLOCK_SECONDS)    # longest phrase allowed
        self.pre_roll = deque(maxlen=int(pre_roll / BLOCK_SECONDS))  # audio just before speech
        self.noise = min_level / 3
        self.reset()

    def reset(self):
        self.blocks = []
        self.in_speech = False
        self.silent_blocks = 0
        self.loud_blocks = 0

    def threshold(self):
        return max(self.noise * 3.0, self.min_level)

    def add(self, block):
        level = float(np.sqrt(np.mean(block ** 2)))   # loudness (RMS)
        loud = level > self.threshold()

        if not self.in_speech:
            if loud:
                # Speech started. Keep the bit just before it so the first
                # sound ("J") isn't cut off.
                self.in_speech = True
                self.blocks = list(self.pre_roll) + [block]
                self.silent_blocks = 0
                self.loud_blocks = 1
            else:
                self.noise = 0.95 * self.noise + 0.05 * level   # learn background noise
                self.pre_roll.append(block)
            return None

        self.blocks.append(block)
        if loud:
            self.silent_blocks = 0
            self.loud_blocks += 1
        else:
            self.silent_blocks += 1

        if self.silent_blocks >= self.end_blocks or len(self.blocks) >= self.max_blocks:
            audio = np.concatenate(self.blocks)
            long_enough = self.loud_blocks * BLOCK_SECONDS >= 0.25   # ignore clicks and taps
            self.reset()
            self.pre_roll.clear()
            return audio if long_enough else None
        return None


# ---------------------------------------------------------------------------
# The background listener
# ---------------------------------------------------------------------------
class VoiceListener:
    """
    Owns the microphone. Only this thread ever opens it, so two recordings
    can never happen at the same time.

    It talks to the window only through emit(kind, data). Events:
      voice_info, voice_ready, mic, wake, transcribing, heard, voice_end,
      wake_disabled
    """

    def __init__(self, settings, emit, is_busy, cancel_event):
        self.settings = settings
        self.emit = emit                  # function(kind, data) -> window
        self.is_busy = is_busy            # function() -> True while Jarvis is working
        self.cancel_event = cancel_event  # set by the Stop button

        self.min_level = float(settings.get("mic_min_level", 0.008))
        self.wake_size = settings.get("wake_model", "base")
        self.aliases = tuple(w.lower() for w in settings.get("wake_word_aliases", []))
        self.languages = tuple(settings.get("languages", SUPPORTED_LANGUAGES))
        self.forced_language = None       # set by the HEAR button (None = auto)
        self.last_language = None         # language of the conversation so far
        self.wake_enabled = False
        self.manual_request = threading.Event()   # set by the Talk button
        self.shutdown_event = threading.Event()

        self.stream = None
        self.stream_rate = SAMPLE_RATE
        self.level = 0.0                  # current microphone loudness (read by the HUD)
        self.mic_state = None
        self.wake_model = None
        self.main_model = None
        self.wake_segmenter = SpeechSegmenter(self.min_level, end_silence=0.5, max_length=6.0)

        self.thread = threading.Thread(target=self._run, daemon=True)

    # --- Called from the window ----------------------------------------
    def start(self):
        self.thread.start()

    def set_wake_enabled(self, enabled):
        self.wake_enabled = enabled

    def request_manual(self):
        self.manual_request.set()

    def shutdown(self):
        self.shutdown_event.set()

    # --- Main loop --------------------------------------------------------
    def _run(self):
        if not self._load_models():
            return
        while not self.shutdown_event.is_set():
            try:
                if self.manual_request.is_set():
                    self.manual_request.clear()
                    self._handle_request()
                elif self.wake_enabled:
                    self._wake_step()
                else:
                    self._close_stream()          # wake word off: release the mic
                    self._set_mic("Off")
                    time.sleep(0.1)
            except Exception as error:
                # e.g. microphone unplugged. Report it, turn the wake word
                # off so we don't repeat the error forever, and keep running.
                self._close_stream()
                self.wake_enabled = False
                self._set_mic("Error")
                self.emit("voice_info", (False, f"Microphone problem: {error}"))
                self.emit("wake_disabled", None)
                time.sleep(1)
        self._close_stream()

    def _load_models(self):
        try:
            import faster_whisper  # noqa: F401
            import sounddevice     # noqa: F401
        except ImportError as error:
            self.emit("voice_ready", (False, f"Voice is off: the '{error.name}' package is "
                                             f"missing. In PyCharm's terminal run: "
                                             f"pip install -r requirements.txt"))
            return False

        device = self.settings.get("whisper_device", "auto")
        size = self.settings.get("whisper_model", "small")
        self.emit("voice_info", (True, "Loading speech recognition. If a Whisper model isn't "
                                       "downloaded yet, this takes a few minutes the first "
                                       "time..."))
        try:
            self.wake_model, _ = load_whisper(self.wake_size, device)
            self.main_model, used = load_whisper(size, device)
        except Exception as error:
            self.emit("voice_ready", (False, f"Speech recognition could not start: {error}"))
            return False
        if device != "cpu" and used == "cpu" and gpu_problem:
            self.emit("voice_info", (False, f"GPU not used for Whisper, so it runs on the "
                                            f"slower CPU. Reason: {gpu_problem}  "
                                            f"(See README: 'Faster speech on the GPU')"))
        self.emit("voice_ready", (True, f"Speech recognition ready: Whisper {self.wake_size} "
                                        f"(wake word) + {size} (requests), running on "
                                        f"{'GPU' if used == 'cuda' else 'CPU'}."))
        return True

    # --- Wake word ----------------------------------------------------------
    def _wake_step(self):
        self._open_stream()
        block = self._read_block()      # keep reading so audio never piles up

        if self.is_busy():
            self._set_mic("Paused while Jarvis is busy")
            self.wake_segmenter.reset()
            return

        self._set_mic("Listening for 'Jarvis'")
        audio = self.wake_segmenter.add(block)
        if audio is None:
            return

        text, words = quick_transcribe(self.wake_model, audio)
        span = find_wake_word(text, self.aliases)
        if span is None or self.is_busy():
            return

        self.cancel_event.clear()
        self.emit("wake", None)
        words_after = text[span[1]:].strip(" ,.!?").split()
        if len(words_after) >= 2:
            # Request said in the same breath: "Jarvis, what time is it?"
            # Cut "Jarvis" off first: it's an English word and would make
            # Whisper think the whole request is English.
            end = wake_word_end_time(words, self.aliases)
            cut = int((end + 0.05) * SAMPLE_RATE) if end else 0
            if end and len(audio) - cut > int(0.4 * SAMPLE_RATE):
                self._handle_request(audio_already=audio[cut:], wake_removed=True)
            else:
                self._handle_request(audio_already=audio)
        else:
            self._handle_request()

    # --- Recording and understanding a request --------------------------
    def _handle_request(self, audio_already=None, wake_removed=False):
        """Record (unless audio is given), transcribe, and send the result to the window."""
        try:
            if audio_already is None:
                audio = self._record_request()
                if audio is None:
                    return              # _record_request already told the window why
            else:
                audio = audio_already

            if self.cancel_event.is_set():
                self.emit("voice_end", ("cancelled", ""))
                return

            self._set_mic("Processing what you said")
            self.emit("transcribing", None)
            started = time.time()
            choice = dict(languages=self.languages, forced=self.forced_language,
                          previous=self.last_language)
            if audio_already is not None and not wake_removed:
                # The audio still starts with "Jarvis", so give Whisper the hint.
                text, language = transcribe_with_language(self.main_model, audio,
                                                          prompt=WAKE_PROMPT, **choice)
            else:
                text, language = transcribe_with_language(self.main_model, audio, **choice)
            if audio_already is not None:
                text = strip_wake_word(text, self.aliases)

            if self.cancel_event.is_set():
                self.emit("voice_end", ("cancelled", ""))
            elif not text:
                self.emit("voice_end", ("nothing", ""))
            else:
                self.emit("heard", (text, language, time.time() - started))
        except Exception as error:
            self._close_stream()
            self.emit("voice_end", ("error", f"Microphone or speech recognition problem: {error}"))

    def _record_request(self):
        """Beep, then record until the user stops talking. Returns audio or None."""
        self._open_stream()
        self._set_mic("Recording your request")
        self._beep()
        for _ in range(int(0.25 / BLOCK_SECONDS)):     # drop the sound of the beep
            self._read_block()

        # 0.8 s of quiet means you've finished (shorter = faster, but may cut
        # you off if you pause mid-sentence).
        segmenter = SpeechSegmenter(self.min_level, end_silence=0.8, max_length=15.0)
        segmenter.noise = self.wake_segmenter.noise   # reuse the room-noise estimate
        waited = 0.0
        while True:
            if self.cancel_event.is_set() or self.shutdown_event.is_set():
                self.emit("voice_end", ("cancelled", ""))
                return None
            audio = segmenter.add(self._read_block())
            if audio is not None:
                return audio
            if not segmenter.in_speech:
                waited += BLOCK_SECONDS
                if waited > 6.0:                       # nobody spoke
                    self.emit("voice_end", ("nothing", ""))
                    return None

    # --- Microphone access ----------------------------------------------
    def _open_stream(self):
        if self.stream is not None:
            return
        import sounddevice as sd
        try:
            stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                    blocksize=BLOCK)
            rate = SAMPLE_RATE
        except Exception:
            # Some microphones refuse 16 kHz; use their own rate and convert.
            rate = int(sd.query_devices(kind="input")["default_samplerate"])
            stream = sd.InputStream(samplerate=rate, channels=1, dtype="float32",
                                    blocksize=int(rate * BLOCK_SECONDS))
        stream.start()
        self.stream, self.stream_rate = stream, rate

    def _read_block(self):
        frames = int(self.stream_rate * BLOCK_SECONDS)
        data, _overflowed = self.stream.read(frames)
        block = data[:, 0].copy()
        self.level = float(np.sqrt(np.mean(block ** 2)))   # live loudness for the HUD
        if self.stream_rate != SAMPLE_RATE:                 # convert to 16 kHz
            count = int(round(len(block) * SAMPLE_RATE / self.stream_rate))
            block = np.interp(np.linspace(0, len(block) - 1, count),
                              np.arange(len(block)), block).astype(np.float32)
        return block

    def _close_stream(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        self.level = 0.0

    def _set_mic(self, state):
        if state != self.mic_state:          # only tell the window when it changes
            self.mic_state = state
            self.emit("mic", state)

    @staticmethod
    def _beep():
        try:
            import winsound
            winsound.Beep(880, 120)          # short "I'm listening" beep (Windows)
        except Exception:
            pass

