"""Testy proti vzorovému programu stroje (tests/data/sample_12603551.LST + PEW00265.dxf).

Nevyžadují ``ezdxf`` ani ``shapely`` – ověřují část, která je čistě matematická:
spojování kontur, orientaci, geometrii nájezdu a přesný tvar NC řádků i celý LST writer.
Plánovač (shapely) a čtení DXF (ezdxf) pokrývají ``test_pipeline.py`` / ``test_api.py``.
"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pytest

from app.chain import chain_segments
from app.config import DEFAULT_SETTINGS
from app.geometry import Contour, Point, dist
from app.leadin import make_exit_arc, make_lead_in
from app.lst_writer import NcText, build_lst, emit_operation
from app.models import JobMeta, Operation, Plan
from tests.minidxf import read_segments
from tests.nc_interp import Block, arc_radius_error, extract_program, run_nc

DATA = Path(__file__).parent / "data"
LEAD = DEFAULT_SETTINGS.lead
TECH = DEFAULT_SETTINGS.tech
FIRST_PIERCE = (159.789, 785.821)        # absolutní poloha prvního propalu ve vzorku (HP: N200)
NUM_TOL = 0.0025                         # tolerance jednoho slova v NC [mm] (zaokrouhlení na 0,001)


# ============================================================================== pomocné funkce
def _strip_n(line: str) -> str:
    return re.sub(r"^N\d+\s?", "", line)


def _locate(contour: Contour, p: Point) -> Tuple[float, int, float]:
    """(vzdálenost, index prvku, parametr t) nejbližšího bodu kontury k bodu p."""
    best = (math.inf, 0, 0.0)
    for k, s in enumerate(contour.segs):
        if s.is_arc:
            assert s.c is not None
            ang = math.atan2(p[1] - s.c[1], p[0] - s.c[0])
            rel = ((ang - s.a0) * (1.0 if s.sweep > 0 else -1.0)) % (2 * math.pi)
            if rel <= abs(s.sweep):
                d, t = abs(dist(p, s.c) - s.r), rel / abs(s.sweep)
            else:
                d0, d1 = dist(p, s.p0), dist(p, s.p1)
                d, t = (d0, 0.0) if d0 < d1 else (d1, 1.0)
        else:
            vx, vy = s.p1[0] - s.p0[0], s.p1[1] - s.p0[1]
            l2 = vx * vx + vy * vy
            t = max(0.0, min(1.0, ((p[0] - s.p0[0]) * vx + (p[1] - s.p0[1]) * vy) / l2))
            d = dist(p, (s.p0[0] + vx * t, s.p0[1] + vy * t))
        if d < best[0]:
            best = (d, k, t)
    return best


def _inside(p: Point, ring: List[Point]) -> bool:
    x, y = p
    res = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            res = not res
        j = i
    return res


def _words(line: str) -> Optional[List[Tuple[str, float]]]:
    """Pohybový řádek -> [(písmeno, hodnota)], jinak None (řádek se pak porovnává textově)."""
    if not re.fullmatch(r"(G0[123])?([XYIJ]-?\d+\.\d+)*", line) or not line:
        return None
    out: List[Tuple[str, float]] = []
    g = re.match(r"G0([123])", line)
    if g:
        out.append(("G", float(g.group(1))))
    out += [(m.group(1), float(m.group(2))) for m in re.finditer(r"([XYIJ])(-?\d+\.\d+)", line)]
    return out


def _same_line(a: str, b: str) -> bool:
    wa, wb = _words(a), _words(b)
    if wa is None or wb is None:
        return a == b
    return len(wa) == len(wb) and all(
        x[0] == y[0] and abs(x[1] - y[1]) <= (0 if x[0] == "G" else NUM_TOL) for x, y in zip(wa, wb)
    )


# ============================================================================== fixtury
class Ref:
    """Vzorový program rozebraný na kontury a odpovídající kontury z DXF (v souřadnicích tabule)."""

    def __init__(self) -> None:
        text = (DATA / "sample_12603551.LST").read_bytes().decode("utf-8", errors="replace")
        self.sp1 = extract_program(text, "SP1")
        self.blocks: List[Block] = run_nc(self.sp1, FIRST_PIERCE)
        # řádky NC jednotlivých kontur: od TC_LASER_ON(9 po TC_LASER_OFF (včetně)
        self.chunks: List[List[str]] = []
        cur: Optional[List[str]] = None
        for raw in self.sp1:
            body = _strip_n(raw)
            if re.match(r";\(C.SLO OBRYSU:\d+\)", body):
                cur = []
                self.chunks.append(cur)
            elif cur is not None and (cur or body.startswith("TC_LASER_ON(9")):
                cur.append(body)
                if body.startswith("TC_LASER_OFF"):
                    cur = None

        segs = read_segments(DATA / "PEW00265.dxf")
        self.contours, self.open_chains, self.chain_warnings = chain_segments(segs, DEFAULT_SETTINGS.join_tol)
        pts = [p for c in self.contours for p in c.ring(0.01)]
        self.dx = 10.0 - min(p[0] for p in pts)       # díl je na tabuli odsazen o 10 / 10 mm
        self.dy = 10.0 - min(p[1] for p in pts)
        self.sheet = [c.translated(self.dx, self.dy) for c in self.contours]
        self._rings = [c.ring(0.05) for c in self.sheet]

    # ---- jedna referenční kontura -> orientovaná kontura začínající v bodě S + nájezd
    def match(self, b: Block):
        cut = b.cut_moves
        arc = cut[2]
        assert arc.g == "G03" and arc.center is not None
        s_pt = arc.p1
        r = dist(s_pt, arc.center)
        tvec = (-(s_pt[1] - arc.center[1]) / r, (s_pt[0] - arc.center[0]) / r)    # směr jízdy v S (CCW)
        best = None
        for idx, c in enumerate(self.sheet):
            for cc in (c, c.reversed()):
                d, k, t = _locate(cc, s_pt)
                if best is not None and d >= best[0]:
                    continue
                tg = cc.segs[k].tangent_at(t)
                if tg[0] * tvec[0] + tg[1] * tvec[1] > 0.9:
                    best = (d, idx, cc, k, t)
        assert best is not None and best[0] < 0.005, f"kontura {b.number}: bod S nenalezen v DXF"
        _, idx, cc, k, t = best
        contour = cc.rotated(k, t)
        # Parametry nájezdu se berou z reference (délky, poloměr, náklon přímky), aby test ověřoval
        # matematiku make_lead_in a formát NC, ne naši volbu strategie (kolmý nájezd, oblouk 90°).
        l1, l2 = cut[0], cut[1]
        heading_line = math.atan2(l1.p1[1] - l1.p0[1], l1.p1[0] - l1.p0[0])
        tg = contour.segs[0].tangent_at(0.0)
        angle = (math.atan2(tg[1], tg[0]) - heading_line) % (2 * math.pi)
        lead = make_lead_in(contour.start, tg, dist(l1.p0, l1.p1), dist(l2.p0, l2.p1), r, angle)
        return idx, contour, lead

    def depth(self, idx: int, p: Point) -> int:
        return sum(1 for j, ring in enumerate(self._rings) if j != idx and _inside(p, ring))


@pytest.fixture(scope="module")
def ref() -> Ref:
    return Ref()


@pytest.fixture(scope="module")
def matched(ref: Ref) -> Dict[int, tuple]:
    return {b.number: ref.match(b) for b in ref.blocks}


# ============================================================================== kontury
def test_chain_finds_all_reference_contours(ref: Ref) -> None:
    assert not ref.open_chains
    assert len(ref.contours) == len(ref.blocks) == 162
    assert sum(c.is_circle for c in ref.contours) == 124
    circles = {(round(c.segs[0].c[0], 2), round(c.segs[0].c[1], 2), round(c.segs[0].r, 2))
               for c in ref.sheet if c.is_circle}
    ref_circles = set()
    for b in ref.blocks:
        for m in b.cut_moves:
            if m.g in ("G02", "G03") and dist(m.p0, m.p1) < 1e-6:
                ref_circles.add((round(m.center[0], 2), round(m.center[1], 2), round(dist(m.p0, m.center), 2)))
    assert circles == ref_circles


def test_part_offset_matches_reference_position(ref: Ref) -> None:
    # PARTS_IN_PROGRAM_POS ve vzorku: díl na tabuli v bodě (10; 10), rozměr 3593 × 797,972
    pts = [p for c in ref.sheet for p in c.ring(0.01)]
    assert min(p[0] for p in pts) == pytest.approx(10.0, abs=1e-6)
    assert max(p[0] for p in pts) - min(p[0] for p in pts) == pytest.approx(3593.0, abs=0.01)
    assert max(p[1] for p in pts) - min(p[1] for p in pts) == pytest.approx(797.972, abs=0.01)


def test_orientation_rule_matches_reference(ref: Ref, matched: Dict[int, tuple]) -> None:
    """Lichá hloubka zanoření = díra = CCW (G03); sudá = obrys = CW (G02) – jako ve vzorku."""
    outer = 0
    for n, (idx, contour, _lead) in matched.items():
        depth = ref.depth(idx, contour.start)
        outer += depth == 0
        assert (contour.signed_area() > 0) == (depth % 2 == 1), f"kontura {n}, hloubka {depth}"
    assert outer == 1


# ============================================================================== nájezd
def test_reference_lead_in_constants(ref: Ref) -> None:
    """Co vzorek skutečně obsahuje: 150× nájezd 5,7 + 0,3 mm, 12× zkrácený 4,88 + 0,26 mm, R0,8, G03."""
    full = short = 0
    for b in ref.blocks:
        l1, l2, arc = b.cut_moves[:3]
        pl, al = dist(l1.p0, l1.p1), dist(l2.p0, l2.p1)
        if abs(pl - LEAD.pierce_len) < 0.004 and abs(al - LEAD.approach_len) < 0.004:
            full += 1
        elif abs(pl - 4.88) < 0.004 and abs(al - 0.26) < 0.004:
            short += 1
        else:
            pytest.fail(f"kontura {b.number}: neznámá varianta nájezdu {pl:.3f} + {al:.3f}")
        assert dist(arc.p0, arc.center) == pytest.approx(LEAD.arc_radius, abs=0.004), b.number
        assert arc.g == "G03"
        assert (l1.tech, l2.tech) == (9, 11)
    assert (full, short) == (150, 12)


def test_default_lead_variants_contain_reference_variants() -> None:
    v = LEAD.variants()
    assert v[0] == (LEAD.pierce_len, LEAD.approach_len, LEAD.arc_radius)
    assert any(abs(p - 4.88) < 0.01 and abs(a - 0.26) < 0.01 for p, a, _ in v)


def test_make_lead_in_reproduces_reference_pierce_points(ref: Ref, matched: Dict[int, tuple]) -> None:
    for b in ref.blocks:
        _idx, _contour, lead = matched[b.number]
        assert dist(lead.pierce, b.cut_moves[0].p0) < 0.004, f"kontura {b.number}"


# ============================================================================== formát NC
def _operation(number: int, contour: Contour, lead, travel: List[Point], overcut=None, exit_arc=None) -> Operation:
    overcut = overcut or []
    end = exit_arc.p1 if exit_arc is not None else (overcut[-1].p1 if overcut else contour.segs[-1].p1)
    return Operation(number=number, contour_id=number - 1, kind="inner", depth=1, contour=contour,
                     lead_in=lead, overcut=overcut, exit_arc=exit_arc, travel=travel,
                     start=contour.start, end=end)


def _ref_path_points(b: Block, step: float = 0.5) -> List[Point]:
    """Body řezné dráhy vzorku po nájezdu (úsečky i oblouky vzorkované po ``step`` mm)."""
    pts: List[Point] = []
    for m in b.cut_moves[3:]:
        if m.g == "G01":
            n = max(1, int(dist(m.p0, m.p1) / step))
            pts += [(m.p0[0] + (m.p1[0] - m.p0[0]) * k / n, m.p0[1] + (m.p1[1] - m.p0[1]) * k / n)
                    for k in range(n + 1)]
        else:
            assert m.center is not None
            r = dist(m.p0, m.center)
            a0 = math.atan2(m.p0[1] - m.center[1], m.p0[0] - m.center[0])
            a1 = math.atan2(m.p1[1] - m.center[1], m.p1[0] - m.center[0])
            sw = (a1 - a0) % (2 * math.pi) if m.g == "G03" else -((a0 - a1) % (2 * math.pi))
            if dist(m.p0, m.p1) < 1e-6:
                sw = 2 * math.pi if m.g == "G03" else -2 * math.pi
            n = max(2, int(abs(sw) * r / step))
            pts += [(m.center[0] + r * math.cos(a0 + sw * k / n), m.center[1] + r * math.sin(a0 + sw * k / n))
                    for k in range(n + 1)]
    return pts


def test_nc_lines_match_reference(ref: Ref, matched: Dict[int, tuple]) -> None:
    """Řádky NC (G-kódy, přírůstky, I/J, modální vynechávání) musí odpovídat vzorku.

    TruTops zaobluje ostré rohy malými oblouky (R≈0,4 mm) – DXF má ostré rohy, takže u kontur
    s rohy má vzorek navíc řádky. U nich se kontroluje, že vzorek leží do 0,25 mm od nominální
    kontury z DXF (= totéž pálí). Všechny ostatní kontury musí být řádek po řádku shodné.
    """
    exact = rounded = 0
    for b, chunk in zip(ref.blocks, ref.chunks):
        _idx, contour, lead = matched[b.number]
        nc = NcText(start=b.cut_moves[0].p0)
        emit_operation(nc, _operation(b.number, contour, lead, [lead.pierce]), first=True, tech=TECH)
        ours = [_strip_n(x) for x in nc.lines][1:]          # bez komentáře ;(CISLO OBRYSU:n)
        if len(ours) == len(chunk):
            for a, r in zip(ours, chunk):
                assert _same_line(a, r), f"kontura {b.number}: '{a}' != '{r}'"
            exact += 1
            continue
        assert len(chunk) > len(ours), f"kontura {b.number}: vzorek má méně řádků než my"
        worst = max(_locate(contour, p)[0] for p in _ref_path_points(b))
        assert worst < 0.25, f"kontura {b.number}: vzorek se odchyluje od DXF o {worst:.3f} mm"
        rounded += 1
    assert exact >= 124 and exact + rounded == 162, (exact, rounded)


def test_total_cut_length_close_to_reference(ref: Ref, matched: Dict[int, tuple]) -> None:
    """Délka řezu ve vzorku (PARTS_IN_PROGRAM 19300.44 mm = součet drah v NC).

    Z DXF s ostrými rohy vyjde o pár mm víc (zaoblený roh je kratší než ostrý).
    """
    total = 0.0
    for b in ref.blocks:
        _idx, contour, lead = matched[b.number]
        total += contour.length + sum(s.length for s in lead.segs)
    assert 0.0 <= total - 19300.44 <= 5.0, total


# ============================================================================== celý LST writer
def _replay_plan(ref: Ref, matched: Dict[int, tuple], overcut: bool) -> Plan:
    ops: List[Operation] = []
    prev_end: Optional[Point] = None
    for b in ref.blocks:
        _idx, contour, lead = matched[b.number]
        oc = contour.prefix(LEAD.overcut) if overcut else []
        ex = None
        if overcut:
            q, h = oc[-1].p1, oc[-1].tangent_at(1.0)
            ex = make_exit_arc(q, h, LEAD.out_arc_radius, math.radians(LEAD.out_arc_angle_deg))
        travel = [lead.pierce] if prev_end is None else [prev_end, lead.pierce]
        op = _operation(b.number, contour, lead, travel, oc, ex)
        ops.append(op)
        prev_end = op.end
    return Plan(operations=ops, sheet_x=3650.0, sheet_y=1500.0, part_x=10.0, part_y=10.0, part_w=3593.0,
                part_h=797.972, part_area=2671366.02, centroid=(1735.96, 411.60))


META = JobMeta(job="PEW00265", part_id="PEW00265", program_name="PEW00265_1",
               date="10.11.2026", time_hms="06:21:00", repeats=1)


def test_build_lst_structure(ref: Ref, matched: Dict[int, tuple]) -> None:
    plan = _replay_plan(ref, matched, overcut=True)
    data, times = build_lst(plan, META, DEFAULT_SETTINGS)
    assert b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")
    text = data.decode("cp1250")
    assert "{{" not in text and "}}" not in text
    for section in ("BEGIN_SHEET_TECH", "BEGIN_LTT_STAMM", "BEGIN_PARTS_IN_PROGRAM", "BEGIN_LEAD_IN",
                    "BEGIN_PROGRAMM", "BEGIN_CONSUMPTION_TIMES"):
        assert section in text
    assert text.count("\nBD\r") + text.count("BD\r\nSET_METRIC") >= 2 or text.count("SET_METRIC") == 2
    assert "DA,'SP1','UP'" in text and "DA,'PEW00265_1','HP'" in text
    assert times["total_s"] > 0


def test_generated_nc_roundtrip(ref: Ref, matched: Dict[int, tuple]) -> None:
    """Vygenerovaný LST znovu přečteme interpretem: poloha, poloměry oblouků, výjezd."""
    plan = _replay_plan(ref, matched, overcut=True)
    data, _ = build_lst(plan, META, DEFAULT_SETTINGS)
    text = data.decode("cp1250")
    sp1 = extract_program(text, "SP1")
    blocks = run_nc(sp1, plan.operations[0].pierce)
    assert len(blocks) == 162
    for op, blk in zip(plan.operations, blocks):
        cut = blk.cut_moves
        assert cut, f"kontura {op.number}: žádné řezné pohyby"
        assert dist(cut[0].p0, op.pierce) < 0.003
        assert dist(cut[-1].p1, op.end) < 0.003, f"kontura {op.number}: konec řezu mimo plán"
        for m in cut:
            if m.g in ("G02", "G03") and dist(m.p0, m.p1) > 1e-6:
                assert arc_radius_error(m) < 0.005, f"kontura {op.number}: chyba poloměru oblouku"


def test_absolute_positions_do_not_drift(ref: Ref, matched: Dict[int, tuple]) -> None:
    """Přírůstky se počítají ze zaokrouhlených absolutních poloh – po 162 konturách nesmí vzniknout drift."""
    plan = _replay_plan(ref, matched, overcut=True)
    data, _ = build_lst(plan, META, DEFAULT_SETTINGS)
    sp1 = extract_program(data.decode("cp1250"), "SP1")
    blocks = run_nc(sp1, plan.operations[0].pierce)
    for op, blk in zip(plan.operations, blocks):
        assert dist(blk.moves[-1].p1, op.end) < 0.002, f"kontura {op.number}"
