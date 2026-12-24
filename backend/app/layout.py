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
