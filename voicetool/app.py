"""Wires everything together. Threads: tkinter owns the main thread, the tray runs detached,
pynput listens on its own thread, and the pipeline has one worker. Anything that touches tkinter
is handed to the main thread through call_soon()."""
import logging
import logging.handlers
import os
import queue
import sqlite3
import sys
import threading
import tkinter as tk
from pathlib import Path
from typing import Callable

import win32api
import win32event
import winerror

from voicetool import dashboard
from voicetool.config import APP_DIR, CONFIG_PATH, DATA_DIR, Config, set_icon_theme

LOG_PATH = APP_DIR / "voicetool.log"

MUTEX_NAME = "VoiceTool.SingleInstance"
REOPEN_EVENT = "Local\\VoiceTool.Reopen"
TICK_MS = 30_000
PUMP_MS = 50
# (Hz, ms). Laptop speakers sleep when idle and take a moment to wake: a 60 ms beep ends
# before they do and is never heard. 300 ms was measured as audible.
_TONES = {"start": (880, 300), "stop": (660, 300)}


def beep_tone(kind: str) -> tuple[int, int]:
    return _TONES[kind]


def fallback_notice(label: str) -> str | None:
    if "fallback" in label:
        return f"GPU unavailable — using {label.split(' ')[0]} model on CPU"
    return None


def setup_crash_log(path: Path) -> None:
    """pythonw has no console, so uncaught errors would vanish. Send them to a log file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("voicetool")
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=1,
                                                   encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

    def log_main(exc_type, exc, tb):
        logger.error("Uncaught error", exc_info=(exc_type, exc, tb))

    def log_thread(args):
        logger.error("Uncaught error in thread %s", args.thread.name if args.thread else "?",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = log_main
    threading.excepthook = log_thread


def acquire_single_instance(name: str = MUTEX_NAME):
    handle = win32event.CreateMutex(None, False, name)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    return handle


def signal_running_instance(name: str = REOPEN_EVENT) -> bool:
    """Asks the copy that is already running to open Recent Dictations. False if it isn't listening."""
    try:
        event = win32event.OpenEvent(win32event.EVENT_MODIFY_STATE, False, name)
    except Exception:  # pywintypes.error: no such event
        return False
    try:
        win32event.SetEvent(event)
    finally:
        win32api.CloseHandle(event)
    return True


def listen_for_reopen(on_reopen: Callable[[], None], name: str = REOPEN_EVENT) -> threading.Thread:
    """Calls on_reopen (on its own thread: hand off to tk with call_soon) each time a second
    launch signals this copy."""
    event = win32event.CreateEvent(None, False, False, name)  # auto-reset

    def loop():
        while True:
            win32event.WaitForSingleObject(event, win32event.INFINITE)
            try:
                on_reopen()
            except Exception:
                logging.getLogger("voicetool").exception("reopen failed")

    t = threading.Thread(target=loop, daemon=True, name="reopen")
    t.start()
    return t


class App:
    def __init__(self, cfg: Config, root: tk.Tk, store, models,
                 make_pipeline: Callable, make_tray: Callable,
                 opener: Callable[[str], None] = os.startfile,
                 open_corrections_window: Callable | None = None):
        self.cfg = cfg
        self.root = root
        self.store = store
        self.store_dir = DATA_DIR
        self.models = models
        self.opener = opener
        if open_corrections_window is None:
            from voicetool.win.corrections import open_window as open_corrections_window
        self._open_corrections_window = open_corrections_window
        self.stopping = False
        self.restart_requested = False
        self.config_path = CONFIG_PATH
        self.icon_theme = cfg.icon_theme
        self._calls: queue.Queue = queue.Queue()
        self.tray = make_tray(self)
        self.pipeline = make_pipeline(self)
        self.pipeline.open_corrections = lambda: self.call_soon(self.open_corrections)
        self.models.on_loaded = self._on_loaded
        # pythonw has no stderr, so tk's default error printer would lose these.
        self.root.report_callback_exception = lambda exc_type, exc, tb: logging.getLogger(
            "voicetool").error("Error in window callback", exc_info=(exc_type, exc, tb))
        self.root.after(PUMP_MS, self._pump)

    # --- main-thread hand-off ---
    def call_soon(self, fn: Callable[[], None]) -> None:
        self._calls.put(fn)

    def _pump(self) -> None:
        try:
            while not self._calls.empty():
                fn = self._calls.get()
                try:
                    fn()
                except Exception:  # one failed action must not stop all later ones
                    logging.getLogger("voicetool").exception("Action failed")
        finally:
            self.root.after(PUMP_MS, self._pump)

    # --- used by the pipeline ---
    def notify(self, msg: str) -> None:
        self.tray.notify(msg)

    def set_state(self, state: str) -> None:
        self.tray.set_state(state)

    def _on_loaded(self, label: str) -> None:
        logging.getLogger("voicetool").info("model loaded: %s", label)
        notice = fallback_notice(label)
        if notice:
            self.notify(notice)

    # --- tray menu ---
    def status(self) -> dict:
        return {"model": self.models.label, "bytes": self.store.total_bytes(),
                "logging": self.pipeline.logging, "keep_loaded": self.models.keep_loaded,
                "dark_icon": self.icon_theme == "dark"}

    def toggle_logging(self) -> None:
        self.pipeline.logging = not self.pipeline.logging

    def toggle_keep_loaded(self) -> None:
        self.models.keep_loaded = not self.models.keep_loaded

    def toggle_dark_icon(self) -> None:
        """Main thread (via call_soon). The shortcuts point at VoiceTool.ico, so redrawing that
        one file changes every shortcut."""
        from voicetool.win import icon
        new = "indigo" if self.icon_theme == "dark" else "dark"
        try:
            set_icon_theme(new, self.config_path)
        except (OSError, ValueError):
            logging.getLogger("voicetool").exception("could not save the icon setting")
            self.notify("Could not save the setting; the icon changes for this session only.")
        self.icon_theme = new
        try:
            icon.save_ico(str(icon.ICO_PATH), new)
            icon.refresh_shortcut_icons()
        except Exception:
            logging.getLogger("voicetool").exception("could not redraw the icon")
            self.notify("Could not update the icon.")

    def open_dashboard(self, wait: bool = False) -> None:
        def run():
            try:
                dashboard.open_dashboard(self.cfg, self.opener, self.store_dir)
            except sqlite3.OperationalError:
                self.notify("Dashboard: database busy, try again.")
            except Exception as e:
                logging.getLogger("voicetool").exception("dashboard failed")
                self.notify(f"Dashboard failed: {e}")
        t = threading.Thread(target=run, daemon=True, name="dashboard")
        t.start()
        if wait:
            t.join()

    def unload(self) -> None:
        # Waits for any dictation in progress, so keep it off the UI and tray threads.
        threading.Thread(target=self.models.unload, daemon=True).start()

    def open_data(self) -> None:
        self.opener(str(self.store_dir))

    def open_corrections(self) -> None:
        self._open_corrections_window(self.root, self.store)

    def start(self, tick_ms: int = TICK_MS) -> None:
        self.tray.start()
        logging.getLogger("voicetool").info("ready: hold %s to dictate", self.cfg.talk_key)

        def tick():
            if self.stopping:
                return
            self.models.tick()
            self.root.after(tick_ms, tick)

        self.root.after(tick_ms, tick)

    def restart(self) -> None:
        """Quits, then main() starts a fresh copy once this one has let go of the tray."""
        self.restart_requested = True
        self.quit()

    def quit(self) -> None:
        # Runs on the tray thread: only the queue may be used to reach tk.
        self.stopping = True
        self.tray.stop()
        self.call_soon(self.root.quit)


def main() -> None:
    import winsound

    from voicetool.config import load_config
    from voicetool.hotkeys import HotkeyMachine
    from voicetool.model_manager import ModelManager
    from voicetool.pipeline import Pipeline
    from voicetool.recorder import Recorder, RecorderError, find_input_device
    from voicetool.store import Store
    from voicetool.transcriber import load_model, transcribe
    from voicetool.win.keyboard import start_listener
    from voicetool.win.paste import deliver, foreground
    from voicetool.win.tray import Tray

    setup_crash_log(LOG_PATH)
    logging.getLogger("voicetool").info("starting")
    mutex = acquire_single_instance()
    if mutex is None:
        # Opening the shortcut again means "show me Voice Tool": open Recent Dictations.
        if not signal_running_instance():
            win32api.MessageBox(0, "Voice Tool is already running (see the tray).", "Voice Tool")
        return

    cfg = load_config()
    root = tk.Tk()
    root.withdraw()
    store = Store(DATA_DIR)
    models = ModelManager(lambda: load_model(cfg), cfg.idle_unload_minutes * 60)
    models.keep_loaded = cfg.keep_loaded

    mic_problem = None
    try:
        device = find_input_device(cfg.input_device)
    except RecorderError as e:
        device, mic_problem = None, f"{e}. Using the Windows default mic."

    def beep(kind: str) -> None:
        threading.Thread(target=winsound.Beep, args=beep_tone(kind), daemon=True).start()

    app = App(
        cfg, root, store, models,
        make_pipeline=lambda a: Pipeline(cfg, Recorder(device=device), models, store, deliver, foreground,
                                         transcribe, a.notify, beep, a.set_state),
        make_tray=lambda a: Tray(a.status, a.toggle_logging, a.unload, a.toggle_keep_loaded,
                                 a.open_data, lambda: a.call_soon(a.open_corrections), a.quit,
                                 a.restart, lambda: a.call_soon(a.toggle_dark_icon), a.open_dashboard),
    )
    machine = HotkeyMachine(cfg.talk_key, cfg.corrections_key, cfg.delete_last_key)
    listener = start_listener(machine, app.pipeline.on_event)
    app.start()
    listen_for_reopen(lambda: app.call_soon(app.open_corrections))
    logging.getLogger("voicetool").info("microphone: %s", app.pipeline.recorder.device_name)
    if mic_problem:
        app.notify(mic_problem)
    try:
        root.mainloop()
    finally:
        listener.stop()
    if app.restart_requested:
        from voicetool.relaunch import relaunch
        logging.getLogger("voicetool").info("restarting")
        win32api.CloseHandle(mutex)  # or the new copy thinks this one is still running
        relaunch()
