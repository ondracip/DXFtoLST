"""Plánování pálení (shapely): nájezdy / výjezdy, pořadí kontur a bezkolizní přejezdy.

Postup
------
1. ``plan_cutting`` posune díl na tabuli (levý spodní roh = ``sheet.margin``), postaví topologii
   (díry / obrysy / ostrovy) a pro každou konturu předpočítá *kandidáty* začátku řezu.
2. Kandidát = bod na kontuře + nájezd (lead-in) z odpadu. Nájezd se ověřuje proti oblasti odpadu:
   u díry je to vnitřek díry, u obrysu plocha vně dílu (v mezích tabule). Zkouší se postupně kratší
   varianty nájezdu (``LeadConfig.variants``).
3. Pořadí: kontura smí být pálena až po všech konturách ležících uvnitř ní (díry před obrysem).
   Díly (kořenové obrysy) se zpracují jeden po druhém; uvnitř dílu hladový výběr nejbližšího
   propalu, přičemž se skutečná délka přejezdu (včetně objížďky) počítá pro několik nejbližších.
4. Přejezd (rapid) nesmí vést přes už vyříznuté plochy (vyklopený slimák / díl může narazit
   do hlavy). Přes vyříznuté plochy rozšířené o ``route_clearance`` se hlava objíždí po konvexní
   obálce překážek (nejkratší cesta ve vizibilitním grafu). Když objížďka neexistuje, přejezd
   se označí jako ``lifted`` a plánovač to vypíše do varování.
"""
from __future__ import annotations

import heapq
import math
import time
from dataclasses import dataclass, replace
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, box
from shapely.geometry import Point as ShPoint
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.strtree import STRtree

from .config import LeadConfig, PlanConfig, Settings
from .geometry import Contour, Point, Seg, dist, path_length
from .leadin import (
    LeadIn,
    exit_arc_path_points,
    lead_in_path_points,
    make_exit_arc,
    make_lead_in,
)
from .layout import grid_offsets, grid_used_area, shelf_pack_rotating
from .models import Operation, Plan
from .profiles import profile_for
from .ordering import Item, Option, is_valid, optimize
from .topology import Node, build_topology

_COVER_EPS = 0.05        # tolerance polygonizace oblouků při testu "leží v odpadu" [mm]
_VARIANT_PENALTY = 15.0  # "cena" kratšího nouzového nájezdu při výběru dalšího propalu [mm]
_LIFT_PENALTY = 500.0    # cena přejezdu, který nelze objet [mm]


class PlanError(Exception):
    """Plán pálení nelze sestavit."""


# ===================================================================== oblast odpadu
@dataclass
class _Region:
    scrap: BaseGeometry        # plocha, kam smí nájezd / výjezd zasahovat
    scrap_b: BaseGeometry      # totéž rozšířené o toleranci (pro covers)
    others: Optional[BaseGeometry]   # hranice cizích kontur (kontrola odstupu)
    own: BaseGeometry          # hranice vlastní kontury


def _build_region(node: Node, nodes: List[Node], roots: List[int], sheet_inner: Polygon) -> _Region:
    if node.kind == "inner":
        scrap: BaseGeometry = node.polygon
        kids = [nodes[c].polygon for c in node.children]
        rings = [nodes[c].polygon.exterior for c in node.children]
    else:
        if node.parent is None:
            container, sibs = sheet_inner, roots
        else:
            container, sibs = nodes[node.parent].polygon, nodes[node.parent].children
        scrap = container
        kids = [nodes[s].polygon for s in sibs]
        rings = [container.exterior] + [nodes[s].polygon.exterior for s in sibs if s != node.id]
    if kids:
        scrap = scrap.difference(unary_union(kids))
    others = unary_union(rings) if rings else None
    return _Region(scrap, scrap.buffer(_COVER_EPS), others, node.polygon.exterior)


# ===================================================================== kandidáti startu
@dataclass
class Candidate:
    k: int                 # index prvku kontury
    t: float               # parametr na prvku (0..1)
    lead: LeadIn
    variant: int           # 0 = plný nájezd
    valid: bool = True
    centre: bool = False   # malá díra: propal u středu díry, nájezd zkrácený


def _start_positions(contour: Contour, cfg: LeadConfig) -> List[Tuple[int, float]]:
    """Kde na kontuře zkusit začít: středy dlouhých prvků (nikdy v rohu); kružnice po 45°."""
    if contour.is_circle:
        return [(0, i / 8.0) for i in range(8)]
    lengths = [(k, s.length) for k, s in enumerate(contour.segs)]
    pool = [x for x in lengths if x[1] >= cfg.min_segment_len] or lengths
    pool.sort(key=lambda x: -x[1])
    out: List[Tuple[int, float]] = []
    for k, length in pool:
        out.append((k, 0.5))
        if length >= 3 * cfg.min_segment_len:
            out += [(k, 0.25), (k, 0.75)]
    return out[: cfg.max_candidates_per_contour]


def _lead_in_ok(lead: LeadIn, reg: _Region, cfg: LeadConfig) -> bool:
    if ShPoint(lead.pierce).distance(reg.scrap.boundary) < cfg.pierce_clearance:
        return False
    pts = lead_in_path_points(lead, cfg.trunc)
    if not reg.scrap_b.covers(LineString(pts)):
        return False
    # přímé úseky nájezdu (propal, řezná přímka) musí mít odstup od všech hran;
    # oblouk končí tečně na vlastní kontuře, proto se u něj vlastní hrana nekontroluje
    # Přímka řezu končí v bodě A, který leží od kontury přesně ve vzdálenosti poloměru oblouku
    # (oblouk 90°). Plný odstup ``line_clearance`` tedy smí platit jen pro propalovou přímku;
    # u přímky řezu se odstup omezí na polovinu poloměru, jinak by se při poloměru menším než
    # odstup (2 mm: 0,15 < 0,25; od 8 mm: 0,4 <= 0,4 a víc) zamítl každý nájezd a použil se nouzový.
    # bez přísunu (silný plech) končí propalová přímka přímo v bodě A – platí pro ni totéž omezení
    pierce_clear = cfg.line_clearance if lead.segs[1].length > 1e-9 else min(cfg.line_clearance, 0.5 * lead.radius)
    if LineString([lead.pierce, lead.segs[0].p1]).distance(reg.own) < pierce_clear - 1e-9:
        return False
    if lead.segs[1].length > 1e-9:
        approach_clear = min(cfg.line_clearance, 0.5 * lead.radius)
        if LineString([lead.segs[1].p0, lead.segs[1].p1]).distance(reg.own) < approach_clear - 1e-9:
            return False
    if reg.others is not None and LineString(pts).distance(reg.others) < cfg.line_clearance:
        return False
    return True


def _candidates(node: Node, reg: _Region, cfg: LeadConfig) -> List[Candidate]:
    res: List[Candidate] = []
    angle = math.radians(cfg.arc_angle_deg)
    variants = cfg.variants()
    for k, t in _start_positions(node.contour, cfg):
        seg = node.contour.segs[k]
        s, h = seg.point_at(t), seg.tangent_at(t)
        for vi, (pl, al, r) in enumerate(variants):
            lead = make_lead_in(s, h, pl, al, r, angle)
            if _lead_in_ok(lead, reg, cfg):
                res.append(Candidate(k, t, lead, vi))
                break
    if res:
        return res
    if node.kind == "inner":
        centre = _centre_candidate(node, reg, cfg)
        if centre is not None:
            return [centre]
    # nouzově: nejdelší prvek, nejkratší nájezd, bez záruky – plán to ohlásí varováním
    k = max(range(len(node.contour.segs)), key=lambda i: node.contour.segs[i].length)
    seg = node.contour.segs[k]
    pl, al, r = variants[-1]
    lead = make_lead_in(seg.point_at(0.5), seg.tangent_at(0.5), pl, al, r, angle)
    return [Candidate(k, 0.5, lead, len(variants) - 1, valid=False)]


def _centre_candidate(node: Node, reg: _Region, cfg: LeadConfig) -> Optional[Candidate]:
    """Malá díra (plný nájezd se nevejde): propal co nejblíž středu díry, nájezd zkrácený na zbytek.

    Pro každý možný začátek řezu se zkouší délka nájezdu tak, aby propal ležel u středu díry;
    vybere se kandidát s propalem nejdál od hrany. Odstup propalu ``pierce_clearance`` se tu nevyžaduje
    (víc místa v díře není) a odstup přímek se omezí na čtvrtinu hloubky díry; nájezd musí dál ležet v odpadu.
    """
    angle = math.radians(cfg.arc_angle_deg)
    depth = reg.scrap.centroid.distance(reg.scrap.boundary) if not reg.scrap.is_empty else 0.0
    try:
        from shapely.ops import polylabel
        pole = polylabel(reg.scrap if reg.scrap.geom_type == "Polygon" else max(reg.scrap.geoms, key=lambda g: g.area),
                         tolerance=0.01)
        depth = max(depth, pole.distance(reg.scrap.boundary))
    except Exception:   # pragma: no cover - polylabel u zvláštní geometrie
        pass
    if depth <= 0.3:
        return _pole_candidate(node, reg, cfg, math.radians(cfg.arc_angle_deg))
    relaxed = replace(cfg, pierce_clearance=0.0, line_clearance=min(cfg.line_clearance, 0.25 * depth))
    best: Optional[Tuple[float, Candidate]] = None
    starts = _start_positions(node.contour, cfg)
    if node.contour.is_circle:
        starts = [(0, i / 16.0) for i in range(16)]
    for k, t in starts:
        seg = node.contour.segs[k]
        s, h = seg.point_at(t), seg.tangent_at(t)
        # u úzkých děr (písmena, šířka tahu ~1 mm) i velmi malý poloměr nájezdu
        for r in (cfg.arc_radius, cfg.arc_radius * 0.5, max(0.2, cfg.arc_radius * 0.25), 0.1, 0.05):
            for f in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5):
                total = f * depth - r                  # f = 1: propal ve vzdálenosti ``depth`` od kontury = střed
                al = min(cfg.approach_len, 0.25 * total)
                pl = total - al
                if pl < min(0.5, 0.3 * depth) or al < min(0.1, cfg.approach_len):   # silný plech: přísun 0 je v pořádku
                    continue
                lead = make_lead_in(s, h, pl, al, r, angle)
                if not _lead_in_ok(lead, reg, relaxed):
                    continue
                score = ShPoint(lead.pierce).distance(reg.scrap.boundary)
                if best is None or score > best[0]:
                    best = (score, Candidate(k, t, lead, 1, valid=True, centre=True))
                break
    if best is None:
        return _pole_candidate(node, reg, cfg, angle)
    return best[1]


def _pole_candidate(node: Node, reg: _Region, cfg: LeadConfig, angle: float) -> Optional[Candidate]:
    """Velmi úzká díra (tah písmena ~1 mm): propal v nejširším místě díry a nejkratší nájezd k nejbližšímu
    bodu kontury s malým obloukem. Hlídá se jen to, aby nájezd ležel v díře."""
    try:
        from shapely.ops import polylabel
        geom = reg.scrap if reg.scrap.geom_type == "Polygon" else max(reg.scrap.geoms, key=lambda g: g.area)
        pole = polylabel(geom, tolerance=0.005)
    except Exception:   # pragma: no cover
        return None
    pp = (pole.x, pole.y)
    best_kt = None
    for k, seg in enumerate(node.contour.segs):
        for i in range(1, 20):
            t = i / 20.0
            d = dist(seg.point_at(t), pp)
            if best_kt is None or d < best_kt[0]:
                best_kt = (d, k, t)
    if best_kt is None:
        return None
    d, k, t = best_kt
    seg = node.contour.segs[k]
    s, h = seg.point_at(t), seg.tangent_at(t)
    for frac in (0.9, 0.7, 0.5):
        r = max(0.02, min(0.1, 0.25 * d))
        pl = frac * d - r
        if pl < 0.02:
            continue
        lead = make_lead_in(s, h, pl, 0.0, r, angle)
        if reg.scrap_b.covers(LineString(lead_in_path_points(lead, cfg.trunc))):
            return Candidate(k, t, lead, 1, valid=True, centre=True)
    return None


def _choose_exit_arc(q: Point, h: Point, reg: _Region, cfg: LeadConfig) -> Optional[Seg]:
    if cfg.out_arc_radius <= 0:
        return None
    angle = math.radians(cfg.out_arc_angle_deg)
    for f in (1.0, 0.5):
        arc = make_exit_arc(q, h, cfg.out_arc_radius * f, angle * f)
        line = LineString(exit_arc_path_points(arc, cfg.trunc))
        if not reg.scrap_b.covers(line):
            continue
        if reg.others is not None and line.distance(reg.others) < cfg.line_clearance:
            continue
        return arc
    return None


# ===================================================================== bezkolizní přejezdy
def _around_hull(a: Point, b: Point, hull: BaseGeometry) -> Optional[List[Point]]:
    """Nejkratší cesta z a do b kolem konvexního mnohoúhelníku (Dijkstra ve vizibilitním grafu)."""
    if not isinstance(hull, Polygon):          # degenerovaná obálka (úsečka / bod)
        return None
    if hull.contains(ShPoint(a)) or hull.contains(ShPoint(b)):
        return None
    pts: List[Point] = [a, b] + [(float(x), float(y)) for x, y in list(hull.exterior.coords)[:-1]]
    probe = hull.buffer(-1e-4)
    if probe.is_empty:
        probe = hull
    n = len(pts)
    # Viditelnost všech dvojic bodů jedním vektorovým voláním shapely (dřív se pro každou hranu grafu
    # skládal LineString zvlášť – to byla většina času převodu). Predikát je stejný, výsledek také.
    # Viditelnost: body ``a`` a ``b`` se testují proti všem bodům vektorově (shapely). Mezi vrcholy konvexní
    # obálky je volná jen hrana obálky (sousední vrcholy); každá jiná spojnice vede vnitřkem obálky.
    shapely.prepare(probe)
    xy = np.asarray(pts, dtype=float)
    m = n - 2                                    # počet vrcholů obálky (indexy 2 .. n-1)
    blocked_m = np.ones((n, n), dtype=bool)
    k = np.arange(2, n)
    blocked_m[k, 2 + (k - 2 + 1) % m] = False
    blocked_m[k, 2 + (k - 2 - 1) % m] = False
    # Spojnice přes vrcholy ležící na přímce (obálka může mít kolineární vrcholy) vnitřkem nevede –
    # ty se ověří přesně, postupně o jeden vrchol dál, dokud je spojnice volná (u konvexní obálky
    # je pak volná i každá kratší).
    step, cand = 2, k
    while step < m and cand.size:
        tgt = 2 + (cand - 2 + step) % m
        free = ~shapely.intersects(shapely.linestrings(np.stack([xy[cand], xy[tgt]], axis=1)), probe)
        blocked_m[cand[free], tgt[free]] = False
        blocked_m[tgt[free], cand[free]] = False
        cand, step = cand[free], step + 1
    for u in (0, 1):
        r = shapely.intersects(shapely.linestrings(np.stack([np.broadcast_to(xy[u], xy.shape), xy], axis=1)), probe)
        blocked_m[u, :] = r
        blocked_m[:, u] = r

    def blocked_from(u: int) -> np.ndarray:
        return blocked_m[u]
    best = [math.inf] * n
    prev = [-1] * n
    done = [False] * n
    best[0] = 0.0
    # A*: odhad zbytku = přímá vzdálenost k cíli (konzistentní, výsledek je stejný jako u Dijkstry,
    # ale rozbalí se mnohem méně vrcholů)
    goal_d = np.hypot(xy[:, 0] - xy[1, 0], xy[:, 1] - xy[1, 1])
    heap: List[Tuple[float, int]] = [(float(goal_d[0]), 0)]
    while heap:
        _f, u = heapq.heappop(heap)
        if done[u]:
            continue
        d = float(best[u])
        done[u] = True
        if u == 1:
            break
        blocked = blocked_from(u)
        for v in range(n):
            if done[v] or v == u:
                continue
            nd = d + dist(pts[u], pts[v])
            if nd >= best[v]:
                continue
            if blocked[v]:
                continue
            best[v], prev[v] = nd, u
            heapq.heappush(heap, (nd, v))
    if prev[1] < 0:
        return None
    path = [pts[1]]
    i = 1
    while prev[i] >= 0:
        i = prev[i]
        path.append(pts[i])
    path.reverse()
    return path


def _visibility_path(pts: List[Point], probe: BaseGeometry, eps: float) -> Optional[List[Point]]:
    """Dijkstra ve vizibilitním grafu: pts[0] → pts[1], hrany nesmí vést vnitřkem ``probe``."""
    n = len(pts)
    xy = np.asarray(pts, dtype=float)
    shapely.prepare(probe)
    best = np.full(n, np.inf)
    prev = np.full(n, -1)
    done = np.zeros(n, dtype=bool)
    best[0] = 0.0
    # A*: odhad zbytku = přímá vzdálenost k cíli (konzistentní, výsledek je stejný jako u Dijkstry,
    # ale rozbalí se mnohem méně vrcholů)
    goal_d = np.hypot(xy[:, 0] - xy[1, 0], xy[:, 1] - xy[1, 1])
    heap: List[Tuple[float, int]] = [(float(goal_d[0]), 0)]
    while heap:
        _f, u = heapq.heappop(heap)
        if done[u]:
            continue
        d = float(best[u])
        done[u] = True
        if u == 1:
            break
        cand = np.nonzero(~done)[0]
        if cand.size == 0:
            break
        lens = np.hypot(xy[cand, 0] - xy[u, 0], xy[cand, 1] - xy[u, 1])
        nd = d + lens
        better = nd < best[cand]
        cand, nd = cand[better], nd[better]
        if cand.size == 0:
            continue
        lines = shapely.linestrings(np.stack([np.broadcast_to(xy[u], (cand.size, 2)), xy[cand]], axis=1))
        # krátký dotyk do eps se toleruje (stejně jako u přejezdů): testuje se proti zóně zmenšené o eps/2,
        # což je mnohem rychlejší než měřit délku průniku každé hrany (u nápisů tisíce hran)
        hit = shapely.intersects(lines, probe)
        for v, dv in zip(cand[~hit], nd[~hit]):
            best[v], prev[v] = dv, u
            heapq.heappush(heap, (float(dv + goal_d[v]), int(v)))
    if prev[1] < 0:
        return None
    path = [pts[1]]
    i = 1
    while prev[i] >= 0:
        i = int(prev[i])
        path.append(pts[i])
    path.reverse()
    return path


class Router:
    """Eviduje vyříznuté plochy a plánuje přejezdy, které je nepřejíždějí."""

    def __init__(self, cfg: PlanConfig):
        self.cfg = cfg
        self.zones: List[BaseGeometry] = []
        self.cores: List[BaseGeometry] = []     # vlastní silueta vyříznuté kontury (bez odstupu)
        self.outer: List[bool] = []             # True = obrys (celý díl), False = díra
        self.tree: Optional[STRtree] = None

    def add_cut(self, node: Node) -> None:
        z = node.polygon.buffer(self.cfg.route_clearance, 4).simplify(0.05)
        self.zones.append(z)
        self.cores.append(node.polygon)
        self.outer.append(node.kind == "outer")
        self.tree = STRtree(self.zones)

    def snapshot(self) -> int:
        return len(self.zones)

    def restore(self, n: int) -> None:
        """Vrátí stav evidence vyříznutých ploch na stav při ``snapshot()``."""
        del self.zones[n:], self.cores[n:], self.outer[n:]
        self.tree = STRtree(self.zones) if self.zones else None

    def _zone(self, i: int, ends: List[ShPoint]) -> BaseGeometry:
        """Zóna i-té vyříznuté plochy pro přejezd s koncovými body ``ends``.

        U vyříznuté DÍRY je koncový bod uvnitř zóny v pořádku (hlava je právě v díře). U vyříznutého OBRYSU
        (celého dílu) hlava končí na hraně dílu nebo těsně vedle, tedy uvnitř odstupové zóny. Ze zóny se proto
        vyřízne jen malé kolečko kolem koncového bodu (hlava z něj vyjede ven); jinde odstup zůstává,
        takže objížďka nevede po hraně dílu.
        """
        z = self.zones[i]
        if not self.outer[i]:
            return z
        inside = [e for e in ends if z.contains(e)]
        if not inside:
            return z
        r = 1.2 * self.cfg.route_clearance + 0.5
        return z.difference(unary_union([e.buffer(r, 8) for e in inside]))

    def _blockers(self, pts: List[Point]) -> List[int]:
        if self.tree is None:
            return []
        line = LineString(pts)
        ends = [ShPoint(pts[0]), ShPoint(pts[-1])]
        out: List[int] = []
        for i in self.tree.query(line, predicate="intersects"):
            i = int(i)
            z = self._zone(i, ends)
            if not self.outer[i] and (z.contains(ends[0]) or z.contains(ends[1])):
                continue                               # právě vyříznutá díra / cíl uvnitř zóny
            if line.intersection(z).length > self.cfg.cross_eps:
                out.append(i)
        return out

    def route(self, a: Point, b: Point) -> Tuple[List[Point], bool]:
        """(polyline včetně a i b, lifted) – lifted=True: bezkolizní cestu se nepodařilo najít."""
        blockers = self._blockers([a, b])
        if not blockers:
            return [a, b], False
        chosen: Set[int] = set(blockers)
        ends = [ShPoint(a), ShPoint(b)]
        for _ in range(self.cfg.route_max_depth):
            hull = unary_union([self._zone(i, ends) for i in chosen]).convex_hull
            path = _around_hull(a, b, hull)
            if path is None:
                break
            more = [i for i in self._blockers(path) if i not in chosen]
            if not more:
                return path, False
            chosen.update(more)
        # konvexní obálka nestačí (bod je mezi výpalky / v zálivu dílu) → cesta mezerami mezi výpalky
        path = self._gap_route(a, b)
        if path is not None:
            return path, False
        return [a, b], True

    def _gap_route(self, a: Point, b: Point) -> Optional[List[Point]]:
        """Nejkratší přejezd mezerami mezi vyříznutými plochami (vizibilitní graf nad jejich zónami).

        Hledá se nejdřív v okolí spojnice a–b, pak v širším; zóny se zjednoduší, aby graf zůstal malý.
        """
        if self.tree is None:
            return None
        ends = [ShPoint(a), ShPoint(b)]
        span = dist(a, b)
        for grow in (max(50.0, 0.5 * span), max(200.0, 1.5 * span), 1e7):
            win = box(min(a[0], b[0]) - grow, min(a[1], b[1]) - grow, max(a[0], b[0]) + grow, max(a[1], b[1]) + grow)
            polys = []
            for i in self.tree.query(win, predicate="intersects"):
                i = int(i)
                z = self._zone(i, ends)
                if not self.outer[i] and (z.contains(ends[0]) or z.contains(ends[1])):
                    continue
                polys.append(z)
            if not polys:
                return [a, b]
            # každá souvislá skupina výpalků → její konvexní obálka (málo vrcholů, rychlý graf);
            # skupina, ve které leží začátek nebo cíl přejezdu (záliv dílu), zůstane ve skutečném tvaru
            merged = unary_union(polys)
            comps = [g for g in getattr(merged, "geoms", [merged]) if g.geom_type == "Polygon"]
            parts = []
            for g in comps:
                hull = g.convex_hull
                if hull.contains(ends[0]) or hull.contains(ends[1]):
                    parts.append(g.simplify(0.5))
                else:
                    parts.append(hull)
            obst = unary_union(parts)
            if obst.contains(ends[0]) or obst.contains(ends[1]):
                return None
            probe = obst.buffer(-max(1e-3, 0.5 * self.cfg.cross_eps), 2)
            if probe.is_empty:
                return [a, b]
            pts: List[Point] = [a, b]
            geoms = getattr(obst, "geoms", [obst])
            for g in geoms:
                if g.geom_type != "Polygon":
                    continue
                for ring in [g.exterior, *g.interiors]:
                    for x, y in list(ring.coords)[:-1]:
                        if win.contains(ShPoint(x, y)):
                            pts.append((float(x), float(y)))
            if len(pts) > 600:
                return None
            path = _visibility_path(pts, probe, self.cfg.cross_eps)
            if path is not None:
                return path
        return None

# ===================================================================== plánovač
def _with_corner_loops(contour: Contour, L: float) -> Contour:
    """Smyčky na ostrých vnějších rozích jako v programech TruTops (8–30 mm).

    Na pravoúhlém vypouklém rohu mezi dvěma úsečkami hlava přejede roh o ``L`` ve směru hrany, opíše
    oblouk R = ``L`` o 270° do odpadu (doleva, G03) a po prodloužení další hrany se vrátí do rohu.
    Roh se tak řeže bez zastavení a nepřepálí se. Ve vzorech TruTops jsou smyčky jen na pravých úhlech
    vnějších obrysů (díry ani jiné úhly je nemají), proto se dělají jen tam.
    """
    segs = contour.segs
    n = len(segs)
    out: List[Seg] = []
    for i, s in enumerate(segs):
        out.append(s)
        nxt = segs[(i + 1) % n]
        if i == n - 1 or s.is_arc or nxt.is_arc or s.length < 3 * L or nxt.length < 3 * L:
            continue
        d1 = s.tangent_at(1.0)
        d2 = nxt.tangent_at(0.0)
        turn = math.degrees(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]))
        if not (-95.0 <= turn <= -85.0):      # vypouklý pravý úhel obrysu (CW, odpad vlevo)
            continue
        V = s.p1
        P1 = (V[0] + L * d1[0], V[1] + L * d1[1])
        nl = (-d1[1], d1[0])
        C = (P1[0] + L * nl[0], P1[1] + L * nl[1])
        P2 = (V[0] - L * d2[0], V[1] - L * d2[1])
        a0 = math.atan2(P1[1] - C[1], P1[0] - C[0])
        arc = replace(Seg.arc(C, L, a0, 1.5 * math.pi), p0=P1, p1=P2)
        out += [Seg.line(V, P1), arc, Seg.line(P2, V)]
    return Contour(out, contour.id)


class _Planner:
    def __init__(self, nodes: List[Node], settings: Settings, sheet_inner: Polygon, warnings: List[str],
                 part_of: Optional[Dict[int, int]] = None):
        self.nodes = nodes
        self.part_of = part_of or {n.id: 1 for n in nodes}
        self.cfg = settings
        self.warnings = warnings
        self.roots = [n.id for n in nodes if n.parent is None]
        self.regions = {n.id: _build_region(n, nodes, self.roots, sheet_inner) for n in nodes}
        self.cands: Dict[int, List[Candidate]] = {}
        small: List[Tuple[int, float]] = []
        for n in nodes:
            c = _candidates(n, self.regions[n.id], settings.lead)
            self.cands[n.id] = c
            if c[0].centre:
                lead = c[0].lead
                small.append((n.id + 1, lead.pierce_len + lead.approach_len))
                if len(small) > 3:
                    continue
                warnings.append(
                    f"Kontura č. {n.id + 1} (malá díra): plný nájezd se nevejde – propal u středu díry, "
                    f"nájezd zkrácen na {lead.pierce_len + lead.approach_len:.1f} mm "
                    f"(plný {settings.lead.pierce_len + settings.lead.approach_len:.1f} mm)."
                )
            elif not c[0].valid:
                warnings.append(
                    f"Kontura č. {n.id + 1} ({'díra' if n.kind == 'inner' else 'obrys'}): nenalezen "
                    "bezkolizní nájezd do odpadu – použit nouzový, zkontrolujte ručně."
                )
        if len(small) > 3:
            # u nápisů a gravur by šlo o desítky řádků – shrnout do jednoho
            lo, hi = min(x[1] for x in small), max(x[1] for x in small)
            warnings[:] = [w for w in warnings if "(malá díra)" not in w]
            warnings.append(
                f"{len(small)} malých nebo úzkých děr (např. písmena): plný nájezd se nevejde – propal uprostřed díry, "
                f"nájezd zkrácen na {lo:.1f}–{hi:.1f} mm (plný {settings.lead.pierce_len + settings.lead.approach_len:.1f} mm)."
            )
        self.router = Router(settings.plan)
        self.corner_loop = profile_for(settings.tech.profile_thickness)[0].corner_loop if settings.corner_loops else 0.0

    # ---------------------------------------------------------------- pomocné
    def _subtree(self, root: int) -> List[int]:
        out, stack = [], [root]
        while stack:
            i = stack.pop()
            out.append(i)
            stack.extend(self.nodes[i].children)
        return out

    def _entry_distance(self, cur: Point, ids: List[int]) -> float:
        """Vzdálenost k nejbližšímu možnému prvnímu propalu v díle (jen kontury bez potomků)."""
        return min(
            dist(cur, c.lead.pierce)
            for i in ids
            if not self.nodes[i].children
            for c in self.cands[i]
        )

    def _best_option(self, cur: Point, ready: List[int]):
        pc = self.cfg.plan
        opts: List[Tuple[float, int, Candidate]] = []
        for i in ready:
            scored = sorted(
                ((dist(cur, c.lead.pierce) + _VARIANT_PENALTY * c.variant, c) for c in self.cands[i]),
                key=lambda x: x[0],
            )[: pc.candidates_per_contour]
            opts += [(s, i, c) for s, c in scored]
        opts.sort(key=lambda o: o[0])
        best = None
        for low, i, c in opts[: pc.nearest_contours * pc.candidates_per_contour]:
            if best is not None and low >= best[0] - 1e-9:
                break       # přejezd není kratší než přímka – zbylé možnosti už lepší být nemůžou
            path, lifted = self.router.route(cur, c.lead.pierce)
            cost = path_length(path) + _VARIANT_PENALTY * c.variant + (_LIFT_PENALTY if lifted else 0.0)
            if best is None or cost < best[0]:
                best = (cost, i, c, path, lifted)
        assert best is not None
        return best

    def _operation(self, number: int, node: Node, cand: Candidate, travel: List[Point], lifted: bool,
                   part: int = 1) -> Operation:
        lc = self.cfg.lead
        reg = self.regions[node.id]
        contour = node.contour.rotated(cand.k, cand.t)
        if node.kind == "outer" and self.corner_loop > 0 and not contour.has_bridges:
            contour = _with_corner_loops(contour, self.corner_loop)
        over_len = min(lc.overcut, 0.5 * contour.length)
        overcut = contour.prefix(over_len) if over_len > 1e-6 else []
        if overcut:
            q, h = overcut[-1].p1, overcut[-1].tangent_at(1.0)
        else:
            q, h = contour.segs[-1].p1, contour.segs[-1].tangent_at(1.0)
        exit_arc = _choose_exit_arc(q, h, reg, lc)
        end = exit_arc.p1 if exit_arc is not None else q
        return Operation(
            number=number,
            contour_id=node.id,
            kind=node.kind,
            depth=node.depth,
            contour=contour,
            lead_in=cand.lead,
            overcut=overcut,
            exit_arc=exit_arc,
            travel=travel,
            start=contour.start,
            end=end,
            lifted=lifted,
            part=part,
        )

    # ---------------------------------------------------------------- sestavení pořadí
    def _play(self, cur: Point, seq: List[Tuple[int, Candidate]], part: int):
        """Přehraje dané pořadí (s routerem) → ([(operace, kandidát)], cena přejezdů)."""
        res: List[Tuple[Operation, Candidate]] = []
        cost = 0.0
        for i, cand in seq:
            path, lifted = self.router.route(cur, cand.lead.pierce)
            op = self._operation(0, self.nodes[i], cand, path, lifted, part)
            cost += path_length(path) + _VARIANT_PENALTY * cand.variant + (_LIFT_PENALTY if lifted else 0.0)
            self.router.add_cut(self.nodes[i])
            res.append((op, cand))
            cur = op.end
        return res, cost

    def _greedy_cluster(self, cur: Point, ids: List[int], part: int):
        todo = set(ids)
        done: Set[int] = set()
        res: List[Tuple[Operation, Candidate]] = []
        cost = 0.0
        while todo:
            ready = [i for i in todo if all(ch in done for ch in self.nodes[i].children)]
            c, i, cand, path, lifted = self._best_option(cur, ready)
            op = self._operation(0, self.nodes[i], cand, path, lifted, part)
            self.router.add_cut(self.nodes[i])
            res.append((op, cand))
            cost += c
            done.add(i)
            todo.discard(i)
            cur = op.end
        return res, cost

    def _improve(self, cur: Point, ids: List[int], part: int, greedy, cost_g: float, budget: float):
        """Zkusí pořadí zlepšit lokálním hledáním; přijme se jen když je skutečná cena přejezdů nižší."""
        items: Dict[int, Item] = {}
        for i in ids:
            opts = tuple(
                Option(c.lead.pierce, self.nodes[i].contour.segs[c.k].point_at(c.t), _VARIANT_PENALTY * c.variant)
                for c in self.cands[i]
            )
            items[i] = Item(i, opts, tuple(self.nodes[i].children))
        index = {i: {id(c): k for k, c in enumerate(self.cands[i])} for i in ids}
        seq0 = [(op.contour_id, index[op.contour_id][id(c)]) for op, c in greedy]
        if not is_valid(items, seq0):
            return None
        seq1 = optimize(cur, items, seq0, time_limit_s=budget)
        if seq1 == seq0:
            return None
        res, cost = self._play(cur, [(i, self.cands[i][o]) for i, o in seq1], part)
        if cost < cost_g - 1e-6:
            return res, cost
        return None

    # ---------------------------------------------------------------- hlavní smyčka
    # ---------------------------------------------------------------- můstky
    def _split_bridged(self, ops: List[Operation]) -> List[Operation]:
        """Kontura s můstky se pálí po úsecích: každý úsek mezi můstky má vlastní propal a nájezd z odpadu,
        bez přesahu a výjezdu (přesah by můstek přepálil). Můstky samotné se nepálí."""
        out: List[Operation] = []
        angle = math.radians(self.cfg.lead.arc_angle_deg)
        variants = self.cfg.lead.variants()
        for op in ops:
            if not op.contour.has_bridges:
                out.append(op)
                continue
            segs = op.contour.segs
            b0 = next(i for i, sg in enumerate(segs) if sg.bridge)
            seq = segs[b0 + 1:] + segs[:b0 + 1]
            pieces: List[List[Seg]] = []
            cur_piece: List[Seg] = []
            for sg in seq:
                if sg.bridge:
                    if cur_piece:
                        pieces.append(cur_piece)
                    cur_piece = []
                else:
                    cur_piece.append(sg)
            if cur_piece:
                pieces.append(cur_piece)
            if not pieces:
                continue
            # začni úsekem, ve kterém plánovač zvolil začátek řezu (S leží na začátku rotované kontury)
            first = next((k for k, pc in enumerate(pieces) if any(sg.p0 == op.start for sg in pc)), 0)
            pieces = pieces[first:] + pieces[:first]
            reg = self.regions[op.contour_id]
            prev_end: Optional[Point] = None
            for k, pc in enumerate(pieces):
                S, t = pc[0].p0, pc[0].tangent_at(0.0)
                lead = None
                for pl, al, r in variants:
                    cand = make_lead_in(S, t, pl, al, r, angle)
                    if _lead_in_ok(cand, reg, self.cfg.lead):
                        lead = cand
                        break
                if lead is None:
                    pl, al, r = variants[-1]
                    lead = make_lead_in(S, t, pl, al, r, angle)
                    self.warnings.append("Úsek mezi můstky nemá místo na plný nájezd – použit nejkratší, zkontrolujte.")
                if k == 0:
                    travel = list(op.travel[:-1]) + [lead.pierce] if op.travel else [lead.pierce]
                else:
                    travel = [prev_end, lead.pierce]
                piece = Contour(pc, op.contour.id)
                out.append(replace(op, contour=piece, lead_in=lead, overcut=[], exit_arc=None, travel=travel,
                                   start=S, end=pc[-1].p1, lifted=op.lifted if k == 0 else False))
                prev_end = pc[-1].p1
        return out

    def run(self) -> List[Operation]:
        ops: List[Operation] = []
        cur: Point = (self.cfg.plan.start_x, self.cfg.plan.start_y)
        clusters = {r: self._subtree(r) for r in self.roots}
        by_part: Dict[int, Set[int]] = {}
        for r in self.roots:
            by_part.setdefault(self.part_of[r], set()).add(r)
        parts_left = set(by_part)
        pc = self.cfg.plan
        deadline = time.monotonic() + pc.opt_time_s
        clusters_left = len(self.roots)
        self.order_gain = 0.0
        while parts_left:
            # další kus = ten s nejbližším možným prvním propalem; kus se vypálí celý (jeden podprogram SPk)
            part = min(parts_left, key=lambda k: min(self._entry_distance(cur, clusters[r]) for r in by_part[k]))
            parts_left.discard(part)
            left = set(by_part[part])
            while left:
                root = min(left, key=lambda r: self._entry_distance(cur, clusters[r]))
                left.discard(root)
                snap = self.router.snapshot()
                res, cost = self._greedy_cluster(cur, clusters[root], part)
                if pc.optimize_order and len(res) >= 3:
                    budget = max(0.0, deadline - time.monotonic()) / max(1, clusters_left)
                    self.router.restore(snap)
                    better = self._improve(cur, clusters[root], part, res, cost, budget)
                    if better is not None:
                        self.order_gain += cost - better[1]
                        res = better[0]
                    else:
                        self.router.restore(snap)
                        for op, _c in res:                 # zachovat hladový výsledek, jen obnovit stav routeru
                            self.router.add_cut(self.nodes[op.contour_id])
                clusters_left -= 1
                for op, _c in res:
                    ops.append(op)
                cur = res[-1][0].end
        ops = self._split_bridged(ops)
        for k, op in enumerate(ops, 1):
            op.number = k
            if op.lifted and k > 1:
                self.warnings.append(
                    f"Přejezd před konturou č. {k} nelze vést mimo vyříznuté plochy – "
                    "hlava přejíždí nad vyříznutým místem (zkontrolujte / zvedněte hlavu)."
                )
        return ops


# ===================================================================== veřejné API
def spacing_warnings(settings: Settings) -> List[str]:
    """Varování, když je mezera mezi kusy nebo odsazení od okraje menší než tloušťka plechu.

    Při nulové mezeře se kusy dotýkají a společná hrana se řeže dvakrát; při malé mezeře se
    můstek mezi kusy přepálí nebo zkroutí. Program se vygeneruje, jen se na to upozorní.
    """
    out: List[str] = []
    t = settings.sheet.thickness
    gap, margin = settings.part_gap, settings.sheet.margin
    if settings.quantity > 1:
        if gap <= 1e-9:
            out.append("Mezera mezi kusy je 0 mm – kusy se dotýkají a společná hrana se řeže dvakrát. "
                       f"Zadejte mezeru aspoň {t:g} mm (tloušťka plechu).")
        elif gap < t - 1e-9:
            out.append(f"Mezera mezi kusy {gap:g} mm je menší než tloušťka plechu {t:g} mm – "
                       "můstek mezi kusy se může přepálit nebo zkroutit.")
    if margin < min(t, 10.0) - 1e-9:
        out.append(f"Odsazení od okraje tabule {margin:g} mm je menší než {min(t, 10.0):g} mm – "
                   "kraj tabule nemusí být rovný a díl se může vyříznout neúplně.")
    return out


def plan_cutting(contours: List[Contour], settings: Settings) -> Plan:
    """Z orientovaných kontur v souřadnicích DXF vyrobí kompletní plán pálení na tabuli."""
    if not contours:
        raise PlanError("V DXF nebyla nalezena žádná uzavřená kontura.")
    warnings: List[str] = []
    sh = settings.sheet
    warnings += spacing_warnings(settings)

    # posun dílu: levý spodní roh = (margin, margin)
    bb = [c.bounds(settings.sample_tol) for c in contours]
    minx, miny = min(b[0] for b in bb), min(b[1] for b in bb)
    maxx, maxy = max(b[2] for b in bb), max(b[3] for b in bb)
    qty = settings.quantity
    if settings.rotate_parts:
        # otočit díl o 90°, když se tak vejde víc kusů nebo zaberou aspoň o 2 % menší plochu tabule
        w0, h0 = maxx - minx, maxy - miny
        a0 = grid_used_area(w0, h0, qty, sh.x, sh.y, sh.margin, settings.part_gap)
        a90 = grid_used_area(h0, w0, qty, sh.x, sh.y, sh.margin, settings.part_gap)
        if a90 < 0.98 * a0:
            contours = [c.rotated90() for c in contours]
            bb = [c.bounds(settings.sample_tol) for c in contours]
            minx, miny = min(b[0] for b in bb), min(b[1] for b in bb)
            maxx, maxy = max(b[2] for b in bb), max(b[3] for b in bb)
            warnings.append("Díl je na tabuli otočený o 90° – vejde se tak lépe. Pokud záleží na směru "
                            "válcování, vypněte „Otáčet díly“.")
    shifted = [c.translated(sh.margin - minx, sh.margin - miny) for c in contours]
    w, h = maxx - minx, maxy - miny

    # kopie dílu (mřížka); jeden kus se na tabuli vždy položí, i když se nevejde (jen varování)
    try:
        offsets = grid_offsets(w, h, qty, sh.x, sh.y, sh.margin, settings.part_gap) if qty > 1 else [(0.0, 0.0)]
    except ValueError as e:
        raise PlanError(str(e)) from e
    all_contours = [c.translated(dx, dy) if (dx or dy) else c for dx, dy in offsets for c in shifted]
    cells = [(sh.margin + dx, sh.margin + dy, sh.margin + dx + w, sh.margin + dy + h) for dx, dy in offsets]
    plan = _plan_cells(all_contours, cells, settings, warnings, check_fit=True)
    plan.placements = [(plan.part_x + dx, plan.part_y + dy) for dx, dy in offsets] if qty > 1 else []
    return plan


def plan_multi(items: List[Tuple[str, List[Contour], int]], settings: Settings) -> Tuple[Plan, List[int]]:
    """Více různých dílů (seznam DXF s počty kusů) na jedné tabuli.

    Díly se rozloží po řadách (``shelf_pack``); co se nevejde, se vynechá. Vrací (plán, počet umístěných kusů
    každého dílu).
    """
    sh = settings.sheet
    warnings: List[str] = spacing_warnings(replace(settings, quantity=2))
    norm: List[Tuple[List[Contour], float, float]] = []
    for _name, cs, _q in items:
        bb = [c.bounds(settings.sample_tol) for c in cs]
        minx, miny = min(b[0] for b in bb), min(b[1] for b in bb)
        maxx, maxy = max(b[2] for b in bb), max(b[3] for b in bb)
        norm.append(([c.translated(-minx, -miny) for c in cs], maxx - minx, maxy - miny))
    placed, rot = shelf_pack_rotating([(w, h, q) for (_c, w, h), (_n, _cs, q) in zip(norm, items)],
                                      sh.x, sh.y, sh.margin, settings.part_gap, settings.rotate_parts)
    turned = []
    for k, r in enumerate(rot):
        if r:
            cs, w, h = norm[k]
            cs = [c.rotated90() for c in cs]
            bb = [c.bounds(settings.sample_tol) for c in cs]
            minx, miny = min(b[0] for b in bb), min(b[1] for b in bb)
            norm[k] = ([c.translated(-minx, -miny) for c in cs], h, w)
            turned.append(items[k][0])
    if turned:
        warnings.append(f"Otočeno o 90°, aby se díly na tabuli vešly lépe: {', '.join(turned)}. Pokud záleží na směru "
                        "válcování, vypněte „Otáčet díly“.")
    if not placed:
        raise PlanError("Na tabuli se nevejde ani jeden kus.")
    # pořadí kusů: odspodu, zleva (jako mřížka u jednoho dílu)
    placed.sort(key=lambda p: (round(p[2], 3), p[1]))
    counts = [0] * len(items)
    all_contours: List[Contour] = []
    cells = []
    for i, x, y in placed:
        cs, w, h = norm[i]
        counts[i] += 1
        all_contours += [c.translated(x, y) for c in cs]
        cells.append((x, y, x + w, y + h))
    plan = _plan_cells(all_contours, cells, settings, warnings, check_fit=False)
    plan.placements = [(x, y) for _i, x, y in placed]
    plan.part_type = [i for i, _x, _y in placed]
    plan.types = []
    for k, ((name, _cs, _q), (_ncs, w, h)) in enumerate(zip(items, norm)):
        info: Dict[str, Any] = {"name": name, "w": w, "h": h, "area": 0.0, "cg": (0.5 * w, 0.5 * h)}
        if k in plan.part_type:
            j = plan.part_type.index(k)
            area, (cx, cy) = plan.part_stats[j + 1]
            px, py = plan.placements[j]
            info.update(area=area, cg=(cx - px, cy - py))
        plan.types.append(info)
    return plan, counts


def _plan_cells(all_contours: List[Contour], cells, settings: Settings, warnings: List[str],
                check_fit: bool) -> Plan:
    """Společná část plánování: topologie, číslo kusu podle buňky, plánovač a souhrn prvního kusu."""
    sh = settings.sheet
    nodes = build_topology(all_contours, settings.sample_tol, warnings)
    if not nodes:
        raise PlanError("Po zpracování nezůstala žádná platná kontura.")

    # číslo kusu každé kontury = buňka, do které padá střed jejího obalu
    eps = 1e-6
    part_of: Dict[int, int] = {}
    for n in nodes:
        bx0, by0, bx1, by1 = n.polygon.bounds
        mx, my = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)
        part_of[n.id] = next(
            (k + 1 for k, (x0, y0, x1, y1) in enumerate(cells) if x0 - eps <= mx <= x1 + eps and y0 - eps <= my <= y1 + eps),
            1,
        )

    first = [n for n in nodes if part_of[n.id] == 1]
    first_roots = [n for n in first if n.parent is None]
    pminx = min(n.polygon.bounds[0] for n in first_roots)
    pminy = min(n.polygon.bounds[1] for n in first_roots)
    pmaxx = max(n.polygon.bounds[2] for n in first_roots)
    pmaxy = max(n.polygon.bounds[3] for n in first_roots)
    if check_fit and (pmaxx + sh.margin > sh.x or pmaxy + sh.margin > sh.y):
        warnings.append(
            f"Díl ({pmaxx - pminx:.1f} × {pmaxy - pminy:.1f} mm) se i s odsazením {sh.margin:.0f} mm "
            f"nevejde na tabuli {sh.x:.0f} × {sh.y:.0f} mm."
        )

    sheet_inner = box(sh.edge_clearance, sh.edge_clearance, sh.x - sh.edge_clearance, sh.y - sh.edge_clearance)
    planner = _Planner(nodes, settings, sheet_inner, warnings, part_of)
    ops = planner.run()

    # plocha a těžiště každého kusu (obrysy +, díry −)
    stats: Dict[int, List[float]] = {}
    for n in nodes:
        a = abs(n.contour.signed_area()) * (1.0 if n.kind == "outer" else -1.0)
        c = n.polygon.centroid
        st = stats.setdefault(part_of[n.id], [0.0, 0.0, 0.0])
        st[0] += a
        st[1] += a * c.x
        st[2] += a * c.y
    area, sx, sy = stats.get(1, [0.0, 0.0, 0.0])
    centroid = (sx / area, sy / area) if abs(area) > 1e-9 else (pminx, pminy)

    plan = Plan(
        operations=ops,
        sheet_x=sh.x,
        sheet_y=sh.y,
        part_x=pminx,
        part_y=pminy,
        part_w=pmaxx - pminx,
        part_h=pmaxy - pminy,
        part_area=area,
        centroid=centroid,
        warnings=warnings,
        placements=[],
        order_gain_mm=planner.order_gain,
    )
    plan.part_stats = {k: (v[0], (v[1] / v[0], v[2] / v[0]) if abs(v[0]) > 1e-9 else (0.0, 0.0))
                       for k, v in stats.items()}
    return plan
