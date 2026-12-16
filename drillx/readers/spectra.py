"""Attach raw (ch_*) or stabilized (bin_*) spectrum CSVs to a measurement dataset.

Rows join by sample ID and depth. Both sides use the same depth reference: a
spectrum CSV's depth_m is the acquisition depth, so it is compared with the
measurement's original depth, even when the measurements were exported after
a depth shift.
"""
from pathlib import Path

from drillx.config import SPECTRUM_DEPTH_TOLERANCE_M
from drillx.errors import DataError
from drillx.readers.common import MAX_ROWS, classify, csv_reader

KINDS = {"ch_": ("spectra", "raw_spectrum"), "bin_": ("stabilized", "stabilized_spectrum")}


def original_depths(dataset):
    """Acquisition depth of every measurement (the spectrum join reference)."""
    stored = (dataset.get("input") or {}).get("original_depths")
    return stored if stored else [row["depth_m"] for row in dataset["raw"]]


def attach_spectra(dataset, data, filename):
    reader = csv_reader(data)
    fields = reader.fieldnames
    prefix = "ch_" if "ch_0" in fields else "bin_" if "bin_0" in fields else None
    if not prefix or not {"sample", "depth_m"}.issubset(fields):
        raise DataError("Spectrum CSV needs sample, depth_m and consecutive ch_0… or bin_0… columns.",
                        stage="spectrum")
    target, stage = KINDS[prefix]
    columns = [name for name in fields if name.startswith(prefix)]
    if columns != [f"{prefix}{i}" for i in range(len(columns))] or not 1 <= len(columns) <= 4096:
        raise DataError("Spectrum columns must be consecutively numbered and limited to 4,096 bins.", stage=stage)
    lookup = {r["sample"]: i for i, r in enumerate(dataset["raw"])}
    reference = original_depths(dataset)
    existing = dataset.get(target) or [None] * len(lookup)
    width = next((len(row) for row in existing if row is not None), None)
    if width is not None and width != len(columns):
        raise DataError(f"This {stage.replace('_', ' ')} has {len(columns)} channels but the dataset's "
                        f"spectra have {width}. Use files from the same acquisition.", stage=stage)
    # Validate the entire file into a staging map first. Stored spectra are
    # only touched after every row has passed, so a failed upload changes nothing.
    staged, seen = {}, set()
    for index, entry in enumerate(reader):
        line = index + 2
        if index >= MAX_ROWS:
            raise DataError("Too many spectrum rows.", stage=stage)
        try:
            sample = int(entry["sample"])
        except (ValueError, TypeError) as error:
            raise DataError(f"Row {line}: spectrum sample IDs must be integers.", row=line, field="sample",
                            stage=stage) from error
        if sample not in lookup or sample in seen:
            raise DataError(f"Row {line}: spectrum sample {sample} is duplicated or does not match the measurements.",
                            row=line, field="sample", stage=stage)
        seen.add(sample)
        row_index = lookup[sample]
        depth, kind = classify(entry["depth_m"])
        if kind != "number" or abs(depth - reference[row_index]) > SPECTRUM_DEPTH_TOLERANCE_M:
            raise DataError(f"Row {line}: depth_m mismatch for spectrum sample {sample} "
                            f"({entry['depth_m']} vs original depth {reference[row_index]}); "
                            "use files from the same run.", row=line, field="depth_m", stage=stage)
        # Our exports retain a blank row for a measurement without a spectrum.
        # A blank row never erases a spectrum that is already stored.
        if all(not str(entry.get(c) or "").strip() for c in columns):
            continue
        values = []
        for column in columns:
            value, kind = classify(entry[column])
            if kind != "number" or value < 0:
                raise DataError(f"Row {line}: invalid spectrum value {entry[column]!r} in {column} "
                                f"for sample {sample}.", row=line, field=column, stage=stage)
            if prefix == "ch_" and value != int(value):
                raise DataError(f"Row {line}: raw channel {column} must be a whole count, "
                                f"not {entry[column]!r}, for sample {sample}.", row=line, field=column, stage=stage)
            values.append(int(value) if prefix == "ch_" else value)
        current = existing[row_index]
        if current is not None and not _same(current, values, prefix):
            raise DataError(f"Row {line}: sample {sample} already has a different {stage.replace('_', ' ')}. "
                            "Nothing was changed. Reset the dataset or upload the matching file.",
                            row=line, field="sample", stage=stage)
        staged[row_index] = values
    if not staged:
        raise DataError("The spectrum CSV contains no available spectra.", stage=stage)
    merged = list(existing)
    for row_index, values in staged.items():
        merged[row_index] = values
    dataset[target] = merged
    dataset["metadata"].setdefault("attachments", []).append(Path(filename).name)
    return len(staged)


def _same(stored, incoming, prefix):
    """Raw channels must match exactly. Stabilized bins may differ by text rounding only."""
    if len(stored) != len(incoming):
        return False
    if prefix == "ch_":
        return list(stored) == list(incoming)
    return all(abs(a - b) <= 1e-6 * max(1.0, abs(a)) for a, b in zip(stored, incoming))
