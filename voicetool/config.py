"""Settings loaded from config.toml, with defaults for anything missing."""
import logging
import os
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Heavy files (venv, model, recordings) live outside OneDrive and outside AppData:
# packaged apps get AppData redirected into a private sandbox.
APP_DIR = Path.home() / ".voice-tool"
MODELS_DIR = APP_DIR / "models"
DATA_DIR = APP_DIR / "data"
THEMES = ("indigo", "dark", "teal")
_REPO = Path(__file__).resolve().parent.parent


def config_path_for(platform: str) -> Path:
    return _REPO / ("config.mac.toml" if platform == "darwin" else "config.toml")


CONFIG_PATH = config_path_for(sys.platform)


@dataclass(frozen=True)
class Config:
    talk_key: str = "ctrl_r"
    corrections_key: str = "shift_r"
    delete_last_key: str = "delete"
    model_name: str = "large-v3-turbo"
    device: str = "cuda"
    compute_type: str = "float16"
    fallback_model: str = "small"
    idle_unload_minutes: float = 30
    keep_loaded: bool = False
    min_seconds: float = 0.3
    language: str = "en"
    input_device: str = ""  # part of the mic's name; empty = the Windows default mic
    vocabulary: list[str] = field(default_factory=list)
    fillers: list[str] = field(default_factory=lambda: ["um", "uh", "uhm", "erm", "hmm"])
    replacements: dict[str, str] = field(default_factory=dict)
    logging: bool = True
    warn_gb: float = 5
    icon_theme: str = "indigo"  # indigo | dark | teal
    target_hours: float = 10  # the dashboard's progress bar
    sync_folder: str = ""  # a Google Drive (or any synced) folder the dashboard adds up


# Config field -> (toml section, toml key)
_FIELDS = {
    "talk_key": ("hotkeys", "talk"),
    "corrections_key": ("hotkeys", "corrections"),
    "delete_last_key": ("hotkeys", "delete_last"),
    "model_name": ("model", "name"),
    "device": ("model", "device"),
    "compute_type": ("model", "compute_type"),
    "fallback_model": ("model", "fallback"),
    "idle_unload_minutes": ("model", "idle_unload_minutes"),
    "keep_loaded": ("model", "keep_loaded"),
    "min_seconds": ("dictation", "min_seconds"),
    "language": ("dictation", "language"),
    "input_device": ("dictation", "input_device"),
    "vocabulary": ("dictation", "vocabulary"),
    "fillers": ("cleanup", "fillers"),
    "replacements": ("cleanup", "replacements"),
    "logging": ("data", "logging"),
    "warn_gb": ("data", "warn_gb"),
    "icon_theme": ("appearance", "icon"),
    "target_hours": ("dashboard", "target_hours"),
    "sync_folder": ("dashboard", "sync_folder"),
}


def load_config(path: Path = CONFIG_PATH) -> Config:
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    values = {}
    for name, (section, key) in _FIELDS.items():
        if key in raw.get(section, {}):
            values[name] = raw[section][key]
    if values.get("icon_theme", "indigo") not in THEMES:
        logging.getLogger("voicetool").warning("unknown icon %r in config, using indigo",
                                               values["icon_theme"])
        del values["icon_theme"]
    return Config(**values)


def set_icon_theme(theme: str, path: Path = CONFIG_PATH) -> None:
    """Saves `icon = "<theme>"` under [appearance]. tomllib cannot write, so this edits the one
    line (or appends the section), keeping the file's own line endings."""
    if theme not in THEMES:
        raise ValueError(f"unknown icon theme {theme!r}")
    text = Path(path).read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    line = f'icon = "{theme}"'
    section = re.search(r"^\[appearance\][ \t]*(?=\r?$)", text, re.M)
    if section:
        end = re.search(r"^\[", text[section.end():], re.M)
        stop = section.end() + end.start() if end else len(text)
        body, n = re.subn(r"^icon[ \t]*=.*?(?=\r?$)", line, text[section.end():stop], count=1, flags=re.M)
        text = text[:section.end()] + (body if n else nl + line + body) + text[stop:]
    else:
        text += ("" if text.endswith("\n") or not text else nl) + f"{nl}[appearance]{nl}{line}{nl}"
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)
