"""The Jarvis-data dashboard: counts what is in the SQLite store and writes one static HTML file
that the default browser opens. No server, no network, no transcript text: only counts, dates and
the device name. With `sync_folder` set, each device also drops a <device>.json summary there and
the page adds up the files of the other devices."""
import html
import json
import logging
import math
import os
import re
import socket
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable

from voicetool.config import APP_DIR, DATA_DIR, Config

DASHBOARD_PATH = APP_DIR / "dashboard.html"
SUMMARY_VERSION = 1
MILESTONES = [(1, "First hour: enough to measure Whisper's error rate on your voice"),
              (5, "Enough for a small LoRA fine-tune test"),
              (10, "Target: a useful personal fine-tune"),
              (20, "Strong: diminishing returns start here")]
MAX_FILES, MAX_BYTES = 200, 1_000_000
log = logging.getLogger("voicetool")


def device_name() -> str:
    name = socket.gethostname().removesuffix(".local")
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)[:64] or "device"


def _day(created_at: str) -> str | None:
    try:
        return datetime.fromisoformat(created_at).date().isoformat()
    except (TypeError, ValueError):
        return None


def local_summary(data_dir: Path, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    data_dir = Path(data_dir)
    db = data_dir / "dictations.db"
    audio = data_dir / "audio"
    s = {"version": SUMMARY_VERSION, "device": device_name(), "platform": sys.platform,
         "generated_at": now.isoformat(timespec="seconds"), "dictations": 0, "seconds": 0.0,
         "corrected": 0, "audio_files_missing": 0, "storage_bytes": 0, "first_at": None,
         "last_at": None, "per_day": {}}
    if not db.is_file():
        return s
    s["storage_bytes"] = db.stat().st_size + sum(p.stat().st_size for p in audio.glob("*.flac"))
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
    try:
        rows = con.execute("SELECT created_at, audio_path, duration_s, corrected_text "
                           "FROM dictations ORDER BY id").fetchall()
    except sqlite3.OperationalError as e:
        if "no such table" not in str(e):
            raise  # e.g. "database is locked": the caller says "try again"
        return s
    finally:
        con.close()
    for created_at, audio_path, duration, corrected in rows:
        s["dictations"] += 1
        s["seconds"] += duration or 0
        s["corrected"] += bool(corrected)
        if not (audio / audio_path).is_file():
            s["audio_files_missing"] += 1
        d = _day(created_at)
        if d:
            s["per_day"][d] = s["per_day"].get(d, 0) + (duration or 0)
            s["first_at"] = min(s["first_at"] or created_at, created_at)
            s["last_at"] = max(s["last_at"] or created_at, created_at)
    return s


def _num(v) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError("not a number")
    v = float(v)  # OverflowError for ints beyond float range, caught by the caller
    if not math.isfinite(v):
        raise ValueError("not finite")
    return v


def _validate(d) -> dict:
    """Returns a clean copy of an untrusted summary, or raises ValueError."""
    if not isinstance(d, dict) or d.get("version") != SUMMARY_VERSION:
        raise ValueError("not a version 1 summary")
    if not isinstance(d["device"], str) or not isinstance(d["platform"], str):
        raise ValueError("bad device/platform")
    if not isinstance(d["per_day"], dict):
        raise ValueError("bad per_day")
    out = {"version": 1, "device": d["device"][:64], "platform": d["platform"][:16],
           "generated_at": str(d.get("generated_at", ""))[:32],
           "dictations": int(_num(d["dictations"])), "seconds": _num(d["seconds"]),
           "corrected": int(_num(d["corrected"])),
           "audio_files_missing": int(_num(d.get("audio_files_missing", 0))),
           "storage_bytes": int(_num(d["storage_bytes"])),
           "per_day": {}}
    for k in ("first_at", "last_at"):
        out[k] = d[k][:32] if isinstance(d.get(k), str) else None
    for day, secs in d["per_day"].items():
        if _day(day) == day:
            out["per_day"][day] = _num(secs)
    return out


def read_sync_folder(folder: str, own_device: str) -> tuple[list[dict], list[str]]:
    summaries, warnings, seen = [], [], set()
    if not Path(folder).is_dir():
        return [], [f"Sync folder {folder} does not exist or is not a folder"]
    try:
        # scandir (unlike Path.glob) raises PermissionError; only real files, so a FIFO cannot hang us
        with os.scandir(folder) as it:
            files = sorted(Path(e.path) for e in it
                           if e.name.endswith(".json") and e.is_file(follow_symlinks=False))
    except OSError as e:
        return [], [f"Sync folder unreadable: {e.strerror or e}"]
    if len(files) > MAX_FILES:
        warnings.append(f"Sync folder has {len(files)} files; only the first {MAX_FILES} are read")
        files = files[:MAX_FILES]
    for f in files:
        try:
            if f.stat().st_size > MAX_BYTES:
                raise ValueError("file too large")
            s = _validate(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError) as e:
            warnings.append(f"Skipped {f.name}: {type(e).__name__}")
            continue
        if s["device"] == own_device:
            if f.stem != own_device:  # another device claiming this device's name
                warnings.append(f"Skipped {f.name}: duplicate device name")
            continue
        if s["device"] in seen:
            warnings.append(f"Skipped {f.name}: duplicate device name")
            continue
        seen.add(s["device"])
        summaries.append(s)
    return summaries, warnings


def write_own_summary(folder: str, summary: dict) -> str | None:
    """Puts <device>.json into the sync folder (the sync client uploads it). Returns a warning
    on failure."""
    if not Path(folder).is_dir():
        return f"Sync folder {folder} does not exist or is not a folder"
    target = Path(folder) / f"{summary['device']}.json"
    tmp = target.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(summary), encoding="utf-8")
        os.replace(tmp, target)
    except OSError as e:
        return f"Could not write {target.name} to the sync folder: {e.strerror or e}"
    return None


def build(cfg: Config, data_dir: Path = DATA_DIR, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    local = local_summary(data_dir, now)
    warnings, others = [], []
    if cfg.sync_folder:
        warning = write_own_summary(cfg.sync_folder, local)
        if warning:
            warnings.append(warning)
        else:
            others, warnings = read_sync_folder(cfg.sync_folder, local["device"])
    devices = [local, *others]
    per_day: dict[str, float] = {}
    for d in devices:
        for day, secs in d["per_day"].items():
            per_day[day] = per_day.get(day, 0) + secs
    per_week: dict[str, float] = {}
    for day, secs in per_day.items():
        monday = (date.fromisoformat(day) - timedelta(days=date.fromisoformat(day).weekday()))
        per_week[monday.isoformat()] = per_week.get(monday.isoformat(), 0) + secs
    target = cfg.target_hours
    if target <= 0:
        warnings.append("target_hours must be above 0; using 10")
        target = 10
    return {"devices": devices, "now": now.isoformat(timespec="seconds"), "today": now.date().isoformat(),
            "total": {"dictations": sum(d["dictations"] for d in devices),
                      "seconds": sum(d["seconds"] for d in devices),
                      "corrected": sum(d["corrected"] for d in devices),
                      "storage_bytes": sum(d["storage_bytes"] for d in devices),
                      "audio_files_missing": local["audio_files_missing"]},
            "per_day": per_day, "per_week": per_week, "target_hours": target,
            "milestones": MILESTONES, "warnings": warnings, "sync_folder": cfg.sync_folder,
            "this_device": local["device"]}


_CSS = """
:root{--bg:#F9FAFB;--card:#fff;--fg:#111827;--mute:#6B7280;--line:#E5E7EB;--accent:#4F46E5}
@media (prefers-color-scheme:dark){:root{--bg:#111827;--card:#1F2937;--fg:#F9FAFB;--mute:#9CA3AF;--line:#374151;--accent:#818CF8}}
body{margin:0;padding:32px;background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,"Segoe UI",sans-serif}
main{max-width:900px;margin:auto}h1{margin:0 0 4px}h2{margin:28px 0 8px;font-size:16px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-top:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card b{display:block;font-size:28px;color:var(--accent)}.card span,.mute{color:var(--mute);font-size:13px}
.bar{position:relative;height:16px;background:var(--line);border-radius:8px;margin:10px 0 24px}
.bar i{position:absolute;left:0;top:0;bottom:0;background:var(--accent);border-radius:8px}
.bar u{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--fg);opacity:.5}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line)}
td,th{padding:8px 10px;text-align:left;border-bottom:1px solid var(--line)}
svg{width:100%;height:auto;background:var(--card);border:1px solid var(--line);border-radius:12px}
svg rect{fill:var(--accent)}svg text{fill:var(--mute);font-size:10px}
.warn{color:#B45309}ul{padding-left:20px}.done{color:var(--accent)}
"""


def _chart(values: list[tuple[str, float]]) -> str:
    """Inline SVG bar chart; values are (label, seconds), drawn as hours."""
    hrs = [(label, s / 3600) for label, s in values]
    top = max((h for _, h in hrs), default=0)
    if top <= 0:
        return '<p class="mute">No dictations yet</p>'
    w, h, n = 600, 160, len(hrs)
    step = w / n
    out = [f'<svg viewBox="0 0 {w} {h + 28}" role="img">',
           f'<text x="2" y="10">{top:.2f} h</text>']
    for i, (label, v) in enumerate(hrs):
        bh = v / top * h
        out.append(f'<rect x="{i * step + 2:.1f}" y="{h + 14 - bh:.1f}" width="{step - 4:.1f}" '
                   f'height="{bh:.1f}"><title>{html.escape(label)}: {v:.2f} h</title></rect>')
    out.append(f'<text x="2" y="{h + 26}">{html.escape(hrs[0][0])}</text>'
               f'<text x="{w - 2}" y="{h + 26}" text-anchor="end">{html.escape(hrs[-1][0])}</text></svg>')
    return "".join(out)


def render(m: dict) -> str:
    e = html.escape
    t = m["total"]
    hours = t["seconds"] / 3600
    target = m["target_hours"]
    frac = min(hours / target, 1)
    today = date.fromisoformat(m["today"])
    days = [((today - timedelta(days=i)).isoformat()) for i in range(29, -1, -1)]
    monday = today - timedelta(days=today.weekday())
    weeks = [(monday - timedelta(weeks=i)).isoformat() for i in range(11, -1, -1)]
    pct = f"{t['corrected'] / t['dictations'] * 100:.0f}% of total" if t["dictations"] else "0% of total"
    ticks = "".join(f'<u style="left:{v / target * 100:.1f}%"></u>' for v, _ in m["milestones"] if v < target)
    nxt = next((v for v, _ in m["milestones"] if v > hours), None)
    miles = "".join(
        f'<li class="{"done" if hours >= v else ""}">{"&#10003; " if hours >= v else ""}{v} h: {e(txt)}'
        f'{" (next)" if v == nxt else ""}</li>' for v, txt in m["milestones"])
    rows = "".join(
        f'<tr><td>{e(d["device"])}{" <span class=mute>(this device)</span>" if d["device"] == m["this_device"] else ""}'
        f'</td><td>{e(d["platform"])}</td><td>{d["dictations"]}</td><td>{d["seconds"] / 3600:.1f}</td>'
        f'<td>{e(d["last_at"] or "-")}</td></tr>' for d in m["devices"])
    if m["sync_folder"]:
        sync = f'<p>Folder: <code>{e(m["sync_folder"])}</code></p>'
    else:
        sync = ("<p>Not set. Put a Google Drive (or any synced) folder path in "
                "<code>[dashboard] sync_folder</code>; each device writes <code>&lt;device&gt;.json</code> "
                "there and this page adds them up.</p>")
    warns = "".join(f'<li class="warn">{e(w)}</li>' for w in m["warnings"])
    missing = (f'<p class="warn">{t["audio_files_missing"]} audio file(s) are missing on this device.</p>'
               if t["audio_files_missing"] else "")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>Voice Tool dashboard</title><style>{_CSS}</style></head>
<body><main><h1>Voice Tool: Jarvis training data</h1>
<p class="mute">Generated {e(m["now"])}</p>
<div class="cards">
<div class="card"><span>Hours</span><b data-stat="hours">{hours:.1f}</b><span data-stat="seconds">{t["seconds"]:.1f}</span><span> seconds</span></div>
<div class="card"><span>Dictations</span><b data-stat="dictations">{t["dictations"]}</b></div>
<div class="card"><span>Corrected</span><b data-stat="corrected">{t["corrected"]}</b><span>{pct}</span></div>
<div class="card"><span>Storage</span><b data-stat="storage">{t["storage_bytes"] / 1e9:.2f}</b><span>GB</span></div>
</div>
<h2>Progress toward {target:g} hours: {frac * 100:.0f}%</h2>
<div class="bar"><i style="width:{frac * 100:.1f}%"></i>{ticks}</div>
<ul>{miles}</ul>{missing}
<h2>Hours per day (last 30 days)</h2>{_chart([(d, m["per_day"].get(d, 0)) for d in days])}
<h2>Hours per week (last 12 weeks, from Monday)</h2>{_chart([(w, m["per_week"].get(w, 0)) for w in weeks])}
<h2>Devices</h2>
<table><tr><th>Device</th><th>Platform</th><th>Dictations</th><th>Hours</th><th>Last dictation</th></tr>{rows}</table>
<h2>Sync folder</h2>{sync}<ul>{warns}</ul>
</main></body></html>
"""


def open_dashboard(cfg: Config, opener: Callable[[str], object], data_dir: Path = DATA_DIR,
                   path: Path = DASHBOARD_PATH, now: datetime | None = None) -> Path:
    page = render(build(cfg, data_dir, now))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(page)
    os.replace(tmp, path)
    opener(str(path))
    return path
