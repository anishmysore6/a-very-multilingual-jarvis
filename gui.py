"""
gui.py - The JARVIS window (HUD style).

Layout:
    header:  J.A.R.V.I.S. title ............................ clock / date
    left:    animated reactor + state + SYSTEM STATUS readouts
    right:   COMMUNICATION LOG (conversation) and SYSTEM ACTIVITY (tool results)
    bottom:  Talk button, text box, Send / Stop / Wake word / Reconnect / Settings

Threading rule: ONLY the main thread touches tkinter widgets.
Slow work (Ollama, the microphone, Whisper) runs in background threads,
which put small messages ("events") into self.events. The main thread
checks that queue every 50 ms and updates the window. This keeps the
window responsive.
"""

import os
import queue
import threading
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import scrolledtext

from config import LANGUAGE_NAMES, SETTINGS_FILE
from hud import (AMBER, BG, CYAN, CYAN_DIM, GREEN, LINE, MUTED, PANEL, RED, STATES, TEXT,
                 Reactor, dim)
from language import detect_text_language
from listener import VoiceListener
from speaker import NO_VOICE_EXISTS, SentenceBuffer, Speaker


def pick_font(*names):
    """Return the first font installed on this computer (Bahnschrift comes
    with Windows 10/11 and has the techy HUD look)."""
    installed = set(tkfont.families())
    for name in names:
        if name in installed:
            return name
    return "TkDefaultFont"


class JarvisApp:
    def __init__(self, root, brain, settings, settings_warning=None):
        self.root = root
        self.brain = brain
        self.settings = settings

        self.events = queue.Queue()          # background thread -> GUI messages
        self.cancel_event = threading.Event()
        self.busy = False                    # True from a request until its reply is done
        self.reply_started = False           # has Jarvis's current reply begun?
        self.request_time = 0.0              # when the current request was sent
        self.first_word_time = 0.0           # seconds until Jarvis's first word
        self.language = "en"
        self.voice_ready = False             # Whisper loaded and working?
        self.wake_on = False                 # listening for "Jarvis"?
        self.listener = None
        self.speaker = None
        self.voice_out_ready = False         # Piper voices loaded?
        self.speak_on = bool(settings.get("speak_replies", True))   # VOICE button
        self.speaking = False                # True while Jarvis is reading a reply aloud
        self.sentences = SentenceBuffer()    # collects the streamed reply into sentences
        self.reply_language = "en"
        self.languages = settings.get("languages", ["en"])   # switched on in settings.json
        self.text_only_noted = set()          # languages already noted as "no voice"
        choice = settings.get("speech_language", "auto")
        self.hear_language = choice if choice in self.languages else None   # None = auto

        self.hud_font = pick_font("Bahnschrift", "Segoe UI", "Arial")
        self.text_font = pick_font("Segoe UI", "Arial")
        self.mono_font = pick_font("Consolas", "Courier New")

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(50, self._process_events)
        self._tick_clock()

        self._chat_line("Systems online. Say \"Jarvis\", click TALK, or type a message.",
                        "system")
        if settings_warning:
            self.log_tool(False, settings_warning)

        # Check the Ollama connection in the background at startup.
        self.on_reconnect()

        # Start the voice listener. It loads Whisper in its own thread and
        # reports back with events, so the window opens right away.
        self.listener = VoiceListener(
            settings,
            emit=lambda kind, data=None: self.events.put((kind, data)),
            is_busy=lambda: self.busy,
            cancel_event=self.cancel_event,
        )
        self.listener.start()
        self.update_hear_button()

        # Start the speaking voice. It loads the Piper voices in its own thread.
        self.speaker = Speaker(settings, emit=lambda kind, data=None: self.events.put((kind, data)))
        self.speaker.start()

    # ==================================================================
    # Building the window
    # ==================================================================
    def _build_ui(self):
        r = self.root
        r.title("J.A.R.V.I.S.")
        # Size the window from the screen size, so it fits on high-resolution
        # laptop screens as well as normal ones.
        width = int(r.winfo_screenwidth() * 0.75)
        height = int(r.winfo_screenheight() * 0.8)
        r.geometry(f"{width}x{height}")
        r.minsize(1000, 620)
        r.configure(bg=BG)

        # --- Header: title (left) and clock (right) --------------------
        header = tk.Frame(r, bg=BG)
        header.pack(fill="x", padx=20, pady=(14, 0))
        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left")
        tk.Label(title_box, text="J.A.R.V.I.S.", font=(self.hud_font, 26, "bold"),
                 fg=CYAN, bg=BG).pack(anchor="w")
        codes = f"{len(self.languages)} LANGUAGES"
        tk.Label(title_box, text=f"LOCAL AI ASSISTANT  //  OFFLINE MODE  //  {codes}",
                 font=(self.hud_font, 9), fg=MUTED, bg=BG).pack(anchor="w")

        clock_box = tk.Frame(header, bg=BG)
        clock_box.pack(side="right")
        self.clock_label = tk.Label(clock_box, font=(self.hud_font, 22), fg=CYAN, bg=BG)
        self.clock_label.pack(anchor="e")
        self.date_label = tk.Label(clock_box, font=(self.hud_font, 9), fg=MUTED, bg=BG)
        self.date_label.pack(anchor="e")

        tk.Frame(r, bg=CYAN_DIM, height=1).pack(fill="x", padx=20, pady=(10, 12))

        # --- Bottom bar (packed before the middle so it always fits) ----
        bottom = tk.Frame(r, bg=BG)
        bottom.pack(side="bottom", fill="x", padx=20, pady=(8, 16))

        self.talk_button = self._button(bottom, "\U0001F3A4  TALK", self.on_talk, GREEN)
        # HEAR: which language Whisper should hear. AUTO = Whisper guesses;
        # a fixed language is the most reliable (no mix-ups with accents).
        # Clicking it opens a menu of all the languages.
        self.hear_button = self._button(bottom, "HEAR: AUTO \u25be", self.on_hear_menu, CYAN)
        entry_border = tk.Frame(bottom, bg=LINE)
        entry_border.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.entry = tk.Entry(entry_border, font=(self.text_font, 12), bg=PANEL, fg=TEXT,
                              insertbackground=CYAN, relief="flat", highlightthickness=1,
                              highlightbackground=PANEL, highlightcolor=CYAN)
        self.entry.pack(fill="x", padx=1, pady=1, ipady=8)
        self.entry.bind("<Return>", self.on_send)

        self.send_button = self._button(bottom, "SEND", self.on_send, CYAN)
        self.stop_button = self._button(bottom, "STOP", self.on_stop, RED)
        self.wake_button = self._button(bottom, "WAKE WORD: OFF", self.on_toggle_wake, MUTED)
        self.voice_button = self._button(bottom, "VOICE: ON", self.on_toggle_voice, GREEN)
        self.reconnect_button = self._button(bottom, "RECONNECT", self.on_reconnect, CYAN)
        self.settings_button = self._button(bottom, "SETTINGS", self.on_open_settings, CYAN)

        # Put the typing cursor in the box once the window is on screen.
        r.after(300, self.entry.focus_force)

        # --- Middle: HUD column (left) + logs (right) --------------------
        middle = tk.Frame(r, bg=BG)
        middle.pack(fill="both", expand=True, padx=20)

        left = tk.Frame(middle, bg=BG, width=300)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)        # keep the HUD column a fixed width

        self.reactor = Reactor(left, size=270,
                               animate=bool(self.settings.get("animations", True)),
                               get_level=lambda: self.listener.level if self.listener else 0.0,
                               font=self.hud_font)
        self.reactor.canvas.pack(pady=(4, 0))
        self.state_label = tk.Label(left, font=(self.hud_font, 18, "bold"), bg=BG)
        self.state_label.pack(pady=(2, 12))

        status_outer, status = self._panel(left, "SYSTEM STATUS")
        status_outer.pack(fill="x")
        self.status_rows = {}
        for row, name in enumerate(("LANGUAGE", "MODEL", "SPEECH", "VOICE", "MICROPHONE",
                                    "WAKE WORD", "WEBCAM")):
            tk.Label(status, text=name, font=(self.hud_font, 9), fg=MUTED, bg=PANEL,
                     anchor="w").grid(row=row, column=0, sticky="w", padx=(10, 8), pady=3)
            value = tk.Label(status, text="-", font=(self.hud_font, 10), fg=TEXT, bg=PANEL,
                             anchor="w", justify="left", wraplength=170)
            value.grid(row=row, column=1, sticky="w", pady=3)
            self.status_rows[name] = value
        tk.Frame(status, bg=PANEL, height=6).grid(row=99, column=0)
        self.set_row("LANGUAGE", LANGUAGE_NAMES["en"])
        self.set_row("SPEECH", "Loading...", MUTED)
        self.set_row("VOICE", "Loading...", MUTED)
        self.set_row("MICROPHONE", "Off", MUTED)
        self.set_row("WAKE WORD", "Off", MUTED)
        self.set_row("WEBCAM", "Off", MUTED)

        right = tk.Frame(middle, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(20, 0))

        # SYSTEM ACTIVITY packed first at the bottom so it keeps its height.
        tools_outer, tools_inner = self._panel(right, "SYSTEM ACTIVITY  //  results verified by Python")
        tools_outer.pack(side="bottom", fill="x", pady=(12, 0))
        self.tools = self._text_area(tools_inner, (self.mono_font, 10), height=8)
        self.tools.tag_configure("ok", foreground=GREEN)
        self.tools.tag_configure("fail", foreground=RED)
        self.tools.tag_configure("info", foreground=MUTED)

        chat_outer, chat_inner = self._panel(right, "COMMUNICATION LOG")
        chat_outer.pack(fill="both", expand=True)
        self.chat = self._text_area(chat_inner, (self.text_font, 11), height=5)
        self.chat.tag_configure("user_name", foreground=AMBER, font=(self.hud_font, 11, "bold"))
        self.chat.tag_configure("jarvis_name", foreground=CYAN, font=(self.hud_font, 11, "bold"))
        self.chat.tag_configure("jarvis", foreground=TEXT)
        self.chat.tag_configure("user", foreground=TEXT)
        self.chat.tag_configure("system", foreground=MUTED, font=(self.text_font, 10, "italic"))
        self.chat.tag_configure("error", foreground=RED)

        self.set_status("IDLE")
        self.set_busy(False)

    def _panel(self, parent, title):
        """A panel with a thin cyan border and a small header. Returns (outer, inner)."""
        outer = tk.Frame(parent, bg=LINE)                 # 1-pixel border color
        inner = tk.Frame(outer, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        tk.Label(inner, text=f"◢ {title}", font=(self.hud_font, 9, "bold"), fg=CYAN,
                 bg=PANEL, anchor="w").pack(fill="x", padx=10, pady=(6, 2))
        body = tk.Frame(inner, bg=PANEL)
        body.pack(fill="both", expand=True)
        return outer, body

    def _text_area(self, parent, font, height):
        area = scrolledtext.ScrolledText(parent, wrap="word", font=font, bg=PANEL, fg=TEXT,
                                         relief="flat", padx=12, pady=6, height=height,
                                         highlightthickness=0, selectbackground=CYAN_DIM,
                                         state="disabled")
        # height is only the starting size; the chat panel still grows to
        # fill the window. A small value stops it pushing other parts away.
        area.pack(fill="both", expand=True, padx=(0, 1), pady=(0, 6))
        return area

    def _button(self, parent, text, command, accent):
        """A flat HUD-style button with a thin colored border and hover glow."""
        border = tk.Frame(parent, bg=dim(accent, 0.6))
        border.pack(side="left", padx=(10, 0) if parent.winfo_children()[:-1] else 0)
        button = tk.Button(border, text=text, command=command, font=(self.hud_font, 10, "bold"),
                           bg=PANEL, fg=accent, activebackground=dim(accent, 0.3),
                           activeforeground=accent, disabledforeground=dim(accent, 0.4),
                           relief="flat", bd=0, padx=14, pady=7, cursor="hand2")
        button.pack(padx=1, pady=1)
        button.accent = accent
        button.bind("<Enter>", lambda e: button.configure(bg=dim(button.accent, 0.2))
                    if str(button["state"]) == "normal" else None)
        button.bind("<Leave>", lambda e: button.configure(bg=PANEL))
        return button

    # ==================================================================
    # Small helpers for updating the window
    # ==================================================================
    def _append(self, widget, text, tag=None):
        widget.configure(state="normal")
        widget.insert("end", text, tag)
        widget.configure(state="disabled")
        widget.see("end")

    def _chat_line(self, text, tag):
        self._append(self.chat, text + "\n\n", tag)

    def log_tool(self, success, message):
        """Add a green (success) or red (failure) line to SYSTEM ACTIVITY."""
        stamp = time.strftime("%H:%M:%S")
        mark = "[ OK ]" if success else "[FAIL]"
        self._append(self.tools, f"{mark} {stamp}  {message}\n", "ok" if success else "fail")

    def log_info(self, message):
        """A gray progress note (not a tool result)."""
        stamp = time.strftime("%H:%M:%S")
        self._append(self.tools, f"[ .. ] {stamp}  {message}\n", "info")

    def set_row(self, name, value, color=TEXT):
        self.status_rows[name].configure(text=value, fg=color)

    def set_status(self, status):
        word, color, _speed = STATES[status]
        self.state_label.configure(text=word, fg=color)
        self.reactor.set_state(status)

    def set_language(self, code):
        self.language = code
        self.set_row("LANGUAGE", LANGUAGE_NAMES[code])

    def set_mic(self, state):
        color = RED if state == "Error" else (MUTED if state.startswith("Off") else GREEN)
        self.set_row("MICROPHONE", state, color)

    def set_busy(self, busy):
        self.busy = busy
        idle_state = "disabled" if busy else "normal"
        self.send_button.configure(state=idle_state)
        self.reconnect_button.configure(state=idle_state)
        self.stop_button.configure(state="normal" if busy else "disabled")
        voice_state = "normal" if (self.voice_ready and not busy) else "disabled"
        self.talk_button.configure(state=voice_state)
        self.wake_button.configure(state="normal" if self.voice_ready else "disabled")
        self.voice_button.configure(state="normal" if self.voice_out_ready else "disabled")

    def set_wake(self, on):
        self.wake_on = on
        self.listener.set_wake_enabled(on)
        color = GREEN if on else MUTED
        self.wake_button.accent = color
        self.wake_button.configure(text=f"WAKE WORD: {'ON' if on else 'OFF'}", fg=color,
                                   activeforeground=color, disabledforeground=dim(color, 0.4))
        self.wake_button.master.configure(bg=dim(color, 0.6))      # border color
        self.set_row("WAKE WORD", "Say \"Jarvis\"" if on else "Off", GREEN if on else MUTED)

    def set_voice_button(self):
        on = self.speak_on
        color = GREEN if on else MUTED
        self.voice_button.accent = color
        self.voice_button.configure(text=f"VOICE: {'ON' if on else 'OFF'}", fg=color,
                                    activeforeground=color, disabledforeground=dim(color, 0.4))
        self.voice_button.master.configure(bg=dim(color, 0.6))     # border color
        if self.voice_out_ready:
            self.set_row("VOICE", "Piper · speaking replies" if on else "Muted",
                         GREEN if on else MUTED)

    def _speech_active(self):
        """Should the current reply be read aloud? (Not if this language has no
        voice: then the reply is text only, and the speaker explains why once.)"""
        if not (self.voice_out_ready and self.speak_on):
            return False
        language = self.reply_language
        if not self.speaker.can_speak(language):
            # Explain once per language (a note per streamed word would flood the log).
            note = ("loading", language) if self.speaker.loading else ("missing", language)
            if note not in self.text_only_noted:
                self.text_only_noted.add(note)
                if language in NO_VOICE_EXISTS:
                    self.log_info(f"{LANGUAGE_NAMES[language]} has no offline voice yet, so "
                                  f"replies in it are text only.")
                elif self.speaker.loading:
                    self.log_info(f"The {LANGUAGE_NAMES[language]} voice is still loading, "
                                  f"so this reply is text only.")
                else:
                    self.log_tool(False, f"No {LANGUAGE_NAMES[language]} voice is loaded, so "
                                         f"these replies are text only (see the red voice line).")
            return False
        return True

    def _end_speaking(self):
        """Jarvis has finished (or was stopped while) reading a reply aloud."""
        self.speaking = False
        self.set_busy(False)
        self._idle_status()

    def _idle_status(self):
        self.set_status("IDLE" if self.brain.model else "OFFLINE")

    def _tick_clock(self):
        self.clock_label.configure(text=time.strftime("%H:%M:%S"))
        self.date_label.configure(text=time.strftime("%a %d %b %Y").upper())
        self.root.after(1000, self._tick_clock)

    def _run_in_background(self, function, *args):
        threading.Thread(target=function, args=args, daemon=True).start()

    # ==================================================================
    # Sending a request to Gemma 4 (typed or spoken)
    # ==================================================================
    def _submit(self, text, language, spoken):
        self.set_language(language)
        if self.listener:
            self.listener.last_language = language    # helps Whisper stay in this language
        label = "YOU \U0001F3A4 › " if spoken else "YOU › "
        self._append(self.chat, label, "user_name")
        self._chat_line(text, "user")

        self.reply_started = False
        self.request_time = time.time()
        self.reply_language = language
        self.sentences = SentenceBuffer()
        self.set_busy(True)
        self.set_status("THINKING")
        self._run_in_background(self._ask_worker, text, language)

    # ==================================================================
    # Button / keyboard handlers (main thread)
    # ==================================================================
    def on_send(self, event=None):
        text = self.entry.get().strip()
        if not text or self.busy:
            return
        self.entry.delete(0, "end")
        self.cancel_event.clear()
        self._submit(text, detect_text_language(text, self.languages), spoken=False)

    def on_talk(self):
        """Microphone button: record one request now, no wake word needed."""
        if self.busy or not self.voice_ready:
            return
        self.cancel_event.clear()
        self.set_busy(True)
        self.set_status("LISTENING")
        self._chat_line("Listening... speak after the beep.", "system")
        self.listener.request_manual()

    def on_hear_menu(self):
        """HEAR button: show a menu of AUTO + every language that's switched on."""
        menu = tk.Menu(self.root, tearoff=0, bg=PANEL, fg=TEXT, activebackground=CYAN_DIM,
                       activeforeground="white", font=(self.text_font, 10))
        menu.add_command(label="AUTO  (Whisper guesses)", command=lambda: self.set_hear(None))
        menu.add_separator()
        for code in self.languages:
            mark = "\u2713 " if code == self.hear_language else "   "
            menu.add_command(label=f"{mark}{code.upper()}   {LANGUAGE_NAMES[code]}",
                             command=lambda c=code: self.set_hear(c))
        # Open it just above the button (Windows moves it if it doesn't fit).
        menu.tk_popup(self.hear_button.winfo_rootx(), self.hear_button.winfo_rooty())

    def set_hear(self, code):
        self.hear_language = code
        self.update_hear_button()
        name = LANGUAGE_NAMES[code] if code else "automatic"
        self.log_info(f"Speech language: {name}" + ("" if code else
                      " (Whisper guesses; pick a language if it keeps choosing English)"))

    def update_hear_button(self):
        code = self.hear_language
        self.hear_button.configure(text=f"HEAR: {code.upper() if code else 'AUTO'} \u25be")
        if self.listener:
            self.listener.forced_language = code

    def on_toggle_wake(self):
        if self.voice_ready:
            self.set_wake(not self.wake_on)

    def on_toggle_voice(self):
        """VOICE button: turn reading replies aloud on or off."""
        self.speak_on = not self.speak_on
        self.set_voice_button()
        if not self.speak_on and self.speaking:    # muted mid-sentence: stop talking
            self.speaker.stop()
            self._end_speaking()

    def on_stop(self):
        """Stops whatever is running: recording, transcribing, the reply or speech."""
        if not self.busy:
            return
        self.cancel_event.set()
        if self.speaker:
            self.speaker.stop()
        if self.speaking:
            # The written reply is already complete; only the voice was still going.
            self._chat_line("[Stopped speaking]", "system")
            self._end_speaking()
        else:
            self.set_status("STOPPING")

    def on_reconnect(self):
        if self.busy:
            return
        self.set_busy(True)
        self.set_status("CONNECTING")
        self._run_in_background(self._connect_worker)

    def on_open_settings(self):
        """Open settings.json in the default editor (Windows)."""
        try:
            os.startfile(SETTINGS_FILE)   # Windows only
            self.log_tool(True, f"Opened settings file: {SETTINGS_FILE}  "
                                f"(restart JARVIS after saving changes)")
        except Exception as error:
            self.log_tool(False, f"Could not open settings file: {error}")

    def on_close(self):
        self.cancel_event.set()
        self.reactor.stop()
        if self.listener:
            self.listener.shutdown()
        if self.speaker:
            self.speaker.stop()
        self.root.destroy()

    # ==================================================================
    # Background workers (these must NOT touch widgets)
    # ==================================================================
    def _connect_worker(self):
        ok, message = self.brain.connect()
        self.events.put(("connected", (ok, message)))

    def _ask_worker(self, text, language):
        status, result = self.brain.ask(
            text, language, self.cancel_event,
            on_token=lambda piece: self.events.put(("token", piece)),
            on_tool=lambda kind, data: self.events.put(("tool_" + kind, data)),
        )
        self.events.put(("reply_done", (status, result)))

    # ==================================================================
    # Event loop: apply background results to the window
    # ==================================================================
    def _process_events(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                self._handle_event(kind, data)
        except queue.Empty:
            pass
        self.root.after(50, self._process_events)

    def _handle_event(self, kind, data):
        # ---------------- Ollama / Gemma 4 ----------------
        if kind == "connected":
            ok, message = data
            self.log_tool(ok, message)
            self.set_row("MODEL", self.brain.model or "Not connected",
                         TEXT if self.brain.model else RED)
            self.set_busy(False)
            self._idle_status()

        elif kind == "token":
            if not self.reply_started:
                self.reply_started = True
                self.first_word_time = time.time() - self.request_time
                self._append(self.chat, "JARVIS › ", "jarvis_name")
            self._append(self.chat, data, "jarvis")
            # Read each finished sentence aloud while the rest is still coming.
            if self._speech_active():
                for sentence in self.sentences.add(data):
                    self.speaker.say(sentence, self.reply_language)
                    self.set_status("SPEAKING")

        elif kind == "reply_done":
            status, result = data
            if status == "ok":
                self._append(self.chat, "\n\n")
                self.log_info(f"Reply: first words after {self.first_word_time:.1f} s, "
                              f"complete after {time.time() - self.request_time:.1f} s")
                if self._speech_active():
                    for sentence in self.sentences.flush():    # the last bit of text
                        self.speaker.say(sentence, self.reply_language)
                    self.speaker.finish()      # speech_done arrives when it's all spoken
                    self.speaking = True
                    self.set_status("SPEAKING")
                    return                     # stay busy (mic paused) until then
            elif status == "cancelled":
                if self.speaker:
                    self.speaker.stop()
                if self.reply_started:
                    self._append(self.chat, "\n")
                self._chat_line("[Stopped]", "system")
            else:  # error
                if self.speaker:
                    self.speaker.stop()
                if self.reply_started:
                    self._append(self.chat, "\n")
                self._chat_line(result, "error")
                self.log_tool(False, f"Gemma 4 request failed: {result}")
                self.set_row("MODEL", self.brain.model or "Not connected",
                             TEXT if self.brain.model else RED)
            self.set_busy(False)
            self._idle_status()

        # ---------------- Tools (actions run by Python) ----------------
        elif kind == "tool_start":
            name, arguments = data
            self.set_status("EXECUTING TOOL")
            args = ", ".join(f"{k}={v!r}" for k, v in arguments.items()) if arguments else ""
            self.log_info(f"Gemma requested: {name}({args}) - checking and running it")

        elif kind == "tool_result":
            self.log_tool(data["ok"], data["log"])     # the REAL result from Python

        elif kind == "tool_blocked":
            short = data if len(data) <= 90 else data[:87] + "..."
            self.log_tool(False, f"Blocked a false claim - Gemma said it did something "
                                 f"but ran no tool: \"{short}\"")

        # ---------------- Speaking (Piper) ----------------
        elif kind == "speech_info":
            ok, message = data
            if ok:
                self.log_info(message)
            else:
                self.log_tool(False, message)

        elif kind == "speech_ready":
            ok, message = data
            self.log_tool(ok, message)
            self.voice_out_ready = self.speaker.ready
            if self.voice_out_ready:
                self.set_voice_button()
            else:
                self.set_row("VOICE", "Not available", RED)
            self.set_busy(self.busy)          # refresh which buttons are enabled

        elif kind == "speech_done":
            # Ignore a "done" left over from a reply that was already stopped.
            if self.speaking and data == self.speaker.generation:
                self._end_speaking()

        # ---------------- Microphone / Whisper ----------------
        elif kind == "voice_info":
            ok, message = data
            if ok:
                self.log_info(message)
            else:
                self.log_tool(False, message)

        elif kind == "voice_ready":
            ok, message = data
            self.log_tool(ok, message)
            self.voice_ready = ok
            if ok:
                device = getattr(self.listener.main_model, "jarvis_device", "cpu")
                self.set_row("SPEECH", f"Whisper · {'GPU' if device == 'cuda' else 'CPU'}",
                             GREEN if device == "cuda" else TEXT)
                self.set_wake(bool(self.settings.get("wake_word_enabled", True)))
            else:
                self.set_row("SPEECH", "Not available", RED)
                self.set_mic("Off (voice not available)")
            self.set_busy(self.busy)          # refresh which buttons are enabled

        elif kind == "mic":
            self.set_mic(data)

        elif kind == "wake_disabled":
            self.set_wake(False)

        elif kind == "wake":
            self.set_busy(True)
            self.set_status("LISTENING")
            self._chat_line("Heard \"Jarvis\". Listening... speak after the beep.", "system")

        elif kind == "transcribing":
            self.set_status("THINKING")

        elif kind == "heard":
            text, language, seconds = data
            self.log_info(f"Speech recognized in {seconds:.1f} s")
            self._submit(text, language, spoken=True)

        elif kind == "voice_end":
            reason, message = data
            if reason == "nothing":
                self._chat_line("I didn't hear anything. Try again.", "system")
            elif reason == "cancelled":
                self._chat_line("[Stopped]", "system")
            else:
                self._chat_line(message, "error")
                self.log_tool(False, message)
            self.set_busy(False)
            self._idle_status()

