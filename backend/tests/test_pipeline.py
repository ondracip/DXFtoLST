"""Integrační testy celého řetězce DXF -> plán -> LST.

Vyžadují ``ezdxf`` a ``shapely`` (viz requirements.txt); bez nich se celý soubor přeskočí.
Ověřují přesně to, co zadání požaduje: díry před obrysem, nájezd z odpadu, přesah (overcut)
a přejezdy mimo už vyříznuté díry.
"""
from __future__ import annotations

import io
import math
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
    assert parts == sorted(parts) and set(parts) == set(range(1, 7))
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


def test_thickness_changes_lead_in_and_warns_when_not_5mm() -> None:
    data = _dxf_bytes(_plate_with_hole)
    r5 = convert_dxf(data, "p.dxf", {"thickness": 5.0})
    r10 = convert_dxf(data, "p.dxf", {"thickness": 10.0})
    assert r5.stats["tech_matched"] and not r10.stats["tech_matched"]
    assert not any("Tloušťka" in w for w in r5.warnings)
    assert any("Tloušťka 10 mm" in w for w in r10.warnings)
    assert r10.stats["effective"]["pierce_len"] > r5.stats["effective"]["pierce_len"]
    assert "ROZMERY PLECHOVE DESKY 10.00" in r10.lst.decode("cp1250")


def test_explicit_override_beats_thickness_rule() -> None:
    r = convert_dxf(_dxf_bytes(_plate_with_hole), "p.dxf", {"thickness": 10.0, "overcut": 2.5})
    assert r.stats["effective"]["overcut"] == 2.5
