"""Celý převod DXF -> LST: čtení, spojení kontur, plán pálení, post-processing, náhled."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import PurePath
from typing import Any, Dict, List, Optional, Tuple

from .chain import chain_segments
from .config import DEFAULT_SETTINGS, Settings
from .dxf_reader import DxfError, read_dxf
from .geometry import Point
from .lst_writer import build_lst
from .models import JobMeta, Plan
from .planner import PlanError, plan_cutting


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
        "parts": [{"x": x, "y": y, "w": plan.part_w, "h": plan.part_h} for x, y in plan.positions],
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
        warnings.append(
            f"Tloušťka {cfg.sheet.thickness:g} mm: technologická tabulka ({cfg.tech.table}), řezná rychlost "
            "a časy v LST jsou ze vzorku 5 mm St37-50 – NEODPOVÍDAJÍ této tloušťce. Nájezdy, výjezdy a odstupy "
            "jsou dopočtené orientačně. Před použitím na stroji doplňte správnou technologii v TruTops."
        )

    try:
        dxf = read_dxf(content)
    except DxfError as exc:
        raise ConversionError(str(exc)) from exc
    warnings += dxf.warnings
    if not dxf.segs:
        raise ConversionError("DXF neobsahuje žádné úsečky, oblouky ani kružnice.")

    contours, open_chains, w = chain_segments(dxf.segs, cfg.join_tol)
    warnings += w
    if open_chains:
        n = sum(len(c) for c in open_chains)
        warnings.append(
            f"{len(open_chains)} otevřených řetězců ({n} prvků) nelze pálit a byly ignorovány – "
            "zkontrolujte mezery v kresbě (tolerance spojení "
            f"{cfg.join_tol} mm)."
        )
    if not contours:
        raise ConversionError("V DXF nebyla nalezena žádná uzavřená kontura.")

    try:
        plan = plan_cutting(contours, cfg)
    except PlanError as exc:
        raise ConversionError(str(exc)) from exc
    warnings += plan.warnings

    now = datetime.now()
    job = _job_name(source_name)
    meta = JobMeta(
        job=job,
        part_id=job,
        program_name=f"{job}{cfg.program_suffix}",
        date=now.strftime("%d.%m.%Y"),
        time_hms=now.strftime("%H:%M:%S"),
        repeats=cfg.repeats,
    )
    lst, times = build_lst(plan, meta, cfg)

    stats = {
        "contours": plan.n_contours,
        "holes": sum(1 for o in plan.operations if o.kind == "inner"),
        "outlines": sum(1 for o in plan.operations if o.kind == "outer"),
        "cut_length_mm": round(plan.cut_length, 1),
        "rapid_length_mm": round(plan.rapid_length, 1),
        "est_time_min": round(times["total_s"] / 60.0, 2),
        "part_w_mm": round(plan.part_w, 3),
        "part_h_mm": round(plan.part_h, 3),
        "net_area_mm2": round(plan.part_area, 2),
        "crossing_moves": sum(1 for o in plan.operations if o.lifted),
        "program": meta.program_name,
        "copies": plan.copies,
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
    return ConvertResult(
        filename=f"{meta.program_name}.LST",
        lst=lst,
        stats=stats,
        warnings=warnings,
        preview=_preview(plan),
    )
