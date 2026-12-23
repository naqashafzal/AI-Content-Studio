"""Script Director (only lines are spoken), blog -> video, YouTube Shorts and caption spelling."""
from unittest import mock

import pytest

from server.core import autopilot as ap
from server.core import blog_video, shorts, storyboard
from server.core.speech_text import clean_for_speech

DIRECTED = '''Act as a professional animation director. Create a high quality 3D animated video.

THE LITTLE DINOSAUR AND THE MAGICAL RAINBOW

VIDEO REQUIREMENTS:
- Animation style: High-quality, colorful 3D animated family-friendly cartoon
- Target audience: Children aged 3-7
- Aspect ratio: 16:9
- Use a slow, warm tone. #kids #story

MAIN CHARACTERS:
Toto: A tiny yellow baby dinosaur with big green eyes.
Mimi: A pink bunny with long ears.

SCENE 1 - MORNING IN THE FOREST
Sunlight passes through green trees. Toto plays near a large tree.

Narrator (warm, cheerful voice):
"Once upon a time, in a magical forest, there lived a little dinosaur named Toto."

Toto:
"Wow! What a beautiful day!"

SCENE 2 - THE RAINBOW
A rainbow fades from the sky. Mimi enters the scene.

Mimi:
"Don't worry, Toto! We can find it together."

ANIMATION AND CINEMATOGRAPHY:
- Smooth camera moves, soft lighting.

QUALITY CONTROL:
- No text errors. Keep characters consistent.
'''


def test_directed_script_speaks_only_the_lines():
    board = storyboard.analyse(DIRECTED)
    assert board["mode"] == "directed" and len(board["scenes"]) == 2
    spoken = storyboard.spoken_script(board, labels=False)
    for instruction in ("VIDEO REQUIREMENTS", "Animation style", "#kids", "slow, warm tone", "QUALITY CONTROL",
                        "Act as", "cinematography", "Sunlight passes", "warm, cheerful voice"):
        assert instruction.lower() not in spoken.lower()
    assert "Once upon a time" in spoken and "beautiful day" in spoken and "find it together" in spoken
    assert set(board["speakers"]) >= {"Narrator", "Toto", "Mimi"}
    assert board["kids"] and board["aspect"] == "16:9" and "3D" in board["style"]
    assert "Sunlight" in board["scenes"][0]["visual"]          # directions steer the pictures
    assert {c["name"] for c in board["characters"]} >= {"Toto", "Mimi"}


def test_clean_for_speech_uses_the_director_for_directed_scripts():
    spoken = clean_for_speech(DIRECTED)
    assert "Once upon a time" in spoken and "VIDEO REQUIREMENTS" not in spoken and "#kids" not in spoken


def test_instructions_without_lines_are_never_read_aloud():
    brief = ("Create a 60 second video about saving water.\n\nVIDEO REQUIREMENTS:\n- Style: flat cartoon\n"
             "- Tone: friendly, slow\n- Audience: kids\n\nQUALITY CONTROL:\n- No text in pictures\n- Smooth animation\n")
    assert storyboard.analyse(brief)["mode"] == "brief"
    assert clean_for_speech(brief) == ""


def test_plain_narration_and_podcasts_stay_as_they_were():
    assert storyboard.analyse("Water is life. Every drop counts. Turn off the tap when you brush.")["mode"] == "plain"
    podcast = "Alex: Welcome back to the show.\nMaya: Thanks, happy to be here.\nAlex: Let's start."
    assert storyboard.analyse(podcast)["mode"] == "plain"
    assert "Alex:" in clean_for_speech(podcast, speaker_names=["Alex", "Maya"])


def test_every_character_gets_its_own_voice():
    board = storyboard.analyse(DIRECTED)
    cast = storyboard.cast_voices(board, "Aoede", "-8%")
    assert {"Narrator", "Toto", "Mimi"} <= set(cast)
    assert len({cast[n]["voice"] for n in ("Narrator", "Toto", "Mimi")}) == 3


def test_caption_words_take_their_spelling_from_the_script():
    from pipeline import correct_caption_words
    heard = [{"word": w, "start": i, "end": i + 0.5} for i, w in enumerate(
        ["Once", "upon", "a", "time", "there", "lived", "a", "dinosaur", "named", "Todo.", "Me", "me", "the", "bunny",
         "was", "his", "friend."])]
    fixed = correct_caption_words(heard, "Once upon a time there lived a dinosaur named Toto. Mimi the bunny was his friend.")
    words = [w["word"].strip() for w in fixed]
    assert "Toto." in words and "Mimi" in words and "Todo." not in words
    assert fixed[0]["start"] == 0 and fixed[-1]["end"] == heard[-1]["end"]          # timing is kept


# --------------------------------------------------------------------------- blog -> video
HTML = """<html lang="en"><head><title>Sleep Better Tonight | My Blog</title>
<meta property="og:description" content="Five simple habits."></head><body>
<nav><a href="/">Home</a><p>Menu item that is not part of the article at all, really not.</p></nav>
<article><h1>Sleep Better Tonight</h1>
<p>Most adults need between seven and nine hours of sleep, yet a third of people get less than that every night.</p>
<h2>Keep a schedule</h2>
<p>Going to bed at the same time every day trains your body clock, so falling asleep becomes much easier over time.</p>
<ul><li>Pick a bedtime you can keep on weekends too.</li></ul>
<h2>Put the phone away</h2>
<p>Blue light from screens delays the sleep hormone melatonin, so stop scrolling one hour before you go to bed.</p>
</article>
<footer><p>Copyright notice and a long list of links that nobody should ever hear in a video.</p></footer>
<div class="comments"><p>Great post! I really enjoyed reading this one, thanks for sharing it with us.</p></div>
</body></html>"""


def test_article_is_extracted_without_menus_footers_and_comments():
    article = blog_video.extract_article(HTML, "https://example.com/sleep")
    text = " ".join(s["text"] for s in article["sections"])
    assert article["title"] == "Sleep Better Tonight"
    assert [s["heading"] for s in article["sections"]] == ["", "Keep a schedule", "Put the phone away"]
    assert "melatonin" in text and "Pick a bedtime" in text
    assert "Menu item" not in text and "Copyright" not in text and "Great post" not in text


def test_pasted_markdown_becomes_sections():
    article = blog_video.article_from_text("# 5 Sleep Tips\n\nSleep matters a lot.\n\n## Schedule\n- Same time daily\n\n## Screens\nNo phone in bed.")
    assert article["title"] == "5 Sleep Tips"
    assert [s["heading"] for s in article["sections"]] == ["", "Schedule", "Screens"]


def test_private_addresses_are_refused():
    for url in ("http://127.0.0.1:8008/api/config", "http://localhost/admin", "http://169.254.169.254/latest/meta-data"):
        with pytest.raises(blog_video.BlogError):
            blog_video.fetch_url(url)


def test_blog_plan_keeps_only_numbers_from_the_post():
    article = blog_video.extract_article(HTML, "https://example.com/sleep")
    answer = {"title": "Sleep Better Tonight", "scenes": [
        {"heading": "Why sleep matters", "narration": "Most adults need seven to nine hours of sleep.", "points": [],
         "stat": "", "emoji": "😴", "picture": "a person sleeping", "source_section": 1},
        {"heading": "Keep a schedule", "narration": "Go to bed at the same time every day.", "points": ["Same bedtime", "Weekends too"],
         "stat": "87% better", "emoji": "⏰", "picture": "an alarm clock", "source_section": 2}],
        "seo": {"description": "Learn to sleep better.", "tags": ["sleep"], "hashtags": ["#sleep"], "thumbnail_text": "SLEEP BETTER"}}
    board, seo = blog_video.plan_video({}, article, target_words=110, chat=lambda prompt, system: answer)
    assert board["mode"] == "directed" and len(board["scenes"]) == 2
    assert board["scenes"][1].get("stat", "") == ""              # "87%" is not in the post: not shown
    assert board["scenes"][1]["points"] == ["Same bedtime", "Weekends too"]
    assert "same time every day" in storyboard.spoken_script(board, labels=False)
    assert seo["description"].endswith("https://example.com/sleep")
    assert blog_video.auto_length(article).startswith("Short")


# --------------------------------------------------------------------------- Shorts
def test_short_ends_at_a_sentence_before_the_limit():
    words = [{"word": f"w{i}" + ("." if i % 10 == 9 else ""), "start": i * 0.5, "end": i * 0.5 + 0.4} for i in range(400)]
    cut = shorts.pick_cut(words, total=200.0)
    assert 45 < cut <= shorts.SHORT_MAX_SECONDS
    last = max(w for w in words if w["end"] <= cut)["word"] if False else [w for w in words if w["end"] <= cut][-1]["word"]
    assert last.endswith(".")
    assert shorts.pick_cut(words[:40], total=20.0) == 20.0        # a short video is kept whole


def test_short_title_and_tags_get_the_shorts_tag():
    seo = shorts.short_seo({"title": "Why the Sky Is Blue " * 8, "description": "Hello", "hashtags": ["#sky", "#shorts"]},
                           "https://www.youtube.com/watch?v=abc")
    assert seo["title"].endswith("#Shorts") and len(seo["title"]) <= 100
    assert seo["hashtags"][0] == "#Shorts" and seo["hashtags"].count("#Shorts") == 1
    assert seo["description"].startswith("Watch the full video: https://www.youtube.com/watch?v=abc")


# --------------------------------------------------------------------------- autopilot wiring
def test_a_pasted_script_is_not_accepted_as_a_channel_idea():
    assert ap.looks_like_script(DIRECTED)
    assert not ap.looks_like_script("Animated what-if videos about space and the human body for curious teenagers.")


def test_script_plan_uses_the_storyboard_and_the_users_title():
    seo = {"title": "AI title", "description": "d", "tags": [], "hashtags": [], "thumbnail_text": "TOTO"}
    channel = {"id": "x", "name": "My scripts", "language": "English", "length": "Medium (~3 min)"}
    source = {"kind": "script", "text": DIRECTED, "options": {"aspect": "9:16"}}
    with mock.patch.object(ap.SEOWriter, "run", return_value=dict(seo)):
        made = ap._plan_from_script({}, channel, {"id": "e"}, source, lambda *a, **k: None)
    assert made["board"]["mode"] == "directed" and made["aspect"] == "9:16" and made["made_for_kids"]
    assert made["seo"]["title"] == "The Little Dinosaur and the Magical Rainbow"      # the script's own title is kept
    assert "3D" in made["style"] and "VIDEO REQUIREMENTS" not in made["script"]
    assert made["format"] == "Story / Fable" and made["compact_captions"]


def test_sources_are_saved_per_video_and_bad_ids_are_ignored():
    ap.save_source("abc123def456", {"kind": "script", "text": "hello"})
    assert ap.load_source("abc123def456")["text"] == "hello"
    assert ap.load_source("../../etc/passwd") is None and ap.load_source("") is None


def test_english_words_are_not_changed_by_urdu_pronunciation_rules():
    from pipeline import sanitize_for_tts
    assert sanitize_for_tts("Use the hosted AI. You can use it today.") == "Use the hosted AI. You can use it today."
    urdu = sanitize_for_tts("Aap kaise hain? Mujhe yeh bohot acha laga, lekin use dekh kar kya hota hai.")
    assert "ussey" in urdu and "kaisay" in urdu          # Roman Urdu still gets its pronunciation help


def test_publishing_a_vertical_video_uses_the_shorts_title_and_link(tmp_path, monkeypatch):
    import json
    video = tmp_path / "final_podcast_video.mp4"
    video.write_bytes(b"x")
    (tmp_path / "seo_metadata.json").write_text(json.dumps(
        {"title": "Why Is the Sky Blue?", "description": "d", "tags": [], "hashtags": ["#sky"], "made_for_kids": True,
         "format": "Kids Learning"}))
    ch = ap.create_channel("Kids facts", "Infographic Explainer", "Medium (~3 min)", upload="unlisted")
    ep = ap._new_episode(ch["id"], "job-1", "manual")
    ap.update_episode(ep["id"], video_path=str(video), status="done", title="Why Is the Sky Blue?")
    sent = []
    monkeypatch.setattr(shorts, "is_short", lambda path: True)
    monkeypatch.setattr(ap, "youtube_upload", lambda channel, path, seo, thumb, kids, privacy, log:
                        sent.append((channel["format"], seo["title"], thumb, kids, privacy)) or "abc123")
    links = ap.publish_episode(ep["id"], "video", lambda m: None)
    assert links["video"] == "https://www.youtube.com/shorts/abc123"
    assert sent == [("Kids Learning", "Why Is the Sky Blue? #Shorts", "", True, "unlisted")]
    done = ap.get_episode(ep["id"])
    assert done["short_youtube_id"] == "abc123" and done["youtube_url"].endswith("/shorts/abc123")
    assert ap.publish_episode(ep["id"], "both", lambda m: None) == {}        # nothing is uploaded twice
    ap.delete_channel(ch["id"])


# --------------------------------------------------------------------------- AI Controller (chat)
def test_a_script_pasted_in_the_chat_becomes_one_video_and_not_a_channel(monkeypatch):
    from server.core import controller, free_ai
    started = []
    monkeypatch.setattr(ap, "queue_source_episode", lambda kind, source, options: started.append((kind, source, options)) or
                        {"id": "ep1", "channel_id": "c", "status": "queued", "stage": "Waiting", "title": source["title"],
                         "created_at": 0})
    monkeypatch.setattr(free_ai, "chat_json", lambda *a, **k: pytest.fail("a pasted script must not be sent to the AI"))
    controller.clear_history()
    user, bot = controller.chat(DIRECTED)
    kind, source, options = started[0]
    assert kind == "script" and source["text"] == DIRECTED.strip() and options["upload"] == "off"
    assert source["title"] == "The Little Dinosaur and the Magical Rainbow"
    assert "NOT read aloud" in bot["content"] and bot["actions"][0]["ok"]
    assert len(user["content"]) < 700                     # the chat keeps a short copy, not the whole script
    controller.clear_history()


def test_quick_videos_never_land_in_the_hidden_script_channel(monkeypatch):
    from server.core import controller
    hidden = ap.source_channel("script")
    queued = []
    monkeypatch.setattr(ap, "queue_episode", lambda cid, trigger, topic="": queued.append(cid) or
                        {"id": "ep2", "channel_id": cid, "status": "queued", "stage": "Waiting", "title": topic,
                         "created_at": 0})
    out = controller.tool_make_video({"topic": "Why is the sky blue?", "format": hidden["format"]})
    assert queued and queued[0] != hidden["id"] and out["channel_id"] != hidden["id"]
    assert hidden["id"] not in [c["id"] for c in controller.tool_status({})["channels"]]
    ap.delete_channel(out["channel_id"])


def test_chat_can_ask_for_a_short_or_a_normal_video():
    from server.core import controller
    assert controller._post_as({"post_as": "short"}) == ("9:16", False)
    assert controller._post_as({"post_as": "both"}) == ("", True)
    assert controller._post_as({}) == ("", False)
    assert set(("blog_video", "make_short")) <= set(controller.TOOLS)
