"""Minimální čtečka ASCII DXF (LINE / ARC / CIRCLE) – jen pro testy.

Aplikace samotná čte DXF přes ``ezdxf`` (``app/dxf_reader.py``). Tahle čtečka umožňuje spouštět
testy geometrie a NC výstupu i v prostředí, kde ``ezdxf`` / ``shapely`` nejsou nainstalované.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import List

from app.geometry import Seg


def read_segments(path: Path) -> List[Seg]:
    rows = Path(path).read_text(errors="replace").split("\n")
    pairs = [(rows[i].strip(), rows[i + 1].strip()) for i in range(0, len(rows) - 1, 2)]
    start = next(i for i, (c, v) in enumerate(pairs) if c == "2" and v == "ENTITIES")
    ents: List[dict] = []
    cur = None
    for c, v in pairs[start + 1:]:
        if c == "0":
            if v == "ENDSEC":
                break
            cur = {"type": v}
            ents.append(cur)
        elif cur is not None:
            cur.setdefault(c, v)

    segs: List[Seg] = []
    for e in ents:
        f = lambda k: float(e[k])  # noqa: E731
        if e["type"] == "LINE":
            segs.append(Seg.line((f("10"), f("20")), (f("11"), f("21"))))
        elif e["type"] == "CIRCLE":
            segs.append(Seg.arc((f("10"), f("20")), f("40"), 0.0, 2 * math.pi))
        elif e["type"] == "ARC":
            a0, a1 = math.radians(f("50")), math.radians(f("51"))
            sweep = (a1 - a0) % (2 * math.pi) or 2 * math.pi
            segs.append(Seg.arc((f("10"), f("20")), f("40"), a0, sweep))
    return segs
