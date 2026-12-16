"""Reader for the observed GO4 / SGR40 TFD layout.

TFD is proprietary. This reader deliberately accepts only the observed record
layouts; named objects, bounds, and calibration are checked before decoding.
"""
import math
import re
import struct
from datetime import datetime

from drillx.errors import DataError
from drillx.readers.common import FACTORS, MAX_ROWS, metadata, number


def _calibration(header, channel, default=None):
    match = re.search(r"\[Ch\d+\]\s*Name\s*=\s*" + re.escape(channel)
                      + r"\s*\n(.*?)(?=\n\[|\Z)", header, re.S)
    if match:
        cal = re.search(r"^CalA\s*=\s*([^\r\n]+)", match[1], re.M)
        if cal and number(cal[1]) is not None:
            return float(cal[1])
    if default is not None:
        return default
    raise DataError(f"Missing calibration for {channel} in the TFD header.")


def _scalar(record, producer, name, unit):
    marker = (producer.encode() + b"\0" * 4 + struct.pack("<I", len(name))
              + name.encode() + struct.pack("<I", len(unit)) + unit.encode() + b"\0" * 4)
    pos = record.find(marker)
    if pos < 0 or pos + len(marker) + 8 > len(record):
        return None
    return number(struct.unpack_from("<d", record, pos + len(marker))[0])


def parse_tfd(data, filename):
    if len(data) < 100 or data[:100] == b"\xff" * 100:
        raise DataError("This file is empty or contains only unused filler.")
    rows, spectra, stabilized = [], [], []
    position, header, factors, gr_factor = 0, "", {}, None
    energy_step, energy_start = None, None
    while position + 16 <= len(data):
        if data[position:position + 16] == b"\xff" * 16:
            break
        size, previous, following, record_type = struct.unpack_from("<4I", data, position)
        if size < 16 or size > len(data) - position or following != position + size:
            raise DataError(f"Unsupported or truncated TFD record at byte {position}.")
        record = data[position:following]
        if record_type != 12:
            header += record.decode("latin1", errors="replace").replace("\r", "")
        else:
            if size not in (2165, 4378) or b"StabSpectrum" not in record:
                raise DataError("This TFD uses a different tool layout. Please export a measurement CSV.")
            if not factors:
                factors = {key: _calibration(header, name)
                           for key, name in zip(FACTORS, ("K", "U", "Th"))}
                gr_factor = _calibration(header, "GR")
            try:
                year, month, _, day, hour, minute, second, ms = struct.unpack_from("<8H", record, 42)
                if ms > 999:
                    raise ValueError("invalid milliseconds")
                timestamp = datetime(year, month, day, hour, minute, second, ms * 1000).isoformat()
            except (ValueError, struct.error) as error:
                raise DataError("Invalid timestamp in a measurement record.") from error
            depth = number(struct.unpack_from("<d", record, 26)[0])
            if depth is None or abs(depth) > 100000:
                raise DataError("Invalid depth in a measurement record.")
            row = {"sample": len(rows), "depth_m": depth, "timestamp": timestamp,
                   "speed_m_min": number(struct.unpack_from("<d", record, 60)[0]),
                   "voltage_V": number(struct.unpack_from("<d", record, 92)[0]),
                   "current_mA": number(struct.unpack_from("<d", record, 100)[0]),
                   "chi2": _scalar(record, "SgrProc", "Chi2", "")}
            for key, name in zip(FACTORS, ("K", "U", "Th")):
                value = _scalar(record, "SgrProc", name, "Bq/kg")
                error = _scalar(record, "SgrProc", name + "-Error", "Bq/kg")
                if value is None:
                    raise DataError(f"Missing {name} object in a measurement record.")
                row[key] = value * factors[key]
                row[key + "_err"] = error * factors[key] if error is not None else None
            raw_spectrum = None
            row.update({"counts": None, "live_s": None, "dead_s": None, "GR_API": None})
            if size == 4378:
                # Observed SGR40 packet: uint16 milliseconds, uint32 live/dead/counts,
                # then 512 little-endian uint16 bins. Validate count total per record.
                _, live, dead, counts = struct.unpack_from("<HIII", record, 180)
                raw_spectrum = list(struct.unpack_from("<512H", record, 203))
                if sum(raw_spectrum) != counts:
                    raise DataError("Spectrum/count mismatch: this TFD packet layout is not supported.")
                row.update(counts=counts, live_s=live * 40e-9, dead_s=dead * 40e-9)
                row["GR_API"] = counts / row["live_s"] * gr_factor if live else None
            marker = record.find(b"StabSpectrum")
            energy = record.find(b"\x03\0\0\0keV", marker)
            if energy < 0 or energy + 11 > size:
                raise DataError("Missing stabilized spectrum metadata.")
            bins = struct.unpack_from("<I", record, energy + 7)[0]
            if bins != 300 or energy + 11 + bins * 4 > size:
                raise DataError("Unsupported stabilized spectrum length.")
            values = list(struct.unpack_from(f"<{bins}f", record, energy + 11))
            if not all(math.isfinite(x) and x >= 0 for x in values):
                raise DataError("Invalid stabilized spectrum values.")
            energy_step, energy_start = struct.unpack_from("<ff", record, energy - 8)
            spectra.append(raw_spectrum)
            stabilized.append(values)
            rows.append(row)
            if len(rows) > MAX_ROWS:
                raise DataError(f"Please use a file with at most {MAX_ROWS:,} measurements.")
        position = following
    if not rows:
        raise DataError("No supported spectral gamma measurements were found in this file.")
    warnings = ["Prototype TFD decoding validated against the supplied S5 CSVs; validate other acquisitions against the logger.",
                "GR is derived from counts / live time × the header calibration. Speed and power fields remain candidate interpretations.",
                "Elemental factors and the stabilized spectrum's energy step are read from the file; vendor calibration has not been independently verified.",
                "Hole ID is inferred from the filename; confirm it before export. Coordinates are not in the file."]
    return {"metadata": {**metadata(filename, rows, "TFD", warnings),
                         "data_origin": "field", "data_origin_source": "TFD acquisition file",
                         "calibration": {**factors, "GR_factor": gr_factor},
                         "energy_step_keV": energy_step, "energy_start_keV": energy_start},
            "raw": rows, "spectra": spectra, "stabilized": stabilized}
