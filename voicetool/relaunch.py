"""Starts a fresh copy of Voice Tool once this one has shut down (the Restart menu item)."""
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DETACHED = 0x00000008 | 0x00000200  # Windows: DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


def command() -> list[str]:
    return [sys.executable, "-m", "voicetool"]


def _mac_bundle() -> str:
    import AppKit
    return str(AppKit.NSBundle.mainBundle().bundlePath())


def relaunch(platform: str = sys.platform, execv=os.execv, popen=subprocess.Popen,
             chdir=os.chdir, bundle: str | None = None) -> None:
    if platform == "darwin":
        # Same process, new program: macOS keeps the mic and keyboard permissions it was given.
        chdir(REPO)
        bundle = _mac_bundle() if bundle is None else bundle
        if bundle.endswith(".app") and not bundle.endswith("Python.app"):
            # Started from Voice Tool.app: go back through its launcher, or the venv python would
            # put us in Python.app and macOS would see "Python" again.
            exe = f"{bundle}/Contents/MacOS/Voice Tool"
            execv(exe, [exe])
        else:
            execv(sys.executable, command())
    else:
        popen(command(), cwd=REPO, creationflags=DETACHED)
