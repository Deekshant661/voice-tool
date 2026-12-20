"""Wires everything together on macOS. Threads: the menu bar (AppKit) owns the main thread,
pynput listens on its own, and the pipeline has its control and worker threads."""
import fcntl
import logging
import logging.handlers
import sqlite3
import struct
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

from voicetool import dashboard
from voicetool.config import APP_DIR, CONFIG_PATH, DATA_DIR, Config, set_icon_theme
from voicetool.mac import icon as app_icon

LOG_PATH = APP_DIR / "voicetool.log"
LOCK_PATH = APP_DIR / "voicetool.lock"
TICK_S = 30
# A dictation in progress is never cut off by Quit: it may be mid-paste holding the clipboard.
QUIT_WAIT_S = 3600.0
# Restart is how a stuck tool gets going again, so it only waits a little.
RESTART_WAIT_S = 10.0
SOUNDS = {"start": "/System/Library/Sounds/Pop.aiff", "stop": "/System/Library/Sounds/Tink.aiff"}
log = logging.getLogger("voicetool")
_reopen_handler = None  # AppKit does not keep a reference to the handler object


def setup_log(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=1,
                                                   encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    sys.excepthook = lambda t, e, tb: log.error("Uncaught error", exc_info=(t, e, tb))
    threading.excepthook = lambda a: log.error(
        "Uncaught error in thread %s", a.thread.name if a.thread else "?",
        exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def acquire_single_instance(path: Path = LOCK_PATH):
    """Returns the open lock file (keep it open while running), or None if already running."""
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    return f


def beep(kind: str, run: Callable[[list[str]], object] = subprocess.Popen) -> None:
    run(["afplay", SOUNDS[kind]])  # Popen returns at once; the sound plays on its own


class MacApp:
    def __init__(self, cfg: Config, store, models, pipeline, bar, launcher, listener,
                 release: Callable[[], None], run: Callable[[list[str]], object] = subprocess.Popen):
        self.cfg, self.store, self.models, self.pipeline = cfg, store, models, pipeline
        self.bar, self.launcher, self.listener = bar, launcher, listener
        self.data_dir = DATA_DIR
        self.config_path = CONFIG_PATH
        self.icon_theme = cfg.icon_theme
        self._release = release
        self._run = run
        self.restarting = False
        self.lock = None  # the single-instance lock file, set by main()
        self.relaunch = None  # set by main(); replaces this process with a fresh copy

    def status(self) -> dict:
        return {"model": self.models.label, "bytes": self.store.total_bytes(),
                "logging": self.pipeline.logging, "keep_loaded": self.models.keep_loaded,
                "dark_icon": self.icon_theme == "dark"}

    def toggle_logging(self) -> None:
        self.pipeline.logging = not self.pipeline.logging

    def toggle_keep_loaded(self) -> None:
        self.models.keep_loaded = not self.models.keep_loaded

    def toggle_dark_icon(self) -> None:
        """Main thread (a menu callback). The icon is a Finder custom icon on the app, which leaves
        the code signature, and so the microphone and keyboard permissions, alone."""
        new = "indigo" if self.icon_theme == "dark" else "dark"
        try:
            set_icon_theme(new, self.config_path)
        except (OSError, ValueError):
            log.exception("could not save the icon setting")
            self.bar.notify("Could not save the setting; the icon changes for this session only.")
        self.icon_theme = new
        path = app_icon.installed_app_path()
        if not (path and app_icon.apply_app_icon(path, new)):
            self.bar.notify("Icon saved; rebuild the app with scripts/make-mac-app.sh to apply it.")

    def open_dashboard(self, wait: bool = False) -> None:
        def run():
            try:
                dashboard.open_dashboard(self.cfg, lambda p: self._run(["open", p]), self.data_dir)
            except sqlite3.OperationalError:
                self.bar.notify("Dashboard: database busy, try again.")
            except Exception as e:
                log.exception("dashboard failed")
                self.bar.notify(f"Dashboard failed: {e}")
        t = threading.Thread(target=run, daemon=True, name="dashboard")
        t.start()
        if wait:
            t.join()

    def tick(self) -> None:
        # A dictation can reload the model between the unload and here; then keep it.
        if self.models.tick() and not self.models.is_loaded:
            self._release()
        self.listener.check()

    def unload(self, wait: bool = False) -> None:
        def run():
            self.models.unload()  # waits for any dictation in progress
            if not self.models.is_loaded:
                self._release()
        t = threading.Thread(target=run, daemon=True)
        t.start()
        if wait:
            t.join()

    def open_data(self) -> None:
        self._run(["open", str(self.data_dir)])

    def open_corrections(self) -> None:
        self.launcher.open()

    def restart(self) -> None:
        """Drains, then replaces this process with a fresh copy. rumps' quit calls AppKit's
        terminate, which exits the process, so nothing after bar.start() would ever run."""
        self.restarting = True
        self.listener.stop()

        def finish():
            self.pipeline.drain(RESTART_WAIT_S)
            self.bar.call_soon(self._relaunch)  # exec from the main thread

        threading.Thread(target=finish, daemon=True, name="restart").start()

    def _relaunch(self) -> None:
        if self.lock is not None:
            self.lock.close()  # free the flock so the new image can take it
        log.info("restarting")
        if self.relaunch is None:
            self.bar.stop()  # no relaunch hook: plain quit
        else:
            self.relaunch()  # execv: does not return

    def quit(self, wait_s: float = QUIT_WAIT_S) -> None:
        """Stops new dictations at once; the app exits when the current one is finished."""
        self.listener.stop()

        def finish():
            self.pipeline.drain(wait_s)
            self.bar.call_soon(self.bar.stop)  # AppKit: only from the main thread

        threading.Thread(target=finish, daemon=True, name="quit").start()


def install_reopen_handler(on_reopen: Callable[[], None]):
    """Double-clicking the app while it runs makes macOS send it a 'reopen' Apple Event instead
    of starting a second copy; answer it by calling on_reopen. Call this once the AppKit loop
    is running, or AppKit installs its own handler over this one."""
    global _reopen_handler
    from Foundation import NSAppleEventManager, NSObject

    class ReopenHandler(NSObject):
        def handle_withReply_(self, event, reply):
            on_reopen()

    def fourcc(code: str) -> int:
        return struct.unpack(">I", code.encode())[0]

    _reopen_handler = ReopenHandler.alloc().init()
    NSAppleEventManager.sharedAppleEventManager().setEventHandler_andSelector_forEventClass_andEventID_(
        _reopen_handler, b"handle:withReply:", fourcc("aevt"), fourcc("rapp"))
    return _reopen_handler


def main(run: Callable[[list[str]], object] = subprocess.run) -> None:
    import rumps

    from voicetool.config import load_config
    from voicetool.hotkeys import HotkeyMachine
    from voicetool.mac import paste
    from voicetool.mac.corrections import CorrectionsLauncher
    from voicetool.mac.keyboard import start_listener
    from voicetool.mac.menubar import MenuBar
    from voicetool.mac.transcriber import load_model, release, transcribe
    from voicetool.model_manager import ModelManager
    from voicetool.pipeline import Pipeline
    from voicetool.recorder import RecorderError, find_input_device
    from voicetool.mac.recorder import MacRecorder
    from voicetool.store import Store

    setup_log(LOG_PATH)
    log.info("starting")
    lock = acquire_single_instance(LOCK_PATH)
    if lock is None:
        log.info("already running, exiting")
        print("Voice Tool is already running (see the menu bar).")
        # Started from the app icon there is no terminal, so say it where it can be seen.
        run(["osascript", "-e", 'display notification "Already running: look for VT in the '
             'menu bar." with title "Voice Tool"'])
        return

    cfg = load_config()
    store = Store(DATA_DIR)
    models = ModelManager(lambda: load_model(cfg), cfg.idle_unload_minutes * 60)
    models.keep_loaded = cfg.keep_loaded
    mic_problem = None
    try:
        device = find_input_device(cfg.input_device)
    except RecorderError as e:
        device, mic_problem = None, f"{e}. Using the default microphone."

    holder: dict = {}
    bar = MenuBar(lambda: holder["app"].status(), {
        "logging": lambda: holder["app"].toggle_logging(),
        "keep": lambda: holder["app"].toggle_keep_loaded(),
        "unload": lambda: holder["app"].unload(),
        "corrections": lambda: holder["app"].open_corrections(),
        "data": lambda: holder["app"].open_data(),
        "dark": lambda: holder["app"].toggle_dark_icon(),
        "dashboard": lambda: holder["app"].open_dashboard(),
        "restart": lambda: holder["app"].restart(),
        "quit": lambda: holder["app"].quit(),
    })
    pipeline = Pipeline(cfg, MacRecorder(device=device), models, store, paste.deliver,
                        paste.foreground, transcribe, bar.notify, beep, bar.set_state,
                        notices=paste.MAC_NOTICES)
    launcher = CorrectionsLauncher()
    pipeline.open_corrections = launcher.open
    machine = HotkeyMachine(cfg.talk_key, cfg.corrections_key, cfg.delete_last_key)
    listener, full = start_listener(machine, pipeline.on_event)
    app = MacApp(cfg, store, models, pipeline, bar, launcher, listener, release)
    holder["app"] = app
    app.lock = lock
    from voicetool.relaunch import relaunch
    app.relaunch = relaunch
    models.on_loaded = lambda label: log.info("model loaded: %s", label)
    rumps.Timer(lambda _: app.tick(), TICK_S).start()

    log.info("ready: hold %s to dictate; microphone: %s; accessibility: %s",
             cfg.talk_key, pipeline.recorder.device_name, "yes" if full else "NO")
    if not full:
        bar.notify("Accessibility is off for this terminal: dictation works, but pasting and "
                   "Option shortcuts won't. Enable it in System Settings, then restart.")
    if mic_problem:
        bar.notify(mic_problem)
    # bar.start() runs the queue only after AppKit is up, which is when the handler must go in.
    bar.call_soon(lambda: install_reopen_handler(lambda: (
        log.info("reopen: opening recent dictations"), bar.call_soon(app.open_corrections))))
    try:
        bar.start()
    finally:
        listener.stop()
        lock.close()
    if app.restarting:
        from voicetool.relaunch import relaunch
        log.info("restarting")
        relaunch()
