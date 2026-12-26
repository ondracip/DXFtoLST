/**
 * Kružnice ve výkresu z obrázku: najdou se přímo podle čar, takže nevadí, když je přetínají osy a kóty.
 * Soustředné kružnice řeknou, o jaký otvor jde: závit (kolem díry je neúplný oblouk) nebo zahloubení (dvě celé kružnice).
 */
import type { P } from "./dxfgen";

export interface Ring { r: number; cover: number }              // cover = jaká část kružnice je nakreslená
/** Kulatá bílá plocha (vnitřek kružnice): střed a poloměr. */
export interface Round { c: P; r: number }
export type HoleNote = "thread" | "sink";
export interface Bore { c: P; r: number; outer: number; note?: HoleNote }

const RAYS = 120, STEP = 0.5;

/** Čáry (m > 0) uvnitř obdélníku `box` -> otvory s jejich středem a poloměrem v bodech obrázku. */
export function bores(w: number, h: number, m: Uint8Array, box: readonly number[], line: number, round: Round[] = []): Bore[] {
  const [x0, y0, x1, y1] = [Math.max(4, box[0]), Math.max(4, box[1]), Math.min(w - 5, box[2]), Math.min(h - 5, box[3])];
  const bw = x1 - x0 + 1, bh = y1 - y0 + 1;
  const small = Math.max(7, line * 1.5), large = Math.min(500, Math.min(bw, bh) * 0.42);
  if (large < small) return [];

  // okraj čáry míří ke středu kružnice (i od něj): body podél kolmice se sečtou v hrubé mřížce
  const cell = 4, gw = Math.ceil(bw / cell) + 1, gh = Math.ceil(bh / cell) + 1;
  const votes = new Uint16Array(gw * gh);
  for (let y = y0; y <= y1; y++)
    for (let x = x0, i = y * w + x; x <= x1; x++, i++) {
      if (!m[i] || (m[i - 1] && m[i + 1] && m[i - w] && m[i + w])) continue;
      let gx = 0, gy = 0;
      for (let v = -3; v <= 3; v++)
        for (let u = -3; u <= 3; u++) if (m[i + v * w + u]) { gx += u; gy += v; }
      const g = Math.hypot(gx, gy);
      if (g < 6) continue;
      gx /= g; gy /= g;
      // rovné vodorovné a svislé čáry jsou skoro vždy hrany, osy a kóty
      if ((Math.abs(gx) < 0.02 || Math.abs(gy) < 0.02) && straight(m, i, Math.abs(gx) < 0.02 ? 1 : w)) continue;
      for (const s of [1, -1])
        for (let r = small; r <= large; r += cell) {
          const a = ((x + s * gx * r - x0) / cell) | 0, b = ((y + s * gy * r - y0) / cell) | 0;
          if (a < 0 || b < 0 || a >= gw || b >= gh) break;
          votes[b * gw + a]++;
        }
    }
  // směr kolmice je u tenkých čar nepřesný, hlasy se proto sčítají z okolí
  const sum = new Uint32Array(gw * gh), R = 3;
  for (let b = R; b < gh - R; b++)
    for (let a = R; a < gw - R; a++) {
      let s = 0;
      for (let v = -R; v <= R; v++) for (let u = -R; u <= R; u++) s += votes[(b + v) * gw + a + u];
      sum[b * gw + a] = s;
    }
  const peaks: { v: number; c: P }[] = [];
  for (let b = 1; b < gh - 1; b++)
    for (let a = 1; a < gw - 1; a++) {
      const o = b * gw + a, v = sum[o];
      if (v > small * 4 && v >= sum[o - 1] && v >= sum[o - gw] && v > sum[o + 1] && v > sum[o + gw]) peaks.push({ v, c: [x0 + (a + 0.5) * cell, y0 + (b + 0.5) * cell] });
    }
  peaks.sort((p, q) => q.v - p.v);

  const out: Bore[] = [];
  const apart = (c: P, r: number) => !out.some((b) => Math.hypot(b.c[0] - c[0], b.c[1] - c[1]) < Math.max(b.outer, r, 6) * 0.6);
  const add = (b: Bore | null) => {
    if (b && apart(b.c, b.outer) && b.c[0] - b.outer > x0 - 2 && b.c[0] + b.outer < x1 + 2 && b.c[1] - b.outer > y0 - 2 && b.c[1] + b.outer < y1 + 2) out.push(b);
  };
  const at = (c: P, r: number) => {
    let plain: Bore | null = null;
    for (const start of [14, 4]) {
      const q = center(w, h, m, c, small, r, start), b = q && around(w, h, m, q.c, small, r);
      if (b?.note) return b;
      plain ??= b;
      // střed velké kružnice nemusí přesně sedět na malou uvnitř
      if (b && b.r >= 12) for (const [u, v] of [[0.8, 0], [-0.8, 0], [0, 0.8], [0, -0.8]]) { const t = around(w, h, m, [q!.c[0] + u, q!.c[1] + v], small, r); if (t?.note) return t; }
    }
    const b = around(w, h, m, c, small, r);
    return b?.note ? b : plain ?? b;
  };
  for (const q of round) {
    if (q.c[0] < x0 || q.c[0] > x1 || q.c[1] < y0 || q.c[1] > y1) continue;
    const b = at(q.c, Math.min(large, q.r * 2.2 + 8));
    add(b?.note ? b : tight(w, h, m, q) ?? b);
  }
  for (const { c } of peaks.slice(0, 400)) if (apart(c, 0)) add(at(c, large));
  return out;
}

function straight(m: Uint8Array, i: number, step: number): boolean {
  let n = 1;
  for (let j = i + step; n < 40 && m[j]; j += step) n++;
  for (let j = i - step; n < 40 && m[j]; j -= step) n++;
  return n >= 40;
}

/** Střed kružnice, která je z větší části nakreslená. */
function center(w: number, h: number, m: Uint8Array, at: P, small: number, large: number, start: number): { c: P; r: number } | null {
  let c = at;
  let best = 0;
  for (const slack of [14, 9, 4, 2, 1.5]) {
    if (slack > start) continue;
    const { hits, near } = scan(w, h, m, c, small, large);
    let top = 0;
    best = 0;
    for (let r = Math.max(small, slack * 1.8); r <= large; r++) {
      const n = count(near, r, slack);
      if (n > top + 1) { top = n; best = r; }
    }
    if (top < RAYS * (slack > 4 ? 0.65 : 0.72)) return null;
    // střed podle bodů na protilehlých stranách
    let sx = 0, sy = 0, xx = 0, xy = 0, yy = 0;
    hits.forEach((list, k) => {
      const q = list.reduce((a, r) => (Math.abs(r - best) < Math.abs(a - best) ? r : a), Infinity);
      if (Math.abs(q - best) > slack + 1) return;
      const u = Math.cos((k * 2 * Math.PI) / RAYS), v = Math.sin((k * 2 * Math.PI) / RAYS), e = q - best;
      xx += u * u; xy += u * v; yy += v * v; sx += e * u; sy += e * v;
    });
    const D = xx * yy - xy * xy;
    if (D < 1) return null;
    c = [c[0] + (sx * yy - sy * xy) / D, c[1] + (sy * xx - sx * xy) / D];
  }
  return { c, r: best };
}

/** Malý závit: čáry díry a závitu se skoro slévají, takže se pozná podle toho, jak daleko čára sahá. */
function tight(w: number, h: number, m: Uint8Array, { c, r }: Round): Bore | null {
  const { hits, ends } = scan(w, h, m, c, 4, r * 1.6 + 6, true);
  const reach = hits.map((l, k) => {
    let j = l.findIndex((q) => Math.abs(q - r) < 2.5);
    if (j < 0) return null;
    while (j + 1 < l.length && l[j + 1] - ends[k][j] <= 3 && ends[k][j + 1] < r * 1.4 + 3) j++;
    return ends[k][j] - r;
  });
  const ok = reach.filter((v): v is number => v !== null && v < r * 0.4 + 4).sort((a, b) => a - b);
  if (ok.length < RAYS * 0.75) return null;
  const low = ok[(ok.length * 0.08) | 0];
  let far = 0, run = 0, long = 0;
  for (let k = 0; k < RAYS * 2; k++) {
    const v = reach[k % RAYS], on = v === null || v > low + 1.6;
    if (on && k < RAYS) far++;
    run = on ? 0 : run + 1;
    long = Math.max(long, run);
  }
  if (far < RAYS * 0.55 || far > RAYS * 0.93 || long < RAYS * 0.06) return null;
  return { c, r: r + Math.max(1, low) / 2, outer: r + ok[(ok.length * 0.6) | 0], note: "thread" };
}

/** Všechny kružnice kolem přesného středu. */
function around(w: number, h: number, m: Uint8Array, c: P, small: number, large: number): Bore | null {
  const { hits, near } = scan(w, h, m, c, small, large);
  const rings: Ring[] = [];
  for (let r = small; r <= large; r++) {
    const n = count(near, r, 1.2);
    if (n < RAYS * 0.55) continue;
    const last = rings[rings.length - 1];
    if (last && r - last.r < 3) { if (n / RAYS > last.cover) { last.r = r; last.cover = n / RAYS; } } else rings.push({ r, cover: n / RAYS });
  }
  // poloměr ze středu čáry
  for (const q of rings) {
    const v = hits.flatMap((l) => l.filter((r) => Math.abs(r - q.r) < 2.5));
    if (v.length) q.r = v.reduce((s, r) => s + r, 0) / v.length;
  }
  const full = rings.filter((q) => q.cover > 0.92);
  if (!full.length) return null;
  const first = full[0];
  const next = rings.find((q) => q.r > first.r + 1.5 && q.r < first.r * 2.1);
  const arc = rings.find((q) => q.cover <= 0.92 && q.cover > 0.6 && q.r > first.r + 1.5 && q.r < first.r * 1.7);
  if (arc && gap(hits, arc.r)) return { c, r: first.r, outer: arc.r, note: "thread" };
  if (next && next.cover > 0.92) return { c, r: first.r, outer: next.r, note: "sink" };
  return { c, r: first.r, outer: first.r };
}

/** Závit má mezeru vcelku (asi čtvrtina kružnice), ne rozházenou. */
function gap(hits: number[][], r: number): boolean {
  let run = 0, long = 0;
  for (let k = 0; k < RAYS * 2; k++) {
    run = hits[k % RAYS].some((q) => Math.abs(q - r) < 2) ? 0 : run + 1;
    long = Math.max(long, run);
  }
  return long > RAYS * 0.08 && long < RAYS * 0.42;
}

/** Vzdálenosti středů čar na paprscích ze středu. */
function scan(w: number, h: number, m: Uint8Array, c: P, small: number, large: number, inner = false) {
  const hits: number[][] = [], ends: number[][] = [];
  const near: Uint8Array[] = [];
  for (let k = 0; k < RAYS; k++) {
    const u = Math.cos((k * 2 * Math.PI) / RAYS), v = Math.sin((k * 2 * Math.PI) / RAYS);
    const list: number[] = [], end: number[] = [], mark = new Uint8Array(Math.ceil(large) + 12);
    let from = -1;
    for (let r = Math.max(1, small - 5); r <= large + 6; r += STEP) {
      const x = Math.round(c[0] + u * r), y = Math.round(c[1] + v * r);
      const on = x >= 0 && y >= 0 && x < w && y < h && m[y * w + x] > 0;
      if (on && from < 0) from = r;
      if (!on && from >= 0) {
        const q = inner ? from : (from + r - STEP) / 2;
        list.push(q);
        end.push(r - STEP);
        if (r - from < 24) mark[Math.round(q)] = 1;
        from = -1;
      }
      // paprsek jde po ose nebo kótě: kružnici přes ni není vidět
      if (on && r - from >= 24) { if (!mark[Math.round(r) - 1]) mark.fill(1, Math.round(from), Math.round(r)); mark[Math.round(r)] = 1; }
    }
    hits.push(list);
    ends.push(end);
    near.push(mark);
  }
  return { hits, ends, near };
}

function count(near: Uint8Array[], r: number, slack: number): number {
  let n = 0;
  for (const l of near)
    for (let q = Math.max(0, Math.round(r - slack)); q <= Math.round(r + slack); q++) if (l[q]) { n++; break; }
  return n;
}
