import plistlib
import subprocess
import sys
from pathlib import Path

import pytest

from voicetool.mac import icon

REPO = Path(__file__).resolve().parents[2]


def _build(tmp_path) -> Path:
    subprocess.run([str(REPO / "scripts" / "make-mac-app.sh"), str(tmp_path)], check=True,
                   capture_output=True, env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin",
                                             "VOICETOOL_PYTHON": sys.executable})
    return tmp_path / "Voice Tool.app"


def test_app_is_a_menu_bar_app_that_may_use_the_mic(tmp_path):
    info = plistlib.loads((_build(tmp_path) / "Contents" / "Info.plist").read_bytes())
    assert info["CFBundleName"] == "Voice Tool"
    assert info["LSUIElement"] is True  # menu bar only, no Dock icon while running
    assert "speech" in info["NSMicrophoneUsageDescription"]
    assert info["CFBundleExecutable"] == "voicetool"


def test_launcher_runs_this_repo_with_the_given_python(tmp_path):
    launcher = _build(tmp_path) / "Contents" / "MacOS" / "voicetool"
    data = launcher.read_bytes()
    assert launcher.stat().st_mode & 0o111
    assert data[:4] == bytes.fromhex("cffaedfe")  # a compiled program: macOS won't open a script
    assert str(REPO).encode() in data and sys.executable.encode() in data


def test_app_has_an_icon_and_a_valid_signature(tmp_path):
    app = _build(tmp_path)
    assert (app / "Contents" / "Resources" / "VoiceTool.icns").stat().st_size > 1000
    subprocess.run(["codesign", "--verify", str(app)], check=True)


def test_building_twice_replaces_the_old_app(tmp_path):
    app = _build(tmp_path)
    (app / "Contents" / "stale").write_text("x")
    assert not (_build(tmp_path) / "Contents" / "stale").exists()


def test_icon_is_a_red_square_with_a_white_mic():
    import AppKit
    rep = AppKit.NSBitmapImageRep.imageRepWithData_(icon.png(256))
    def rgba(x, y):
        c = rep.colorAtX_y_(x, y)
        return tuple(round(v * 255) for v in (c.redComponent(), c.greenComponent(),
                                               c.blueComponent(), c.alphaComponent()))
    assert rgba(40, 40)[:3] == (220, 38, 38)
    assert rgba(128, 90)[:3] == (255, 255, 255)  # the mic
    assert rgba(2, 2)[3] == 0  # transparent corners


@pytest.mark.mac
def test_macos_really_opens_the_app_and_it_starts_the_tool(tmp_path):
    # Through LaunchServices, like a double-click. A stand-in Python records how it was started.
    import os
    import time
    fake = tmp_path / "python"
    seen = tmp_path / "seen.txt"
    fake.write_text(f'#!/bin/sh\necho "$PWD $*" > "{seen}"\n')
    fake.chmod(0o755)
    subprocess.run([str(REPO / "scripts" / "make-mac-app.sh"), str(tmp_path)], check=True,
                   capture_output=True, env={**os.environ, "VOICETOOL_PYTHON": str(fake)})
    seen.unlink(missing_ok=True)  # the build also ran it, to draw the icon
    subprocess.run(["open", str(tmp_path / "Voice Tool.app")], check=True)
    for _ in range(50):
        if seen.exists():
            break
        time.sleep(0.1)
    assert seen.read_text().strip() == f"{REPO} -m voicetool"
