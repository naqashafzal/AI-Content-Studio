from unittest.mock import Mock

import numpy as np
import pytest

import pipeline_shorts


@pytest.mark.parametrize("fps, interval", [(30, 1), (30000 / 1001, 1), (25, 0.5)])
def test_motion_samples_stay_aligned_without_seeking(monkeypatch, fps, interval):
    cap = Mock()
    cap.get.return_value = fps
    monkeypatch.setattr(pipeline_shorts.cv2, "VideoCapture", lambda path: cap)
    sampled = []
    cap.grab.side_effect = lambda: cap.grab.call_count <= 1800

    def retrieve():
        sampled.append(cap.grab.call_count - 1)
        return True, np.zeros((2, 2, 3), dtype=np.uint8)

    cap.retrieve.side_effect = retrieve
    profile = pipeline_shorts.compute_visual_motion_profile("sample.mp4", interval)
    assert len(profile) == len(sampled) > 1
    assert sampled[0] == 0
    for i, frame in enumerate(sampled):
        assert abs(frame - i * interval * fps) <= 0.500001
    assert round(len(sampled) * interval * fps) >= 1800
    cap.set.assert_not_called()
    cap.release.assert_called_once()


def test_motion_profile_releases_capture_on_error(monkeypatch):
    cap = Mock()
    cap.get.return_value = 30
    cap.grab.side_effect = RuntimeError("Decode failed")
    monkeypatch.setattr(pipeline_shorts.cv2, "VideoCapture", lambda path: cap)
    assert pipeline_shorts.compute_visual_motion_profile("sample.mp4") == []
    cap.release.assert_called_once()
