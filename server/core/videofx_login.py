"""Google sign-in for VideoFX / Flow, shown inside the studio page.

VideoFX has no official sign-in for other apps, so the studio drives a real browser
that keeps its own saved profile. On a server that browser has no screen, so this
module runs it on a hidden screen, sends pictures of it to the web page and passes
the person's clicks and typing back. Typed text is never logged or stored here.
"""
import base64
import contextlib
import json
import logging
import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time

START_URL = "https://labs.google/fx/tools/flow"
SIGN_IN_URL = "https://accounts.google.com/signin"
VIEW_W, VIEW_H = 1280, 800
IDLE_LIMIT = 15 * 60          # close the sign-in browser after this long without a click or key
HARD_LIMIT = 30 * 60
ALLOWED_KEYS = {"Enter", "Backspace", "Tab", "Escape", "Delete", "ArrowLeft", "ArrowRight", "ArrowUp",
                "ArrowDown", "Home", "End", "PageUp", "PageDown", "Control+a", "Shift+Tab"}

# Only one browser may use the saved profile at a time (sign-in window or a video job).
PROFILE_LOCK = threading.Lock()


def _die_with_parent():
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except Exception:
        pass


@contextlib.contextmanager
def browser_env():
    """Environment for a visible (non-headless) browser. On a server without a screen a hidden one is started."""
    has_screen = not sys.platform.startswith("linux") or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if has_screen:
        yield dict(os.environ)
        return
    if not shutil.which("Xvfb"):
        raise RuntimeError("This server has no screen and Xvfb is not installed (apt install xvfb).")
    proc, number = None, None
    for n in range(99, 140):
        if os.path.exists(f"/tmp/.X11-unix/X{n}") or os.path.exists(f"/tmp/.X{n}-lock"):
            continue
        candidate = subprocess.Popen(["Xvfb", f":{n}", "-screen", "0", f"{VIEW_W + 160}x{VIEW_H + 240}x24", "-nolisten", "tcp"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=_die_with_parent)
        time.sleep(0.6)
        if candidate.poll() is None:
            proc, number = candidate, n
            break
    if proc is None:
        raise RuntimeError("Could not start a hidden screen for the browser.")
    try:
        yield {**os.environ, "DISPLAY": f":{number}"}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def launch_browser(playwright, profile_dir: str, env: dict):
    """Open the saved-profile browser: real Chrome when installed, else Playwright's Chromium."""
    options = dict(
        user_data_dir=profile_dir, headless=False, env=env,
        viewport={"width": VIEW_W, "height": VIEW_H},
        args=["--disable-blink-features=AutomationControlled", f"--window-size={VIEW_W},{VIEW_H + 90}",
              "--no-first-run", "--no-default-browser-check", "--password-store=basic"],
        ignore_default_args=["--enable-automation"],
    )
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        options["chromium_sandbox"] = False
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):  # left behind if a browser was killed
        with contextlib.suppress(OSError):
            os.remove(os.path.join(profile_dir, name))
    try:
        return playwright.chromium.launch_persistent_context(channel="chrome", **options)
    except Exception:
        return playwright.chromium.launch_persistent_context(**options)


def google_signed_in(context) -> bool:
    try:
        names = {c["name"] for c in context.cookies("https://accounts.google.com")}
    except Exception:
        return False
    return bool(names & {"SID", "__Secure-1PSID", "__Secure-3PSID"})


def _marker(profile_dir: str) -> str:
    return os.path.join(os.path.dirname(profile_dir), "videofx_account.json")


def saved_status(profile_dir: str) -> dict:
    try:
        with open(_marker(profile_dir), "r", encoding="utf-8") as f:
            info = json.load(f)
        return {"signed_in": bool(info.get("signed_in")), "since": info.get("since")}
    except Exception:
        return {"signed_in": False, "since": None}


def _save_status(profile_dir: str, signed_in: bool):
    with open(_marker(profile_dir), "w", encoding="utf-8") as f:
        json.dump({"signed_in": signed_in, "since": int(time.time()) if signed_in else None}, f)


class LoginSession:
    """One sign-in browser. Everything that touches the browser happens on its own thread."""

    def __init__(self, profile_dir: str):
        self.profile_dir = profile_dir
        self.state = "starting"       # starting | open | closed | failed
        self.error = ""
        self.signed_in = False
        self.url = ""
        self.frame = ""               # latest picture of the browser (base64 JPEG)
        self.frame_no = 0
        self._events = queue.Queue()
        self._stop = threading.Event()
        self._last_input = time.time()
        self._thread = threading.Thread(target=self._run, daemon=True, name="videofx-login")
        self._thread.start()

    @property
    def alive(self):
        return self.state in ("starting", "open")

    def send(self, events: list):
        self._last_input = time.time()
        for event in events[:200]:
            self._events.put(event)

    def stop(self):
        self._stop.set()

    def _apply(self, page, event: dict):
        kind = event.get("type")
        if kind == "click":
            page.mouse.click(max(0, min(VIEW_W, float(event.get("x", 0)))), max(0, min(VIEW_H, float(event.get("y", 0)))))
        elif kind == "text":
            text = str(event.get("text", ""))[:500]
            if text:
                page.keyboard.type(text, delay=15)
        elif kind == "key":
            if event.get("key") in ALLOWED_KEYS:
                page.keyboard.press(event["key"])
        elif kind == "scroll":
            page.mouse.wheel(0, max(-2000, min(2000, float(event.get("dy", 0)))))
        elif kind == "back":
            page.go_back()

    def _run(self):
        if not PROFILE_LOCK.acquire(timeout=1):
            self.state, self.error = "failed", "A VideoFX video is being made right now. Try again when it has finished."
            return
        try:
            from playwright.sync_api import sync_playwright
            os.makedirs(self.profile_dir, exist_ok=True)
            with browser_env() as env, sync_playwright() as p:
                context = launch_browser(p, self.profile_dir, env)
                try:
                    page = context.pages[0] if context.pages else context.new_page()
                    try:
                        # Not signed in yet: go straight to Google's sign-in, which then continues to Flow.
                        page.goto(START_URL if google_signed_in(context) else SIGN_IN_URL,
                                  wait_until="domcontentloaded", timeout=45000)
                    except Exception as e:
                        logging.warning(f"VideoFX sign-in: first page was slow to open: {e}")
                    self.state = "open"
                    started = time.time()
                    while not self._stop.is_set():
                        now = time.time()
                        if now - self._last_input > IDLE_LIMIT or now - started > HARD_LIMIT:
                            break
                        # A link may open a new tab; always show and control the newest one.
                        if context.pages and context.pages[-1] is not page:
                            page = context.pages[-1]
                            with contextlib.suppress(Exception):
                                page.set_viewport_size({"width": VIEW_W, "height": VIEW_H})
                        worked = False
                        while True:
                            try:
                                event = self._events.get_nowait()
                            except queue.Empty:
                                break
                            worked = True
                            try:
                                self._apply(page, event)
                            except Exception as e:
                                logging.debug(f"VideoFX sign-in: input skipped ({type(e).__name__})")
                        try:
                            shot = page.screenshot(type="jpeg", quality=55, timeout=8000)
                            self.frame = base64.b64encode(shot).decode("ascii")
                            self.frame_no += 1
                            self.url = page.url.split("?")[0]
                        except Exception:
                            pass
                        was_signed_in, self.signed_in = self.signed_in, google_signed_in(context)
                        if self.signed_in and not was_signed_in:
                            _save_status(self.profile_dir, True)
                            # Sign-in just finished: move on to Flow so its first-use screens can be accepted too.
                            if "labs.google" not in page.url and "flow.google" not in page.url:
                                with contextlib.suppress(Exception):
                                    page.goto(START_URL, wait_until="domcontentloaded", timeout=45000)
                        time.sleep(0.15 if worked else 0.35)
                    self.signed_in = google_signed_in(context)
                    _save_status(self.profile_dir, self.signed_in)
                finally:
                    with contextlib.suppress(Exception):
                        context.close()
            self.state = "closed"
        except Exception as e:
            logging.exception("VideoFX sign-in browser failed")
            self.state, self.error = "failed", str(e).splitlines()[0][:300]
        finally:
            self.frame = ""
            PROFILE_LOCK.release()


_session = None
_session_lock = threading.Lock()


def start(profile_dir: str) -> LoginSession:
    global _session
    with _session_lock:
        if _session is None or not _session.alive:
            _session = LoginSession(profile_dir)
        return _session


def current():
    return _session


def sign_out(profile_dir: str):
    """Forget the saved Google sign-in completely."""
    session = current()
    if session and session.alive:
        session.stop()
        session._thread.join(timeout=20)
    if not PROFILE_LOCK.acquire(timeout=1):
        raise RuntimeError("A VideoFX video is being made right now. Try again when it has finished.")
    try:
        shutil.rmtree(profile_dir, ignore_errors=True)
        _save_status(profile_dir, False)
    finally:
        PROFILE_LOCK.release()
