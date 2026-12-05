"""Spojování jednotlivých prvků (úsečky, oblouky, kružnice) do uzavřených kontur."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .geometry import Contour, Point, Seg, dist


class _Nodes:
    """Shlukování koncových bodů v toleranci ``tol`` (hash mřížka)."""

    def __init__(self, tol: float):
        self.tol = max(tol, 1e-9)
        self.grid: Dict[Tuple[int, int], List[int]] = {}
        self.pts: List[Point] = []

    def get(self, p: Point) -> int:
        gx, gy = int(math.floor(p[0] / self.tol)), int(math.floor(p[1] / self.tol))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for idx in self.grid.get((gx + dx, gy + dy), ()):
                    if dist(self.pts[idx], p) <= self.tol:
                        return idx
        idx = len(self.pts)
        self.pts.append(p)
        self.grid.setdefault((gx, gy), []).append(idx)
        return idx


def _dedupe(segs: List[Seg], tol: float) -> Tuple[List[Seg], int]:
    """Odstraní zdvojené prvky (stejná úsečka/oblouk nakreslená 2×) a prvky nulové délky."""
    out, dups = find_duplicates(segs, tol)
    return out, len(dups)


def find_duplicates(segs: List[Seg], tol: float) -> Tuple[List[Seg], List[Seg]]:
    """(unikátní prvky, zahozené prvky = duplicity a prvky nulové délky)."""
    seen = set()
    out: List[Seg] = []
    dropped: List[Seg] = []
    q = lambda v: round(v / max(tol, 1e-9))
    for s in segs:
        if s.length < 1e-9:
            dropped.append(s)
            continue
        if s.is_arc:
            a, b = sorted([s.a0, s.a0 + s.sweep])
            cx, cy = s.center
            key = ("A", q(cx), q(cy), q(s.r), round(a, 6), round(b, 6))
        else:
            e = sorted([(q(s.p0[0]), q(s.p0[1])), (q(s.p1[0]), q(s.p1[1]))])
            key = ("L", e[0], e[1])
        if key in seen:
            dropped.append(s)
            continue
        seen.add(key)
        out.append(s)
    return out, dropped


def chain_segments(
    segs: List[Seg], tol: float = 0.01
) -> Tuple[List[Contour], List[List[Seg]], List[str]]:
    """Vrátí (uzavřené kontury, otevřené řetězy, varování)."""
    warnings: List[str] = []
    segs, dropped = _dedupe(segs, tol)
    if dropped:
        warnings.append(f"Odstraněno {dropped} duplicitních/nulových prvků v DXF.")

    contours: List[Contour] = []
    open_chains: List[List[Seg]] = []

    # kružnice (a oblouky 360°) jsou samy uzavřenými konturami
    rest: List[Seg] = []
    for s in segs:
        if s.is_full_circle:
            contours.append(Contour([s]))
        else:
            rest.append(s)

    nodes = _Nodes(tol)
    n0 = [nodes.get(s.p0) for s in rest]
    n1 = [nodes.get(s.p1) for s in rest]
    at: Dict[int, List[Tuple[int, int]]] = {}
    for i in range(len(rest)):
        at.setdefault(n0[i], []).append((i, 0))
        at.setdefault(n1[i], []).append((i, 1))

    used = [False] * len(rest)
    junctions = 0

    def pick(node: int) -> Optional[Tuple[int, int]]:
        nonlocal junctions
        cands = [(j, e) for (j, e) in at.get(node, []) if not used[j]]
        if len(cands) > 1:
            junctions += 1
        return cands[0] if cands else None

    for i in range(len(rest)):
        if used[i]:
            continue
        used[i] = True
        chain = [rest[i]]
        start_node, cur = n0[i], n1[i]
        closed = False
        while True:
            if cur == start_node:
                closed = True
                break
            nxt = pick(cur)
            if nxt is None:
                break
            j, end = nxt
            used[j] = True
            chain.append(rest[j] if end == 0 else rest[j].reversed())
            cur = n1[j] if end == 0 else n0[j]
        if not closed:  # zkus prodloužit na druhou stranu
            cur = start_node
            while True:
                nxt = pick(cur)
                if nxt is None:
                    break
                j, end = nxt
                used[j] = True
                chain.insert(0, rest[j] if end == 1 else rest[j].reversed())
                cur = n0[j] if end == 1 else n1[j]
        if closed:
            contours.append(Contour(chain))
        else:
            open_chains.append(chain)

    if junctions:
        warnings.append(f"V DXF je {junctions}× místo, kde se stýká více než 2 prvky (křížení/rozvětvení kontur).")

    for k, c in enumerate(contours):
        c.id = k
    return contours, open_chains, warnings
