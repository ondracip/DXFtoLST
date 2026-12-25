"""Integrační testy celého řetězce DXF -> plán -> LST.

Vyžadují ``ezdxf`` a ``shapely`` (viz requirements.txt); bez nich se celý soubor přeskočí.
Ověřují přesně to, co zadání požaduje: díry před obrysem, nájezd z odpadu, přesah (overcut)
a přejezdy mimo už vyříznuté díry.
"""
from __future__ import annotations

import io
import itertools
import math
import re
from pathlib import Path
from typing import Callable, List

import pytest

ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("shapely")

from shapely.geometry import LineString, Polygon  # noqa: E402
from shapely.geometry import Point as ShPoint  # noqa: E402

from app.chain import chain_segments  # noqa: E402
from app.config import DEFAULT_SETTINGS  # noqa: E402
from app.dxf_reader import read_dxf  # noqa: E402
from app.models import Plan  # noqa: E402
from app.pipeline import ConversionError, convert_dxf  # noqa: E402
from app.planner import plan_cutting  # noqa: E402
from tests.nc_interp import arc_radius_error, extract_program, run_nc  # noqa: E402

SAMPLE = Path(__file__).parent / "data" / "PEW00265.dxf"
LEAD = DEFAULT_SETTINGS.lead


# ============================================================================== pomůcky
def _dxf_bytes(build: Callable) -> bytes:
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4     # mm (ezdxf.new() jinak nastaví metry a díl by byl 1000× větší)
    build(doc.modelspace())
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("cp1252")


def _plan_of(content: bytes) -> Plan:
    dxf = read_dxf(content)
    contours, open_chains, _ = chain_segments(dxf.segs, DEFAULT_SETTINGS.join_tol)
    assert not open_chains
    return plan_cutting(contours, DEFAULT_SETTINGS)


@pytest.fixture(scope="module")
def sample_plan() -> Plan:
    return _plan_of(SAMPLE.read_bytes())


@pytest.fixture(scope="module")
def sample_result():
    return convert_dxf(SAMPLE.read_bytes(), "PEW00265.dxf")


# ============================================================================== čtení DXF
def test_reader_counts_entities() -> None:
    dxf = read_dxf(SAMPLE.read_bytes())
    assert len(dxf.segs) == 396                    # 178 LINE + 94 ARC + 124 CIRCLE
    assert sum(s.is_full_circle for s in dxf.segs) == 124


def test_lwpolyline_rectangle_is_one_contour() -> None:
    data = _dxf_bytes(lambda m: m.add_lwpolyline([(0, 0), (100, 0), (100, 60), (0, 60)], format="xy", close=True))
    contours, open_chains, _ = chain_segments(read_dxf(data).segs, 0.01)
    assert len(contours) == 1 and not open_chains and len(contours[0].segs) == 4


def test_open_drawing_is_rejected() -> None:
    def build(m):
        m.add_line((0, 0), (100, 0))
        m.add_line((100, 0), (100, 60))
        m.add_line((100, 60), (0, 60))          # chybí poslední strana

    with pytest.raises(ConversionError):
        convert_dxf(_dxf_bytes(build), "open.dxf")


# ============================================================================== topologie a pořadí
def test_sample_has_161_holes_and_one_outline(sample_plan: Plan) -> None:
    kinds = [o.kind for o in sample_plan.operations]
    assert len(kinds) == 162 and kinds.count("inner") == 161 and kinds.count("outer") == 1


def test_holes_are_cut_before_outline(sample_plan: Plan) -> None:
    kinds = [o.kind for o in sample_plan.operations]
    assert kinds[-1] == "outer" and all(k == "inner" for k in kinds[:-1])


def test_island_inside_hole_is_cut_before_its_hole() -> None:
    def build(m):
        m.add_lwpolyline([(0, 0), (300, 0), (300, 300), (0, 300)], format="xy", close=True)       # obrys
        m.add_lwpolyline([(50, 50), (250, 50), (250, 250), (50, 250)], format="xy", close=True)   # díra
        m.add_lwpolyline([(130, 130), (170, 130), (170, 170), (130, 170)], format="xy", close=True)  # ostrov

    plan = _plan_of(_dxf_bytes(build))
    by_depth = {o.depth: o.number for o in plan.operations}
    assert by_depth[2] < by_depth[1] < by_depth[0]


def test_orientation_hole_ccw_outline_cw() -> None:
    def build(m):
        m.add_lwpolyline([(0, 0), (100, 0), (100, 60), (0, 60)], format="xy", close=True)
        m.add_circle((50, 30), 10)

    plan = _plan_of(_dxf_bytes(build))
    for op in plan.operations:
        assert (op.contour.signed_area() > 0) == (op.kind == "inner")


# ============================================================================== nájezd a výjezd
def test_lead_in_starts_in_scrap(sample_plan: Plan) -> None:
    for op in sample_plan.operations:
        poly = Polygon(op.contour.ring(0.01))
        straight = LineString([op.pierce, op.lead_in.segs[0].p1, op.lead_in.segs[1].p1])
        if op.kind == "inner":                                   # propal uvnitř díry
            assert poly.buffer(0.05).covers(ShPoint(op.pierce)), f"kontura {op.number}"
            assert poly.buffer(0.05).covers(straight), f"kontura {op.number}"
        else:                                                    # propal vně dílu
            assert not poly.contains(ShPoint(op.pierce)), f"kontura {op.number}"
            assert straight.distance(poly.exterior) > 0.2, f"kontura {op.number}"


def test_every_contour_has_overcut(sample_plan: Plan) -> None:
    for op in sample_plan.operations:
        expected = min(LEAD.overcut, 0.5 * op.contour.length)
        assert sum(s.length for s in op.overcut) == pytest.approx(expected, abs=0.01), f"kontura {op.number}"


def test_most_contours_have_exit_arc_into_scrap(sample_plan: Plan) -> None:
    with_arc = [o for o in sample_plan.operations if o.exit_arc is not None]
    assert len(with_arc) >= 0.9 * len(sample_plan.operations)


# ============================================================================== přejezdy
def test_rapids_do_not_cross_cut_holes(sample_plan: Plan) -> None:
    cut: List[Polygon] = []
    for op in sample_plan.operations:
        if cut and not op.lifted and len(op.travel) >= 2:
            line = LineString(op.travel)
            for poly in cut:
                assert line.intersection(poly).length < 0.2, f"přejezd před konturou {op.number}"
        if op.kind == "inner":
            cut.append(Polygon(op.contour.ring(0.01)))


def test_lifted_travels_are_reported(sample_plan: Plan) -> None:
    lifted = [o for o in sample_plan.operations[1:] if o.lifted]
    assert len(lifted) <= 0.05 * len(sample_plan.operations)
    assert (not lifted) or any("Přejezd" in w for w in sample_plan.warnings)


# ============================================================================== výstupní LST
def test_stats_and_preview(sample_result) -> None:
    s = sample_result.stats
    assert (s["contours"], s["holes"], s["outlines"]) == (162, 161, 1)
    assert s["part_w_mm"] == pytest.approx(3593.0, abs=0.01)
    assert s["part_h_mm"] == pytest.approx(797.972, abs=0.01)
    assert len(sample_result.preview["ops"]) == 162
    assert sample_result.filename.endswith(".LST")


def test_generated_lst_roundtrip(sample_result, sample_plan: Plan) -> None:
    text = sample_result.lst.decode("cp1250")
    assert "{{" not in text and text.count("BEGIN_PROGRAMM") == 1
    sp1 = extract_program(text, "SP1")
    blocks = run_nc(sp1, sample_plan.operations[0].pierce)
    assert len(blocks) == 162
    for blk in blocks:
        for m in blk.cut_moves:
            if m.g in ("G02", "G03") and math.dist(m.p0, m.p1) > 1e-6:
                assert arc_radius_error(m) < 0.005


# ============================================================================== počet kusů + tloušťka
def _plate_with_hole(m) -> None:
    m.add_lwpolyline([(0, 0), (100, 0), (100, 60), (0, 60)], format="xy", close=True)
    m.add_circle((50, 30), 10)


def test_quantity_places_copies_without_overlap_and_cuts_part_by_part() -> None:
    data = _dxf_bytes(_plate_with_hole)
    cfg = DEFAULT_SETTINGS.with_overrides({"quantity": 6, "sheet_x": 500, "sheet_y": 300})
    dxf = read_dxf(data)
    contours, _, _ = chain_segments(dxf.segs, cfg.join_tol)
    plan = plan_cutting(contours, cfg)
    assert plan.copies == 6 and plan.n_contours == 12
    assert len(plan.operations) == 12
    # každý kus: 1 díra + 1 obrys, díra první; kusy jdou za sebou (podprogram SPk)
    parts = [o.part for o in plan.operations]
    # kus se vypálí celý najednou (pořadí kusů volí planner podle vzdálenosti, nemusí být 1, 2, 3 …)
    assert set(parts) == set(range(1, 7))
    runs = [k for k, _g in itertools.groupby(parts)]
    assert len(runs) == len(set(runs)) == 6
    for k in range(1, 7):
        ops = plan.ops_of(k)
        assert [o.kind for o in ops] == ["inner", "outer"]
        x, y = plan.positions[k - 1]
        for o in ops:
            bx0, by0, bx1, by1 = Polygon(o.contour.ring(0.01)).bounds
            assert x - 0.01 <= bx0 and bx1 <= x + plan.part_w + 0.01
            assert y - 0.01 <= by0 and by1 <= y + plan.part_h + 0.01
    boxes = [(x, y, x + plan.part_w, y + plan.part_h) for x, y in plan.positions]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[2] + cfg.part_gap - 1e-6 <= b[0] or b[2] + cfg.part_gap - 1e-6 <= a[0] \
                or a[3] + cfg.part_gap - 1e-6 <= b[1] or b[3] + cfg.part_gap - 1e-6 <= a[1]
    # propaly vnějších obrysů nesmí ležet uvnitř žádného (ani cizího) dílu
    outlines = [Polygon(o.contour.ring(0.01)) for o in plan.operations if o.kind == "outer"]
    for o in plan.operations:
        if o.kind == "outer":
            assert not any(p.contains(ShPoint(o.pierce)) for p in outlines)
    # rapidy mezi kusy nesmí vést přes už vyříznutý (jiný) díl
    for i, o in enumerate(plan.operations):
        if o.kind != "outer" and i > 0 and not o.lifted:
            for prev in plan.operations[:i]:
                if prev.kind == "outer":
                    assert LineString(o.travel).intersection(Polygon(prev.contour.ring(0.01))).length < 0.25


def test_quantity_lst_has_one_subprogram_per_part() -> None:
    r = convert_dxf(_dxf_bytes(_plate_with_hole), "plate.dxf", {"quantity": 3})
    text = r.lst.decode("cp1250")
    for k in (1, 2, 3):
        assert f"DA,'SP{k}','UP'" in text
    assert r.stats["copies"] == 3 and r.stats["contours"] == 6 and r.stats["contours_per_part"] == 2
    assert len(r.preview["parts"]) == 3
    assert {o["part"] for o in r.preview["ops"]} == {1, 2, 3}


def test_quantity_that_does_not_fit_is_reported() -> None:
    with pytest.raises(ConversionError, match="vejde nejvýše"):
        convert_dxf(_dxf_bytes(_plate_with_hole), "plate.dxf", {"quantity": 50, "sheet_x": 300, "sheet_y": 150})


def test_thickness_changes_lead_in_and_warns_only_for_unknown_thickness() -> None:
    data = _dxf_bytes(_plate_with_hole)
    r5 = convert_dxf(data, "p.dxf", {"thickness": 5.0})
    r10 = convert_dxf(data, "p.dxf", {"thickness": 10.0})
    r7 = convert_dxf(data, "p.dxf", {"thickness": 7.0})
    assert r5.stats["tech_matched"] and r10.stats["tech_matched"] and not r7.stats["tech_matched"]
    assert not any("Tloušťka" in w for w in r5.warnings + r10.warnings)
    assert any("Tloušťka 7 mm" in w for w in r7.warnings)
    assert r10.stats["effective"]["pierce_len"] > r5.stats["effective"]["pierce_len"]
    assert "ROZMERY PLECHOVE DESKY 10.00" in r10.lst.decode("cp1250")


def test_explicit_override_beats_thickness_rule() -> None:
    r = convert_dxf(_dxf_bytes(_plate_with_hole), "p.dxf", {"thickness": 10.0, "overcut": 2.5})
    assert r.stats["effective"]["overcut"] == 2.5


# ============================================================================== nájezdy podle tloušťky (audit 17. 12.)
def _plate_with_holes(m) -> None:
    m.add_lwpolyline([(0, 0), (120, 0), (120, 80), (0, 80)], format="xy", close=True)
    m.add_circle((30, 40), 12)
    m.add_circle((90, 40), 8)
    m.add_lwpolyline([(55, 20), (70, 20), (70, 60), (55, 60)], format="xy", close=True)


@pytest.mark.parametrize("t", [2.0, 3.0, 5.0, 6.0, 7.0, 8.0, 10.0, 12.0, 15.0, 16.0, 20.0, 25.0, 30.0])
def test_full_lead_in_found_for_every_thickness(t: float) -> None:
    """Na jednoduché desce se nesmí použít nouzový nájezd (dříve u 2 mm a od 8 mm u všech kontur)."""
    res = convert_dxf(_dxf_bytes(_plate_with_holes), "plate.dxf",
                      overrides={"thickness": t, "sheet_x": 1000, "sheet_y": 500})
    assert not [w for w in res.warnings if "nouzový" in w], res.warnings


def test_unknown_thickness_uses_profile_material() -> None:
    """7 mm nemá profil -> tabulka i materiál z 8 mm (dříve St37-70, který TruTops nezná)."""
    res = convert_dxf(_dxf_bytes(_plate_with_holes), "plate.dxf", overrides={"thickness": 7.0})
    lst = res.lst.decode("cp1250") if isinstance(res.lst, bytes) else res.lst
    assert "'St37-70'" not in lst and "'St37-80'" in lst


def test_main_program_calls_parts_in_planned_order() -> None:
    """Hlavní program volá SPk v pořadí plánu – objížďky mezi kusy jsou spočítané pro toto pořadí."""
    res = convert_dxf(_dxf_bytes(_plate_with_hole), "p.dxf",
                      overrides={"quantity": 6, "sheet_x": 500, "sheet_y": 300})
    lst = res.lst.decode("cp1250") if isinstance(res.lst, bytes) else res.lst
    called = [int(k) for k in re.findall(r"^N\d+SP(\d+)\r?$", lst, re.M)]
    planned = list(dict.fromkeys(o["part"] for o in res.preview["ops"]))
    assert called == planned


# ============================================================================== audit 24. 12.
def _small_holes(m) -> None:
    m.add_lwpolyline([(0, 0), (200, 0), (200, 100), (0, 100)], format="xy", close=True)
    m.add_circle((30, 50), 5)                                                     # Ø10
    m.add_circle((80, 50), 3)                                                     # Ø6
    m.add_lwpolyline([(120, 47, 0), (170, 47, 1), (170, 53, 0), (120, 53, 1)], format="xyb", close=True)  # drážka 6


@pytest.mark.parametrize("t", [10.0, 12.0, 20.0, 30.0])
def test_small_holes_pierce_near_centre(t: float) -> None:
    """Malé díry u silného plechu: místo nouzového nájezdu (propal 0,4 mm u hrany) propal u středu."""
    res = convert_dxf(_dxf_bytes(_small_holes), "p.dxf", overrides={"thickness": t, "sheet_x": 1000, "sheet_y": 500})
    assert not [w for w in res.warnings if "nouzový" in w], res.warnings
    mg = res.stats["effective"]["margin"]
    holes = [ShPoint(30 + mg, 50 + mg).buffer(5), ShPoint(80 + mg, 50 + mg).buffer(3),
             LineString([(120 + mg, 50 + mg), (170 + mg, 50 + mg)]).buffer(3)]
    for o in res.preview["ops"]:
        if o["kind"] != "inner":
            continue
        p = ShPoint(o["pierce"])
        hole = next(h for h in holes if h.contains(p))
        depth = 5.0 if hole.area > 70 and hole.area < 80 else 3.0
        assert hole.exterior.distance(p) >= 0.7 * depth, (t, o["pierce"])   # oblouk nájezdu posune propal o poloměr


def test_zero_gap_and_margin_warn() -> None:
    res = convert_dxf(_dxf_bytes(_plate_with_hole), "p.dxf",
                      overrides={"thickness": 3, "quantity": 6, "part_gap": 0, "margin": 0,
                                 "sheet_x": 500, "sheet_y": 300})
    assert any("Mezera mezi kusy je 0 mm" in w for w in res.warnings)
    assert any("Odsazení od okraje" in w for w in res.warnings)
    ok = convert_dxf(_dxf_bytes(_plate_with_hole), "p.dxf", overrides={"thickness": 3, "quantity": 2})
    assert not any("Mezera" in w or "Odsazení" in w for w in ok.warnings)


def test_api_accepts_auto_arc_radius_of_2mm() -> None:
    from app.main import ConvertParams
    assert ConvertParams(thickness=2, arc_radius=0.15).overrides()["arc_radius"] == 0.15


def test_sheet_code_padded_like_trutops() -> None:
    res = convert_dxf(_dxf_bytes(_plate_with_hole), "p.dxf",
                      overrides={"thickness": 10, "sheet_x": 790, "sheet_y": 1610.4})
    lst = res.lst.decode("cp1250") if isinstance(res.lst, bytes) else res.lst
    assert "'ST0M1000----0790x1610'" in lst


# ============================================================================== silný plech 10–30 mm (vzory TruTops)
# t: (EINST parametry, přímka nájezdu, poloměr oblouku, předřez, příkaz po předřezu, LTT2 po přímce)
_THICK = {
    10: ("10,100", 6.0, 0.6, 0.0, None, False),
    12: ("10,110", 6.0, 0.7, 0.0, None, True),
    15: ("11,110", 7.0, 2.0, 0.0, None, True),
    16: ("11,110", 5.0, 2.0, 0.0, None, True),
    18: ("11,110", 6.0, 2.0, 0.0, None, True),
    20: ("11,110", 8.0, 2.0, 6.0, "0,110", True),
    25: ("11,110", 15.0, 3.0, 8.0, "0,110", True),
    30: ("11,110", 15.0, 3.0, 8.0, "0,100", False),
}


def _big_plate(m) -> None:
    m.add_lwpolyline([(0, 0), (300, 0), (300, 200), (0, 200)], format="xy", close=True)
    m.add_circle((60, 100), 25)
    m.add_lwpolyline([(200, 50), (260, 50), (260, 150), (200, 150)], format="xy", close=True)


@pytest.mark.parametrize("t", sorted(_THICK))
def test_thick_plate_process_like_trutops(t: int) -> None:
    """Každá kontura: ABDAMPFEN po nájezdu a kontuře -> návrat na propal -> EINST/SCHN [-> předřez tam a zpět
    -> TC_LASER_ON(5,…)] -> kompenzace -> přímka -> [LTT2] -> oblouk -> kontura -> SCHNEIDENENDE, bez přesahu."""
    ein, line, radius, precut, after, ltt2 = _THICK[t]
    res = convert_dxf(_dxf_bytes(_big_plate), "p.dxf", overrides={"thickness": float(t), "sheet_x": 1000, "sheet_y": 500})
    assert res.stats["tech_matched"] and not res.warnings, res.warnings
    lst = res.lst.decode("cp1250")
    tab = res.stats["effective"] and re.search(r'TC_LASER_ON\(1,"([^"]+)"', lst).group(1)
    sp = [re.sub(r"^N\d+", "", l) for l in extract_program(lst, "SP1")]
    blocks = "\n".join(sp).split(";(CISLO OBRYSU:")[1:]
    assert len(blocks) == 3
    for b in blocks:
        rows = b.split("\n")[1:]
        cmds = [r for r in rows if r.startswith(("TC_", "F"))]
        exp = [f'TC_LASER_ON(11,"{tab}",0,400);ABDAMPFEN_SprintLine', "TC_LASER_OFF(3);ABDAMPFEN-ENDE_SprintLine",
               f'TC_LASER_ON(1,"{tab}",{ein});EINST/SCHN']
        if precut:
            exp += ["F282000;VORSCHNITT", f'TC_LASER_ON(5,"{tab}",{after})']
        exp += ["TC_LASERCORR_ON(T_LEFT)"]
        if ltt2:
            exp += [f'TC_LASER_ON(5,"{tab}",0,100);LTT2']
        exp += ["TC_LASER_OFF(1);SCHNEIDENENDE"]
        assert cmds == exp, (t, cmds)
    # geometrie: přímka nájezdu, poloměr oblouku, předřez, žádný přesah ani výjezd
    blocks_nc = run_nc(extract_program(lst, "SP1"), (0.0, 0.0))
    for blk in blocks_nc:
        cut = blk.cut_moves
        first = next(i for i, m in enumerate(cut) if m.tech == 1)
        moves = cut[first:]
        if precut:
            assert math.dist(moves[0].p0, moves[0].p1) == pytest.approx(precut, abs=2e-3)
            assert moves[1].p1 == pytest.approx(moves[0].p0, abs=2e-3)
            moves = moves[2:]
        assert math.dist(moves[0].p0, moves[0].p1) == pytest.approx(line, abs=2e-3)
        arc = next(m for m in moves if m.center)
        assert math.dist(arc.p0, arc.center) == pytest.approx(radius, abs=2e-3)
        assert moves[-1].p1 == pytest.approx(arc.p1, abs=2e-3)          # konec řezu = začátek kontury


# ============================================================================== oprava kresby a jednotky
def _plan_ops(content: bytes, over):
    from app.chain import build_contours
    cfg = DEFAULT_SETTINGS.with_overrides(over)
    cs, _o, _s, _b, _w = build_contours(read_dxf(content).segs, cfg.join_tol, cfg.repair_gap, cfg.gap_mode == "bridge")
    return plan_cutting(cs, cfg).operations


def _ring_with_gaps(m) -> None:
    """Obrys 200×100 a díra R30 rozdělená na 4 oblouky s mezerami 1 mm + 4 radiální čárky dovnitř."""
    m.add_lwpolyline([(0, 0), (200, 0), (200, 100), (0, 100)], format="xy", close=True)
    c, r = (60.0, 50.0), 30.0
    gap = math.degrees(1.0 / r)
    for k in range(4):
        a0 = k * 90 + gap / 2
        a1 = (k + 1) * 90 - gap / 2
        m.add_arc(c, r, a0, a1)
        a = math.radians(a0)
        m.add_line((c[0] + r * math.cos(a), c[1] + r * math.sin(a)),
                   (c[0] + (r - 8) * math.cos(a), c[1] + (r - 8) * math.sin(a)))


def test_small_gaps_are_kept_as_bridges_by_default() -> None:
    r = convert_dxf(_dxf_bytes(_ring_with_gaps), "ring.dxf", {"thickness": 5})
    assert r.stats["holes"] == 1 and r.stats["outlines"] == 1
    assert any("Nalezeno 4 můstků" in w for w in r.warnings)
    assert any("přečnívajících" in w for w in r.warnings)
    pieces = [o for o in r.preview["ops"] if o["kind"] == "inner"]
    assert len(pieces) == 4                      # 4 úseky, každý s vlastním propalem
    plan_ops = _plan_ops(_dxf_bytes(_ring_with_gaps), {"thickness": 5})
    inner = [o for o in plan_ops if o.kind == "inner"]
    assert all(not o.overcut and o.exit_arc is None for o in inner)   # přesah by přepálil můstek
    c = (60.0 + 0, 50.0)
    for o in inner:                              # úsek končí 0,5 mm před středem mezery (mezera 1 mm)
        assert not any(sg.bridge for sg in o.contour.segs)
    # mezi koncem úseku a začátkem dalšího zůstává mezera 1 mm
    ends = sorted(o.contour.segs[-1].p1 for o in inner)
    starts = sorted(o.contour.segs[0].p0 for o in inner)
    gaps = [min(math.dist(e, s_) for s_ in starts) for e in ends]
    assert all(abs(g - 1.0) < 0.05 for g in gaps)


def test_small_gaps_can_be_joined() -> None:
    r = convert_dxf(_dxf_bytes(_ring_with_gaps), "ring.dxf", {"thickness": 5, "gap_mode": "join"})
    assert r.stats["holes"] == 1
    assert any("Opraveno 4 mezer" in w for w in r.warnings)
    assert len([o for o in r.preview["ops"] if o["kind"] == "inner"]) == 1


def test_gap_repair_can_be_disabled() -> None:
    r = convert_dxf(_dxf_bytes(_ring_with_gaps), "ring.dxf", {"thickness": 5, "repair_gap": 0})
    assert r.stats["holes"] == 0
    assert any("otevřených řetězců" in w for w in r.warnings)


def test_large_gap_is_not_bridged() -> None:
    def build(m):
        m.add_lwpolyline([(0, 0), (200, 0), (200, 100), (0, 100)], format="xy", close=True)
        m.add_line((50, 20), (90, 20))
        m.add_line((90, 20), (90, 60))
        m.add_line((90, 60), (50, 60))
        m.add_line((50, 60), (50, 25))          # mezera 5 mm > 2 mm

    r = convert_dxf(_dxf_bytes(build), "gap.dxf", {"thickness": 5})
    assert r.stats["holes"] == 0
    assert any("otevřených řetězců" in w for w in r.warnings)


def test_units_are_always_millimetres() -> None:
    def build(m):
        m.add_lwpolyline([(0, 0), (100, 0), (100, 60), (0, 60)], format="xy", close=True)

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6             # metry – přesto se bere jako mm
    build(doc.modelspace())
    buf = io.StringIO()
    doc.write(buf)
    dxf = read_dxf(buf.getvalue().encode("cp1252"))
    assert not dxf.warnings
    xs = [p for s in dxf.segs for p in (s.p0[0], s.p1[0])]
    assert max(xs) - min(xs) == pytest.approx(100)


# ============================================================================== více DXF na jedné tabuli
def _rect(w, h):
    return lambda m: m.add_lwpolyline([(0, 0), (w, 0), (w, h), (0, h)], format="xy", close=True)


def test_many_dxf_on_one_sheet_and_shortfall_reported() -> None:
    from app.pipeline import convert_many
    files = [("A.dxf", _dxf_bytes(_rect(1000, 500)), 2), ("B.dxf", _dxf_bytes(_plate_with_hole), 3),
             ("C.dxf", _dxf_bytes(_rect(3000, 900)), 2)]
    r = convert_many(files, {"thickness": 5, "sheet_x": 3650, "sheet_y": 1500})
    placed = {f["name"]: f["placed"] for f in r.stats["files"]}
    assert placed["C.dxf"] == 1 and placed["A.dxf"] >= 1
    assert r.warnings[0].startswith("Na tabuli se vešlo jen")
    text = r.lst.decode("cp1250")
    assert "'A'" in text and "'C'" in text                      # druhy dílů v PARTS_IN_PROGRAM
    n = r.stats["copies"]
    assert text.count("TC_PART_END(") == n + 1                  # každý kus + konec (-1)
    # kusy se nepřekrývají
    parts = r.preview["parts"]
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            a, b = parts[i], parts[j]
            assert (a["x"] + a["w"] <= b["x"] + 1e-6 or b["x"] + b["w"] <= a["x"] + 1e-6
                    or a["y"] + a["h"] <= b["y"] + 1e-6 or b["y"] + b["h"] <= a["y"] + 1e-6)


def test_shelf_pack_keeps_margin_and_gap() -> None:
    from app.layout import shelf_pack
    out = shelf_pack([(100, 50, 5), (200, 80, 1)], 400, 300, 10, 5)
    assert len(out) == 6
    for i, x, y in out:
        w, h = [(100, 50), (200, 80)][i]
        assert x >= 10 and y >= 10 and x + w <= 390 and y + h <= 290


def test_program_name_contains_thickness_and_fits_24_chars() -> None:
    from app.pipeline import _program_name
    assert _program_name("J0210_10", 12, "_1", "_MIX")[1] == "J0210_10_MIX_12MM_1"
    assert _program_name("PEW00265", 1.5, "_1")[1] == "PEW00265_1_5MM_1"
    job, prog = _program_name("EH0034001_OH_TR2_LONGNAME", 15, "_1", "_MIX")
    assert len(prog) <= 24 and prog.endswith("_MIX_15MM_1")
    r = convert_dxf(_dxf_bytes(_plate_with_hole), "Plech.dxf", {"thickness": 8})
    assert r.filename == "PLECH_8MM_1.LST"


def _loop_lines(lst: str) -> int:
    return len(re.findall(r"G03X-?2\.071Y-?2\.071[IJ]-?2\.071", lst))


def test_corner_loops_on_thick_outer_right_angles_only() -> None:
    """Jako TruTops od 12 mm: smyčka L = 2,071 mm (oblouk 270° do odpadu) na každém pravém úhlu obrysu, díry bez smyček."""
    def build(m):
        m.add_lwpolyline([(0, 0), (300, 0), (300, 200), (0, 200)], format="xy", close=True)
        m.add_lwpolyline([(100, 60), (200, 60), (200, 140), (100, 140)], format="xy", close=True)   # díra s rohy
    data = _dxf_bytes(build)
    thick = convert_dxf(data, "r.dxf", {"thickness": 20, "quantity": 1}).lst.decode("cp1250")
    n = _loop_lines(thick)
    assert n == 8               # 4 rohy obrysu × 2 průchody (odpaření + řez); díra žádné
    off = convert_dxf(data, "r.dxf", {"thickness": 20, "quantity": 1, "corner_loops": False}).lst.decode("cp1250")
    assert _loop_lines(off) == 0
    thin = convert_dxf(data, "r.dxf", {"thickness": 5, "quantity": 1}).lst.decode("cp1250")
    assert _loop_lines(thin) == 0


def test_default_spacing_follows_trutops_and_lead_reach() -> None:
    from app.config import thickness_rules
    for t, gap in ((2, 10), (5, 10), (8, 12), (10, 12), (12, 12), (20, 18), (30, 30)):
        r = thickness_rules(t)
        assert r["margin"] == 10.0
        assert r["part_gap"] == gap
        # nájezd i s odstupem propalu se do mezery vejde
        assert r["pierce_len"] + r["approach_len"] + r["arc_radius"] + r["pierce_clearance"] <= r["part_gap"] + 1e-9


def test_rotates_part_when_more_pieces_fit() -> None:
    data = _dxf_bytes(lambda m: m.add_lwpolyline([(0, 0), (200, 0), (200, 900), (0, 900)], format="xy", close=True))
    with pytest.raises(ConversionError):
        convert_dxf(data, "t.dxf", {"thickness": 10, "quantity": 16, "sheet_x": 3000, "sheet_y": 1500,
                                    "rotate_parts": False})
    r = convert_dxf(data, "t.dxf", {"thickness": 10, "quantity": 16, "sheet_x": 3000, "sheet_y": 1500})
    assert (r.stats["part_w_mm"], r.stats["part_h_mm"]) == (900.0, 200.0)
    assert any("otočený o 90°" in w for w in r.warnings)
    assert r.stats["crossing_moves"] == 0


def test_maxrects_puts_low_parts_beside_tall_ones() -> None:
    from app.layout import maxrects_pack
    sizes = [(300.0, 400.0, 1), (300.0, 100.0, 4)]
    placed = maxrects_pack(sizes, 1000, 1000, 10, 10, [0, 1])
    assert len(placed) == 5
    tops = [y + sizes[i][1] for i, _x, y in placed]
    assert max(tops) <= 10 + 400 + 1e-6          # nízké díly vedle vysokého, ne v další řadě
    # žádné překrytí (s mezerou)
    rects = [(x, y, x + sizes[i][0], y + sizes[i][1]) for i, x, y in placed]
    for a, b in itertools.combinations(rects, 2):
        assert a[2] + 10 <= b[0] + 1e-6 or b[2] + 10 <= a[0] + 1e-6 or a[3] + 10 <= b[1] + 1e-6 or b[3] + 10 <= a[1] + 1e-6


def test_tiny_debris_lines_do_not_crash() -> None:
    """Úsečka kratší než tolerance spojení (zbytek po rozložení SPLINE) se vynechá, převod nespadne (chyba 500)."""
    def build(m):
        m.add_lwpolyline([(0, 0), (60, 0), (60, 60), (0, 60)], format="xy", close=True)
        m.add_line((20, 20), (20.0015, 20.003))           # 0,003 mm
        m.add_line((20.0015, 20.003), (20.003, 20.006))
        m.add_lwpolyline([(10, 30), (14, 30), (14, 31), (10, 31)], format="xy", close=True)   # úzká díra 1 mm
    r = convert_dxf(_dxf_bytes(build), "d.dxf", {"thickness": 2, "quantity": 3})
    assert any("drobných úlomků" in w for w in r.warnings)
    assert not any("nouzový" in w for w in r.warnings)
    assert r.stats["holes"] == 3            # 1 díra × 3 kusy
