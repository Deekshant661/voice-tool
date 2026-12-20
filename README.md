# Voice Tool

<img src="voicetool/assets/logo_indigo.png" width="96" alt="Voice Tool logo">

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

Adds a **Voice Tool** icon (the wave-and-cursor logo) to the Desktop and the Start menu.
Double-click it to start the tool. Starting it twice is safe: the second launch asks the running copy to open **Recent
dictations** and exits. Remove both shortcuts with `scripts\uninstall-shortcut.ps1`.

## Dark icon, Dashboard and the sync folder

- **Dark icon** (tray / menu bar checkbox) switches the app icon between the indigo logo and a
  dark one within a second and remembers the choice (`[appearance] icon` in the config).
  On Windows it redraws `~\.voice-tool\VoiceTool.ico`, which every shortcut points at. On the
  Mac it sets a Finder custom icon on `Voice Tool.app` (the bundle itself is not touched, so the
  permissions stay); if the app isn't built yet, rebuild it with `scripts/make-mac-app.sh`.
  The logo's artwork lives in `voicetool/assets/` (a teal chat-bubble variant exists in
  `logo.py` but isn't offered in the menu).
- **Dashboard** opens `~/.voice-tool/dashboard.html` in your browser: hours of speech, dictations,
  corrected ones, progress toward `[dashboard] target_hours` (default 10) with milestones, hours
  per day and per week, a table per device, and storage used. It is a plain file written fresh
  each time you click: no server, no network, no transcript text.
- **Sync folder.** Set `[dashboard] sync_folder` to a folder that Google Drive (or any sync
  tool) keeps in sync across your laptops. Each time the dashboard opens, this device writes
  `<device>.json` there and adds up the files from your other devices. The file holds only
  counts, dates and the device name:
  `version` (1), `device`, `platform`, `generated_at`, `dictations`, `seconds`, `corrected`,
  `audio_files_missing`, `storage_bytes`, `first_at`, `last_at`, and `per_day` (date to seconds).
  Files that are malformed or too big (over 1 MB) are skipped with a warning on the page.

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

Builds `~/Applications/Voice Tool.app` (the wave-and-cursor logo). Open it from Finder, Spotlight
(Cmd+Space, "Voice Tool") or the Dock. Re-run the script after moving the repo or the venv; it
replaces the old app. Opening it while it's already running opens **Recent dictations**.

How it works: macOS 26 refuses to open an app whose program is a shell script (error -10669), so
the script compiles a tiny C launcher that has Python **built in** (it does not start the venv's
`python`), then runs `-m voicetool` from this folder with the venv's libraries. That matters:
Homebrew's python relaunches itself inside `Python.app`, so macOS would list the tool as "Python"
(System Settings → Menu Bar, permission prompts) and could not tell it to reopen its window.
With Python embedded, the running program is `Voice Tool.app/Contents/MacOS/Voice Tool`. The
script also draws the icon (in the theme set in the config), checks the launcher really uses the
venv, and signs the app for this Mac only (ad-hoc), which is fine for personal use. The launcher's
own errors go to `~/.voice-tool/launcher.log`; run it with arguments to use it as a Python, e.g.
`"Voice Tool.app/Contents/MacOS/Voice Tool" -c "print(1)"`.

### Permissions

macOS gives permissions to the app that **starts** the tool. Started from the app, that's
**Voice Tool**; started from a terminal, it's the terminal (e.g. Ghostty). They're separate. In
System Settings → Privacy & Security, turn it on under:
- **Microphone**, to record (macOS asks on the first dictation);
- **Input Monitoring**, to see the Right Option key;
- **Accessibility**, to paste with Cmd+V and to swallow the Option shortcuts.

Then click **Restart Voice Tool** in the menu. The log line `ready: ... accessibility: yes`
confirms it.

**After rebuilding the app the permissions must be given again, once.** The rebuild gives the
launcher a new code signature, so macOS treats it as a new app: in each of the three lists above,
remove the old "Voice Tool" entry with "-", then add or tick it again.

Without Accessibility the tool still starts, says so in a notification and in the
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
  lock and handle Quit and Restart, and answer "open the app again" (a Windows event / a macOS reopen
  event) by opening Recent dictations. **`relaunch.py`** starts the fresh copy on Restart.
- **`win/tray.py`** and **`mac/menubar.py`** are the icon and its menu.
- **`win/corrections.py`** and **`mac/corrections.py`** are the "recent dictations" window.
- **`config.py`** reads `config.toml` / `config.mac.toml`, and saves the icon choice.
- **`logo.py`** holds the logo's shapes and colours; `win/icon.py` (Pillow) and `mac/icon.py` (AppKit)
  both draw from it.
- **`dashboard.py`** counts the SQLite store, adds up the sync folder and writes the dashboard page.
- `scripts/` holds setup, autostart, the Windows shortcut and the Mac app builder.

Each file starts with a short note on what it does and why; the reasons behind odd-looking
choices sit in comments next to the code.
