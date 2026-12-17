"""
check_tools.py - Test Stage 4 (approved actions) WITHOUT the window.

Part 1 runs the tools directly in Python (no AI):
  - opens an approved website and an approved program  -> should be [ OK ]
  - asks for a website that is NOT approved             -> should be refused
  - asks for a program whose file doesn't exist        -> should fail honestly
Part 2 sends spoken-style requests to Gemma 4 in English, Turkish and Spanish
and shows exactly what Gemma asked for and what Python really did.

This WILL open a browser tab, Notepad and Calculator on your laptop.
"""

import sys
import threading

from brain import Brain
from config import ensure_data_folders, load_settings
from tools import ToolBox


def show(result):
    print(f"  {'[ OK ]' if result['ok'] else '[FAIL]'} {result['log']}")


ensure_data_folders()
settings, _ = load_settings()
toolbox = ToolBox(settings)
print(toolbox.summary())

if input("\nThis test opens a browser tab, Notepad and Calculator. Continue? (y/n): ")\
        .strip().lower() != "y":
    sys.exit(0)

# --- Part 1: tools directly --------------------------------------------------
print("\nPart 1 - Python runs the tools directly")
first_site = next(iter(toolbox.websites), "wikipedia")
show(toolbox.run("open_website", {"name": first_site}))
show(toolbox.run("open_program", {"name": "notepad"}))
show(toolbox.run("open_website", {"name": "netflix"}))          # not approved
fake = ToolBox({"approved_programs": {"ghost": r"C:\does\not\exist\ghost.exe"}})
show(fake.run("open_program", {"name": "ghost"}))                # approved but missing
show(toolbox.run("delete_files", {"name": "everything"}))        # not a real tool

# --- Part 2: Gemma 4 asks, Python runs ---------------------------------------
print("\nPart 2 - Gemma 4 decides, Python runs and verifies")
brain = Brain(toolbox, title_mode=settings.get("title_mode", "off"),
              model_choice=settings.get("gemma_model", ""))
ok, message = brain.connect()
print(("OK:   " if ok else "FAIL: ") + message)
if not ok:
    sys.exit(1)

requests = [
    ("en", "Open YouTube please."),
    ("tr", "Hesap makinesini aç."),          # "Open the calculator."
    ("es", "Abre Wikipedia, por favor."),
    ("en", "Open Netflix."),                  # not on the approved list
    ("en", "What can you open for me?"),      # should just answer, no tool
]


def report(kind, data):
    if kind == "start":
        print(f"  Gemma requested: {data[0]}({data[1]})")
    elif kind == "result":
        show(data)
    elif kind == "blocked":
        print(f"  [FAIL] Blocked a false claim (no tool was run): \"{data}\"")


for language, text in requests:
    print(f"\nYou ({language}): {text}")
    brain.history.clear()
    status, reply = brain.ask(text, language, threading.Event(),
                              on_token=lambda piece: None, on_tool=report)
    print(f"  JARVIS: {reply}" if status == "ok" else f"  ERROR: {reply}")

print("\nDone. Every [ OK ] line above was confirmed by Python, not by Gemma.")

