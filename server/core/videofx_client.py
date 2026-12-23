"""Makes a video clip in Google Flow (the product that replaced VideoFX) by driving a real browser.

Flow has no official way for other apps to use it, so this opens Flow in the studio's own
signed-in browser profile, types the prompt, presses Flow's own "Start generation" button,
waits for the new clip and saves it. Element names below come from Flow's page code
(flow.google.com, an Angular Material app) as of December 2026.
"""
import base64
import logging
import os
import re
import time

from playwright.sync_api import sync_playwright

FLOW_URL = "https://labs.google/fx/tools/flow"   # forwards to https://flow.google.com/

PROMPT_BOX = ('.prosemirror-editor [role="textbox"], .prompt-input [role="textbox"], '
              '[role="textbox"][contenteditable="true"], .ProseMirror[contenteditable="true"]')
START_BUTTON = 'button[aria-label="Start generation"], button.generate-icon-button, button.submit-label-button'
SETTINGS_BUTTON = 'button[aria-label="Settings trigger"], button.settings-trigger-button'
NEW_PROJECT = 'button:has-text("New project"), a:has-text("New project")'
VIDEO_RATIOS = ("16:9", "4:3", "1:1", "3:4", "9:16")
# Messages Flow shows when a clip cannot be made.
FAILURE_TEXTS = (
    "failed to generate", "might violate our policies", "was blocked because", "Not enough credits",
    "Something went wrong. Please try again",
)
WAIT_FOR_EDITOR = 75          # seconds for Flow to open and show its prompt box
WAIT_FOR_CLIP = 15 * 60       # seconds for Flow to finish the clip

_VIDEO_SOURCES_JS = """() => [...document.querySelectorAll('video')].map(v =>
    v.currentSrc || v.src || (v.querySelector('source') || {}).src || '').filter(Boolean)"""

_FETCH_JS = """async (url) => {
    const response = await fetch(url, {credentials: 'include'});
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const blob = await response.blob();
    return await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onloadend = () => resolve(reader.result);
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(blob);
    });
}"""


class FlowNeedsYou(RuntimeError):
    """Flow is waiting for the person (sign-in, welcome screen, terms, plan)."""


class VideoFXClient:
    """Client for generating videos with Google Flow via browser automation."""

    def __init__(self, user_data_dir: str):
        self.user_data_dir = user_data_dir
        self.url = FLOW_URL

    def login_if_needed(self):
        """Sign-in happens inside the studio page (see server/core/videofx_login.py)."""
        from server.core import videofx_login
        return videofx_login.start(self.user_data_dir)

    # ------------------------------------------------------------------ public

    def generate_video(self, prompt: str, output_path: str, on_frame_callback=None, stop_event=None,
                       aspect_ratio: str = "16:9", on_log=None):
        """Makes one clip in Flow from `prompt` and saves it to output_path."""
        from server.core.videofx_login import PROFILE_LOCK, browser_env, launch_browser, google_signed_in
        if not PROFILE_LOCK.acquire(timeout=1):
            raise RuntimeError("The Google sign-in window is still open. Press 'Done' there first, then try again.")
        try:
            with browser_env() as env, sync_playwright() as p:
                browser = launch_browser(p, self.user_data_dir, env)
                try:
                    if not google_signed_in(browser):
                        raise FlowNeedsYou("No Google account is connected. Press 'Connect Google Account' first and sign in.")
                    page = browser.pages[0] if browser.pages else browser.new_page()
                    run = _FlowRun(page, on_frame_callback, stop_event, on_log)
                    try:
                        run.make_clip(self.url, prompt, output_path, aspect_ratio)
                    except Exception:
                        run.save_debug(output_path)
                        raise
                finally:
                    try:
                        browser.close()
                    except Exception:
                        pass
        finally:
            PROFILE_LOCK.release()


class _FlowRun:
    """One clip, start to finish, on an open Flow page."""

    def __init__(self, page, on_frame, stop_event, on_log):
        self.page, self.on_frame, self.stop_event, self.on_log = page, on_frame, stop_event, on_log

    # ------------------------------------------------------------------ helpers

    def log(self, message: str):
        logging.info(f"Flow: {message}")
        if self.on_log:
            try:
                self.on_log(message)
            except Exception:
                pass

    def tick(self, pause: float = 1.0):
        """Send a picture of the browser to the studio page, honour Stop, then wait a moment."""
        if self.stop_event is not None and self.stop_event.is_set():
            raise InterruptedError("Stopped by you.")
        if self.on_frame:
            try:
                self.on_frame(base64.b64encode(self.page.screenshot(type="jpeg", quality=40, timeout=8000)).decode("ascii"))
            except Exception:
                pass
        self.page.wait_for_timeout(int(pause * 1000))

    def visible(self, selector: str):
        """First visible element for the selector, or None."""
        try:
            found = self.page.locator(selector).locator("visible=true")
            return found.first if found.count() else None
        except Exception:
            return None

    def page_text(self) -> str:
        try:
            return self.page.evaluate("() => document.body ? document.body.innerText : ''") or ""
        except Exception:
            return ""

    def save_debug(self, output_path: str):
        """Keep a picture and the page text of the moment it went wrong, to fix the steps later."""
        base = re.sub(r"\.mp4$", "", output_path)
        try:
            self.page.screenshot(path=base + "_debug_error.png", timeout=8000)
            with open(base + "_debug_page.txt", "w", encoding="utf-8") as f:
                f.write(self.page.url.split("?")[0] + "\n\n" + self.page_text()[:20000])
            self.log(f"Saved a picture of the problem: {base}_debug_error.png")
        except Exception:
            pass

    # ------------------------------------------------------------------ steps

    def make_clip(self, url: str, prompt: str, output_path: str, aspect_ratio: str):
        self.log("Opening Google Flow…")
        self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        editor = self.open_editor()
        self.choose_settings(aspect_ratio)
        editor = self.visible(PROMPT_BOX) or editor

        before = set(self.page.evaluate(_VIDEO_SOURCES_JS))
        text_before = self.page_text()
        self.log("Typing your prompt…")
        editor.click()
        self.page.keyboard.press("Control+a")
        self.page.keyboard.press("Delete")
        self.page.keyboard.insert_text(prompt)
        self.tick(1.0)
        self.press_start(editor)
        self.log("Flow is making the clip. This usually takes 1 to 5 minutes…")
        source = self.wait_for_clip(before, text_before)
        self.log("Clip is ready. Saving it…")
        self.download(source, output_path)

    def open_editor(self):
        """Get to a Flow screen that has the prompt box (opening a new project when needed)."""
        deadline = time.time() + WAIT_FOR_EDITOR
        clicked_new_project = 0
        while time.time() < deadline:
            self.tick(1.0)
            if "accounts.google.com" in self.page.url:
                raise FlowNeedsYou("Google asks you to sign in again. Press 'Connect Google Account', sign in, press Done, then try again.")
            editor = self.visible(PROMPT_BOX)
            if editor:
                return editor
            new_project = self.visible(NEW_PROJECT)
            if new_project and clicked_new_project < 2:
                self.log("Opening a new Flow project…")
                clicked_new_project += 1
                try:
                    new_project.click(timeout=5000)
                except Exception:
                    pass
                self.tick(3.0)
        if self.visible('a:has-text("Sign in")'):
            raise FlowNeedsYou("Google Flow shows 'Sign in'. Press 'Connect Google Account', sign in, press Done, then try again.")
        raise FlowNeedsYou(
            "Google Flow did not show its prompt box. It is probably showing a welcome, terms or plan screen that only you can answer. "
            "Press 'Google connected → Open', finish that screen until you see Flow's prompt box, press Done, then try again.")

    def choose_settings(self, aspect_ratio: str):
        """Best effort: Video mode, the wanted shape, and only 1 clip per prompt (uses fewer AI credits)."""
        trigger = self.visible(SETTINGS_BUTTON)
        if not trigger:
            self.log("Flow's settings button was not found; using Flow's current settings.")
            return
        try:
            trigger.click(timeout=5000)
            self.tick(1.0)
            done = []
            if self._pick('[aria-label="Mode"]', re.compile(r"^\s*Video\s*$")):
                done.append("Video mode")
                self.tick(0.8)
            if aspect_ratio in VIDEO_RATIOS and self._pick('[aria-label="Aspect ratio"]', re.compile(rf"^\s*{re.escape(aspect_ratio)}\s*$"), opens_menu=True):
                done.append(f"shape {aspect_ratio}")
                self.tick(0.5)
            if self._pick('[aria-label="Output count"]', re.compile(r"^\s*(x\s*)?1(\s*x)?\s*$")):
                done.append("1 clip per prompt")
            self.log("Flow settings: " + (", ".join(done) if done else "could not be changed, using Flow's current ones") + ".")
        except Exception as e:
            self.log(f"Could not change Flow's settings ({type(e).__name__}); using its current ones.")
        finally:
            try:
                self.page.keyboard.press("Escape")
                self.tick(0.6)
            except InterruptedError:
                raise
            except Exception:
                pass

    def _pick(self, group_selector: str, label, opens_menu: bool = False) -> bool:
        """Press the option whose text matches `label` inside a settings group."""
        group = self.visible(group_selector)
        if not group:
            return False
        option = group.get_by_text(label).locator("visible=true")
        if not option.count() and opens_menu:
            # This setting can be a drop-down: open it, then choose from the list that appears.
            group.click(timeout=4000)
            self.page.wait_for_timeout(600)
            option = self.page.get_by_text(label).locator("visible=true")
            if option.count():
                option.last.click(timeout=4000)
                return True
            self.page.keyboard.press("Escape")
            return False
        if not option.count():
            return False
        option.first.click(timeout=4000)
        return True

    def press_start(self, editor):
        start = self.visible(START_BUTTON)
        if start:
            for _ in range(10):                       # the button wakes up a moment after typing
                if start.is_enabled():
                    break
                self.tick(0.5)
            if not start.is_enabled():
                reason = next((t for t in FAILURE_TEXTS if t.lower() in self.page_text().lower()), "")
                raise RuntimeError("Flow's Start button stays switched off" + (f" ({reason})." if reason else
                                   ". This usually means no AI credits are left, or this Google account has no access to video in Flow."))
            start.click(timeout=5000)
        else:
            editor.press("Enter")
        self.tick(1.5)

    def wait_for_clip(self, before: set, text_before: str) -> str:
        deadline = time.time() + WAIT_FOR_CLIP
        text_before = text_before.lower()
        while time.time() < deadline:
            self.tick(2.0)
            new = [s for s in self.page.evaluate(_VIDEO_SOURCES_JS) if s not in before]
            if new:
                return new[0]
            text = self.page_text().lower()
            for message in FAILURE_TEXTS:
                if text.count(message.lower()) > text_before.count(message.lower()):
                    line = next((l.strip() for l in self.page_text().splitlines() if message.lower() in l.lower()), message)
                    raise RuntimeError(f"Google Flow says: {line[:220]}")
        raise TimeoutError("Flow did not finish the clip within 15 minutes.")

    def download(self, source: str, output_path: str):
        data = b""
        try:
            data_url = self.page.evaluate(_FETCH_JS, source)
            data = base64.b64decode(data_url.split(",", 1)[1])
        except Exception as e:
            logging.info(f"Flow: in-page download failed ({e}); trying a direct download.")
        if len(data) < 20_000 and source.startswith("http"):
            response = self.page.context.request.get(source, timeout=120000)
            if response.ok:
                data = response.body()
        if len(data) < 20_000:
            raise RuntimeError("The clip was made in Flow but could not be downloaded. You can download it by hand from flow.google.com.")
        with open(output_path, "wb") as f:
            f.write(data)
        self.log(f"Saved ({len(data) // 1024} KB).")
