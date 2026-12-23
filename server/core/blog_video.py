"""Blog -> video: read an article (web link, pasted text or an uploaded file) and plan an explainer video.

  read_article()  ->  {"title", "url", "site", "description", "sections": [{"heading", "text", "images"}], "words"}
  plan_video()    ->  a storyboard (see storyboard.py) where every scene has narration, a heading, key points
                      and a picture idea, plus YouTube title / description / tags.

Only the Python standard library is used for reading web pages, Word files and text. PDF needs `pypdf`.
"""
import io
import json
import logging
import os
import re
import zipfile
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import requests

BROWSER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                 "Chrome/131.0 Safari/537.36 AIContentStudio/2.0")
MAX_PAGE_BYTES = 5_000_000
MAX_UPLOAD_BYTES = 15_000_000
TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".html", ".htm", ".docx", ".pdf"}

_SKIP_TAGS = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "button", "iframe",
              "select", "template", "dialog", "figcaption", "video", "audio", "canvas"}
_BLOCK_TAGS = {"p", "li", "blockquote", "h1", "h2", "h3", "h4", "pre", "td", "dd", "dt"}
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_JUNK_CLASS = re.compile(
    r"comment|sidebar|side-bar|footer|masthead|site-header|navbar|nav-|menu|related|share|social|promo|advert|"
    r"\bads?\b|cookie|newsletter|subscribe|breadcrumb|popup|modal|widget|author-bio|byline|tags?-list|pagination|"
    r"table-of-contents|\btoc\b|skip-link|screen-reader", re.I)
_ARTICLE_CLASS = re.compile(r"(?:post|entry|article|blog|story|content)[-_]?(?:content|body|text|main|single)|"
                            r"\barticle\b|\bprose\b|markdown-body|post-content", re.I)
_JUNK_IMAGE = re.compile(r"logo|avatar|icon|sprite|gravatar|emoji|badge|button|banner-ad|pixel|tracking|spinner|"
                         r"placeholder|\.svg(?:\?|$)|data:image", re.I)


class BlogError(RuntimeError):
    pass


# --------------------------------------------------------------------------- reading a web page
def fetch_url(url):
    """Download a public web page. Private addresses and this server are refused, also after redirects."""
    from server.core.visuals import check_public_url, VisualsError
    current = (url or "").strip()
    if not current:
        raise BlogError("Please give the web address of the blog post.")
    for _ in range(6):
        try:
            current = check_public_url(current)
        except VisualsError as e:
            raise BlogError(str(e))
        try:
            r = requests.get(current, timeout=(12, 30), stream=True, allow_redirects=False,
                             headers={"User-Agent": BROWSER_AGENT, "Accept": "text/html,application/xhtml+xml",
                                      "Accept-Language": "en;q=0.9,*;q=0.5"})
        except requests.RequestException as e:
            raise BlogError(f"The page could not be opened ({type(e).__name__}).")
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
            current = urljoin(current, r.headers["location"])
            r.close()
            continue
        if r.status_code != 200:
            raise BlogError(f"The website answered with error {r.status_code} for this page.")
        if "html" not in r.headers.get("content-type", "html") and "text" not in r.headers.get("content-type", "text"):
            raise BlogError("That link is not a web page (it looks like a file). Upload the file instead.")
        body = b""
        for chunk in r.iter_content(65536):
            body += chunk
            if len(body) > MAX_PAGE_BYTES:
                break
        r.close()
        encoding = r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else None
        return current, body.decode(encoding or "utf-8", errors="replace")
    raise BlogError("The page redirects too many times.")


def _rendered_html(url):
    """Pages that build their text with JavaScript: read them with the built-in browser."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        try:
            page = browser.new_page(user_agent=BROWSER_AGENT)
            try:
                page.goto(url, wait_until="networkidle", timeout=40000)
            except Exception:
                page.goto(url, wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(1200)
            return page.content()
        finally:
            browser.close()


class _Extractor(HTMLParser):
    def __init__(self, base_url):
        super().__init__(convert_charrefs=True)
        self.base = base_url
        self.meta, self.blocks = {}, []
        self.stack = []            # [(tag, skip, article, main)]
        self.buf, self.block_tag = [], None
        self.in_title, self.title = False, ""

    # -- state helpers
    def _flags(self):
        skip = any(s[1] for s in self.stack)
        article = any(s[2] for s in self.stack)
        main = any(s[3] for s in self.stack)
        return skip, article, main

    def _flush(self):
        if self.block_tag and self.buf:
            text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
            if text:
                _, article, main = self._flags()
                self.blocks.append({"tag": self.block_tag, "text": text, "article": article, "main": main})
        self.buf, self.block_tag = [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key and a.get("content"):
                self.meta.setdefault(key, a["content"].strip())
            return
        if tag == "html" and a.get("lang"):
            self.meta["lang"] = a["lang"]
        if tag == "title":
            self.in_title = True
        ident = f"{a.get('class') or ''} {a.get('id') or ''}"
        skip = tag in _SKIP_TAGS or bool(_JUNK_CLASS.search(ident)) or a.get("aria-hidden") == "true" \
            or "display:none" in (a.get("style") or "").replace(" ", "")
        article = tag == "article" or a.get("itemprop") == "articleBody" or bool(_ARTICLE_CLASS.search(ident))
        main = tag == "main" or a.get("role") == "main"
        if tag == "img":
            src = a.get("src") or a.get("data-src") or a.get("data-lazy-src") or ""
            if not src and a.get("srcset"):
                src = a["srcset"].split(",")[-1].strip().split(" ")[0]
            skip_now, art, mn = self._flags()
            if src and not skip_now and not skip and not _JUNK_IMAGE.search(src + " " + ident):
                try:
                    width = int(re.sub(r"\D", "", a.get("width") or "") or 0)
                except ValueError:
                    width = 0
                if not width or width >= 300:
                    self._flush()
                    self.blocks.append({"tag": "img", "src": urljoin(self.base, src), "alt": (a.get("alt") or "").strip(),
                                        "article": art, "main": mn})
            return
        if tag in _VOID_TAGS:
            if tag == "br" and self.block_tag:
                self.buf.append(" ")
            return
        self.stack.append((tag, skip, article, main))
        if tag in _BLOCK_TAGS and not self._flags()[0]:
            self._flush()
            self.block_tag = tag

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag in _BLOCK_TAGS:
            self._flush()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.block_tag and not self._flags()[0]:
            self.buf.append(data)


def extract_article(html, url=""):
    """HTML -> article dict. Keeps the real article and drops menus, sidebars, comments and footers."""
    parser = _Extractor(url)
    try:
        parser.feed(html)
        parser._flush()
    except Exception as e:  # broken HTML: use what was read so far
        logging.warning(f"HTML parsing stopped early: {e}")
    blocks = parser.blocks

    def words_of(items):
        return sum(len(b.get("text", "").split()) for b in items if b["tag"] in ("p", "li", "blockquote"))
    for flag in ("article", "main"):
        chosen = [b for b in blocks if b[flag]]
        if words_of(chosen) >= 120 and words_of(chosen) >= 0.35 * max(1, words_of(blocks)):
            blocks = chosen
            break

    meta = parser.meta
    title = meta.get("og:title") or meta.get("twitter:title") or ""
    h1 = next((b["text"] for b in blocks if b["tag"] == "h1"), "")
    page_title = re.split(r"\s+[|–—·•]\s+|\s+-\s+", parser.title.strip())[0].strip()
    title = (h1 or title or page_title).strip()
    parts = re.split(r"\s+[|·•]\s+", title)       # "Post title | Site name" -> "Post title"
    if len(parts) > 1 and len(parts[0]) >= 12:
        title = parts[0].strip()
    sections, current = [], {"heading": "", "text": [], "images": []}
    lead_image = meta.get("og:image") or meta.get("twitter:image") or ""
    for b in blocks:
        if b["tag"] in ("h1", "h2", "h3", "h4"):
            if b["tag"] == "h1" and b["text"].strip().lower() == title.lower():
                continue
            if len(b["text"]) > 160:
                current["text"].append(b["text"])
                continue
            if current["text"] or current["images"]:
                sections.append(current)
            current = {"heading": b["text"].strip(" :"), "text": [], "images": []}
        elif b["tag"] == "img":
            current["images"].append(b["src"])
        else:
            text = b["text"]
            if b["tag"] in ("p", "td", "dd", "dt") and len(text) < 30 and not re.search(r"[.!?:]$", text):
                continue  # menu crumbs, dates, "Share", author names ...
            if b["tag"] == "pre" and len(text) > 600:
                continue  # long code listings are not narrated
            current["text"].append(("• " + text) if b["tag"] == "li" else text)
    if current["text"] or current["images"]:
        sections.append(current)
    sections = [{"heading": s["heading"], "text": "\n".join(s["text"]).strip(), "images": s["images"][:3]}
                for s in sections if s["text"] or s["images"]]
    # tiny trailing sections ("Related posts", "Leave a reply") are not part of the article
    while sections and len(sections) > 2 and len(sections[-1]["text"].split()) < 12 and not sections[-1]["images"]:
        sections.pop()
    if lead_image and sections and not _JUNK_IMAGE.search(lead_image):
        lead = urljoin(url, lead_image)
        if lead not in sections[0]["images"]:
            sections[0]["images"].insert(0, lead)
    article = {"title": title[:200], "url": url, "site": meta.get("og:site_name") or urlparse(url).netloc,
               "description": (meta.get("og:description") or meta.get("description") or "")[:500],
               "language": (meta.get("lang") or "")[:10], "sections": sections}
    article["words"] = sum(len(s["text"].split()) for s in sections)
    return article


# --------------------------------------------------------------------------- text and files
def article_from_text(text, title=""):
    """Pasted text or Markdown -> article dict. Lines starting with # (or short lines in CAPITALS) are headings."""
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    sections, current = [], {"heading": "", "text": [], "images": []}
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        image = re.match(r"^!\[[^\]]*\]\((https?://[^)\s]+)\)", line)
        if image:
            current["images"].append(image.group(1))
            continue
        heading = re.match(r"^#{1,6}\s+(.+)$", line)
        bare = re.sub(r"[*_`]", "", line).strip()
        caps = len(bare) < 80 and len(bare.split()) <= 10 and bare.isupper() and not re.search(r"[.!?]$", bare)
        if heading or caps:
            name = re.sub(r"[*_`#]", "", heading.group(1) if heading else bare).strip(" :")
            if not title and not sections and not current["text"]:
                title = name
                continue
            if current["text"] or current["images"]:
                sections.append(current)
            current = {"heading": name, "text": [], "images": []}
            continue
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"^\s*(?:[-*+•]|\d{1,2}[.)])\s+", "• ", line)
        line = re.sub(r"\*\*|__|`|^>\s*", "", line).strip()
        if line:
            current["text"].append(line)
    if current["text"] or current["images"]:
        sections.append(current)
    sections = [{"heading": s["heading"], "text": "\n".join(s["text"]).strip(), "images": s["images"][:3]} for s in sections]
    if not title and sections:
        first = sections[0]["text"].split("\n")[0]
        title = first[:90] if len(first) <= 110 else " ".join(first.split()[:10])
    article = {"title": (title or "Untitled").strip()[:200], "url": "", "site": "", "description": "", "language": "",
               "sections": sections}
    article["words"] = sum(len(s["text"].split()) for s in sections)
    return article


def _docx_text(data):
    """Word file -> Markdown-like text (headings keep their level)."""
    import xml.etree.ElementTree as ET
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.getinfo("word/document.xml").file_size > 40_000_000:
                raise BlogError("That Word file is too large.")
            root = ET.fromstring(z.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError):
        raise BlogError("That Word file could not be read. Save it again as .docx, or paste the text.")
    lines = []
    for para in root.iter(f"{ns}p"):
        text = "".join(t.text or "" for t in para.iter(f"{ns}t")).strip()
        if not text:
            continue
        style = para.find(f"{ns}pPr/{ns}pStyle")
        name = (style.get(f"{ns}val") if style is not None else "") or ""
        level = re.search(r"(?:heading|title)\s*(\d)?", name, re.I)
        if level:
            lines.append("#" * int(level.group(1) or 1) + " " + text)
        elif para.find(f"{ns}pPr/{ns}numPr") is not None:
            lines.append("- " + text)
        else:
            lines.append(text)
    return "\n\n".join(lines)


def _pdf_text(data):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise BlogError("PDF reading is not installed on this server. Paste the text, or upload a Word or text file.")
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(page.extract_text() or "") for page in reader.pages[:80]]
    except Exception:
        raise BlogError("That PDF could not be read (it may be scanned pictures). Paste the text instead.")
    text = "\n\n".join(pages)
    text = re.sub(r"-\n(?=[a-z])", "", text)              # words split at line ends
    text = re.sub(r"(?<![.!?:\n])\n(?=[a-z(])", " ", text)  # lines of one paragraph
    return text


def article_from_upload(filename, data):
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in TEXT_EXTENSIONS:
        raise BlogError("Please upload a .txt, .md, .html, .docx or .pdf file.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise BlogError("That file is too large (15 MB is the limit).")
    stem = re.sub(r"[_-]+", " ", os.path.splitext(os.path.basename(filename))[0]).strip()
    if ext in (".html", ".htm"):
        article = extract_article(data.decode("utf-8", errors="replace"))
        article["title"] = article["title"] or stem
        return article
    if ext == ".docx":
        return article_from_text(_docx_text(data)) | {"file": filename}
    if ext == ".pdf":
        return article_from_text(_pdf_text(data), title="") | {"file": filename}
    return article_from_text(data.decode("utf-8", errors="replace")) | {"file": filename}


def read_article(url="", text="", title=""):
    """The article behind a link, or made from pasted text."""
    if (text or "").strip():
        article = article_from_text(text, title)
    else:
        final_url, html = fetch_url(url)
        article = extract_article(html, final_url)
        if article["words"] < 150:  # the text is probably drawn by JavaScript
            try:
                rendered = extract_article(_rendered_html(final_url), final_url)
                if rendered["words"] > article["words"]:
                    article = rendered
            except Exception as e:
                logging.warning(f"Could not render {final_url} in the browser: {e}")
    if title.strip():
        article["title"] = title.strip()[:200]
    if article["words"] < 60:
        raise BlogError("Not enough text was found (under 60 words). If the page needs a login or blocks robots, "
                        "paste the blog text instead.")
    return article


def download_images(article, folder, max_images=8):
    """Save the article's own pictures (big enough, not logos) into `folder`. Sets section["image"]."""
    from PIL import Image
    from server.core.visuals import check_public_url
    os.makedirs(folder, exist_ok=True)
    saved, seen = 0, set()
    for index, section in enumerate(article.get("sections") or []):
        for src in section.get("images") or []:
            if saved >= max_images or src in seen:
                break
            seen.add(src)
            try:
                with requests.get(check_public_url(src), timeout=(10, 30), stream=True,
                                  headers={"User-Agent": BROWSER_AGENT, "Referer": article.get("url") or ""}) as r:
                    if not r.ok or not r.headers.get("content-type", "").startswith("image/"):
                        continue
                    body = b""
                    for chunk in r.iter_content(65536):
                        body += chunk
                        if len(body) > 12_000_000:
                            break
                if not 12_000 < len(body) <= 12_000_000:
                    continue
                with Image.open(io.BytesIO(body)) as im:
                    im.load()
                    if im.width < 500 or im.height < 280 or not 0.5 <= im.width / im.height <= 3.2:
                        continue
                    im = im.convert("RGB")
                    im.thumbnail((2400, 2400))
                    path = os.path.join(folder, f"blog_{index + 1}_{saved + 1}.jpg")
                    im.save(path, "JPEG", quality=92)
                section["image"] = path
                saved += 1
                break  # one picture per section is enough
            except Exception as e:
                logging.info(f"Blog picture skipped ({src[:80]}): {e}")
    return saved


# --------------------------------------------------------------------------- planning the video
def _post_text(article, budget=18000):
    """The article as numbered sections, shortened evenly when it is very long."""
    sections = article.get("sections") or []
    total = sum(len(s["text"]) for s in sections) or 1
    parts = []
    for i, s in enumerate(sections):
        text = s["text"]
        if total > budget:
            share = max(500, int(budget * len(text) / total))
            if len(text) > share:
                text = text[:share].rsplit(" ", 1)[0] + " …"
        picture = " (this section has its own picture)" if s.get("image") else ""
        parts.append(f"Section {i + 1}: {s['heading'] or '(introduction)'}{picture}\n{text}")
    return "\n\n".join(parts)


def auto_length(article):
    """A fitting video length for the article when the user did not choose one."""
    words = article.get("words") or 0
    return "Short (YouTube Short, ~45 s)" if words < 220 else "Medium (~3 min)" if words < 1500 else "Long (~6 min)"


def plan_video(config, article, target_words=430, language="English", vertical=False, chat=None):
    """AI writer: article -> storyboard with narration, on-screen points and picture ideas (+ SEO)."""
    from server.core import free_ai, storyboard
    chat = chat or (lambda prompt, system: free_ai.chat_json(config, prompt, system, task="creative"))
    scenes_min = 3 if target_words < 180 else 5 if target_words < 600 else 8
    scenes_max = 5 if target_words < 180 else 9 if target_words < 600 else 14
    per_scene = max(25, int(target_words / ((scenes_min + scenes_max) / 2)))
    prompt = f"""Turn the blog post below into the script of a narrated explainer video. The viewer has NOT read the post.

How to explain it properly:
- Scene 1 is a hook: say in one or two sentences what the viewer will learn and why it matters to them.
- Then go through the post's main ideas in the same order, one scene per idea. For each idea say what it is,
  why it matters and the example, step or number the post gives. Explain any special word in simple terms.
- The last scene is a short recap of the 2-3 biggest takeaways and one friendly call to action.
- Use ONLY facts, names, numbers and examples that are in the post. Do not invent anything.
- Write for the ear: short sentences, "you", everyday words. Never say "in this article", "this blog post",
  "as mentioned above" or "click the link". Do not read headings, lists of links or code aloud.
- Total length about {target_words} words of narration in {scenes_min} to {scenes_max} scenes
  (about {per_scene} words per scene). Language of everything you write: {language}.

For each scene return:
  "heading": 2-5 words shown on screen
  "narration": the words the narrator says
  "points": 2-3 key points shown on screen, each at most 6 words ([] for the hook)
  "stat": one short number or fact said in this scene such as "3x faster" or "40%", or ""
  "emoji": one fitting emoji
  "picture": one clear illustration idea for this scene (people, objects, places; never text in the picture)
  "source_section": the number of the post section this scene explains, or 0

Return JSON:
{{"title": "video title, max 80 characters, curiosity-driven but honest",
 "scenes": [...],
 "seo": {{"description": "3 short paragraphs: hook, what the video covers, call to action",
         "tags": ["12 search tags"], "hashtags": ["3 hashtags"], "thumbnail_text": "2-5 BIG WORDS"}}}}

BLOG POST
Title: {article.get('title')}
{('Summary: ' + article['description']) if article.get('description') else ''}

{_post_text(article)}"""
    system = "You are an expert teacher and YouTube scriptwriter. Answer only with JSON."
    data = chat(prompt, system)
    if not isinstance(data, dict) or not data.get("scenes"):
        raise BlogError("The AI writer did not return a usable video plan. Please try again.")
    sections = article.get("sections") or []
    source_text = (article.get("title", "") + " " + " ".join(s["text"] for s in sections)).lower()
    for sc in data["scenes"]:
        if not isinstance(sc, dict):
            continue
        sc["onscreen"] = str(sc.get("heading") or "").strip()[:60]
        sc["visual"] = str(sc.get("picture") or "").strip()
        sc["points"] = [str(p).strip()[:60] for p in (sc.get("points") or []) if str(p).strip()][:3]
        stat = str(sc.get("stat") or "").strip()[:24]
        # a number on screen must really be in the post
        digits = re.findall(r"\d[\d.,]*", stat)
        real = bool(stat and digits and all(d.strip(".,") in source_text for d in digits))
        # "1 lead" or "5 AI" is not worth a big number on screen: keep 2+ digits, or units such as % x $ /
        strong = bool(re.search(r"\d{2}|\d\s*(?:%|x\b|×|k\b|m\b|bn\b)|[$€£₹]\s*\d|\d\s*/\s*\d", stat, re.I))
        sc["stat"] = stat if real and strong else ""
        try:
            n = int(sc.get("source_section") or 0)
        except (TypeError, ValueError):
            n = 0
        if 1 <= n <= len(sections) and sections[n - 1].get("image"):
            sc["image"] = sections[n - 1]["image"]
    board = storyboard.normalise(data, base={"title": "", "style": "", "audience": "", "kids": False, "aspect": "",
                                             "language": language, "characters": []})
    used = set()
    for sc in board["scenes"]:  # every blog picture is shown once
        if sc.get("image") in used:
            sc.pop("image", None)
        elif sc.get("image"):
            used.add(sc["image"])
    board["title"] = str(data.get("title") or article.get("title") or "")[:100]
    board["mode"], board["source"] = "directed", "blog"
    said = storyboard.spoken_script(board, labels=False).lower()
    unknown = sorted({n for n in re.findall(r"\b\d[\d,.]*\d\b|\b\d{2,}\b", said) if n.strip(".,") not in source_text})
    board["unverified_numbers"] = unknown[:12]
    seo = data.get("seo") if isinstance(data.get("seo"), dict) else {}
    seo = {"title": board["title"], "description": str(seo.get("description") or article.get("description") or ""),
           "tags": [str(t) for t in (seo.get("tags") or [])][:15], "hashtags": [str(h) for h in (seo.get("hashtags") or [])][:5],
           "thumbnail_text": str(seo.get("thumbnail_text") or " ".join(board["title"].split()[:4]))[:40]}
    if article.get("url"):
        seo["description"] = (seo["description"].rstrip() + f"\n\nRead the full post: {article['url']}").strip()
    return board, seo


def summary(article):
    return {"title": article.get("title"), "site": article.get("site"), "url": article.get("url"),
            "words": article.get("words"), "sections": [s["heading"] or "(introduction)" for s in article.get("sections") or []][:30],
            "pictures": sum(1 for s in article.get("sections") or [] if s.get("images")),
            "preview": " ".join((article.get("sections") or [{"text": ""}])[0]["text"].split()[:60])}


def to_json(article):
    return json.dumps(article, indent=1, ensure_ascii=False)
