"""Draws a 3D cartoon "show" into a video file.

A Chromium page runs the engine in server/core/cartoon3d/web (three.js). The server has no graphics card,
so the 3D is drawn by the processor: Chromium runs on a hidden screen (Xvfb) and uses Mesa's software
driver, which is several times faster than Chromium's own. Several pages draw different parts of the
video at the same time; each sends its frames to a small local collector that feeds ffmpeg.
"""
import asyncio
import base64
import fcntl
import functools
import http.server
import json
import logging
import os
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
SEGMENT_FRAMES = 60
# How edges are smoothed. Measured on an 8-core server without a graphics card (ms for one frame on one core):
# "best" (the driver's own MSAA) 1550, "normal" (drawn 1.33x bigger, then scaled down) 950, "fast" (no smoothing) 710.
QUALITY = {"fast": {"antialias": False, "supersample": 1.0, "shadowMap": 1024},
           "normal": {"antialias": False, "supersample": 4 / 3, "shadowMap": 1024},
           "best": {"antialias": True, "supersample": 1.0, "shadowMap": 2048}}
LOCK_FILE = os.path.join(os.environ.get("TMPDIR") or "/tmp", "studio-cartoon3d.lock")
MESA_ARGS = ["--use-gl=angle", "--use-angle=gl", "--ignore-gpu-blocklist", "--disable-gpu-vsync",
             "--disable-frame-rate-limit", "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
             "--disable-backgrounding-occluded-windows", "--autoplay-policy=no-user-gesture-required"]
SOFT_ARGS = ["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--disable-background-timer-throttling"]


class RenderError(RuntimeError):
    pass


class RenderStopped(RenderError):
    pass


# ----------------------------------------------------------------------------- local collector
class _Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path.split("?")[0] == f"/{self.server.token}/show.json":
            body = self.server.show_json
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        if url.path != f"/{self.server.token}/frame":
            self.send_error(404)
            return
        q = urllib.parse.parse_qs(url.query)
        data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        sink = self.server.sinks.get(q.get("s", [""])[0])
        try:
            if sink is None or not data:
                raise OSError("no open segment")
            sink.write(data)
            self.send_response(204)
        except OSError:
            self.send_response(500)
        self.end_headers()


class _Collector(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, show):
        super().__init__(("127.0.0.1", 0), functools.partial(_Handler, directory=WEB_DIR))
        self.token = secrets.token_urlsafe(18)
        self.show_json = json.dumps(show).encode("utf-8")
        self.sinks = {}
        self.base = f"http://127.0.0.1:{self.server_address[1]}"
        threading.Thread(target=self.serve_forever, daemon=True).start()


# ----------------------------------------------------------------------------- hidden screen
def _start_xvfb():
    """Start a private hidden screen. Returns (process, ':N') or (None, None) when Xvfb is missing."""
    exe = shutil.which("Xvfb")
    if not exe:
        return None, None
    r, w = os.pipe()
    try:
        proc = subprocess.Popen([exe, "-displayfd", str(w), "-screen", "0", "1280x720x24", "-nolisten", "tcp"],
                                pass_fds=(w,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        os.close(r)
        os.close(w)
        return None, None
    os.close(w)
    number = b""
    deadline = time.time() + 10
    os.set_blocking(r, False)
    while time.time() < deadline and not number.endswith(b"\n"):
        try:
            chunk = os.read(r, 16)
            if chunk:
                number += chunk
                continue
        except BlockingIOError:
            pass
        if proc.poll() is not None:
            break
        time.sleep(0.05)
    os.close(r)
    if not number.strip().isdigit():
        proc.kill()
        return None, None
    return proc, f":{number.strip().decode()}"


def _ffmpeg_segment(path, fps, width, height):
    return subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-",
         "-vf", f"scale={int(width)}:{int(height)}:flags=lanczos:in_range=pc:out_range=tv:in_color_matrix=bt601:"
                "out_color_matrix=bt709,format=yuv420p",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-threads", "2", "-pix_fmt", "yuv420p", "-r", str(fps),
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-an", path],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, preexec_fn=lambda: os.nice(10))


def _lower_priority():
    """The browsers of this process draw for many minutes on every core: give them a low priority,
    so the websites and other programs on the server stay quick."""
    parents = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat", "rb") as f:
                data = f.read().decode("utf-8", "ignore")
            name = data[data.index("(") + 1:data.rindex(")")]
            parents[int(pid)] = (int(data[data.rindex(")") + 2:].split()[1]), name)
        except (OSError, ValueError, IndexError):
            continue
    me, mine = os.getpid(), []
    for pid in parents:
        seen, cur = 0, pid
        while cur in parents and cur != me and seen < 40:
            cur, seen = parents[cur][0], seen + 1
        if cur == me and pid != me and any(w in parents[pid][1].lower() for w in ("chrom", "xvfb", "headless")):
            mine.append(pid)
    for pid in mine:
        try:
            os.setpriority(os.PRIO_PROCESS, pid, 10)
        except OSError:
            pass
    return len(mine)


def default_workers():
    """One browser draws on about one processor core, so nearly every core gets its own browser
    (two stay free for the video encoder and the rest of the server)."""
    cores = os.cpu_count() or 2
    return max(1, min(8, cores - 2))


# ----------------------------------------------------------------------------- drawing
async def _open_pages(p, count, display, server, show, threads):
    """Start `count` browsers with the show loaded. Falls back to Chromium's own software 3D without Xvfb/Mesa."""
    pages, browsers, mode = [], [], "mesa" if display else "swiftshader"
    for _ in range(count):
        env = {**os.environ, "LP_NUM_THREADS": str(threads)}
        if display:
            env["DISPLAY"] = display
            browser = await p.chromium.launch(headless=False, args=MESA_ARGS, env=env)
        else:
            browser = await p.chromium.launch(headless=True, args=SOFT_ARGS, env=env)
        browsers.append(browser)
        page = await browser.new_page(viewport={"width": 640, "height": 360})
        errors = []
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)[:300]))
        await page.goto(f"{server.base}/index.html")
        try:
            await page.wait_for_function("window.READY === true || window.FAILED", timeout=60000)
        except Exception:
            raise RenderError(f"The 3D page did not start: {'; '.join(errors) or 'no answer'}")
        failed = await page.evaluate("window.FAILED || ''")
        if failed or errors:
            raise RenderError(f"The 3D page failed: {failed or errors[0]}")
        info = await page.evaluate(
            "async (u) => { const show = await (await fetch(u)).json(); return await window.cartoon.init(show); }",
            f"{server.base}/{server.token}/show.json")
        if errors:
            raise RenderError(f"The 3D scene could not be built: {errors[0]}")
        page.cartoon_info = info
        pages.append(page)
    return browsers, pages, mode


async def _render(show, out_path, workdir, log, workers, stop, stills):
    from playwright.async_api import async_playwright
    fps, total = int(show["fps"]), int(round(show["duration"] * show["fps"]))
    os.makedirs(workdir, exist_ok=True)
    server = _Collector(show)
    xvfb, display = (None, None) if show.get("renderer") == "swiftshader" else _start_xvfb()
    if not display:
        show = {**show, "antialias": False, "supersample": 1.0, "shadowMap": 1024}
        server.show_json = json.dumps(show).encode("utf-8")
        log("ℹ️ No hidden screen (Xvfb) on this server: the 3D is drawn with the slower built-in driver.")
    started = time.time()
    stats = {"frames": total, "workers": workers}
    try:
        async with async_playwright() as p:
            threads = max(1, (os.cpu_count() or 2) // max(1, workers + 1))
            try:
                browsers, pages, mode = await _open_pages(p, workers, display, server, show, threads)
            except RenderError:
                raise
            except Exception as e:
                raise RenderError(f"Could not start the 3D browser: {str(e)[:200]}")
            stats["mode"] = mode
            try:
                _lower_priority()
            except Exception:  # only a courtesy to the other programs
                pass
            stats["cast"] = pages[0].cartoon_info.get("cast")
            stats["sets"] = pages[0].cartoon_info.get("sets")
            try:
                for t, path in stills or []:
                    data = await pages[0].evaluate("(t) => window.cartoon.still(t)", float(t))
                    with open(path, "wb") as f:
                        f.write(base64.b64decode(data.split(",", 1)[1]))
                if out_path:
                    segments = [(i, a, min(total, a + SEGMENT_FRAMES)) for i, a in enumerate(range(0, total, SEGMENT_FRAMES))]
                    queue, done, lock = list(segments), {"frames": 0, "next": 10}, asyncio.Lock()

                    async def work(page):
                        while queue:
                            if stop and stop():
                                raise RenderStopped("stopped")
                            i, a, b = queue.pop(0)
                            seg = os.path.join(workdir, f"seg_{i:05d}.mp4")
                            proc = _ffmpeg_segment(seg, fps, show["width"], show["height"])
                            server.sinks[str(i)] = proc.stdin
                            try:
                                job = asyncio.ensure_future(
                                    page.evaluate("([a, b, u]) => window.cartoon.range(a, b, u, 0.95)",
                                                  [a, b, f"{server.base}/{server.token}/frame?s={i}"]))
                                deadline = time.time() + 60 + (b - a) * 20
                                while True:
                                    finished, _ = await asyncio.wait({job}, timeout=1.5)
                                    if finished:
                                        job.result()
                                        break
                                    if (stop and stop()) or time.time() > deadline:
                                        job.cancel()
                                        if stop and stop():
                                            raise RenderStopped("stopped")
                                        raise RenderError("The 3D drawing stopped answering.")
                            finally:
                                server.sinks.pop(str(i), None)
                                try:
                                    proc.stdin.close()
                                except OSError:
                                    pass
                                err = await asyncio.get_event_loop().run_in_executor(None, proc.stderr.read)
                                code = await asyncio.get_event_loop().run_in_executor(None, proc.wait)
                            if code != 0 or not os.path.exists(seg):
                                raise RenderError(f"ffmpeg could not write part {i}: {err.decode(errors='ignore')[-300:]}")
                            async with lock:
                                done["frames"] += b - a
                                pct = 100 * done["frames"] // total
                                if pct >= done["next"]:
                                    speed = done["frames"] / max(0.1, time.time() - started)
                                    log(f"3D animation {pct}% ({done['frames']}/{total} frames, {speed:.1f} per second)")
                                    done["next"] = pct - pct % 10 + 10

                    await asyncio.gather(*(work(pg) for pg in pages))
                    listing = os.path.join(workdir, "segments.txt")
                    with open(listing, "w", encoding="utf-8") as f:
                        for i, _, _ in segments:
                            f.write(f"file '{os.path.abspath(os.path.join(workdir, f'seg_{i:05d}.mp4'))}'\n")
                    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing,
                                        "-c", "copy", "-movflags", "+faststart", out_path], capture_output=True, text=True)
                    if r.returncode != 0:
                        raise RenderError(f"Could not join the 3D parts: {r.stderr[-300:]}")
                    for i, _, _ in segments:
                        try:
                            os.remove(os.path.join(workdir, f"seg_{i:05d}.mp4"))
                        except OSError:
                            pass
                    os.remove(listing)
            finally:
                for b in browsers:
                    try:
                        await b.close()
                    except Exception:
                        pass
    finally:
        server.shutdown()
        server.server_close()
        if xvfb:
            xvfb.terminate()
            try:
                xvfb.wait(timeout=5)
            except subprocess.TimeoutExpired:
                xvfb.kill()
    stats["seconds"] = round(time.time() - started, 1)
    return stats


def render_show(show, out_path, workdir, log=logging.info, workers=None, stop=None, stills=None):
    """Draw `show` into out_path (mp4, no sound). `stills` = [(time, jpg_path)] saves single pictures.
    Runs in its own thread with its own event loop, so it can be called from any worker thread."""
    workers = max(1, int(workers or default_workers()))
    show = {**QUALITY.get(str(show.get("quality") or "normal"), QUALITY["normal"]), **show}
    box = {}

    def run():
        try:
            # one 3D render at a time on this machine: two at once would only make both slower
            with open(LOCK_FILE, "w") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    log("⏳ Another video is using the 3D studio. This one starts as soon as it is free...")
                    while True:
                        if stop and stop():
                            raise RenderStopped("stopped")
                        try:
                            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            break
                        except OSError:
                            time.sleep(3)
                box["stats"] = asyncio.run(_render(show, out_path, workdir, log, workers, stop, stills))
        except BaseException as e:  # noqa: BLE001 - handed to the caller below
            box["error"] = e

    th = threading.Thread(target=run, name="cartoon3d-render", daemon=True)
    th.start()
    th.join()
    if "error" in box:
        err = box["error"]
        if isinstance(err, RenderError):
            raise err
        raise RenderError(f"3D drawing failed: {str(err)[:300]}") from err
    return box["stats"]
