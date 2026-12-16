"""Reader for measurement CSVs: project exports, the S5 CSVs and the earlier S5 export."""
from drillx.errors import DataError
from drillx.readers.common import (CURVES, MAX_ROWS, MEASUREMENT_FIELDS, ORIGIN_COLUMNS, build_row, classify,
                                   csv_reader, metadata, normalise_origin, summarise_origin)
from drillx.readers.spectra import attach_spectra  # noqa: F401  (public through this module)

STAGE = "measurements"
# Canonical field -> accepted headers in order of preference. GR_cps is a count
# rate, not API, and is deliberately not an alias of GR_API.
ALIASES = {
    "GR_API": ("GR_API", "GR_API_candidate", "GR_API_estimated"),
    "K_pct": ("K_pct", "K_converted"), "U_ppm": ("U_ppm", "U_converted"),
    "Th_ppm": ("Th_ppm", "Th_converted"),
    "K_pct_err": ("K_pct_err", "K-Error_converted", "K_error_pct"),
    "U_ppm_err": ("U_ppm_err", "U-Error_converted", "U_error_ppm"),
    "Th_ppm_err": ("Th_ppm_err", "Th-Error_converted", "Th_error_ppm"),
    "chi2": ("chi2", "Chi2_converted", "Chi2"),
    "speed_m_min": ("speed_m_min", "speed_candidate_m_min"),
    "voltage_V": ("voltage_V", "voltage_candidate_V"),
    "current_mA": ("current_mA", "current_candidate_mA"),
    "live_s": ("live_s",), "dead_s": ("dead_s",), "counts": ("counts",),
}
TIMESTAMP_COLUMNS = ("timestamp", "time")
# Our measurement exports carry the acquisition depth next to the corrected one.
ORIGINAL_DEPTH_COLUMNS = ("original_depth_m", "raw_depth_m")


def _fail(message, line, field):
    raise DataError(f"Row {line}: {message}", row=line, field=field, stage=STAGE)


def _integer(token, line, field):
    try:
        return int(str(token).strip())
    except (ValueError, TypeError):
        _fail(f"{field} must be an integer.", line, field)


def _identifiers(entries, headers):
    """Sample IDs plus the explicit frame_id mapping, if the file uses frame_id."""
    has_sample, has_frame = "sample" in headers, "frame_id" in headers
    samples = [_integer(e.get("sample"), i + 2, "sample") if has_sample else i for i, e in enumerate(entries)]
    if not has_frame:
        return samples, None, None
    frames = [_integer(e.get("frame_id"), i + 2, "frame_id") for i, e in enumerate(entries)]
    if has_sample:
        offset = frames[0] - samples[0]
        if offset not in (0, 1):
            _fail(f"frame_id {frames[0]} conflicts with sample {samples[0]}.", 2, "frame_id")
    else:
        offset = 1 if min(frames) == 1 else 0
        samples = [frame - offset for frame in frames]
    for index, (frame, sample) in enumerate(zip(frames, samples)):
        if frame - sample != offset:
            _fail(f"frame_id {frame} conflicts with sample {sample} (expected sample = frame_id - {offset}).",
                  index + 2, "frame_id")
    rule = "sample = frame_id - 1 (one-based frames)" if offset else "sample = frame_id"
    return samples, frames, {"source_column": "frame_id", "offset": -offset, "rule": rule}


def _value(entry, names, line, field):
    """Choose one reading among alias columns and reject conflicting ones."""
    parsed = [(name, *classify(entry.get(name))) for name in names]
    numbers = [value for _, value, kind in parsed if kind == "number"]
    if numbers and max(numbers) - min(numbers) > 1e-9 * max(1.0, *map(abs, numbers)):
        _fail(f"columns {', '.join(names)} disagree for {field}.", line, names[-1])
    return next((p for p in parsed if p[2] == "number"), parsed[0])


def parse_csv(data, filename):
    reader = csv_reader(data)
    headers = reader.fieldnames
    if "depth_m" not in headers:
        raise DataError("The CSV must contain a depth_m column (depth in metres).", field="depth_m", stage=STAGE)
    if any(x.startswith(("ch_", "bin_")) for x in headers):
        raise DataError("This is a spectrum file. Upload measurements first, then attach this spectrum CSV.",
                        stage=STAGE)
    present = {field: [h for h in choices if h in headers] for field, choices in ALIASES.items()}
    if not any(present[key] for key in CURVES):
        raise DataError("Include at least one curve: GR_API, K_pct, U_ppm, or Th_ppm "
                        "(the supplied *_converted columns also work).", stage=STAGE)
    entries = []
    for entry in reader:
        entries.append(entry)
        if len(entries) > MAX_ROWS:
            raise DataError(f"Please use a file with at most {MAX_ROWS:,} measurements.", stage=STAGE)
    if not entries:
        raise DataError("The CSV has no measurement rows.", stage=STAGE)
    time_column = next((c for c in TIMESTAMP_COLUMNS if c in headers), None)
    depth_column = next((c for c in ORIGINAL_DEPTH_COLUMNS if c in headers), None)
    origin_column = next((c for c in ORIGIN_COLUMNS if c in headers), None)
    samples, frames, mapping = _identifiers(entries, headers)
    id_field = "sample" if "sample" in headers or not frames else "frame_id"
    rows, cells, originals, seen = [], [], [], set()
    for index, (entry, sample) in enumerate(zip(entries, samples)):
        line = index + 2
        depth, kind = classify(entry.get("depth_m"))
        if kind != "number":
            _fail("depth_m must be a finite number.", line, "depth_m")
        if sample in seen:
            _fail(f"duplicate sample ID {sample}.", line, id_field)
        seen.add(sample)
        original, kind = classify(entry.get(depth_column)) if depth_column else (None, "absent")
        if kind not in ("number", "blank", "absent"):
            _fail(f"{depth_column} must be a finite number.", line, depth_column)
        originals.append(depth if original is None else original)
        values = {}
        for field, names in present.items():
            if not names:
                continue
            name, value, kind = _value(entry, names, line, field)
            values[field] = value
            if kind != "number":
                cells.append({"index": index, "field": field, "column": name, "kind": kind,
                              "token": entry.get(name) or ""})
        timestamp = (entry.get(time_column) or "").strip() if time_column else ""
        row = build_row(sample, depth, timestamp, values)
        if origin_column:
            row["data_origin"] = normalise_origin(entry.get(origin_column))
        rows.append(row)
    notes = ["Hole ID is inferred from the filename; confirm before export.",
             "CSV units are taken from column names. Candidate columns retain the source's unverified interpretation."]
    if mapping:
        notes.append(f"Sample IDs mapped from frame_id: {mapping['rule']}. The source frame_id is preserved.")
    origin, origin_source = summarise_origin([r["data_origin"] for r in rows] if origin_column else [],
                                             f"{origin_column} column" if origin_column else None)
    if origin == "mixed":
        notes.append("Data origin is mixed: rows declare different origins. Each row keeps its own label.")
    elif origin == "unknown":
        notes.append("Data origin is not declared in this CSV. Confirm whether it is field or synthetic data.")
    elif origin != "field":
        notes.append(f"This file declares its data as {origin}. It is not a field acquisition.")
    return {"metadata": {**metadata(filename, rows, "CSV", notes), "calibration": {"GR_factor": None},
                         "id_mapping": mapping, "data_origin": origin, "data_origin_source": origin_source},
            "raw": rows, "spectra": [None] * len(rows), "stabilized": [None] * len(rows),
            "input": {"format": "CSV", "rows": [i + 2 for i in range(len(rows))], "cells": cells,
                      "absent_fields": [f for f in MEASUREMENT_FIELDS if not present[f]],
                      "columns": {f: names[0] for f, names in present.items() if names},
                      "timestamp_column": time_column, "original_depth_column": depth_column,
                      "original_depths": originals if depth_column else None, "source_ids": frames}}

