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
  <key>CFBundleExecutable</key><string>voicetool</string>
  <key>CFBundleIconFile</key><string>VoiceTool</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSUIElement</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>Voice Tool records while you hold the talk key, to turn your speech into text.</string>
</dict></plist>
PLIST

# macOS won't open an app whose main program is a script, so the launcher is a tiny compiled
# program. It replaces itself with Python, so macOS still sees "Voice Tool" holding the
# permissions. No terminal: startup errors go to ~/.voice-tool/launcher.log.
cat > "$app/Contents/launcher.c" <<'C'
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(void) {
    char log[1024];
    snprintf(log, sizeof log, "%s/.voice-tool/launcher.log", getenv("HOME"));
    int fd = open(log, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd >= 0) { dup2(fd, 1); dup2(fd, 2); }
    if (chdir(REPO) != 0) { perror("cd " REPO); return 1; }
    execl(PYTHON, PYTHON, "-m", "voicetool", (char *)NULL);
    perror("start " PYTHON);
    return 1;
}
C
cc -O2 -DREPO="\"$repo\"" -DPYTHON="\"$python\"" -o "$app/Contents/MacOS/voicetool" \
   "$app/Contents/launcher.c"
rm "$app/Contents/launcher.c"

"$python" -c "from voicetool.mac.icon import save_icns; save_icns('$app/Contents/Resources/VoiceTool.icns')"
codesign --force --sign - "$app" >/dev/null 2>&1  # a stable identity, so permissions stick
echo "Built $app"
