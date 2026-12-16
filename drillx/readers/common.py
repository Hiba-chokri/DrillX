"""Parsing helpers shared by the TFD and CSV readers."""
import csv
import io
import math
import re
from pathlib import Path

from drillx.config import MISSING_SENTINELS
from drillx.errors import DataError

FACTORS = {"K_pct": 0.003165, "U_ppm": 0.081, "Th_ppm": 0.2457}
CURVES = ("GR_API", "K_pct", "U_ppm", "Th_ppm")
# Every measurement row has these keys, whichever reader produced it.
MEASUREMENT_FIELDS = (*CURVES, "K_pct_err", "U_ppm_err", "Th_ppm_err", "chi2", "speed_m_min",
                      "voltage_V", "current_mA", "live_s", "dead_s", "counts")
MAX_ROWS = 20000


def classify(token):
    """Return (value, kind). kind: number, absent, blank, sentinel, text or non_finite."""
    if token is None:
        return None, "absent"
    text = str(token).strip()
    if not text:
        return None, "blank"
    try:
        value = float(text)
    except ValueError:
        return None, "text"
    if not math.isfinite(value):
        return None, "non_finite"
    if value in MISSING_SENTINELS:
        return None, "sentinel"
    return value, "number"


def number(value):
    """A finite reading, or None for blanks, text, non-finite values and sentinels."""
    return classify(value)[0]


ORIGIN_COLUMNS = ("data_origin", "origin", "provenance")
ORIGIN_LABELS = {"synthetic": "synthetic", "simulated": "synthetic", "generated": "synthetic",
                 "field": "field", "measured": "field", "acquired": "field", "demo": "demo", "test": "test"}


def normalise_origin(token):
    text = str(token or "").strip().lower()
    return ORIGIN_LABELS.get(text, text) if text else "unknown"


def summarise_origin(labels, declared_by):
    """Dataset-level provenance: one declared label, 'mixed' or 'unknown'. Never assumed."""
    found = set(labels)
    if not declared_by:
        return "unknown", "not declared in the file"
    if len(found) == 1:
        return found.pop(), declared_by
    return "mixed", declared_by


def build_row(sample, depth, timestamp, values):
    """One measurement row with the same keys for TFD and CSV input."""
    row = {"sample": sample, "depth_m": depth, "timestamp": timestamp}
    row.update({field: values.get(field) for field in MEASUREMENT_FIELDS})
    return row


def metadata(filename, rows, kind, warnings):
    stem = Path(filename).stem
    hole = re.split(r"[_\-]", stem)[0]
    return {"filename": Path(filename).name, "hole_id": hole,
            "run_id": "UP" if "UP" in stem.upper() or stem.startswith("S5") else "RUN",
            "format": kind, "tool": "GO4 / SGR40" if kind == "TFD" else "Imported measurements",
            "warnings": warnings, "sample_count": len(rows)}


def csv_reader(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise DataError("CSV files must be encoded as UTF-8.") from error
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise DataError("The CSV is empty. Include a header row and measurements.")
    return reader
