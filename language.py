"""
language.py - Guess the language of TYPED text.

Spoken requests get their language from Whisper. For typed text we use two
simple, transparent rules:

  1. The writing system (script) settles most languages at once:
       Bengali, Gurmukhi (Punjabi), Gujarati, Tamil, Telugu, Kannada,
       Malayalam letters -> that language
       Devanagari -> Hindi or Marathi (decided by common words)
       Arabic letters -> Urdu if it has Urdu-only letters (ٹ ڈ ڑ ں ے ...), else Arabic
       Cyrillic -> Russian
       Hiragana/Katakana -> Japanese     Chinese characters only -> Chinese
  2. Latin-alphabet text gets points: special letters (ğ, ñ, ß, ã, è...) and
     common words ("merhaba", "hola", "bonjour", "danke", "ciao", "obrigado"...).
     The language with the most points wins; with fewer than 2 points it's English.
"""

import re

from config import LANGUAGES

# Scripts that belong to exactly one of our languages: (Unicode range, language).
SCRIPTS = [
    (r"[ঀ-৿]", "bn"),     # Bengali
    (r"[਀-੿]", "pa"),     # Gurmukhi (Punjabi)
    (r"[઀-૿]", "gu"),     # Gujarati
    (r"[஀-௿]", "ta"),     # Tamil
    (r"[ఀ-౿]", "te"),     # Telugu
    (r"[ಀ-೿]", "kn"),     # Kannada
    (r"[ഀ-ൿ]", "ml"),     # Malayalam
    (r"[Ѐ-ӿ]", "ru"),     # Cyrillic
]

# If a language isn't switched on, the closest one that is gets used.
CLOSEST = {"mr": "hi", "hi": "mr", "ur": "ar", "ar": "ur", "ja": "zh", "zh": "ja"}

# Hindi and Marathi share the Devanagari script, so we count common words.
HINDI_WORDS = {"है", "हैं", "क्या", "मुझे", "आप", "नहीं", "और", "का", "की", "के", "में", "यह",
               "वह", "मैं", "हूँ", "को", "से", "अपना", "बताओ", "खोलो", "कैसे", "था", "थी", "हम"}
MARATHI_WORDS = {"आहे", "आहेत", "काय", "मला", "तुम्ही", "तू", "नाही", "कसे", "कसा", "आणि",
                 "माझे", "माझा", "तुझी", "तुझा", "एका", "करून", "उघडा", "उघड", "सांग", "कोण",
                 "कुठे", "होते", "आम्ही", "मी"}

# Letters used in Urdu but not in Arabic.
URDU_LETTERS = set("ٹڈڑںےہکگیپچژ۔")

# Points for special letters (strong = only that language uses it).
LETTER_POINTS = {
    "tr": {**dict.fromkeys("ğĞıİşŞ", 2), **dict.fromkeys("çÇöÖüÜ", 1)},
    "es": {**dict.fromkeys("ñÑ¿¡", 3), **dict.fromkeys("áíóúÁÍÓÚ", 1)},
    "fr": {**dict.fromkeys("èêëîïœÿÈÊÎŒ", 2), **dict.fromkeys("éçàâôûùÉÇÀÂÔÛ", 1)},
    "de": {**dict.fromkeys("äÄß", 2), **dict.fromkeys("öÖüÜ", 1)},
    "it": {**dict.fromkeys("ìòÌÒ", 2), **dict.fromkeys("àèùé", 1)},
    "pt": {**dict.fromkeys("ãõÃÕ", 3), **dict.fromkeys("çâêôáéíóú", 1)},
}

# Common words (2 points each). Words that are also normal English words are
# left out, so English sentences don't get mistaken for something else.
WORDS = {
    "tr": {"merhaba", "selam", "nasılsın", "nasıl", "nedir", "ne", "bir", "ve", "bu", "şu",
           "için", "mı", "mi", "mu", "mü", "ben", "sen", "bana", "beni", "lütfen", "teşekkürler",
           "teşekkür", "saat", "kaç", "nerede", "neden", "evet", "hayır", "bugün", "yarın", "aç",
           "kapat", "listesi", "hatırlat", "hava"},
    "es": {"hola", "qué", "cómo", "el", "los", "las", "está", "por", "para", "una", "del",
           "gracias", "dime", "cuál", "cuánto", "hoy", "mañana", "abre", "abrir", "pon", "lista",
           "tareas", "puedes", "eres", "quién", "dónde", "buenos", "días", "muy", "y"},
    "fr": {"bonjour", "salut", "merci", "je", "tu", "vous", "nous", "est", "pas", "les", "des",
           "du", "au", "avec", "pourquoi", "comment", "quel", "quelle", "ouvre", "oui", "suis",
           "très", "bien", "aujourd", "heure", "plaît", "qu", "ça", "sont", "mon", "ton"},
    "de": {"ich", "du", "wir", "ist", "nicht", "und", "der", "das", "ein", "eine", "bitte",
           "danke", "hallo", "wie", "warum", "öffne", "mach", "heute", "guten", "morgen", "tag",
           "mir", "mich", "kannst", "bist", "wer", "wo", "spät", "uhr", "zeig", "sag"},
    "it": {"ciao", "grazie", "sono", "che", "stai", "apri", "della", "questo", "questa", "cosa",
           "buongiorno", "perché", "voglio", "dimmi", "molto", "anche", "oggi", "sei", "puoi",
           "chi", "dove", "quando", "bene", "gli", "una", "per"},
    "pt": {"olá", "obrigado", "obrigada", "você", "vocês", "não", "sim", "tudo", "bom", "dia",
           "isso", "muito", "quero", "abra", "eu", "meu", "minha", "fazer", "está", "como",
           "que", "por", "favor", "hoje", "onde", "quem"},
}


def _script_language(text):
    """Return a language decided by the writing system, or None for Latin text."""
    for pattern, code in SCRIPTS:
        if re.search(pattern, text):
            return code
    if re.search(r"[ऀ-ॿ]", text):               # Devanagari: Hindi or Marathi
        words = set(re.findall(r"[ऀ-ॿ]+", text))
        marathi = 2 * len(words & MARATHI_WORDS) + 2 * text.count("ळ")
        hindi = 2 * len(words & HINDI_WORDS)
        return "mr" if marathi > hindi else "hi"
    if re.search(r"[؀-ۿ]", text):               # Arabic script: Urdu or Arabic
        return "ur" if any(ch in URDU_LETTERS for ch in text) else "ar"
    if re.search(r"[぀-ヿ]", text):               # Japanese kana
        return "ja"
    if re.search(r"[一-鿿]", text):               # Chinese characters, no kana
        return "zh"
    return None


def detect_text_language(text, allowed=None):
    """Return a language code for typed text, e.g. 'en', 'tr', 'hi', 'ta'.
    allowed: the languages switched on in settings.json (None = all)."""
    allowed = allowed or list(LANGUAGES)

    by_script = _script_language(text)
    if by_script:
        if by_script in allowed:
            return by_script
        closest = CLOSEST.get(by_script)
        return closest if closest in allowed else "en"

    words = re.findall(r"\w+", text.lower())
    scores = {}
    for code in LETTER_POINTS:
        if code not in allowed:
            continue
        points = sum(LETTER_POINTS[code].get(ch, 0) for ch in text)
        points += 2 * sum(1 for word in words if word in WORDS[code])
        scores[code] = points

    if not scores:
        return "en"
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else "en"

