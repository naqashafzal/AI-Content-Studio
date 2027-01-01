from pathlib import Path

from server.routers.social import export_manual_bundle


def test_sibling_exports_keep_independent_metadata(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    project = Path("workspace") / "two clips"
    project.mkdir(parents=True)
    legacy = project / "publish_metadata.txt"
    legacy.write_text("previous export", encoding="utf-8")

    def export(name, title):
        video = project / name
        video.touch()
        bundle = export_manual_bundle({"video_path": str(video), "title": title})
        assert Path(bundle["video_path"]) == video.resolve()
        return Path(bundle["metadata_path"])

    first = export("Final_A.mp4", "First")
    second = export("Final_B.mp4", "Second")
    assert first != second
    assert first.parent == second.parent == project.resolve()
    assert "TITLE: First\n" in first.read_text(encoding="utf-8")
    alternate = export("Final_A.webm", "Alternate format")
    assert alternate != first
    assert export("Final_A.mp4", "Updated") == first
    assert "TITLE: Updated\n" in first.read_text(encoding="utf-8")
    assert "TITLE: Second\n" in second.read_text(encoding="utf-8")
    assert "TITLE: Alternate format\n" in alternate.read_text(encoding="utf-8")
    assert legacy.read_text(encoding="utf-8") == "previous export"
