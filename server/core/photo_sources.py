"""Real photos for explainer videos.

When the picture AI is unavailable or draws the wrong thing, a real photo of the subject is far better
than a wrong drawing. This module searches free libraries that need no key and no credit line:

* NASA Image Library   (space, aircraft, Earth; NASA material is public domain)
* Wikipedia            (the free pictures used in the article about the subject; public-domain / CC0 files only)
* Wikimedia Commons    (search; public-domain / CC0 files only)
* iNaturalist          (CC0 photos of animals and plants)
* Openverse            (CC0 / public-domain photos; without a key it allows only 10 searches a day,
                        so it is asked last and only when the others found too little)

Several candidates are put on one numbered sheet and the free vision model picks the one that really
shows the subject (or none). Nothing is used without that check.

Wikimedia (Wikipedia + Commons) allows a tool that does not say who runs it only 10 API requests a minute
(https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits). The requests are therefore counted and spaced,
answers are remembered, and Wikimedia is asked only when the other libraries found too little. A tool that
names a contact (config PHOTO_CONTACT: an e-mail or web address the owner chooses to show) gets 200 a minute.
"""
import collections
import io
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

USER_AGENT = "AIContentStudio/2.0 (+self-hosted video tool)"
SOURCE_NAMES = {"nasa": "NASA", "openverse": "Openverse", "commons": "Wikimedia Commons", "inaturalist": "iNaturalist",
                "wikipedia": "Wikipedia (Wikimedia Commons)"}
SPACE_WORDS = re.compile(
    r"\b(space|stars?|sun|solar|planets?|planetary|moons?|galax\w*|nebula\w*|asteroids?|comets?|orbit\w*|astronauts?|"
    r"rockets?|nasa|mars|jupiter|saturn|venus|mercury|uranus|neptune|pluto|earth|telescopes?|black holes?|"
    r"supernova\w*|cosmic|cosmos|universe|milky way|spacecraft|satellites?|meteor\w*|eclipses?|hubble|"
    r"space station|shuttle|apollo|lunar|supergiant|red giant|exoplanets?|astronom\w*)\b", re.I)
_NO_CREDIT = re.compile(r"public domain|\bpd\b|cc0|cc-zero|pdm|no restrictions", re.I)
_BAD_TITLE = re.compile(
    r"\b(logos?|icons?|flags?|coat of arms|maps?|diagrams?|charts?|graphs?|signature|stamps?|seal|posters?|"
    r"screenshots?|book cover|newspaper|stickers?|clip ?art|png|vector|frames?|borders?|patterns?|wallpaper|"
    r"insignia|patch|emblem|infographic|certificate|document|letter|manuscript|engraving|lithograph|"
    r"schemas?|schematics?|sketch(?:es)?|blueprints?|comparison|timeline|tables?)\b", re.I)
_pause_until = {}          # source -> timestamp (after "too many requests")
_pause_lock = threading.Lock()
# picture files: one Wikimedia download at a time. API calls: one at a time and counted per minute (see _api_turn)
_slots = {"commons": threading.Semaphore(1), "openverse": threading.Semaphore(2)}
_WIKI_API = re.compile(r"^https://[a-z.]*(?:wikipedia|wikimedia)\.org/w/api\.php")
_api_lock = threading.Lock()
_api_times = collections.deque()     # when the last Wikimedia API requests were sent
_contact = ""                        # see set_contact()
_memory = collections.OrderedDict()  # answers of the libraries and small pictures, so nothing is asked twice
_memory_lock = threading.Lock()


def set_contact(contact):
    """An e-mail or web address the owner chose to show to the photo libraries (Wikimedia then allows 200
    requests a minute instead of 10). Never set automatically."""
    global _contact
    contact = re.sub(r"[^\w@:/.+\-~]", "", str(contact or ""))[:120]
    _contact = contact if ("@" in contact or contact.startswith("http")) else ""


def _user_agent():
    return f"AIContentStudio/2.0 ({_contact})" if _contact else USER_AGENT


def _remember(key, value=None, keep=6 * 3600, limit=400):
    """A small memory for this process: _remember(key) reads, _remember(key, value) stores."""
    with _memory_lock:
        if value is None:
            hit = _memory.get(key)
            return hit[1] if hit and time.time() - hit[0] < keep else None
        _memory[key] = (time.time(), value)
        _memory.move_to_end(key)
        while len(_memory) > limit:
            _memory.popitem(last=False)
        return value


def is_space_topic(*texts):
    return bool(SPACE_WORDS.search(" ".join(str(t or "") for t in texts)))


def _host(source):
    """Wikipedia's pictures are served by Wikimedia Commons: one queue and one pause for both."""
    return "commons" if source == "wikipedia" else source


def _paused(source):
    with _pause_lock:
        return time.time() < _pause_until.get(_host(source), 0)


def _pause(source, seconds):
    with _pause_lock:
        _pause_until[_host(source)] = time.time() + seconds
    logging.warning(f"Photo library {_host(source)} asked us to slow down; skipping it for {max(1, int(seconds / 60))} min.")


def _api_turn(max_wait=75):
    """Wait for a free place in Wikimedia's per-minute allowance. False when the wait would be too long."""
    per_minute = 150 if _contact else 9
    while True:
        now = time.time()
        while _api_times and now - _api_times[0] > 61:
            _api_times.popleft()
        if len(_api_times) < per_minute:
            _api_times.append(now)
            return True
        wait = 61 - (now - _api_times[0]) + 0.2
        if wait > max_wait:
            return False
        time.sleep(wait)


def _get(source, url, **kw):
    """GET that respects each library's 'too many requests' answer. Returns the response or None.
    A short wait that the library asks for (Wikimedia: up to half a minute) is waited out once, a long one
    pauses the library."""
    if _paused(source):
        return None
    api = bool(_WIKI_API.match(url))
    slot = _api_lock if api else _slots.get(_host(source))
    timeout = kw.pop("timeout", 20)
    if slot:
        slot.acquire()
    try:
        for attempt in range(2):
            if _paused(source) or (api and not _api_turn()):
                return None
            try:
                r = requests.get(url, timeout=timeout, headers={"User-Agent": _user_agent()}, **kw)
            except requests.RequestException:
                return None
            if r.status_code == 429:
                try:
                    wait = float(r.headers.get("retry-after") or 0)
                except ValueError:
                    wait = 0
                if attempt == 0 and 0 < wait <= 40:
                    time.sleep(wait + 1)
                    continue
                # Openverse's daily allowance is over when it asks for hours; Wikimedia only wants a short break
                _pause(source, min(max(wait, 90 if _host(source) == "commons" else 600), 24 * 3600))
                return None
            if slot and not api and _host(source) == "commons":
                time.sleep(0.5)           # one Wikimedia picture at a time, with a breath between them
            return r if r.ok else None
        return None
    finally:
        if slot:
            slot.release()


# --------------------------------------------------------------------------- the libraries
def nasa_candidates(query, limit=5):
    r = _get("nasa", "https://images-api.nasa.gov/search", params={"q": query, "media_type": "image", "page_size": 12})
    try:
        items = r.json()["collection"]["items"] if r is not None else []
    except (ValueError, KeyError, TypeError):
        items = []
    found = []
    for it in items:
        data = (it.get("data") or [{}])[0]
        thumb = next((l.get("href") for l in it.get("links") or [] if l.get("render") == "image" or l.get("href")), None)
        text = f"{data.get('title') or ''} {data.get('description') or ''}"
        if not thumb or not data.get("nasa_id") or _BAD_TITLE.search(data.get("title") or "") \
                or re.search(r"©|copyright|all rights reserved", text, re.I):
            continue
        found.append({"id": f"nasa:{data['nasa_id']}", "source": "nasa", "title": (data.get("title") or "")[:120],
                      "thumb": thumb.replace("http://", "https://"), "collection": it.get("href"),
                      "page": f"https://images.nasa.gov/details/{data['nasa_id']}"})
        if len(found) >= limit:
            break
    return found


def _nasa_full_url(cand):
    r = _get("nasa", (cand.get("collection") or "").replace("http://", "https://"))
    try:
        files = [str(u).replace("http://", "https://") for u in (r.json() if r is not None else [])]
    except ValueError:
        files = []
    for mark in ("~large.jpg", "~medium.jpg", "~orig.jpg", "~orig.png", "~small.jpg"):
        for u in files:
            if u.endswith(mark):
                return u
    return cand["thumb"]


def openverse_candidates(query, limit=5):
    r = _get("openverse", "https://api.openverse.org/v1/images/",
             params={"q": query, "license": "cc0,pdm", "page_size": 20, "mature": "false"}, timeout=25)
    try:
        results = r.json().get("results", []) if r is not None else []
    except ValueError:
        results = []
    found = []
    for it in results:
        title = it.get("title") or ""
        tags = " ".join(t.get("name", "") for t in it.get("tags") or [])[:300]
        if (it.get("width") or 0) < 700 or (it.get("height") or 0) < 450 or _BAD_TITLE.search(f"{title} {tags}") \
                or not it.get("url"):
            continue
        found.append({"id": f"openverse:{it.get('id')}", "source": "openverse", "title": title[:120],
                      "thumb": it.get("thumbnail") or it["url"], "url": it["url"],
                      "page": it.get("foreign_landing_url") or it["url"]})
        if len(found) >= limit:
            break
    return found


def _wiki_files(pages, source, limit, first=""):
    """Usable files from a Wikimedia API answer (pages with imageinfo): free of credit, big enough, a photo.
    first: file title to put at the front (the article's main picture)."""
    found = []
    ordered = sorted(pages, key=lambda p: (p.get("title") != first, p.get("index", 99)))
    for page in ordered:
        info = (page.get("imageinfo") or [{}])[0]
        title = re.sub(r"^File:|\.\w+$", "", page.get("title", ""))
        lic = re.sub(r"<[^>]+>", " ", ((info.get("extmetadata") or {}).get("LicenseShortName") or {}).get("value") or "")
        width = info.get("width") or 0
        thumb = info.get("thumburl") or ""
        if not _NO_CREDIT.search(lic) or width < 1000 or (info.get("height") or 0) < 500 \
                or info.get("mime") not in ("image/jpeg", "image/png") or _BAD_TITLE.search(title) \
                or "/500px-" not in thumb:
            continue
        # Wikimedia serves previews in fixed widths only (500, 960, 1280, 1920...) and refuses automatic
        # downloads of the original files, so the big copy is a preview too
        big = thumb.replace("/500px-", "/1280px-" if width > 1300 else "/960px-")
        key = page.get("pageid") or title
        found.append({"id": f"commons:{title.lower()}", "source": source, "title": title[:120],
                      "thumb": thumb, "url": big, "page": info.get("descriptionurl", ""), "key": key})
        if len(found) >= limit:
            break
    return found


_FILE_PROPS = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 500,
               "iiextmetadatafilter": "LicenseShortName"}


def _json(r):
    try:
        data = r.json() if r is not None else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def commons_candidates(query, limit=4):
    key = ("commons", query.lower())
    pages = _remember(key)
    if pages is None:
        for attempt in range(2):
            data = _json(_get("commons", "https://commons.wikimedia.org/w/api.php", params={
                "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
                "gsrsearch": f"{query} filetype:bitmap", **_FILE_PROPS}))
            if data.get("error"):
                # Wikimedia often answers "Search is currently too busy" (with status 200): not "no photos", ask again
                logging.info(f"Wikimedia Commons search is busy ({(data['error'] or {}).get('code')}); try {attempt + 1}.")
                time.sleep(2)
                continue
            if "query" in data or "batchcomplete" in data:
                pages = _remember(key, list(((data.get("query") or {}).get("pages") or {}).values()))
            break
    return _wiki_files(pages or [], "commons", limit)


def wikipedia_candidates(query, limit=5):
    """The free pictures used in the English Wikipedia article about the subject (its exact title or a redirect,
    for example "Tsunami", "Mariana Trench", "nuclear explosion"). A direct lookup: it works when the Commons
    search is too busy, and the pictures of an article are about its subject. One API request."""
    key = ("wikipedia", query.lower())
    pages = _remember(key)
    if pages is None:
        data = _json(_get("wikipedia", "https://en.wikipedia.org/w/api.php", params={
            "action": "query", "format": "json", "redirects": 1, "titles": query, "generator": "images",
            "gimlimit": 50, **_FILE_PROPS}))
        if "query" in data or "batchcomplete" in data:
            pages = _remember(key, list(((data.get("query") or {}).get("pages") or {}).values()))
    words = [w for w in re.findall(r"[a-z]{4,}", query.lower())]

    def rank(page):      # photos that carry the subject's name first, drawings (PNG) last
        title = str(page.get("title") or "").lower()
        mime = ((page.get("imageinfo") or [{}])[0]).get("mime")
        return (not any(w[:5] in title for w in words), mime != "image/jpeg", title)
    ordered = [dict(p, index=n) for n, p in enumerate(sorted(pages or [], key=rank))]
    return _wiki_files(ordered, "wikipedia", limit)


def inaturalist_candidates(query, limit=3):
    """CC0 photos of an animal or plant, when the search phrase names one."""
    words = query.lower().split()
    r = _get("inaturalist", "https://api.inaturalist.org/v1/taxa/autocomplete", params={"q": query, "per_page": 5})
    try:
        taxa = r.json().get("results", []) if r is not None else []
    except ValueError:
        taxa = []
    taxon = None
    for t in taxa:
        name = str(t.get("preferred_common_name") or "").lower()
        if name and (name == query.lower() or all(w in words for w in name.split())) and (t.get("observations_count") or 0) > 20:
            taxon = t
            break
    if not taxon:
        return []
    r = _get("inaturalist", "https://api.inaturalist.org/v1/observations", params={
        "taxon_id": taxon["id"], "photo_license": "cc0", "quality_grade": "research", "order_by": "votes",
        "per_page": 12, "photos": "true"})
    try:
        observations = r.json().get("results", []) if r is not None else []
    except ValueError:
        observations = []
    found = []
    for ob in observations:
        for ph in (ob.get("photos") or [])[:1]:
            dims = ph.get("original_dimensions") or {}
            if ph.get("license_code") != "cc0" or not ph.get("url") or (dims.get("width") or 0) < 900:
                continue
            found.append({"id": f"inaturalist:{ph.get('id')}", "source": "inaturalist",
                          "title": str(taxon.get("preferred_common_name") or taxon.get("name") or "")[:120],
                          "thumb": ph["url"].replace("/square.", "/medium."), "url": ph["url"].replace("/square.", "/large."),
                          "page": f"https://www.inaturalist.org/observations/{ob.get('id')}"})
        if len(found) >= limit:
            break
    return found


def search(query, space=False, limit=8):
    """Candidates for one search phrase from all libraries (NASA first for space subjects)."""
    query = re.sub(r"[^\w\s-]", " ", str(query or ""), flags=re.UNICODE).strip()
    if not query:
        return []
    if space or is_space_topic(query):
        jobs = [(nasa_candidates, 5), (inaturalist_candidates, 3)]
        later, backup = [(wikipedia_candidates, 4), (commons_candidates, 4)], []
    else:   # NASA also has photos of the Earth, weather, oceans, machines and laboratories: a backup, shown last
        jobs = [(wikipedia_candidates, 5), (inaturalist_candidates, 3)]
        later, backup = [(commons_candidates, 5)], [(nasa_candidates, 3)]
    with ThreadPoolExecutor(max_workers=len(jobs) + len(backup)) as pool:
        answers = list(pool.map(lambda j: j[0](query, j[1]), jobs + backup))
    lists, spare = answers[:len(jobs)], answers[len(jobs):]
    for fn, n in later:              # Wikimedia counts every request (10 a minute): asked only when needed
        if sum(len(found) for found in lists) >= 4:
            break
        lists.append(fn(query, n))
    lists += spare
    if sum(len(found) for found in lists) < 3 and not _paused("openverse"):
        lists.append(openverse_candidates(query, 5))     # only 10 searches a day without a key: asked last
    merged = []
    for rank in range(6):            # take turns, so the sheet mixes the libraries
        for found in lists:
            if rank < len(found):
                merged.append(found[rank])
    return merged[:limit]


# --------------------------------------------------------------------------- download + choose
def _fetch_image(source, url, max_bytes=30_000_000):
    """Download a picture and open it. Returns a PIL image or None."""
    from PIL import Image
    data = _remember(("file", url))
    r = None
    if data is None:
        r = _get(source, url, timeout=40, stream=True)
        if r is None or not r.headers.get("content-type", "").startswith("image/"):
            return None
    try:
        if data is None:
            if int(r.headers.get("content-length") or 0) > max_bytes:
                return None
            data = b""
            for chunk in r.iter_content(1 << 16):
                data += chunk
                if len(data) > max_bytes:
                    return None
            if len(data) < 400_000:
                _remember(("file", url), data)
        im = Image.open(io.BytesIO(data))
        if im.mode in ("RGBA", "LA", "P"):
            rgba = im.convert("RGBA")
            if rgba.getextrema()[3][0] < 200:      # see-through cut-outs look wrong in a picture frame
                return None
            im = rgba
        return im.convert("RGB")
    except Exception:
        return None
    finally:
        if r is not None:
            r.close()


def contact_sheet(images, cell=(400, 300)):
    """Numbered sheet of candidate pictures (JPEG bytes) for the vision model."""
    from PIL import Image, ImageDraw, ImageFont
    cols = min(4, len(images))
    rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell[0], rows * cell[1]), (24, 24, 28))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 46)
    except OSError:
        font = ImageFont.load_default()
    for i, im in enumerate(images):
        im = im.copy()
        im.thumbnail((cell[0] - 8, cell[1] - 8))
        x, y = (i % cols) * cell[0], (i // cols) * cell[1]
        sheet.paste(im, (x + (cell[0] - im.width) // 2, y + (cell[1] - im.height) // 2))
        draw.ellipse((x + 8, y + 8, x + 72, y + 72), fill=(255, 214, 10), outline=(0, 0, 0), width=3)
        label = str(i + 1)
        draw.text((x + 40 - draw.textlength(label, font=font) / 2, y + 13), label, font=font, fill=(0, 0, 0))
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=82)
    return buf.getvalue()


_RESERVE = threading.Lock()


class CheckerBusy(RuntimeError):
    """Photos were found, but the vision model that must choose and check one did not answer."""


def find_photo(config, queries, want, topic, out_path, used=None, kids=False, space=None, log=None, says=""):
    """Find, check and save one real photo. queries: search phrases, best first. want: the subject the photo must
    show (short). says: what the narrator says meanwhile (context for the checker).
    Returns {"source", "title", "page", "reason"} or None (nothing fitting). Raises CheckerBusy when photos
    were found but the vision model did not answer."""
    from server.core.free_ai import vision_pick
    used = used if used is not None else set()
    set_contact(config.get("PHOTO_CONTACT"))
    space = is_space_topic(topic, want, *queries) if space is None else space
    seen, candidates = set(), []
    for q in queries:
        if not q or q.lower() in seen:
            continue
        seen.add(q.lower())
        for c in search(q, space=space):
            if c["id"] not in used and c["id"] not in {x["id"] for x in candidates}:
                candidates.append(c)
        if len(candidates) >= 5:
            break
    candidates = candidates[:8]
    if not candidates:
        return None
    with ThreadPoolExecutor(max_workers=5) as pool:
        thumbs = list(pool.map(lambda c: _fetch_image(c["source"], c["thumb"], 6_000_000), candidates))
    shown = [(c, im) for c, im in zip(candidates, thumbs) if im is not None and min(im.size) >= 120]
    if not shown:
        return None
    cand = thumb = verdict = None
    for _ in range(3):
        # another scene, searched at the same time, may take the photo first: then choose again from the rest
        shown = [(c, im) for c, im in shown if c["id"] not in used]
        if not shown:
            return None
        try:
            verdict = vision_pick(config, contact_sheet([im for _, im in shown]), len(shown), topic, want, kids, says)
        except Exception as e:
            logging.warning(f"Photo choice could not be checked: {e}")
            raise CheckerBusy(str(e)[:200])     # no photo is ever used unchecked
        best = int(verdict.get("best") or 0)
        if not 1 <= best <= len(shown):
            return None
        with _RESERVE:           # reserve it, so scenes searched at the same time never share a photo
            if shown[best - 1][0]["id"] not in used:
                cand, thumb = shown[best - 1]
                used.add(cand["id"])
                break
    if cand is None:
        return None
    full = _fetch_image(cand["source"], _nasa_full_url(cand) if cand["source"] == "nasa" else cand["url"])
    if full is None or min(full.size) < 420:
        full = thumb if min(thumb.size) >= 420 else None
    if full is None:
        return None
    full.thumbnail((1920, 1920))
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    full.save(out_path, "PNG")
    return {"source": cand["source"], "title": cand["title"], "page": cand["page"],
            "reason": str(verdict.get("reason") or "")[:120]}
