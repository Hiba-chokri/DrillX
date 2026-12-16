"""Transparent validation of original rows in acquisition order.

Every rule is driven by the data and by drillx.config / processing options.
No sample IDs, file names or answer keys are referenced here. Validation never
changes values: it reports issues with a proposed action for the operator.
"""
from datetime import datetime

from drillx import config
from drillx.readers.common import CURVES

ACTIONS = {
    "review": "Review this reading. The original value is kept.",
    "keep_gap": "Kept as a gap. Filters and smoothing do not fill it.",
    "quarantine": "Excluded from derived calculations. The original value is kept for review.",
    "excluded_from_replay": "Excluded from timed replay. Other values remain usable.",
    "notice": "Shown as a gap for the whole run. Other curves remain usable.",
}
SEVERITY = {"review": "warning", "keep_gap": "warning", "quarantine": "error",
            "excluded_from_replay": "warning", "notice": "info"}
# Short labels kept compatible with the earlier qc_flags strings.
LABELS = {"missing_value": "Missing {field}", "negative_value": "Negative {field}",
          "high_chi2": "High Chi²", "high_speed": "High speed (candidate)",
          "non_positive_live_time": "Non-positive live time", "invalid_text": "Invalid text in {field}",
          "non_finite_value": "Non-finite {field}", "missing_sentinel": "Missing {field} (code)",
          "invalid_counts": "Invalid counts", "negative_dead_time": "Negative dead time",
          "negative_uncertainty": "Negative {field}", "gr_mismatch": "GR disagrees with counts",
          "repeated_depth": "Repeated depth", "direction_change": "Depth direction change",
          "time_not_increasing": "Time not increasing", "invalid_timestamp": "Invalid timestamp",
          "missing_timestamp": "Missing timestamp", "flat_run": "Flat {field} run",
          "missing_packet": "Missing packet", "spectrum_count_mismatch": "Spectrum total ≠ counts",
          "absent_column": "No {field} column"}
CELL_CODES = {"blank": "missing_value", "missing": "missing_value", "text": "invalid_text",
              "non_finite": "non_finite_value", "sentinel": "missing_sentinel"}


class _Collector:
    def __init__(self, dataset):
        self.dataset, self.issues = dataset, []
        self.rows = (dataset.get("input") or {}).get("rows")

    def add(self, code, index, field, disposition, original, explanation):
        row = self.dataset["raw"][index] if index is not None else None
        self.issues.append({
            "code": code, "label": LABELS[code].format(field=field), "severity": SEVERITY[disposition],
            "sample": row["sample"] if row else None, "index": index,
            "depth_m": row["depth_m"] if row else None, "field": field, "original": original,
            "explanation": explanation, "action": ACTIONS[disposition], "disposition": disposition,
            "row": self.rows[index] if row and self.rows else None})


def _cells(dataset):
    info = dataset.get("input") or {}
    return {(c["index"], c["field"]): c for c in info.get("cells", [])}, set(info.get("absent_fields", []))


def _check_cells(out, dataset, cells, absent):
    """Missing, sentinel, text and non-finite tokens, keeping the original token."""
    packet_fields = [f for f in config.PACKET_FIELDS if f not in absent]
    for index, row in enumerate(dataset["raw"]):
        # A blank GR on a row whose detector packet is also incomplete is one
        # event: the packet check reports it. With a complete packet, a blank
        # GR is a missing reading of its own.
        packet_gap = any(row.get(f) is None for f in packet_fields)
        for field in (*CURVES, *config.UNCERTAINTY_FIELDS, *config.DIAGNOSTIC_FIELDS, *config.PACKET_FIELDS):
            if field in absent or row.get(field) is not None:
                continue
            cell = cells.get((index, field), {"kind": "missing", "token": None})
            code = CELL_CODES.get(cell["kind"])
            blank_judged_elsewhere = (field in config.PACKET_FIELDS or field not in CURVES
                                      or (field == "GR_API" and packet_gap))
            if not code or (code == "missing_value" and blank_judged_elsewhere):
                continue
            disposition = "quarantine" if field == "counts" and code != "missing_sentinel" else "keep_gap"
            explanation = {"missing_value": f"No {field} reading was recorded.",
                           "invalid_text": f"{field} contains text {cell['token']!r} instead of a number.",
                           "non_finite_value": f"{field} is not a finite number ({cell['token']!r}).",
                           "missing_sentinel": f"{field} uses the missing-value code {cell['token']!r}."}[code]
            out.add(code, index, field, disposition, cell["token"], explanation)


def _check_ranges(out, dataset, options):
    for index, row in enumerate(dataset["raw"]):
        for field in CURVES:
            if row.get(field) is not None and row[field] < 0:
                out.add("negative_value", index, field, "review", row[field], f"{field} is negative.")
        for field in config.UNCERTAINTY_FIELDS:
            if row.get(field) is not None and row[field] < 0:
                out.add("negative_uncertainty", index, field, "review", row[field],
                        f"Uncertainty {field} cannot be negative.")
        if row.get("chi2") is not None and row["chi2"] > options["chi2_limit"]:
            out.add("high_chi2", index, "chi2", "review", row["chi2"],
                    f"Chi² {row['chi2']:g} exceeds the review limit {options['chi2_limit']:g}.")
        if row.get("speed_m_min") is not None and abs(row["speed_m_min"]) > options["speed_limit"]:
            out.add("high_speed", index, "speed_m_min", "review", row["speed_m_min"],
                    f"|speed| {abs(row['speed_m_min']):g} m/min exceeds the review limit {options['speed_limit']:g}.")
        counts = row.get("counts")
        if counts is not None and (counts < 0 or counts != int(counts)):
            out.add("invalid_counts", index, "counts", "quarantine", counts,
                    "Detector counts must be a nonnegative whole number.")
        if row.get("live_s") is not None and row["live_s"] <= 0:
            out.add("non_positive_live_time", index, "live_s", "quarantine", row["live_s"],
                    "Live time must be positive; count rates are not computed.")
        if row.get("dead_s") is not None and row["dead_s"] < 0:
            out.add("negative_dead_time", index, "dead_s", "quarantine", row["dead_s"],
                    "Dead time cannot be negative.")



def _check_sequence(out, dataset):
    """Repeated depths and changes of direction, in original acquisition order."""
    rows = dataset["raw"]
    steps = [b["depth_m"] - a["depth_m"] for a, b in zip(rows, rows[1:])]
    moving = [s for s in steps if abs(s) > config.DEPTH_REPEAT_TOLERANCE_M]
    if not moving:
        return
    # The run's direction is the sign of most depth steps (up-run: decreasing depth).
    direction = 1 if sum(s > 0 for s in moving) > len(moving) / 2 else -1
    for index, step in enumerate(steps, start=1):
        if abs(step) <= config.DEPTH_REPEAT_TOLERANCE_M:
            out.add("repeated_depth", index, "depth_m", "review", rows[index]["depth_m"],
                    f"Same depth as sample {rows[index - 1]['sample']}; possible stop or repeat. Both rows kept.")
        elif step * direction < 0:
            out.add("direction_change", index, "depth_m", "review", rows[index]["depth_m"],
                    f"Depth moves {abs(step):.4g} m against the run direction; both rows kept for review.")


def parse_time(text):
    try:
        return datetime.fromisoformat(str(text).strip().replace(" ", "T", 1))
    except ValueError:
        return None


def _check_time(out, dataset):
    rows = dataset["raw"]
    if not any(str(r.get("timestamp") or "").strip() for r in rows):
        return  # no timing in this file: replay reports that once
    previous = None
    for index, row in enumerate(rows):
        token = str(row.get("timestamp") or "").strip()
        moment = parse_time(token) if token else None
        if moment is None:
            code = "invalid_timestamp" if token else "missing_timestamp"
            out.add(code, index, "timestamp", "excluded_from_replay", token,
                    f"Timestamp {token!r} cannot be read." if token else "No timestamp was recorded.")
            continue
        if previous is not None and moment <= previous[1]:
            out.add("time_not_increasing", index, "timestamp", "review", token,
                    f"Time does not increase after sample {rows[previous[0]]['sample']} ({rows[previous[0]]['timestamp']}).")
        previous = (index, moment)


def _check_packets(out, dataset, absent):
    """A packet field missing on a row while comparable rows record it."""
    fields = [f for f in config.PACKET_FIELDS if f not in absent]
    rows = dataset["raw"]
    if not fields or not any(all(r.get(f) is not None for f in fields) for r in rows):
        return
    for index, row in enumerate(rows):
        lost = [f for f in fields if row.get(f) is None]
        if lost and not any(i["index"] == index and i["field"] in lost for i in out.issues):
            out.add("missing_packet", index, "packet", "keep_gap", "",
                    f"Detector packet incomplete: {', '.join(lost)} not recorded while other rows have them.")


def _check_gamma(out, dataset, factor, absent):
    if not factor or "GR_API" in absent:
        return
    for index, row in enumerate(dataset["raw"]):
        gr, counts, live = row.get("GR_API"), row.get("counts"), row.get("live_s")
        if None in (gr, counts, live) or live <= 0 or counts < 0 or counts != int(counts):
            continue
        expected = counts / live * factor
        tolerance = max(config.GR_ABS_TOLERANCE, config.GR_REL_TOLERANCE * abs(expected))
        if abs(gr - expected) > tolerance:
            out.add("gr_mismatch", index, "GR_API", "review", gr,
                    f"GR {gr:.2f} API differs from counts / live time × {factor:g} = {expected:.2f} API "
                    f"(tolerance {tolerance:.2f}).")


def _check_flat_runs(out, dataset, minimum, cells):
    """Long runs of exactly repeated nonzero readings while another curve keeps changing."""
    rows = dataset["raw"]
    for field in CURVES:
        start = 0
        for end in range(1, len(rows) + 1):
            value = rows[start][field]
            if end < len(rows) and value is not None and rows[end][field] == value:
                continue
            length = end - start
            if value not in (None, 0) and length >= minimum:
                others = [f for f in CURVES if f != field]
                changing = any(len({rows[i][f] for i in range(start, end) if rows[i][f] is not None}) > 1
                               for f in others)
                if changing:
                    out.add("flat_run", start, field, "review", value,
                            f"{field} repeats {value:g} exactly for {length} readings (samples "
                            f"{rows[start]['sample']}–{rows[end - 1]['sample']}) while other curves change. "
                            "Possible frozen signal; a stable layer can be genuine.")
            start = end


def _check_spectra(out, dataset):
    rows = dataset["raw"]
    for index, spectrum in enumerate(dataset.get("spectra") or []):
        counts = rows[index].get("counts")
        if spectrum is None or counts is None or counts != int(counts) or counts < 0:
            continue
        total = sum(spectrum)
        if total != counts:
            out.add("spectrum_count_mismatch", index, "raw_spectrum", "review", total,
                    f"Raw channels sum to {total:g} but the packet records {counts:g} counts.")



def gr_factor(dataset):
    """Run calibration for the GR check: TFD header or an explicit value supplied for a CSV."""
    return (dataset.get("metadata", {}).get("calibration") or {}).get("GR_factor")


def validate(dataset, options=None):
    """Report issues on the original rows. Returns {"issues": [...], "checks": {...}}."""
    options = {**config.PROCESS_DEFAULTS, **(options or {})}
    cells, absent = _cells(dataset)
    out = _Collector(dataset)
    for field in CURVES:
        if field in absent:
            out.add("absent_column", None, field, "notice", None,
                    f"The file has no {field} column. The curve is shown as a gap; it is not synthesized.")
    _check_cells(out, dataset, cells, absent)
    _check_ranges(out, dataset, options)
    _check_packets(out, dataset, absent)
    factor = gr_factor(dataset)
    _check_gamma(out, dataset, factor, absent)
    _check_sequence(out, dataset)
    _check_time(out, dataset)
    _check_flat_runs(out, dataset, int(options["flat_run_min"]), cells)
    _check_spectra(out, dataset)
    order = {"absent_column": -1}
    out.issues.sort(key=lambda i: (order.get(i["code"], 0), -1 if i["index"] is None else i["index"]))
    has_spectra = any(s is not None for s in dataset.get("spectra") or [])
    checks = {
        "gr_consistency": ({"status": "run", "factor": factor,
                            "tolerance": f"max({config.GR_ABS_TOLERANCE} API, {config.GR_REL_TOLERANCE:.1%})"}
                           if factor else {"status": "skipped",
                                           "reason": "No run GR calibration. Supply the factor for this CSV."}),
        "spectrum_totals": {"status": "run" if has_spectra else "skipped",
                            **({} if has_spectra else {"reason": "No raw spectrum attached."})},
        "flat_run_min": int(options["flat_run_min"]),
    }
    return {"issues": out.issues, "checks": checks}


def flags_by_row(dataset, issues):
    """qc_flags lists aligned with dataset["raw"]; dataset-level notices are not repeated per row."""
    flags = [[] for _ in dataset["raw"]]
    for issue in issues:
        if issue["index"] is not None and issue["label"] not in flags[issue["index"]]:
            flags[issue["index"]].append(issue["label"])
    return flags

