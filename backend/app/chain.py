"""Spojování jednotlivých prvků (úsečky, oblouky, kružnice) do uzavřených kontur."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Optional, Tuple

from .geometry import Contour, Point, Seg, dist


class _Nodes:
    """Shlukování koncových bodů v toleranci ``tol`` (hash mřížka)."""

    def __init__(self, tol: float):
        self.tol = max(tol, 1e-9)
        self.grid: Dict[Tuple[int, int], List[int]] = {}
        self.pts: List[Point] = []

    def find(self, p: Point) -> Optional[int]:
        gx, gy = int(math.floor(p[0] / self.tol)), int(math.floor(p[1] / self.tol))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for idx in self.grid.get((gx + dx, gy + dy), ()):
                    if dist(self.pts[idx], p) <= self.tol:
                        return idx
        return None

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


# mezery do této velikosti jsou vždy chyba exportu (spojí se); větší mohou být záměrné můstky
BRIDGE_MIN_GAP = 0.1


def repair_gaps(
    segs: List[Seg], tol: float, max_gap: float, keep_bridges: bool = False
) -> Tuple[List[Seg], List[Seg], List[Seg]]:
    """Oprava kresby před spojením do kontur.

    1. Volný konec (bod, kde končí jen jeden prvek) se spojí úsečkou s nejbližším koncovým bodem
       do vzdálenosti ``max_gap`` – typicky mezery po exportu nebo přerušená kružnice.
    2. Pak se odstraní „přečnívající“ prvky s volným koncem (např. vyznačené nájezdy, osy, značky),
       které by jinak vytvořily rozvětvení a nedají se pálit.

    Vrací (prvky pro kontury, přidané spojky, odstraněné prvky s volným koncem).
    """
    segs, _dups = find_duplicates(segs, tol)
    circles = [s for s in segs if s.is_full_circle]
    rest = [s for s in segs if not s.is_full_circle]
    nodes = _Nodes(tol)
    ends = [(nodes.get(s.p0), nodes.get(s.p1)) for s in rest]
    deg: Dict[int, int] = {}
    for a, b in ends:
        deg[a] = deg.get(a, 0) + 1
        deg[b] = deg.get(b, 0) + 1

    bridges: List[Seg] = []
    bridge_ends: List[Tuple[int, int]] = []
    if max_gap > 0:
        free = [n for n, d in deg.items() if d == 1]
        # jediná úsečka se nesmí „uzavřít“ sama na sebe
        line_mate: Dict[int, int] = {}
        for s, (a, b) in zip(rest, ends):
            if not s.is_arc:
                line_mate.setdefault(a, b)
                line_mate.setdefault(b, a)
        cell = max_gap
        grid: Dict[Tuple[int, int], List[int]] = {}
        for idx, p in enumerate(nodes.pts):
            grid.setdefault((int(math.floor(p[0] / cell)), int(math.floor(p[1] / cell))), []).append(idx)
        cands: List[Tuple[float, int, int]] = []
        for f in free:
            p = nodes.pts[f]
            gx, gy = int(math.floor(p[0] / cell)), int(math.floor(p[1] / cell))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for n in grid.get((gx + dx, gy + dy), ()):
                        if n == f or (deg.get(f) == 1 and line_mate.get(f) == n and deg.get(n) == 1):
                            continue
                        d = dist(p, nodes.pts[n])
                        if d <= max_gap:
                            cands.append((d, f, n))
        cands.sort()
        done = set()
        for d, f, n in cands:
            if f in done or (deg.get(n) == 1 and n in done):
                continue
            if any({f, n} == {a, b} for a, b in bridge_ends):
                continue
            b = Seg.line(nodes.pts[f], nodes.pts[n])
            if keep_bridges and d > BRIDGE_MIN_GAP:
                b = replace(b, bridge=True)          # můstek – v konturě zůstane, ale nepálí se
            bridges.append(b)
            bridge_ends.append((f, n))
            done.add(f)
            if deg.get(n) == 1:
                done.add(n)

    # odstranění prvků s volným koncem (opakovaně, dokud nějaké jsou)
    allsegs = rest + bridges
    alle = ends + bridge_ends
    deg = {}
    at: Dict[int, List[int]] = {}
    for i, (a, b) in enumerate(alle):
        for n in (a, b):
            deg[n] = deg.get(n, 0) + 1
            at.setdefault(n, []).append(i)
    alive = [True] * len(allsegs)
    stack = [n for n, d in deg.items() if d == 1]
    while stack:
        n = stack.pop()
        if deg.get(n, 0) != 1:
            continue
        i = next(i for i in at[n] if alive[i])
        alive[i] = False
        for m in alle[i]:
            deg[m] -= 1
            if deg[m] == 1:
                stack.append(m)
    nr = len(rest)
    # zachovej původní pořadí prvků (pořadí kontur pak zůstane stejné jako bez opravy)
    alive_ids = {id(s) for i, s in enumerate(rest) if alive[i]}
    kept = [s for s in segs if s.is_full_circle or id(s) in alive_ids]
    used_bridges = [s for k, s in enumerate(bridges) if alive[nr + k]]
    removed = [s for i, s in enumerate(rest) if not alive[i]]
    return kept + used_bridges, used_bridges, removed


def build_contours(segs: List[Seg], tol: float, max_gap: float, keep_bridges: bool = False):
    """Kontury z prvků DXF včetně automatické opravy mezer.

    Vrací (kontury, otevřené řetězy, přečnívající řetězy, spojky, varování):
    otevřené = samostatné neuzavřené čáry, přečnívající = čáry s volným koncem připojené ke kontuře.
    """
    if max_gap <= 0:
        c, o, w = chain_segments(segs, tol)
        c, o = _drop_debris(c, o, tol, w)
        return c, o, [], [], w
    _u, dups = find_duplicates(segs, tol)
    kept, bridges, removed = repair_gaps(segs, tol, max_gap, keep_bridges)
    contours, rest_open, w = chain_segments(kept, tol)
    if dups:
        w.insert(0, f"Odstraněno {len(dups)} duplicitních/nulových prvků v DXF.")
    _rc, chains, _w = chain_segments(removed, tol)
    knodes = _Nodes(tol)
    for s in kept:
        knodes.get(s.p0)
        knodes.get(s.p1)

    def touches(p: Point) -> bool:
        return knodes.find(p) is not None

    spurs = [ch for ch in chains if touches(ch[0].p0) or touches(ch[-1].p1)]
    opens = rest_open + [ch for ch in chains if not (touches(ch[0].p0) or touches(ch[-1].p1))]
    contours, opens = _drop_debris(contours, opens, tol, w)
    return contours, opens, spurs, bridges, w


DEBRIS_LEN = 0.05      # [mm] kratší „kontury“ a otevřené čáry jsou úlomky kresby (např. zbytky po rozložení SPLINE)


def _drop_debris(contours, opens, tol: float, w: List[str]):
    """Vynechá drobné úlomky kresby: kontury a otevřené řetězy kratší než DEBRIS_LEN (nebo s ~nulovou plochou).

    Bez toho se úsečka kratší než tolerance spojení (0,01 mm) brala jako „uzavřená kontura“ s jediným
    prvkem a převod spadl (Polygon potřebuje aspoň 3 různé body).
    """
    lim = max(DEBRIS_LEN, 5 * tol)
    keep = [c for c in contours if c.length >= lim]
    small_open = [o for o in opens if sum(s.length for s in o) < lim]
    n = (len(contours) - len(keep)) + len(small_open)
    if n:
        w.append(f"Vynecháno {n} drobných úlomků kresby (kratších než {lim:.2f} mm) – nepálí se.")
    return keep, [o for o in opens if sum(s.length for s in o) >= lim]


def repair_messages(open_chains, spurs, bridges, cfg) -> List[str]:
    """Texty pro uživatele o opravě kresby (společné pro kontrolu i převod)."""
    out: List[str] = []
    joined = [b for b in bridges if not b.bridge]
    kept = [b for b in bridges if b.bridge]
    if kept:
        lo, hi = min(b.length for b in kept), max(b.length for b in kept)
        size = f"{lo:.2f} mm" if hi - lo < 0.01 else f"{lo:.2f}–{hi:.2f} mm"
        out.append(f"Nalezeno {len(kept)} můstků (mezera {size}) – nepropálí se, úseky mezi nimi se pálí zvlášť "
                   "s vlastním nájezdem (oranžové značky). Spoj bude po řezu asi o šířku řezu užší. "
                   "Mezery propálit: sekce 3, „spojit“.")
    if joined:
        worst = max(s.length for s in joined)
        out.append(f"Opraveno {len(joined)} mezer v kresbě (největší {worst:.2f} mm) – konce spojeny rovnou čarou. "
                   "Zkontrolujte v náhledu (zelené značky).")
    if spurs:
        n = sum(len(c) for c in spurs)
        out.append(f"Vynecháno {n} přečnívajících čar s volným koncem (např. vyznačené nájezdy, osy, značky) – nepálí se.")
    if open_chains:
        n = sum(len(c) for c in open_chains)
        worst = max(dist(c[0].p0, c[-1].p1) for c in open_chains)
        lim = (f"větší než {cfg.repair_gap:g} mm, " if cfg.repair_gap > 0 and worst > cfg.repair_gap
               else "nejde spojit s jinou čarou, " if cfg.repair_gap > 0 else "")
        out.append(f"{len(open_chains)} otevřených řetězců ({n} prvků, vzdálenost konců až {worst:.2f} mm) – "
                   f"mezera {lim}automaticky neopraveno; nepálí se.")
    return out
