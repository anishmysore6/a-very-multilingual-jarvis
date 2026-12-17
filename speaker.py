"""
speaker.py - Jarvis speaks out loud with Piper voices.

How it works:
  1. At startup, a background thread loads one Piper voice for each language
     switched on in settings.json. The first time, voices are downloaded into
     jarvis_data/models/piper/ (about 60 MB each). After that: offline.
  2. While Gemma 4 is still writing its reply, the window passes the text to
     a SentenceBuffer. Each time a full sentence is ready, it is queued here.
  3. This thread turns each sentence into audio and plays it, one after
     another. So Jarvis starts talking after the FIRST sentence instead of
     waiting for the whole reply.
  4. stop() silences Jarvis immediately (the Stop button).

If a language has no working voice, replies in that language are shown as
text only (an English voice can't read Hindi or Japanese letters).

Audio is played straight from memory; nothing is saved to disk.
"""

import os
import queue
import re
import threading
import time
import warnings

import numpy as np

from config import DATA_DIR, LANGUAGE_NAMES_FOR_MODEL

# Hide harmless Hugging Face download warnings on Windows.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")
warnings.filterwarnings("ignore", module="huggingface_hub")

PIPER_DIR = DATA_DIR / "models" / "piper"
VOICE_REPO = "rhasspy/piper-voices"        # official Piper voices on Hugging Face

# Voices to try for each language, best first. If one can't be loaded, the
# next is tried. A voice from another repo is written "name@owner/repo".
# The first choice can be changed in settings.json ("piper_voices").
VOICE_CHOICES = {
    "en": ["en_GB-alan-medium", "en_GB-northern_english_male-medium", "en_US-ryan-medium"],
    "tr": ["tr_TR-fahrettin-medium", "tr_TR-dfki-medium", "tr_TR-fettah-medium"],
    "es": ["es_ES-davefx-medium", "es_MX-ald-medium"],
    "hi": ["hi_IN-pratham-medium", "hi_IN-rohan-medium", "hi_IN-priyamvada-medium"],
    "bn": [],                                   # [] = found automatically (discover_voices)
    "mr": [],
    "te": [],
    "ta": ["ta_IN-rasa_male-medium@tinisoft/piper-ta_IN-rasa_male-medium",
           "ta_IN-rasa_female-medium@tinisoft/piper-ta_IN-rasa_female-medium"],
    "ml": [],
    "kn": ["kn_IN-syspin_male-medium@micahchoo/piper-kn",
           "kn_IN-syspin_male-medium@micaha/piper-kn"],
    "gu": [],
    "pa": [],
    "ur": [],
    "fr": ["fr_FR-siwis-medium", "fr_FR-tom-medium", "fr_FR-upmc-medium"],
    "de": ["de_DE-thorsten-medium", "de_DE-karlsson-low"],
    "it": ["it_IT-paola-medium", "it_IT-riccardo-x_low"],
    "pt": ["pt_BR-faber-medium", "pt_PT-tugão-medium"],
    "ru": ["ru_RU-dmitri-medium", "ru_RU-irina-medium", "ru_RU-denis-medium"],
    "ar": ["ar_JO-kareem-medium", "ar_JO-kareem-low"],
    "zh": ["zh_CN-huayan-medium", "zh_CN-huayan-x_low"],
    "ja": [],
}

# Languages with no offline Piper voice anywhere (yet): Jarvis understands and
# answers them, but as text only. Nothing is downloaded for them.
NO_VOICE_EXISTS = {"gu", "pa"}

# A short word in each language, used to test that a voice really works.
TEST_WORDS = {"en": "OK", "tr": "Tamam", "es": "Vale", "hi": "ठीक है", "bn": "ঠিক আছে",
              "mr": "ठीक आहे", "te": "సరే", "ta": "சரி", "ml": "ശരി", "kn": "ಸರಿ",
              "ur": "ٹھیک ہے", "fr": "D'accord", "de": "Okay", "it": "Va bene",
              "pt": "Tudo bem", "ru": "Хорошо", "ar": "حسنا", "zh": "好的", "ja": "はい"}

# Extra packages some voices need (shown if loading fails because of them).
EXTRA_HINTS = {"pyopenjtalk": 'pip install "piper-tts[ja]"',
               "g2pw": 'pip install "piper-tts[zh]"'}


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------
class SentenceBuffer:
    """
    Collects streamed text and hands back complete sentences.

        buf.add("Your Majesty, it is ")   -> []
        buf.add("noon. The weather")      -> ["Your Majesty, it is noon."]
        buf.flush()                       -> ["The weather"]

    A sentence ends at . ! ? or ... FOLLOWED BY A SPACE (so "3.5" is not
    split), or at Chinese/Japanese 。！？ and the Hindi full stop । (these
    languages don't put a space after a sentence).
    """

    END = re.compile(r"[.!?…]+[\"')\]»]*\s+|[。！？।؟۔]+[」』\"')]*\s*")

    def __init__(self):
        self.text = ""

    def add(self, piece):
        self.text += piece
        sentences = []
        while True:
            match = self.END.search(self.text)
            if not match:
                break
            sentence = self.text[:match.end()].strip()
            self.text = self.text[match.end():]
            if sentence:
                sentences.append(sentence)
        return sentences

    def flush(self):
        rest, self.text = self.text.strip(), ""
        return [rest] if rest else []


EMOJI = re.compile("[☀-➿︀-️\U0001F000-\U0001FAFF]")


def clean_for_speech(text):
    """Remove things that sound bad when read aloud: markdown symbols,
    emojis and web addresses. (Letters of every language are kept.)"""
    text = re.sub(r"https?://\S+", "link", text)
    text = re.sub(r"[*_#`>|~]", "", text)
    text = EMOJI.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------------
# Finding and downloading voices
# ---------------------------------------------------------------------------
def split_spec(spec):
    """'kn_IN-syspin_male-medium@micahchoo/piper-kn' -> ('kn_IN-syspin_male-medium',
    'micahchoo/piper-kn');  'en_GB-alan-medium' -> ('en_GB-alan-medium', VOICE_REPO)"""
    name, _, repo = spec.partition("@")
    return name.strip(), (repo.strip() or VOICE_REPO)


def official_path(voice_name):
    """'en_GB-alan-medium' -> 'en/en_GB/alan/medium/en_GB-alan-medium.onnx'
    (where the official Piper repo keeps it)."""
    code, rest = voice_name.split("-", 1)          # 'en_GB', 'alan-medium'
    speaker, quality = rest.rsplit("-", 1)         # 'alan', 'medium'
    family = code.split("_")[0]                    # 'en'
    return f"{family}/{code}/{speaker}/{quality}/{voice_name}.onnx"


def find_local_file(voice_name):
    """Return an already-downloaded .onnx (with its .json) for voice_name, or None."""
    if not PIPER_DIR.exists():
        return None
    for path in PIPER_DIR.rglob(f"{voice_name}.onnx"):
        if path.with_name(path.name + ".json").exists():
            return path
    return None


def find_any_local_voice(language):
    """Any downloaded voice for this language (works offline). Voice names start
    with the language code, e.g. 'te_IN-...' for Telugu."""
    if not PIPER_DIR.exists():
        return None
    for path in sorted(PIPER_DIR.rglob("*.onnx")):
        if path.name.startswith(f"{language}_") and path.with_name(path.name + ".json").exists():
            return path
    return None


def get_voice_file(spec):
    """Return the local .onnx path for a voice spec, downloading it once if needed."""
    name, repo = split_spec(spec)
    local = find_local_file(name)
    if local:
        return local                                # already here: works offline

    from huggingface_hub import hf_hub_download, list_repo_files
    if repo == VOICE_REPO:
        folder, repo_path = PIPER_DIR, official_path(name)
    else:
        # Community voice: find where in that repo the file is.
        folder = PIPER_DIR / "community" / repo.replace("/", "__")
        matches = [f for f in list_repo_files(repo) if f.endswith(f"{name}.onnx")]
        if not matches:
            raise FileNotFoundError(f"{name}.onnx not found in {repo}")
        repo_path = matches[0]
    folder.mkdir(parents=True, exist_ok=True)
    model = hf_hub_download(repo, repo_path, local_dir=str(folder))
    hf_hub_download(repo, repo_path + ".json", local_dir=str(folder))
    return model if isinstance(model, str) and model else folder / repo_path


def discover_voices(language):
    """Ask the official repo which voices exist for a language (needs internet).
    The repo keeps them in a folder named after the language, e.g. 'te/...'.
    Medium quality first: good sound at a reasonable size."""
    from huggingface_hub import list_repo_files
    names = [path.rsplit("/", 1)[-1][:-len(".onnx")] for path in list_repo_files(VOICE_REPO)
             if path.startswith(f"{language}/") and path.endswith(".onnx")]
    order = {"medium": 0, "high": 1, "low": 2, "x_low": 3}
    return sorted(set(names), key=lambda n: (order.get(n.rsplit("-", 1)[-1], 9), n))


def synthesize(voice, text):
    """Turn text into audio with a Piper voice. Returns (float32 array, sample_rate)."""
    rate = voice.config.sample_rate
    parts = []
    for chunk in voice.synthesize(text):
        if hasattr(chunk, "audio_float_array"):
            parts.append(np.asarray(chunk.audio_float_array, dtype=np.float32))
        else:
            parts.append(np.frombuffer(chunk.audio_int16_bytes, dtype=np.int16)
                         .astype(np.float32) / 32768.0)
        rate = getattr(chunk, "sample_rate", rate)
    audio = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
    return audio, rate


def explain(error):
    """Turn a loading error into a short message with the fix, if we know it."""
    text = str(error)
    for package, command in EXTRA_HINTS.items():
        if package in text.lower():
            return f"needs an extra package. In PyCharm's terminal run: {command}"
    return text[:160]


# ---------------------------------------------------------------------------
# The speaking thread
# ---------------------------------------------------------------------------
class Speaker:
    """
    Talks to the window only through emit(kind, data). Events:
      speech_info  (ok, message)   progress or a problem
      speech_ready (ok, message)   voices loaded (or not)
      speech_done  generation      finished everything queued for this reply
    """

    def __init__(self, settings, emit):
        self.emit = emit
        self.languages = [code for code in settings.get("languages", ["en"])
                          if code in VOICE_CHOICES]
        chosen = settings.get("piper_voices", {})
        # For each language: the voice picked in settings.json first, then the
        # built-in backups.
        self.choices = {}
        for language in self.languages:
            first = (chosen.get(language) or "").strip()
            self.choices[language] = ([first] if first else []) + \
                [spec for spec in VOICE_CHOICES[language] if spec != first]
        self.voices = {}          # language -> loaded PiperVoice
        self.voice_names = {}     # language -> voice name (shown in the window)
        self.ready = False        # True once at least one voice works
        self.loading = True       # False once every language has been tried
        self.queue = queue.Queue()
        self.generation = 0       # goes up on stop(); older queued sentences are dropped
        self.thread = threading.Thread(target=self._run, daemon=True)

    # --- Called from the window ----------------------------------------
    def start(self):
        self.thread.start()

    def can_speak(self, language):
        return language in self.voices

    def say(self, text, language):
        """Queue one sentence to be spoken."""
        text = clean_for_speech(text)
        if text:
            self.queue.put((self.generation, "say", text, language))

    def finish(self):
        """Mark the end of a reply; speech_done is sent once it has all been spoken."""
        self.queue.put((self.generation, "end", None, None))

    def stop(self):
        """Stop talking right now and forget anything still queued."""
        self.generation += 1
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass

    # --- Background thread ---------------------------------------------
    def _run(self):
        # Voices load in their own thread, so sentences can be spoken in a
        # language that's ready while the others are still downloading.
        threading.Thread(target=self._load_voices, daemon=True).start()
        while True:
            generation, kind, text, language = self.queue.get()
            if generation != self.generation:
                continue                         # stopped: skip old sentences
            if kind == "end":
                self.emit("speech_done", generation)
                continue
            voice = self.voices.get(language)
            if voice is None:
                continue          # no voice (yet) for this language: text only
            try:
                audio, rate = synthesize(voice, text)
                if generation == self.generation and len(audio):
                    self._play(audio, rate, generation)
            except Exception as error:
                self.emit("speech_info", (False, f"Could not speak a sentence: {error}"))

    def _try_load(self, PiperVoice, language, path):
        voice = PiperVoice.load(str(path))
        synthesize(voice, TEST_WORDS.get(language, "OK"))   # quick test that it works
        self.voices[language] = voice
        self.voice_names[language] = os.path.basename(str(path))[:-len(".onnx")]

    def _load_language(self, PiperVoice, language):
        """Load one language's voice. Returns None, or a short problem description."""
        if language in NO_VOICE_EXISTS and not find_any_local_voice(language):
            return "no offline voice exists for this language yet"
        errors = []
        # 1. Preferred voices that are already downloaded (no internet needed).
        for spec in self.choices[language]:
            path = find_local_file(split_spec(spec)[0])
            if path:
                try:
                    self._try_load(PiperVoice, language, path)
                    return None
                except Exception as error:
                    errors.append(explain(error))
        # 2. Any other downloaded voice for this language.
        path = find_any_local_voice(language)
        if path:
            try:
                self._try_load(PiperVoice, language, path)
                return None
            except Exception as error:
                errors.append(explain(error))
        # 3. Download the preferred voices, then 4. look for any official voice.
        name = LANGUAGE_NAMES_FOR_MODEL[language].split(",")[0]
        self.emit("speech_info", (True, f"Downloading the {name} voice (about 60 MB, once)..."))
        candidates = list(self.choices[language])
        try:
            candidates += [v for v in discover_voices(language) if v not in candidates][:3]
        except Exception:
            pass                                    # offline: just use the list above
        for spec in candidates:
            try:
                self._try_load(PiperVoice, language, get_voice_file(spec))
                return None
            except Exception as error:
                errors.append(explain(error))
        return errors[-1] if errors else "no voice found for this language"

    def _load_voices(self):
        try:
            from piper import PiperVoice
            import sounddevice  # noqa: F401
        except ImportError as error:
            self.emit("speech_ready", (False, f"Jarvis can't speak: the '{error.name}' package "
                                              f"is missing. In PyCharm's terminal run: "
                                              f"pip install -r requirements.txt"))
            return

        self.emit("speech_info", (True, f"Loading Piper voices for {len(self.languages)} "
                                        f"languages, English first..."))
        # English first, so Jarvis can talk as soon as possible.
        order = sorted(self.languages, key=lambda code: code != "en")
        problems = []
        for language in order:
            problem = self._load_language(PiperVoice, language)
            name = LANGUAGE_NAMES_FOR_MODEL[language].split(",")[0]
            if problem and language in NO_VOICE_EXISTS:
                # Expected, not an error: shown as a gray note.
                self.emit("speech_info", (True, f"{name}: no offline voice exists yet, so "
                                                f"{name} replies are text only."))
            elif problem:
                problems.append(f"{language}: {problem}")
                self.emit("speech_info", (False, f"No {name} voice ({problem}); "
                                                 f"{name} replies will be text only."))
            elif not self.ready:
                # The first working voice: Jarvis can speak from now on.
                self.ready = True
                self.emit("speech_ready", (True, f"{name} voice ready "
                                                 f"({self.voice_names[language]}). Jarvis "
                                                 f"can talk now; other languages keep loading."))
            else:
                self.emit("speech_info", (True, f"{name} voice ready "
                                                f"({self.voice_names[language]})."))
        self.loading = False

        if not self.ready:
            self.emit("speech_ready", (False, "No Piper voice could be loaded: "
                                              + "; ".join(problems)))
            return
        self.emit("speech_info", (not problems,
                                  f"All voices loaded: {len(self.voices)} of "
                                  f"{len(self.languages)} languages can speak."))

    def _play(self, audio, rate, generation):
        """Play audio, checking about 50 times a second whether Stop was pressed."""
        import sounddevice as sd
        sd.play(audio, rate)
        end_time = time.time() + len(audio) / rate
        while time.time() < end_time:
            if generation != self.generation:
                sd.stop()
                return
            time.sleep(0.02)
        time.sleep(0.05)       # tiny pause between sentences

