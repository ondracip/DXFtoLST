"""Tloušťka materiálu (pravidla nájezdů) a počet kusů (mřížka kopií, SPk, POS řádky)."""
from __future__ import annotations

import dataclasses
import math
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
    for k in ("pierce_len", "pierce_clearance", "part_gap"):
        assert a[k] <= b[k] <= c[k], k
    assert a["overcut"] <= b["overcut"] and c["overcut"] == 0.0     # silný plech: TruTops bez přesahu
    for bad in (0.1, 0.0, -3.0, 40.0):  # povoleno 0,5–30 mm
        with pytest.raises(ValueError):
            thickness_rules(bad)


def test_overrides_thickness_and_explicit_wins() -> None:
    s = DEFAULT_SETTINGS.with_overrides({"thickness": 10.0, "overcut": 3.3})
    assert s.sheet.thickness == 10.0
    assert s.lead.overcut == 3.3                                   # výslovná hodnota
    assert s.lead.pierce_len == thickness_rules(10.0)["pierce_len"]  # odvozená z tloušťky
    assert s.tech_matched                                            # 10 mm: postup EINST se generuje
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
    assert "DA,'SHT-1',3000.00,1250.00,8.00,1,3000.00,1250.00,'St37-80',8.000" in text
    assert "ST0M0800----3000x1250" in text
    assert "ROZMERY PLECHOVE DESKY 8.00 X 3000.00 X 1250.00" in text


# ------------------------------------------------------------------ profily z 21 programů LST
def test_profiles_have_ltt_rows_and_unique_tables() -> None:
    from app.profiles import all_profiles, known_thicknesses, ltt_rows
    assert known_thicknesses() == [2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 15.0, 16.0, 18.0, 20.0, 25.0, 30.0]
    for p in all_profiles():
        rows = ltt_rows(p.table)
        assert rows.startswith(f"DA,'{p.table}'")
        assert p.table.startswith(f"ST{int(p.thickness * 10):03d}MD0")


def test_5mm_profile_is_the_sample_defaults() -> None:
    from app.profiles import profile_for
    p, exact = profile_for(5.0)
    assert exact and p.table == DEFAULT_SETTINGS.tech.table and p.cut_speed_mpm == DEFAULT_SETTINGS.tech.cut_speed_mpm
    assert p.lead == {"pierce_len": 5.7, "approach_len": 0.3, "arc_radius": 0.8, "out_arc_radius": 0.8}


def test_measured_lead_values_per_thickness() -> None:
    for t, (pl, al) in {2: (3.6, 0.9), 3: (4.0, 1.0), 4: (4.4, 1.1), 5: (5.7, 0.3), 6: (5.2, 1.3), 8: (6.0, 1.5)}.items():
        s = DEFAULT_SETTINGS.with_overrides({"thickness": float(t)})
        assert (s.lead.pierce_len, s.lead.approach_len) == (pl, al)
        assert s.tech_matched


def test_thick_plate_matched_and_unknown_thickness_not_matched() -> None:
    for t in (10.0, 12.0, 15.0, 16.0, 18.0, 20.0, 25.0, 30.0):                        # postup ABDAMPFEN/EINST
        assert DEFAULT_SETTINGS.with_overrides({"thickness": t}).tech_matched, t
    assert not DEFAULT_SETTINGS.with_overrides({"thickness": 7.0}).tech_matched      # není profil
    assert DEFAULT_SETTINGS.with_overrides({"thickness": 6.0}).tech_matched


def test_lst_uses_table_of_thickness(ref: Ref, matched: Dict[int, tuple]) -> None:
    plan = _replay_plan(ref, matched, overcut=True)
    for t, tid in ((4.0, "ST040MD0-N2S0-30-2"), (10.0, "ST100MD0-O2B0-30-2")):
        s = DEFAULT_SETTINGS.with_overrides({"thickness": t})
        text = build_lst(plan, META, s)[0].decode("cp1250")
        assert "ST050MD0" not in text and "{{" not in text
        cmd = (f"TC_LASER_ON(9,\"{tid}\",10,110);SprintLine" if t < 10
               else f"TC_LASER_ON(1,\"{tid}\",10,100);EINST/SCHN")
        assert f"DA,'{tid}','" in text and cmd in text
        assert f"DA,'{tid}'\r\nC\r\nENDE_LTT_CALLS" in text


def test_evap_sprint_process_for_6_and_8mm(ref: Ref, matched: Dict[int, tuple]) -> None:
    """O2 6–8 mm: každá kontura = průjezd ABDAMPFEN + návrat na začátek nájezdu + běžný propal a řez."""
    plan = _two_part_plan(ref, matched)
    plan = dataclasses.replace(plan, placements=[], operations=plan.ops_of(1))
    s8 = DEFAULT_SETTINGS.with_overrides({"thickness": 8.0})
    text = build_lst(plan, META, s8)[0].decode("cp1250")
    sp = extract_program(text, "SP1")
    joined = "\n".join(sp)
    n = len(plan.operations)
    assert joined.count("ABDAMPFEN_SprintLine") == n and joined.count("ABDAMPFEN-ENDE_SprintLine") == n
    assert joined.count("SprintLine_ENDE") == n
    for ln in sp:                                                   # příkazy jen s tabulkou 8 mm
        if "TC_LASER_ON" in ln:
            assert "ST080MD0-O2S0-30-2" in ln
    # pořadí příkazů v jedné kontuře
    first = joined.split(";(CISLO OBRYSU:2)")[0]
    seq = re.findall(r"ABDAMPFEN_SprintLine|ABDAMPFEN-ENDE_SprintLine|\);SprintLine\n|LTT2|SprintLine_ENDE", first)
    assert [x.strip() for x in seq][:5] == [
        "ABDAMPFEN_SprintLine", "ABDAMPFEN-ENDE_SprintLine", ");SprintLine", "LTT2", "SprintLine_ENDE"
    ]
    # geometrie: obě dráhy (průjezd i řez) mají stejné body, návrat míří přesně na začátek nájezdu
    blocks = run_nc(sp, plan.operations[0].pierce)
    for b, op in zip(blocks, plan.operations):
        runs: List[List] = []
        for m in b.moves:
            if m.laser:
                if not runs or runs[-1][-1] is None:
                    runs.append([])
            else:
                if runs and runs[-1] and runs[-1][-1] is not None:
                    runs[-1].append(None)
                continue
            runs[-1].append(m)
        paths = [[m for m in r if m is not None] for r in runs]
        assert len(paths) == 2
        pts = lambda r: [(round(m.p1[0], 2), round(m.p1[1], 2)) for m in r]
        assert pts(paths[0]) == pts(paths[1])
        assert math.dist(paths[1][0].p0, op.pierce) < 0.01 and math.dist(paths[0][0].p0, op.pierce) < 0.01


def test_sprint_process_has_no_abdampfen(ref: Ref, matched: Dict[int, tuple]) -> None:
    plan = _replay_plan(ref, matched, overcut=True)
    for t in (2.0, 5.0):
        text = build_lst(plan, META, DEFAULT_SETTINGS.with_overrides({"thickness": t}))[0].decode("cp1250")
        assert "ABDAMPFEN_SprintLine" not in "\n".join(extract_program(text, "SP1"))


def test_find_duplicates_reports_dropped_segments():
    from app.chain import find_duplicates
    from app.geometry import Seg

    a = Seg.line((0, 0), (10, 0))
    segs = [a, Seg.line((10, 0), (0, 0)), Seg.line((0, 0), (0, 10)), Seg.line((5, 5), (5, 5))]
    uniq, dups = find_duplicates(segs, 0.01)
    assert len(uniq) == 2 and len(dups) == 2
