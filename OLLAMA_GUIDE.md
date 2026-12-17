# Ollama Guide: How to Open, Activate, and Run It (Windows)

Ollama runs AI models **locally on your own computer**. Your projects (JARVIS, RAG Reader, Open WebUI, Agent Team, Receipt Reader) all talk to it through a small background server. This guide covers installing it, making sure it's running, downloading a model, chatting with it, and shutting it down.

## The 30-second version

1. Install Ollama from <https://ollama.com/download> (run `OllamaSetup.exe`).
2. Open a terminal and check it's alive: `ollama --version`
3. Download a model: `ollama pull gemma4:e4b`
4. Chat with it: `ollama run gemma4:e4b` (type `/bye` to leave)

If your program says it can't connect, jump to **"Is Ollama running?"** below.

---

## 1. Install Ollama

1. Go to <https://ollama.com/download> and download **OllamaSetup.exe** for Windows.
2. Double-click it and follow the installer. It installs in your user account and **does not need Administrator rights**. You need about 4 GB of free space for the program itself, plus space for each model.
3. When it finishes, Ollama **starts automatically in the background**. Look for the llama icon in the **system tray** (bottom-right of the taskbar, you may need to click the ^ arrow).

Requirements: Windows 10 (22H2 or newer) or Windows 11. An NVIDIA or AMD GPU is optional but makes models much faster. If you have an NVIDIA card, keep its driver up to date.

## 2. Open a terminal

The `ollama` command works in any of these:

- **PyCharm:** the **Terminal** tab at the bottom
- **Command Prompt:** press `Win + R`, type `cmd`, press Enter
- **PowerShell:** press `Win`, type `powershell`, press Enter

Check the install worked:

```
ollama --version
```

If Windows says `'ollama' is not recognized`, close the terminal and open a **new** one (the installer adds Ollama to your PATH, which only applies to new windows). If it still fails, restart the computer.

## 3. Is Ollama running? (Opening and activating it)

Ollama has two parts: the **background server** (always needed) and the **`ollama` command** you type. Programs like JARVIS only need the server.

**Check if the server is running**

- Look for the llama icon in the system tray, **or**
- Run this in a terminal:

  ```
  ollama list
  ```

  If it prints a table of models (even an empty one), the server is running. If you get a connection error, it isn't.

- Or open <http://localhost:11434> in your browser. You should see the text **"Ollama is running"**.

**If it isn't running, start it (pick one):**

| Method | How |
|--------|-----|
| Start menu | Press `Win`, type **Ollama**, press Enter. It starts quietly in the tray. |
| Terminal | Run `ollama serve` and **leave that window open** while you work. |

> **"Only one usage of each socket address..." error?** That means the server is *already running* (usually from the tray app) and `ollama serve` can't start a second copy on the same port. That's fine. Just use the one that's running. Only one Ollama can use port `11434` at a time. If you really need to restart it, right-click the tray icon, choose **Quit Ollama**, then start it again from the Start menu.

By default Ollama also starts when you log in to Windows. The server address is **`http://localhost:11434`**, which is exactly what your projects use.

## 4. Download a model

A model must be downloaded once before you can use it. This can be several GB, so do it on good Wi-Fi.

```
ollama pull gemma4:e4b
```

Models used in your projects:

| Model | Size (approx.) | Good for |
|-------|---------------|----------|
| `gemma4:e2b` | smallest | Fastest, knows the least |
| `gemma4:e4b` | ≈10 GB | Small "edge" model, a safe default for most laptops |
| `gemma4:12b` | ≈8 GB | Good middle choice |
| `gemma4:26b` | ≈18 GB | Smartest of these, needs about 32 GB RAM |

Browse more models at <https://ollama.com/library>.

## 5. Run a model (chat in the terminal)

```
ollama run gemma4:e4b
```

If the model isn't downloaded yet, this downloads it first. Then you get a `>>>` prompt. Type a question and press Enter.

Useful things to type inside the chat:

| Type | What it does |
|------|--------------|
| `/bye` | Leave the chat (or press `Ctrl + D`) |
| `/?` | Show all chat commands |
| `Ctrl + C` | Interrupt a reply that's still being written |

The first reply is slow because the model is loading into memory. After that it's much faster.

## 6. Everyday commands

| Command | What it does |
|---------|--------------|
| `ollama list` | Show the models you've downloaded |
| `ollama ps` | Show which models are **loaded in memory right now** (and whether they use GPU or CPU) |
| `ollama pull <model>` | Download or update a model |
| `ollama run <model>` | Chat with a model |
| `ollama stop <model>` | Unload a model from memory (frees RAM/GPU) |
| `ollama show <model>` | Show details about a model |
| `ollama rm <model>` | Delete a model to free disk space |
| `ollama serve` | Start the server manually (only if it isn't already running) |

## 7. Using Ollama from Python

Your projects talk to the server through a Python library. Install it once:

```
pip install ollama
```

Quick test (the server must be running and the model downloaded):

```python
import ollama

reply = ollama.chat(
    model="gemma4:e4b",
    messages=[{"role": "user", "content": "Say hello in one sentence."}],
)
print(reply["message"]["content"])
```

Or test the server directly from PowerShell:

```
(Invoke-WebRequest -Method POST -Body '{"model":"gemma4:e4b","prompt":"Why is the sky blue?","stream":false}' -Uri http://localhost:11434/api/generate).Content
```

## 8. Turning Ollama off

- **Free memory but keep the server:** `ollama stop <model>`. By default, Ollama also unloads a model on its own after about 5 minutes of no use (JARVIS asks it to stay loaded for 60 minutes).
- **Quit completely:** right-click the llama icon in the system tray and choose **Quit Ollama**.
- **Stop it from starting at login:** open **Task Manager** (`Ctrl + Shift + Esc`), go to the **Startup apps** tab, and disable **Ollama**.

## 9. Where things are stored

Open these by pressing `Win + R`, pasting the path, and pressing Enter:

| Path | What's there |
|------|--------------|
| `%HOMEPATH%\.ollama` | Your downloaded models and configuration |
| `%LOCALAPPDATA%\Programs\Ollama` | The Ollama program files |
| `%LOCALAPPDATA%\Ollama` | Logs (`app.log`, `server.log`) and downloaded updates |

**Models taking too much space on your C: drive?** Set a user environment variable called `OLLAMA_MODELS` to a folder on another drive (search Windows for *"Edit environment variables for your account"*), then quit and restart Ollama. Models already downloaded stay in the old place.

## 10. Troubleshooting

| Problem | Fix |
|---------|-----|
| `'ollama' is not recognized` | Open a **new** terminal. If it persists, reinstall or restart the computer. |
| `connection refused` / "could not connect" | The server isn't running. Start **Ollama** from the Start menu (or run `ollama serve`), then try again. |
| `Error: listen tcp 127.0.0.1:11434: bind...` | Ollama is already running. Nothing is wrong. Just use it. |
| `model not found` | Download it first with `ollama pull <model>`. Check the exact name with `ollama list`. |
| The first answer takes a long time | Normal: the model is loading into memory. The next ones are faster. |
| Out of memory or very slow | Use a smaller model (`e4b` or `e2b` instead of `26b`). Close other big programs. |
| It's using the CPU instead of the GPU | Run `ollama ps` and look at the **PROCESSOR** column. Update your graphics driver, and make sure the model fits in your GPU's memory. |
| Garbled boxes instead of progress bars | Your terminal font doesn't support the characters. Try another terminal or font. This is harmless. |
| Something else is wrong | Check the logs in `%LOCALAPPDATA%\Ollama\server.log` |

## Quick reference card

```
START      Start menu -> Ollama      (or:  ollama serve)
CHECK      ollama list               (or open http://localhost:11434)
DOWNLOAD   ollama pull gemma4:e4b
CHAT       ollama run gemma4:e4b     (leave with /bye)
IN MEMORY  ollama ps
UNLOAD     ollama stop gemma4:e4b
QUIT       right-click tray icon -> Quit Ollama
```
