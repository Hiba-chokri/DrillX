"""Testing mode: inject labelled errors into copies of acquisition CSVs, then score detection.

Errors are introduced in the CSV text before parsing, so malformed input is
tested through the real readers. The measurement file is first parsed with the
same reader used for uploads. Its column aliases, delimiter and sample mapping
decide which original column a canonical field lives in. The answer key stays
in this module's result and is never passed to the reader or the detector.
All output is synthetic.
"""
import csv
import io
import math
import random

from drillx.errors import DataError
from drillx.ingest import is_spectrum, load_files
from drillx.readers.common import CURVES, csv_reader
from drillx.readers.csv import parse_csv

# Error type -> (description, issue codes that count as detection)
ERROR_TYPES = {
    "missing_cell": ("Blank a curve reading", ["missing_value"]),
    "text_value": ("Replace a curve reading with text", ["invalid_text"]),
    "negative_value": ("Make a concentration negative", ["negative_value"]),
    "spike": ("Multiply GR (API) by 4 with counts unchanged", ["gr_mismatch"]),
    "invalid_counts": ("Make detector counts fractional", ["invalid_counts"]),
    "time_reversal": ("Move a timestamp backwards", ["time_not_increasing"]),
    "depth_repeat": ("Repeat the previous depth", ["repeated_depth"]),
    "frozen_signal": ("Freeze one curve for several readings", ["flat_run"]),
    "spectrum_mismatch": ("Add one count to a raw channel", ["spectrum_count_mismatch"]),
    "missing_column": ("Remove a whole curve column", ["absent_column"]),
    "duplicate_id": ("Reuse the previous sample ID", []),  # the file must be rejected
}
FROZEN_LENGTH = 9
MAX_RATE = 0.5
CONCENTRATIONS = ("K_pct", "U_ppm", "Th_ppm")


class _Table:
    """A CSV copy addressed by canonical field, using the upload reader's interpretation."""

    def __init__(self, name, data):
        self.name = name
        reader = csv_reader(data)
        self.dialect = reader.dialect
        self.header = list(reader.fieldnames)
        self.rows = [[entry.get(h) or "" for h in self.header] for entry in reader]
        self.index = {h: i for i, h in enumerate(self.header)}

    def write(self):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, delimiter=self.dialect.delimiter, lineterminator="\n")
        writer.writerow(self.header)
        writer.writerows(self.rows)
        return stream.getvalue().encode("utf-8")

    def get(self, row, column):
        return self.rows[row][self.index[column]]

    def set(self, row, column, value):
        self.rows[row][self.index[column]] = value


def _check(kinds, rate, seed):
    if (not kinds or not isinstance(kinds, list)
            or any(not isinstance(k, str) or k not in ERROR_TYPES for k in kinds)):
        raise DataError(f"Choose error types from: {', '.join(ERROR_TYPES)}.")
    try:
        rate = float(rate)
    except (TypeError, ValueError) as error:
        raise DataError("Corruption rate must be a number.") from error
    if not math.isfinite(rate) or not 0 < rate <= MAX_RATE:
        raise DataError(f"Corruption rate must be above 0 and at most {MAX_RATE}.")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise DataError("Random seed must be a whole number.")
    # A repeated type is requested once, so requested/injected counts match the answer key.
    return rate, list(dict.fromkeys(kinds))


def _pick(rng, candidates, count, used, margin):
    """Rows at least ``margin`` away from rows already used, so events stay independent."""
    chosen = []
    pool = list(candidates)
    rng.shuffle(pool)
    for index in pool:
        if len(chosen) >= count:
            break
        if all(abs(index - other) > margin for other in used):
            chosen.append(index)
            used.add(index)
    return sorted(chosen)


class _Context:
    """Parsed view of the measurement copy plus its spectra, used to choose eligible rows."""

    def __init__(self, files, gr_factor):
        measurement = [(n, d) for n, d in files if not is_spectrum(d)]
        if len(measurement) != 1 or not measurement[0][0].lower().endswith(".csv"):
            raise DataError("Testing mode needs exactly one measurement CSV. For a TFD, export the CSVs first.")
        self.name, data = measurement[0]
        self.table = _Table(self.name, data)
        self.parsed = parse_csv(data, self.name)  # same aliases, delimiter and ID mapping as uploads
        # Canonical field -> original header, for columns still available to cell-level errors.
        self.columns = dict(self.parsed["input"]["columns"])
        self.removed_fields = set()
        self.raw = self.parsed["raw"]
        self.source_ids = self.parsed["input"]["source_ids"]
        self.id_column = "sample" if "sample" in self.table.index else ("frame_id" if self.source_ids else None)
        self.time_column = self.parsed["input"]["timestamp_column"]
        self.spectra = {n: _Table(n, d) for n, d in files if n != self.name and is_spectrum(d)}
        self.gr_factor = gr_factor
        bad = {(c["index"], c["field"]) for c in self.parsed["input"]["cells"]}
        last = len(self.raw) - 2
        # Rows with no reader problems; the first and last two are kept clean as anchors.
        self.clean = [i for i in range(2, last) if not any(k[0] == i for k in bad)]

    def exclude(self, field):
        """A column deleted by missing_column is never a candidate for any other error."""
        self.columns.pop(field, None)
        self.removed_fields.add(field)

    def present(self, field, index):
        return self.raw[index].get(field) is not None

    def eligible(self, kind):
        """(row indexes, reason when none). Reasons say exactly what could not be tested."""
        curves = [c for c in CURVES if c in self.columns]
        if kind in ("missing_cell", "text_value"):
            if not curves:
                return [], "The file has no curve columns."
            return [i for i in self.clean if any(self.present(c, i) for c in curves)], "No rows with a readable curve."
        if kind == "negative_value":
            fields = [c for c in CONCENTRATIONS if c in self.columns]
            if not fields:
                gone = sorted(self.removed_fields & set(CONCENTRATIONS))
                return [], ("No K, U or Th column." if not gone else
                            f"No K, U or Th column remains: {', '.join(gone)} is removed by the missing_column test.")
            return [i for i in self.clean if any((self.raw[i][f] or 0) > 0 for f in fields)], \
                "No positive K, U or Th readings to make negative."
        if kind == "spike":
            if "GR_API" not in self.columns:
                return [], "No GR (API) column. Counts per second are not API and are not used."
            if not self.gr_factor:
                return [], ("No GR calibration factor for this run, so a GR/count mismatch cannot be "
                            "detected. Supply the logger's factor to test spikes.")
            if not {"counts", "live_s"} <= set(self.columns):
                return [], "No counts or live time columns to compare GR against."
            rows = [i for i in self.clean if self.raw[i]["GR_API"] and self.raw[i]["counts"] is not None
                    and (self.raw[i]["live_s"] or 0) > 0]
            return rows, "No rows with GR, counts and positive live time."
        if kind == "invalid_counts":
            if "counts" not in self.columns:
                return [], "No detector counts column."
            return [i for i in self.clean if self.raw[i]["counts"] is not None], "No rows with detector counts."
        if kind == "time_reversal":
            if not self.time_column:
                return [], "No timestamp column, so time order cannot be tested."
            return [i for i in self.clean if self.raw[i]["timestamp"] and self.raw[i - 2]["timestamp"]], \
                "No rows with readable timestamps."
        if kind == "depth_repeat":
            return list(self.clean), "Too few rows."
        if kind == "frozen_signal":
            fields = [c for c in CONCENTRATIONS if c in self.columns] or curves
            if not fields:
                return [], "The file has no curve columns."
            rows = [i for i in self.clean if i + FROZEN_LENGTH < len(self.raw) - 1
                    and any(self.raw[i][f] for f in fields)]
            return rows, f"Fewer than {FROZEN_LENGTH + 3} usable rows."
        if kind == "spectrum_mismatch":
            raw = self.raw_spectrum()
            if raw is None:
                return [], "No raw spectrum CSV is attached to this dataset."
            ids = {raw.get(r, "sample") for r in range(len(raw.rows)) if raw.get(r, "ch_0").strip()}
            return [i for i in self.clean if str(self.raw[i]["sample"]) in ids and self.raw[i]["counts"] is not None], \
                "No rows with both a raw spectrum and counts."
        if kind == "duplicate_id":
            if not self.id_column:
                return [], "The file has no sample or frame_id column to duplicate."
            return list(self.clean), "Too few rows."
        return [], "Unsupported error type."

    def raw_spectrum(self):
        return next((t for t in self.spectra.values() if "ch_0" in t.index), None)


def _apply(kind, rng, ctx, index, record, used):
    """Change one copied row. Canonical fields map back to the file's own column names."""
    table, columns, raw = ctx.table, ctx.columns, ctx.raw
    if kind in ("missing_cell", "text_value", "negative_value"):
        pool = CONCENTRATIONS if kind == "negative_value" else CURVES
        fields = [f for f in pool if f in columns and raw[index][f] is not None
                  and (kind != "negative_value" or raw[index][f] > 0)]
        field = rng.choice(fields)
        column = columns[field]
        original = table.get(index, column)
        value = {"missing_cell": "", "text_value": "n/a", "negative_value": f"{-abs(raw[index][field]) - 0.5:.6f}"}[kind]
        table.set(index, column, value)
        return record(kind, index, field, column, original, value)
    if kind == "spike":
        column = columns["GR_API"]
        original = table.get(index, column)
        value = f"{raw[index]['GR_API'] * 4:.8f}"
        table.set(index, column, value)
        return record(kind, index, "GR_API", column, original, value)
    if kind == "invalid_counts":
        column = columns["counts"]
        original = table.get(index, column)
        table.set(index, column, f"{raw[index]['counts'] + 0.5}")
        return record(kind, index, "counts", column, original, table.get(index, column))
    if kind == "time_reversal":
        column = ctx.time_column
        original = table.get(index, column)
        table.set(index, column, table.get(index - 2, column))
        return record(kind, index, "timestamp", column, original, table.get(index, column))
    if kind == "depth_repeat":
        original = table.get(index, "depth_m")
        table.set(index, "depth_m", table.get(index - 1, "depth_m"))
        sample = str(raw[index]["sample"])
        for spectrum in ctx.spectra.values():  # keep the spectrum join consistent
            for r in range(len(spectrum.rows)):
                if spectrum.get(r, "sample") == sample:
                    spectrum.set(r, "depth_m", table.get(index, "depth_m"))
        return record(kind, index, "depth_m", "depth_m", original, table.get(index, "depth_m"))
    if kind == "frozen_signal":
        fields = [f for f in CONCENTRATIONS if f in columns and raw[index][f]] or \
                 [f for f in CURVES if f in columns and raw[index][f]]
        field = rng.choice(fields)
        column = columns[field]
        value = table.get(index, column)
        for offset in range(1, FROZEN_LENGTH):
            table.set(index + offset, column, value)
            used.add(index + offset)
        return record(kind, index, field, column, None, value)
    if kind == "spectrum_mismatch":
        spectrum = ctx.raw_spectrum()
        sample = str(raw[index]["sample"])
        r = next(r for r in range(len(spectrum.rows)) if spectrum.get(r, "sample") == sample)
        channel = f"ch_{rng.randrange(len([h for h in spectrum.header if h.startswith('ch_')]))}"
        original = spectrum.get(r, channel)
        spectrum.set(r, channel, str(int(float(original)) + 1))
        return record(kind, index, "raw_spectrum", channel, original, spectrum.get(r, channel))
    if kind == "duplicate_id":
        column = ctx.id_column
        original = table.get(index, column)
        table.set(index, column, table.get(index - 1, column))
        return record(kind, index, "sample", column, original, table.get(index, column))
    raise DataError(f"Unsupported error type {kind}.")


def inject(files, kinds, rate=0.02, seed=0, gr_factor=None):
    """Return corrupted copies, a separate answer key and requested/actual counts per type.

    Inputs are not modified. Types that cannot be tested on this file are
    reported with a reason instead of silently producing zero events.
    """
    rate, kinds = _check(kinds, rate, seed)
    rng = random.Random(seed)
    ctx = _Context(files, gr_factor)
    count = max(1, round(rate * len(ctx.raw)))
    used, key, removed, by_type = set(), [], set(), {}

    def record(kind, index, field, column, original, value):
        row = ctx.raw[index]
        key.append({"id": len(key) + 1, "type": kind, "sample": row["sample"], "row": index + 2,
                    "source_id": ctx.source_ids[index] if ctx.source_ids else row["sample"],
                    "field": field, "column": column, "original": original, "injected": value,
                    "codes": ERROR_TYPES[kind][1]})

    # Phase 1: choose the column to delete before any cell-level error, and take it out of
    # every other type's candidates, so no injected cell can disappear with its column.
    if "missing_column" in kinds:
        by_type["missing_column"] = _remove_column(rng, ctx, key, removed)
    # Phase 2: cell-level errors in a fixed type order, so the request order of the
    # types does not change which cells a given seed corrupts.
    for kind in (k for k in ERROR_TYPES if k in kinds and k != "missing_column"):
        pool, reason = ctx.eligible(kind)
        margin = FROZEN_LENGTH + 1 if kind == "frozen_signal" else 2
        chosen = _pick(rng, pool, count, used, margin) if pool else []
        for index in chosen:
            _apply(kind, rng, ctx, index, record, used)
        status = "injected" if len(chosen) == count else "partial" if chosen else "untestable"
        if chosen and len(chosen) < count:
            reason = f"Only {len(chosen)} independent eligible rows were available."
        by_type[kind] = {"requested": count, "injected": len(chosen), "status": status,
                         "reason": "" if status == "injected" else reason}
    table = ctx.table
    if removed:
        keep = [i for i, name in enumerate(table.header) if name not in removed]
        table.header = [table.header[i] for i in keep]
        table.rows = [[r[i] for i in keep] for r in table.rows]
        table.index = {h: i for i, h in enumerate(table.header)}
    output = [(ctx.name, table.write())] + [(name, t.write()) for name, t in ctx.spectra.items()]
    # Phase 3: check every recorded injection against the files actually produced.
    # Only events present in the final input are scored; others are reported separately.
    key, unassessable = _verify(key, output, ctx)
    for event in unassessable:
        entry = by_type[event["type"]]
        entry["injected"] -= 1
        entry["unassessable"] = entry.get("unassessable", 0) + 1
        entry["status"] = "partial" if entry["injected"] else "untestable"
        entry["reason"] = event["reason"]
    for number, event in enumerate(key, start=1):
        event["id"] = number
    return {"files": output, "answer_key": key, "unassessable": unassessable, "seed": seed, "rate": rate,
            "kinds": list(kinds), "by_type": by_type}


def _verify(key, output, ctx):
    """Split events into those present in the produced files and those that are not."""
    final = {name: _Table(name, data) for name, data in output}
    table = final[ctx.name]
    present, absent = [], []
    for event in key:
        reason = _absent_reason(event, table, final, ctx)
        if reason:
            absent.append({**event, "reason": reason})
        else:
            present.append(event)
    return present, absent


def _absent_reason(event, table, final, ctx):
    kind, column = event["type"], event["column"]
    if kind == "missing_column":
        return "" if column not in table.index else f"Column {column} is still in the corrupted file."
    if kind == "spectrum_mismatch":
        spectrum = next((t for t in final.values() if t.name != ctx.name and column in t.index), None)
        rows = [r for r in range(len(spectrum.rows)) if spectrum.get(r, "sample") == str(event["sample"])] if spectrum else []
        if rows and spectrum.get(rows[0], column) == event["injected"]:
            return ""
        return f"The changed spectrum channel {column} is not in the corrupted spectrum file."
    if column not in table.index:
        return f"Column {column} was removed from the corrupted file, so this change cannot be detected."
    index = event["row"] - 2
    cells = range(index, index + FROZEN_LENGTH) if kind == "frozen_signal" else (index,)
    if all(table.get(i, column) == event["injected"] for i in cells):
        return ""
    return f"The injected value for sample {event['sample']} ({column}) is not in the corrupted file."


def _remove_column(rng, ctx, key, removed):
    curves = [c for c in CURVES if c in ctx.columns]
    if len(curves) < 2:
        return {"requested": 1, "injected": 0, "status": "untestable",
                "reason": "Removing the only curve column would make the file unreadable."}
    field = rng.choice([c for c in CONCENTRATIONS if c in ctx.columns] or curves)
    column = ctx.columns[field]
    removed.add(column)
    ctx.exclude(field)
    key.append({"id": len(key) + 1, "type": "missing_column", "sample": None, "row": None, "source_id": None,
                "field": field, "column": column, "original": None, "injected": None,
                "codes": ERROR_TYPES["missing_column"][1]})
    return {"requested": 1, "injected": 1, "status": "injected", "reason": ""}


def _matches(event, issue):
    if issue["code"] not in event["codes"]:
        return False
    if event["sample"] is None:
        return issue["field"] == event["field"]
    if event.get("type") == "frozen_signal":
        return issue["field"] == event["field"] and abs(issue["sample"] - event["sample"]) < FROZEN_LENGTH
    return issue["sample"] == event["sample"]


def _key(issue):
    return issue["sample"], issue["field"], issue["code"]


def score(answer_key, baseline, found):
    """Each injected event counts once. Baseline warnings are excluded from scoring.

    "additional" lists new warnings not linked to an injected event. They are
    not proven false positives: the source data may contain real anomalies.
    With no injected events the scores are None (nothing was measured).
    """
    baseline_keys = {_key(i) for i in baseline}
    new, seen = [], set()
    for issue in found:
        if _key(issue) not in baseline_keys and _key(issue) not in seen:
            seen.add(_key(issue))
            new.append(issue)
    caught, missed, linked, matched = [], [], set(), []
    for event in answer_key:
        hits = [i for i, issue in enumerate(new) if _matches(event, issue)]
        (caught if hits else missed).append(event)
        linked.update(hits)
        matched.extend(new[i] for i in hits)
    additional = [issue for i, issue in enumerate(new) if i not in linked]
    if not answer_key:
        return {"caught": [], "missed": [], "additional": additional, "matched_issues": [],
                "precision": None, "recall": None, "f1": None}
    flagged_events = len(caught) + len(additional)
    precision = len(caught) / flagged_events if flagged_events else 0.0
    recall = len(caught) / len(answer_key)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"caught": caught, "missed": missed, "additional": additional, "matched_issues": matched,
            "precision": precision, "recall": recall, "f1": f1}


def _type_summary(by_type, key, report):
    for kind, entry in by_type.items():
        events = [e for e in key if e["type"] == kind]
        if report["rejected"] and ERROR_TYPES[kind][1]:
            entry.update(status="not_assessed" if events else entry["status"], caught=None,
                         reason=entry["reason"] or "The file was rejected, so row-level events were not assessed.")
        elif ERROR_TYPES[kind][1]:
            entry["caught"] = sum(1 for e in report["caught"] if e["type"] == kind) if events else None
    return by_type


def run_trial(files, kinds, rate=0.02, seed=0, gr_factor=None):
    """Baseline validation, seeded corruption, validation again, and a score report."""
    from drillx import quality_control
    baseline = quality_control.validate(load_files(files, gr_factor=gr_factor))["issues"]
    corrupted = inject(files, kinds, rate, seed, gr_factor=gr_factor)
    events = [e for e in corrupted["answer_key"] if e["codes"]]
    rejections = [e for e in corrupted["answer_key"] if not e["codes"]]
    try:
        dataset = load_files(corrupted["files"], gr_factor=gr_factor)
    except DataError as error:
        report = {"rejected": True, "rejection": {"message": str(error), **error.details()},
                  "expected_rejection": bool(rejections), "caught": [], "missed": [], "not_assessed": events,
                  "additional": [], "matched_issues": [], "precision": None, "recall": None, "f1": None}
    else:
        found = quality_control.validate(dataset)["issues"]
        report = {"rejected": False, "expected_rejection": bool(rejections), "not_assessed": [],
                  **score(events, baseline, found)}
        if rejections:
            report["missed_rejections"] = rejections
    report["assessable"] = not report["rejected"] and bool(events)
    report["baseline_warnings"] = len(baseline)
    report["requested_events"] = sum(e["requested"] for e in corrupted["by_type"].values())
    report["injected_events"] = len(corrupted["answer_key"])
    # Recorded changes missing from the final input; never counted in precision, recall or F1.
    report["unassessable"] = corrupted["unassessable"]
    report["by_type"] = _type_summary(corrupted["by_type"], corrupted["answer_key"], report)
    report["calibration"] = ({"gr_factor": gr_factor, "source": "supplied"} if gr_factor
                             else {"gr_factor": None, "source": "unknown"})
    if not corrupted["answer_key"]:
        report["message"] = "No errors could be injected. Nothing was scored. See the reasons per type."
    elif report["rejected"]:
        report["message"] = ("The file was rejected as expected (duplicate ID); row-level events were not assessed."
                             if rejections else "The corrupted file was rejected unexpectedly.")
    return {"synthetic": True, "seed": seed, "rate": corrupted["rate"], "kinds": corrupted["kinds"],
            "answer_key": corrupted["answer_key"], "report": report, "files": corrupted["files"]}
