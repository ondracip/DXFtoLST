/**
 * Obrázek výkresu (TIF, JPG, PNG, sken) -> plochy ohraničené čarami obrysu -> kontury dílu.
 * Čistá matematika bez Reactu a bez prohlížeče, běží ve vlákně trace.worker.ts.
 *
 * Postup: tenké čáry (kóty, osy) se odfiltrují podle tloušťky, zbylé čáry rozdělí papír na plochy.
 * Uživatel u každé plochy určí, jestli je to materiál, nebo otvor. Hranice mezi nimi vede středem čáry
 * a proloží se úsečkami, oblouky a kružnicemi. Souřadnice jsou v bodech obrázku, Y míří dolů.
 */

import { bores } from "./circles.ts";
import type { Bore, HoleNote, Round } from "./circles";
import type { P } from "./dxfgen";

/** Okraj kolem dílu v obrázku pro náhled [body]. */
export const PAD = 40;

export interface Bitmap { w: number; h: number; ink: Uint8Array } // ink: 1 = čára, 0 = papír

/** Plocha ohraničená čarami; `solid` = plný černý puntík (malá díra bez světlého středu). */
export interface Region {
  id: number;
  ids: number[];                           // čísla všech částí (viz Found.at)
  box: [number, number, number, number];   // x0, y0, x1, y1 včetně
  area: number;
  seeds: P[];                              // body uvnitř plochy (otvor rozdělený osami jich má víc)
  hole: boolean;                           // výchozí návrh: otvor
  solid: boolean;
}

export interface Candidate {
  box: [number, number, number, number];
  regions: Region[];
  line: number;                            // tloušťka čáry obrysu [body]
  score: number;
  outer: boolean;                          // spíš rámeček kolem dílu než díl
}

export interface Found {
  list: Candidate[];
  round: Round[];                          // kulaté bílé plochy, středy možných děr
  at: (x: number, y: number) => number;    // číslo plochy pod bodem obrázku
}

/** Vrchol kontury: r = zaoblení rohu, bulge = tg(sweep/4) oblouku k dalšímu vrcholu (0 = úsečka). */
export interface Node { p: P; r: number; bulge: number }

export type Shape = { note?: HoleNote } & (                                 // note = závit nebo zahloubení
  | { kind: "circle"; c: P; d: number }
  | { kind: "slot"; c: P; l: number; w: number; a: number }                 // a = natočení [rad]
  | { kind: "rect"; c: P; l: number; w: number; a: number; r: number }
  | { kind: "free"; nodes: Node[] });

export interface Traced { outer: Shape; holes: Shape[] }

// --- černobílý obrázek -------------------------------------------------------------------------------------------

/** Šedý obrázek -> čáry. Obrázky s čárami jen 1 až 3 body silnými se zvětší, aby šly tloušťky rozlišit. */
export function binarize(gray: Uint8Array, w: number, h: number): Bitmap & { zoom: number } {
  const first = threshold(gray, w, h, 1);
  const { hist } = widths(first);
  const total = hist.reduce((s, v) => s + v, 0);
  let mid = 1;
  for (let s = 0; mid < CAP && (s += hist[mid]) < total * 0.5; mid++);
  let zoom = Math.min(4, Math.max(1, Math.round(5 / mid)));
  while (zoom > 1 && w * h * zoom * zoom > 80e6) zoom--;
  return { ...(zoom > 1 ? threshold(gray, w, h, zoom) : first), zoom };
}

/** Práh podle okolí, aby nevadil stín na skenu. */
function threshold(gray: Uint8Array, w: number, h: number, zoom: number): Bitmap {
  let hi = 0;
  const hist = new Uint32Array(256);
  for (let i = 0; i < gray.length; i += 7) hist[gray[i]]++;
  for (let v = 0, best = 0; v < 256; v++) if (hist[v] > best) { best = hist[v]; hi = v; }
  if (hi < 100) { for (let i = 0; i < gray.length; i++) gray[i] = 255 - gray[i]; } // bílé čáry na tmavém pozadí
  // světlost papíru v okolí: 90. percentil po čtvercích
  const B = 64;
  const bw = Math.ceil(w / B), bh = Math.ceil(h / B);
  const paper = new Float32Array(bw * bh);
  for (let by = 0; by < bh; by++)
    for (let bx = 0; bx < bw; bx++) {
      const t = new Uint32Array(256);
      let n = 0;
      for (let y = by * B; y < Math.min(h, by * B + B); y += 2)
        for (let x = bx * B; x < Math.min(w, bx * B + B); x += 2) { t[gray[y * w + x]]++; n++; }
      let v = 255;
      for (let s = 0; v > 0 && (s += t[v]) < n * 0.1; v--);
      paper[by * bw + bx] = v;
    }
  const W = w * zoom, H = h * zoom;
  const ink = new Uint8Array(W * H);
  const at = (x: number, y: number) => gray[Math.min(h - 1, Math.max(0, y)) * w + Math.min(w - 1, Math.max(0, x))];
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) {
      let g: number, px: number, py: number;
      if (zoom === 1) { px = x; py = y; g = gray[y * w + x]; }
      else {
        const fx = (x + 0.5) / zoom - 0.5, fy = (y + 0.5) / zoom - 0.5;
        const ix = Math.floor(fx), iy = Math.floor(fy);
        const u = fx - ix, v = fy - iy;
        g = (at(ix, iy) * (1 - u) + at(ix + 1, iy) * u) * (1 - v) + (at(ix, iy + 1) * (1 - u) + at(ix + 1, iy + 1) * u) * v;
        px = Math.max(0, Math.round(fx)); py = Math.max(0, Math.round(fy));
      }
      if (g < paper[((py / B) | 0) * bw + ((px / B) | 0)] * 0.68) ink[y * W + x] = 1;
    }
  return { w: W, h: H, ink };
}

const CAP = 15;

/** Tloušťka čáry v každém černém bodě (nejkratší ze čtyř směrů), 0 = papír. */
export function widths({ w, h, ink }: Bitmap): { m: Uint8Array; hist: number[] } {
  const m = new Uint8Array(w * h);
  const hist = new Array<number>(CAP + 1).fill(0);
  const steps: [number, number][] = [[1, 1], [w, 1], [w + 1, Math.SQRT2], [w - 1, Math.SQRT2]];
  // okraj papíru se nepočítá, aby se nemusely hlídat meze
  for (let y = CAP; y < h - CAP; y++)
    for (let x = CAP, i = y * w + CAP; x < w - CAP; x++, i++) {
      if (!ink[i]) continue;
      let best = CAP;
      for (const [s, k] of steps) {
        let c = 1;
        for (let j = i + s; c < CAP && ink[j]; j += s) c++;
        for (let j = i - s; c < CAP && ink[j]; j -= s) c++;
        if (c * k < best) best = c * k;
      }
      m[i] = Math.max(1, Math.round(best));
      hist[m[i]]++;
    }
  return { m, hist };
}

/** Jen čáry aspoň `k` bodů silné; konce a rohy se doplní zpět z původního obrázku. */
export function thick(w: number, h: number, m: Uint8Array, k: number): Uint8Array {
  const out = new Uint8Array(w * h);
  for (let i = 0; i < m.length; i++) if (m[i] >= k) out[i] = 1;
  if (k <= 1) return out;
  for (let n = 2; n < 4; n++)
    for (let y = 1; y < h - 1; y++)
      for (let x = 1, i = y * w + 1; x < w - 1; x++, i++) {
        if (!m[i] || out[i]) continue;
        const near = (v: number) => v > 0 && v < n;
        if (near(out[i - 1]) || near(out[i + 1]) || near(out[i - w]) || near(out[i + w])) out[i] = n;
      }
  for (let i = 0; i < out.length; i++) if (out[i]) out[i] = 1;
  return out;
}

// --- plochy ------------------------------------------------------------------------------------------------------

interface Comp {
  ink: boolean; box: [number, number, number, number]; area: number; seed: P; parent: number; kids: number[]; first: P;
}

/** Souvislé plochy čar (8 sousedů) a papíru (4 sousedé) po vodorovných úsecích; šetří paměť u velkých skenů. */
function components(w: number, h: number, img: Uint8Array): { comps: Comp[]; at: (x: number, y: number) => number } {
  let cap = 1 << 18;
  let xs = new Int32Array(cap), up = new Int32Array(cap);
  let n = 0;
  const rows = new Int32Array(h + 1);
  const find = (a: number) => { while (up[a] !== a) { up[a] = up[up[a]]; a = up[a]; } return a; };
  const join = (a: number, b: number) => { a = find(a); b = find(b); if (a < b) up[b] = a; else up[a] = b; };
  // úseky řádku se střídají a začínají vždy papírem (i prázdným)
  for (let y = 0; y < h; y++) {
    rows[y] = n;
    let x = 0, c = 0;
    const o = y * w;
    while (x < w || c === 0) {
      if (n + 2 > cap) {
        cap *= 2;
        const a = new Int32Array(cap); a.set(xs); xs = a;
        const b = new Int32Array(cap); b.set(up); up = b;
      }
      xs[n] = x; up[n] = n; n++;
      while (x < w && img[o + x] === c) x++;
      c ^= 1;
    }
    rows[y + 1] = n;
    if (y === 0) continue;
    let i = rows[y - 1], j = rows[y];
    const endOf = (k: number, row: number) => (k + 1 < rows[row + 1] ? xs[k + 1] : w);
    while (i < rows[y] && j < n) {
      const ei = endOf(i, y - 1), ej = j + 1 < n ? xs[j + 1] : w;
      const ci = (i - rows[y - 1]) & 1, cj = (j - rows[y]) & 1;
      if (ci === cj) {
        const lo = Math.max(xs[i], xs[j]), hi = Math.min(ei, ej);
        if (xs[i] < ei && xs[j] < ej && (ci ? lo <= hi : lo < hi)) join(i, j);
      }
      if (ei < ej) i++;
      else if (ej < ei) j++;
      else {
        // šikmý dotyk černých úseků přes roh
        if (i + 1 < rows[y] && ((i + 1 - rows[y - 1]) & 1) && cj === 1 && xs[j] < ej) join(i + 1, j);
        if (j + 1 < n && ((j + 1 - rows[y]) & 1) && ci === 1 && xs[i] < ei) join(i, j + 1);
        i++; j++;
      }
    }
  }
  const map = new Map<number, number>();
  const comps: Comp[] = [];
  for (let y = 0; y < h; y++)
    for (let k = rows[y]; k < rows[y + 1]; k++) {
      const a = xs[k], b = (k + 1 < rows[y + 1] ? xs[k + 1] : w) - 1;
      if (b < a) continue;
      const r = find(k);
      let id = map.get(r);
      if (id === undefined) {
        id = comps.length;
        map.set(r, id);
        const left = k > rows[y] && xs[k - 1] < xs[k] ? map.get(find(k - 1)) ?? -1 : -1;
        comps.push({ ink: ((k - rows[y]) & 1) === 1, box: [a, y, b, y], area: 0, seed: [a, y], parent: left, kids: [], first: [a, y] });
      }
      const c = comps[id];
      c.area += b - a + 1;
      c.box[0] = Math.min(c.box[0], a); c.box[2] = Math.max(c.box[2], b); c.box[3] = y;
    }
  comps.forEach((c, i) => { if (c.parent >= 0) comps[c.parent].kids.push(i); });
  const at = (x: number, y: number) => {
    let lo = rows[y], hi = rows[y + 1] - 1;
    while (lo < hi) { const k = (lo + hi + 1) >> 1; if (xs[k] <= x) lo = k; else hi = k - 1; }
    return map.get(find(lo)) ?? -1;
  };
  return { comps, at };
}

const size = (b: Comp["box"]) => [b[2] - b[0] + 1, b[3] - b[1] + 1];

/** Nejčastější tloušťka čáry mezi čarami silnějšími než `k`. */
export function lineOf(hist: number[], k: number): number {
  let best = k;
  for (let i = k; i < 12; i++) if (hist[i] > hist[best]) best = i;
  return best;
}

/** Díly na obrázku: obrysová čára s plochami uvnitř. Nejpravděpodobnější první. */
export function candidates(w: number, h: number, img: Uint8Array, m: Uint8Array, line: number): Found {
  const { comps, at } = components(w, h, img);
  const found: Candidate[] = [];
  const minSize = Math.max(w, h) * 0.02;
  const frame = (c: Comp) => { const [bw, bh] = size(c.box); return bw > w * 0.75 && bh > h * 0.75; };
  const used = new Set<number>();
  const slack = Math.max(1.6, line * 0.55);
  const near = (v: number, want: number, tol: number) => Math.abs(v - want) <= tol;

  /** Světlé plochy otvoru (uzavřená čára stejné tloušťky jako obrys, i přeťatá osami), jinak null. */
  const ring = (j: number): number[] | null => {
    const top = comps[j].kids.reduce((v, q) => Math.max(v, comps[q].area), 0);
    let ws = comps[j].kids.filter((q) => comps[q].area > 2);
    if (ws.length > 6 && top > 400) ws = ws.filter((q) => comps[q].area > top * 0.03);   // bez drobných mezer mezi dvěma čarami těsně u sebe
    if (!ws.length || ws.length > 6) return null;
    const u: Comp["box"] = [Infinity, Infinity, -1, -1];
    let light = 0;
    for (const q of ws) {
      const o = comps[q].box;
      u[0] = Math.min(u[0], o[0]); u[1] = Math.min(u[1], o[1]); u[2] = Math.max(u[2], o[2]); u[3] = Math.max(u[3], o[3]);
      light += comps[q].area;
    }
    const [uw, uh] = size(u), b = comps[j].box;
    if (light < 7 || light < uw * uh * (ws.length > 1 ? 0.3 : 0.42)) return null;
    // na každé straně čára; osy smí přesahovat
    const sides = [u[0] - b[0], u[1] - b[1], b[2] - u[2], b[3] - u[3]];
    const good = sides.filter((v) => near(v, line, slack)).length;
    const long = sides.every((v) => v > line - slack && v < line * 8);
    // dvojitá čára (hrana zahloubení těsně kolem otvoru)
    if (ws.length === 1 && Math.min(uw, uh) > line * 6 && sides.every((v) => v > line - slack && v < line * 3) && light > (b[2] - b[0]) * (b[3] - b[1]) * 0.45) return ws;
    return good === 4 || sides.every((v) => v > line - slack && v <= line + slack + 2.5) || (ws.length > 1 && long) || (good >= 2 && long && Math.max(uw, uh) > line * 6) ? ws : null;
  };
  const spot = (j: number) => {
    const [dw, dh] = size(comps[j].box);
    const light = comps[j].kids.reduce((s, q) => s + comps[q].area, 0);
    return near(dw, dh, Math.max(1.5, dw * 0.15)) && dw >= Math.max(5, line * 1.6) && dw < line * 8 && light < 7 &&
      near((comps[j].area + light) / (dw * dh), Math.PI / 4, 0.12);
  };

  /** Rámeček kolem dílu nebo celého výkresu: uvnitř je velký tvar, který má sám otvory (soustředné zahloubení se nepočítá). */
  const holder = (own: number[], bw: number, bh: number) => own.some((k) => comps[k].kids.some((j) => {
    const [a, b] = size(comps[j].box);
    if (Math.min(a / bw, b / bh) < 0.15 || Math.max(a / bw, b / bh) < 0.3) return false;
    const mid = (b: Comp["box"]) => [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
    return comps[j].kids.some((q) => comps[q].kids.some((r) => {
      if (Math.max(...size(comps[r].box)) < line * 3 || (!ring(r) && !spot(r))) return false;
      const [u, v] = [mid(comps[j].box), mid(comps[r].box)];
      return Math.hypot(u[0] - v[0], u[1] - v[1]) > 6 + line;
    }));
  }));
  /** Značka průměru: kroužek šikmo přeškrtnutý na dvě půlky. */
  const slashed = (j: number, ws: number[]) => {
    if (ws.length !== 2) return false;
    const [a, b] = ws.map((q) => comps[q].box);
    if (Math.max(a[2], b[2]) - Math.min(a[0], b[0]) > minSize) return false;       // šikmá kóta velkého otvoru
    const o = comps[j].box;
    if (Math.min(a[1], b[1]) - o[1] < line * 2 + 1 || o[3] - Math.max(a[3], b[3]) < line * 2 + 1) return false;
    return [0, 1].every((i) => Math.min(a[i + 2], b[i + 2]) - Math.max(a[i], b[i]) > 0.4 * Math.min(a[i + 2] - a[i], b[i + 2] - b[i]));
  };

  comps.forEach((c, id) => {
    if (!c.ink || used.has(id) || frame(c)) return;
    const [bw, bh] = size(c.box);
    if (Math.max(bw, bh) < minSize || Math.min(bw, bh) < 6) return;
    const own = c.kids.filter((k) => comps[k].area > 12);
    const inner = own.reduce((s, k) => s + comps[k].area, 0);
    if (inner < 200) return;
    const regions: Region[] = own.map((k) => ({ id: k, ids: [k], box: comps[k].box, area: comps[k].area, seeds: [comps[k].seed], hole: false, solid: false }));
    const add = (j: number, ids: number[], hole: boolean, solid = false) => regions.push({
      id: ids[0], ids, box: comps[solid || ids.length > 1 ? j : ids[0]].box, area: ids.reduce((s, q) => s + comps[q].area, 0),
      seeds: ids.map((q) => comps[q].seed), hole, solid,
    });
    const holds = holder(own, bw, bh);
    let letters = 0;
    const pierced = new Set<number>();   // plochy, ve kterých jsou otvory: určitě materiál
    for (const k of own) {
      const before = regions.length;
      // co leží uvnitř materiálu: kroužky a drážky = otvory, písmena a zbytky kót ne
      const kids = comps[k].kids.map((j) => ({ j, b: comps[j].box, s: size(comps[j].box), ws: ring(j), dot: spot(j) }));
      kids.sort((a, b) => a.b[0] - b.b[0]);
      const twin = (q: (typeof kids)[number]) => kids.some((o) => o !== q && o.ws && [0, 1].every((i) => near(o.s[i], q.s[i], q.s[i] * 0.2)));
      for (const q of kids) if (q.ws && slashed(q.j, q.ws) && !twin(q)) q.ws = null;
      const wide = kids.reduce((s, q) => Math.max(s, q.s[0]), 0);
      // písmena: mají hned vedle sebe další znak podobné výšky (čárky os se nepočítají); „0“ v textu se pozná podle souseda
      const text = new Set<number>(kids.filter((q) => !q.ws && !q.dot && Math.min(...q.s) > line * 1.6).map((q) => q.j));
      const glyph = (q: (typeof kids)[number], i: number) => {
        const reach = Math.max(...q.s) * 0.6, mine = Math.max(...q.s);
        for (let d = -1; d <= 1; d += 2)
          for (let t = i + d; t >= 0 && t < kids.length; t += d) {
            const o = kids[t];
            if (d > 0 ? o.b[0] > q.b[2] + reach : o.b[0] < q.b[0] - reach - wide) break;
            if (!text.has(o.j)) continue;
            const gx = Math.max(o.b[0] - q.b[2], q.b[0] - o.b[2]), gy = Math.max(o.b[1] - q.b[3], q.b[1] - o.b[3]);
            const big = Math.max(...o.s);
            if (Math.max(gx, gy) < reach && Math.min(gx, gy) < -0.4 * mine && big > mine * 0.6 && big < mine * 3) return true;
          }
        return false;
      };
      for (let more = true; more; ) {
        more = false;
        kids.forEach((q, i) => { if (!text.has(q.j) && glyph(q, i)) { text.add(q.j); more = true; } });
      }
      letters += text.size;
      kids.forEach((q) => {
        if (holds && Math.min(...q.s) >= minSize) return;   // díl v rámečku se nabídne samostatně
        used.add(q.j);
        if (q.dot) add(q.j, [q.j], !text.has(q.j), true);
        else if (q.ws) add(q.j, q.ws, !text.has(q.j) || Math.min(...q.s) > minSize);
        else for (const x of comps[q.j].kids) if (comps[x].area > 6) add(q.j, [x], false);
      });
      if (regions.slice(before).some((r) => r.hole)) pierced.add(k);
    }
    // hrany a drážky přes celý díl z něj tabulku nedělají
    const drilled = regions.filter((r) => r.hole).length > 2;
    const rows = own.filter((k) => comps[k].area > inner * 0.005);
    const span = [0, 1].map((i) => Math.max(...rows.map((k) => comps[k].box[i + 2])) - Math.min(...rows.map((k) => comps[k].box[i])));
    const across = (k: number) => [0, 1].some((i) => comps[k].box[i + 2] - comps[k].box[i] > span[i] * 0.95);
    const stripes = !drilled && rows.length > 2 && rows.reduce((s, k) => s + (across(k) ? comps[k].area : 0), 0) > inner * 0.8;
    // plochy mezi obrysem a kótou stejně silnou jako obrys: poznají se podle šipky na okraji
    if (own.length > 1 && !stripes) {
      const main = own.reduce((a, b) => (comps[b].area > comps[a].area ? b : a));
      const arrows = new Map<number, number>();
      const fat = Math.max(line * 2 + 1, line + 3);
      for (let y = c.box[1]; y <= c.box[3]; y++)
        for (let x = c.box[0], i = y * w + x; x <= c.box[2]; x++, i++) {
          if (m[i] < fat || !img[i]) continue;
          for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            let a = x, b = y, n = 0;
            while (n++ < 14 && a > 0 && b > 0 && a < w - 1 && b < h - 1 && img[b * w + a]) { a += dx; b += dy; }
            if (img[b * w + a]) continue;
            const r = at(a, b);
            arrows.set(r, (arrows.get(r) ?? 0) + 1);
          }
        }
      for (const r of regions) if ((pierced.size ? !pierced.has(r.id) : r.id !== main) && !r.solid && (arrows.get(r.id) ?? 0) > line * 8 && own.includes(r.id)) r.hole = true;
    }
    // drobná plocha přilepená zvenku k obrysu (značka drsnosti, šipka) k dílu nepatří
    if (own.length > 1) {
      const main = own.reduce((a, b) => (comps[b].area > comps[a].area ? b : a)), b = [0, 1, 2, 3].map((i) => (i < 2 ? Math.min : Math.max)(...own.filter((k) => comps[k].area > comps[main].area * 0.02).map((k) => comps[k].box[i])));
      for (const r of regions) if (own.includes(r.id) && r.area < comps[main].area * 0.003 && (r.box[2] < b[0] || r.box[0] > b[2] || r.box[3] < b[1] || r.box[1] > b[3])) r.hole = true;
    }
    // totéž u prázdných šipek: pole kóty má v rozích malé trojúhelníky
    if (own.length > 4) {
      const main = own.reduce((a, b) => (comps[b].area > comps[a].area ? b : a));
      const tips = own.filter((k) => { const [a, b] = size(comps[k].box); return Math.max(a, b) < line * 16 && comps[k].area < a * b * 0.68 && comps[k].area > a * b * 0.25; });
      for (const r of regions) {
        if (!own.includes(r.id) || r.id === main || pierced.has(r.id) || tips.includes(r.id)) continue;
        const near = tips.filter((k) => { const b = comps[k].box, e = line * 2 + 2; return b[0] > r.box[0] - e && b[2] < r.box[2] + e && b[1] > r.box[1] - e && b[3] < r.box[3] + e; });
        if (near.length < 2) continue;
        r.hole = true;
        for (const q of regions) if (near.includes(q.id)) q.hole = true;
      }
    }
    // razítko a tabulky: hodně pravoúhlých políček
    const cells = own.filter((k) => { const [a, b] = size(comps[k].box); return comps[k].area > a * b * 0.9; }).length;
    const holes = Math.min(20, regions.filter((r) => r.hole && !own.includes(r.id)).length);
    const [pw, ph] = size(c.box);
    const table = !stripes && Math.max(...own.map((k) => comps[k].area)) < pw * ph * 0.6 && ((cells >= 6 && cells > own.length * 0.6) || (own.length >= 3 && letters > 25 && regions.filter((r) => r.hole && !own.includes(r.id)).length < 6));
    const outer = holds || (pw > w * 0.88 && ph > h * 0.35) || (ph > h * 0.88 && pw > w * 0.35);   // rámeček, kóty by se vedle dílu nevešly
    // čím víc plochy obálky díl vyplňuje, tím spíš je to pohled zepředu, ne prostorový obrázek
    const mat = regions.filter((r) => own.includes(r.id) && !r.hole);
    const area = mat.reduce((s, r) => s + r.area, 0) + regions.reduce((s, r) => s + (own.includes(r.id) ? 0 : r.area), 0);
    const mw = Math.max(...mat.map((r) => r.box[2])) - Math.min(...mat.map((r) => r.box[0])) + 1;
    const mh = Math.max(...mat.map((r) => r.box[3])) - Math.min(...mat.map((r) => r.box[1])) + 1;
    found.push({
      box: c.box, regions, line, outer,
      score: (stripes ? 0.5 : 1) * Math.sqrt(mw * mh) * Math.min(1, (area / (mw * mh)) * 1.3) * (table ? 0.15 : 1) * (outer ? 0.05 : 1) * (1 + holes / 20),
    });
  });
  const round = comps.flatMap((c): Round[] => {
    const [bw, bh] = size(c.box);
    if (c.ink || bw < 12 || Math.abs(bw - bh) > 1.5 + bw * 0.05 || Math.abs(c.area / (bw * bh) - Math.PI / 4) > 0.07) return [];
    return [{ c: [(c.box[0] + c.box[2]) / 2, (c.box[1] + c.box[3]) / 2], r: (bw + bh) / 4 }];
  });
  return { list: found.sort((a, b) => b.score - a.score).slice(0, 24), round, at };
}

/** Vyzkouší různé tloušťky čáry a vybere tu, při které je nejlepší díl nejúplnější. */
export function detect(b: Bitmap): { k: number; m: Uint8Array; hist: number[] } {
  const { m, hist } = widths(b);
  let best = { k: 1, score: 0, holes: 0 };
  let miss = 0;
  const frames: Candidate["box"][] = [];   // rámeček zůstane rámečkem, i když z něj silnější čára nechá jen obdélník
  for (let k = 2; k <= 9 && miss < 3; k++) {
    if (hist.slice(k, 12).reduce((s, v) => s + v, 0) < 500) break;
    const { list } = candidates(b.w, b.h, thick(b.w, b.h, m, k), m, lineOf(hist, k));
    for (const c of list) if (c.outer) frames.push(c.box);
    const framed = (c: Candidate) => !c.outer && frames.some((f) => f.every((v, i) => Math.abs(v - c.box[i]) < 12));
    const rate = (c: Candidate) => c.score * (framed(c) ? 0.05 : 1);
    const top = list.reduce<Candidate | null>((a, c) => (!a || rate(c) > rate(a) ? c : a), null);
    const score = top ? rate(top) : 0;
    // větší otvory, které při silnější čáře zmizely
    const big = top ? top.regions.filter((r) => r.hole && !r.solid && Math.min(r.box[2] - r.box[0], r.box[3] - r.box[1]) > Math.max(b.w, b.h) * 0.015 && r.area > 0.5 * (r.box[2] - r.box[0]) * (r.box[3] - r.box[1])).length : 0;
    if (k > 5 && big < best.holes && score < best.score * 1.3) { miss++; continue; }
    // silnější čára při stejném výsledku znamená méně zbytků kót
    if (score > best.score * 0.9) { best = { k, score: Math.max(score, best.score), holes: big }; miss = 0; } else miss++;
  }
  return { k: best.k, m, hist };
}

// --- hranice materiálu -------------------------------------------------------------------------------------------

/** Vzdálenosti (v pětinách bodu, nejvýš 255) od bodů, kde src === val. */
function distance(w: number, h: number, src: Uint8Array, val: number): Uint8Array {
  const d = new Uint8Array(w * h);
  for (let i = 0; i < d.length; i++) d[i] = src[i] === val ? 0 : 255;
  const relax = (i: number, j: number, c: number) => { const v = d[j] + c; if (v < d[i]) d[i] = v; };
  for (let y = 1; y < h - 1; y++)
    for (let x = 1, i = y * w + 1; x < w - 1; x++, i++) {
      if (!d[i]) continue;
      relax(i, i - 1, 5); relax(i, i - w, 5); relax(i, i - w - 1, 7); relax(i, i - w + 1, 7);
    }
  for (let y = h - 2; y > 0; y--)
    for (let x = w - 2, i = y * w + x; x > 0; x--, i--) {
      if (!d[i]) continue;
      relax(i, i + 1, 5); relax(i, i + w, 5); relax(i, i + w + 1, 7); relax(i, i + w - 1, 7);
    }
  return d;
}

function fill(w: number, h: number, img: Uint8Array, seed: P, from: number, to: number) {
  const stack = [seed[1] * w + seed[0]];
  if (img[stack[0]] !== from) return;
  img[stack[0]] = to;
  const push = (i: number) => { if (img[i] === from) { img[i] = to; stack.push(i); } };
  while (stack.length) {
    const i = stack.pop()!, x = i % w, y = (i / w) | 0;
    if (x > 0) push(i - 1);
    if (x < w - 1) push(i + 1);
    if (y > 0) push(i - w);
    if (y < h - 1) push(i + w);
  }
}

/** Uzavřené čáry nulové hladiny pole f (marching squares), materiál f > 0. */
function contoursOf(w: number, h: number, f: Int16Array): P[][] {
  // hrana mřížky: 2*i = vodorovná (i, i+1), 2*i+1 = svislá (i, i+w)
  const next = new Map<number, number>();
  const pos = (v: number) => v > 0;
  for (let y = 0; y < h - 1; y++)
    for (let x = 0, i = y * w; x < w - 1; x++, i++) {
      const k = (pos(f[i]) ? 1 : 0) | (pos(f[i + 1]) ? 2 : 0) | (pos(f[i + w + 1]) ? 4 : 0) | (pos(f[i + w]) ? 8 : 0);
      if (k === 0 || k === 15) continue;
      const T = 2 * i, R = 2 * (i + 1) + 1, B = 2 * (i + w), L = 2 * i + 1;
      const go = (a: number, b: number) => next.set(a, b);
      // směr: materiál po pravé ruce (na obrazovce)
      switch (k) {
        case 1: go(T, L); break;
        case 2: go(R, T); break;
        case 3: go(R, L); break;
        case 4: go(B, R); break;
        case 5: go(T, R); go(B, L); break;
        case 6: go(B, T); break;
        case 7: go(B, L); break;
        case 8: go(L, B); break;
        case 9: go(T, B); break;
        case 10: go(L, T); go(R, B); break;
        case 11: go(R, B); break;
        case 12: go(L, R); break;
        case 13: go(T, R); break;
        case 14: go(L, T); break;
      }
    }
  const point = (e: number): P => {
    const i = e >> 1, j = e & 1 ? i + w : i + 1;
    const t = f[i] / (f[i] - f[j]);
    const x = i % w, y = (i / w) | 0;
    return e & 1 ? [x, y + t] : [x + t, y];
  };
  const out: P[][] = [];
  while (next.size) {
    const start = next.keys().next().value as number;
    const loop: P[] = [];
    let e: number | undefined = start;
    while (e !== undefined && next.has(e)) {
      const q: number = next.get(e)!;
      next.delete(e);
      loop.push(point(e));
      e = q;
    }
    if (e === start && loop.length > 8) out.push(loop);
  }
  return out;
}

export const signedArea = (p: P[]) => {
  let s = 0;
  for (let i = 0, j = p.length - 1; i < p.length; j = i++) s += p[j][0] * p[i][1] - p[i][0] * p[j][1];
  return s / 2;
};

/** Kontury dílu podle toho, které plochy jsou materiál. Vrací null, když nezbyl žádný materiál. */
/** Závity, zahloubení a otvory přeťaté osami uvnitř dílu. */
export const boresOf = (w: number, h: number, m: Uint8Array, part: Candidate, round: Round[]) => bores(w, h, m, part.box, part.line, round);

export function trace(w: number, h: number, img: Uint8Array, part: Candidate, holes: Set<number>, found: Bore[] = []): Traced | null {
  const pad = Math.ceil(part.line) + 6;
  const [x0, y0] = [Math.max(0, part.box[0] - pad), Math.max(0, part.box[1] - pad)];
  const [x1, y1] = [Math.min(w - 1, part.box[2] + pad), Math.min(h - 1, part.box[3] + pad)];
  const cw = x1 - x0 + 1, ch = y1 - y0 + 1;
  // 0 papír jinde, 1 čára, 2 materiál, 3 otvor
  const lab = new Uint8Array(cw * ch);
  for (let y = 0; y < ch; y++) lab.set(img.subarray((y + y0) * w + x0, (y + y0) * w + x0 + cw), y * cw);
  for (const r of part.regions) {
    if (r.solid) continue;
    for (const s of r.seeds) fill(cw, ch, lab, [s[0] - x0, s[1] - y0], 0, holes.has(r.id) ? 3 : 2);
  }
  // čáry uvnitř materiálu, které nic neohraničují (písmena, osy, zbytky kót), se počítají k materiálu samy:
  // z obou stran je materiál. Plné puntíky označené jako otvor se kreslí zvlášť.
  const dots: Shape[] = [];
  for (const r of part.regions) {
    if (!r.solid || !holes.has(r.id)) continue;
    const [bw, bh] = size(r.box);
    // průměr do středu čáry kružnice
    dots.push({ kind: "circle", c: [(r.box[0] + r.box[2]) / 2, (r.box[1] + r.box[3]) / 2], d: Math.max(1, (bw + bh) / 2 - part.line) });
  }
  // 3 = otvor; co zbylo nepojmenované a není zvenku, jsou drobné mezery mezi čarami (nebo malá díra přeťatá osami)
  fill(cw, ch, lab, [0, 0], 0, 4);
  const reach = Math.ceil(part.line) + 2;
  for (let y = reach; y < ch - reach; y++)
    for (let x = reach, i = y * cw + x; x < cw - reach; x++, i++) {
      if (lab[i] !== 0) continue;
      // škvíra mezi obrysem a šipkou, která se ho dotýká, do obrysu nepatří
      for (let d = 1; d <= reach; d++) if (lab[i - d] === 4 || lab[i + d] === 4 || lab[i - d * cw] === 4 || lab[i + d * cw] === 4) { lab[i] = 2; break; }
    }
  for (let i = 0; i < lab.length; i++) if (lab[i] >= 3) lab[i] = 0;
  // závity a zahloubení: místo soustředných kružnic jediný otvor; co uživatel přepnul ručně, zůstane podle něj
  const round: Shape[] = [];
  for (const b of found) {
    const inside = part.regions.filter((r) => Math.hypot((r.box[0] + r.box[2]) / 2 - b.c[0], (r.box[1] + r.box[3]) / 2 - b.c[1]) < b.outer && r.box[2] - r.box[0] < b.outer * 2.2);
    if (inside.some((r) => r.hole !== holes.has(r.id)) || (!b.note && (inside.length === 1 || b.r < Math.max(12, part.line * 2.5)))) continue;
    const c: P = [b.c[0] - x0, b.c[1] - y0], R = b.outer + part.line + 2;
    const in4 = (d: number) => [[1, 0], [-1, 0], [0, 1], [0, -1]].map(([u, v]) => ((c[1] + v * d) | 0) * cw + ((c[0] + u * d) | 0));
    if (c[0] < R || c[1] < R || c[0] + R >= cw || c[1] + R >= ch || in4(R + 2).filter((i) => lab[i] === 0).length > 1) continue;
    const nose = b.note === "sink" ? odd(cw, ch, img, w, x0, y0, c, b, part.line) : null;
    for (let y = Math.ceil(c[1] - R); y <= c[1] + R; y++)
      for (let x = Math.ceil(c[0] - R); x <= c[0] + R; x++)
        if (Math.hypot(x - c[0], y - c[1]) <= R) lab[y * cw + x] = nose?.[y * cw + x] ?? 2;
    for (let i = dots.length - 1; i >= 0; i--) { const q = dots[i]; if (q.kind === "circle" && Math.hypot(q.c[0] - b.c[0], q.c[1] - b.c[1]) < R) dots.splice(i, 1); }
    if (!nose) round.push({ kind: "circle", c: b.c, d: 2 * b.r, ...(b.note && { note: b.note }) });
  }
  const dIn = distance(cw, ch, lab, 2), dOut = distance(cw, ch, lab, 0);
  const f = new Int16Array(cw * ch);
  for (let i = 0; i < f.length; i++) f[i] = lab[i] === 2 ? 5 + Math.min(250, dOut[i]) : lab[i] === 0 ? -5 - Math.min(250, dIn[i]) : dOut[i] - dIn[i] || 0;
  for (let i = 0; i < cw; i++) { f[i] = -9; f[(ch - 1) * cw + i] = -9; }
  for (let i = 0; i < ch; i++) { f[i * cw] = -9; f[i * cw + cw - 1] = -9; }
  // f = 0 přesně na středu čáry by dělalo dvojité průsečíky
  for (let i = 0; i < f.length; i++) f[i] = f[i] * 2 + 1;
  const loops = contoursOf(cw, ch, f).filter((l) => Math.abs(signedArea(l)) > 10);
  if (!loops.length) return null;
  loops.sort((a, b) => Math.abs(signedArea(b)) - Math.abs(signedArea(a)));
  const sign = Math.sign(signedArea(loops[0]));
  const outer = loops[0].map(([x, y]): P => [x + x0, y + y0]);
  const inner = loops.slice(1).filter((l) => Math.sign(signedArea(l)) !== sign).map((l) => l.map(([x, y]): P => [x + x0, y + y0]));
  const chosen = part.regions.filter((r) => holes.has(r.id) && !r.solid);
  const shapes = tidy([...inner.flatMap((l): Shape[] => {
    const q = fit(l), b = [Math.min(...l.map((p) => p[0])), Math.min(...l.map((p) => p[1])), Math.max(...l.map((p) => p[0])), Math.max(...l.map((p) => p[1]))];
    const [bw, bh] = [b[2] - b[0], b[3] - b[1]];
    const real = (q.kind === "circle" && Math.min(bw, bh) >= 6) || (Math.min(bw, bh) >= 6 && Math.abs(bw - bh) < 0.25 * bw && bw < part.line * 6) || chosen.some((r) => { const [u, v] = [(r.box[0] + r.box[2]) / 2, (r.box[1] + r.box[3]) / 2]; return u > b[0] && u < b[2] && v > b[1] && v < b[3]; });
    return real ? [q] : [];
  }), ...dots, ...round]);
  // stejně velký otvor jako závit je taky závit, jen jeho oblouk přetíná kóta
  const threads = shapes.filter((s) => s.note === "thread" && s.kind === "circle").map((s) => (s as { d: number }).d);
  for (const s of shapes) if (s.kind === "circle" && !s.note && threads.some((d) => Math.abs(d - s.d) < d * 0.08)) s.note = "thread";
  return { outer: fit(outer), holes: shapes };
}

/** Zahloubený otvor, který není kulatý (třeba s nosem pro šroub): 0 = otvor, 1 = jeho čára, 2 = materiál. Kulatý vrací null. */
function odd(cw: number, ch: number, img: Uint8Array, w: number, x0: number, y0: number, c: P, b: Bore, line: number): Uint8Array | null {
  const R = Math.ceil(b.outer), S = 2 * R + 1, [ox, oy] = [Math.round(c[0]) - R, Math.round(c[1]) - R];
  const a = new Uint8Array(S * S);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) a[y * S + x] = img[(y + oy + y0) * w + x + ox + x0] || Math.hypot(x - R, y - R) > b.outer ? 1 : 0;
  const free = (x: number, y: number) => a[y * S + x] === 0;
  let seed: P | null = null;
  for (let d = 0; d < b.r && !seed; d++) if (free(R + d, R + (d >> 1))) seed = [R + d, R + (d >> 1)];
  if (!seed) return null;
  fill(S, S, a, seed, 0, 5);
  let n = 0;
  for (const v of a) if (v === 5) n++;
  const want = Math.PI * (b.r - line / 2) ** 2;
  if (n < want * 1.04 || n > Math.PI * (b.outer - line) ** 2 * 0.95) return null;
  const out = new Uint8Array(cw * ch).fill(2), k = Math.ceil(line) + 1;
  for (let y = 0; y < S; y++)
    for (let x = 0; x < S; x++) {
      const i = (y + oy) * cw + x + ox;
      if (a[y * S + x] === 5) { out[i] = 0; continue; }
      if (!img[(y + oy + y0) * w + x + ox + x0]) continue;
      for (let v = -k; v <= k && out[i] === 2; v++)
        for (let u = -k; u <= k; u++) if (a[(y + v) * S + x + u] === 5 && x + u >= 0 && x + u < S) { out[i] = 1; break; }
    }
  return out;
}

const mean = (v: number[]) => v.reduce((s, x) => s + x, 0) / v.length;

/** Sjednotí hodnoty, které se liší jen nepřesností obrázku (stejné průměry, díry v jedné řadě). */
function level<T>(items: T[], get: (i: T) => number, set: (i: T, v: number) => void, gap: number, span: number, min: number) {
  const s = [...items].sort((a, b) => get(a) - get(b));
  for (let i = 0; i < s.length; ) {
    let j = i + 1;
    while (j < s.length && get(s[j]) - get(s[j - 1]) < gap && get(s[j]) - get(s[i]) < span) j++;
    const g = s.slice(i, j);
    if (g.length >= min) { const v = mean(g.map(get)); g.forEach((q) => set(q, v)); }
    i = j;
  }
}

function tidy(holes: Shape[]): Shape[] {
  for (const h of holes)
    if (h.kind === "slot" || h.kind === "rect") {
      const q = Math.round(h.a / (Math.PI / 2)) * (Math.PI / 2);
      if (Math.abs(h.a - q) < 0.03) h.a = q;
      h.a = ((h.a % Math.PI) + Math.PI) % Math.PI;
    }
  const circles = holes.filter((h) => h.kind === "circle") as Extract<Shape, { kind: "circle" }>[];
  level(circles, (h) => h.d, (h, v) => { h.d = v; }, 0.6, 1.8, 2);
  for (const kind of ["slot", "rect"] as const) {
    const g = holes.filter((h) => h.kind === kind) as Extract<Shape, { kind: "slot" }>[];
    level(g, (h) => h.l, (h, v) => { h.l = v; }, 0.8, 1.8, 2);
    level(g, (h) => h.w, (h, v) => { h.w = v; }, 0.8, 1.8, 2);
  }
  const placed = holes.filter((h) => h.kind !== "free") as Exclude<Shape, { kind: "free" }>[];
  for (const k of [0, 1]) level(placed, (h) => h.c[k], (h, v) => { h.c[k] = v; }, 0.45, 1.3, 3);
  return holes;
}

// --- proložení -----------------------------------------------------------------------------------------------------

const hyp = Math.hypot;


function circleFit(p: P[], a = 0, b = p.length): { c: P; r: number; err: number; rms: number } | null {
  // Kasa kolem těžiště
  const n = b - a;
  let mx = 0, my = 0;
  for (let i = a; i < b; i++) { mx += p[i % p.length][0]; my += p[i % p.length][1]; }
  mx /= n; my /= n;
  let uu = 0, vv = 0, uv = 0, zu = 0, zv = 0, zz = 0;
  for (let i = a; i < b; i++) {
    const u = p[i % p.length][0] - mx, v = p[i % p.length][1] - my, z = u * u + v * v;
    uu += u * u; vv += v * v; uv += u * v; zu += z * u; zv += z * v; zz += z;
  }
  const det = uu * vv - uv * uv;
  if (Math.abs(det) < 1e-9 * (uu + vv) ** 2) return null;
  const cu = (zu * vv - zv * uv) / det / 2, cv = (zv * uu - zu * uv) / det / 2;
  const r = Math.sqrt(cu * cu + cv * cv + zz / n);
  const c: P = [mx + cu, my + cv];
  let err = 0, s2 = 0;
  for (let i = a; i < b; i++) {
    const e = Math.abs(hyp(p[i % p.length][0] - c[0], p[i % p.length][1] - c[1]) - r);
    err = Math.max(err, e); s2 += e * e;
  }
  return { c, r, err, rms: Math.sqrt(s2 / n) };
}

interface Line { m: P; d: P; err: number; rms: number }

function lineFit(p: P[], a: number, b: number): Line {
  const n = b - a;
  let mx = 0, my = 0;
  for (let i = a; i < b; i++) { mx += p[i % p.length][0]; my += p[i % p.length][1]; }
  mx /= n; my /= n;
  let uu = 0, vv = 0, uv = 0;
  for (let i = a; i < b; i++) {
    const u = p[i % p.length][0] - mx, v = p[i % p.length][1] - my;
    uu += u * u; vv += v * v; uv += u * v;
  }
  const t = 0.5 * Math.atan2(2 * uv, uu - vv);
  let d: P = [Math.cos(t), Math.sin(t)];
  const q = p[(b - 1) % p.length], s = p[a % p.length];
  if ((q[0] - s[0]) * d[0] + (q[1] - s[1]) * d[1] < 0) d = [-d[0], -d[1]];
  let err = 0, s2 = 0;
  for (let i = a; i < b; i++) {
    const e = Math.abs((p[i % p.length][0] - mx) * d[1] - (p[i % p.length][1] - my) * d[0]);
    err = Math.max(err, e); s2 += e * e;
  }
  return { m: [mx, my], d, err, rms: Math.sqrt(s2 / n) };
}

/** Rohy lomené čáry (Douglas–Peucker) jako indexy bodů. */
function simplify(p: P[], tol: number): number[] {
  const n = p.length;
  let far = 0;
  for (let i = 1; i < n; i++) if (hyp(p[i][0] - p[0][0], p[i][1] - p[0][1]) > hyp(p[far][0] - p[0][0], p[far][1] - p[0][1])) far = i;
  let s0 = 0; // začít v rohu: nejvzdálenější bod od nejvzdálenějšího
  for (let i = 0; i < n; i++) if (hyp(p[i][0] - p[far][0], p[i][1] - p[far][1]) > hyp(p[s0][0] - p[far][0], p[s0][1] - p[far][1])) s0 = i;
  const keep = new Set<number>([s0, far]);
  const stack: [number, number][] = [[s0, far < s0 ? far + n : far], [far, s0 < far ? s0 + n : s0]];
  while (stack.length) {
    const [a, b] = stack.pop()!;
    const A = p[a % n], B = p[b % n];
    const L = hyp(B[0] - A[0], B[1] - A[1]) || 1;
    let best = tol, at = -1;
    for (let i = a + 1; i < b; i++) {
      const q = p[i % n];
      const e = Math.abs((q[0] - A[0]) * (B[1] - A[1]) - (q[1] - A[1]) * (B[0] - A[0])) / L;
      if (e > best) { best = e; at = i; }
    }
    if (at >= 0) { keep.add(at % n); stack.push([a, at], [at, b]); }
  }
  return [...keep].sort((a, b) => a - b);
}

type Prim = { a: number; b: number; line?: Line; arc?: { c: P; r: number } };

/** Nejmenší počet úseček a oblouků, které kopírují body kontury. */
function primitives(p: P[]): Prim[] {
  const n = p.length;
  const v = simplify(p, 0.75);
  if (v.length < 3) return [];
  const next = (k: number) => (k + 1 < v.length ? v[k + 1] : v[0] + n);
  // začátek uprostřed nejdelší hrany, aby se nerozdělil žádný oblouk; hranu pak spojí fit()
  let long = 0;
  for (let k = 0; k < v.length; k++) if (next(k) - v[k] > next(long) - v[long]) long = k;
  const middle = ((v[long] + next(long)) >> 1) % n;
  if (!v.includes(middle)) v.push(middle);
  v.sort((x, y) => x - y);
  const start = v.indexOf(middle), K = v.length;
  const idx = (k: number) => (k < K ? v[k] : v[k - K] + n);
  const cost = new Float64Array(K + 1).fill(Infinity);
  const prev: (Prim & { k: number })[] = [];
  cost[0] = 0;
  const at = (k: number) => idx((start + k) % K) + (start + k >= K ? n : 0);
  for (let i = 0; i < K; i++) {
    if (cost[i] === Infinity) continue;
    const a = at(i);
    let misses = 0;
    for (let j = i + 1; j <= K && misses < 4; j++) {
      const b = at(j) + 1;
      if (b - a > n + 1) break;
      const line = lineFit(p, a, b);
      const L = b - a;
      let c = Infinity, prim: Prim | null = null;
      if (j === i + 1 || (line.err < 1.1 && line.rms < 0.5) || (L > 150 && line.err < 3.5 && line.rms < 0.7 && outliers(p, a, b, line) < Math.max(25, L * 0.05))) { c = 1 + line.rms * 0.6 + (L < 5 ? 0.6 : 0); prim = { a, b, line }; }
      if (j > i + 1 || L > 8) {
        const arc = circleFit(p, a, b);
        if (arc && arc.err < 0.95 && arc.rms < 0.42 && arc.r < 20000 && L / arc.r > 0.05) {
          const ca = 1.45 + arc.rms * 0.6;
          if (ca < c) { c = ca; prim = { a, b, arc }; }
        }
      }
      if (!prim) { misses++; continue; }
      misses = 0;
      if (cost[i] + c < cost[j]) { cost[j] = cost[i] + c; prev[j] = { ...prim, k: i }; }
    }
  }
  const out: Prim[] = [];
  for (let k = K; k > 0; k = prev[k].k) out.unshift(prev[k]);
  return out;
}

const cross = (a: P, b: P) => a[0] * b[1] - a[1] * b[0];
const dot = (a: P, b: P) => a[0] * b[0] + a[1] * b[1];
const meet = (a: Line, b: Line): P | null => {
  const D = cross(a.d, b.d);
  if (Math.abs(D) < 0.02) return null;
  const t = cross([b.m[0] - a.m[0], b.m[1] - a.m[1]], b.d) / D;
  return [a.m[0] + a.d[0] * t, a.m[1] + a.d[1] * t];
};
const foot = (l: Line, q: P): P => { const t = dot([q[0] - l.m[0], q[1] - l.m[1]], l.d); return [l.m[0] + l.d[0] * t, l.m[1] + l.d[1] * t]; };

/** Kontura z bodů -> kružnice, drážka, obdélník, nebo obecný tvar z úseček a oblouků. */
export function fit(p: P[]): Shape {
  const n = p.length;
  const c = circleFit(p);
  if (c && (c.err < 0.95 || (c.err < 0.09 * c.r && c.rms < 0.05 * c.r && c.r < 30))) return { kind: "circle", c: c.c, d: 2 * c.r };
  const bx = p.map((q) => q[0]), by = p.map((q) => q[1]);
  const [sw, sh] = n < 90 ? [Math.max(...bx) - Math.min(...bx), Math.max(...by) - Math.min(...by)] : [0, 9];
  if (c && Math.abs(sw - sh) < sw * 0.14 && c.err < 0.2 * c.r) return { kind: "circle", c: c.c, d: 2 * c.r };
  const small = smallShape(p);
  if (small) return small;
  const pr = primitives(p);
  if (pr.length < 2) return { kind: "free", nodes: simplify(p, 0.75).map((i) => ({ p: p[i], r: 0, bulge: 0 })) };
  // jedna hrana rozdělená šumem na dvě
  for (let i = 0; pr.length > 2 && i < pr.length; ) {
    const j = (i + 1) % pr.length, q = pr[i], t = pr[j];
    if (q.line && t.line && Math.abs(cross(q.line.d, t.line.d)) < 0.012 && dot(q.line.d, t.line.d) > 0) {
      const b = t.b + (t.b <= q.a ? n : 0);
      const l = lineFit(p, q.a, b);
      if (l.err < 1.6 && l.rms < 0.6) {
        pr[i] = { a: q.a, b, line: l };
        pr.splice(j, 1);
        if (j < i) i--;
        continue;
      }
    }
    i++;
  }
  // zpřesnění úseček bez konců (tam bývá roh zakulacený čárou) a srovnání na vodorovnou / svislou
  for (const s of pr) {
    if (!s.line) continue;
    const L = s.b - s.a, cut = Math.min(L * 0.2, 6) | 0;
    let l = L - 2 * cut >= 4 ? lineFit(p, s.a + cut, s.b - cut) : s.line;
    if (l.err > 0.8) l = trimmed(p, s.a + cut, s.b - cut, l);
    const off = Math.min(Math.abs(l.d[0]), Math.abs(l.d[1]));
    if (off * L < 1.6 || off < 0.004 || (L < 14 && off < 0.45)) {
      const h = Math.abs(l.d[0]) > Math.abs(l.d[1]);
      l = { ...l, d: h ? [Math.sign(l.d[0]), 0] : [0, Math.sign(l.d[1])] };
    }
    s.line = l;
  }
  const m = pr.length;
  const pt = (i: number) => p[i % n];
  const nodes: Node[] = [];
  // sousední rovnoběžné úsečky bez průsečíku a volné konce oblouků drží bod kontury
  const isFillet = (k: number): { v: P; r: number } | null => {
    const s = pr[k], a = pr[(k + m - 1) % m], b = pr[(k + 1) % m];
    if (!a.line || !b.line || m < 3) return null;
    const short = s.b - s.a <= 9 && a.b - a.a > 9 && b.b - b.a > 9;   // malé zaoblení má jen pár bodů
    if (!s.arc && !short) return null;
    const v = meet(a.line, b.line);
    if (!v) return null;
    const turn = Math.atan2(cross(a.line.d, b.line.d), dot(a.line.d, b.line.d));
    if (Math.abs(turn) > 2.95 || Math.abs(turn) < 0.03) return null;
    // poloměr ze vzdálenosti rohu od středu oblouku: přesnější než krátký oblouk sám
    const half = Math.abs(turn) / 2;
    const A = pt(s.a), B = pt(s.b - 1), mid = pt((s.a + s.b) >> 1);
    const sweepSign = Math.sign(cross([mid[0] - A[0], mid[1] - A[1]], [B[0] - mid[0], B[1] - mid[1]]));
    const near = Math.min(...Array.from({ length: s.b - s.a }, (_, i) => hyp(pt(s.a + i)[0] - v[0], pt(s.a + i)[1] - v[1])));
    if (short) {
      if (near > 7) return null;
      const chord = hyp(B[0] - A[0], B[1] - A[1]);
      if (chord > 6 && near > chord * 0.42) return null;   // sražení, ne zaoblení
      const r = near / (1 / Math.cos(half) - 1);
      return { v, r: r < 1.9 ? 0 : r };
    }
    if (sweepSign !== Math.sign(turn) || !s.arc) return null;
    const r = near / (1 / Math.cos(half) - 1);
    // tečnost: naměřený oblouk se musí shodovat se zaoblením
    const t = r * Math.tan(half);
    const T1: P = [v[0] - a.line.d[0] * t, v[1] - a.line.d[1] * t];
    if (hyp(T1[0] - A[0], T1[1] - A[1]) > Math.max(5, r * 0.45)) return null;
    if (Math.abs(r - s.arc.r) > Math.max(3, r * 0.4)) return null;
    return { v, r: Math.abs(r - s.arc.r) < 1.5 && s.b - s.a > 30 ? s.arc.r : r };
  };
  const fil = pr.map((_, k) => isFillet(k));
  const ends: P[] = pr.map((s, k) => {
    // bod mezi k a k+1
    const q = pr[(k + 1) % m], raw = pt(q.a);
    if (s.line && q.line) {
      const v = meet(s.line, q.line);
      return v && hyp(v[0] - raw[0], v[1] - raw[1]) < 14 ? v : raw;
    }
    if (s.line && q.arc) return foot(s.line, joinPoint(s.line, q.arc, raw));
    if (s.arc && q.line) return foot(q.line, joinPoint(q.line, s.arc, raw));
    return raw;
  });
  for (let k = 0; k < m; k++) {
    if (fil[k]) { nodes.push({ p: fil[k]!.v, r: fil[k]!.r, bulge: 0 }); continue; }
    const from = ends[(k + m - 1) % m], to = ends[k];
    if (pr[k].line) {
      if (fil[(k + m - 1) % m]) continue; // začátek úsečky je zaoblený roh, už je zapsaný
      nodes.push({ p: from, r: 0, bulge: 0 });
      continue;
    }
    const mid = pt((pr[k].a + pr[k].b) >> 1);
    const { c: ctr, r } = pr[k].arc!;
    const ch = hyp(to[0] - from[0], to[1] - from[1]) || 1e-6;
    // výška oblouku nad tětivou z proložené kružnice
    const ml = hyp(mid[0] - ctr[0], mid[1] - ctr[1]) || 1;
    const M: P = [ctr[0] + ((mid[0] - ctr[0]) * r) / ml, ctr[1] + ((mid[1] - ctr[1]) * r) / ml];
    const side = cross([to[0] - from[0], to[1] - from[1]], [M[0] - from[0], M[1] - from[1]]) / ch;
    let bulge = (-2 * side) / ch;
    if (Math.abs(Math.abs(bulge) - 1) < 0.12) bulge = Math.sign(bulge);
    nodes.push({ p: from, r: 0, bulge });
  }
  const out = clean(nodes);
  if (out.length < 2 || (out.length === 2 && out.every((q) => !q.bulge)))
    return { kind: "free", nodes: simplify(p, 0.75).map((i) => ({ p: p[i], r: 0, bulge: 0 })) };
  return recognize(out);
}

/** Kolik bodů leží mimo úsečku (šipka nebo číslice, která se dotýká obrysu). */
function outliers(p: P[], a: number, b: number, l: Line): number {
  let k = 0;
  for (let i = a; i < b; i++) {
    const q = p[i % p.length];
    if (Math.abs((q[0] - l.m[0]) * l.d[1] - (q[1] - l.m[1]) * l.d[0]) > 1.1) k++;
  }
  return k;
}

/** Úsečka bez odlehlých bodů (šipka nebo číslice dotýkající se obrysu). */
function trimmed(p: P[], a: number, b: number, l: Line): Line {
  for (let k = 0; k < 3; k++) {
    const good: P[] = [];
    const lim = Math.max(0.5, l.rms * 1.5);
    for (let i = a; i < b; i++) {
      const q = p[i % p.length];
      if (Math.abs((q[0] - l.m[0]) * l.d[1] - (q[1] - l.m[1]) * l.d[0]) < lim) good.push(q);
    }
    if (good.length < 4) return l;
    const next = lineFit(good, 0, good.length);
    if (dot(next.d, l.d) < 0) next.d = [-next.d[0], -next.d[1]];
    l = next;
  }
  return l;
}

function joinPoint(l: Line, arc: { c: P; r: number }, raw: P): P {
  const f = foot(l, arc.c), d = hyp(f[0] - arc.c[0], f[1] - arc.c[1]);
  if (Math.abs(d - arc.r) < Math.max(1.2, arc.r * 0.04)) return hyp(f[0] - raw[0], f[1] - raw[1]) < Math.max(8, arc.r * 0.5) ? f : raw; // tečna
  if (d > arc.r) return raw;
  const t = Math.sqrt(arc.r * arc.r - d * d);
  const s: P[] = [[f[0] + l.d[0] * t, f[1] + l.d[1] * t], [f[0] - l.d[0] * t, f[1] - l.d[1] * t]];
  const e = s.map((q) => hyp(q[0] - raw[0], q[1] - raw[1]));
  const k = e[0] < e[1] ? 0 : 1;
  return e[k] < 8 ? s[k] : raw;
}

/** Vyhodí zdvojené vrcholy a vrcholy na rovné čáře. */
function clean(nodes: Node[]): Node[] {
  let out = nodes.filter((q, i) => {
    const b = nodes[(i + 1) % nodes.length];
    return hyp(q.p[0] - b.p[0], q.p[1] - b.p[1]) > 0.6;
  });
  out = out.filter((q, i) => {
    const a = out[(i + out.length - 1) % out.length], b = out[(i + 1) % out.length];
    if (q.r || q.bulge || a.bulge) return true;
    const u: P = [q.p[0] - a.p[0], q.p[1] - a.p[1]], v: P = [b.p[0] - q.p[0], b.p[1] - q.p[1]];
    return Math.abs(cross(u, v)) / (hyp(...u) + hyp(...v)) > 0.35 || dot(u, v) < 0;
  });
  return out;
}

/** Nejmenší otočená obálka malé kontury a porovnání s drážkou a obdélníkem (přesnější než skládat z pár bodů). */
function smallShape(p: P[]): Shape | null {
  const n = p.length;
  if (n > 400) return null;
  let best = { area: Infinity, a: 0, u0: 0, u1: 0, v0: 0, v1: 0 };
  for (let k = 0; k < 90; k++) {
    const a = (k * Math.PI) / 180, ca = Math.cos(a), sa = Math.sin(a);
    let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    for (const [x, y] of p) {
      const u = x * ca + y * sa, v = y * ca - x * sa;
      if (u < u0) u0 = u; if (u > u1) u1 = u; if (v < v0) v0 = v; if (v > v1) v1 = v;
    }
    const area = (u1 - u0) * (v1 - v0) * (k === 0 ? 0.985 : 1);
    if (area < best.area) best = { area, a, u0, u1, v0, v1 };
  }
  let { a } = best;
  let l = best.u1 - best.u0, w = best.v1 - best.v0;
  const cu = (best.u0 + best.u1) / 2, cv = (best.v0 + best.v1) / 2;
  const c: P = [cu * Math.cos(a) - cv * Math.sin(a), cu * Math.sin(a) + cv * Math.cos(a)];
  if (w > l) { [l, w] = [w, l]; a += Math.PI / 2; }
  const dev = (r: number) => {
    let e = 0;
    for (const [x, y] of p) {
      const u = Math.abs((x - c[0]) * Math.cos(a) + (y - c[1]) * Math.sin(a)), v = Math.abs((y - c[1]) * Math.cos(a) - (x - c[0]) * Math.sin(a));
      const du = u - (l / 2 - r), dv = v - (w / 2 - r);
      const d = du > 0 && dv > 0 ? hyp(du, dv) - r : Math.max(du, dv) - r;
      e = Math.max(e, Math.abs(d));
    }
    return e;
  };
  const slot = dev(w / 2);
  let rBest = 0, eBest = Infinity;
  for (let r = 0; r <= w / 2; r += 0.5) { const e = dev(r); if (e < eBest - 0.02) { eBest = e; rBest = r; } }
  if (l > w * 1.12 && slot < 1.0 && slot <= eBest + 0.3) return { kind: "slot", c, l, w, a };
  if (eBest < 1.0) return { kind: "rect", c, l, w, a, r: rBest < 3.2 ? 0 : rBest };
  return null;
}

/** Větší drážka nebo obdélník složený z úseček se pozná a dá se pak upravit dvěma rozměry. */
function recognize(nodes: Node[]): Shape {
  if (nodes.length !== 4) return { kind: "free", nodes };
  const P4 = nodes.map((q) => q.p);
  const e = P4.map((q, i): P => [P4[(i + 1) % 4][0] - q[0], P4[(i + 1) % 4][1] - q[1]]);
  const L = e.map((q) => hyp(...q));
  const right = e.every((q, i) => Math.abs(dot(q, e[(i + 1) % 4])) / (L[i] * L[(i + 1) % 4]) < 0.02);
  if (!right) return { kind: "free", nodes };
  const c: P = [(P4[0][0] + P4[1][0] + P4[2][0] + P4[3][0]) / 4, (P4[0][1] + P4[1][1] + P4[2][1] + P4[3][1]) / 4];
  const k = L[0] + L[2] >= L[1] + L[3] ? 0 : 1;
  const a = Math.atan2(e[k][1], e[k][0]);
  const [l, w] = [(L[k] + L[k + 2]) / 2, (L[1 - k] + L[3 - k]) / 2];
  const arcs = nodes.map((q) => Math.abs(q.bulge) === 1);
  const rs = nodes.map((q) => q.r);
  if (nodes.every((q) => q.bulge === 0) && Math.max(...rs) - Math.min(...rs) < 1.5 + Math.max(...rs) * 0.15)
    return { kind: "rect", c, l, w, a, r: (rs[0] + rs[1] + rs[2] + rs[3]) / 4 };
  if (rs.every((r) => r === 0)) {
    for (const j of [0, 1]) if (arcs[j] && arcs[j + 2] && !arcs[1 - j] && !arcs[3 - j]) {
      const wide = (L[j] + L[j + 2]) / 2, long = (L[1 - j] + L[3 - j]) / 2;
      const d = e[1 - j];
      return { kind: "slot", c, l: long + wide, w: wide, a: Math.atan2(d[1], d[0]) };
    }
  }
  return { kind: "free", nodes };
}
