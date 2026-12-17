"""
brain.py - Talks to Gemma 4 running locally in Ollama.

Stage 4: Gemma can ASK for approved actions ("tools"), but Python runs them.

One request goes like this:
  1. Gemma gets your words, the tool list and the approved names.
  2. If Gemma asks for a tool, Python checks and runs it (tools.py) and
     builds Jarvis's spoken answer from the REAL result. Gemma's own words
     about the action are ignored, so it can't claim a success that didn't
     happen.
  3. If Gemma just answers, Python checks the answer first. If it CLAIMS an
     action ("I've opened YouTube") without asking for a tool, the answer
     is blocked and Gemma gets one more try. If it does it again, Jarvis
     says honestly that it can't do that.

Because of step 3, the whole reply is collected before it is shown.
"""

import json
import re
import time

import ollama

from config import (
    KEEP_ALIVE,
    LANGUAGE_NAMES_FOR_MODEL,
    MAX_HISTORY_MESSAGES,
    MAX_REPLY_TOKENS,
    MODEL_PREFERENCE,
    OLLAMA_HOST,
    RECOMMENDED_MODEL,
    TITLE_SEPARATORS,
    TITLES,
)
from speaker import SentenceBuffer
from tools import CANNOT_DO, capitalize_first, claims_action, describe

MAX_TOOL_CALLS = 3      # most actions run for one request

# With title_mode "first", a pause this long starts a new conversation,
# so Jarvis greets you with the title again.
NEW_CONVERSATION_SECONDS = 10 * 60


# Commas and sentence endings in all our languages (Latin, Chinese/Japanese,
# Indian scripts, Arabic/Urdu).
COMMA = "[,，、،]"
SENTENCE_END = "[.!?;。！？।؟۔]"
# Stops a title matching inside a longer word ("陛下的", "महाराजा"). Indian scripts
# and Arabic vowel marks count as part of a word; । ॥ ، ؟ ۔ are punctuation.
NOT_PART_OF_WORD = r"(?![\w\u0900-\u0963\u0966-\u0DFF\u064B-\u065F\u0670])"


def remove_titles(text, language, capitalize=True):
    """Take royal titles out of a reply:
       'Your Majesty, Paris is...'  -> 'Paris is...'
       'Of course, Your Majesty.'   -> 'Of course.'
       'Yes, Majesteleri, hazırım.' -> 'Yes, hazırım.'
       '陛下，好的。'                 -> '好的。'"""
    for title in set(TITLES.values()):
        t = re.escape(title) + NOT_PART_OF_WORD
        text = re.sub(rf"^\s*[¡¿]?{t}\s*(?:{COMMA}|[.!:！])?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(rf"{COMMA}\s*{t}\s*(?={SENTENCE_END}|$)", "", text, flags=re.IGNORECASE)
        text = re.sub(rf"({COMMA})\s*{t}\s*{COMMA}\s*",
                      lambda m: m.group(1) + ("" if m.group(1) in "，、" else " "),   # no space in CJK
                      text, flags=re.IGNORECASE)
        # Arabic/Urdu "يا جلالتك" = "O Majesty", said in the middle of a sentence.
        text = re.sub(rf"\s*يا\s+{t}\s*", " ", text)
    text = re.sub(r"\s+([,،.!?؟۔।])", r"\1", text).strip()   # no space before punctuation
    return capitalize_first(text, language) if capitalize else text

CORRECTION = (
    "Your previous answer said an action was done, but you did not call a tool, so "
    "NOTHING happened. If the user asked you to open an approved website or program, "
    "call the matching tool now. Otherwise answer again WITHOUT saying you did, are "
    "doing, or will do any action."
)


def _field(obj, name):
    """Read a field from an Ollama response, whether it's a dict or an object."""
    if obj is None:
        return None
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


class Brain:
    def __init__(self, toolbox=None, title_mode="always", model_choice=""):
        self.client = ollama.Client(host=OLLAMA_HOST)
        self.toolbox = toolbox  # tools.ToolBox, or None for chat only
        self.model = None       # set by connect() once we know which model is installed
        self.history = []       # recent {"role": ..., "content": ...} messages
        # "always": every reply starts with the royal title (project spec)
        # "first":  only the first reply of a conversation
        # "off":    never
        self.title_mode = title_mode if title_mode in ("always", "first", "off") else "always"
        self.last_reply_time = 0.0
        self.model_choice = (model_choice or "").strip()   # "" = pick automatically

    def _use_title(self):
        """Should THIS reply start with the royal title?"""
        if self.title_mode == "always":
            return True
        if self.title_mode == "off":
            return False
        new_conversation = time.time() - self.last_reply_time > NEW_CONVERSATION_SECONDS
        return not self.history or new_conversation

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------
    def _installed_models(self):
        """Return the names of the models Ollama has installed, e.g. ['gemma4:e2b']."""
        response = self.client.list()
        models = getattr(response, "models", None)
        if models is None:                       # older ollama library returns a dict
            models = response.get("models", [])
        names = []
        for m in models:
            if isinstance(m, dict):
                name = m.get("model") or m.get("name")
            else:
                name = getattr(m, "model", None)
            if name:
                names.append(name)
        return names

    def connect(self):
        """
        Check that Ollama is running and pick a Gemma 4 model.
        Returns (success, message). Never raises.
        """
        try:
            names = self._installed_models()
        except Exception as error:
            self.model = None
            return False, (f"Cannot reach Ollama at {OLLAMA_HOST}. "
                           f"Is the Ollama app running? ({error})")

        # A model named in settings.json wins; otherwise the smartest installed one.
        if self.model_choice:
            if self.model_choice not in names:
                self.model = None
                return False, (f"The model '{self.model_choice}' from settings.json is not "
                               f"installed. In Command Prompt run: ollama pull "
                               f"{self.model_choice}  (or set \"gemma_model\" to \"\").")
            candidates = [self.model_choice]
        else:
            candidates = MODEL_PREFERENCE

        for wanted in candidates:
            if wanted in names:
                self.model = wanted
                message = f"Connected to Ollama. Using model {wanted}. {self._warm_up()}"
                if not self.model_choice and wanted != RECOMMENDED_MODEL:
                    message += (f" Tip: for better knowledge run 'ollama pull "
                                f"{RECOMMENDED_MODEL}' (~18 GB); Jarvis will use it automatically.")
                return True, message

        self.model = None
        return False, (f"Ollama is running, but no Gemma 4 model is installed. In Command "
                       f"Prompt run: ollama pull {RECOMMENDED_MODEL}")

    def _warm_up(self):
        """
        Load Gemma 4 into memory now (an empty prompt only loads the model),
        so your first question isn't slow. KEEP_ALIVE keeps it loaded.
        """
        start = time.time()
        try:
            self.client.generate(model=self.model, prompt="", keep_alive=KEEP_ALIVE)
            return f"Loaded into memory in {time.time() - start:.1f} s."
        except Exception as error:
            return f"(Could not preload it: {error})"

    # ------------------------------------------------------------------
    # Prompt
    # ------------------------------------------------------------------
    def system_prompt(self, language, use_title=True):
        title = TITLES[language]
        language_name = LANGUAGE_NAMES_FOR_MODEL[language]
        # (No clock time in here: these instructions must stay identical between
        # questions so Ollama can reuse its work. The time is added to each message.)
        if use_title:
            opening = title + TITLE_SEPARATORS[language].strip()
            title_rule = (f"Begin this reply with \"{opening}\" and do not repeat the title "
                          "later in the same reply.\n")
        else:
            title_rule = ("Do NOT address the user with any title (no \"Your Majesty\", "
                          "\"sir\", \"Majesteleri\", \"陛下\", \"महाराज\" or similar in any "
                          "language). Just answer naturally.\n")
        prompt = (
            "You are JARVIS, a knowledgeable, polite and slightly witty personal assistant "
            "that runs entirely on the user's own laptop.\n"
            f"Always reply in {language_name}. " + title_rule +
            "ANSWER FROM YOUR OWN KNOWLEDGE. When asked for a fact, give a specific, "
            "interesting, accurate fact. When asked for a recommendation (a book, movie, "
            "song, game, recipe, place, study tip, coding idea...), name one or two specific "
            "things and say briefly why. Explain, compare and give advice freely. Never "
            "refuse a normal question just because you have no tool for it.\n"
            "Replies are read aloud, so write two to four sentences of plain text: no "
            "markdown, no lists, no emojis.\n"
            "You have no internet. For news, weather, sports scores, prices or anything "
            "that changes often, give what you know and say it may be out of date.\n"
            "The user's latest message starts with the current local time in brackets; "
            "use it when asked about the time or date, and never repeat the brackets.\n"
        )
        if self.toolbox:
            prompt += (
                "ACTIONS: you can open approved websites and approved programs ONLY by "
                "calling the open_website or open_program tool. " + self.toolbox.summary()
                + "\nOnly call a tool when the user clearly asks you to open, start or show "
                "one of those. If they ask to open something not on the lists, say it isn't "
                "on your approved list. Never say you opened, are opening or will open "
                "something unless you call the tool.\n"
                "You cannot yet play music, set timers, manage to-do lists, use the webcam, "
                "read documents or draft emails; if asked to DO one of these, say that "
                "ability is not connected yet. Recommending a song or talking about music, "
                "timers or email is NOT an action, so just answer normally.\n"
            )
        else:
            prompt += ("You have NO tools. You cannot open anything or take any action on "
                       "the computer. Never claim to have performed an action.\n")
        prompt += "If you do not understand a request, ask a short clarifying question."
        return prompt

    @staticmethod
    def add_title_if_missing(text, title, separator=", "):
        """Return text starting with the royal title, adding it if needed.
        'I am JARVIS...' -> 'Your Majesty, I am JARVIS...'
        separator is '，' for Chinese and '、' for Japanese."""
        stripped = text.lstrip()
        # (A whole-word check: "महाराजा रणजीत सिंह" does not start with the title "महाराज".)
        if re.match(re.escape(title) + NOT_PART_OF_WORD, stripped, flags=re.IGNORECASE):
            return text
        # The first letter is left as it is, so names stay correct
        # ("Your Majesty, Paris is..."), not "paris".
        return f"{title}{separator}{stripped}"

    # ------------------------------------------------------------------
    # Asking a question
    # ------------------------------------------------------------------
    def _stream(self, messages):
        """Start a STREAMING request to Gemma 4: words arrive as they are written,
        so Jarvis can show and speak the first sentence while the rest is coming.
        think=False turns off Gemma 4's slower 'thinking' mode."""
        # 0.7 gives varied facts and recommendations; tool choices stay reliable
        # because Python checks every tool request anyway.
        options = {"temperature": 0.7, "num_predict": MAX_REPLY_TOKENS}
        kwargs = dict(model=self.model, messages=messages, keep_alive=KEEP_ALIVE,
                      options=options, stream=True)
        if self.toolbox:
            kwargs["tools"] = self.toolbox.schemas()
        try:
            return self.client.chat(think=False, **kwargs)
        except TypeError:
            return self.client.chat(**kwargs)    # very old ollama library

    def _run_tools(self, tool_calls, cancel_event, on_tool):
        """Run Gemma's tool requests through Python. Returns the list of results."""
        results = []
        for call in tool_calls[:MAX_TOOL_CALLS]:
            if cancel_event.is_set():
                break
            function = _field(call, "function")
            name = _field(function, "name") or ""
            arguments = _field(function, "arguments") or {}
            if isinstance(arguments, str):              # some versions send JSON text
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    arguments = {}
            on_tool("start", (name, arguments))
            result = self.toolbox.run(name, arguments) if self.toolbox else \
                {"ok": False, "tool": "unknown", "item": name, "reason": "unknown_tool",
                 "log": f"Refused tool '{name}': tools are not enabled"}
            on_tool("result", result)
            results.append(result)
        return results

    def ask(self, user_text, language, cancel_event, on_token, on_tool=None):
        """
        Answer user_text, running any approved actions Gemma asks for.

        The reply is STREAMED one sentence at a time: each sentence is checked
        (is it a false "I opened it" claim? title rule?) and only then passed
        to on_token(text), so the window shows it and Jarvis starts speaking
        while Gemma is still writing the rest.

        on_tool(kind, data) reports tool activity: ("start", (name, args)),
        ("result", result_dict) or ("blocked", text).
        cancel_event (threading.Event) stops the request.

        Returns (status, text) where status is "ok", "cancelled" or "error".
        Never raises, so one failed request can't crash the app.
        """
        on_tool = on_tool or (lambda kind, data: None)
        if self.model is None:
            ok, message = self.connect()
            if not ok:
                return "error", message

        use_title = self._use_title()
        title = TITLES[language] if use_title else None
        separator = TITLE_SEPARATORS[language]
        joiner = "" if language in ("zh", "ja") else " "   # no spaces in Chinese/Japanese
        names = list(self.toolbox.names) if self.toolbox else []

        # The current time goes in the LATEST message, not the instructions, so
        # the instructions and history stay identical between questions and
        # Ollama can reuse its work on them (much faster replies).
        now = time.strftime("%A, %d %B %Y, %H:%M")
        messages = ([{"role": "system", "content": self.system_prompt(language, use_title)}]
                    + self.history
                    + [{"role": "user", "content": f"[Local time: {now}]\n{user_text}"}])

        released = []          # sentences already shown / spoken

        def release(sentence):
            """Pass one checked sentence from Gemma to the window."""
            if not released and title:
                # Exactly one title, at the very start.
                sentence = self.add_title_if_missing(
                    remove_titles(sentence, language, capitalize=False), title, separator)
            else:
                sentence = remove_titles(sentence, language)
            if sentence:
                released.append(sentence)
                on_token(sentence + joiner)

        def release_python(results=None):
            """Pass text written by PYTHON: tool results, or an honest 'I can't'."""
            first = not released
            if results is not None:
                text = describe(results, language, title if first else None)
            elif title and first:
                text = f"{title}{separator}{CANNOT_DO[language]}"
            else:
                text = capitalize_first(CANNOT_DO[language], language)
            released.append(text)
            on_token(text + joiner)

        try:
            for attempt in (1, 2):
                sentences = SentenceBuffer()
                tool_calls, blocked = [], None
                stream = self._stream(messages)
                for chunk in stream:
                    if cancel_event.is_set():
                        return "cancelled", joiner.join(released)
                    message = _field(chunk, "message")
                    tool_calls += list(_field(message, "tool_calls") or [])
                    for sentence in sentences.add(_field(message, "content") or ""):
                        if claims_action(sentence, user_text, names):
                            blocked = sentence
                            break
                        release(sentence)
                    if blocked:
                        break
                if blocked is None and not tool_calls:
                    for sentence in sentences.flush():        # the last, unfinished bit
                        if claims_action(sentence, user_text, names):
                            blocked = sentence
                            break
                        release(sentence)
                if cancel_event.is_set():
                    return "cancelled", joiner.join(released)

                if tool_calls:
                    # Python runs the actions; Jarvis's words come from the results.
                    results = self._run_tools(tool_calls, cancel_event, on_tool)
                    if cancel_event.is_set():
                        return "cancelled", joiner.join(released)
                    release_python(results)
                    break

                if blocked:
                    # Gemma said it did something, but asked Python to do nothing.
                    on_tool("blocked", blocked)
                    if attempt == 2:
                        release_python()                 # "I'm sorry, I can't do that yet."
                        break
                    messages = messages + [
                        {"role": "assistant", "content": joiner.join(released + [blocked])},
                        {"role": "system", "content": CORRECTION}]
                    if not released:
                        continue                         # nothing shown yet: a full second try
                    # Some sentences are already shown/spoken, so from the retry only a
                    # TOOL CALL is used (its words would repeat what was said).
                    retry_calls = []
                    for chunk in self._stream(messages):
                        if cancel_event.is_set():
                            return "cancelled", joiner.join(released)
                        retry_calls += list(_field(_field(chunk, "message"), "tool_calls") or [])
                    if retry_calls:
                        release_python(self._run_tools(retry_calls, cancel_event, on_tool))
                    else:
                        release_python()
                    break
                break
        except Exception as error:
            self.model = None   # force a fresh connection check next time
            if released:
                return "ok", joiner.join(released)
            return "error", f"Problem talking to the model: {error}"

        reply = joiner.join(released).strip()
        if not reply:
            return "error", "The model returned an empty reply."

        # Remember the exchange so follow-up questions make sense.
        self.history.append({"role": "user", "content": user_text})
        self.history.append({"role": "assistant", "content": reply})
        self.history = self.history[-MAX_HISTORY_MESSAGES:]
        self.last_reply_time = time.time()
        return "ok", reply

