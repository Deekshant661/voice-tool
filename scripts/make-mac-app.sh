#!/bin/zsh
# Builds "Voice Tool.app": double-click it (or click it in the Dock) to start Voice Tool.
# Usage: scripts/make-mac-app.sh [folder]   (default: ~/Applications)
# The first time, macOS asks for the microphone; Accessibility and Input Monitoring must be
# switched on for "Voice Tool" in System Settings > Privacy & Security.
set -euo pipefail
repo=${0:A:h:h}
dest=${1:-$HOME/Applications}
python=${VOICETOOL_PYTHON:-$HOME/.voice-tool/venv/bin/python}
app="$dest/Voice Tool.app"

[[ -x $python ]] || { echo "No Python at $python: set up the venv first (see README)." >&2; exit 1; }
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"

cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Voice Tool</string>
  <key>CFBundleDisplayName</key><string>Voice Tool</string>
  <key>CFBundleIdentifier</key><string>com.deekshant661.voicetool</string>
  <key>CFBundleExecutable</key><string>Voice Tool</string>
  <key>CFBundleIconFile</key><string>VoiceTool</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>Voice Tool records while you hold the talk key, to turn your speech into text.</string>
</dict></plist>
PLIST

# macOS won't open an app whose main program is a script, so the launcher is a tiny compiled
# program. It embeds Python (Py_BytesMain) instead of exec-ing the venv's python: Homebrew's
# python re-launches itself inside Python.app, and macOS (System Settings > Menu Bar, permission
# prompts, reopening the app) would then see "Python" instead of "Voice Tool". PYTHONEXECUTABLE
# makes sys.executable the venv python, so the venv and its packages are found as usual.
# No terminal: startup errors go to ~/.voice-tool/launcher.log (unless run with arguments).
cat > "$app/Contents/launcher.c" <<'C'
#include <Python.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if (argc == 1) {
        char log[1024];
        snprintf(log, sizeof log, "%s/.voice-tool/launcher.log", getenv("HOME"));
        int fd = open(log, O_WRONLY | O_CREAT | O_APPEND, 0644);
        if (fd >= 0) { dup2(fd, 1); dup2(fd, 2); }
    }
    if (chdir(REPO) != 0) { perror("cd " REPO); return 1; }
    setenv("PYTHONEXECUTABLE", PYTHON, 1);
    if (argc > 1) return Py_BytesMain(argc, argv);  /* e.g. `voicetool -c "print(1)"` */
    char *args[] = {argv[0], "-m", "voicetool", NULL};
    return Py_BytesMain(3, args);
}
C
# The base interpreter the venv was made from (pyvenv.cfg "home") has the headers and libpython.
case "$repo$python" in *\"*|*\\*) echo "repo or python path contains a quote or backslash; cannot embed it in the launcher" >&2; exit 1;; esac
venv=${python:h:h}
home=$(sed -n 's/^home *= *//p' "$venv/pyvenv.cfg")
version=$(sed -n 's/^version *= *\([0-9]*\.[0-9]*\).*/\1/p' "$venv/pyvenv.cfg")
config="$home/python$version-config"
[[ -x $config ]] || { echo "No $config: is $venv a venv of a Homebrew/python.org Python?" >&2; exit 1; }
libdir=$("$config" --ldflags | sed -n 's/.*-L\([^ ]*\).*/\1/p')
cc -O2 -DREPO="\"$repo\"" -DPYTHON="\"$python\"" $("$config" --includes) \
   -o "$app/Contents/MacOS/Voice Tool" "$app/Contents/launcher.c" \
   $("$config" --embed --ldflags) -Wl,-rpath,"$libdir"
rm "$app/Contents/launcher.c"
# The point of all this: the launcher must itself be the Python, venv included.
prefix=$("$app/Contents/MacOS/Voice Tool" -c "import sys, rumps; print(sys.prefix)")
[[ $prefix == "$venv" ]] || { echo "Launcher runs Python from '$prefix', expected $venv" >&2; exit 1; }

(cd "$repo" && "$python" -c "from voicetool.config import load_config; from voicetool.mac.icon import save_icns; save_icns('$app/Contents/Resources/VoiceTool.icns', load_config().icon_theme)")
codesign --force --sign - "$app" >/dev/null 2>&1  # a stable identity, so permissions stick
echo "Built $app"
