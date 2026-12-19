"""Starts a fresh copy of Voice Tool once this one has shut down (the Restart menu item)."""
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DETACHED = 0x00000008 | 0x00000200  # Windows: DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


def command() -> list[str]:
    return [sys.executable, "-m", "voicetool"]


def relaunch(platform: str = sys.platform, execv=os.execv, popen=subprocess.Popen,
             chdir=os.chdir) -> None:
    if platform == "darwin":
        # Same process, new program: macOS keeps the mic and keyboard permissions it was given.
        chdir(REPO)
        execv(sys.executable, command())
    else:
        popen(command(), cwd=REPO, creationflags=DETACHED)
