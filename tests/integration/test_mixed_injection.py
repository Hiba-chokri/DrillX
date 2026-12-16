"""Mixed fault injection: every scored event must exist in the corrupted files.

The first test is the external regression (outputs/test_drillx_mixed_injection.py)
with repository-relative paths and its assertions preserved.
"""
import csv
import io
import itertools
from pathlib import Path

import pytest

from drillx.fault_injection import ERROR_TYPES, FROZEN_LENGTH, inject, run_trial, score
from drillx.readers import parse_csv

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "source" / "examples"
FACTOR = 0.599799


def s5_files():
    return [(p.name, p.read_bytes()) for p in sorted((ROOT / "source").glob("S5*.csv"))]


def synthetic_files():
    return [(p.name, p.read_bytes()) for p in sorted(EXAMPLES.glob("SYNTHETIC02_UP_*.csv"))]


def _measurement_rows(files):
    table = next(data for name, data in files if name.endswith("measurements.csv"))
    return list(csv.DictReader(io.StringIO(table.decode("utf-8-sig"))))


def test_score_does_not_penalize_errors_in_deleted_column():
    files = s5_files()
    assert len(files) == 3, "Run from the DrillX project root"
    trial = run_trial(files, ["text_value", "missing_column"], rate=0.02, seed=42, gr_factor=FACTOR)
    report = trial["report"]
    assert not report["rejected"]
    table = next(data for name, data in trial["files"] if name.endswith("measurements.csv"))
    reader = csv.DictReader(io.StringIO(table.decode("utf-8-sig")))
    rows = {int(row["sample"]): row for row in reader}
    scored = report["caught"] + report["missed"]
    assert any(e["type"] == "missing_column" for e in scored)
    assert any(e["type"] == "text_value" for e in scored)
    erased = [(e["sample"], e["column"]) for e in scored if e["type"] == "text_value"
              and rows[e["sample"]].get(e["column"]) != e["injected"]]
    assert not erased, f"Scored injected values absent from final input: {erased}"


def _assert_every_event_is_in_final_files(result):
    """Independent check of the answer key against the produced bytes."""
    files = dict(result["files"])
    rows = _measurement_rows(result["files"])
    removed = {e["column"] for e in result["answer_key"] if e["type"] == "missing_column"}
    assert not removed & set(rows[0])
    for event in result["answer_key"]:
        kind, column = event["type"], event["column"]
        if kind == "missing_column":
            continue
        if kind == "spectrum_mismatch":
            spectrum = next(d for d in files.values() if b"ch_0" in d.split(b"\n", 1)[0])
            match = next(r for r in csv.DictReader(io.StringIO(spectrum.decode())) if r["sample"] == str(event["sample"]))
            assert match[column] == event["injected"]
            continue
        assert column not in removed, event
        index = event["row"] - 2
        span = range(index, index + FROZEN_LENGTH) if kind == "frozen_signal" else (index,)
        for i in span:
            assert rows[i][column] == event["injected"], (kind, event["sample"], column)


MIXES = [
    ["text_value", "missing_column"],
    ["missing_column", "text_value"],
    ["missing_cell", "negative_value", "missing_column"],
    ["frozen_signal", "missing_column", "text_value", "negative_value"],
    ["spike", "missing_column", "time_reversal", "missing_cell", "invalid_counts", "depth_repeat"],
    [k for k in ERROR_TYPES if k != "duplicate_id"],
]


@pytest.mark.parametrize("seed", [0, 7, 42, 2026])
@pytest.mark.parametrize("kinds", MIXES, ids=["+".join(k) if len(k) < 5 else f"{len(k)}_types" for k in MIXES])
def test_mixed_types_on_s5_score_only_present_events(kinds, seed):
    result = run_trial(s5_files(), kinds, 0.02, seed, FACTOR)
    report = result["report"]
    assert report["rejected"] is False
    _assert_every_event_is_in_final_files(result)
    assert report["unassessable"] == []
    assert len(report["caught"]) + len(report["missed"]) == len(result["answer_key"])
    assert report["missed"] == [], [(e["type"], e["sample"], e["column"]) for e in report["missed"]]
    assert report["recall"] == 1.0


@pytest.mark.parametrize("rate", [0.005, 0.02, 0.05, 0.1])
def test_mixed_types_on_synthetic_at_several_rates(rate):
    kinds = ["missing_column", "text_value", "missing_cell", "negative_value", "frozen_signal", "spike"]
    result = run_trial(synthetic_files(), kinds, rate, 11, FACTOR)
    _assert_every_event_is_in_final_files(result)
    removed = next(e["field"] for e in result["answer_key"] if e["type"] == "missing_column")
    assert all(e["field"] != removed for e in result["answer_key"] if e["type"] != "missing_column")
    by_type = result["report"]["by_type"]
    assert by_type["text_value"]["requested"] == max(1, round(rate * 301))
    for kind in kinds:
        assert by_type[kind]["injected"] == len([e for e in result["answer_key"] if e["type"] == kind])
    assert result["report"]["recall"] == 1.0


@pytest.mark.parametrize("order", list(itertools.permutations(["text_value", "missing_column", "negative_value"])),
                         ids=lambda o: ">".join(o))
def test_request_order_does_not_change_the_injected_cells(order):
    reference = inject(s5_files(), ["text_value", "missing_column", "negative_value"], 0.02, 42, FACTOR)
    result = inject(s5_files(), list(order), 0.02, 42, FACTOR)
    assert result["files"] == reference["files"]
    assert result["answer_key"] == reference["answer_key"]


@pytest.mark.parametrize("seed", [1, 42, 999])
def test_same_seed_is_deterministic_and_inputs_unchanged(seed):
    files = s5_files()
    snapshot = [(n, bytes(d)) for n, d in files]
    first = inject(files, ["missing_column", "text_value", "frozen_signal"], 0.03, seed, FACTOR)
    second = inject(files, ["missing_column", "text_value", "frozen_signal"], 0.03, seed, FACTOR)
    assert first == second
    assert files == snapshot
    assert [(p.name, p.read_bytes()) for p in sorted((ROOT / "source").glob("S5*.csv"))] == snapshot


def test_different_seeds_choose_different_cells():
    keys = {tuple((e["type"], e["sample"], e["column"]) for e in
                  inject(s5_files(), ["missing_column", "text_value"], 0.02, seed, FACTOR)["answer_key"])
            for seed in (1, 2, 3)}
    assert len(keys) == 3


def test_removed_column_leaves_no_candidate_for_concentration_errors():
    lines = ["sample,depth_m,GR_API,K_pct"] + [f"{i},{10 - i * .05:.2f},{60 + i},{1 + i * .01:.2f}" for i in range(80)]
    result = run_trial([("two.csv", "\n".join(lines).encode())], ["negative_value", "missing_column"], 0.05, 3, None)
    by_type = result["report"]["by_type"]
    assert by_type["missing_column"]["injected"] == 1
    assert by_type["negative_value"]["injected"] == 0 and by_type["negative_value"]["status"] == "untestable"
    assert "removed by the missing_column test" in by_type["negative_value"]["reason"]
    assert all(e["type"] == "missing_column" for e in result["answer_key"])
    assert result["report"]["recall"] == 1.0


def test_events_missing_from_final_input_are_unassessable_and_unscored(monkeypatch):
    import drillx.fault_injection as fi
    write = fi._Table.write

    def overwrite_one_injected_cell(self):
        # Simulate a later step that loses one injected value in the produced file.
        data = write(self)
        return data.replace(b"n/a", b"0.5", 1) if self.name.endswith("measurements.csv") else data
    monkeypatch.setattr(fi._Table, "write", overwrite_one_injected_cell)
    result = run_trial(s5_files(), ["text_value"], 0.02, 42, FACTOR)
    report = result["report"]
    requested = report["by_type"]["text_value"]["requested"]
    assert len(report["unassessable"]) == 1
    assert "not in the corrupted file" in report["unassessable"][0]["reason"]
    assert report["by_type"]["text_value"]["unassessable"] == 1
    assert report["by_type"]["text_value"]["injected"] == len(result["answer_key"]) == requested - 1
    assert len(report["caught"]) + len(report["missed"]) == requested - 1
    assert report["missed"] == [] and report["recall"] == 1.0


def test_score_uses_only_the_events_it_is_given():
    key = [{"id": 1, "type": "text_value", "sample": 5, "field": "U_ppm", "codes": ["invalid_text"]}]
    found = [{"sample": 5, "field": "U_ppm", "code": "invalid_text"}]
    assessed = score(key, [], found)
    assert (assessed["precision"], assessed["recall"], assessed["f1"]) == (1.0, 1.0, 1.0)


def test_repeated_types_in_request_are_injected_once():
    result = inject(s5_files(), ["text_value", "text_value", "missing_column", "missing_column"], 0.02, 42, FACTOR)
    assert result["kinds"] == ["text_value", "missing_column"]
    assert len([e for e in result["answer_key"] if e["type"] == "missing_column"]) == 1
    assert result["by_type"]["text_value"]["injected"] == len([e for e in result["answer_key"] if e["type"] == "text_value"])


def test_reader_still_loads_the_corrupted_copy():
    result = inject(s5_files(), ["missing_column", "text_value"], 0.02, 42, FACTOR)
    data = parse_csv(dict(result["files"])["S5_measurements.csv"], "S5_measurements.csv")
    removed = next(e["field"] for e in result["answer_key"] if e["type"] == "missing_column")
    assert removed in data["input"]["absent_fields"]

