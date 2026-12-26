"""Načtení DXF pomocí ``ezdxf`` -> seznam prvků ``Seg`` (úsečky, oblouky, kružnice).

Podporováno: LINE, ARC, CIRCLE, LWPOLYLINE / 2D POLYLINE (včetně bulge oblouků),
INSERT (bloky se rozbalují), SPLINE a ELLIPSE (aproximace úsečkami, s varováním).
Ostatní entity (TEXT, DIMENSION, HATCH, ...) se přeskočí a objeví se ve varování.
Souřadnice Z se ignorují. Vrstvy se nefiltrují (ve vašem DXF jsou všechny entity na vrstvě 0,
přestože existují vrstvy INTERIOR_LOOPS / OUTER_LOOP) – vnitřní/vnější se určuje geometricky.
"""
from __future__ import annotations

import math
import os
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Counter as CounterT, List

import ezdxf
from ezdxf import recover

from .geometry import Seg

TWO_PI = 2.0 * math.pi

# $INSUNITS -> násobek pro převod na mm
_UNIT_TO_MM = {0: 1.0, 1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}
_IGNORED_LAYERS = {"DEFPOINTS"}


def is_engraving(layer: str) -> bool:
    """Vrstva s gravírováním: YELLOW (tak je značí dodané výkresy) nebo název s GRAV (GRAVIROVAT, ENGRAVING)."""
    name = layer.upper()
    return name == "YELLOW" or "GRAV" in name


_MAX_BLOCK_DEPTH = 4


class DxfError(Exception):
    """Soubor nelze přečíst jako DXF."""


@dataclass
class DxfData:
    segs: List[Seg]
    warnings: List[str] = field(default_factory=list)
    skipped: CounterT[str] = field(default_factory=Counter)
    unit_scale: float = 1.0
    engraved: int = 0           # prvky ve vrstvě s gravírováním, do řezu nepatří


def _flipped(e: Any) -> bool:
    """Entity v OCS s extrusion (0,0,-1) jsou zrcadlená v ose X."""
    ext = e.dxf.get("extrusion", (0.0, 0.0, 1.0))
    return ext[2] < 0


def _arc_seg(cx: float, cy: float, r: float, a0: float, sweep: float, flip: bool) -> Seg:
    if flip:  # OCS -> WCS: x -> -x, úhel θ -> π-θ, směr se otočí
        cx, a0, sweep = -cx, math.pi - a0, -sweep
    return Seg.arc((cx, cy), r, a0, sweep)


def _convert(e: Any, out: List[Seg], data: DxfData, depth: int = 0) -> None:
    kind = e.dxftype()
    if e.dxf.hasattr("layer") and e.dxf.layer.upper() in _IGNORED_LAYERS:
        return
    if e.dxf.hasattr("layer") and is_engraving(e.dxf.layer):
        data.engraved += 1
        return

    if kind == "LINE":
        s, t = e.dxf.start, e.dxf.end
        if math.hypot(t.x - s.x, t.y - s.y) > 1e-9:
            out.append(Seg.line((s.x, s.y), (t.x, t.y)))

    elif kind == "ARC":
        c = e.dxf.center
        a0 = math.radians(e.dxf.start_angle)
        a1 = math.radians(e.dxf.end_angle)
        sweep = (a1 - a0) % TWO_PI
        if sweep < 1e-9:            # start == end -> celá kružnice
            sweep = TWO_PI
        out.append(_arc_seg(c.x, c.y, e.dxf.radius, a0, sweep, _flipped(e)))

    elif kind == "CIRCLE":
        c = e.dxf.center
        out.append(_arc_seg(c.x, c.y, e.dxf.radius, 0.0, TWO_PI, _flipped(e)))

    elif kind in ("LWPOLYLINE", "POLYLINE"):
        try:
            for sub in e.virtual_entities():
                _convert(sub, out, data, depth)
        except Exception:           # 3D polyline, polyface mesh apod.
            data.skipped[kind] += 1

    elif kind == "INSERT":
        if depth >= _MAX_BLOCK_DEPTH:
            data.skipped["INSERT(hluboké vnoření)"] += 1
            return
        try:
            for sub in e.virtual_entities():
                _convert(sub, out, data, depth + 1)
        except Exception:
            data.skipped["INSERT"] += 1

    elif kind in ("SPLINE", "ELLIPSE"):
        try:
            pts = [(p.x, p.y) for p in e.flattening(0.01)]
        except Exception:
            data.skipped[kind] += 1
            return
        for a, b in zip(pts, pts[1:]):
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9:
                out.append(Seg.line(a, b))
        data.warnings.append(
            f"{kind} byl nahrazen úsečkami (tolerance 0,01 mm) – ověřte, že to pro řez stačí."
        )

    else:
        data.skipped[kind] += 1


def read_dxf(content: bytes) -> DxfData:
    """Načte DXF z bajtů. ``ezdxf.readfile`` si sám zjistí kódování ($DWGCODEPAGE)."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "input.dxf")
        with open(path, "wb") as fh:
            fh.write(content)
        try:
            doc = ezdxf.readfile(path)
        except (ezdxf.DXFStructureError, UnicodeDecodeError):
            try:
                doc, _auditor = recover.readfile(path)   # poškozený / nestandardní soubor
            except Exception as exc:                      # noqa: BLE001
                raise DxfError(f"Soubor se nepodařilo načíst jako DXF: {exc}") from exc
        except (IOError, ezdxf.DXFError) as exc:
            raise DxfError(f"Soubor se nepodařilo načíst jako DXF: {exc}") from exc

    data = DxfData(segs=[])
    # Výkresy pro laser jsou vždy v milimetrech – $INSUNITS se záměrně ignoruje
    # (CAD často ukládá nesprávné nebo žádné jednotky).
    data.unit_scale = 1.0

    raw: List[Seg] = []
    for entity in doc.modelspace():
        _convert(entity, raw, data)

    f = data.unit_scale
    if f != 1.0:
        raw = [_scale(s, f) for s in raw]
    data.segs = raw

    if data.engraved:
        data.warnings.append(f"Gravírování z výkresu (vrstva YELLOW nebo GRAV…, počet prvků: {data.engraved}) v LST není: nepálí se "
                             "a gravírovat ho aplikace zatím neumí.")
    if data.skipped:
        txt = ", ".join(f"{k}×{v}" for k, v in sorted(data.skipped.items()))
        data.warnings.append(f"Přeskočené entity (nejsou geometrií řezu): {txt}.")
    return data


def _scale(s: Seg, f: float) -> Seg:
    if s.is_arc:
        assert s.c is not None
        return Seg.arc((s.c[0] * f, s.c[1] * f), s.r * f, s.a0, s.sweep)
    return Seg.line((s.p0[0] * f, s.p0[1] * f), (s.p1[0] * f, s.p1[1] * f))
