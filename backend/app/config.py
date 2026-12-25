"""Pevné konstanty stroje, materiálu a technologie.

Hodnoty jsou zatím "hardcoded" podle vzorového programu 12603551.LST
(TruLaser 3060 / L66, Sinumerik 840D, St37 5 mm, N2, 4000 W, tabule 3650 x 1500).
Až budete chtít technologické tabulky parametrizovat, stačí upravit tento soubor
a statické bloky v ``templates/`` (LTT_STAMM apod.).
"""
from __future__ import annotations

import math

from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Tuple

from .profiles import interpolated_lead, known_thicknesses, profile_for


REF_THICKNESS = 5.0        # jediná tloušťka, pro kterou je technologie ověřená vzorkem LST
MIN_THICKNESS = 0.5
MAX_THICKNESS = 30.0
MAX_QUANTITY = 500


def _r(v: float, nd: int = 2) -> float:
    return round(v, nd)


def thickness_rules(t: float) -> Dict[str, float]:
    """Výchozí nájezdy / výjezdy / odstupy podle tloušťky materiálu [mm].

    Propal, přísun a poloměry jsou změřené z NC vašich programů (2, 4, 5, 8 mm; mezi nimi lineární
    interpolace), pro 5 mm přesně ze vzorku (5,7 + 0,3, R0,8). Přesah a odstupy jsou odhad
    (škálování s tloušťkou) – v NC programech je nešlo spolehlivě změřit. Každou hodnotu lze přepsat.
    """
    if not (MIN_THICKNESS <= t <= MAX_THICKNESS):
        raise ValueError(f"Tloušťka materiálu musí být {MIN_THICKNESS:g}–{MAX_THICKNESS:g} mm.")
    measured = interpolated_lead(t)      # nájezd změřený z NC vašich programů (2, 4, 5, 8 mm); mezi nimi lineárně
    return {
        "pierce_len": measured["pierce_len"],
        "approach_len": measured["approach_len"],
        "arc_radius": measured["arc_radius"],
        # přesah: u silného plechu (10–30 mm) TruTops končí řez přesně v bodě startu (změřeno: 0 mm)
        "overcut": _r(measured["overcut"]) if "overcut" in measured else _r(max(0.5, 0.2 * t)),
        "out_arc_radius": measured["out_arc_radius"],
        # odstup propalu od hrany: 0,4 × tloušťka, ale nejvýš 90 % délky nájezdu – jinak by
        # od 20 mm (8 mm odstup proti 7,5 mm nájezdu) nešel žádný nájezd a použil by se nouzový
        "pierce_clearance": _r(min(max(1.5, 0.4 * t),
                                   0.9 * (measured["pierce_len"] + measured["approach_len"]))),
        "line_clearance": _r(max(0.25, 0.05 * t)),
        "min_segment_len": _r(max(4.0, 0.8 * t)),
        "route_clearance": _r(max(3.0, 0.6 * t)),
        # okraj tabule: TruTops 10 mm u všech tlouštěk (74 programů 2–30 mm)
        "margin": 10.0,
        "part_gap": part_gap_for(t, measured),
    }


def part_gap_for(t: float, measured: Dict[str, float]) -> float:
    """Výchozí mezera mezi kusy [mm].

    TruTops skládá díly s mezerou kolem 10 mm (2–6 mm) a 11–12 mm (8–30 mm). Aplikace ale potřebuje,
    aby se nájezd obrysu vešel do mezery i s odstupem propalu od sousedního dílu: dosah nájezdu
    (propal + přísun + poloměr) + odstup propalu. U tenkého plechu tak vychází 10–12 mm jako v TruTops,
    u silného víc (20 mm: 18, 30 mm: 30) – pořád méně než dřívější dvojnásobek tloušťky (40 a 60 mm).
    """
    reach = measured["pierce_len"] + measured["approach_len"] + measured["arc_radius"]
    pc = min(max(1.5, 0.4 * t), 0.9 * (measured["pierce_len"] + measured["approach_len"]))
    base = 10.0 if t < 7.5 else 12.0
    return float(max(base, math.ceil(reach + pc)))


@dataclass(frozen=True)
class SheetConfig:
    x: float = 3650.0            # rozměr tabule X [mm]
    y: float = 1500.0            # rozměr tabule Y [mm]
    thickness: float = 5.0       # tloušťka [mm]
    material: str = "St37-50"
    density: float = 8.0         # kg/dm3 – tak počítá TruTops hmotnost tabule (219 kg ve vzorku)
    margin: float = 10.0         # odsazení dílu od rohu tabule (X i Y) – ve vzorku 10 / 10
    edge_clearance: float = 3.0  # minimální vzdálenost nájezdu od okraje tabule
    used_y_offset: float = 12.0  # "použitá výška" = okraj dílu + 12 mm (TOPS_DATA 641)


@dataclass(frozen=True)
class TechConfig:
    table: str = "ST050MD0-N2S0-30-2"   # název technologické tabulky (LTT_STAMM)
    profile_thickness: float = 5.0      # tloušťka profilu z profiles.json, ze kterého tabulka pochází
    # postup: sprint (2–5 mm, N2) | evap_sprint (6–8 mm, O2: předchozí průjezd ABDAMPFEN + SprintLine)
    #         | evap_einst (10–30 mm, O2: průjezd ABDAMPFEN, propal EINST/SCHN, od 20 mm předřez VORSCHNITT)
    process: str = "sprint"
    cut_speed_mpm: float = 4.7          # SCHN-GR-N rychlost [m/min] z LTT_STAMM
    evap_speed_mpm: float = 15.0        # ABDA rychlost průjezdu odpaření [m/min] (jen postup evap_*)
    overhead_s_per_contour: float = 1.05  # propal + zrychlení; kalibrováno na vzorek (6,95 min / 162 kontur)
    rapid_speed_mpm: float = 141.0      # F141000
    gas_l_per_s: float = 19.14          # kalibrováno na CONSUMPTION_TIMES ve vzorku
    # Řádky NC programu přesně podle vzorku:
    pierce_cmd: str = 'TC_LASER_ON(9,"{table}",10,110);SprintLine'
    cut_cmd: str = 'TC_LASER_ON(11,"{table}",0,100);LTT2'
    comp_cmd: str = "TC_LASERCORR_ON(T_LEFT)"
    off_cmd: str = "TC_LASER_OFF(3);SprintLine_ENDE"
    abd_cmd: str = 'TC_LASER_ON(11,"{table}",0,400);ABDAMPFEN_SprintLine'   # odpaření okují před řezem (6–8 mm)
    abd_off_cmd: str = "TC_LASER_OFF(3);ABDAMPFEN-ENDE_SprintLine"
    # silný plech (evap_einst) – podle programů TruTops 10–30 mm:
    einst_cmd: str = 'TC_LASER_ON(1,"{table}",10,100);EINST/SCHN'   # propal + řez přímky nájezdu
    precut_len: float = 0.0             # předřez po přímce nájezdu tam a zpět [mm] (20 mm: 6, 25–30 mm: 8)
    precut_cmd: str = "F282000;VORSCHNITT"
    after_precut_cmd: str = ""          # po předřezu, např. TC_LASER_ON(5,"{table}",0,110)
    ltt2_cmd: str = ""                  # přechod na řeznou technologii po přímce nájezdu (12–25 mm)
    einst_off_cmd: str = "TC_LASER_OFF(1);SCHNEIDENENDE"


@dataclass(frozen=True)
class LeadConfig:
    # Nájezd (lead-in): propalová přímka -> krátká přímka -> tečný oblouk na kontuře.
    # Ve vzorku: 5.7 + 0.3 mm u 150 ze 162 kontur, zkrácená varianta 4.88 + 0.26 mm u 12 kontur
    # (to je druhá položka v ``variants``), poloměr 0.8 u všech. TruTops navíc naklání přímku o 5–9°
    # (oblouk 96–99°); tento generátor používá kolmý nájezd s obloukem 90°.
    pierce_len: float = 5.7      # přímka s technologií "SprintLine" (TC_LASER_ON 9)
    approach_len: float = 0.3    # přímka s řeznou technologií (TC_LASER_ON 11)
    arc_radius: float = 0.8
    arc_angle_deg: float = 90.0
    # Výjezd (lead-out): přesah po kontuře (overcut) + volitelný tečný oblouk do odpadu.
    overcut: float = 1.0
    out_arc_radius: float = 0.8  # 0 = bez výjezdového oblouku
    out_arc_angle_deg: float = 90.0
    # Pomocné prahy validace
    min_segment_len: float = 4.0     # kratší prvky nejsou kandidáty pro start kontury
    line_clearance: float = 0.25     # min. odstup dráhy nájezdu od materiálu [mm]
    pierce_clearance: float = 2.0    # min. odstup bodu propalu od hrany [mm]
    trunc: float = 0.5               # posledních 0,5 mm oblouku u kontury se neověřuje (je tečný)
    max_candidates_per_contour: int = 24

    def variants(self) -> List[Tuple[float, float, float]]:
        """(propalová přímka, přímka řezu, poloměr) – od plného nájezdu po nejkratší nouzový."""
        pl, al, r = self.pierce_len, self.approach_len, self.arc_radius
        return [
            (pl, al, r),
            (pl * 0.856, al * 0.867, r),     # zkrácená varianta ze vzorku (4.88 + 0.26)
            (pl * 0.65, al, r),
            (pl * 0.4, al, r),
            (max(pl * 0.2, 0.5), min(al, 0.2), r * 0.6),
            (0.4, 0.2, r * 0.5),
        ]


@dataclass(frozen=True)
class PlanConfig:
    start_x: float = 0.0             # odkud hlava startuje (souřadnice tabule)
    start_y: float = 0.0
    nearest_contours: int = 10       # kolik nejbližších kontur se vyhodnotí s ohledem na kolize
    candidates_per_contour: int = 2  # kolik nejbližších startů kontury se vyhodnotí
    route_clearance: float = 3.0     # odstup objížďky kolem vyříznutých děr [mm]
    cross_eps: float = 0.2           # přejezd přes vyříznutou plochu kratší než 0,2 mm se toleruje
    route_max_depth: int = 6
    optimize_order: bool = True      # lokální hledání lepšího pořadí kontur
    opt_time_s: float = 3.0          # časový limit optimalizace pořadí (celý program) [s]


@dataclass(frozen=True)
class Settings:
    sheet: SheetConfig = field(default_factory=SheetConfig)
    tech: TechConfig = field(default_factory=TechConfig)
    lead: LeadConfig = field(default_factory=LeadConfig)
    plan: PlanConfig = field(default_factory=PlanConfig)
    join_tol: float = 0.01           # tolerance spojování koncových bodů v DXF [mm]
    repair_gap: float = 2.0          # automaticky spojit mezery v kresbě do této vzdálenosti [mm] (0 = vypnuto)
    gap_mode: str = "bridge"         # mezery nad 0,1 mm: "bridge" = ponechat jako můstky, "join" = spojit
    rotate_parts: bool = True        # otočit díly o 90°, když se tak na tabuli vejdou lépe
    corner_loops: bool = True        # smyčky na pravoúhlých vnějších rozích (TruTops, 8–30 mm)
    sample_tol: float = 0.01         # chordální tolerance vzorkování oblouků [mm]
    repeats: int = 1                 # počet opakování programu (SollAnzahl)
    quantity: int = 1                # počet kusů (kopií dílu) na jedné tabuli
    part_gap: float = 10.0           # mezera mezi kopiemi dílu [mm]
    program_suffix: str = "_1"

    @property
    def tech_matched(self) -> bool:
        """Technologie v LST odpovídá zadané tloušťce: známý profil a postup, který se generuje.

        Generují se všechny tři postupy: sprint (2–5 mm), evap_sprint (6–8 mm) a evap_einst (10–30 mm,
        ABDAMPFEN + EINST/SCHN, od 20 mm předřez) podle programů TruTops.
        """
        return abs(self.sheet.thickness - self.tech.profile_thickness) < 1e-9 and self.tech.process in (
            "sprint", "evap_sprint", "evap_einst")

    def tech_note(self) -> str:
        """Text varování, když technologie v LST neodpovídá zadané tloušťce (prázdný řetězec = vše sedí)."""
        if self.tech_matched:
            return ""
        t = self.sheet.thickness
        prof, exact = profile_for(t)
        if exact:
            return (
                f"Tloušťka {t:g} mm ({prof.gas}, {prof.power_w // 1000} kW): TruTops u ní používá jiný postup nájezdu "
                "(odpaření ABDAMPFEN + propal EINST/SCHN). Do LST se vkládá správná technologická tabulka "
                f"{prof.table}, ale dráhy NC se generují postupem pro tenký plech – program nelze použít "
                "bez překontrolování a úpravy v TruTops."
            )
        known = ", ".join(f"{k:g}" for k in known_thicknesses())
        return (
            f"Tloušťka {t:g} mm nemá v databázi profil (známé tloušťky: {known} mm). Použita technologie "
            f"nejbližší tloušťky {prof.thickness:g} mm ({prof.table}); nájezdy jsou interpolované. "
            "Technologii je nutné doplnit v TruTops."
        )

    def with_overrides(self, o: Dict[str, Any]) -> "Settings":
        """Přepíše vybrané hodnoty z API (None se ignoruje).

        Zadaná tloušťka přepočítá všechny výchozí hodnoty (``thickness_rules``);
        výslovně zadané hodnoty mají vždy přednost před přepočtem.
        """
        o = {k: v for k, v in o.items() if v is not None}
        rules: Dict[str, float] = thickness_rules(float(o["thickness"])) if "thickness" in o else {}
        m: Dict[str, Any] = {**rules, **o}
        lead_keys = {"overcut", "out_arc_radius", "pierce_len", "arc_radius", "approach_len",
                     "pierce_clearance", "line_clearance", "min_segment_len"}
        sheet_keys = {"margin", "thickness"}
        plan_keys = {"start_x", "start_y", "route_clearance", "optimize_order"}
        sheet_over = {k: float(v) for k, v in m.items() if k in sheet_keys}
        tech = self.tech
        if "thickness" in m:
            prof, _exact = profile_for(float(m["thickness"]))
            tech = replace(tech, table=prof.table, cut_speed_mpm=prof.cut_speed_mpm, evap_speed_mpm=prof.evap_speed_mpm,
                           profile_thickness=prof.thickness, process=prof.process)
            if prof.einst:
                e = prof.einst
                tech = replace(
                    tech,
                    einst_cmd=f'TC_LASER_ON(1,"{{table}}",{e["einst"]});EINST/SCHN',
                    precut_len=float(e.get("precut") or 0.0),
                    after_precut_cmd=(f'TC_LASER_ON(5,"{{table}}",{e["after_precut"]})' if e.get("after_precut") else ""),
                    ltt2_cmd='TC_LASER_ON(5,"{table}",0,100);LTT2' if e.get("ltt2_after_line") else "",
                )
            # materiál vždy podle profilu, ze kterého je tabulka (u neznámé tloušťky třeba 7 mm -> St37-80),
            # jinak by deska nesla materiál, který TruTops nezná, a nesouhlasila s tabulkou
            sheet_over["material"] = prof.material  # type: ignore[assignment]
        if "sheet_x" in m:
            sheet_over["x"] = float(m["sheet_x"])
        if "sheet_y" in m:
            sheet_over["y"] = float(m["sheet_y"])
        # přejezdy vedou mezerami mezi díly: odstup objížďky nejvýš 40 % mezery, jinak se do užší mezery
        # nevejde a hlava by jela nad vyříznutými díly (TruTops jezdí i 11,6mm mezerami u 25 mm)
        if "route_clearance" not in o:
            gap_now = float(m.get("part_gap", self.part_gap))
            rc = float(m.get("route_clearance", self.plan.route_clearance))
            m["route_clearance"] = _r(min(rc, max(1.0, 0.4 * gap_now)))
        qty = int(m.get("quantity", self.quantity))
        if not (1 <= qty <= MAX_QUANTITY):
            raise ValueError(f"Počet kusů musí být 1–{MAX_QUANTITY}.")
        return replace(
            self,
            lead=replace(self.lead, **{k: v for k, v in m.items() if k in lead_keys}),
            sheet=replace(self.sheet, **sheet_over),
            tech=tech,
            plan=replace(self.plan, **{k: v for k, v in m.items() if k in plan_keys}),
            join_tol=m.get("join_tol", self.join_tol),
            repair_gap=float(m.get("repair_gap", self.repair_gap)),
            gap_mode=str(m.get("gap_mode", self.gap_mode)),
            corner_loops=bool(m.get("corner_loops", self.corner_loops)),
            rotate_parts=bool(m.get("rotate_parts", self.rotate_parts)),
            quantity=qty,
            part_gap=float(m.get("part_gap", self.part_gap)),
        )


DEFAULT_SETTINGS = Settings()
