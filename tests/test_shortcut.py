from pathlib import Path

import pytest

from tests.test_autostart import REPO, _ps


def _read(path):
    import subprocess
    ps = (f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{path}'); "
          "$s.TargetPath; $s.Arguments; $s.WorkingDirectory; $s.IconLocation")
    return subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True,
                          text=True).stdout.splitlines()


def test_icon_file_is_written(tmp_path):
    from voicetool.win.icon import draw, save_ico
    save_ico(str(tmp_path / "v.ico"))
    assert (tmp_path / "v.ico").stat().st_size > 1000
    img = draw(256)
    assert img.getpixel((40, 40))[:3] == (220, 38, 38)
    assert img.getpixel((128, 90))[:3] == (255, 255, 255)
    assert img.getpixel((2, 2))[3] == 0


@pytest.mark.win
def test_install_puts_a_clickable_shortcut_in_each_folder(tmp_path):
    a, b = tmp_path / "start", tmp_path / "desk"
    a.mkdir(); b.mkdir()
    r = _ps("install-shortcut.ps1", "-Dirs", f"{a},{b}")
    assert r.returncode == 0, r.stderr
    for d in (a, b):
        target, args, workdir, icon = _read(d / "Voice Tool.lnk")
        assert target.lower().endswith(r"\.voice-tool\venv\scripts\pythonw.exe")  # no console
        assert args == "-m voicetool" and Path(workdir) == REPO
        assert icon.lower().split(",")[0].endswith(r"\.voice-tool\voicetool.ico")


@pytest.mark.win
def test_install_twice_and_uninstall(tmp_path):
    _ps("install-shortcut.ps1", "-Dirs", str(tmp_path))
    assert _ps("install-shortcut.ps1", "-Dirs", str(tmp_path)).returncode == 0
    assert len(list(tmp_path.glob("*.lnk"))) == 1
    assert _ps("uninstall-shortcut.ps1", "-Dirs", str(tmp_path)).returncode == 0
    assert not list(tmp_path.glob("*.lnk"))
    assert _ps("uninstall-shortcut.ps1", "-Dirs", str(tmp_path)).returncode == 0  # already gone
