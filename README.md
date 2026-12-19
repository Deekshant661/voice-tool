# Voice Tool

Hold **Right Ctrl**, speak, release. Your words appear wherever the cursor is: a terminal, a
chat box, notes, a browser. Speech recognition runs on this laptop's GPU with Whisper
(`large-v3-turbo`). It's free, and the audio never leaves the machine.

Every dictation is also saved as training data, so Whisper can later be fine-tuned on your
voice. This is the first piece of Jarvis.

## Keys

| Keys | What happens |
|---|---|
| Hold **Right Ctrl**, speak, release | Dictate, and the text is pasted at the cursor |
| Right Ctrl + any other key | Normal shortcut. No dictation happens. |
| **Right Ctrl + Right Shift** | Open recent dictations, to fix misheard words |
| **Right Ctrl + Delete** | Delete the last recording (for anything sensitive) |

The tray icon is grey when idle, red while recording and amber while transcribing. Right-click
it to see the model status and recordings size, turn saving on or off, keep the model loaded,
unload it now, open the data folder, **Restart**, or quit. Restart is the fix if the tool ever
stops responding: it shuts down cleanly and starts a fresh copy.

The first dictation after startup, or after the model unloaded, takes a few seconds while the
model loads onto the GPU. Loading starts the moment you press the key. The model unloads after
30 minutes of no use.

If you switch windows before the text arrives, or the target is an admin window, the text is
left on the clipboard instead and a notification says so. Paste it with Ctrl+V.

## Setup

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\install-autostart.ps1
```

`setup.ps1` creates the Python environment in `%USERPROFILE%\.voice-tool\venv` and downloads
nothing else. The model downloads on first use (1.6 GB). The second command starts the tool at
every login. Undo it with `scripts\uninstall-autostart.ps1`.

To run it now without logging out, either double-click the shortcut below or:

```powershell
& "$env:USERPROFILE\.voice-tool\venv\Scripts\pythonw.exe" -m voicetool
```

### Desktop and Start menu shortcut

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1
```

Adds a **Voice Tool** icon (red square, white mic) to the Desktop and the Start menu.
Double-click it to start the tool. Starting it twice is safe: the second copy says "already running" and
exits. Remove both shortcuts with `scripts\uninstall-shortcut.ps1`.

## Settings

Edit `config.toml`, then click **Restart** in the tray menu:
- the `vocabulary` list, for words Whisper should spell your way;
- `[cleanup.replacements]`, for fixes Whisper keeps needing;
- the keys, the model, the idle-unload minutes and the recordings-size warning.

## Where things live

Everything heavy lives outside OneDrive, in `%USERPROFILE%\.voice-tool\`:
- `venv\` holds Python and the libraries (~2.2 GB);
- `models\` holds Whisper (~1.6 GB);
- `data\audio\*.flac` plus `data\dictations.db` are the training data, about 1 GB per 5 hours
  of speech. Nothing is ever deleted automatically. The tray warns you past 5 GB.
- `voicetool.log` records errors. Check it if the tool stops responding.

## Tests

```powershell
$py = "$env:USERPROFILE\.voice-tool\venv\Scripts\python.exe"
& $py -m pytest            # fast unit tests, no hardware needed
& $py -m pytest -m gpu     # real Whisper on the GPU
& $py -m pytest -m mic     # real microphone
& $py -m pytest -m win     # real clipboard, paste, keyboard hook, autostart, shortcuts, app launch
```

The `gpu` and `win` end-to-end test pastes a spoken sentence into a real window. Windows' own
voice stands in for the microphone.

## macOS

Same tool, Mac keys. Settings are in `config.mac.toml` (Windows keeps `config.toml`).

| Keys | What happens |
|---|---|
| Hold **Right Option**, speak, release | Dictate, and the text is pasted at the cursor |
| Right Option + any other key | Normal shortcut. No dictation happens. |
| **Right Option + Right Shift** | Open recent dictations |
| **Right Option + Delete** | Delete the last recording |

The menu bar (the strip along the top of the screen) shows `VT` when idle, `VT ●` while
recording and `VT …` while transcribing. Click it for the same menu as the Windows tray,
including **Restart Voice Tool**. If `VT` isn't visible, the notch is probably hiding it: hold
Cmd and drag other menu bar icons off to make room, or check System Settings → Menu Bar. Speech runs on the Mac's GPU with
`whisper-small.en-mlx` (470 MB): on my voice it was 3x faster than `large-v3-turbo-q4` (0.6 s vs 2.0 s for 8 s of speech) and made fewer mistakes.

### Setup

```bash
brew install python@3.12 python-tk@3.12
/opt/homebrew/bin/python3.12 -m venv ~/.voice-tool/venv
~/.voice-tool/venv/bin/pip install -r requirements-mac.txt
HF_HUB_DISABLE_XET=1 ~/.voice-tool/venv/bin/hf download mlx-community/whisper-small.en-mlx \
  --local-dir ~/.voice-tool/models/whisper-small.en-mlx
```

`HF_HUB_DISABLE_XET=1` matters: the newer download protocol stalled at 0 bytes on this network.

### The app

```bash
scripts/make-mac-app.sh
```

Builds `~/Applications/Voice Tool.app` (red square, white mic). Open it from Finder, Spotlight
(Cmd+Space, "Voice Tool") or the Dock. Re-run the script after moving the repo or the venv; it
replaces the old app. Opening it while it's already running does nothing.

How it works: macOS 26 refuses to open an app whose program is a shell script (error -10669), so
the script compiles a tiny C launcher that runs `~/.voice-tool/venv/bin/python -m voicetool`
from this folder. It also draws the icon and signs the app for this Mac only (ad-hoc), which is
fine for personal use. The launcher's own errors go to `~/.voice-tool/launcher.log`.

### Permissions

macOS gives permissions to the app that **starts** the tool. Started from the app, that's
**Voice Tool**; started from a terminal, it's the terminal (e.g. Ghostty). They're separate. In
System Settings → Privacy & Security, turn it on under:
- **Microphone**, to record (macOS asks on the first dictation);
- **Input Monitoring**, to see the Right Option key;
- **Accessibility**, to paste with Cmd+V and to swallow the Option shortcuts.

Then click **Restart Voice Tool** in the menu. The log line `ready: ... accessibility: yes`
confirms it. Without Accessibility the tool still starts, says so in a notification and in the
log, and leaves text on the clipboard.

### Run

Open the app (above), or from a terminal:

```bash
cd ~/voice-tool/voice-tool && ~/.voice-tool/venv/bin/python -m voicetool
```

Only one copy runs at a time (a lock file, `~/.voice-tool/voicetool.lock`). Restart from the menu
keeps the same process, so macOS keeps its permissions. Quit from the menu bar. Recordings stay in `~/.voice-tool/data` on this Mac; nothing syncs.
The log is `~/.voice-tool/voicetool.log`.

### Tests

```bash
~/.voice-tool/venv/bin/python -m pytest          # fast unit tests
~/.voice-tool/venv/bin/python -m pytest -m mac   # real pasteboard, Whisper model, app opening
```

### Troubleshooting

Read `~/.voice-tool/voicetool.log`. Each dictation ends in one line:
- `pasted`: the text went to the window that was in front when you started speaking;
- `copied_focus_moved`: you switched windows; the text is on the clipboard;
- `no speech found`: Whisper heard nothing it trusted. It drops text only when it rates it as
  not speech **and** isn't confident in the words, the same rule Whisper itself uses;
- `pure silence`: the microphone sent zeros; check it isn't muted.

## How it works

One dictation, start to finish:

1. **Key listener** (`win/keyboard.py`, `mac/keyboard.py`) sees the key go down and up and
   feeds **`hotkeys.py`**, which tells a dictation apart from a normal shortcut.
2. **`pipeline.py`** runs everything after that on its own threads, so typing never waits:
   it starts the **recorder** (`recorder.py`, `mac/recorder.py`), and on release sends the audio
   to the **transcriber** (`transcriber.py` = faster-whisper on Windows,
   `mac/transcriber.py` = MLX on Mac). **`model_manager.py`** loads the model on first use and
   unloads it after the idle time.
3. **`cleanup.py`** removes fillers ("um") and applies your replacements from the config.
4. **Paste** (`win/paste.py`, `mac/paste.py`) checks the same window is still in front, puts the
   text on the clipboard, presses Ctrl/Cmd+V, then puts your old clipboard back. The outcome is
   one of the values in `paste_result.py`.
5. **`store.py`** saves the audio (FLAC) and text (SQLite) as training data.

Around that:
- **`app.py`** (Windows) and **`mac/app.py`** wire the pieces together, take the single-instance
  lock and handle Quit and Restart. **`relaunch.py`** starts the fresh copy on Restart.
- **`win/tray.py`** and **`mac/menubar.py`** are the icon and its menu.
- **`win/corrections.py`** and **`mac/corrections.py`** are the "recent dictations" window.
- **`config.py`** reads `config.toml` / `config.mac.toml`.
- **`win/icon.py`** and **`mac/icon.py`** draw the app icon.
- `scripts/` holds setup, autostart, the Windows shortcut and the Mac app builder.

Each file starts with a short note on what it does and why; the reasons behind odd-looking
choices sit in comments next to the code.
