"""Datové struktury sdílené mezi plánovačem, writerem a API (bez závislostí)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .geometry import Contour, Point, Seg
from .leadin import LeadIn


@dataclass
class Operation:
    """Jedna pálená kontura – kompletní, v souřadnicích tabule [mm]."""
    number: int                    # pořadí pálení (1..n) = "CISLO OBRYSU"
    contour_id: int
    kind: str                      # "inner" (odpad uvnitř) | "outer" (odpad vně)
    depth: int                     # hloubka zanoření (0 = vnější obrys dílu)
    contour: Contour               # orientovaná, začíná v bodě S
    lead_in: LeadIn
    overcut: List[Seg]             # přesah po kontuře
    exit_arc: Optional[Seg]        # výjezdový oblouk
    travel: List[Point]            # přejezd (G0/G01) z konce předchozí operace: [start, wp..., P]
    start: Point                   # bod S na kontuře
    end: Point                     # bod, kde laser končí
    lifted: bool = False           # přejezd nešlo vést mimo vyříznuté plochy (varování v NC)
    part: int = 1                  # číslo kusu (kopie dílu), 1..quantity

    @property
    def pierce(self) -> Point:
        return self.lead_in.pierce

    @property
    def cut_length(self) -> float:
        """Délka všech řezných pohybů včetně nájezdu a výjezdu [mm]."""
        n = sum(s.length for s in self.lead_in.segs)
        n += self.contour.length
        n += sum(s.length for s in self.overcut)
        if self.exit_arc is not None:
            n += self.exit_arc.length
        return n


@dataclass
class Plan:
    operations: List[Operation]
    sheet_x: float
    sheet_y: float
    part_x: float                 # poloha dílu (levý spodní roh) na tabuli
    part_y: float
    part_w: float                 # rozměry dílu [mm]
    part_h: float
    part_area: float              # čistá plocha dílu [mm²]
    centroid: Point               # těžiště dílu v souřadnicích tabule
    warnings: List[str] = field(default_factory=list)
    order_gain_mm: float = 0.0    # o kolik mm se optimalizací pořadí zkrátily přejezdy
    placements: List[Point] = field(default_factory=list)   # levý spodní roh každého kusu (prázdné = 1 kus v part_x/y)
    # více různých dílů (seznam DXF): popis každého druhu a druh každého kusu (index do ``types``)
    types: List[Dict[str, Any]] = field(default_factory=list)
    part_type: List[int] = field(default_factory=list)
    part_stats: Dict[int, Any] = field(default_factory=dict)   # kus -> (plocha, těžiště na tabuli)

    @property
    def copies(self) -> int:
        return max(1, len(self.placements))

    @property
    def positions(self) -> List[Point]:
        return list(self.placements) if self.placements else [(self.part_x, self.part_y)]

    def ops_of(self, part: int) -> List[Operation]:
        return [o for o in self.operations if o.part == part]

    @property
    def n_contours(self) -> int:
        return len({o.contour_id for o in self.operations})   # úseky mezi můstky = jedna kontura

    @property
    def cut_length(self) -> float:
        return sum(o.cut_length for o in self.operations)

    @property
    def rapid_length(self) -> float:
        from .geometry import path_length
        return sum(path_length(o.travel) for o in self.operations[1:])


@dataclass
class JobMeta:
    """Hlavička zakázky / programu (vše, co není geometrie)."""
    job: str                       # např. "PEW00265"
    part_id: str                   # identifikátor dílu
    program_name: str              # např. "PEW00265_1"
    date: str                      # "09.11.2026"
    time_hms: str                  # "12:14:11"
    repeats: int = 1
