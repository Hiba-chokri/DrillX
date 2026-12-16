"""Reversible corrections, recomputed from the source rows on every run.

Order: approved manual edits (final for their field) -> approved spike
replacements (the Hampel filter only proposes; nothing changes without
approval) -> centred moving average in metres (skips manually edited cells and
keeps gaps) -> depth shift. Source rows and spectra are never modified.
"""
import copy
import math
import statistics
from datetime import datetime, timezone

from drillx import config
from drillx.errors import DataError
from drillx.quality_control import flags_by_row, validate
from drillx.readers.common import CURVES
from drillx.readers.spectra import original_depths

DEFAULTS = dict(config.PROCESS_DEFAULTS)
HAMPEL_HALF_WINDOW = 3  # seven depth-ordered readings
HAMPEL_SIGMAS = 3
MAD_SCALE = 1.4826
REASON_ZERO_MAD = "Zero local variation (MAD)"
REASON_THRESHOLD = "Above local Hampel threshold"
STATUS_REVIEW = {"review", "quarantine"}


def finite(value, name, low, high):
    if isinstance(value, bool):
        raise DataError(f"{name} must be a number.")
    try:
        value = float(value)
    except (ValueError, TypeError) as error:
        raise DataError(f"{name} must be a number.") from error
    if not math.isfinite(value) or not low <= value <= high:
        raise DataError(f"{name} must be between {low} and {high}.")
    return value


def check_options(options):
    options = {**DEFAULTS, **(options or {})}
    options["depth_shift"] = finite(options["depth_shift"], "Depth shift", -10000, 10000)
    options["smooth_m"] = finite(options["smooth_m"], "Smoothing window", 0, 10)
    options["chi2_limit"] = finite(options["chi2_limit"], "Chi² limit", 0.01, 10000)
    options["speed_limit"] = finite(options["speed_limit"], "Speed limit", 0.01, 10000)
    flat = finite(options["flat_run_min"], "Flat-run window", 3, 10000)
    if flat != int(flat):
        raise DataError("Flat-run window must be a whole number of readings.")
    options["flat_run_min"] = int(flat)
    if not isinstance(options["despike"], bool):
        raise DataError("Despike must be true or false.")
    return {key: options[key] for key in DEFAULTS}


def check_edits(dataset, edits):
    edits = edits or []
    raw = dataset["raw"]
    if not isinstance(edits, list) or len(edits) > len(raw) * len(CURVES):
        raise DataError("Invalid list of manual corrections.")
    lookup = {r["sample"]: i for i, r in enumerate(raw)}
    validated, seen = [], set()
    for edit in edits:
        if not isinstance(edit, dict):
            raise DataError("Each correction must specify sample, field, value and a reason.")
        sample, field = edit.get("sample"), edit.get("field")
        if isinstance(sample, bool) or not isinstance(sample, int) or sample not in lookup or field not in CURVES:
            raise DataError("Correction refers to an unknown sample or curve.")
        if (sample, field) in seen:
            raise DataError("Only one correction per sample and curve is allowed.")
        seen.add((sample, field))
        reason = str(edit.get("reason", "")).strip()
        if not reason or len(reason) > 500:
            raise DataError("Add a correction reason (up to 500 characters).")
        value = finite(edit.get("value"), "Corrected value", -1e9, 1e9)
        validated.append({"sample": sample, "field": field, "value": value, "reason": reason,
                          "original": raw[lookup[sample]][field]})
    return validated


def spike_suggestions(rows, order, protected):
    """Hampel preview on depth-ordered readings. Proposes values; never applies them.

    A suggestion is approvable only when the local MAD is positive and it would
    not replace a positive reading with zero (a possible genuine peak).
    """
    suggestions = []
    for field in CURVES:
        values = [rows[i][field] for i in order]
        for position, index in enumerate(order):
            value = values[position]
            if value is None or (index, field) in protected:
                continue
            window = values[max(0, position - HAMPEL_HALF_WINDOW):position + HAMPEL_HALF_WINDOW + 1]
            neighbours = [v for v in window if v is not None]
            if len(neighbours) < 3:
                continue
            median = statistics.median(neighbours)
            mad = statistics.median(abs(v - median) for v in neighbours)
            if abs(value - median) <= max(HAMPEL_SIGMAS * MAD_SCALE * mad, 1e-12):
                continue
            zero_mad, to_zero = mad == 0, median == 0 and value > 0
            eligible = not zero_mad and not to_zero
            suggestions.append({
                "sample": rows[index]["sample"], "index": index, "field": field,
                "depth_m": rows[index]["depth_m"], "original": value, "suggested": median, "local_mad": mad,
                "reason": REASON_ZERO_MAD if zero_mad else REASON_THRESHOLD, "eligible": eligible,
                "action": ("Approve to replace with the local median, or keep the original."
                           if eligible else "Review only. The original is kept; use a manual correction if needed.")})
    return suggestions


def check_approvals(approvals, suggestions):
    """Approved spike replacements must match a current eligible suggestion."""
    approvals = approvals or []
    if not isinstance(approvals, list) or len(approvals) > max(1, len(suggestions)):
        raise DataError("Invalid list of approved spike replacements.")
    available = {(s["sample"], s["field"]): s for s in suggestions}
    validated, seen = [], set()
    for approval in approvals:
        if not isinstance(approval, dict):
            raise DataError("Each approval must specify sample and field.")
        key = (approval.get("sample"), approval.get("field"))
        if key in seen:
            raise DataError("Each spike replacement can be approved once.")
        seen.add(key)
        suggestion = available.get(key)
        if not suggestion:
            raise DataError(f"No current spike suggestion for sample {key[0]} {key[1]}. Preview again.")
        if not suggestion["eligible"]:
            raise DataError(f"Sample {key[0]} {key[1]} is review-only ({suggestion['reason']}). "
                            "Use a manual correction with a reason instead.")
        if approval.get("value") not in (None, suggestion["suggested"]):
            raise DataError(f"The spike suggestion for sample {key[0]} {key[1]} changed since it was approved. Preview again.")
        validated.append({"sample": key[0], "field": key[1], "original": suggestion["original"],
                          "value": suggestion["suggested"], "reason": suggestion["reason"]})
    return validated


def _smooth(rows, order, width, frozen):
    """Centred moving average over a physical depth interval. Gaps and frozen cells are kept."""
    half = width / 2
    source = copy.deepcopy(rows)
    left = right = 0
    totals = {field: 0.0 for field in CURVES}
    counts = {field: 0 for field in CURVES}
    nonzero = {field: 0 for field in CURVES}
    negative = {field: 0 for field in CURVES}
    changed = set()
    for index in order:
        depth = source[index]["depth_m"]
        while right < len(order) and source[order[right]]["depth_m"] <= depth + half + 1e-9:
            for field in CURVES:
                value = source[order[right]][field]
                if value is not None:
                    totals[field] += value
                    counts[field] += 1
                    nonzero[field] += value != 0
                    negative[field] += value < 0
            right += 1
        while left < right and source[order[left]]["depth_m"] < depth - half - 1e-9:
            for field in CURVES:
                value = source[order[left]][field]
                if value is not None:
                    totals[field] -= value
                    counts[field] -= 1
                    nonzero[field] -= value != 0
                    negative[field] -= value < 0
            left += 1
        for field in CURVES:
            # Preserve gaps and approved manual edits.
            if source[index][field] is None or (index, field) in frozen:
                continue
            # Subtraction in a sliding sum can leave tiny negative residuals.
            # An all-zero or nonnegative window cannot have a negative mean.
            value = totals[field] / counts[field] if nonzero[field] else 0.0
            rows[index][field] = max(0.0, value) if not negative[field] else value
            if rows[index][field] != source[index][field]:
                changed.add((index, field))
    return changed



def _status(raw_value, issues, edited, approved, smoothed):
    """Current status of one curve cell: approved > corrected > invalid/missing/suspicious > ok."""
    if edited:
        return "approved"
    if approved or smoothed:
        return "corrected"
    codes = {i["code"] for i in issues}
    if codes & {"invalid_text", "non_finite_value", "invalid_counts"}:
        return "invalid"
    if raw_value is None:
        return "missing"
    if issues:
        return "suspicious"
    return "ok"


def process(dataset, options=None, edits=None, approvals=None):
    """Recompute processed rows from source. Returns (rows, options, edits[, extra]).

    The 3-tuple shape is kept for existing callers; extra details are stored on
    each row and returned by ``run``.
    """
    rows, options, edits, _ = run(dataset, options, edits, approvals)
    return rows, options, edits


def run(dataset, options=None, edits=None, approvals=None):
    options = check_options(options)
    edits = check_edits(dataset, edits)
    raw = dataset["raw"]
    rows = copy.deepcopy(raw)
    lookup = {r["sample"]: i for i, r in enumerate(rows)}
    edited = {(lookup[e["sample"]], e["field"]) for e in edits}
    for edit in edits:
        rows[lookup[edit["sample"]]][edit["field"]] = edit["value"]
    order = sorted(range(len(rows)), key=lambda i: (rows[i]["depth_m"], i))
    suggestions = spike_suggestions(rows, order, edited)
    approvals = check_approvals(approvals, suggestions)
    approved = {(lookup[a["sample"]], a["field"]) for a in approvals}
    for approval in approvals:
        rows[lookup[approval["sample"]]][approval["field"]] = approval["value"]
    smoothed = _smooth(rows, order, options["smooth_m"], edited) if options["smooth_m"] > 0 else set()
    report = validate(dataset, options)
    flags = flags_by_row(dataset, report["issues"])
    by_cell = {}
    for issue in report["issues"]:
        if issue["index"] is not None:
            by_cell.setdefault((issue["index"], issue["field"]), []).append(issue)
    acquisition_depths = original_depths(dataset)
    for index, row in enumerate(rows):
        row["raw_depth_m"] = raw[index]["depth_m"]
        row["original_depth_m"] = acquisition_depths[index]
        row["depth_m"] += options["depth_shift"]
        row["qc_flags"] = list(flags[index])
        if row["depth_m"] < 0:
            row["qc_flags"].append("Negative corrected depth")
        row["original_flags"] = list(flags[index])
        row["status"] = {field: _status(raw[index][field], by_cell.get((index, field), []),
                                        (index, field) in edited, (index, field) in approved,
                                        (index, field) in smoothed) for field in CURVES}
        row["manual"] = any((index, field) in edited for field in CURVES)
        row["manual_fields"] = [f for f in CURVES if (index, f) in edited]
        row["despiked"] = any((index, field) in approved for field in CURVES)
    changes = []
    for index, row in enumerate(rows):
        for field in CURVES:
            if row[field] != raw[index][field]:
                kind = ("manual" if (index, field) in edited else
                        "spike_approved" if (index, field) in approved else "smoothing")
                if kind == "spike_approved" and (index, field) in smoothed:
                    kind = "spike_approved+smoothing"
                changes.append({"sample": row["sample"], "depth_m": raw[index]["depth_m"], "field": field,
                                "original": raw[index][field], "value": row[field], "kind": kind})
    extra = {"issues": report["issues"], "checks": report["checks"], "suggestions": suggestions,
             "approvals": approvals, "changes": changes}
    return rows, options, edits, extra


def preview(dataset, options=None, edits=None):
    """Spike suggestions for the current edits; nothing is applied."""
    check_options(options)
    edits = check_edits(dataset, edits)
    rows = copy.deepcopy(dataset["raw"])
    lookup = {r["sample"]: i for i, r in enumerate(rows)}
    for edit in edits:
        rows[lookup[edit["sample"]]][edit["field"]] = edit["value"]
    order = sorted(range(len(rows)), key=lambda i: (rows[i]["depth_m"], i))
    return spike_suggestions(rows, order, {(lookup[e["sample"]], e["field"]) for e in edits})


def rehearse(dataset, options=None, edits=None, approvals=None):
    """What apply() would save for this draft, without saving it.

    An approval covers the value the operator saw. When another edit moves that
    local median, the approval is returned as stale and left out of the changes.
    """
    suggestions = preview(dataset, options, edits)
    if not isinstance(approvals or [], list):
        raise DataError("Invalid list of approved spike replacements.")
    current, stale = [], []
    for approval in approvals or []:
        try:
            check_approvals([approval], suggestions)
            current.append(approval)
        except DataError as error:
            stale.append({"sample": approval.get("sample"), "field": approval.get("field"), "reason": str(error)}
                         if isinstance(approval, dict) else {"sample": None, "field": None, "reason": str(error)})
    _, _, _, extra = run(dataset, options, edits, current)
    return {"suggestions": suggestions, "changes": extra["changes"], "stale": stale}


def apply(dataset, options=None, edits=None, approvals=None):
    rows, options, edits, extra = run(dataset, options, edits, approvals)
    dataset["processed"], dataset["options"], dataset["edits"] = rows, options, edits
    dataset["approvals"] = extra["approvals"]
    dataset["issues"], dataset["checks"] = extra["issues"], extra["checks"]
    dataset["changes"] = extra["changes"]
    dataset.setdefault("history", []).append({
        "at": datetime.now(timezone.utc).isoformat(), "options": options, "edits": edits,
        "approvals": extra["approvals"], "changes": len(extra["changes"]),
        "revision": len(dataset.get("history", [])) + 1})
    return dataset

