"""Příkazový řádek:  python -m app.cli vstup.dxf [-o VYSTUP.LST] [--overcut 1.0] ..."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .pipeline import ConversionError, convert_dxf


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Převod 2D DXF kontury na LST (Trumpf TruLaser).")
    ap.add_argument("dxf", type=Path)
    ap.add_argument("-o", "--out", type=Path, help="výstupní .LST (výchozí: <program>.LST vedle DXF)")
    ap.add_argument("--overcut", type=float)
    ap.add_argument("--out-arc-radius", type=float)
    ap.add_argument("--pierce-len", type=float)
    ap.add_argument("--margin", type=float)
    a = ap.parse_args(argv)

    overrides = {
        "overcut": a.overcut,
        "out_arc_radius": a.out_arc_radius,
        "pierce_len": a.pierce_len,
        "margin": a.margin,
    }
    try:
        r = convert_dxf(a.dxf.read_bytes(), a.dxf.name, {k: v for k, v in overrides.items() if v is not None})
    except ConversionError as exc:
        print(f"CHYBA: {exc}", file=sys.stderr)
        return 1

    out = a.out or a.dxf.with_name(r.filename)
    out.write_bytes(r.lst)
    for k, v in r.stats.items():
        print(f"{k:>16}: {v}")
    for w in r.warnings:
        print(f"VAROVÁNÍ: {w}", file=sys.stderr)
    print(f"-> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
