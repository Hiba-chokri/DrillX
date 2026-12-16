"""Compatibility module. The readers now live in drillx.readers.

Existing imports such as ``from drillx.parser import parse_tfd`` keep working.
"""
from drillx.errors import DataError
from drillx.readers.common import CURVES, FACTORS, MAX_ROWS, csv_reader, metadata, number
from drillx.readers.csv import attach_spectra, parse_csv
from drillx.readers.tfd import _calibration, _scalar, parse_tfd

__all__ = ["CURVES", "FACTORS", "MAX_ROWS", "DataError", "attach_spectra", "csv_reader",
           "metadata", "number", "parse_csv", "parse_tfd", "_calibration", "_scalar"]
