"""Fixture files must stay byte-identical to the supplied review material."""
import hashlib
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_fixture_checksums_match():
    lines = (FIXTURES / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 37
    for line in lines:
        digest, name = line.split(maxsplit=1)
        path = FIXTURES / name.removeprefix("./")
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name


def test_all_27_qc_folders_are_present():
    folders = sorted(p.name for p in (FIXTURES / "qc_cases").iterdir() if p.is_dir())
    assert len(folders) == 27
    assert folders[0] == "00_control" and folders[-1] == "26_negative_channel"
