"""Malý interpret NC části LST (Sinumerik, G91) – slouží k ověření výstupu round-tripem.

Z řádků podprogramu SP1 (inkrementální G01/G02/G03 s X Y I J) složí absolutní pohyby
a rozdělí je na kontury podle komentářů ``;(CISLO OBRYSU:n)`` / ``;(C?SLO OBRYSU:n)``.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

Pt = Tuple[float, float]


@dataclass
class Move:
    g: str                       # G01 | G02 | G03
    p0: Pt
    p1: Pt
    center: Optional[Pt]
    laser: bool                  # True = řezný pohyb (po TC_LASER_ON, před TC_LASER_OFF)
    tech: Optional[int]          # první argument TC_LASER_ON (9 = pierce/Sprint, 11 = řez)


@dataclass
class Block:
    number: int
    moves: List[Move] = field(default_factory=list)

    @property
    def cut_moves(self) -> List[Move]:
        return [m for m in self.moves if m.laser]

    @property
    def rapid_moves(self) -> List[Move]:
        return [m for m in self.moves if not m.laser]


def extract_program(text: str, name: str) -> List[str]:
    """Řádky NC (bez START_TEXT/STOP_TEXT) podprogramu ``name`` z textu LST."""
    lines = text.replace("\r\n", "\n").split("\n")
    for i, l in enumerate(lines):
        if l.startswith(f"DA,'{name}'") and lines[i + 1] == "START_TEXT":
            out = []
            for l2 in lines[i + 2:]:
                if l2 == "STOP_TEXT":
                    return out
                out.append(l2)
    raise KeyError(name)


_NUM = r"-?\d+\.\d+"


def run_nc(lines: List[str], start: Pt) -> List[Block]:
    pos = start
    g = "G01"
    laser = False
    tech: Optional[int] = None
    blocks: List[Block] = []
    cur: Optional[Block] = None
    for raw in lines:
        m = re.match(r"N\d+\s?(.*)$", raw)
        body = (m.group(1) if m else raw).strip()
        mk = re.match(r";\(C.SLO OBRYSU:(\d+)\)", body)
        if mk:
            cur = Block(int(mk.group(1)))
            blocks.append(cur)
            continue
        if body.startswith(";") or body.startswith("MSG") or body in ("G91", "G90"):
            continue
        t = re.match(r"TC_LASER_ON\((\d+),", body)
        if t:
            laser, tech = True, int(t.group(1))
            continue
        if body.startswith("TC_LASER_OFF"):
            laser, tech = False, None
            continue
        if body.startswith("TC_") or body.startswith("M") or body.startswith("SP"):
            continue
        gm = re.match(r"(G0[123])", body)
        if gm:
            g = gm.group(1)
            body = body[len(g):]
        words = dict(re.findall(rf"([XYIJ])({_NUM})", body))
        if not words and not gm:
            continue
        if not words:        # holé "G01" apod.
            continue
        dx, dy = float(words.get("X", 0.0)), float(words.get("Y", 0.0))
        p1 = (pos[0] + dx, pos[1] + dy)
        center = None
        if g in ("G02", "G03"):
            center = (pos[0] + float(words.get("I", 0.0)), pos[1] + float(words.get("J", 0.0)))
        if cur is not None:
            cur.moves.append(Move(g, pos, p1, center, laser, tech))
        pos = p1
    return blocks


def arc_radius_error(m: Move) -> float:
    """Rozdíl poloměru na začátku a konci oblouku [mm] – řídicí systém hlásí alarm nad ~0,01."""
    assert m.center is not None
    r0 = math.dist(m.p0, m.center)
    r1 = math.dist(m.p1, m.center)
    return abs(r0 - r1)


def full_circles(block: Block) -> List[Tuple[Pt, float]]:
    out = []
    for m in block.cut_moves:
        if m.g in ("G02", "G03") and m.center and math.dist(m.p0, m.p1) < 1e-6:
            out.append((m.center, math.dist(m.p0, m.center)))
    return out
