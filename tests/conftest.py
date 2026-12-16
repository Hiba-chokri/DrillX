"""Shared pytest fixtures. Paths are relative to the repository, never absolute."""
import copy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source"
EXAMPLES = SOURCE / "examples"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def s5_tfd_bytes():
    return (SOURCE / "S5_UP.tfd").read_bytes()


@pytest.fixture(scope="session")
def _s5_dataset(s5_tfd_bytes):
    from drillx.readers import parse_tfd
    return parse_tfd(s5_tfd_bytes, "S5_UP.tfd")


@pytest.fixture
def s5_dataset(_s5_dataset):
    """A private copy so a test cannot leak changes into another test."""
    return copy.deepcopy(_s5_dataset)


@pytest.fixture(scope="session")
def _synthetic_dataset():
    from drillx.readers import attach_spectra, parse_csv
    data = parse_csv((EXAMPLES / "SYNTHETIC02_UP_measurements.csv").read_bytes(),
                     "SYNTHETIC02_UP_measurements.csv")
    for name in ("SYNTHETIC02_UP_raw_spectrum.csv", "SYNTHETIC02_UP_stabilized_spectrum.csv"):
        attach_spectra(data, (EXAMPLES / name).read_bytes(), name)
    return data


@pytest.fixture
def synthetic_dataset(_synthetic_dataset):
    return copy.deepcopy(_synthetic_dataset)
