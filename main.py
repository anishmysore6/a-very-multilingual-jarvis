"""
main.py - Start JARVIS. In PyCharm: right-click this file -> Run 'main'.
"""

import tkinter as tk

from brain import Brain
from config import ensure_data_folders, load_settings
from gui import JarvisApp
from tools import ToolBox


def make_text_sharp_on_windows():
    """Without this, tkinter text looks blurry on high-resolution Windows screens."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass  # not Windows, or an older Windows version - harmless to skip


def main():
    make_text_sharp_on_windows()
    ensure_data_folders()
    settings, warning = load_settings()

    # The approved actions (websites and programs from settings.json).
    toolbox = ToolBox(settings)

    root = tk.Tk()
    brain = Brain(toolbox, title_mode=settings.get("title_mode", "off"),
                  model_choice=settings.get("gemma_model", ""))
    JarvisApp(root, brain, settings, warning)
    root.mainloop()


if __name__ == "__main__":
    main()

