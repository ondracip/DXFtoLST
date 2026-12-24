"""Kontrola DXF před převodem: otevřené kontury, duplicity, díl větší než tabule.

Vrací kresbu rozdělenou do skupin (v souřadnicích DXF), aby ji náhled mohl obarvit:
``ok`` (uzavřené kontury), ``open`` (otevřené řetězce – červeně), ``dups`` (duplicitní prvky – červeně),
``gaps`` (konce otevřených řetězců – značky) a ``oversize`` (díl se nevejde na tabuli).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .chain import build_contours, find_duplicates, repair_messages
from .config import DEFAULT_SETTINGS, Settings
from .dxf_reader import DxfError, read_dxf
from .geometry import Contour, Seg, dist
from .layout import grid_capacity
from .pipeline import ConversionError

_MAX_POINTS = 60000


def _poly(segs: List[Seg], tol: float = 0.05) -> List[List[float]]:
    pts: List[List[float]] = []
    for s in segs:
        sp = s.sample(tol)
        for p in (sp if not pts else sp[1:]):
            pts.append([round(p[0], 2), round(p[1], 2)])
    return pts


def _issue(level: str, code: str, text: str) -> Dict[str, str]:
    return {"level": level, "code": code, "text": text}


def check_dxf(content: bytes, overrides: Optional[Dict[str, Any]] = None, settings: Settings = DEFAULT_SETTINGS) -> Dict[str, Any]:
    try:
        cfg = settings.with_overrides(overrides or {})
    except ValueError as exc:
        raise ConversionError(str(exc)) from exc
    try:
        dxf = read_dxf(content)
    except DxfError as exc:
        raise ConversionError(str(exc)) from exc
    if not dxf.segs:
        raise ConversionError("DXF neobsahuje žádné úsečky, oblouky ani kružnice.")

    issues: List[Dict[str, str]] = [_issue("warn", "dxf", w) for w in dxf.warnings]
    _uniq, dups = find_duplicates(dxf.segs, cfg.join_tol)
    contours, open_chains, spurs, bridges, _w = build_contours(dxf.segs, cfg.join_tol, cfg.repair_gap, cfg.gap_mode == "bridge")

    if dups:
        issues.append(_issue("warn", "duplicates",
                             f"{len(dups)} duplicitních prvků (stejná čára nakreslená vícekrát) – při převodu se odstraní."))
    for msg in repair_messages(open_chains, spurs, bridges, cfg):
        code = ("open" if "otevřených" in msg else "repaired" if msg.startswith("Opraveno")
                else "bridges" if msg.startswith("Nalezeno") else "spurs")
        issues.append(_issue("error" if code == "open" else "warn", code, msg))
    if not contours:
        issues.append(_issue("error", "no_contour", "Nebyla nalezena žádná uzavřená kontura."))

    # rozměry dílu vs. tabule
    allsegs = [s for c in contours for s in c.segs]
    bbox: Optional[List[float]] = None
    oversize = False
    if allsegs:
        b = [Contour(c.segs).bounds(cfg.sample_tol) for c in contours]
        x0, y0 = min(v[0] for v in b), min(v[1] for v in b)
        x1, y1 = max(v[2] for v in b), max(v[3] for v in b)
        bbox = [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]
        w, h = x1 - x0, y1 - y0
        sh = cfg.sheet
        if w + 2 * sh.margin > sh.x or h + 2 * sh.margin > sh.y:
            oversize = True
            issues.append(_issue("error", "oversize",
                                 f"Díl {w:.1f} × {h:.1f} mm se s odsazením {sh.margin:.0f} mm nevejde na tabuli "
                                 f"{sh.x:.0f} × {sh.y:.0f} mm."))
        elif cfg.quantity > 1:
            cap = grid_capacity(w, h, sh.x, sh.y, sh.margin, cfg.part_gap)
            n = cap[0] * cap[1]
            if cfg.quantity > n:
                issues.append(_issue("error", "quantity",
                                     f"Na tabuli se vejde nejvýše {n} kusů, požadováno {cfg.quantity}."))

    if not issues:
        issues.append(_issue("ok", "ok", f"V pořádku: {len(contours)} uzavřených kontur."))

    budget = _MAX_POINTS
    out_ok: List[List[List[float]]] = []
    for c in contours:
        p = _poly(c.segs)
        budget -= len(p)
        if budget < 0:
            break
        out_ok.append(p)
    gaps: List[List[float]] = []
    for c in open_chains:
        gaps += [[round(c[0].p0[0], 2), round(c[0].p0[1], 2)], [round(c[-1].p1[0], 2), round(c[-1].p1[1], 2)]]
    return {
        "ok": not any(i["level"] == "error" for i in issues),
        "issues": issues,
        "counts": {"contours": len(contours), "open": len(open_chains), "duplicates": len(dups),
                   "repaired": sum(not b.bridge for b in bridges),
                   "bridges": sum(b.bridge for b in bridges), "spurs": len(spurs)},
        "ok_paths": out_ok,
        "open_paths": [_poly(c) for c in open_chains],
        "spur_paths": [_poly(c) for c in spurs[:500]],
        "repaired": [[round((b.p0[0] + b.p1[0]) / 2, 2), round((b.p0[1] + b.p1[1]) / 2, 2)] for b in bridges if not b.bridge],
        "bridges": [[round((b.p0[0] + b.p1[0]) / 2, 2), round((b.p0[1] + b.p1[1]) / 2, 2)] for b in bridges if b.bridge],
        "dup_paths": [_poly([s]) for s in dups[:500]],
        "gaps": gaps,
        "bbox": bbox,
        "oversize": oversize,
        "sheet": {"x": cfg.sheet.x, "y": cfg.sheet.y, "margin": cfg.sheet.margin},
    }
