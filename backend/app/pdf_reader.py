"""Čáry z vektorového PDF (výkres vytištěný z CADu) -> uzavřené díly, ze kterých si uživatel vybere.

Bere se přímo geometrie v PDF, nic se neodhaduje z obrázku. Sken nebo fotka v PDF čáry nemá -> srozumitelná chyba.

Postup: čáry se rozdělí podle tloušťky pera (obrys bývá silnější než kóty a osy), čárkované se vynechají,
v každé skupině se spojí do uzavřených kontur a ty se podle zanoření složí na díly (obrys + otvory).
Rámeček a rohové razítko se poznají podle velikosti a polohy vůči stránce.

Gravírování: žluté čáry, nebo výkres s legendou „GRAVÍROVAT / PÁLIT“ (pak se pálí jen obrys). Otevřené čáry uvnitř dílu
se předají jako ``marks``; co z nich a z uzavřených kontur se bude gravírovat, může uživatel v náhledu změnit.
"""
from __future__ import annotations

import io
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LTContainer, LTCurve, LTImage
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from shapely.geometry import LineString, Point as ShPoint, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

from .chain import build_contours
from .geometry import Point, Seg, dist
from .topology import build_topology
from .vector_text import line_arrows, read_rows

PT = 25.4 / 72.0            # bod PDF -> mm na papíře
TOL = 0.03                  # [mm na papíře] spojení konců čar; PDF má souřadnice zaokrouhlené
GAP = 0.12                  # [mm na papíře] větší nepřesnost v napojení čar
ARC_TOL = 0.012             # [mm na papíře] odchylka při rozpoznání oblouku
MAX_PAGES = 20
MAX_SEGS = 60_000
MAX_PARTS = 40
MARKED_PARTS = 6            # u kolika nejpravděpodobnějších dílů se hledají čáry ke gravírování (je to pomalé)
TWO_PI = 2 * math.pi


class PdfError(Exception):
    """PDF nejde použít jako výkres (sken, heslo, poškozený soubor)."""


class PdfScan(PdfError):
    """V PDF je jen obrázek; frontend si řekne o jeho převod a přečte ho jako TIF."""


# --- oblouky ------------------------------------------------------------------------------------------------------

def _circle3(a: Point, b: Point, c: Point) -> Optional[Tuple[Point, float]]:
    ax, ay, bx, by, cx, cy = *a, *b, *c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9:
        return None
    a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
    m = ((a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d, (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d)
    return m, dist(m, a)


def _bezier(p: List[Point], t: float) -> Point:
    u = 1 - t
    k = (u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t)
    return sum(a * q[0] for a, q in zip(k, p)), sum(a * q[1] for a, q in zip(k, p))


def _arc_through(pts: List[Point], tol: float) -> Optional[Seg]:
    """Oblouk procházející body (start = první, konec = poslední); None, když na jedné kružnici neleží."""
    fit = _circle3(pts[0], pts[len(pts) // 2], pts[-1])
    if fit is None or fit[1] > 5000:
        return None
    c, r = fit
    if any(abs(dist(c, p) - r) > tol for p in pts):
        return None
    ang = [math.atan2(p[1] - c[1], p[0] - c[0]) for p in pts]
    steps = [(b - a + math.pi) % TWO_PI - math.pi for a, b in zip(ang, ang[1:])]
    if not (all(s > 0 for s in steps) or all(s < 0 for s in steps)) or abs(sum(steps)) > TWO_PI + 1e-6:
        return None
    return Seg.arc(c, r, ang[0], sum(steps))


def _curve(p: List[Point]) -> List[Seg]:
    pts = [_bezier(p, i / 8) for i in range(9)]
    if dist(pts[0], pts[-1]) < 1e-6 and max(dist(pts[0], q) for q in pts) < 1e-3:
        return []
    chord = Seg.line(pts[0], pts[-1])
    if chord.length > 1e-6:
        (x0, y0), (x1, y1) = pts[0], pts[-1]
        if max(abs((x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)) / chord.length for x, y in pts) < 0.002:
            return [chord]
    arc = _arc_through(pts, ARC_TOL)
    if arc is not None:
        return [arc]
    fine = [_bezier(p, i / 24) for i in range(25)]
    return [Seg.line(a, b) for a, b in zip(fine, fine[1:]) if dist(a, b) > 1e-6]


def _merge_arcs(segs: List[Seg]) -> List[Seg]:
    """Sousední oblouky téže kružnice spojí (kružnice bývá v PDF ze 4 křivek); celá otočka = kružnice."""
    out: List[Seg] = []

    def same(a: Seg, b: Seg) -> bool:
        return (a.is_arc and b.is_arc and not a.is_full_circle and not b.is_full_circle and a.ccw == b.ccw
                and dist(a.c, b.c) < 3 * ARC_TOL and abs(a.r - b.r) < 3 * ARC_TOL and dist(a.p1, b.p0) < TOL
                and abs(a.sweep + b.sweep) < TWO_PI + 0.05)

    def join(a: Seg, b: Seg) -> Seg:
        wa, wb = abs(a.sweep), abs(b.sweep)
        c = tuple((p * wa + q * wb) / (wa + wb) for p, q in zip(a.c, b.c))
        r = (a.r * wa + b.r * wb) / (wa + wb)
        sweep = a.sweep + b.sweep
        if abs(sweep) > TWO_PI - 0.02:
            sweep = math.copysign(TWO_PI, sweep)
        return Seg.arc(c, r, a.a0, sweep)

    for s in segs:
        if out and same(out[-1], s):
            out[-1] = join(out[-1], s)
        else:
            out.append(s)
    while len(out) > 1 and same(out[-1], out[0]):
        out[0] = join(out.pop(), out[0])
    return out


def _arcs_from_polyline(segs: List[Seg]) -> List[Seg]:
    """Některé CADy kreslí oblouky jako řadu krátkých úseček – poznat je a vrátit z nich oblouky."""
    n = len(segs)
    if n < 6 or any(s.is_arc for s in segs):
        return segs

    def turn(a: Seg, b: Seg) -> float:
        u, v = (a.p1[0] - a.p0[0], a.p1[1] - a.p0[1]), (b.p1[0] - b.p0[0], b.p1[1] - b.p0[1])
        return math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])

    closed = dist(segs[0].p0, segs[-1].p1) < TOL
    if closed:
        pts = [s.p0 for s in segs]
        fit = _circle3(pts[0], pts[n // 3], pts[2 * n // 3])
        turns = [turn(segs[i - 1], segs[i]) for i in range(n)]
        if (n >= 12 and fit and all(abs(dist(fit[0], p) - fit[1]) < 2 * ARC_TOL for p in pts)
                and max(map(abs, turns)) < 0.6):
            return [Seg.arc(fit[0], fit[1], math.atan2(pts[0][1] - fit[0][1], pts[0][0] - fit[0][0]),
                            math.copysign(TWO_PI, sum(turns)))]
        # začít v ostrém rohu nebo na nejdelší úsečce, aby oblouk nebyl rozdělený začátkem kontury
        k = max(range(n), key=lambda i: segs[i].length)
        segs = segs[k:] + segs[:k]
    out: List[Seg] = []
    i = 0
    while i < n:
        j, best = i, None
        while j + 1 < n and abs(turn(segs[j], segs[j + 1])) < 0.45:
            m = segs[j + 1].length / segs[i].length
            if not 0.4 < m < 2.5:
                break
            j += 1
            if j - i >= 4:
                arc = _arc_through([s.p0 for s in segs[i:j + 1]] + [segs[j].p1], 2 * ARC_TOL)
                if arc is None:
                    break
                best = (j, arc)
        if best:
            out.append(best[1])
            i = best[0] + 1
        else:
            out.append(segs[i])
            i += 1
    return out


def _heal(segs: List[Seg]) -> List[Seg]:
    """Konce sousedních prvků přesně na sebe. Bez toho by po zvětšení 1:5 vznikly mezery, které převod bere jako můstky."""
    n = len(segs)
    if n < 2:
        return segs
    v = [((segs[i - 1].p1[0] + segs[i].p0[0]) / 2, (segs[i - 1].p1[1] + segs[i].p0[1]) / 2) for i in range(n)]
    out: List[Seg] = []
    for i, s in enumerate(segs):
        a, b = v[i], v[(i + 1) % n]
        d = dist(a, b)
        if d < 1e-6:
            continue
        if not s.is_arc:
            out.append(Seg.line(a, b))
            continue
        r = max(s.r, d / 2)
        h = math.sqrt(max(0.0, r * r - d * d / 4))
        big = abs(s.sweep) > math.pi
        side = (1 if s.ccw else -1) * (-1 if big else 1)
        c = ((a[0] + b[0]) / 2 - side * h * (b[1] - a[1]) / d, (a[1] + b[1]) / 2 + side * h * (b[0] - a[0]) / d)
        w = 2 * math.asin(min(1.0, d / 2 / r))
        out.append(Seg.arc(c, r, math.atan2(a[1] - c[1], a[0] - c[0]), math.copysign(TWO_PI - w if big else w, s.sweep)))
    return out


# --- čtení PDF ----------------------------------------------------------------------------------------------------

@dataclass
class Text:
    """Řádek textu; ``u`` = směr čtení (svislé kóty mají (0, 1)), ``mid`` = střed, ``h`` = výška písma [mm na papíře]."""
    s: str
    mid: Point
    u: Point
    h: float


def _walk(item: Any, curves: List[LTCurve], chars: List[LTChar], images: List[Any]) -> None:
    if isinstance(item, LTCurve):
        curves.append(item)
    elif isinstance(item, LTImage):
        images.append(item)
    elif isinstance(item, LTChar):
        chars.append(item)
    elif isinstance(item, LTContainer):
        for sub in item:
            _walk(sub, curves, chars, images)


def _texts(chars: List[LTChar]) -> List[Text]:
    """Znaky složené do řádků podle směru písma (svislé kóty se jinak rozpadnou na jednotlivé číslice)."""
    rows: Dict[Tuple[int, int, int], List[Tuple[float, float, float, float, str]]] = defaultdict(list)
    for c in chars:
        a, b, _c, _d, e, f = c.matrix
        n = math.hypot(a, b)
        if n < 1e-9 or not c.get_text().strip():
            continue
        ux, uy = a / n, b / n
        w, h = abs(ux) * c.width + abs(uy) * c.height, abs(uy) * c.width + abs(ux) * c.height   # délka a výška znaku
        along, across = e * ux + f * uy, -e * uy + f * ux
        rows[round(math.degrees(math.atan2(uy, ux))), round(across / max(0.25 * h, 0.5)), round(h * 2)].append(
            (along, across, w, h, c.get_text()))
    out: List[Text] = []
    for (deg, _r, _h), row in rows.items():
        row.sort()
        ux, uy = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        run: List[Tuple[float, float, float, float, str]] = []

        def flush() -> None:
            if not run:
                return
            s = run[0][4]
            for p, q in zip(run, run[1:]):
                s += (" " if q[0] - p[0] - p[2] > 0.15 * q[3] else "") + q[4]
            m, t, h = (run[0][0] + run[-1][0] + run[-1][2]) / 2, run[0][1] + 0.35 * run[0][3], run[0][3]
            out.append(Text(s, ((m * ux - t * uy) * PT, (m * uy + t * ux) * PT), (ux, uy), h * PT))
            run.clear()

        for ch in row:
            if run and ch[0] - run[-1][0] - run[-1][2] > 1.0 * ch[3]:
                flush()
            run.append(ch)
        flush()
    return out


# --- kóty ---------------------------------------------------------------------------------------------------------

@dataclass
class Dim:
    a: Point            # hroty šipek = konce kótovaného rozměru
    b: Point
    value: float


_NUMBER = re.compile(r"^(?:[øØ⌀]|R(?=\d))?\s*(\d+(?:[.,]\d+)?)\s*(?:mm)?(?:\s*[±+(].*)?$")


def _arrows(curves: List[LTCurve]) -> List[Tuple[Point, Point, List[Point]]]:
    """Vyplněné trojúhelníkové šipky: (hrot, směr od paty k hrotu, vrcholy)."""
    out = []
    for c in curves:
        if not c.fill:
            continue
        path = _segments(c)
        pts: List[Point] = []
        for s in path:
            if s.is_arc:
                break
            for p in (s.p0, s.p1):
                if all(dist(p, q) > 1e-3 for q in pts):
                    pts.append(p)
        if len(pts) != 3:
            continue
        # hrot je proti nejkratší straně
        k = min(range(3), key=lambda i: dist(pts[(i + 1) % 3], pts[(i + 2) % 3]))
        tip, p, q = pts[k], pts[(k + 1) % 3], pts[(k + 2) % 3]
        base = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        n = dist(tip, base)
        if n > 1.2 * dist(p, q):
            out.append((tip, ((tip[0] - base[0]) / n, (tip[1] - base[1]) / n), pts))
    return out


def _dims(arrows, texts: List[Text]) -> List[Dim]:
    """Dvojice šipek na jedné přímce + číslo u jejich středu = kóta."""
    out: List[Dim] = []
    pairs = []
    for i, (a, da, _p) in enumerate(arrows):
        for b, db, _q in arrows[i + 1:]:
            n = dist(a, b)
            if n < 0.5 or da[0] * db[0] + da[1] * db[1] > -0.999:
                continue
            u = ((b[0] - a[0]) / n, (b[1] - a[1]) / n)
            if abs(u[0] * da[0] + u[1] * da[1]) > 0.9995:
                pairs.append((n, a, b, u))
    pairs.sort(key=lambda p: p[0])
    used = set()
    for n, a, b, u in pairs:                                  # nejkratší dvojice první: řetězcové kóty se nepřeskočí
        best = None
        for k, t in enumerate(texts):
            m = _NUMBER.match(t.s)
            if not m or k in used or abs(t.u[0] * u[0] + t.u[1] * u[1]) < 0.999:
                continue
            dx, dy = t.mid[0] - (a[0] + b[0]) / 2, t.mid[1] - (a[1] + b[1]) / 2
            along, across = abs(dx * u[0] + dy * u[1]), abs(-dx * u[1] + dy * u[0])
            if across < 1.6 * t.h and along < max(0.5 * n, 1.5 * t.h) and (best is None or along + across < best[0]):
                best = (along + across, k, float(m[1].replace(",", ".")))
        if best and best[2] > 0:
            used.add(best[1])
            out.append(Dim(a, b, best[2]))
    return out


def _dim_lines(paths: List[List[Seg]], arrows) -> Set[int]:
    """Kótovací čáry (úsečka od šipky k šipce). S vynášecími čarami by u obrysu stejné tloušťky uzavřely falešnou plochu."""
    if len(arrows) < 2:
        return set()
    tree = STRtree([ShPoint(t) for t, _d, _p in arrows])

    def tip(p: Point, u: Point) -> bool:
        return any(dist(arrows[k][0], p) < 0.12 and abs(arrows[k][1][0] * u[1] - arrows[k][1][1] * u[0]) < 0.05
                   for k in tree.query(ShPoint(p).buffer(0.15)))

    out: Set[int] = set()
    for s in (s for path in paths for s in path):
        L = 0.0 if s.is_arc else dist(s.p0, s.p1)
        if L > 3:
            u = ((s.p1[0] - s.p0[0]) / L, (s.p1[1] - s.p0[1]) / L)
            if tip(s.p0, u) and tip(s.p1, u):
                out.add(id(s))
    return out


def _dim_scale(dims: List[Dim]) -> Tuple[Optional[float], List[Dim]]:
    """Měřítko, na kterém se shodne nejvíc kót (nejdelší kóta je nejpřesnější), a kóty, které mu odpovídají."""
    best: List[Dim] = []
    for d in dims:
        k = d.value / dist(d.a, d.b)
        same = [e for e in dims if abs(e.value - k * dist(e.a, e.b)) <= max(0.006 * e.value, 0.03 * k)]
        if (len(same), sum(e.value for e in same)) > (len(best), sum(e.value for e in best)):
            best = same
    if not best:
        return None, []
    top = max(best, key=lambda e: e.value)
    return top.value / dist(top.a, top.b), best


# --- popis dílu ---------------------------------------------------------------------------------------------------

_LABEL = re.compile(r"(?<![\d.,])(?:tl\.?\s*|t\s*=\s*|P\s*)?(\d{1,3}(?:[.,]\d+)?)\s*mm\b(.*)$", re.I)
_QTY = re.compile(r"(?<![\w.,])(\d{1,4})\s*(?:x|×|ks|pcs)(?![\w])", re.I)
_MATERIAL = re.compile(r"\b(S\d{3}\s?[A-Z0-9+]*|St\s?\d{2}(?:-\d)?|1\.\d{4}|DC0\d|Hardox\s?\d*|AlMg\d\w*)", re.I)


_VIEW = re.compile(r"\b(detail|řez|section|schnitt|view|pohled|ansicht)\s+[A-Z]\b", re.I)


def _label(texts: List[Text]) -> Dict[str, Any]:
    """Popisek „20mm, S235JR, 6x“ → tloušťka, materiál a počet kusů. Bere se jen řádek, který kromě mm má i jeden z nich."""
    for t in texts:
        m = _LABEL.search(t.s)
        if not m:
            continue
        q, mat = _QTY.search(m[2]), _MATERIAL.search(m[2])
        if q or mat:
            return {"thickness": float(m[1].replace(",", ".")), "quantity": int(q[1]) if q else None,
                    "material": mat[1].strip() if mat else None, "text": t.s}
    return {}


def _segments(c: LTCurve) -> List[Seg]:
    path = getattr(c, "original_path", None) or []
    out: List[Seg] = []
    start = cur = None
    for op in path:
        kind = op[0]
        pts = [(p[0] * PT, p[1] * PT) for p in op[1:]]
        if kind == "m":
            start = cur = pts[0]
        elif cur is None:
            continue
        elif kind == "l":
            if dist(cur, pts[0]) > 1e-6:
                out.append(Seg.line(cur, pts[0]))
            cur = pts[0]
        elif kind in ("c", "v", "y"):
            ctrl = pts if kind == "c" else [cur, *pts] if kind == "v" else [pts[0], pts[1], pts[1]]
            out.extend(_curve([cur, *ctrl]))
            cur = ctrl[-1]
        elif kind == "h":
            if start is not None and dist(cur, start) > 1e-6:
                out.append(Seg.line(cur, start))
            cur = start
    return _merge_arcs(out)


def _dashed(c: LTCurve) -> bool:
    style = getattr(c, "dashing_style", None)
    try:
        return bool(style and style[0] and any(float(v) > 0 for v in style[0]))
    except (TypeError, ValueError):
        return False


_SCALE = re.compile(r"(?<![\d.,:])(\d{1,3}(?:[.,]\d)?)\s*:\s*(\d{1,3}(?:[.,]\d)?)(?![\d:])")


def _scale(texts: List[Text]) -> Optional[float]:
    """Měřítko z razítka: 1:5 -> 5 (díl je 5× větší než na papíře). Bere se jen poměr, kde je jedna strana 1."""
    found: Dict[float, int] = defaultdict(int)
    for t in (x.s for x in texts):
        for a, b in _SCALE.findall(t):
            p, q = float(a.replace(",", ".")), float(b.replace(",", "."))
            if p > 0 and q > 0 and 1.0 in (p, q) and q / p in (0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.4, 0.5, 1, 2, 2.5, 4, 5,
                                                                10, 15, 20, 25, 50, 100):
                label = 3 if re.search(r"m[ěe][řr][íi]tko|scale|ma[ßs]stab", t, re.I) else 1
                found[q / p] += label
    return max(found, key=lambda k: found[k]) if found else None


def _seg_json(s: Seg) -> Dict[str, Any]:
    r6 = lambda v: round(v, 6)  # noqa: E731
    if s.is_full_circle:
        return {"t": "circle", "c": [r6(s.c[0]), r6(s.c[1])], "r": r6(s.r)}
    if s.is_arc:
        return {"t": "arc", "c": [r6(s.c[0]), r6(s.c[1])], "r": r6(s.r), "a0": round(s.a0, 9), "sweep": round(s.sweep, 9)}
    return {"t": "line", "a": [r6(s.p0[0]), r6(s.p0[1])], "b": [r6(s.p1[0]), r6(s.p1[1])]}


def _drop_covered(segs: List[Seg]) -> List[Seg]:
    """Vynechá krátké úsečky ležící na jiné, delší. CADy tak kreslí hranu podruhé po kouscích a obrys by se rozpadl.

    Čára s volným koncem nic nezakrývá. Bývá to vynášecí čára kóty, která začíná na hraně a pokračuje
    přes roh ven, takže hrana pod ní je ta pravá.
    """
    lines = [i for i, s in enumerate(segs) if not s.is_arc]
    if len(lines) < 2:
        return segs
    geoms = [LineString([segs[i].p0, segs[i].p1]) for i in lines]
    tree = STRtree(geoms)
    short = [k for k, i in enumerate(lines) if segs[i].length < 3.0]
    if not short:
        return segs
    ends = {end: tree.query([ShPoint(getattr(segs[lines[k]], end)) for k in short], predicate="dwithin", distance=0.02)
            for end in ("p0", "p1")}
    hit = [set(zip(q[0].tolist(), q[1].tolist())) for q in ends.values()]
    tips = [p for i in lines for p in (segs[i].p0, segs[i].p1)]
    arcs = [p for s in segs if s.is_arc for p in (s.p0, s.p1)]
    met = STRtree([ShPoint(p) for p in tips + arcs])

    def loose(k: int) -> bool:
        """Má čára konec, u kterého nekončí žádná jiná?"""
        s = segs[lines[k]]
        return s.length > GAP and any(
            all(e // 2 == k for e in met.query(ShPoint(p), predicate="dwithin", distance=GAP).tolist()) for p in (s.p0, s.p1))

    gone: Set[int] = set()
    free: Dict[int, bool] = {}
    for n, other in sorted(hit[0] & hit[1]):
        k = short[n]
        a, b = segs[lines[k]].length, segs[lines[other]].length
        if other != k and other not in gone and (a < b - 1e-6 or (abs(a - b) <= 1e-6 and other < k)):
            if other not in free:
                free[other] = loose(other)
            if not free[other]:
                gone.add(k)
    skip = {lines[k] for k in gone}
    return [s for i, s in enumerate(segs) if i not in skip]


def _parts(segs: List[Seg], page: Tuple[float, float]) -> List[Dict[str, Any]]:
    contours, _open, _spurs, _bridges, _w = build_contours(_drop_covered(segs), TOL, GAP)
    for c in contours:
        c.segs = _heal(_merge_arcs(_arcs_from_polyline(c.segs)))
    nodes = {n.id: n for n in build_topology(contours, 0.02, [])}
    pw, ph = page

    def frame(n) -> bool:
        x0, y0, x1, y1 = n.contour.bounds(0.05)
        return (x1 - x0 > 0.85 * pw and y1 - y0 > 0.8 * ph) or (x1 - x0 > 0.8 * pw and y1 - y0 > 0.85 * ph)

    # díl vytištěný přes celou stránku není rámeček: rámeček má uvnitř něco většího než šipky a písmena
    def big(n) -> bool:
        x0, y0, x1, y1 = n.contour.bounds(0.05)
        return min(x1 - x0, y1 - y0) >= 1.5

    def is_frame(n) -> bool:
        inside = sum(big(nodes[k]) and not nodes[k].contour.is_circle for k in n.children)
        return frame(n) and inside >= (1 if len(n.contour.segs) == 4 else 3)      # rámeček se značkami má víc úseček

    frames = {i for i, n in nodes.items() if is_frame(n)}
    out = []

    def visit(i: int, top: bool) -> None:
        n = nodes[i]
        if i in frames:
            for k in n.children:
                visit(k, True)
            return
        if not top:
            return
        x0, y0, x1, y1 = n.contour.bounds(0.01)
        holes = [nodes[k] for k in n.children]
        w, h = x1 - x0, y1 - y0
        small = w < 1.5 or h < 1.5                    # šipky, značky drsnosti, písmena; malá kružnice může být otvor
        if small and not (n.contour.is_circle and w > 0.4):
            return
        out.append({
            "outer": [_seg_json(s) for s in n.contour.segs],
            "inner": [[_seg_json(s) for s in k.contour.segs] for k in holes],
            "x": round(x0, 4), "y": round(y0, 4), "w": round(w, 4), "h": round(h, 4),
            "_area": n.polygon.area, "_poly": n.polygon, "_frame": frame(n), "_small": small,
        })

    for i, n in nodes.items():
        if n.parent is None:
            visit(i, True)
    return out


def _dimensioned(p: Dict[str, Any], dims: List[Dim]) -> int:
    """Kolik kót měří celkovou šířku nebo výšku dílu."""
    n = 0
    for d in dims:
        for lo, size, k in ((p["x"], p["w"], 0), (p["y"], p["h"], 1)):
            q = sorted((d.a[k], d.b[k]))
            n += abs(q[0] - lo) < 0.1 and abs(q[1] - lo - size) < 0.1
    return n


_ENGRAVE = re.compile(r"grav[íi]r|engrav|popisova|zna[čc]it", re.I)
_SIZE = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*mm\b", re.I)
_SHEET = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)(?![\d.,])", re.I)
_RATIOS = (0.5, 1, 2, 2.5, 5, 10, 15, 20, 25, 50, 100)
_n = lambda t: float(t.replace(",", "."))  # noqa: E731


def _yellow(c: LTCurve) -> bool:
    col = c.stroking_color
    if not isinstance(col, (tuple, list)) or not all(isinstance(v, (int, float)) for v in col):
        return False
    if len(col) == 4:                                             # CMYK
        return col[2] > 0.6 and max(col[0], col[1], col[3]) < 0.45
    return len(col) == 3 and col[0] > 0.7 and col[1] > 0.6 and col[2] < 0.45


def _snap(scale: float) -> float:
    """Kóta je zaokrouhlená na desetiny; měřítko 10,002 je ve skutečnosti 1:10."""
    return next((float(q) for q in _RATIOS if abs(scale / q - 1) < 5e-4), scale)


def _near_dims(p: Dict[str, Any], dims: List[Dim]) -> List[Dim]:
    """Kóty patřící k dílu: měří něco v jeho rozsahu a neleží od něj daleko (jiné pohledy mívají jiné měřítko)."""
    out = []
    for d in dims:
        ok = False
        for k, lo, size, lo2, size2 in ((0, p["x"], p["w"], p["y"], p["h"]), (1, p["y"], p["h"], p["x"], p["w"])):
            a, b = sorted((d.a[k], d.b[k]))
            m = (d.a[1 - k] + d.b[1 - k]) / 2
            if abs(d.a[1 - k] - d.b[1 - k]) < 0.1 and a > lo - 0.2 and b < lo + size + 0.2:
                ok = ok or lo2 - 45 < m < lo2 + size2 + 45
        if ok:
            out.append(d)
    return out


def _by_size(p: Dict[str, Any], texts: List[Text]) -> Tuple[Optional[float], Optional[float]]:
    """(měřítko, tloušťka) z popisu „400 x 150 mm“ a názvu „3,2x150x400“, když poměr stran souhlasí s kresbou."""
    for t in texts:
        m = _SIZE.search(t.s)
        if not m:
            continue
        a, b = _n(m[1]), _n(m[2])
        k = a / p["w"]
        if min(a, b) <= 0 or abs(b / p["h"] / k - 1) > 0.01:
            continue
        for q in texts:
            v = _SHEET.search(q.s)
            if v:
                n = sorted((_n(v[1]), _n(v[2]), _n(v[3])))
                if abs(n[1] - min(a, b)) < 0.05 and abs(n[2] - max(a, b)) < 0.05 and n[0] <= 40:
                    return k, n[0]
        return k, None
    return None, None


def _slim(loop: List[Dict[str, Any]], k: float) -> bool:
    """Úzký obdélník s ostrými rohy nebo trojúhelník: tak se kreslí poloha přivařeného plechu, ne otvor."""
    if any(s["t"] != "line" for s in loop) or len(loop) > 6:
        return False
    pts = [s["a"] for s in loop]
    if len(loop) == 3:
        return True
    r = Polygon(pts).minimum_rotated_rectangle
    if r.geom_type != "Polygon":
        return True
    q = list(r.exterior.coords)
    a, b = sorted((dist(q[0], q[1]), dist(q[1], q[2])))
    return a * k < 26 and b > 4 * a


def _marks(p: Dict[str, Any], open_curves: List[Tuple[List[Seg], bool]], tips: List[Point],
           words: List[List[Seg]], every: bool, guess: bool = False, text_h: float = 0.0) -> List[Dict[str, Any]]:
    """Čáry uvnitř dílu, které nejsou otvorem, složené do skupin (nápis, značka). ``on`` = předem vybrané ke gravírování.

    ``guess`` = výkres má vyznačené polohy dílů: vybrat i značky, které k nim nejspíš patří (viz _likely).
    """
    zone = p["_poly"].buffer(0.05)
    inside = prep(zone)
    x0, y0, x1, y1 = zone.bounds
    known = [k for k in (_loop_line(q) for q in [p["outer"], *p["inner"]]) if k is not None]
    known = [g.buffer(0.12) for g in known]
    ktree = STRtree(known) if known else None
    lines: List[Tuple[LineString, List[Seg], bool]] = []
    tip_tree = STRtree([ShPoint(t) for t in tips]) if tips else None
    for segs, yellow in [*open_curves, *((w, False) for w in words)]:
        keep = []
        for s in segs:
            if not (x0 <= s.p0[0] <= x1 and y0 <= s.p0[1] <= y1 and x0 <= s.p1[0] <= x1 and y0 <= s.p1[1] <= y1):
                continue
            g = LineString([s.p0, s.p1] if not s.is_arc else [s.point_at(i / 12) for i in range(13)])
            if not inside.contains(g):
                continue
            if ktree is not None and len(ktree.query(g, predicate="within")):
                continue                                          # hrana otvoru nebo obrysu
            if tip_tree is not None and not yellow and not s.is_arc and s.length > 1.0 and len(
                    tip_tree.query(g, predicate="dwithin", distance=0.05)):
                continue                                          # kótovací, vynášecí nebo odkazová čára
            keep.append((g, s))
        for g, s in keep:
            lines.append((g, [s], yellow))
    if not lines:
        return []
    root = list(range(len(lines)))

    def find(k: int) -> int:
        while root[k] != k:
            root[k] = root[root[k]]
            k = root[k]
        return k

    geoms = [g for g, _s, _y in lines]
    small = [max(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) < 6 for g in geoms]
    tree = STRtree(geoms)
    for a, b in zip(*tree.query(geoms, predicate="dwithin", distance=0.03)):
        root[find(int(a))] = find(int(b))
    size: Dict[int, List[int]] = defaultdict(list)
    for i in range(len(geoms)):
        size[find(i)].append(i)
    letter = [False] * len(geoms)
    for ks in size.values():
        x0, y0 = min(geoms[i].bounds[0] for i in ks), min(geoms[i].bounds[1] for i in ks)
        x1, y1 = max(geoms[i].bounds[2] for i in ks), max(geoms[i].bounds[3] for i in ks)
        if max(x1 - x0, y1 - y0) < 6:
            for i in ks:
                letter[i] = small[i]
    for a, b in zip(*tree.query(geoms, predicate="dwithin", distance=1.2)):        # písmena jednoho nápisu
        if letter[a] and letter[b]:
            root[find(int(a))] = find(int(b))
    groups: Dict[int, List[int]] = defaultdict(list)
    for i in range(len(geoms)):
        groups[find(i)].append(i)
    out = []
    for ks in groups.values():
        segs = _drop_covered([s for i in ks for s in lines[i][1]])
        closed, opened, spurs, _b, _w = build_contours(segs, TOL, 0.0)
        chains = [_merge_arcs(_arcs_from_polyline(c)) for c in [*(c.segs for c in closed), *opened, *spurs]]
        on = every or any(lines[i][2] for i in ks) or (
            guess and _likely([geoms[i] for i in ks], all(letter[i] for i in ks), chains, p["_poly"].exterior, text_h))
        out.append({"lines": [[_seg_json(s) for s in c] for c in chains if c], "on": on,
                    "_text": all(letter[i] for i in ks), "_geom": unary_union([geoms[i] for i in ks])})
    return out


def _likely(geoms: List[LineString], text: bool, chains: List[List[Seg]], edge: Any, text_h: float) -> bool:
    """Značka na plechu, ne popis výkresu: nápis menší než kóty, ryska u hrany nebo otevřený obdélník."""
    x0, y0 = min(g.bounds[0] for g in geoms), min(g.bounds[1] for g in geoms)
    x1, y1 = max(g.bounds[2] for g in geoms), max(g.bounds[3] for g in geoms)
    straight = all(not s.is_arc for c in chains for s in c)
    if len(geoms) <= 3 and straight and max(x1 - x0, y1 - y0) < 6 and min(x1 - x0, y1 - y0) < 0.05:
        return bool(min(edge.distance(ShPoint(q)) for g in geoms for q in g.coords) < 0.5)
    if text and len(geoms) > 3:
        sizes = sorted(max(b[2] - b[0], b[3] - b[1]) for b in (LineString([q for s in c for q in (s.p0, s.p1)]).bounds for c in chains))
        return bool(text_h) and sizes[-1] < 0.75 * text_h
    if len(chains) == 1 and len(chains[0]) == 3 and straight:
        a, b, c = chains[0]
        cross = abs((a.p1[0] - a.p0[0]) * (c.p1[1] - c.p0[1]) - (a.p1[1] - a.p0[1]) * (c.p1[0] - c.p0[0])) / (a.length * c.length)
        return cross < 0.02 and max(a.length, c.length) > 6
    return False


def _loop_line(loop: List[Dict[str, Any]]):
    pts: List[Point] = []
    for s in loop:
        if s["t"] == "line":
            pts += [tuple(s["a"]), tuple(s["b"])]
        else:
            a0, sw = s.get("a0", 0.0), s.get("sweep", TWO_PI)
            n = max(16, int(abs(sw) / 0.03))
            pts += [(s["c"][0] + s["r"] * math.cos(a0 + sw * i / n), s["c"][1] + s["r"] * math.sin(a0 + sw * i / n)) for i in range(n + 1)]
    return LineString(pts) if len(pts) > 1 else None


def _is_table(p: Dict[str, Any], page: Tuple[float, float]) -> bool:
    """Rohové razítko / tabulka: samé pravoúhlé čáry, uvnitř buňky na sebe nalepené, u okraje stránky."""
    plain = all(s["t"] == "line" and (abs(s["a"][0] - s["b"][0]) < 0.05 or abs(s["a"][1] - s["b"][1]) < 0.05)
                for loop in [p["outer"], *p["inner"]] for s in loop)
    edge = min(p["x"], p["y"], page[0] - p["x"] - p["w"], page[1] - p["y"] - p["h"])
    return plain and edge < 0.06 * max(page)


def read_pdf(content: bytes) -> Dict[str, Any]:
    """Nabídne díly nalezené v PDF. Souřadnice jsou v mm na papíře, ``scale`` = kolikrát je díl ve skutečnosti větší."""
    if not content.lstrip()[:5] == b"%PDF-":
        raise PdfError("Soubor není PDF.")
    pages: List[Dict[str, Any]] = []
    images = 0
    try:
        for no, layout in enumerate(extract_pages(io.BytesIO(content), maxpages=MAX_PAGES, laparams=None), 1):
            curves: List[LTCurve] = []
            chars: List[LTChar] = []
            imgs: List[Any] = []
            _walk(layout, curves, chars, imgs)
            images += len(imgs)
            pages.append({"no": no, "size": (layout.width * PT, layout.height * PT), "curves": curves, "texts": _texts(chars)})
    except PDFPasswordIncorrect as exc:
        raise PdfError("PDF je chráněné heslem. Uložte ho bez hesla a nahrajte znovu.") from exc
    except (PDFSyntaxError, ValueError, TypeError, KeyError, AssertionError, IndexError, RecursionError) as exc:
        raise PdfError("PDF se nepodařilo přečíst, soubor je zřejmě poškozený.") from exc

    parts: List[Dict[str, Any]] = []
    total = 0
    views = len({t.s for pg in pages for t in pg["texts"] if _VIEW.search(t.s)})
    for pg in pages:
        curves = pg["curves"]
        texts = pg["texts"]
        paths = [_segments(c) if c.stroke and not _dashed(c) else [] for c in curves]
        total += sum(map(len, paths))
        if total > MAX_SEGS:
            raise PdfError("PDF obsahuje příliš mnoho čar. Uložte do PDF jen list s dílem.")
        arrows = _arrows(curves)
        tipset = {(round(p[0], 2), round(p[1], 2)) for _t, _d, pts in arrows for p in pts}
        words: Set[int] = set()
        drawn, used = line_arrows(paths)
        arrows += drawn
        if sum(bool(_NUMBER.match(t.s)) for t in texts) < 2:      # popisy vytištěné jako čáry
            rows = read_rows([[] if i in used else p for i, p in enumerate(paths)])
            texts = texts + [Text(r.s, r.mid, r.u, r.h) for r in rows]
            words = {i for r in rows for i in r.used}
        dims = _dims(arrows, texts)
        by_dims, agree = _dim_scale(dims)
        label = _label(texts)
        legend = any(_ENGRAVE.search(t.s) for t in texts)
        spans = _dim_lines(paths, arrows)
        groups: Dict[Tuple[float, bool], List[Seg]] = defaultdict(list)
        for i, c in enumerate(curves):
            if i in used or i in words:
                continue
            segs = [s for s in paths[i]                           # obrysy šipek pryč
                    if s.is_arc or not all((round(p[0], 2), round(p[1], 2)) in tipset for p in (s.p0, s.p1))]
            segs = [s for s in segs if id(s) not in spans]
            if segs:
                groups[round(float(c.linewidth or 0), 2), _yellow(c)].extend(segs)
        text_scale = _scale(texts)
        heights = sorted(t.h for t in texts if _NUMBER.match(t.s))
        text_h = heights[len(heights) // 2] if heights else 0.0
        found: List[Dict[str, Any]] = []
        for width, yellow in sorted(groups, reverse=True):
            if yellow:
                continue
            for p in _parts(groups[width, yellow], pg["size"]):
                p["width"] = width
                found.append(p)
        found = _without_frames(found)
        if len(groups) > 1:
            # obrys a otvory mohou mít každý jinou tloušťku čáry: vložit do dílu kontury, které v něm leží
            found.sort(key=lambda p: -p["_area"])
            keep: List[Dict[str, Any]] = []
            for p in found:
                host = next((k for k in keep if k["_poly"].buffer(0.05).contains(p["_poly"])), None)
                if host is None:
                    keep.append(p)
                elif p["width"] >= 0.7 * host["width"] and host["_poly"].area > 1.02 * p["_area"]:
                    if not any(h["_poly"].intersects(p["_poly"]) for h in host.setdefault("_added", [])) and not any(
                            _hits(loop, p) for loop in host["inner"]):
                        host["inner"].append(p["outer"])
                        host["_added"].append(p)
            found = keep
        found = [p for p in found if not p["_small"]]
        unfold = [t for t in texts if _UNFOLD.search(t.s)]
        for p in found:
            near = _near_dims(p, dims)
            own, ok = _dim_scale(near) if len(agree) < len(dims) else (None, [])
            scale, ok, read = (own, ok, near) if len(ok) >= 2 else (by_dims, agree, dims)
            size_scale, thick = _by_size(p, texts) if not scale else (None, None)
            p["page"] = pg["no"]
            p["dims"] = _dimensioned(p, ok)
            p["table"] = not p["dims"] and not size_scale and _is_table(p, pg["size"])
            p["scale"] = _snap(scale) if scale else size_scale or text_scale
            p["scale_from"] = "dims" if scale else "size" if size_scale else "text" if text_scale else None
            p["checked"] = [len(ok), len(read)]                   # kolik kót s kresbou souhlasí / kolik se jich přečetlo
            p["label"] = label or ({"thickness": thick, "quantity": None, "material": None} if thick else {})
            p["unfold"] = any(_above(t, p) and not any(q is not p and _above(t, q) and q["y"] > p["y"] and q["_area"] > 0.3 * p["_area"]
                                                       for q in found) for t in unfold)
            p["_legend"] = legend
            p["_groups"] = (groups, [paths[i] for i in sorted(words)], [t for t, _d, _p in arrows], text_h)
        parts.extend(found)

    if not parts:
        if images:
            raise PdfScan("V PDF je jen obrázek (sken nebo fotka), ne čáry z CADu.")
        raise PdfError("V PDF jsem nenašel žádný uzavřený obrys dílu.")

    top = max(p["width"] for p in parts)
    # nejpravděpodobnější díl první: silná čára, otvory, velikost; razítko a tabulky nakonec
    # malý boční pohled má často taky dvě kóty, přednost má ale jen proti srovnatelně velkým dílům
    most = max((p["_area"] for p in parts if p["dims"] >= 1 and not p["table"]), default=0.0)
    parts.sort(key=lambda p: (p["table"], not p["unfold"], -min(p["dims"], 2) if p["_area"] > 0.12 * most else 0, -(2.0 if p["width"] >= 0.7 * top else 0.0) - min(len(p["inner"]), 3) * 0.5
                              - math.log10(1 + p["_area"]) * 0.5))
    for i, p in enumerate(parts[:MAX_PARTS]):
        _engraving(p, i < MARKED_PARTS)
    clean = [{k: v for k, v in p.items() if not k.startswith("_")} for p in parts[:MAX_PARTS]]
    return {"parts": clean, "pages": len(pages), "views": views >= 3 and not any(p["unfold"] for p in parts)}


_UNFOLD = re.compile(r"rozvin|abwicklung|flat\s*pattern|unfold|Ab.{2,5}kl.{2,4}", re.I)


def _above(t: Text, p: Dict[str, Any]) -> bool:
    """Stojí nadpis nad dílem?"""
    return p["y"] + p["h"] * 0.6 < t.mid[1] < p["y"] + p["h"] + 45 and p["x"] - 5 < t.mid[0] < p["x"] + p["w"] + 45


def _without_frames(found: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rámeček výkresu pryč, když je uvnitř něj něco jiného než tabulky (rámeček a díl mívají různou tloušťku čáry)."""
    frames = [p for p in found if p["_frame"] and all(s["t"] == "line" for s in p["outer"]) and len(p["outer"]) == 4]
    rest = [p for p in found if not any(p is f for f in frames)]
    big = [p for p in rest if min(p["w"], p["h"]) > 8]
    return rest if frames and big else found


def _seg(s: Dict[str, Any]) -> Seg:
    if s["t"] == "line":
        return Seg.line(tuple(s["a"]), tuple(s["b"]))
    return Seg.arc(tuple(s["c"]), s["r"], s.get("a0", 0.0), s.get("sweep", TWO_PI))


def _letters(p: Dict[str, Any]) -> Set[int]:
    """Čísla kontur, které jsou ve skutečnosti uzavřeným znakem v nápisu: malé a hned vedle jiných znaků."""
    texts = [m["_geom"] for m in p["marks"] if m["_text"]]
    out: Set[int] = set()
    if not texts:
        return out
    tree = STRtree(texts)
    for i, loop in enumerate(p["inner"]):
        line = None if loop[0]["t"] == "circle" else _loop_line(loop)
        if line is None or len(line.coords) < 4:
            continue
        x0, y0, x1, y1 = line.bounds
        if max(x1 - x0, y1 - y0) > 5:
            continue
        body = Polygon(line.coords).buffer(-0.05)
        near = tree.query(line, predicate="dwithin", distance=1.15)
        # osový kříž otvorem prochází a nic dalšího u něj není; nápis má vedle znaku další znaky
        if any(sum(not g.intersects(body) for g in getattr(texts[j], "geoms", [texts[j]])) >= 5
               or not texts[j].intersects(body) for j in near):
            out.add(i)
    return out


def _engraving(p: Dict[str, Any], lines: bool) -> None:
    """Doplní ``marks`` (otevřené čáry) a ``engraved`` (čísla kontur z inner, které se nepálí, ale gravírují)."""
    groups, words, tips, text_h = p["_groups"]
    rows = [(segs, yellow) for (width, yellow), segs in groups.items() if yellow or abs(width - p["width"]) < 0.02]
    k = p["scale"] or 1.0
    slim = [i for i, loop in enumerate(p["inner"]) if _slim(loop, k)]
    every = p["_legend"]
    p["engraved"] = list(range(len(p["inner"]))) if every else slim if len(slim) >= 10 else []
    p["marks"] = []
    if lines and not p["table"]:
        guess = not every and bool(p["engraved"])
        p["marks"] = _marks(p, rows, tips, words, every, guess, text_h)
        letters = _letters(p)
        if letters:                                               # uzavřené znaky (0, a, B) patří k nápisu, nejsou to otvory
            words = words + [[_seg(s) for s in p["inner"][i]] for i in letters]
            keep = [i for i in range(len(p["inner"])) if i not in letters]
            p["engraved"] = [keep.index(i) for i in p["engraved"] if i in keep]
            p["inner"] = [p["inner"][i] for i in keep]
            p["marks"] = _marks(p, rows, tips, words, every, guess, text_h)
        for m in p["marks"]:
            del m["_text"], m["_geom"]
    colour = any(y for _s, y in rows) and any(m["on"] for m in p["marks"])
    p["engrave_from"] = "legend" if every else "colour" if colour else "shape" if p["engraved"] else None


def _hits(loop: List[Dict[str, Any]], p: Dict[str, Any]) -> bool:
    """Leží kontura na místě otvoru, který už v dílu je?"""
    line = _loop_line(loop)
    if line is None or len(line.coords) < 4:
        return False
    x0, y0, x1, y1 = line.bounds
    if x1 < p["x"] or x0 > p["x"] + p["w"] or y1 < p["y"] or y0 > p["y"] + p["h"]:
        return False
    return bool(Polygon(line.coords).buffer(0).intersects(p["_poly"]))
