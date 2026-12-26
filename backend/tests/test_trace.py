"""Čtení výkresu z obrázku (frontend/src/trace.ts, raster.ts): nakreslený díl se musí vrátit ve správných rozměrech."""
from __future__ import annotations

import json
import subprocess

import pytest

pytest.importorskip("shapely")

from app.check import check_dxf  # noqa: E402
from .test_generator import GEN, _node_ok  # noqa: E402

pytestmark = pytest.mark.skipif(not _node_ok(), reason="chybí Node 22.18+ nebo frontend")

# Díl 1000 × 500 bodů, obrys silný 5 bodů, dvě díry, drážka, obdélník, kóta 2 body silná a osy děr.
SCRIPT = """
const [T, R, G] = await Promise.all(process.argv.slice(1, 4).map((u) => import(u)));
const noise = process.argv[4] === "gray";
const w = 1400, h = 900, L = 200, U = 200, W = 1000, H = 500;
const box = (x, y, cx, cy, a, b, r) => {
  const u = Math.abs(x - cx) - a / 2 + r, v = Math.abs(y - cy) - b / 2 + r;
  return u > 0 && v > 0 ? Math.hypot(u, v) - r : Math.max(u, v) - r;
};
const cx = L + W / 2, cy = U + H / 2;
const dist = [
  (x, y) => box(x, y, cx, cy, W, H, 40),
  (x, y) => Math.hypot(x - 300, y - 300) - 30, (x, y) => Math.hypot(x - 1100, y - 300) - 30,
  (x, y) => box(x, y, 700, 450, 160, 60, 30), (x, y) => box(x, y, 700, 600, 120, 40, 0),
];
const black = (x, y) => dist.some((d) => Math.abs(d(x, y)) <= 2.5)
  || (Math.abs(y - 800) < 1 && x > L && x < L + W) || (Math.abs(x - L) < 1 && y > 660 && y < 820)
  || (Math.abs(x - L - W) < 1 && y > 660 && y < 820) || (Math.abs(y - 300) < 1 && x > 250 && x < 350);
let bmp;
if (noise) {
  const g = new Uint8Array(w * h);
  for (let y = 0, s = 7; y < h; y++) for (let x = 0; x < w; x++) {
    s = (s * 1103515245 + 12345) & 0x7fffffff;
    g[y * w + x] = (black(x, y) ? 50 : 230) * (1 - 0.3 * x / w) + (s >> 16) % 13;
  }
  bmp = T.binarize(g, w, h);
} else {
  bmp = {w, h, ink: new Uint8Array(w * h)};
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) bmp.ink[y * w + x] = black(x, y) ? 1 : 0;
}
const {k, m, hist} = T.detect(bmp);
const img = T.thick(bmp.w, bmp.h, m, k);
const c = T.candidates(bmp.w, bmp.h, img, m, T.lineOf(hist, k)).list[0];
const t = T.trace(bmp.w, bmp.h, img, c, new Set(c.regions.filter((r) => r.hole).map((r) => r.id)));
const p = R.assemble(t, 500, {}, [], [{id: 1, x: "250", y: "20", d: "8,5"}], "DIL");
const slot = p.holes.find((q) => q.shape.kind === "slot");
const e = R.assemble(t, 500, {[slot.key]: {l: "90", x: "240"}}, [], [], "DIL").holes.find((q) => q.key === slot.key);
console.log(JSON.stringify({outer: p.outer, box: p.drawing.box, holes: p.holes, dxf: G.toDxf(p.drawing), slot: e}));
"""


@pytest.mark.parametrize("mode", ["black", "gray"])
def test_drawn_part_comes_back(mode):
    urls = [(GEN.parent / n).as_uri() for n in ("trace.ts", "raster.ts", "dxfgen.ts")]
    r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT, *urls, mode], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert d["outer"]["kind"] == "rect" and d["outer"]["r"] == pytest.approx(20, abs=0.7)
    assert (d["box"]["w"], d["box"]["h"]) == (pytest.approx(500), pytest.approx(250, abs=0.4))
    # kóta ani osa se do dílu nedostanou; 1 bod = 0,5 mm, Y míří nahoru
    got = sorted((h["shape"]["kind"], round(h["x"]), round(h["y"]), round(h["l"]), round(h["w"])) for h in d["holes"])
    assert got == [("circle", 50, 200, 30, 30), ("circle", 250, 20, 8, 8), ("circle", 450, 200, 30, 30),
                   ("rect", 250, 50, 60, 20), ("slot", 250, 125, 80, 30)]
    assert (d["slot"]["x"], d["slot"]["l"]) == (240, 90)
    c = check_dxf(d["dxf"].encode())
    assert c["counts"]["open"] == 0 and c["counts"]["contours"] == 6


# Deska 1000 × 600 bodů v rámečku kolem výkresu: dva závity (kruh a tři čtvrtiny většího), dvě zahloubení a jedna obyčejná díra.
MARKS = """
const [T, R, G] = await Promise.all(process.argv.slice(1, 4).map((u) => import(u)));
const w = 1500, h = 1000, X = 250, Y = 200, W = 1000, H = 600;
const frame = (x, y, a, b, c, d) => Math.max(Math.abs(x - (a + c) / 2) - (c - a) / 2, Math.abs(y - (b + d) / 2) - (d - b) / 2);
const ring = (x, y, cx, cy, r) => Math.abs(Math.hypot(x - cx, y - cy) - r);
const black = (x, y) => Math.abs(frame(x, y, X, Y, X + W, Y + H)) < 2.5 || Math.abs(frame(x, y, 30, 30, w - 30, h - 30)) < 2.5
  || [[450, 350], [1050, 350]].some(([a, b]) => ring(x, y, a, b, 34) < 2.5 || (ring(x, y, a, b, 42) < 1.2 && !(x > a && y > b)))
  || [[450, 650], [1050, 650]].some(([a, b]) => ring(x, y, a, b, 30) < 2.5 || ring(x, y, a, b, 55) < 2.5)
  || ring(x, y, 750, 500, 50) < 2.5;
const bmp = {w, h, ink: new Uint8Array(w * h)};
for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) bmp.ink[y * w + x] = black(x, y) ? 1 : 0;
const {k, m, hist} = T.detect(bmp);
const img = T.thick(w, h, m, k);
const found = T.candidates(w, h, img, m, T.lineOf(hist, k));
const c = found.list[0];
const t = T.trace(w, h, img, c, new Set(c.regions.filter((r) => r.hole).map((r) => r.id)), T.boresOf(w, h, m, c, found.round));
const part = (edits) => R.assemble(t, 500, edits, [], [], "DIL");
const p = part({}), key = p.holes.find((q) => q.shape.note === "thread").key;
const circles = (d) => (G.toDxf(d).match(/^CIRCLE$/gm) ?? []).length;
const done = R.finished(p, {...G.NO_FINISH, extra: "2"}, "DIL");
console.log(JSON.stringify({box: p.drawing.box, holes: p.holes, cut: circles(p.drawing), drilled: circles(part({[key]: {removed: false}}).drawing), grown: done.box}));
"""


def test_threads_are_not_cut_and_countersink_is_one_hole():
    urls = [(GEN.parent / n).as_uri() for n in ("trace.ts", "raster.ts", "dxfgen.ts")]
    r = subprocess.run(["node", "--input-type=module", "-e", MARKS, *urls], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    # rámeček výkresu není díl
    assert (d["box"]["w"], d["box"]["h"]) == (pytest.approx(500), pytest.approx(300, abs=0.5))
    got = sorted((h["shape"].get("note") or "", round(h["x"]), round(h["y"]), round(h["l"]), bool(h["removed"])) for h in d["holes"])
    assert got == [("", 250, 150, 50, False), ("sink", 100, 75, 30, False), ("sink", 400, 75, 30, False),
                   ("thread", 100, 225, 34, True), ("thread", 400, 225, 34, True)]
    assert (d["cut"], d["drilled"]) == (3, 4)
    assert (d["grown"]["w"], d["grown"]["h"]) == (pytest.approx(504, abs=0.01), pytest.approx(d["box"]["h"] + 4, abs=0.01))
