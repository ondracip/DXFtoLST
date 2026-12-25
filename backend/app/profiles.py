"""Technologické profily podle tloušťky – vytěženo z 21 programů LST (TruTops, TruLaser 3030/3060, 4 kW / 8 kW).

``data/profiles.json``: pro každou známou tloušťku název technologické tabulky, plyn, postup nájezdu
(``sprint`` = SprintLine + LTT2 jako ve vzorku 5 mm, ``evap_sprint`` = 6–8 mm O2: průjezd ABDAMPFEN + SprintLine,
``evap_einst`` = 10–30 mm O2: ABDAMPFEN + EINST/SCHN),
řeznou rychlost z LTT_STAMM, tolerance tabule a řádek tabulky LEAD_IN. ``templates/ltt/<tabulka>.tpl`` je
řádek tabulky LTT_STAMM (parametry laseru, plynu, rychlostí) převzatý beze změny.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DATA = Path(__file__).parent / "data" / "profiles.json"
LTT_DIR = Path(__file__).parent / "templates" / "ltt"
LEAD_KEYS = ("pierce_len", "approach_len", "arc_radius", "out_arc_radius")


@dataclass(frozen=True)
class Profile:
    thickness: float
    table: str
    gas: str
    process: str                       # "sprint" | "evap_sprint" | "evap_einst"
    material: str
    cut_speed_mpm: float
    evap_speed_mpm: float              # rychlost průjezdu ABDAMPFEN [m/min]
    power_w: int
    nozzle: str
    sheet_tol: Tuple[float, ...]       # tolerance +, tolerance -, přepínač odpaření, poloměr odpaření, dynamika
    lead_in_row: str
    lead: Optional[Dict[str, float]]   # nájezd změřený z NC programů TruTops
    einst: Optional[Dict[str, Any]] = None   # postup evap_einst: parametry EINST, předřez, přechod na LTT2
    consumption: Optional[Dict[str, Any]] = None   # plyn / tryska / tlak / l/s pro CONSUMPTION_TIMES
    fluid_spray: int = 0                     # PROGRAM_PROPERTIES FluidSprayMode (TruTops: 1 od 15 mm)
    corner_loop: float = 0.0                 # smyčka na ostrém vnějším rohu [mm] (0 = bez smyček)


@lru_cache(maxsize=1)
def all_profiles() -> List[Profile]:
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    out = [
        Profile(
            thickness=float(v["thickness"]), table=v["table"], gas=v["gas"], process=v["process"],
            material=v["material"], cut_speed_mpm=float(v["cut_speed_mpm"]),
            evap_speed_mpm=float(v["evap_speed_mpm"]), power_w=int(v["power_w"]),
            nozzle=v["nozzle"], sheet_tol=tuple(v["sheet_tol"]), lead_in_row=v["lead_in_row"],
            lead=v.get("lead"), einst=v.get("einst"),
            consumption=v.get("consumption"), fluid_spray=int(v.get("fluid_spray", 0)),
            corner_loop=float(v.get("corner_loop", 0.0)),
        )
        for v in raw.values()
    ]
    return sorted(out, key=lambda p: p.thickness)


def known_thicknesses() -> List[float]:
    return [p.thickness for p in all_profiles()]


def profile_for(t: float) -> Tuple[Profile, bool]:
    """(nejbližší profil, přesná shoda tloušťky). Při shodě vzdálenosti vyhrává silnější."""
    ps = all_profiles()
    best = min(ps, key=lambda p: (abs(p.thickness - t), -p.thickness))
    return best, abs(best.thickness - t) < 1e-9


def interpolated_lead(t: float) -> Dict[str, float]:
    """Nájezd (propal, přísun, poloměry) z naměřených profilů; mezi nimi lineárně, mimo ně nejbližší."""
    pts = [p for p in all_profiles() if p.lead]
    if t <= pts[0].thickness:
        return dict(pts[0].lead or {})
    if t >= pts[-1].thickness:
        return dict(pts[-1].lead or {})
    for a, b in zip(pts, pts[1:]):
        if a.thickness <= t <= b.thickness:
            f = (t - a.thickness) / (b.thickness - a.thickness)
            la, lb = a.lead or {}, b.lead or {}
            out = {k: round(la[k] + f * (lb[k] - la[k]), 2) for k in LEAD_KEYS}
            near = a if f < 0.5 else b                       # přesah podle bližšího profilu (silný plech: 0)
            if "overcut" in (near.lead or {}):
                out["overcut"] = (near.lead or {})["overcut"]
            return out
    return {}


def ltt_rows(table: str) -> str:
    return (LTT_DIR / f"{table}.tpl").read_bytes().decode("cp1250")
