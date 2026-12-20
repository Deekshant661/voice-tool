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
    assert info["CFBundleExecutable"] == "Voice Tool"  # System Events names the process after it
    assert info["NSHighResolutionCapable"] is True


def test_launcher_is_python_itself_with_the_venv(tmp_path):
    launcher = _build(tmp_path) / "Contents" / "MacOS" / "Voice Tool"
    data = launcher.read_bytes()
    assert launcher.stat().st_mode & 0o111
    assert data[:4] == bytes.fromhex("cffaedfe")  # a compiled program: macOS won't open a script
    assert str(REPO).encode() in data and sys.executable.encode() in data
    out = subprocess.run([str(launcher), "-c", "import sys, rumps, os; "
                          "print(sys.prefix); print(sys.executable); print(os.getcwd())"],
                         check=True, capture_output=True, text=True).stdout.split("\n")
    assert out[:3] == [str(Path(sys.executable).parent.parent), sys.executable, str(REPO)]


def test_app_has_an_icon_and_a_valid_signature(tmp_path):
    app = _build(tmp_path)
    assert (app / "Contents" / "Resources" / "VoiceTool.icns").stat().st_size > 1000
    subprocess.run(["codesign", "--verify", str(app)], check=True)


def test_building_twice_replaces_the_old_app(tmp_path):
    app = _build(tmp_path)
    (app / "Contents" / "stale").write_text("x")
    assert not (_build(tmp_path) / "Contents" / "stale").exists()


def _rgba(theme, x, y, size=256):
    import AppKit
    rep = AppKit.NSBitmapImageRep.imageRepWithData_(icon.png(size, theme))
    c = rep.colorAtX_y_(x, y)
    return tuple(round(v * 255) for v in (c.redComponent(), c.greenComponent(),
                                           c.blueComponent(), c.alphaComponent()))


def test_icon_is_a_wave_with_a_cursor_on_indigo():
    r, g, b, _ = _rgba("indigo", 40, 40)
    assert 70 <= r <= 150 and g < 80 and b > 200
    assert _rgba("indigo", 109, 128)[:3] == (255, 255, 255)  # a wave bar
    assert _rgba("indigo", 200, 128)[:3] == (0xFD, 0xE6, 0x8A)  # the cursor
    assert _rgba("indigo", 2, 2)[3] == 0  # transparent corners


def test_dark_icon_has_a_pink_cursor():
    r, g, b, _ = _rgba("dark", 200, 128)
    assert (r, g, b) == (0xFB, 0x71, 0x85)
    assert max(_rgba("dark", 40, 40)[:3]) < 80


def test_save_icns_and_apply_app_icon(tmp_path):
    out = tmp_path / "x.icns"
    icon.save_icns(str(out), "dark")
    assert out.stat().st_size > 10_000
    fake = tmp_path / "Fake.app"
    fake.mkdir()
    assert icon.apply_app_icon(fake, "dark") is True
    assert icon.apply_app_icon(tmp_path / "missing.app", "dark") is False


@pytest.mark.mac
def test_macos_opens_the_app_as_voice_tool_not_python(tmp_path):
    # Through LaunchServices, like a double-click, but running a snippet instead of the tool.
    import time
    app = _build(tmp_path)
    seen = tmp_path / "seen.txt"
    code = f"import AppKit; open({str(seen)!r}, 'w').write(str(AppKit.NSBundle.mainBundle().bundlePath()))"
    subprocess.run(["open", "-n", str(app), "--args", "-c", code], check=True)
    for _ in range(50):
        if seen.exists() and seen.read_text():
            break
        time.sleep(0.1)
    assert seen.read_text() == str(app)  # the main bundle is Voice Tool.app, not Python.app
