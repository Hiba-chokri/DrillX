"""Recorded replay: timestamp order, recorded intervals and visible timing problems."""
import pytest

from drillx.ingest import load_files
from drillx.replay import build_timeline


def _dataset(times):
    lines = ["sample,depth_m,timestamp,K_pct"]
    lines += [f"{i},{10 - i * 0.05:.2f},{t},1" for i, t in enumerate(times)]
    return load_files([("run.csv", "\n".join(lines).encode())])


def test_s5_replay_uses_recorded_intervals(s5_dataset):
    timeline = build_timeline(s5_dataset)
    assert timeline["label"] == "Recorded replay"
    assert timeline["live"] is False
    frames = timeline["frames"]
    assert [f["index"] for f in frames] == list(range(460))
    assert frames[0]["offset_s"] == 0
    assert frames[-1]["offset_s"] == pytest.approx(666.193, abs=1e-3)
    gaps = [b["offset_s"] - a["offset_s"] for a, b in zip(frames, frames[1:])]
    assert min(gaps) == pytest.approx(1.346, abs=1e-3) and max(gaps) == pytest.approx(1.704, abs=1e-3)
    assert timeline["problems"] == []


def test_replay_follows_acquisition_order_and_reports_reversal():
    timeline = build_timeline(_dataset(["2026-01-01T00:00:00", "2026-01-01T00:00:02",
                                        "2026-01-01T00:00:01", "2026-01-01T00:00:04"]))
    assert [f["sample"] for f in timeline["frames"]] == [0, 1, 2, 3]
    assert [f["offset_s"] for f in timeline["frames"]] == [0, 2, 2, 4]
    assert [(p["sample"], p["code"]) for p in timeline["problems"]] == [(2, "time_not_increasing")]


def test_unreadable_time_is_skipped_and_visible():
    timeline = build_timeline(_dataset(["2026-01-01T00:00:00", "unknown", "2026-01-01T00:00:03"]))
    assert [f["sample"] for f in timeline["frames"]] == [0, 2]
    assert timeline["frames"][1]["offset_s"] == 3
    assert [(p["sample"], p["code"]) for p in timeline["problems"]] == [(1, "invalid_timestamp")]
    assert timeline["skipped"] == [1]


def test_long_gap_is_reported():
    timeline = build_timeline(_dataset(["2026-01-01T00:00:00", "2026-01-01T00:00:01.5",
                                        "2026-01-01T00:00:03", "2026-01-01T00:01:00"]))
    assert [(p["sample"], p["code"]) for p in timeline["problems"]] == [(3, "long_gap")]


def test_file_without_timestamps_cannot_replay():
    data = load_files([("run.csv", b"depth_m,K_pct\n1,1\n0.9,2\n")])
    timeline = build_timeline(data)
    assert timeline["available"] is False and timeline["frames"] == []
    assert "timestamp" in timeline["reason"]
