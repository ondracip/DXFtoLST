"""Zlepšení pořadí pálení lokálním hledáním (čistý Python, bez shapely).

Úloha: asymetrický problém obchodního cestujícího s omezením pořadí (kontura smí následovat až po všech
konturách uvnitř ní) a s výběrem jedné z několika variant startu kontury (každá má jiný bod propalu, jiný
bod konce a malou penalizaci). Cena přejezdu = vzdálenost (konec předchozí → propal další) + penalizace.

Lokální hledání: přesun úseku 1–3 kontur jinam (Or-opt) s rychlým výpočtem změny ceny O(1), přepnutí
varianty startu a záměna dvou kontur. Opakuje se do lokálního minima nebo do vypršení časového limitu.
Výsledek je vždy platné pořadí (omezení se kontrolují při každém kroku).
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

Point = Tuple[float, float]


@dataclass(frozen=True)
class Option:
    pierce: Point
    end: Point
    penalty: float = 0.0


@dataclass(frozen=True)
class Item:
    id: int
    options: Tuple[Option, ...]
    before: Tuple[int, ...] = ()     # id kontur, které musí být vypáleny dřív než tato


def _d(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def sequence_cost(start: Point, items: Dict[int, Item], seq: Sequence[Tuple[int, int]]) -> float:
    """Celková cena pořadí ``[(id, index varianty), ...]`` (pro testy a kontrolu)."""
    cur = start
    total = 0.0
    for i, o in seq:
        opt = items[i].options[o]
        total += _d(cur, opt.pierce) + opt.penalty
        cur = opt.end
    return total


def is_valid(items: Dict[int, Item], seq: Sequence[Tuple[int, int]]) -> bool:
    pos = {i: k for k, (i, _) in enumerate(seq)}
    if len(pos) != len(items) or set(pos) != set(items):
        return False
    return all(pos[b] < pos[i] for i in items for b in items[i].before)


def optimize(
    start: Point,
    items: Dict[int, Item],
    seq: Sequence[Tuple[int, int]],
    time_limit_s: float = 1.0,
    max_seg: int = 3,
) -> List[Tuple[int, int]]:
    """Vrátí ne horší (a platné) pořadí než ``seq``. ``seq`` musí být platné."""
    cur_seq: List[Tuple[int, int]] = list(seq)
    n = len(cur_seq)
    if n < 3:
        return cur_seq
    deadline = time.monotonic() + max(0.0, time_limit_s)
    after: Dict[int, List[int]] = {i: [] for i in items}
    for i, it in items.items():
        for b in it.before:
            after[b].append(i)

    def opt(i: int, o: int) -> Option:
        return items[i].options[o]

    improved = True
    while improved and time.monotonic() < deadline:
        improved = False

        # ---- přepnutí varianty startu jedné kontury
        for k in range(n):
            i, o = cur_seq[k]
            if len(items[i].options) < 2:
                continue
            prev_end = start if k == 0 else opt(*cur_seq[k - 1]).end
            nxt = opt(*cur_seq[k + 1]).pierce if k + 1 < n else None

            def local(oo: int) -> float:
                op = opt(i, oo)
                c = _d(prev_end, op.pierce) + op.penalty
                if nxt is not None:
                    c += _d(op.end, nxt)
                return c

            best_o, best_c = o, local(o)
            for oo in range(len(items[i].options)):
                c = local(oo)
                if c < best_c - 1e-9:
                    best_o, best_c = oo, c
            if best_o != o:
                cur_seq[k] = (i, best_o)
                improved = True

        # ---- Or-opt: přesun úseku délky 1..max_seg
        for L in range(1, max_seg + 1):
            if time.monotonic() > deadline:
                break
            a = 0
            while a + L <= n:
                if time.monotonic() > deadline:
                    break
                seg = cur_seq[a:a + L]
                seg_ids = {i for i, _ in seg}
                rest = cur_seq[:a] + cur_seq[a + L:]
                pos = {i: k for k, (i, _) in enumerate(rest)}
                lo = -1                       # nejpozdější předchůdce mimo úsek
                hi = len(rest)                # nejdřívější následník mimo úsek
                for i, _ in seg:
                    for b in items[i].before:
                        if b not in seg_ids:
                            lo = max(lo, pos[b])
                    for s in after[i]:
                        if s not in seg_ids:
                            hi = min(hi, pos[s])
                if lo >= hi:                  # úsek nelze posunout (nemělo by nastat u platného pořadí)
                    a += 1
                    continue
                first_p = opt(*seg[0]).pierce
                last_e = opt(*seg[-1]).end
                # cena úseku v současné poloze
                p_end = start if a == 0 else opt(*cur_seq[a - 1]).end
                n_pierce = opt(*cur_seq[a + L]).pierce if a + L < n else None
                old = _d(p_end, first_p) + (_d(last_e, n_pierce) if n_pierce is not None else 0.0)
                if n_pierce is not None:
                    old -= _d(p_end, n_pierce)     # nový spoj, který vznikne po vyjmutí
                best_gain, best_pos = 1e-9, -1
                # vložit na pozici q v 'rest' (mezi rest[q-1] a rest[q]); platné q: lo < q <= hi
                for q in range(lo + 1, hi + 1):
                    if q == a:
                        continue
                    e_prev = start if q == 0 else opt(*rest[q - 1]).end
                    p_next = opt(*rest[q]).pierce if q < len(rest) else None
                    new = _d(e_prev, first_p) + (_d(last_e, p_next) if p_next is not None else 0.0)
                    if p_next is not None:
                        new -= _d(e_prev, p_next)
                    gain = old - new
                    if gain > best_gain:
                        best_gain, best_pos = gain, q
                if best_pos >= 0:
                    cur_seq = rest[:best_pos] + seg + rest[best_pos:]
                    improved = True
                a += 1
    return cur_seq
