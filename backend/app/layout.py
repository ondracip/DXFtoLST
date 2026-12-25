"""Rozmístění kopií dílu na tabuli (mřížka) – čistá matematika bez závislostí."""
from __future__ import annotations

import math
from typing import List, Tuple

Point = Tuple[float, float]


def grid_capacity(w: float, h: float, sheet_x: float, sheet_y: float, margin: float, gap: float) -> Tuple[int, int]:
    """(sloupců, řádků), které se vejdou do tabule s odsazením ``margin`` od všech okrajů."""
    def fit(size: float, avail: float) -> int:
        if size > avail + 1e-9:
            return 0
        return int(math.floor((avail - size) / (size + gap) + 1e-9)) + 1

    return fit(w, sheet_x - 2 * margin), fit(h, sheet_y - 2 * margin)


def grid_used_area(w: float, h: float, qty: int, sheet_x: float, sheet_y: float, margin: float, gap: float
                   ) -> float:
    """Plocha obdélníku, který zabere ``qty`` kusů v mřížce (inf, když se nevejdou)."""
    cols, rows = grid_capacity(w, h, sheet_x, sheet_y, margin, gap)
    if cols * rows < qty or qty < 1:
        return math.inf
    c = min(qty, cols)
    r = -(-qty // c)
    return (c * w + (c - 1) * gap) * (r * h + (r - 1) * gap)


def grid_offsets(w: float, h: float, qty: int, sheet_x: float, sheet_y: float, margin: float, gap: float
                 ) -> List[Point]:
    """Posuny kopií vůči prvnímu kusu (ten je v (0, 0)); plní se po řádcích zleva doprava, odspodu.

    ValueError, když se ``qty`` kusů na tabuli nevejde.
    """
    cols, rows = grid_capacity(w, h, sheet_x, sheet_y, margin, gap)
    if cols * rows < qty:
        raise ValueError(
            f"Na tabuli {sheet_x:g} × {sheet_y:g} mm se při mezeře {gap:g} mm a odsazení {margin:g} mm "
            f"vejde nejvýše {cols * rows} kusů dílu {w:.1f} × {h:.1f} mm, požadováno {qty}."
        )
    out: List[Point] = []
    for i in range(qty):
        r, c = divmod(i, cols)
        out.append((c * (w + gap), r * (h + gap)))
    return out


def shelf_pack(sizes: List[Tuple[float, float, int]], sheet_x: float, sheet_y: float, margin: float, gap: float
               ) -> List[Tuple[int, float, float]]:
    """Rozložení různých dílů na tabuli po řadách (bez otáčení).

    ``sizes`` = [(šířka, výška, počet kusů)]. Díly se řadí od nejvyššího; každá řada se plní zleva doprava,
    řady odspodu. Kus, který se už nevejde, se vynechá (zkusí se další, menší díly).
    Vrací [(index dílu, x, y)] – levý spodní roh každého umístěného kusu v souřadnicích tabule.
    """
    order = sorted(range(len(sizes)), key=lambda i: (-sizes[i][1], -sizes[i][0]))
    x_max, y_max = sheet_x - margin, sheet_y - margin
    rows: List[List[float]] = []          # [y, výška řady, další volné x]
    out: List[Tuple[int, float, float]] = []
    for i in order:
        w, h, qty = sizes[i]
        for _ in range(qty):
            placed = False
            for row in rows:              # nejdřív do existující řady, kam se vejde na výšku
                if h <= row[1] + 1e-9 and row[2] + w <= x_max + 1e-9:
                    out.append((i, row[2], row[0]))
                    row[2] += w + gap
                    placed = True
                    break
            if placed:
                continue
            y = margin if not rows else rows[-1][0] + rows[-1][1] + gap
            if y + h <= y_max + 1e-9 and margin + w <= x_max + 1e-9:
                rows.append([y, h, margin + w + gap])
                out.append((i, margin, y))
            # jinak se kus nevejde
    return out


def maxrects_pack(sizes: List[Tuple[float, float, int]], sheet_x: float, sheet_y: float, margin: float,
                  gap: float, order: List[int]) -> List[Tuple[int, float, float]]:
    """Rozložení kusů metodou volných obdélníků (MaxRects, pravidlo „co nejníž, pak co nejvíc vlevo“).

    Na rozdíl od řad (``shelf_pack``) se nízké díly vejdou i do místa vedle vysokých, takže zůstane
    souvislejší zbytek tabule. Každý kus zabírá obdélník zvětšený o ``gap``; tabule je o ``gap`` větší,
    aby poslední kus nepotřeboval mezeru k okraji (tam platí ``margin``).
    Vrací [(index dílu, x, y)] – levý spodní roh kusu v souřadnicích tabule.
    """
    W = sheet_x - 2 * margin + gap
    H = sheet_y - 2 * margin + gap
    free: List[Tuple[float, float, float, float]] = [(0.0, 0.0, W, H)]     # x, y, w, h
    out: List[Tuple[int, float, float]] = []
    eps = 1e-6
    for i in order:
        w0, h0, qty = sizes[i]
        w, h = w0 + gap, h0 + gap
        for _ in range(qty):
            best = None
            for fx, fy, fw, fh in free:
                if w <= fw + eps and h <= fh + eps:
                    key = (fy + h, fx)
                    if best is None or key < best[0]:
                        best = (key, fx, fy)
            if best is None:
                break                         # další kusy tohoto dílu se taky nevejdou
            _k, x, y = best
            out.append((i, margin + x, margin + y))
            # rozdělit každý volný obdélník, který nový kus překrývá
            nf: List[Tuple[float, float, float, float]] = []
            for fx, fy, fw, fh in free:
                if x >= fx + fw - eps or x + w <= fx + eps or y >= fy + fh - eps or y + h <= fy + eps:
                    nf.append((fx, fy, fw, fh))
                    continue
                if x > fx + eps:
                    nf.append((fx, fy, x - fx, fh))
                if x + w < fx + fw - eps:
                    nf.append((x + w, fy, fx + fw - x - w, fh))
                if y > fy + eps:
                    nf.append((fx, fy, fw, y - fy))
                if y + h < fy + fh - eps:
                    nf.append((fx, y + h, fw, fy + fh - y - h))
            # odstranit obdélníky obsažené v jiných
            nf.sort(key=lambda r: -r[2] * r[3])
            kept: List[Tuple[float, float, float, float]] = []
            for r in nf:
                if not any(r[0] >= q[0] - eps and r[1] >= q[1] - eps and r[0] + r[2] <= q[0] + q[2] + eps
                           and r[1] + r[3] <= q[1] + q[3] + eps for q in kept):
                    kept.append(r)
            free = kept
    return out


def shelf_pack_rotating(sizes: List[Tuple[float, float, int]], sheet_x: float, sheet_y: float, margin: float,
                        gap: float, allow_rotation: bool = True
                        ) -> Tuple[List[Tuple[int, float, float]], List[bool]]:
    """Rozložení různých dílů s volitelným otočením o 90° (všechny kusy jednoho dílu stejně).

    Zkouší se několik voleb otočení (nic, vše naležato, vše nastojato, každý díl zvlášť) a několik pořadí
    (od nejvyššího, nejširšího, největšího) metodou ``maxrects_pack`` i po řadách (``shelf_pack``). Vybere
    se rozložení, které umístí nejvíc kusů a zabere nejmenší obdélník tabule; otáčet se vyplatí až od 2 %
    úspory. Vrací (umístění, otočení dílů).
    """
    n = len(sizes)
    base = [False] * n
    options: List[List[bool]] = [base]
    if allow_rotation:
        options.append([h > w + 1e-9 for w, h, _q in sizes])      # naležato (delší strana podél X)
        options.append([w > h + 1e-9 for w, h, _q in sizes])      # nastojato
        for i in range(n):
            o = list(base)
            o[i] = True
            options.append(o)
    best = None
    seen = set()
    for rot in options:
        key = tuple(rot)
        if key in seen:
            continue
        seen.add(key)
        sz = [((h, w, q) if r else (w, h, q)) for (w, h, q), r in zip(sizes, rot)]
        layouts = [shelf_pack(sz, sheet_x, sheet_y, margin, gap)]
        for k in ((lambda i: (-sz[i][1], -sz[i][0])), (lambda i: (-sz[i][0], -sz[i][1])),
                  (lambda i: -sz[i][0] * sz[i][1])):
            layouts.append(maxrects_pack(sz, sheet_x, sheet_y, margin, gap, sorted(range(n), key=k)))
        for placed in layouts:
            if placed:
                ux = max(x + sz[i][0] for i, x, _y in placed) - margin
                uy = max(y + sz[i][1] for i, _x, y in placed) - margin
                area = ux * uy
            else:
                area = math.inf
            score = (-len(placed), area * (0.98 if rot == base else 1.0), sum(rot))
            if best is None or score < best[0]:
                best = (score, placed, list(rot))
    assert best is not None
    return best[1], best[2]
