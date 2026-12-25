"""Post-processor: plán pálení -> LST (Trumpf, Sinumerik 840D).

Struktura výstupu je převzata z ukázkového programu:
    hlavička zakázky (BD..ED)  +  blok programu (BD..ED):
    EINRICHTEPLAN_INFO, ANALYTICS_DATA, PROGRAM_PROPERTIES, SHEET_TECH, MACHINE_LOAD_DATA,
    LTT_STAMM (technologie), LTT_CALLS, PARTS_IN_PROGRAM(_POS), MICROJOINT, LEAD_IN,
    TOPS_DATA, **PROGRAMM** (SP1 = kontury v G91, HP = hlavní program), CONSUMPTION_TIMES.

Statické části jsou v ``templates/*.tpl`` (vytažené ze vzorku), generuje se jen
sekce PROGRAMM a proměnná pole označená ``{{ZASTUPCE}}``.

Pozice v SP1 jsou inkrementální (G91). Přírůstky se počítají z *zaokrouhlených* absolutních
poloh (v celých tisícinách mm), takže se chyba zaokrouhlení nikdy nehromadí.
"""
from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .config import Settings, TechConfig
from .geometry import Point, Seg, path_length
from .profiles import ltt_rows, profile_for
from .models import JobMeta, Operation, Plan

TEMPLATE_DIR = Path(__file__).parent / "templates"
ENCODING = "cp1250"   # kódování původních LST (v šablonách je jen 'ä', 'ß', 'ü')


# ====================================================================== formátování
def f3(v: int) -> str:
    """Celé tisíciny mm -> '-12.345' (vždy 3 desetinná místa, bez '+', bez '-0.000')."""
    sign = "-" if v < 0 else ""
    a = abs(v)
    return f"{sign}{a // 1000}.{a % 1000:03d}"


def _axes(dx: int, dy: int) -> str:
    return (f"X{f3(dx)}" if dx else "") + (f"Y{f3(dy)}" if dy else "")


def _ij(i: int, j: int) -> str:
    return (f"I{f3(i)}" if i else "") + (f"J{f3(j)}" if j else "")


def _milli(v: float) -> int:
    return int(round(v * 1000.0))


# ====================================================================== NC builder
class NcText:
    """Skládá očíslované řádky NC programu (N10, N20, ...) a hlídá modální G-kód."""

    def __init__(self, start: Point = (0.0, 0.0)):
        self.lines: List[str] = []
        self.n = 0
        self.ix, self.iy = _milli(start[0]), _milli(start[1])
        self.modal = "G01"

    def put(self, text: str) -> None:
        self.n += 10
        sep = " " if text.startswith("MSG(") else ""      # ve vzorku: 'N10 MSG(...)', ale 'N20G91'
        self.lines.append(f"N{self.n}{sep}{text}")

    def line_to(self, p: Point) -> None:
        tx, ty = _milli(p[0]), _milli(p[1])
        dx, dy = tx - self.ix, ty - self.iy
        if dx == 0 and dy == 0:
            return
        self.put(("" if self.modal == "G01" else "G01") + _axes(dx, dy))
        self.modal, self.ix, self.iy = "G01", tx, ty

    def arc_to(self, s: Seg) -> None:
        assert s.c is not None
        full = s.is_full_circle
        tx, ty = (self.ix, self.iy) if full else (_milli(s.p1[0]), _milli(s.p1[1]))
        dx, dy = tx - self.ix, ty - self.iy
        if dx == 0 and dy == 0 and not full:
            return                                         # oblouk < 1 µm – vynechat (jinak by se četl jako kružnice)
        i = _milli(s.c[0]) - self.ix
        j = _milli(s.c[1]) - self.iy
        g = "G03" if s.sweep > 0 else "G02"
        self.put(g + _axes(dx, dy) + _ij(i, j))
        self.modal, self.ix, self.iy = g, tx, ty

    def seg_to(self, s: Seg) -> None:
        self.arc_to(s) if s.is_arc else self.line_to(s.p1)

    def force_g01(self) -> None:
        self.modal = ""      # příští přímka bude mít explicitní G01


def emit_operation(nc: NcText, op: Operation, first: bool, tech: TechConfig, number: Optional[int] = None) -> None:
    """Jedna kontura: [přejezd] propal -> kompenzace -> nájezd -> kontura -> přesah -> výjezd -> laser off."""
    nc.put(f";(CISLO OBRYSU:{op.number if number is None else number})")
    if not first:
        if op.lifted:
            nc.put(";(POZOR: PREJEZD NAD VYRIZNUTOU PLOCHOU)")
        nc.force_g01()
        for wp in op.travel[1:]:          # travel[0] = konec předchozí operace
            nc.line_to(wp)
    li = op.lead_in
    if tech.process == "evap_sprint":
        # 6–8 mm (O2): nejdřív celá dráha jako průjezd s odpařením okují (bez kompenzace a bez propalu),
        # laser off, návrat na začátek nájezdu, pak teprve vlastní propal a řez (jako v programech TruTops).
        nc.put(tech.abd_cmd.format(table=tech.table))
        _emit_path(nc, op, with_cut_cmd=False, tech=tech)
        nc.put(tech.abd_off_cmd)
        nc.force_g01()
        nc.line_to(li.segs[0].p0)
    if tech.process == "evap_einst":
        _emit_thick(nc, op, tech)
        return
    nc.put(tech.pierce_cmd.format(table=tech.table))
    nc.put(tech.comp_cmd)
    _emit_path(nc, op, with_cut_cmd=True, tech=tech)
    nc.put(tech.off_cmd)


def _emit_thick(nc: NcText, op: Operation, tech: TechConfig) -> None:
    """Silný plech 10–30 mm (O2) přesně v pořadí programů TruTops.

    1. průjezd ABDAMPFEN po nájezdu a celé kontuře (bez kompenzace), laser off, návrat na propal,
    2. ``EINST/SCHN`` – propal; od 20 mm předřez po přímce nájezdu tam a zpět (``VORSCHNITT``)
       a přepnutí ``TC_LASER_ON(5,…)``,
    3. kompenzace, přímka nájezdu, přechod na řeznou technologii ``LTT2`` (12–25 mm), oblouk, kontura,
       ``TC_LASER_OFF(1);SCHNEIDENENDE``. Přesah ani výjezd TruTops u silného plechu nedělá (0 mm),
       zadané hodnoty se ale použijí.
    """
    li = op.lead_in
    p0 = li.segs[0].p0
    nc.put(tech.abd_cmd.format(table=tech.table))
    _emit_path(nc, op, with_cut_cmd=False, tech=tech)
    nc.put(tech.abd_off_cmd)
    nc.force_g01()
    nc.line_to(p0)
    nc.put(tech.einst_cmd.format(table=tech.table))
    pre = min(tech.precut_len, li.segs[0].length)
    if pre > 1e-3:
        q = li.segs[0].point_at(pre / li.segs[0].length)
        nc.line_to(q)
        nc.put(tech.precut_cmd)
        nc.line_to(p0)
        if tech.after_precut_cmd:
            nc.put(tech.after_precut_cmd.format(table=tech.table))
    nc.put(tech.comp_cmd)
    nc.line_to(li.segs[0].p1)
    if tech.ltt2_cmd:
        nc.put(tech.ltt2_cmd.format(table=tech.table))
    nc.line_to(li.segs[1].p1)
    nc.arc_to(li.segs[2])
    for s in op.contour.segs:
        nc.seg_to(s)
    for s in op.overcut:
        nc.seg_to(s)
    if op.exit_arc is not None:
        nc.arc_to(op.exit_arc)
    nc.put(tech.einst_off_cmd)


def _emit_path(nc: NcText, op: Operation, with_cut_cmd: bool, tech: TechConfig) -> None:
    """Nájezd + kontura + přesah + výjezd (u průjezdu ABDAMPFEN bez příkazu řezné technologie)."""
    li = op.lead_in
    nc.line_to(li.segs[0].p1)             # propalová přímka (SprintLine)
    if with_cut_cmd:
        nc.put(tech.cut_cmd.format(table=tech.table))
    nc.line_to(li.segs[1].p1)             # krátká přímka řezné technologie
    nc.arc_to(li.segs[2])                 # tečný nájezdový oblouk
    for s in op.contour.segs:
        nc.seg_to(s)
    for s in op.overcut:                  # přesah (overcut) po kontuře
        nc.seg_to(s)
    if op.exit_arc is not None:           # tečný výjezd do odpadu
        nc.arc_to(op.exit_arc)


# ====================================================================== časy / spotřeby
def estimate_times(plan: Plan, tech: TechConfig, part: Optional[int] = None) -> Dict[str, float]:
    """Hrubý odhad strojního času [s] – kalibrováno na vzorek (162 kontur = 6,95 min).

    ``part`` = jen jeden kus; jinak celý program (všechny kopie dílu).
    """
    ops = plan.operations if part is None else plan.ops_of(part)
    cut_s = sum(o.cut_length for o in ops) / (tech.cut_speed_mpm * 1000.0 / 60.0)
    if tech.process in ("evap_sprint", "evap_einst"):      # průjezd ABDAMPFEN: celá dráha znovu rychlostí odpaření + návrat
        cut_s += sum(o.cut_length for o in ops) / (tech.evap_speed_mpm * 1000.0 / 60.0)
    rapid_s = sum(path_length(o.travel) for o in ops[1:]) / (tech.rapid_speed_mpm * 1000.0 / 60.0)
    over_s = len(ops) * tech.overhead_s_per_contour
    return {"cut_s": cut_s, "rapid_s": rapid_s, "overhead_s": over_s, "total_s": cut_s + rapid_s + over_s}


def _hms(minutes: float) -> str:
    total = int(round(minutes * 60))
    return f"{total // 3600:02d} : {(total % 3600) // 60:02d} : {total % 60:02d} [h:min:s]"


def _m_ss(minutes: float) -> str:
    total = int(round(minutes * 60))
    return f"{total // 60}.{total % 60:02d}"


# ====================================================================== sekce PROGRAMM
def build_sp(plan: Plan, settings: Settings, part: int = 1) -> List[str]:
    """Podprogram ``SP<part>``: kontury jednoho kusu (číslování kontur začíná od 1)."""
    ops = plan.ops_of(part)
    nc = NcText(start=ops[0].pierce)
    nc.put(f'MSG("CISLO PODPROGRAMU,SP{part}")')
    nc.put("G91")
    nc.put(f";(CISLO DILU:{part})")
    nc.put("TC_POS_LEVEL(40.0)")
    for k, op in enumerate(ops):
        emit_operation(nc, op, first=(k == 0), tech=settings.tech, number=k + 1)
    nc.put("G01")
    nc.put("G90")
    nc.put("M17")
    nc.put("M02")
    return nc.lines


def build_sp1(plan: Plan, settings: Settings) -> List[str]:
    return build_sp(plan, settings, 1)


def build_hp(plan: Plan, meta: JobMeta, settings: Settings, guid_nc: str) -> List[str]:
    sh = settings.sheet
    nc = NcText()
    nc.put(f'MSG("CISLO HLAVNIHO PROGRAMU,{meta.program_name}")')
    nc.put('MSG("CUT V21.03.55 B00 - TruLaser 3060 (L66) - SIEMENS")')
    nc.put(f'MSG("ROZMERY PLECHOVE DESKY {sh.thickness:.2f} X {sh.x:.2f} X {sh.y:.2f} ")')
    nc.put(f";(DATUM: {meta.date} CAS: {meta.time_hms})")
    nc.put(f'MSG("scope begin NcProgramGuid: {guid_nc}")')
    nc.put("G71")
    nc.put("F141000")
    nc.put('TC_MICROJOINT("MIJO-1")')
    nc.put("TC_PCS_PIERCE")
    nc.put(f";(NAZEV DESKY: {meta.program_name}.LST)")
    nc.put(f";(NAZEV PRENOSU: {meta.program_name}.LST PROGRAMOVE CYKLY: {meta.repeats})")
    nc.put(";(STROJ: L66 TYP: 51)")
    nc.put(";(RIDICI SYSTEM SIN 840D VERZE:)")
    nc.put("TC_POS_LEVEL(40.0)")
    nc.put('TC_SHEET_TECH("SHT-1");BLECHLAGE')
    nc.put('TC_SHEET_LOAD("SHL-1")')
    nc.put(";GOTOF ENTRY_LASER")
    # kusy volat v pořadí, ve kterém je naplánoval planner (nejbližší další kus), ne podle čísla –
    # objížďky ``travel`` jsou spočítané od konce předchozího kusu v tomto pořadí
    cut_order = list(dict.fromkeys(o.part for o in plan.operations))
    for i, k in enumerate(cut_order):
        ops = plan.ops_of(k)
        nc.put(";ENTRY_LASER:")
        nc.put(f";(CISLO DILU:{k} BEZNE CISLO: 1 )")
        # přejezd na první propal kusu (absolutně, G90); u 2. a dalších kusů po vypočtené objížďce
        for wp in ops[0].travel[1:-1] if i > 0 else []:
            nc.put(f"X{f3(_milli(wp[0]))}Y{f3(_milli(wp[1]))}")
        p = ops[0].pierce
        nc.put(f"X{f3(_milli(p[0]))}Y{f3(_milli(p[1]))}")
        nc.put(f"SP{k}")
        nc.put(f"TC_PART_END({k})")
    nc.put("TC_LASER_OFF(2)")
    nc.put("TC_PART_END(-1)")
    nc.put(f'MSG("scope end NcProgramGuid: {guid_nc}")')
    nc.put("G04F1")
    nc.put("M30")
    return nc.lines


# ====================================================================== šablony
def _render(template: str, ctx: Dict[str, str]) -> str:
    def repl(m: "re.Match[str]") -> str:
        key = m.group(1)
        if key not in ctx:
            raise KeyError(f"V šabloně LST chybí hodnota pro {{{{{key}}}}}")
        return ctx[key]

    out = re.sub(r"\{\{([A-Z0-9_]+)\}\}", repl, template)
    return out


def _load(name: str) -> str:
    return (TEMPLATE_DIR / name).read_bytes().decode(ENCODING)


def _consumption_rows(plan: Plan, settings: Settings, prof) -> List[str]:
    """CONSUMPTION_TIMES jako TruTops: skupina 1 (plyn), typ plynu (1 = O2, 2 = N2), doba řezu [s],
    index druhu dílu, tryska [mm], tlak [bar], 0, litry plynu, 0, 0. Jeden řádek na druh dílu.
    Hodnoty trysky, tlaku a spotřeby l/s jsou mediány z programů TruTops pro danou tloušťku."""
    c = prof.consumption or {"gas_type": 2, "nozzle_mm": 2.70, "bar": 16.7, "l_per_s": settings.tech.gas_l_per_s}
    types = plan.part_type if plan.types else [0] * plan.copies
    on: Dict[int, float] = {}
    for k, ti in enumerate(types, start=1):
        on[ti] = on.get(ti, 0.0) + estimate_times(plan, settings.tech, part=k)["cut_s"]
    return [
        f"DA,1,{c['gas_type']},{s:.2f},{ti + 1},{c['nozzle_mm']:.2f},{c['bar']:.1f},0.00,{s * c['l_per_s']:.2f},0.00,0"
        for ti, s in sorted(on.items())
    ]


def _used_y(plan: Plan) -> float:
    """Horní hrana nejvyššího kusu na tabuli."""
    if plan.types:
        return max(y + plan.types[t]["h"] for (_x, y), t in zip(plan.positions, plan.part_type))
    return max(y for _, y in plan.positions) + plan.part_h


def build_context(plan: Plan, meta: JobMeta, settings: Settings, nc_bytes: int, t: Dict[str, float]) -> Dict[str, str]:
    sh = settings.sheet
    prof, _ = profile_for(settings.tech.profile_thickness)
    lead_row, tol = prof.lead_in_row, prof.sheet_tol
    n = plan.copies
    total_min = t["total_s"] / 60.0
    part_min = total_min / n                       # čas jednoho kusu
    cut_len = plan.cut_length                      # celý program
    part_cut_len = cut_len / n
    cons_rows = _consumption_rows(plan, settings, prof)
    if plan.types:
        # více různých dílů: řádky podle druhu dílu (PARTS_IN_PROGRAM) a podle kusu (POS, PARTORDER)
        ids = [t["id"] for t in plan.types]
        pos = []
        for k, ((px, py), ti) in enumerate(zip(plan.positions, plan.part_type), start=1):
            ty = plan.types[ti]
            pos.append(
                f"DA,{k},'{meta.program_name}','{ids[ti]}',{px:.2f},{py:.2f},{ty['w']:.2f},{ty['h']:.2f},0.00,"
                f"{ty['cg'][0] + px:.2f},{ty['cg'][1] + py:.2f},0,\n"
                f"* 0,'','',1,'{ti + 1}',{ti + 1},0,-1,1"
            )
        pos_rows = "\n".join(pos)
        order = [f"DA,{k},'{meta.job}_01','{ids[ti]}','{meta.job}_{ids[ti]}','0020'"
                 for k, ti in enumerate(plan.part_type, start=1)]
        partorder_block = f"ZA,DA,{len(order)}\n" + "\n".join(order)
        pip = []
        used = sorted(set(plan.part_type))
        for ti in used:
            ty = plan.types[ti]
            parts = [k for k, x in enumerate(plan.part_type, start=1) if x == ti]
            k0 = parts[0]
            pmin = estimate_times(plan, settings.tech, part=k0)["total_s"] / 60.0
            plen = sum(o.cut_length for o in plan.ops_of(k0))
            pip.append(
                f"DA,'{meta.program_name}','0','{ids[ti]}',0,'{ids[ti]}.geo',{len(parts)},'{ids[ti]}',{pmin:.4f},\n"
                f"* {ty['area']:.2f},'','{ti + 1}','',{ty['w']:.3f},{ty['h']:.3f},1,{ty['cg'][0]:.3f},{ty['cg'][1]:.3f},"
                f"{pmin:.4f},{plen:.2f},{ti + 1},\n* 0,0.00,1"
            )
        pip_block = f"ZA,DA,{len(pip)}\n" + "\n".join(pip)
    else:
        pos_rows = "\n".join(
            f"DA,{k},'{meta.program_name}','{meta.part_id}',{px:.2f},{py:.2f},{plan.part_w:.2f},{plan.part_h:.2f},0.00,"
            f"{plan.centroid[0] - plan.part_x + px:.2f},{plan.centroid[1] - plan.part_y + py:.2f},0,\n"
            f"* 0,'','',1,'1',1,0,-1,1"
            for k, (px, py) in enumerate(plan.positions, start=1)
        )
        partorder_block = f"ZA,DA,1\nDA,1,'{meta.job}_01','{meta.part_id}','{meta.job}_{meta.part_id}','0020'"
        pip_block = (
            f"ZA,DA,1\nDA,'{meta.program_name}','0','{meta.part_id}',0,'{meta.part_id}.geo',{n},'{meta.part_id}',"
            f"{part_min:.4f},\n"
            f"* {plan.part_area:.2f},'','1','',{plan.part_w:.3f},{plan.part_h:.3f},1,"
            f"{plan.centroid[0] - plan.part_x:.3f},{plan.centroid[1] - plan.part_y:.3f},{part_min:.4f},{part_cut_len:.2f},1,\n"
            f"* 0,0.00,1"
        )
    return {
        "JOB": meta.job,
        "PART_ID": meta.part_id,
        "PROGNAME": meta.program_name,
        "DATE": meta.date,
        "REPEATS": str(meta.repeats),
        "MEMORY": str(nc_bytes),
        "SHEET_WEIGHT": f"{sh.x * sh.y * sh.thickness * sh.density * 1e-6:.2f}",
        "TIME_MIN": f"{total_min:.2f}",
        "PART_TIME_MIN2": f"{part_min:.2f}",
        "PART_MS": _m_ss(part_min),
        "PART_TIME_MIN4": f"{part_min:.4f}",
        "TOTAL_HMS": _hms(total_min),
        "PART_HMS": _hms(part_min),
        "TOTAL_MS": _m_ss(total_min),
        "CUT_LEN_TOTAL": f"{cut_len:.2f}",
        "PART_CUT_LEN": f"{part_cut_len:.2f}",
        "GUID_JOB": str(uuid.uuid4()),
        "GUID_SESSION": str(uuid.uuid4()),
        "GUID_NC": "",                                  # doplní se níž (musí být shodný s HP)
        "AREA": f"{plan.part_area:.2f}",
        "N_CONTOURS": str(plan.n_contours // n),
        "DIM_X3": f"{plan.part_w:.3f}",
        "DIM_Y3": f"{plan.part_h:.3f}",
        "DIM_X2": f"{plan.part_w:.2f}",
        "DIM_Y2": f"{plan.part_h:.2f}",
        "CG_X3": f"{plan.centroid[0] - plan.part_x:.3f}",
        "CG_Y3": f"{plan.centroid[1] - plan.part_y:.3f}",
        "CG_ABS_X": f"{plan.centroid[0]:.2f}",
        "CG_ABS_Y": f"{plan.centroid[1]:.2f}",
        "POS_X": f"{plan.part_x:.2f}",
        "POS_Y": f"{plan.part_y:.2f}",
        "THICK2": f"{sh.thickness:.2f}",
        "SHEET_X2": f"{sh.x:.2f}",
        "USED_Y2": f"{_used_y(plan) + sh.used_y_offset:.2f}",
        "SHEET_Y2": f"{sh.y:.2f}",
        "MATERIAL": sh.material,
        "DENSITY3": f"{sh.density:.3f}",
        # jako TruTops: rozměry v celých mm doplněné nulami na 4 číslice (ST0M1000----0790x1610)
        "SHEET_CODE": f"ST0M{int(round(sh.thickness * 100)):04d}----{int(round(sh.x)):04d}x{int(round(sh.y)):04d}",
        "TABLE": settings.tech.table,
        "LTT_ROWS": ltt_rows(settings.tech.table).rstrip("\n"),
        "LEAD_IN_ROWS": lead_row.replace("\r\n", "\n"),
        "SHEET_TOL": f"{tol[0]:.2f},{tol[1]:.2f},{int(tol[2])},{tol[3]:.2f},{int(tol[4])}",
        "QTY": str(n),
        "QTY_P": f"{n}P",
        "SP_RANGE": "SP1" if n == 1 else f"SP1-SP{n}",
        "POS_ROWS": pos_rows,
        "PARTORDER_BLOCK": partorder_block,
        "PIP_BLOCK": pip_block,
        "POS_COUNT": str(n),
        "REMNANT_S": "0.00",
        "CONSUMPTION_N": str(len(cons_rows)),
        "CONSUMPTION_ROWS": "".join(r + "\n" for r in cons_rows),
        "FLUID_SPRAY": str(prof.fluid_spray),
    }


def build_lst(plan: Plan, meta: JobMeta, settings: Settings) -> Tuple[bytes, Dict[str, float]]:
    """Vrátí (obsah LST v cp1250 s CRLF, odhad časů)."""
    if not plan.operations:
        raise ValueError("Plán neobsahuje žádné kontury.")
    t = estimate_times(plan, settings.tech)
    guid_nc = str(uuid.uuid4())

    n_parts = plan.copies
    for k in range(1, n_parts + 1):
        if not plan.ops_of(k):
            raise ValueError(f"Kus č. {k} nemá žádné kontury.")
    sps = [build_sp(plan, settings, k) for k in range(1, n_parts + 1)]
    hp = build_hp(plan, meta, settings, guid_nc)
    total_min = t["total_s"] / 60.0
    rows: List[str] = [f"ZA,DA,{n_parts + 1}"]
    for k, sp in enumerate(sps, start=1):
        sp_min = estimate_times(plan, settings.tech, part=k)["total_s"] / 60.0
        rows += [f"DA,'SP{k}','UP','J629_1',{sp_min:.2f},'LST',1,0", "START_TEXT", *sp, "STOP_TEXT"]
    rows += [f"DA,'{meta.program_name}','HP','J629_1',{total_min:.2f},'LST',1,0", "START_TEXT", *hp, "STOP_TEXT"]
    programm = "\n".join(rows)
    all_lines = [ln for sp in sps for ln in sp] + hp
    nc_bytes = len("\n".join(all_lines).encode(ENCODING)) + 2 * len(all_lines)

    ctx = build_context(plan, meta, settings, nc_bytes, t)
    ctx["GUID_NC"] = guid_nc
    ctx["PROGRAMM_DATA"] = programm

    block = _render(_load("program_block.tpl"), ctx)
    header = _render(_load("job_header.tpl"), ctx)
    text = header + "\n" + block + "\n"
    return text.replace("\n", "\r\n").encode(ENCODING), t
