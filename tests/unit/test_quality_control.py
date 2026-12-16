"""Focused validation rules on small in-memory CSVs."""
import pytest

from drillx.ingest import load_files
from drillx.quality_control import validate

HEADER = "sample,depth_m,timestamp,GR_API,K_pct,U_ppm,Th_ppm,counts,live_s,dead_s"


def _issues(lines, **kwargs):
    data = load_files([("m.csv", "\n".join([HEADER, *lines]).encode())], gr_factor=kwargs.pop("gr", None))
    return [(i["code"], i["sample"], i["field"]) for i in validate(data, kwargs)["issues"]]


ROW = "{s},{d},2026-01-01T00:00:{t:02d},{gr},1,2,3,{c},1.5,0.01"


def _rows(n=4, override=None):
    rows = []
    for i in range(n):
        values = {"s": i, "d": 10 - i * 0.05, "t": i * 2, "gr": "60", "c": "150"}
        values.update((override or {}).get(i, {}))
        rows.append(ROW.format(**values))
    return rows


def test_blank_gr_with_complete_packet_is_a_missing_reading():
    assert _issues(_rows(override={1: {"gr": ""}})) == [("missing_value", 1, "GR_API")]


def test_blank_gr_with_lost_packet_is_one_packet_issue():
    rows = _rows()
    rows[1] = "1,9.95,2026-01-01T00:00:02,,1,2,3,,,"
    assert _issues(rows) == [("missing_packet", 1, "packet")]


def test_optional_diagnostic_absent_for_whole_run_is_silent():
    data = load_files([("m.csv", b"sample,depth_m,K_pct\n0,1,1\n1,0.95,1\n")])
    assert [i["code"] for i in validate(data)["issues"]] == ["absent_column", "absent_column", "absent_column"]


@pytest.mark.parametrize("token, code", [("nan", "non_finite_value"), ("inf", "non_finite_value"),
                                         ("-999", "missing_sentinel"), ("-999.0000", "missing_sentinel"),
                                         ("text", "invalid_text"), ("", "missing_value")])
def test_cell_tokens_are_distinguished(token, code):
    rows = _rows()
    rows[2] = rows[2].replace(",1,2,3,", f",1,{token},3,")
    assert _issues(rows) == [(code, 2, "U_ppm")]


def test_gr_tolerance_absorbs_rounding_only():
    expected = 150 / 1.5 * 0.6  # 60 API
    assert _issues(_rows(override={1: {"gr": f"{expected + 0.04:.4f}"}}), gr=0.6) == []
    assert _issues(_rows(override={1: {"gr": f"{expected * 1.01:.4f}"}}), gr=0.6) == [("gr_mismatch", 1, "GR_API")]


def test_down_run_direction_is_learned_from_data():
    # Depths 1.00, 1.05, 1.10, 1.02, 1.20: most steps go down the hole; step 3 goes back up.
    rows = [ROW.format(s=i, d=d, t=i, gr=60, c=150) for i, d in enumerate([1, 1.05, 1.10, 1.02, 1.20])]
    assert _issues(rows) == [("direction_change", 3, "depth_m")]


@pytest.mark.parametrize("length, expected", [(6, []), (7, [("flat_run", 1, "U_ppm")])])
def test_flat_run_window_is_configurable(length, expected):
    rows = []
    for i in range(10):
        u = "2.5" if 1 <= i < 1 + length else f"{2 + i * 0.1:.1f}"
        rows.append(f"{i},{10 - i * 0.05:.2f},2026-01-01T00:00:{i:02d},{60 + i},{1 + i * 0.01:.2f},{u},"
                    f"{3 + i * 0.1:.1f},{150 + i},1.5,0.01")
    assert [x for x in _issues(rows, flat_run_min=7) if x[0] == "flat_run"] == expected


def test_stable_zero_and_all_constant_runs_are_not_frozen():
    rows = [ROW.format(s=i, d=10 - i * 0.05, t=i, gr=60, c=150).replace(",1,2,3,", ",1,0,3,") for i in range(12)]
    assert [x for x in _issues(rows) if x[0] == "flat_run"] == []
