"""Celý převod DXF -> LST: čtení, spojení kontur, plán pálení, post-processing, náhled."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import PurePath
from typing import Any, Dict, List, Optional, Tuple

from .chain import build_contours, repair_messages
from .config import DEFAULT_SETTINGS, Settings
from .dxf_reader import DxfError, read_dxf
from .geometry import Point
from .lst_writer import build_lst
from .models import JobMeta, Plan
from .planner import PlanError, plan_cutting, plan_multi


class ConversionError(Exception):
    """Chyba, kterou má smysl ukázat uživateli (špatný soubor, prázdná geometrie, ...)."""


@dataclass
class ConvertResult:
    filename: str
    lst: bytes
    stats: Dict[str, Any]
    warnings: List[str]
    preview: Dict[str, Any] = field(default_factory=dict)


def _job_name(source_name: str) -> str:
    stem = PurePath(source_name or "part").stem
    name = re.sub(r"[^A-Za-z0-9_]", "_", stem).strip("_").upper()[:20]
    return name or "PART"


MAX_PROGRAM_NAME = 24          # Sinumerik 840D: název programu nejvýše 24 znaků


def _program_name(base: str, thickness: float, suffix: str, keep_tail: str = "") -> Tuple[str, str]:
    """(zakázka, název programu) s tloušťkou v názvu, např. J0210_10_MIX_12MM_1.

    Tloušťka v názvu odliší programy stejného výkresu pro různé plechy (jinak by se v řídicím systému přepsaly).
    Desetinná tloušťka se píše s podtržítkem (1,5 mm → 1_5MM). Dlouhý název se zkrátí zprava, ale ``keep_tail``
    (např. _MIX) a tloušťka zůstanou.
    """
    tag = f"{thickness:g}".replace(".", "_") + "MM"
    room = MAX_PROGRAM_NAME - len(suffix) - len(tag) - 1 - len(keep_tail)
    head = base[:max(1, room)].rstrip("_") or "PART"
    job = f"{head}{keep_tail}_{tag}"
    return job, f"{job}{suffix}"


def _r(p: Point) -> List[float]:
    return [round(p[0], 2), round(p[1], 2)]


def _preview(plan: Plan) -> Dict[str, Any]:
    ops = []
    for op in plan.operations:
        segs = list(op.lead_in.segs) + list(op.contour.segs) + list(op.overcut)
        if op.exit_arc is not None:
            segs.append(op.exit_arc)
        cut: List[List[float]] = []
        for s in segs:
            pts = [_r(p) for p in s.sample(0.05)]
            cut.extend(pts if not cut else pts[1:])
        ops.append(
            {
                "n": op.number,
                "kind": op.kind,
                "pierce": _r(op.pierce),
                "travel": [_r(p) for p in op.travel],
                "cut": cut,
                "lifted": op.lifted,
                "part": op.part,
            }
        )
    return {
        "sheet": {"x": plan.sheet_x, "y": plan.sheet_y},
        "part": {"x": plan.part_x, "y": plan.part_y, "w": plan.part_w, "h": plan.part_h},
        "parts": [{"x": x, "y": y, "w": plan.types[t]["w"], "h": plan.types[t]["h"], "name": plan.types[t]["name"]}
                  for (x, y), t in zip(plan.positions, plan.part_type)] if plan.types else
                 [{"x": x, "y": y, "w": plan.part_w, "h": plan.part_h} for x, y in plan.positions],
        "ops": ops,
    }


def convert_dxf(
    content: bytes,
    source_name: str = "part.dxf",
    overrides: Optional[Dict[str, Any]] = None,
    settings: Settings = DEFAULT_SETTINGS,
) -> ConvertResult:
    try:
        cfg = settings.with_overrides(overrides or {})
    except ValueError as exc:
        raise ConversionError(str(exc)) from exc
    warnings: List[str] = []
    if not cfg.tech_matched:
        warnings.append(cfg.tech_note())

    try:
        dxf = read_dxf(content)
    except DxfError as exc:
        raise ConversionError(str(exc)) from exc
    warnings += dxf.warnings
    if not dxf.segs:
        raise ConversionError("DXF neobsahuje žádné úsečky, oblouky ani kružnice.")

    contours, open_chains, spurs, bridges, w = build_contours(dxf.segs, cfg.join_tol, cfg.repair_gap, cfg.gap_mode == "bridge")
    warnings += w
    warnings += repair_messages(open_chains, spurs, bridges, cfg)
    n_open = len(open_chains)
    if not contours:
        raise ConversionError("V DXF nebyla nalezena žádná uzavřená kontura.")

    try:
        plan = plan_cutting(contours, cfg)
    except PlanError as exc:
        raise ConversionError(str(exc)) from exc
    warnings += plan.warnings

    return _finish(plan, cfg, _job_name(source_name), warnings, n_open)


def _finish(plan: Plan, cfg: Settings, base: str, warnings: List[str], n_open: int,
            extra: Optional[Dict[str, Any]] = None, keep_tail: str = "") -> ConvertResult:
    now = datetime.now()
    job, program = _program_name(base, cfg.sheet.thickness, cfg.program_suffix, keep_tail)
    meta = JobMeta(
        job=job,
        part_id=base,
        program_name=program,
        date=now.strftime("%d.%m.%Y"),
        time_hms=now.strftime("%H:%M:%S"),
        repeats=cfg.repeats,
    )
    lst, times = build_lst(plan, meta, cfg)

    stats = {
        "contours": plan.n_contours,
        "open_chains": n_open,
        "holes": len({(o.part, o.contour_id) for o in plan.operations if o.kind == "inner"}),
        "outlines": len({(o.part, o.contour_id) for o in plan.operations if o.kind == "outer"}),
        "cut_length_mm": round(plan.cut_length, 1),
        "rapid_length_mm": round(plan.rapid_length, 1),
        "est_time_min": round(times["total_s"] / 60.0, 2),
        "part_w_mm": round(plan.part_w, 3),
        "part_h_mm": round(plan.part_h, 3),
        "net_area_mm2": round(plan.part_area, 2),
        "crossing_moves": sum(1 for o in plan.operations if o.lifted),
        "program": meta.program_name,
        "copies": plan.copies,
        "order_gain_mm": round(plan.order_gain_mm, 1),
        "contours_per_part": plan.n_contours // plan.copies,
        "thickness_mm": cfg.sheet.thickness,
        "sheet_x_mm": cfg.sheet.x,
        "sheet_y_mm": cfg.sheet.y,
        "tech_matched": cfg.tech_matched,
        "effective": {
            "pierce_len": cfg.lead.pierce_len,
            "approach_len": cfg.lead.approach_len,
            "arc_radius": cfg.lead.arc_radius,
            "overcut": cfg.lead.overcut,
            "out_arc_radius": cfg.lead.out_arc_radius,
            "pierce_clearance": cfg.lead.pierce_clearance,
            "line_clearance": cfg.lead.line_clearance,
            "margin": cfg.sheet.margin,
            "part_gap": cfg.part_gap,
        },
    }
    if extra:
        stats.update(extra)
    return ConvertResult(
        filename=f"{meta.program_name}.LST",
        lst=lst,
        stats=stats,
        warnings=warnings,
        preview=_preview(plan),
    )


def convert_many(
    files: List[Tuple[str, bytes, int]],
    overrides: Optional[Dict[str, Any]] = None,
    settings: Settings = DEFAULT_SETTINGS,
) -> ConvertResult:
    """Více DXF najednou (každý s vlastním počtem kusů) → jedna tabule, jeden LST.

    Rozloží se, co se na tabuli vejde; u dílů, ze kterých se nevešly všechny kusy, se vypíše varování.
    """
    if not files:
        raise ConversionError("Nebyl zadán žádný DXF.")
    try:
        cfg = settings.with_overrides({k: v for k, v in (overrides or {}).items() if k != "quantity"})
    except ValueError as exc:
        raise ConversionError(str(exc)) from exc
    warnings: List[str] = []
    if not cfg.tech_matched:
        warnings.append(cfg.tech_note())
    items = []
    n_open = 0
    for name, content, qty in files:
        if qty < 1:
            continue
        try:
            dxf = read_dxf(content)
        except DxfError as exc:
            raise ConversionError(f"{name}: {exc}") from exc
        if not dxf.segs:
            raise ConversionError(f"{name}: DXF neobsahuje žádné úsečky, oblouky ani kružnice.")
        contours, open_chains, spurs, bridges, w = build_contours(dxf.segs, cfg.join_tol, cfg.repair_gap,
                                                                  cfg.gap_mode == "bridge")
        msgs = dxf.warnings + w + repair_messages(open_chains, spurs, bridges, cfg)
        warnings += [f"{name}: {m}" for m in msgs]
        n_open += len(open_chains)
        if not contours:
            raise ConversionError(f"{name}: v DXF nebyla nalezena žádná uzavřená kontura.")
        items.append((name, contours, qty))
    if not items:
        raise ConversionError("Všechny díly mají počet kusů 0.")
    try:
        plan, counts = plan_multi(items, cfg)
    except PlanError as exc:
        raise ConversionError(str(exc)) from exc
    warnings += plan.warnings
    for k, ty in enumerate(plan.types):
        ty["id"] = _job_name(ty["name"])
    requested = sum(q for _n, _c, q in items)
    placed = sum(counts)
    short = [(n, c, q) for (n, _cs, q), c in zip(items, counts) if c < q]
    if short:
        detail = ", ".join(f"{n} {c}/{q} ks" for n, c, q in short)
        warnings.insert(0, f"Na tabuli se vešlo jen {placed}/{requested} ks – {detail}.")
    extra = {
        "files": [{"name": n, "requested": q, "placed": c} for (n, _cs, q), c in zip(items, counts)],
        "requested": requested,
    }
    base = _job_name(items[0][0])
    return _finish(plan, cfg, base, warnings, n_open, extra, keep_tail="" if len(items) == 1 else "_MIX")
