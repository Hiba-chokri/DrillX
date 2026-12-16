"""Testing mode: seeded corruption before parsing, a separate answer key, and scoring."""
import hashlib
from pathlib import Path

import pytest

from drillx.fault_injection import ERROR_TYPES, inject, run_trial, score

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "source" / "examples"


@pytest.fixture(scope="module")
def files():
    return [(p.name, p.read_bytes()) for p in sorted(EXAMPLES.glob("SYNTHETIC02_UP_*.csv"))]


def test_injection_is_repeatable_for_a_seed(files):
    first = inject(files, list(ERROR_TYPES), rate=0.02, seed=7)
    second = inject(files, list(ERROR_TYPES), rate=0.02, seed=7)
    other = inject(files, list(ERROR_TYPES), rate=0.02, seed=8)
    assert first == second
    assert first["answer_key"] != other["answer_key"]


def test_original_files_are_not_modified(files):
    digests = [hashlib.sha256(data).hexdigest() for _, data in files]
    inject(files, list(ERROR_TYPES), rate=0.05, seed=1)
    assert [hashlib.sha256(data).hexdigest() for _, data in files] == digests


@pytest.mark.parametrize("kind", sorted(ERROR_TYPES))
def test_each_error_type_is_caught(files, kind):
    result = run_trial(files, [kind], rate=0.02, seed=3, gr_factor=0.599799)
    assert result["answer_key"], kind
    report = result["report"]
    if kind in ("duplicate_id",):
        assert report["rejected"] is True and report["rejection"]["field"] == "sample"
        return
    assert report["rejected"] is False
    assert report["missed"] == [], (kind, report["missed"])
    assert report["recall"] == 1.0


def test_answer_key_is_not_visible_to_detector(files, monkeypatch):
    import drillx.quality_control as qc
    seen = []
    original = qc.validate
    monkeypatch.setattr(qc, "validate", lambda dataset, options=None: seen.append(dataset) or original(dataset, options))
    result = run_trial(files, ["spike"], rate=0.02, seed=4, gr_factor=0.599799)
    assert seen and all("answer_key" not in d and "answer_key" not in d["metadata"] for d in seen)
    assert result["synthetic"] is True


def test_score_counts_each_event_once_and_separates_baseline():
    key = [{"id": 1, "sample": 5, "field": "U_ppm", "codes": ["invalid_text"]},
           {"id": 2, "sample": 9, "field": "GR_API", "codes": ["gr_mismatch"]}]
    baseline = [{"sample": 1, "field": "K_pct", "code": "negative_value"}]
    found = [{"sample": 1, "field": "K_pct", "code": "negative_value"},
             {"sample": 5, "field": "U_ppm", "code": "invalid_text"},
             {"sample": 5, "field": "U_ppm", "code": "invalid_text"},
             {"sample": 7, "field": "Th_ppm", "code": "flat_run"}]
    report = score(key, baseline, found)
    assert [e["id"] for e in report["caught"]] == [1]
    assert [e["id"] for e in report["missed"]] == [2]
    assert [(f["sample"], f["code"]) for f in report["additional"]] == [(7, "flat_run")]
    assert report["precision"] == pytest.approx(1 / 2)
    assert report["recall"] == pytest.approx(1 / 2)
    assert report["f1"] == pytest.approx(0.5)


@pytest.mark.parametrize("args", [
    dict(kinds=["nope"], rate=0.1, seed=1), dict(kinds=["spike"], rate=0, seed=1),
    dict(kinds=["spike"], rate=0.9, seed=1), dict(kinds=[], rate=0.1, seed=1),
    dict(kinds=["spike"], rate=0.1, seed="x"),
], ids=["unknown_type", "zero_rate", "rate_too_high", "no_types", "bad_seed"])
def test_invalid_settings_are_rejected(files, args):
    from drillx.errors import DataError
    with pytest.raises(DataError):
        inject(files, args["kinds"], rate=args["rate"], seed=args["seed"])
