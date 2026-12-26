"""Popisy, které CAD vytiskl do PDF jako čáry (technické písmo), a šipky složené z čar.

Takové PDF nemá žádný text, takže by nešly přečíst kóty ani měřítko. Technické písmo má ale vždy stejný tvar,
proto stačí znak zvětšit na jednotnou výšku a porovnat se vzorem. Čtou se číslice a pár písmen kvůli slovu
„Abwicklung“ (rozvin); neznámý znak je v řádku jako „?“, takže se z něj číslo nikdy nesloží omylem.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
from shapely.geometry import MultiLineString
from shapely.strtree import STRtree

from .geometry import Point, Seg, dist

# lomené čáry znaku v setinách výšky, x od středu znaku
_GLYPHS: Dict[str, List[List[Tuple[int, int]]]] = {
    "0": [[(-22, 45), (-18, 22), (-11, 5), (-1, 0), (8, 3), (14, 11), (18, 22), (21, 36), (22, 55), (16, 84), (11, 95), (5, 99), (-5, 99), (-13, 92), (-20, 69), (-22, 45)]],
    "1": [[(-11, 78), (11, 100), (11, 0)]],
    "2": [[(22, 0), (-22, 0), (21, 69), (22, 80), (19, 91), (16, 95), (8, 99), (-8, 99), (-16, 95), (-19, 91), (-22, 78)]],
    "3": [[(-22, 0), (8, 1), (16, 5), (21, 14), (21, 42), (16, 51), (8, 55), (2, 56)], [(2, 56), (8, 57), (16, 61), (21, 69), (22, 80), (19, 91), (16, 95), (8, 99), (-22, 100)], [(-11, 56), (2, 56)]],
    "4": [[(-6, 100), (-28, 22), (28, 22)], [(11, 44), (11, 0)]],
    "5": [[(22, 100), (-22, 100), (-22, 56), (8, 55), (16, 51), (19, 46), (22, 36), (21, 14), (16, 5), (8, 1), (2, 0), (-22, 0)]],
    "6": [[(-17, 56), (8, 55), (16, 51), (19, 46), (22, 36), (22, 20), (19, 9), (13, 3), (2, 0), (-8, 1), (-16, 5), (-19, 9), (-22, 20), (-22, 28), (-17, 56)], [(-17, 56), (-4, 81), (12, 100)]],
    "7": [[(-22, 90), (-22, 100), (22, 100), (-5, 0)]],
    "8": [[(-22, 33), (-21, 14), (-16, 5), (-9, 1), (-2, 0), (8, 1), (16, 5), (21, 14), (22, 20), (21, 42), (16, 51), (8, 55), (2, 56)], [(-2, 56), (-9, 55), (-16, 51), (-21, 42), (-22, 34)], [(2, 56), (-2, 56)], [(2, 56), (8, 57), (16, 61), (21, 69), (22, 76), (21, 86), (16, 95), (8, 99), (2, 100), (-9, 99), (-16, 95), (-21, 86), (-22, 80), (-21, 69), (-16, 61), (-9, 57), (-2, 56)]],
    "9": [[(-12, 0), (4, 19), (17, 44)], [(17, 44), (22, 72), (22, 80), (19, 91), (16, 95), (8, 99), (-2, 100), (-13, 97), (-19, 91), (-22, 80), (-22, 64), (-19, 54), (-16, 49), (-8, 45), (17, 44)]],
    "A": [[(34, 0), (0, 100), (-34, 0)], [(24, 27), (-24, 27)]],
    "b": [[(-22, 100), (-22, 0), (2, 0), (12, 3), (19, 11), (22, 20), (22, 46), (19, 56), (15, 61), (6, 65), (2, 66), (-22, 66)]],
    "g": [[(22, 34), (-2, 34), (-6, 35), (-15, 39), (-19, 44), (-22, 54), (-22, 80), (-19, 89), (-12, 97), (-2, 100), (22, 100), (22, 20), (19, 11), (12, 3), (2, 0), (-22, 0)]],
    "k": [[(-22, 0), (-22, 100)], [(22, 66), (-22, 34)], [(-1, 49), (22, 0)]],
    "l": [[(-6, 100), (-6, 10), (-3, 3), (6, 0)]],
}
MAX_GLYPH = 12.0        # [mm na papíře] větší kresba už není znak
MATCH = 0.09            # největší odchylka od vzoru v násobku výšky znaku


@dataclass
class Row:
    """Přečtený řádek: text, střed, směr čtení, výška písma a čísla použitých křivek."""
    s: str
    mid: Point
    u: Point
    h: float
    used: List[int]


def _sample(lines: Sequence[Sequence[Point]]) -> np.ndarray:
    """Body na čarách po 3 % výšky znaku."""
    out: List[Point] = []
    for ln in lines:
        for (x0, y0), (x1, y1) in zip(ln, ln[1:]):
            n = max(1, int(math.hypot(x1 - x0, y1 - y0) / 0.03))
            out.extend((x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1))
    return np.array(out)


_SHAPES = {ch: _sample([[(x / 100, y / 100) for x, y in ln] for ln in lines]) for ch, lines in _GLYPHS.items()}
_WIDTHS = {ch: float(np.ptp(p[:, 0])) for ch, p in _SHAPES.items()}


def _classify(lines: List[List[Point]]) -> str:
    """Znak podle tvaru (čáry už otočené do směru čtení), „?“ = neznámý."""
    xs, ys = [p[0] for ln in lines for p in ln], [p[1] for ln in lines for p in ln]
    h, w = max(ys) - min(ys), max(xs) - min(xs)
    cx, y0 = (max(xs) + min(xs)) / 2, min(ys)
    pts = None
    best, name = MATCH, "?"
    for ch, ref in _SHAPES.items():
        if abs(_WIDTHS[ch] - w / h) > 0.07:
            continue
        if pts is None:
            pts = _sample([[((x - cx) / h, (y - y0) / h) for x, y in ln] for ln in lines])
        d = np.hypot(pts[:, None, 0] - ref[None, :, 0], pts[:, None, 1] - ref[None, :, 1])
        worst = max(d.min(0).max(), d.min(1).max())
        if worst < best:
            best, name = worst, ch
    return name


def read_rows(curves: Sequence[Sequence[Seg]]) -> List[Row]:
    """``curves`` = úseky jednotlivých křivek PDF. Hledá vodorovné řádky a svislé čtené zdola nahoru."""
    idx, geoms = [], []
    for i, segs in enumerate(curves):
        if not segs or any(s.is_arc for s in segs):
            continue
        xs = [p[0] for s in segs for p in (s.p0, s.p1)]
        ys = [p[1] for s in segs for p in (s.p0, s.p1)]
        if max(max(xs) - min(xs), max(ys) - min(ys)) > MAX_GLYPH:
            continue
        idx.append(i)
        geoms.append(MultiLineString([[s.p0, s.p1] for s in segs]))
    if not geoms:
        return []
    # znak = křivky, které se dotýkají
    root = list(range(len(geoms)))

    def find(k: int) -> int:
        while root[k] != k:
            root[k] = root[root[k]]
            k = root[k]
        return k

    for a, b in zip(*STRtree(geoms).query(geoms, predicate="dwithin", distance=0.05)):
        root[find(int(a))] = find(int(b))
    groups: Dict[int, List[int]] = defaultdict(list)
    for k in range(len(geoms)):
        groups[find(k)].append(k)

    marks = []                                                   # (čísla křivek, čáry)
    for ks in groups.values():
        if len(ks) <= 8:
            marks.append(([idx[k] for k in ks], [list(ln.coords) for k in ks for ln in geoms[k].geoms]))
    out: List[Row] = []
    taken: Set[int] = set()
    for u in ((1.0, 0.0), (0.0, 1.0)):
        items = []
        for m, (_ids, lines) in enumerate(marks):
            if m in taken:
                continue
            turned = lines if u[0] else [[(y, -x) for x, y in ln] for ln in lines]
            xs, ys = [p[0] for ln in turned for p in ln], [p[1] for ln in turned for p in ln]
            items.append((min(xs), max(xs), min(ys), max(ys), m, turned))
        out.extend(_rows(items, marks, u, taken))
    return out


def _rows(items, marks, u: Point, taken: Set[int]) -> List[Row]:
    named = []
    for it in items:
        h = it[3] - it[2]
        if 1.5 < h < MAX_GLYPH and it[1] - it[0] < 1.2 * h:
            ch = _classify(it[5])
            if ch != "?":
                named.append((it, ch))
    by_line: Dict[Tuple[int, int], List] = defaultdict(list)
    for it in items:
        by_line[(int(it[2] // 5), 0)].append(it)
    done: Set[int] = set()
    rows: List[Row] = []
    for seed, _ch in sorted(named, key=lambda q: q[0][0]):
        if seed[4] in done:
            continue
        h, base = seed[3] - seed[2], seed[2]
        near = [it for key in range(int((base - h) // 5), int((base + h) // 5) + 1) for it in by_line.get((key, 0), ())
                if it[2] > base - 0.4 * h and it[3] < base + 1.25 * h and it[1] - it[0] < 1.2 * h and it[4] not in done]
        near.sort()
        k = next(i for i, it in enumerate(near) if it[4] == seed[4])
        lo = hi = k
        while lo > 0 and near[lo][0] - max(it[1] for it in near[max(0, lo - 3):lo]) < 1.1 * h:
            lo -= 1
        while hi + 1 < len(near) and near[hi + 1][0] - max(it[1] for it in near[lo:hi + 1]) < 1.1 * h:
            hi += 1
        run = near[lo:hi + 1]
        s, right, i = "", None, 0
        while i < len(run):
            it = run[i]
            tall, wide = it[3] - it[2], it[1] - it[0]
            ch = "?"
            if abs(tall - h) < 0.06 * h and abs(it[2] - base) < 0.06 * h:
                ch = next((c for q, c in named if q[4] == it[4]), "?")
            elif tall < 0.4 * h and wide < 0.2 * h and it[3] < base + 0.2 * h:
                ch = "," if it[2] < base - 0.05 * h else "."
                nxt = run[i + 1] if i + 1 < len(run) else None    # dvojtečka = dvě tečky nad sebou
                if nxt and abs(nxt[0] - it[0]) < 0.1 * h and nxt[3] - nxt[2] < 0.25 * h and nxt[2] > base + 0.2 * h:
                    ch, i = ":", i + 1
            elif tall < 0.25 * h and wide < 0.2 * h and i + 1 < len(run) and abs(run[i + 1][0] - it[0]) < 0.1 * h \
                    and run[i + 1][3] < base + 0.25 * h and run[i + 1][3] - run[i + 1][2] < 0.25 * h:
                ch, i = ":", i + 1
            if right is not None and it[0] - right > 0.55 * h:
                s += " "
            s += ch
            right = max(right if right is not None else it[1], it[1])
            i += 1
        done.update(it[4] for it in run)
        if not any(c.isdigit() for c in s) and "Ab" not in s:
            continue
        taken.update(it[4] for it in run)
        mx, my = (run[0][0] + max(it[1] for it in run)) / 2, base + h / 2
        rows.append(Row(s, (mx, my) if u[0] else (-my, mx), u, h, [c for it in run for c in marks[it[4]][0]]))
    return rows


def line_arrows(curves: Sequence[Sequence[Seg]]) -> Tuple[List[Tuple[Point, Point, List[Point]]], Set[int]]:
    """Šipky nakreslené jako trojúhelník ze tří čar po sobě, uvnitř vyšrafovaný: (hrot, směr, vrcholy) + použité křivky."""
    out: List[Tuple[Point, Point, List[Point]]] = []
    used: Set[int] = set()
    one: List[Optional[Seg]] = [c[0] if len(c) == 1 and not c[0].is_arc and c[0].length < 8 else None for c in curves]
    i = 0
    while i + 2 < len(one):
        tri = one[i:i + 3]
        pts: List[Point] = []
        for s in tri:
            for p in ((s.p0, s.p1) if s else ()):
                if all(dist(p, q) > 0.02 for q in pts):
                    pts.append(p)
        if None in tri or len(pts) != 3:
            i += 1
            continue
        k = min(range(3), key=lambda j: dist(pts[(j + 1) % 3], pts[(j + 2) % 3]))
        tip, p, q = pts[k], pts[(k + 1) % 3], pts[(k + 2) % 3]
        base = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        n, w = dist(tip, base), dist(p, q)
        if not (w > 0.05 and n > 1.8 * w and abs(dist(tip, p) - dist(tip, q)) < 0.05 * n):
            i += 1
            continue
        d = ((tip[0] - base[0]) / n, (tip[1] - base[1]) / n)

        def inside(a: Point) -> bool:
            x, y = tip[0] - a[0], tip[1] - a[1]
            t = x * d[0] + y * d[1]
            return -0.03 < t < n + 0.03 and abs(x * d[1] - y * d[0]) < t * w / n / 2 + 0.04

        j = i + 3
        while j < len(one) and one[j] and inside(one[j].p0) and inside(one[j].p1):
            j += 1
        if j - i > 3:                                             # bez šrafování to může být trojúhelník v kresbě
            out.append((tip, d, [tip, p, q]))
            used.update(range(i, j))
            i = j
        else:
            i += 1
    return out, used
