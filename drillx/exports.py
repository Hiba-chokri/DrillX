"""Export builders: measurement and spectrum CSV, XYZ, processing history and ZIP bundle."""
import csv
import io
import json
import zipfile

from drillx.corrections import finite
from drillx.errors import DataError
from drillx.readers.common import CURVES

# Existing columns keep their order; new columns are appended at the end.
# depth_m is the corrected depth. original_depth_m is the acquisition depth that
# spectrum CSVs use, so a reimport joins on the same depth reference.
TABLE_COLUMNS = ["sample", "depth_m", "raw_depth_m", "timestamp", *CURVES,
                 "K_pct_err", "U_ppm_err", "Th_ppm_err", "counts", "live_s", "dead_s",
                 "chi2", "speed_m_min", "voltage_V", "current_mA", "qc_flags", "manual", "despiked",
                 "original_depth_m", "original_flags", "manual_fields", *[f"{c}_status" for c in CURVES],
                 "data_origin"]
LIST_COLUMNS = ("qc_flags", "original_flags", "manual_fields")


def _cell(row, column):
    if column in LIST_COLUMNS:
        return "; ".join(row.get(column) or [])
    if column.endswith("_status"):
        return (row.get("status") or {}).get(column[:-len("_status")], "")
    if column == "original_depth_m":
        return row.get("original_depth_m", row.get("raw_depth_m", ""))
    value = row.get(column, "")
    return "" if value is None else value


def table_csv(rows, data_origin=None):
    """Measurement CSV. A row's own origin wins; otherwise the dataset's declared origin."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(TABLE_COLUMNS)
    for row in rows:
        values = [_cell(row, c) for c in TABLE_COLUMNS]
        values[-1] = row.get("data_origin") or data_origin or "unknown"
        writer.writerow(values)
    return stream.getvalue().encode("utf-8")


def _rows_csv(columns, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if row.get(c) is None else row.get(c) for c in columns])
    return stream.getvalue().encode("utf-8")


def changes_csv(dataset):
    """Every value that differs from the source, with its origin."""
    return _rows_csv(["sample", "depth_m", "field", "original", "value", "kind"], dataset.get("changes") or [])


def issues_csv(dataset):
    columns = ["code", "severity", "sample", "depth_m", "field", "original", "explanation", "action", "row"]
    return _rows_csv(columns, dataset.get("issues") or [])


def spectrum_csv(dataset, kind):
    spectra = dataset[kind]
    bins = next((len(row) for row in spectra if row is not None), 0)
    if not bins:
        raise DataError("No spectrum is attached for this format.")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    prefix = "ch" if kind == "spectra" else "bin"
    writer.writerow(["sample", "depth_m", "corrected_depth_m", *[f"{prefix}_{i}" for i in range(bins)]])
    for raw, processed, values in zip(dataset["raw"], dataset["processed"], spectra):
        writer.writerow([raw["sample"], raw["depth_m"], processed["depth_m"], *(values if values is not None else [""] * bins)])
    return stream.getvalue().encode("utf-8")


def xyz_bytes(dataset, query):
    coordinates = [finite(query.get(key, [None])[0], label, -1e10, 1e10)
                   for key, label in (("x", "Collar X"), ("y", "Collar Y"), ("z", "Collar elevation"))]
    x, y, elevation = coordinates
    lines = ["# DrillX vertical-hole XYZ; confirm layout with the receiving application.",
             "# X Y Z GR_API K_pct U_ppm Th_ppm; Z = collar elevation - corrected depth; missing = -999.25"]
    for row in dataset["processed"]:
        values = [x, y, elevation - row["depth_m"], *[row[c] if row[c] is not None else -999.25 for c in CURVES]]
        lines.append(" ".join(f"{v:.8f}" for v in values))
    return ("\n".join(lines) + "\n").encode("utf-8")


def audit(dataset):
    """Processing history. Keys added after the first release are included when present."""
    record = {k: dataset[k] for k in ("metadata", "options", "edits", "history")}
    for key in ("approvals", "changes", "issues", "checks"):
        if key in dataset:
            record[key] = dataset[key]
    return record


def bundle(dataset, source_folder):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("corrected_measurements.csv", table_csv(dataset["processed"], dataset["metadata"].get("data_origin")))
        archive.writestr("original_measurements.csv", table_csv(dataset["raw"], dataset["metadata"].get("data_origin")))
        archive.writestr("processing_history.json", json.dumps(audit(dataset), indent=2))
        archive.writestr("changes.csv", changes_csv(dataset))
        archive.writestr("validation_issues.csv", issues_csv(dataset))
        for kind, filename in (("spectra", "raw_spectra.csv"), ("stabilized", "stabilized_spectra.csv")):
            if any(row is not None for row in dataset[kind]):
                archive.writestr(filename, spectrum_csv(dataset, kind))
        for file in sorted(source_folder.iterdir()):
            if file.name.startswith(("original.", "attachment_")):
                archive.write(file, "source/" + file.name)
        archive.writestr("README.txt", "DrillX spectral gamma first track\n"
            "Corrected curves are derived from original readings. Spectrum values are unchanged.\n"
            "Measurement uncertainty columns describe original acquisition uncertainties, not processed uncertainty.\n"
            "GR and speed from TFD are prototype interpretations; validate with the acquisition software.\n"
            "XYZ coordinates use the user's coordinate reference system and vertical-hole assumption.\n"
            "This bundle contains measurements, spectra, processing history and original input files.\n")
    return stream.getvalue()

