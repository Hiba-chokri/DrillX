"""Timeline for a recorded replay of an acquisition file.

Frames follow acquisition order (the file order) and use the recorded
timestamps. This replays a file; it is not a live hardware connection.
"""
import statistics

from drillx.quality_control import parse_time

LONG_GAP_FACTOR = 5  # a step longer than 5 x the median interval is reported


def build_timeline(dataset):
    rows = dataset["raw"]
    timeline = {"label": "Recorded replay", "live": False, "available": False, "frames": [],
                "problems": [], "skipped": [], "median_interval_s": None, "duration_s": 0}
    if not any(str(r.get("timestamp") or "").strip() for r in rows):
        timeline["reason"] = "This file has no timestamp column, so it cannot be replayed in time."
        return timeline
    start, latest, frames = None, None, []
    for index, row in enumerate(rows):
        token = str(row.get("timestamp") or "").strip()
        moment = parse_time(token) if token else None
        if moment is None:
            timeline["skipped"].append(row["sample"])
            timeline["problems"].append({"sample": row["sample"], "index": index, "code": "invalid_timestamp",
                                         "message": f"Timestamp {token!r} cannot be read; frame skipped."})
            continue
        start = start or moment
        offset = (moment - start).total_seconds()
        if latest is not None and offset <= latest:
            timeline["problems"].append({"sample": row["sample"], "index": index, "code": "time_not_increasing",
                                         "message": "Time does not increase; the frame is shown without waiting."})
            offset = latest  # never move the playback clock backwards
        frames.append({"index": index, "sample": row["sample"], "offset_s": round(offset, 6)})
        latest = offset
    steps = [b["offset_s"] - a["offset_s"] for a, b in zip(frames, frames[1:]) if b["offset_s"] > a["offset_s"]]
    if steps:
        median = statistics.median(steps)
        timeline["median_interval_s"] = median
        for previous, frame in zip(frames, frames[1:]):
            if frame["offset_s"] - previous["offset_s"] > LONG_GAP_FACTOR * median:
                timeline["problems"].append({
                    "sample": frame["sample"], "index": frame["index"], "code": "long_gap",
                    "message": f"{frame['offset_s'] - previous['offset_s']:.1f} s since the previous frame "
                               f"(median {median:.2f} s)."})
    timeline["problems"].sort(key=lambda p: p["index"])
    timeline.update(frames=frames, available=bool(frames), duration_s=frames[-1]["offset_s"] if frames else 0)
    return timeline
