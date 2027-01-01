import os
import time
import base64
import logging
from playwright.sync_api import sync_playwright, TimeoutError

GOOGLE_FLOW_URL = "https://labs.google/fx/tools/flow"


class VideoFXClient:
    """Client for generating videos using Google Flow (VideoFX / Veo) via browser automation."""

    def __init__(self, user_data_dir: str):
        self.user_data_dir = user_data_dir
        self.url = GOOGLE_FLOW_URL

    def has_saved_session(self) -> bool:
        """Checks whether a persistent Chrome profile with Google cookies exists."""
        for rel in (
            os.path.join("Default", "Network", "Cookies"),
            os.path.join("Default", "Cookies"),
        ):
            p = os.path.join(self.user_data_dir, rel)
            if os.path.exists(p) and os.path.getsize(p) > 4096:
                return True
        return False

    def _launch_context(self, p):
        os.makedirs(self.user_data_dir, exist_ok=True)
        try:
            return p.chromium.launch_persistent_context(
                user_data_dir=self.user_data_dir,
                headless=False,
                channel="chrome",
                args=["--disable-blink-features=AutomationControlled"],
                ignore_default_args=["--enable-automation"],
            )
        except Exception:
            return p.chromium.launch_persistent_context(
                user_data_dir=self.user_data_dir,
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
                ignore_default_args=["--enable-automation"],
            )

    def login_if_needed(self):
        """Opens a headed browser so the user can sign into Google Flow (VideoFX) once."""
        with sync_playwright() as p:
            logging.info(f"Opening Google Flow login browser (Profile: {self.user_data_dir})...")
            browser = self._launch_context(p)
            page = browser.new_page()
            page.goto(self.url, wait_until="domcontentloaded")

            logging.info("Please sign into your Google Account in the opened window.")
            try:
                prompt_locator = (
                    page.locator(
                        'textarea:not(.g-recaptcha-response), [contenteditable="true"], [role="textbox"]'
                    )
                    .locator("visible=true")
                    .first
                )
                prompt_locator.wait_for(timeout=300000)
                logging.info("Google Flow login successful — prompt input detected!")
            except TimeoutError:
                logging.error("Login timed out or Google Flow prompt area not found.")
            finally:
                browser.close()

    def generate_video(self, prompt: str, output_path: str, on_frame_callback=None, stop_event=None):
        """Generates a video via Google Flow (VideoFX) UI automation and saves it to output_path."""
        logging.info(f"Generating video with Google Flow (VideoFX): '{prompt}'")

        with sync_playwright() as p:
            browser = self._launch_context(p)
            page = browser.new_page()

            def handle_download(download):
                logging.info("Download intercepted from Google Flow! Saving video...")
                download.save_as(output_path)

            page.on("download", handle_download)

            try:
                page.goto(self.url, wait_until="domcontentloaded", timeout=45000)
                time.sleep(2.5)

                if on_frame_callback:
                    try:
                        b64 = base64.b64encode(page.screenshot(type="jpeg", quality=45)).decode("utf-8")
                        on_frame_callback(b64)
                    except Exception:
                        pass

                # Detect Google sign-in redirect
                if "accounts.google.com" in (page.url or "").lower():
                    raise RuntimeError(
                        "Google account is not signed in yet. Click 'Connect Google Account' above to sign in once, then retry."
                    )

                # If landing page has a "Create with Flow" / "New project" CTA, click it
                for cta in ('button:has-text("Create with Flow")', 'button:has-text("New project")', 'a:has-text("Create with Flow")'):
                    try:
                        btn = page.locator(cta).first
                        if btn.is_visible(timeout=1500):
                            btn.click()
                            time.sleep(2.0)
                            break
                    except Exception:
                        pass

                prompt_locator = (
                    page.locator(
                        'textarea:not(.g-recaptcha-response), [contenteditable="true"], [role="textbox"]'
                    )
                    .locator("visible=true")
                    .first
                )
                prompt_locator.wait_for(timeout=30000)
                prompt_locator.click()
                prompt_locator.fill(prompt)
                time.sleep(1.0)

                generate_button = page.locator(
                    'button:has-text("Generate"), button:has-text("Create"), button[aria-label*="Generate"], button[aria-label*="Send"], button[type="submit"]'
                ).locator("visible=true").first
                generate_button.click()

                logging.info("Google Flow generation started. Streaming viewport frames while rendering...")

                download_btn_selector = 'button:has-text("Download"), button[aria-label*="Download"], a[download]'
                start_time = time.time()
                download_found = False

                while time.time() - start_time < 300:
                    if stop_event and stop_event.is_set():
                        raise InterruptedError("Google Flow generation was cancelled by the user.")

                    if on_frame_callback:
                        try:
                            b64 = base64.b64encode(page.screenshot(type="jpeg", quality=40)).decode("utf-8")
                            on_frame_callback(b64)
                        except Exception:
                            pass

                    try:
                        page.wait_for_selector(download_btn_selector, timeout=1500)
                        download_found = True
                        break
                    except TimeoutError:
                        pass

                if download_found:
                    logging.info("Download button found on Google Flow — downloading video...")
                    with page.expect_download(timeout=60000) as download_info:
                        page.locator(download_btn_selector).first.click()
                    download_info.value.save_as(output_path)
                    logging.info(f"Google Flow video saved to {output_path}")
                else:
                    logging.warning("Download button not found — extracting <video> source directly...")
                    page.wait_for_selector("video", timeout=20000)
                    video_url = page.locator("video").first.get_attribute("src")
                    if not video_url:
                        raise RuntimeError("Google Flow did not produce a downloadable video element.")
                    if video_url.startswith("blob:"):
                        data_url = page.evaluate(
                            """async () => {
                                const video = document.querySelector('video');
                                const resp = await fetch(video.src);
                                const blob = await resp.blob();
                                return new Promise(resolve => {
                                    const r = new FileReader();
                                    r.onloadend = () => resolve(r.result);
                                    r.readAsDataURL(blob);
                                });
                            }"""
                        )
                        import urllib.request
                        with urllib.request.urlopen(data_url) as resp, open(output_path, "wb") as f:
                            f.write(resp.read())
                    else:
                        import requests
                        r = requests.get(video_url, timeout=60)
                        r.raise_for_status()
                        with open(output_path, "wb") as f:
                            f.write(r.content)

            except Exception as e:
                logging.error(f"Google Flow (VideoFX) generation failed: {e}")
                try:
                    page.screenshot(path=output_path.replace(".mp4", "_debug_error.png"))
                except Exception:
                    pass
                raise
            finally:
                browser.close()
