"""Tloušťka materiálu (pravidla nájezdů) a počet kusů (mřížka kopií, SPk, POS řádky)."""
from __future__ import annotations

import dataclasses
import re
from typing import Dict, List

import pytest

from app.config import DEFAULT_SETTINGS, MAX_QUANTITY, thickness_rules
from app.layout import grid_capacity, grid_offsets
from app.lst_writer import build_lst
from app.models import Plan
from tests.nc_interp import extract_program, run_nc
from tests.test_reference import META, Ref, _replay_plan  # noqa: F401
from tests.test_reference import matched, ref  # noqa: F401  (fixtures)


# ------------------------------------------------------------------ tloušťka
def test_rules_at_5mm_equal_sample_defaults() -> None:
    r, d = thickness_rules(5.0), DEFAULT_SETTINGS
    for k in ("pierce_len", "approach_len", "arc_radius", "overcut", "out_arc_radius", "pierce_clearance",
              "line_clearance", "min_segment_len"):
        assert r[k] == getattr(d.lead, k), k
    assert r["route_clearance"] == d.plan.route_clearance
    assert r["margin"] == d.sheet.margin and r["part_gap"] == d.part_gap


def test_rules_monotonic_and_validated() -> None:
    a, b, c = thickness_rules(2.0), thickness_rules(5.0), thickness_rules(12.0)
    for k in ("pierce_len", "arc_radius", "overcut", "pierce_clearance", "part_gap"):
        assert a[k] <= b[k] <= c[k], k
    for bad in (0.1, 0.0, -3.0, 40.0):
        with pytest.raises(ValueError):
            thickness_rules(bad)


def test_overrides_thickness_and_explicit_wins() -> None:
    s = DEFAULT_SETTINGS.with_overrides({"thickness": 10.0, "overcut": 3.3})
    assert s.sheet.thickness == 10.0
    assert s.lead.overcut == 3.3                                   # výslovná hodnota
    assert s.lead.pierce_len == thickness_rules(10.0)["pierce_len"]  # odvozená z tloušťky
    assert not s.tech_matched
    assert DEFAULT_SETTINGS.with_overrides({"thickness": 5.0}) == DEFAULT_SETTINGS
    assert DEFAULT_SETTINGS.tech_matched


def test_overrides_quantity_and_sheet() -> None:
    s = DEFAULT_SETTINGS.with_overrides({"quantity": 4, "sheet_x": 3000, "sheet_y": 1500, "part_gap": 15})
    assert (s.quantity, s.sheet.x, s.sheet.y, s.part_gap) == (4, 3000.0, 1500.0, 15.0)
    for q in (0, MAX_QUANTITY + 1):
        with pytest.raises(ValueError):
            DEFAULT_SETTINGS.with_overrides({"quantity": q})


# ------------------------------------------------------------------ mřížka
def test_grid_capacity_and_offsets() -> None:
    assert grid_capacity(100, 50, 1000, 500, 10, 10) == (9, 8)      # (980-100)/110 = 8 -> 9 sloupců; (480-50)/60=7 -> 8 řádků
    cols, rows = grid_capacity(100, 50, 1000, 500, 10, 10)
    assert cols == int((980 - 100) // 110) + 1
    offs = grid_offsets(100, 50, 3, 1000, 500, 10, 10)
    assert offs == [(0.0, 0.0), (110.0, 0.0), (220.0, 0.0)]
    # řádkový zlom
    offs = grid_offsets(400, 100, 5, 1000, 500, 10, 10)              # 2 sloupce
    assert offs[2] == (0.0, 110.0) and offs[4] == (0.0, 220.0)


def test_grid_does_not_overlap_and_fits() -> None:
    w, h, gap, m = 120.0, 80.0, 12.0, 10.0
    offs = grid_offsets(w, h, 20, 1000, 700, m, gap)
    for i, (x, y) in enumerate(offs):
        assert m + x + w <= 1000 - m + 1e-9 and m + y + h <= 700 - m + 1e-9
        for x2, y2 in offs[i + 1:]:
            assert abs(x - x2) >= w + gap - 1e-9 or abs(y - y2) >= h + gap - 1e-9


def test_grid_too_many() -> None:
    with pytest.raises(ValueError, match="vejde nejvýše"):
        grid_offsets(500, 500, 10, 1000, 1000, 10, 10)
    with pytest.raises(ValueError):
        grid_offsets(2000, 10, 1, 1000, 1000, 10, 10)


# ------------------------------------------------------------------ writer s více kusy
def _two_part_plan(ref: Ref, matched: Dict[int, tuple]) -> Plan:
    base = _replay_plan(ref, matched, overcut=True)
    ops1 = base.operations[:5]
    ops2 = [dataclasses.replace(o, number=o.number + 5, part=2) for o in base.operations[:5]]
    # druhý kus: první propal stejný jako u prvního => přejezd mezi kusy čistě přes HP
    ops2[0] = dataclasses.replace(ops2[0], travel=[ops1[-1].end, ops2[0].pierce])
    return dataclasses.replace(base, operations=ops1 + ops2, placements=[(10.0, 10.0), (4000.0, 10.0)])


def test_multipart_lst(ref: Ref, matched: Dict[int, tuple]) -> None:
    plan = _two_part_plan(ref, matched)
    data, _ = build_lst(plan, META, DEFAULT_SETTINGS)
    text = data.decode("cp1250")
    assert "{{" not in text
    assert "DA,'SP1','UP'" in text and "DA,'SP2','UP'" in text
    assert "ZA,DA,3\r\nDA,'SP1'" in text
    hp = extract_program(text, "PEW00265_1")
    joined = "\n".join(hp)
    order = [m.group(0) for m in re.finditer(r"SP\d|TC_PART_END\(-?\d\)|TC_LASER_OFF\(2\)", joined)]
    assert order == ["SP1", "TC_PART_END(1)", "SP2", "TC_PART_END(2)", "TC_LASER_OFF(2)", "TC_PART_END(-1)"]
    assert text.count("ENTRY_LASER:") == 2
    # číslování kontur v každém SP začíná od 1
    for k in (1, 2):
        sp = "\n".join(extract_program(text, f"SP{k}"))
        nums = [int(x) for x in re.findall(r"CISLO OBRYSU:(\d+)", sp)]
        assert nums == [1, 2, 3, 4, 5]
        assert f"CISLO PODPROGRAMU,SP{k}" in sp and f"CISLO DILU:{k})" in sp
        assert len(run_nc(extract_program(text, f"SP{k}"), plan.ops_of(k)[0].pierce)) == 5
    # POS: dva řádky, počet v ZA
    pos = text.split("BEGIN_PARTS_IN_PROGRAM_POS")[1].split("ENDE_PARTS_IN_PROGRAM_POS")[0]
    assert "ZA,DA,2" in pos and "DA,1,'PEW00265_1'" in pos and "DA,2,'PEW00265_1'" in pos
    assert "4000.00,10.00" in pos
    pip = text.split("BEGIN_PARTS_IN_PROGRAM\r\n")[1].split("ENDE_PARTS_IN_PROGRAM")[0]
    assert "'PEW00265.geo',2," in pip
    assert "'2P'" in text and "'SP1-SP2'" in text


def test_sheet_and_thickness_in_lst(ref: Ref, matched: Dict[int, tuple]) -> None:
    plan = _replay_plan(ref, matched, overcut=True)
    s = DEFAULT_SETTINGS.with_overrides({"thickness": 8.0, "sheet_x": 3000, "sheet_y": 1250})
    data, _ = build_lst(plan, META, s)
    text = data.decode("cp1250")
    assert "DA,'SHT-1',3000.00,1250.00,8.00,1,3000.00,1250.00,'St37-50',8.000" in text
    assert "ST0M0800----3000x1250" in text
    assert "ROZMERY PLECHOVE DESKY 8.00 X 3000.00 X 1250.00" in text
