"""
hud.py - The animated "reactor" in the JARVIS window, plus shared theme colors.

The reactor is a few circles and arcs on a tkinter Canvas. About 25 times a
second we rotate the arcs and resize the core. Nothing is redrawn from
scratch, so it costs very little CPU. Its color and speed show what Jarvis
is doing, and the core grows with your voice while Jarvis is listening.

Set "animations": false in settings.json to show a still reactor instead.
"""

import math
import tkinter as tk

# ---------------------------------------------------------------------------
# Theme colors (used by gui.py too)
# ---------------------------------------------------------------------------
BG = "#03070d"          # window background
PANEL = "#06121d"       # inside of panels
LINE = "#0f3d55"        # thin panel borders
CYAN = "#00d8ff"        # main HUD color
CYAN_DIM = "#0a5872"
TEXT = "#d4f3ff"
MUTED = "#5d8aa3"
AMBER = "#ffb238"
GREEN = "#3dff8f"
RED = "#ff4d5e"
ORANGE = "#ff8c42"

# state -> (word shown under the reactor, color, rotation speed in degrees per frame)
STATES = {
    "IDLE":           ("STANDBY",    CYAN,      0.6),
    "CONNECTING":     ("CONNECTING", CYAN,      3.0),
    "LISTENING":      ("LISTENING",  "#5cf5ff", 2.0),
    "THINKING":       ("PROCESSING", AMBER,     6.0),
    "SPEAKING":       ("SPEAKING",   "#7af0ff", 3.0),
    "EXECUTING TOOL": ("EXECUTING",  GREEN,     4.0),
    "STOPPING":       ("STOPPING",   ORANGE,    1.0),
    "OFFLINE":        ("OFFLINE",    RED,       0.0),
}

FRAME_MS = 40   # 25 frames per second


def dim(color, amount=0.45):
    """Return a darker version of a '#rrggbb' color (for the faint rings)."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return f"#{int(r * amount):02x}{int(g * amount):02x}{int(b * amount):02x}"


class Reactor:
    def __init__(self, parent, size=260, animate=True, get_level=lambda: 0.0, font="Segoe UI"):
        self.size = size
        self.center = size / 2
        self.animate = animate
        self.get_level = get_level     # function returning microphone loudness 0..1
        self.state = "IDLE"
        self.angle = 0.0
        self.phase = 0.0
        self.running = True

        self.canvas = tk.Canvas(parent, width=size, height=size, bg=BG, highlightthickness=0)
        c, s = self.center, size

        # Outer thin ring and a ring of tick marks (like a dial).
        self.outer = self.canvas.create_oval(self._box(0.48 * s), outline=CYAN_DIM, width=1)
        self.ticks = []
        for i in range(72):
            a = math.radians(i * 5)
            long_tick = i % 6 == 0
            r1, r2 = 0.42 * s, (0.465 if long_tick else 0.45) * s
            self.ticks.append(self.canvas.create_line(
                c + r1 * math.cos(a), c + r1 * math.sin(a),
                c + r2 * math.cos(a), c + r2 * math.sin(a),
                fill=CYAN_DIM, width=2 if long_tick else 1))

        # Three thick arcs that rotate clockwise...
        self.outer_arcs = [self.canvas.create_arc(self._box(0.37 * s), start=i * 120, extent=55,
                                                  style="arc", outline=CYAN, width=4)
                           for i in range(3)]
        # ...and four thin arcs that rotate the other way.
        self.inner_arcs = [self.canvas.create_arc(self._box(0.28 * s), start=i * 90, extent=35,
                                                  style="arc", outline=CYAN, width=2)
                           for i in range(4)]
        self.inner_ring = self.canvas.create_oval(self._box(0.23 * s), outline=CYAN_DIM, width=1)

        # The glowing core in the middle.
        self.core_radius = 0.15 * s
        self.core = self.canvas.create_oval(self._box(self.core_radius), fill="#041a26",
                                            outline=CYAN, width=3)
        self.label = self.canvas.create_text(c, c, text="JARVIS", fill=CYAN,
                                             font=(font, int(s / 20), "bold"))

        self.set_state("IDLE")
        if animate:
            self._tick()

    def _box(self, radius):
        c = self.center
        return (c - radius, c - radius, c + radius, c + radius)

    def set_state(self, state):
        """Recolor the reactor for a new state (IDLE, LISTENING, THINKING...)."""
        self.state = state
        color = STATES[state][1]
        faint = dim(color)
        for item in self.outer_arcs + self.inner_arcs:
            self.canvas.itemconfigure(item, outline=color)
        for item in self.ticks:                      # lines use "fill", not "outline"
            self.canvas.itemconfigure(item, fill=faint)
        self.canvas.itemconfigure(self.outer, outline=faint)
        self.canvas.itemconfigure(self.inner_ring, outline=faint)
        self.canvas.itemconfigure(self.core, outline=color)
        self.canvas.itemconfigure(self.label, fill=color)

    def stop(self):
        self.running = False

    def _tick(self):
        """One animation frame: turn the arcs and resize the core."""
        if not self.running:
            return
        try:
            speed = STATES[self.state][2]
            self.angle = (self.angle + speed) % 360
            for i, arc in enumerate(self.outer_arcs):
                self.canvas.itemconfigure(arc, start=self.angle + i * 120)
            for i, arc in enumerate(self.inner_arcs):
                self.canvas.itemconfigure(arc, start=-1.5 * self.angle + i * 90)

            # The core "breathes" slowly, and grows with your voice.
            self.phase += 0.08
            level = min(self.get_level() * 6, 1.0)
            voice_effect = 0.35 if self.state == "LISTENING" else 0.12
            radius = self.core_radius * (1 + 0.04 * math.sin(self.phase) + voice_effect * level)
            self.canvas.coords(self.core, *self._box(radius))

            self.canvas.after(FRAME_MS, self._tick)
        except tk.TclError:
            self.running = False      # the window was closed

