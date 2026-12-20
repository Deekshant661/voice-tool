import json
import sqlite3
from datetime import datetime

import pytest

from voicetool import dashboard
from voicetool.config import Config

NOW = datetime(2026, 12, 20, 12, 0, 0)


def make_store(tmp_path, rows):
    """rows: (created_at, duration_s, corrected_text, audio_exists)"""
    (tmp_path / "audio").mkdir()
    db = sqlite3.connect(tmp_path / "dictations.db")
    db.execute("CREATE TABLE dictations (id INTEGER PRIMARY KEY, created_at TEXT, audio_path TEXT,"
               " duration_s REAL, raw_text TEXT, cleaned_text TEXT, corrected_text TEXT,"
               " window_title TEXT, process_name TEXT)")
    for i, (at, dur, corr, exists) in enumerate(rows):
        db.execute("INSERT INTO dictations (created_at, audio_path, duration_s, raw_text, cleaned_text,"
                   " corrected_text, window_title, process_name) VALUES (?,?,?,?,?,?,?,?)",
                   (at, f"{i}.flac", dur, "r", "c", corr, "w", "p"))
        if exists:
            (tmp_path / "audio" / f"{i}.flac").write_bytes(b"x" * 100)
    db.commit()
    db.close()


ROWS = [("2026-12-19T09:00:00", 1800.0, "fixed", True),
        ("2026-12-19T10:00:00", 1800.0, None, True),
        ("2026-12-20T09:00:00", 3600.0, "", False),   # empty correction does not count; FLAC missing
        ("not a date", 100.0, None, True)]             # counted in totals, left out of per_day


def test_local_summary_exact_numbers(tmp_path):
    make_store(tmp_path, ROWS)
    s = dashboard.local_summary(tmp_path, NOW)
    assert (s["dictations"], s["seconds"], s["corrected"], s["audio_files_missing"]) == (4, 7300.0, 1, 1)
    assert s["per_day"] == {"2026-12-19": 3600.0, "2026-12-20": 3600.0}
    assert s["first_at"] == "2026-12-19T09:00:00" and s["last_at"] == "2026-12-20T09:00:00"
    assert s["storage_bytes"] == 300 + (tmp_path / "dictations.db").stat().st_size


def test_empty_dir_missing_table_and_no_db_created(tmp_path):
    s = dashboard.local_summary(tmp_path, NOW)
    assert s["dictations"] == 0 and s["seconds"] == 0 and s["per_day"] == {} and s["first_at"] is None
    assert not (tmp_path / "dictations.db").exists()
    sqlite3.connect(tmp_path / "dictations.db").close()
    assert dashboard.local_summary(tmp_path, NOW)["dictations"] == 0


def test_locked_database_raises_for_the_caller_to_report(tmp_path):
    make_store(tmp_path, ROWS)
    w = sqlite3.connect(tmp_path / "dictations.db", isolation_level=None)
    w.execute("PRAGMA journal_mode=DELETE")
    w.execute("BEGIN EXCLUSIVE")
    try:
        with pytest.raises(sqlite3.OperationalError):
            con = sqlite3.connect(f"file:{tmp_path / 'dictations.db'}?mode=ro", uri=True, timeout=0.1)
            con.execute("SELECT * FROM dictations")
    finally:
        w.execute("ROLLBACK")


def good(device, seconds=3600, day="2026-12-18"):
    return {"version": 1, "device": device, "platform": "win32", "generated_at": "x",
            "dictations": 10, "seconds": seconds, "corrected": 2, "audio_files_missing": 0,
            "storage_bytes": 5, "first_at": day + "T01:00:00", "last_at": day + "T02:00:00",
            "per_day": {day: seconds}}


def test_sync_folder_good_bad_wrong_shape_and_own_name(tmp_path):
    sync = tmp_path / "sync"
    sync.mkdir()
    (sync / "other.json").write_text(json.dumps(good("other")))
    (sync / "x.json").write_text("{bad")
    (sync / "shape.json").write_text(json.dumps({"version": 1, "device": "s"}))
    (sync / "wrongnum.json").write_text(json.dumps({**good("w"), "dictations": "lots"}))
    (sync / "me.json").write_text(json.dumps(good("me")))        # our own file: silently ignored
    (sync / "imposter.json").write_text(json.dumps(good("me")))    # someone else using our name
    (sync / "big.json").write_text(" " * 1_100_000)
    got, warns = dashboard.read_sync_folder(str(sync), "me")
    assert [g["device"] for g in got] == ["other"]
    text = " ".join(warns)
    for name in ("x.json", "shape.json", "wrongnum.json", "big.json"):
        assert name in text
    assert "imposter.json: duplicate device name" in text and "me.json" not in text


def test_sync_folder_missing_gives_a_warning(tmp_path):
    got, warns = dashboard.read_sync_folder(str(tmp_path / "nope"), "me")
    assert got == [] and "not a folder" in warns[0]
    cfg = Config(sync_folder=str(tmp_path / "nope"))
    m = dashboard.build(cfg, tmp_path / "d", NOW)
    assert "does not exist" in m["warnings"][0] and len(m["devices"]) == 1


def test_build_adds_devices_and_writes_own_summary(tmp_path):
    (tmp_path / "d").mkdir()
    make_store(tmp_path / "d", ROWS)
    sync = tmp_path / "sync"
    sync.mkdir()
    (sync / "other.json").write_text(json.dumps(good("other", 3600, "2026-12-19")))
    m = dashboard.build(Config(sync_folder=str(sync)), tmp_path / "d", NOW)
    assert len(m["devices"]) == 2
    assert m["total"]["seconds"] == 7300 + 3600 and m["total"]["dictations"] == 14
    assert m["per_day"]["2026-12-19"] == 7200
    assert m["per_week"]["2026-12-14"] == 7200 + 3600  # ISO week starting Monday 14 Dec
    mine = json.loads((sync / f"{dashboard.device_name()}.json").read_text())
    assert mine["dictations"] == 4 and "raw_text" not in json.dumps(mine)


def test_bad_target_hours_falls_back_to_ten(tmp_path):
    m = dashboard.build(Config(target_hours=0), tmp_path, NOW)
    assert m["target_hours"] == 10 and m["warnings"]


def test_render_escapes_everything(tmp_path):
    bad = good("<script>alert(1)</script>")
    sync = tmp_path / "s"
    sync.mkdir()
    (sync / "evil.json").write_text(json.dumps(bad))
    (sync / "<b>.json").write_text("{")
    m = dashboard.build(Config(sync_folder=str(sync)), tmp_path / "d", NOW)
    page = dashboard.render(m)
    assert "<script>" not in page and "&lt;script&gt;" in page and "<b>" not in page
    assert "Content-Security-Policy" in page and "https://" not in page and "http://" not in page


def test_open_dashboard_writes_the_file_and_calls_the_opener(tmp_path):
    make_store(tmp_path, ROWS)
    opened = []
    out = tmp_path / "out" / "dashboard.html"
    p = dashboard.open_dashboard(Config(), opened.append, tmp_path, out, NOW)
    assert p == out and opened == [str(out)]
    page = out.read_text()
    assert 'data-stat="dictations">4<' in page and 'data-stat="seconds">7300.0<' in page
    assert 'data-stat="corrected">1<' in page and 'data-stat="hours">2.0<' in page
    assert oct(out.stat().st_mode & 0o777) == "0o600"
    assert not out.with_suffix(".tmp").exists()


def test_empty_dashboard_renders(tmp_path):
    page = dashboard.render(dashboard.build(Config(), tmp_path, NOW))
    assert "No dictations yet" in page and 'data-stat="dictations">0<' in page
    assert "Not set." in page
