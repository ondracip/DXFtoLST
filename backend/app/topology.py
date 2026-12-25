"""Topologie kontur: vnitřní / vnější, zanoření, orientace (shapely).

Pravidla (shodná se vzorkem LST – kontura je programována s kompenzací ``T_LEFT``,
odpad je tedy vždy vlevo od směru jízdy):
    lichá hloubka zanoření  = díra  ("inner")  -> orientace CCW (G03)
    sudá hloubka zanoření   = obrys ("outer")  -> orientace CW  (G02)
Ostrov uvnitř díry (hloubka 2) je opět "outer" = samostatný díl uvnitř odpadu.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from shapely.geometry import Polygon
from shapely.strtree import STRtree

from .geometry import Contour


@dataclass
class Node:
    id: int
    contour: Contour                 # orientovaná podle pravidel výše
    polygon: Polygon                 # vyplněná silueta kontury
    kind: str                        # "inner" | "outer"
    depth: int
    parent: Optional[int]
    children: List[int] = field(default_factory=list)


def _polygon(contour: Contour, tol: float) -> Optional[Polygon]:
    ring = contour.ring(tol)
    if len({(round(x, 6), round(y, 6)) for x, y in ring}) < 3:
        return None
    poly = Polygon(ring)
    if not poly.is_valid:
        poly = poly.buffer(0)
        if poly.geom_type != "Polygon":       # MultiPolygon po opravě „motýlka“
            parts = list(getattr(poly, "geoms", []))
            if not parts:
                return None
            poly = max(parts, key=lambda g: g.area)
    return None if poly.is_empty or poly.area < 1e-6 else poly


def build_topology(contours: List[Contour], tol: float, warnings: List[str]) -> List[Node]:
    polys: List[Polygon] = []
    kept: List[Contour] = []
    for c in contours:
        p = _polygon(c, tol)
        if p is None:
            warnings.append("Kontura s nulovou plochou byla ignorována.")
            continue
        polys.append(p)
        kept.append(c)

    # --- duplicitní kontury (stejný tvar nakreslený 2×) ----------------------------------
    tree = STRtree(polys)
    dup = set()
    for i, p in enumerate(polys):
        if i in dup:
            continue
        for j in tree.query(p, predicate="within"):
            j = int(j)
            if j == i or j in dup:
                continue
            if polys[j].within(p) and abs(polys[j].area - p.area) <= 1e-6 * p.area:
                dup.add(j)
    if dup:
        warnings.append(f"Odstraněno {len(dup)} zdvojených kontur.")
    keep_idx = [i for i in range(len(polys)) if i not in dup]
    polys = [polys[i] for i in keep_idx]
    kept = [kept[i] for i in keep_idx]

    # --- zanoření ---------------------------------------------------------------------------
    tree = STRtree(polys)
    area = [p.area for p in polys]
    nodes: List[Node] = []
    for i, (c, p) in enumerate(zip(kept, polys)):
        containers = [int(j) for j in tree.query(p, predicate="within") if int(j) != i]
        parent = min(containers, key=lambda j: area[j]) if containers else None
        depth = len(containers)
        kind = "inner" if depth % 2 == 1 else "outer"
        want_ccw = kind == "inner"
        cc = c if (c.signed_area() > 0) == want_ccw else c.reversed()
        cc.id = i
        nodes.append(Node(i, cc, p, kind, depth, parent))

    for n in nodes:
        if n.parent is not None:
            nodes[n.parent].children.append(n.id)
    return nodes
