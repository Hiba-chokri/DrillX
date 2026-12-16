"""Load one acquisition from a set of files: one measurement file plus any spectrum CSVs."""
import re
from pathlib import Path

from drillx.errors import DataError
from drillx.readers.csv import parse_csv
from drillx.readers.spectra import attach_spectra
from drillx.readers.tfd import parse_tfd

SPECTRUM_HEADER = re.compile(r"^[^\r\n]*[,;\t](?:ch_0|bin_0)(?:[,;\t\r\n]|$)")


def is_spectrum(data):
    return bool(SPECTRUM_HEADER.match(data[:16384].decode("utf-8-sig", errors="replace")))


def set_gr_factor(dataset, factor):
    """Record an explicit run GR calibration (API per count/s). None leaves it unknown."""
    if factor is None:
        return dataset
    try:
        factor = float(factor)
    except (TypeError, ValueError) as error:
        raise DataError("GR calibration factor must be a number.", field="gr_factor") from error
    if not 0 < factor < 1e6:
        raise DataError("GR calibration factor must be positive.", field="gr_factor")
    calibration = dataset["metadata"].setdefault("calibration", {})
    if dataset["metadata"].get("format") == "TFD" and calibration.get("GR_factor") not in (None, factor):
        raise DataError("This TFD declares its own GR calibration; it cannot be overridden.", field="gr_factor")
    calibration["GR_factor"] = factor
    dataset["metadata"]["gr_factor_source"] = "header" if dataset["metadata"].get("format") == "TFD" else "user"
    return dataset


def parse_measurements(data, filename):
    suffix = Path(filename).suffix.lower()
    if suffix not in (".tfd", ".csv"):
        raise DataError("Choose a .tfd acquisition or a measurement .csv file.")
    dataset = parse_tfd(data, filename) if suffix == ".tfd" else parse_csv(data, filename)
    if suffix == ".tfd":
        dataset["metadata"]["gr_factor_source"] = "header"
    return dataset


def load_files(files, gr_factor=None):
    """files: iterable of (filename, bytes). Exactly one measurement file is required."""
    files = list(files)
    measurements = [f for f in files if Path(f[0]).suffix.lower() == ".tfd" or not is_spectrum(f[1])]
    if len(measurements) != 1:
        raise DataError("Choose exactly one measurement file per acquisition. Spectrum CSVs can be included.")
    dataset = parse_measurements(measurements[0][1], measurements[0][0])
    set_gr_factor(dataset, gr_factor)
    for name, data in files:
        if (name, data) is not measurements[0] and is_spectrum(data):
            attach_spectra(dataset, data, name)
    return dataset
