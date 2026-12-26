"""Generátor DXF (frontend/src/dxfgen.ts): každý tvar a otvor musí projít kontrolou i převodem na LST.

Vyžaduje Node 22.18+ (spouští TypeScript přímo); bez něj se testy přeskočí.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("shapely")

from app.check import check_dxf  # noqa: E402
from app.pipeline import convert_dxf  # noqa: E402

GEN = Path(__file__).resolve().parents[2] / "frontend" / "src" / "dxfgen.ts"


def _node_ok() -> bool:
    if not shutil.which("node") or not GEN.exists():
        return False
    m = re.match(r"v(\d+)\.(\d+)", subprocess.run(["node", "-v"], capture_output=True, text=True).stdout)
    return bool(m) and (int(m[1]), int(m[2])) >= (22, 18)


pytestmark = pytest.mark.skipif(not _node_ok(), reason="chybí Node 22.18+ nebo frontend")

SCRIPT = """
const g = await import(process.argv[1]);
const {shape, p, features} = JSON.parse(process.argv[2]);
const d0 = g.initialDrafts()[shape];
const fs = (features ?? []).map(([k, v]) => g.newFeature(k, v));
const d = g.build(shape, {p: {...d0.p, ...p}, features: fs});
console.log(JSON.stringify({...d, dxf: d.errors.length ? null : g.toDxf(d)}));
"""


def gen(shape: str, p=None, features=None):
    arg = json.dumps({"shape": shape, "p": p or {}, "features": features or []})
    r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT, GEN.as_uri(), arg],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


HOLE = ("hole", {"x": "30", "y": "30", "d": "12"})
CASES = {
    # název: (tvar, rozměry, otvory, počet děr, šířka, výška, plocha nebo None)
    "rect": ("rect", {}, [], 0, 300, 200, 60000),
    "rect_r": ("rect", {"r": "20"}, [("corners", {})], 4, 300, 200, 60000 - (4 - math.pi) * 400 - 4 * math.pi * 49),
    "rect_c": ("rect", {"c": "10,5"}, [("grid", {"x": "110", "y": "80"})], 6, 300, 200, 60000 - 2 * 10.5**2 - 6 * math.pi * 49),
    "rect_full_r": ("rect", {"r": "100"}, [], 0, 300, 200, 20000 + math.pi * 1e4),
    "disc": ("circle", {"di": "0"}, [], 0, 200, 200, math.pi * 1e4),
    "flange": ("circle", {}, [("pattern", {})], 9, 200, 200, math.pi * (1e4 - 1600 - 8 * 49)),
    "l": ("l", {"r": "5", "ri": "12"}, [HOLE], 1, 200, 200,
          20400 - 5 * (1 - math.pi / 4) * 25 + (1 - math.pi / 4) * 144 - math.pi * 36),
    "u": ("u", {"r": "4", "ri": "10"}, [("hole", {"x": "20", "y": "20", "d": "12"})], 1, 200, 150, None),
    "tri": ("tri", {}, [("hole", {"x": "45", "y": "45", "d": "20"})], 1, 150, 150, None),
    "tri_sharp": ("tri", {"c": "0", "n": "0"}, [], 0, 150, 150, 11250),
    "trap": ("trap", {"r": "8"}, [], 0, None, 150, None),
    "trap_shift": ("trap", {"o": "0"}, [], 0, 300, 150, 37500),
    "oval": ("oval", {}, [HOLE], 1, 200, 60, 140 * 60 + math.pi * 900 - math.pi * 36),
    "hex": ("ngon", {}, [("hole", {"x": "0", "y": "0", "d": "40"})], 1, None, 100, 5000 * math.sqrt(3) - math.pi * 400),
    "slot": ("rect", {}, [("slot", {"x": "150", "y": "100", "a": "30"})], 1, 300, 200, 60000 - (42 * 18 + math.pi * 81)),
    "window": ("rect", {}, [("window", {"x": "150", "y": "100", "r": "6", "a": "-20"})], 1, 300, 200,
               60000 - (2400 - (4 - math.pi) * 36)),
}


@pytest.mark.parametrize("name", CASES)
def test_generated_dxf_converts(name: str) -> None:
    shape, p, features, holes, w, h, area = CASES[name]
    d = gen(shape, p, features)
    assert d["errors"] == []
    content = d["dxf"].encode("ascii")
    c = check_dxf(content, {"thickness": 5})
    assert c["ok"], c["issues"]
    assert c["counts"]["contours"] == holes + 1 and c["counts"]["open"] == 0 and c["counts"]["duplicates"] == 0
    r = convert_dxf(content, f"{d['name']}.dxf", {"thickness": 5, "quantity": 2})
    s = r.stats
    assert s["copies"] == 2 and s["holes"] == 2 * holes and s["outlines"] == 2 and not s.get("open_chains")
    size = sorted((s["part_w_mm"], s["part_h_mm"]))           # díl se na tabuli může otočit
    if w is not None and h is not None:
        assert size == pytest.approx(sorted((w, h)), abs=0.02)
    if area is not None:
        assert s["net_area_mm2"] == pytest.approx(area, rel=2e-3)
        assert d["area"] == pytest.approx(area, rel=2e-3)


def test_dxf_is_valid_r12(tmp_path: Path) -> None:
    f = tmp_path / "a.dxf"
    f.write_bytes(gen("l", {"r": "5", "ri": "12"}, [HOLE])["dxf"].encode("ascii"))
    doc = ezdxf.readfile(f)
    assert doc.dxfversion == "AC1009" and not doc.audit().has_errors
    assert {e.dxftype() for e in doc.modelspace()} == {"LINE", "ARC", "CIRCLE"}


@pytest.mark.parametrize("shape,p,features,text", [
    ("rect", {"w": ""}, [], "Doplňte"),
    ("rect", {"w": "12a"}, [], "není číslo"),
    ("rect", {"h": "0"}, [], "větší než 0"),
    ("rect", {"r": "101"}, [], "moc velké"),
    ("rect", {"r": "5", "c": "5"}, [], "ne obojí"),
    ("circle", {"di": "200"}, [], "menší než vnější"),
    ("circle", {}, [("hole", {"x": "0", "y": "0"})], "překrývá"),                      # díra uvnitř vnitřního průměru
    ("rect", {}, [("hole", {"x": "5", "y": "50"})], "mimo obrys"),
    ("rect", {}, [("hole", {"x": "500", "y": "50"})], "mimo obrys"),
    ("rect", {}, [("hole", {"x": "50", "y": "50"}), ("hole", {"x": "65", "y": "50"})], "překrývá"),
    ("rect", {}, [("hole", {"x": "50", "y": "50"}), ("hole", {"x": "50", "y": "50"})], "překrývá"),
    ("rect", {}, [("window", {"x": "150", "y": "100"}), ("slot", {"x": "150", "y": "100", "l": "200"})], "překrývá"),
    ("rect", {}, [("grid", {"x": "50", "y": "50", "dx": "10"})], "navzájem"),
    ("rect", {}, [("slot", {"x": "150", "y": "100", "l": "10"})], "alespoň taková"),
    ("l", {}, [("hole", {"x": "150", "y": "150"})], "mimo obrys"),                     # ve výřezu tvaru L
])
def test_errors_block_download(shape, p, features, text) -> None:
    d = gen(shape, p, features)
    assert any(text in e for e in d["errors"]), d["errors"]


def test_thin_web_warns_only() -> None:
    d = gen("rect", {}, [("hole", {"x": "50", "y": "50"}), ("hole", {"x": "71", "y": "50"})])
    assert d["errors"] == [] and "1 mm" in d["warnings"][0]


TEXT = """
const {parseText} = await import(process.argv[1].replace('dxfgen', 'textparse'));
const {build} = await import(process.argv[1]);
const r = parseText(process.argv[2]);
console.log(JSON.stringify(r.error ? r : {kind: r.kind, p: r.draft.p, f: r.draft.features.map((x) => [x.kind, x.v]),
  notes: r.notes, unused: r.unused, errors: build(r.kind, r.draft).errors}));
"""


def parse(text: str):
    r = subprocess.run(["node", "--input-type=module", "-e", TEXT, GEN.as_uri(), text], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.parametrize("text,kind,p,features", [
    ("Obdélník 300 x 200, zaoblení R10, 4 díry Ø14 v rozích 25 od kraje", "rect", {"w": "300", "h": "200", "r": "10"},
     [("corners", {"ox": "25", "oy": "25", "d": "14"})]),
    ("Příruba Ø220, vnitřní Ø90, 8 děr Ø18 na kružnici 170", "circle", {"d": "220", "di": "90"},
     [("pattern", {"n": "8", "d": "18", "D": "170"})]),
    ("příruba 200/100 6x ø14 rozteč 160", "circle", {"d": "200", "di": "100"}, [("pattern", {"n": "6", "d": "14", "D": "160"})]),
    ("Výztuha 150 x 100, sražení 15, špičky 10, díra Ø20 x 45 y 35", "tri", {"w": "150", "h": "100", "c": "15", "n": "10"},
     [("hole", {"x": "45", "y": "35", "d": "20"})]),
    ("plech 500x300 tl. 10 mm s dírou průměr 30 uprostřed a drážkou 60x18 na 100,50", "rect", {"w": "500", "h": "300"},
     [("hole", {"x": "250", "y": "150", "d": "30"}), ("slot", {"x": "100", "y": "50", "l": "60", "w": "18"})]),
    ("obdélník šířka 400 výška 250,5, obdélníkový otvor 80x40 R5 na pozici 200;100 a sražené rohy 12", "rect",
     {"w": "400", "h": "250.5", "c": "12", "r": "0"}, [("window", {"x": "200", "y": "100", "w": "80", "h": "40", "r": "5"})]),
    ("L 200x150 rameno 50, vnitřní R 8, díra 12 x 25 y 25, díra 12 x=170, y=25", "l", {"tv": "50", "th": "50", "ri": "8"},
     [("hole", {"x": "25", "y": "25", "d": "12"}), ("hole", {"x": "170", "y": "25", "d": "12"})]),
    ("Obdélník 300x200, mřížka 3x2 děr Ø10 rozteč 50x40", "rect", {},
     [("grid", {"x": "100", "y": "80", "nx": "3", "ny": "2", "dx": "50", "dy": "40", "d": "10"})]),
    ("obdélník 200x100 mm, svislá drážka 40x10 ve středu, otvory 4x 9 mm v rozích 15x20 od kraje, 10 ks", "rect", {},
     [("slot", {"a": "90", "l": "40", "w": "10"}), ("corners", {"ox": "15", "oy": "20", "d": "9"})]),
    ("Šestihran klíč 80 s dírou 30", "ngon", {"n": "6", "s": "80"}, [("hole", {"d": "30"})]),
    ("Čtverec 150", "rect", {"w": "150", "h": "150"}, []),
])
def test_text_description(text, kind, p, features) -> None:
    r = parse(text)
    assert r["kind"] == kind and r["unused"] == [] and r["errors"] == []
    assert {k: r["p"][k] for k in p} == p
    assert [f[0] for f in r["f"]] == [f[0] for f in features]
    for got, want in zip(r["f"], features):
        assert {k: got[1][k] for k in want[1]} == want[1]


def test_text_reports_what_it_does_not_know() -> None:
    assert "tvar" in parse("nějaký držák s ohybem")["error"]
    r = parse("Obdélník 300x200, 2 díry Ø14, závit M8")
    assert any("m8" in u for u in r["unused"]) and any("2 děr" in n for n in r["notes"])
    assert parse("obdélník")["errors"]                       # chybějící rozměry se nevymýšlejí


def test_allowance_and_mirror() -> None:
    script = """
const g = await import(process.argv[1]);
const L = (a, b) => ({t: "line", a, b});
const loop = [L([0, 0], [100, 0]), L([100, 0], [100, 40]), L([100, 40], [60, 40]), L([60, 40], [60, 70]), L([60, 70], [0, 70]), L([0, 70], [0, 0])];
const box = (l) => { const b = g.exactBounds(l); return [b.w, b.h]; };
const at = (l) => l.map((s) => s.a.map((v) => Math.round(v * 1000) / 1000));
console.log(JSON.stringify({grown: box(g.growLoop(loop, 2)), pts: at(g.growLoop(loop, 2)), mirrored: at(g.mirrorLoop(loop, 50)),
  bad: g.allowance({extra: "-1"}).error, ok: g.allowance({extra: "2,5"}).d}));
"""
    r = subprocess.run(["node", "--input-type=module", "-e", script, GEN.as_uri()], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert d["grown"] == [pytest.approx(104), pytest.approx(74)]
    assert [62, 42] in d["pts"]                                   # vnitřní roh se posune také ven
    assert sorted(d["mirrored"]) == [[0, 0], [0, 40], [40, 40], [40, 70], [100, 0], [100, 70]]
    assert d["bad"] and d["ok"] == 2.5
