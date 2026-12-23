"""The voice must only read the narration: no headings, hashtags, tone notes or scene descriptions."""
from server.core.speech_text import clean_for_speech


def test_markdown_hashtags_and_tone_notes_are_removed():
    script = (
        "## The Hook\n"
        "(Speaking with hyper-animated, exuberant energy. Highly melodic intonation, exaggerated expressions "
        "of surprise and joy) Hey everyone! 🚀\n"
        "**Excited voice tone:** Welcome back!\n"
        "*laughs* This is *really* big news. [Pause]\n"
        "Visit **https://www.querynza.com/** today.\n"
        "Tone: upbeat\n"
        "#AI #Freelance #Growth\n"
    )
    out = clean_for_speech(script)
    assert out.splitlines() == [
        "Hey everyone!", "Welcome back!", "This is really big news.", "Visit querynza.com today."]
    for bad in ("#", "*", "(", "[", "Hook", "tone", "Tone", "Excited", "laughs", "https", "🚀"):
        assert bad not in out


def test_screenplay_keeps_only_voiceover():
    script = (
        "## Scene 1 — The opportunity (0:00–0:10)\n\n"
        "**Visual:** A freelancer sits at a laptop.\n\n"
        "**Voiceover:**\n\n"
        "\"You're already building websites for clients.\"\n\n"
        "**On-screen text:**\nYour next freelance service is AI.\n\n"
        "Scene 2 (0:10-0:20)\n"
        "**Visual:** Montage:\n\n- A real estate website.\n\n"
        "**Voiceover:**\n\n\"Meet Querynza.\n\nStart today.\"\n"
    )
    assert clean_for_speech(script).splitlines() == [
        "You're already building websites for clients.", "Meet Querynza.", "Start today."]


def test_podcast_speaker_labels_are_kept():
    script = "**Alex:** (Laughs) Welcome to the show!\nMaya: [Surprised] Wow, really? 😄"
    assert clean_for_speech(script, ["Alex", "Maya"]).splitlines() == [
        "Alex: Welcome to the show!", "Maya: Wow, really?"]


def test_normal_sentences_are_untouched():
    text = "Here's the thing: it works. At 9:00 AM we start. Version 3.5 costs $5.99. Scene 1 was great."
    assert clean_for_speech(text) == text
    assert clean_for_speech(clean_for_speech(text)) == text
