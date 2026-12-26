/** Vlákno pro čtení obrázků: rozbalí TIF / JPG / PNG, najde díly a obkreslí vybraný. Nic se neposílá na server. */
import UTIF from "utif2";
import { PAD, binarize, boresOf, candidates, detect, lineOf, thick, trace } from "./trace";
import type { Bore } from "./circles";
import type { Candidate, Found, Traced } from "./trace";

export interface PartInfo { box: Candidate["box"]; holes: number[]; found: number; thumb: Blob }
export interface PageInfo { w: number; h: number; k: number; kMax: number; page: number; pages: number; dpi: number | null; zoom: number; parts: PartInfo[] }
export interface TraceInfo { traced: Traced | null }
export type Request =
  | { id: number; op: "open"; file: File; page: number }
  | { id: number; op: "line"; k: number }
  | { id: number; op: "trace"; part: number; holes: number[] }
  | { id: number; op: "hit"; part: number; x: number; y: number }
  | { id: number; op: "image"; part: number };

let w = 0, h = 0, hist: number[] = [];
let m: Uint8Array = new Uint8Array(0), img: Uint8Array = m;
let found: Found = { list: [], round: [], at: () => -1 };
let drilled = new Map<number, Bore[]>();   // závity a zahloubení podle čísla dílu, hledají se jen jednou
let info: Omit<PageInfo, "parts"> | null = null;

class Problem extends Error {}

async function decode(file: File, page: number): Promise<{ w: number; h: number; ink: Uint8Array; zoom: number; pages: number; dpi: number | null }> {
  const buf = await file.arrayBuffer();
  const head = new Uint8Array(buf, 0, Math.min(4, buf.byteLength));
  const tif = (head[0] === 0x49 && head[1] === 0x49) || (head[0] === 0x4d && head[1] === 0x4d);
  if (!tif) {
    let bmp: ImageBitmap;
    try { bmp = await createImageBitmap(file); } catch { throw new Problem("Obrázek se nepodařilo otevřít. Uložte ho jako PNG, JPG nebo TIF."); }
    if (bmp.width * bmp.height > 60e6) throw new Problem("Obrázek je příliš velký. Zmenšete ho pod 60 milionů bodů, nebo ho uložte jako černobílý TIF.");
    const c = new OffscreenCanvas(bmp.width, bmp.height).getContext("2d", { willReadFrequently: true })!;
    c.fillStyle = "#fff";
    c.fillRect(0, 0, bmp.width, bmp.height);
    c.drawImage(bmp, 0, 0);
    return { ...binarize(gray(c.getImageData(0, 0, bmp.width, bmp.height).data), bmp.width, bmp.height), pages: 1, dpi: null };
  }
  const all = UTIF.decode(buf).filter((p) => tag(p, "t256") > 0);
  const p = all[page];
  if (!p) throw new Problem("TIF se nepodařilo otevřít, soubor je zřejmě poškozený.");
  if (tag(p, "t256") * tag(p, "t257") > 200e6) throw new Problem("Výkres je příliš velký (přes 200 milionů bodů).");
  UTIF.decodeImage(buf, p);
  const [W, H] = [p.width, p.height];
  if (!W || !H || !p.data) throw new Problem("TIF se nepodařilo rozbalit. Uložte ho jako PNG nebo černobílý TIF.");
  const res = tag(p, "t282"), unit = tag(p, "t296") || 2;
  const dpi = res >= 100 && res <= 2400 ? (unit === 3 ? res * 2.54 : res) : null;
  const bits = tag(p, "t258") || 1;
  if (bits === 1 && (tag(p, "t277") || 1) === 1 && tag(p, "t262") < 2) {
    const ink = new Uint8Array(W * H), row = (W + 7) >> 3, zero = tag(p, "t262") === 0 ? 0 : 1;
    for (let y = 0; y < H; y++)
      for (let x = 0, i = y * W; x < W; x++, i++) ink[i] = ((p.data[y * row + (x >> 3)] >> (7 - (x & 7))) & 1) ^ zero;
    return { w: W, h: H, ink, zoom: 1, pages: all.length, dpi };
  }
  if (W * H > 60e6) throw new Problem("Barevný TIF je příliš velký. Uložte ho jako černobílý.");
  const r = binarize(gray(UTIF.toRGBA8(p)), W, H);
  return { ...r, pages: all.length, dpi: dpi && dpi * r.zoom };
}

function tag(p: Record<string, unknown>, t: string): number {
  const v = p[t] as unknown[] | undefined;
  const q = v?.[0];
  return Array.isArray(q) ? q[0] / (q[1] || 1) : typeof q === "number" ? q : NaN;
}

function gray(d: Uint8Array | Uint8ClampedArray): Uint8Array {
  const g = new Uint8Array(d.length >> 2);
  for (let i = 0, j = 0; i < g.length; i++, j += 4) g[i] = (d[j] * 77 + d[j + 1] * 150 + d[j + 2] * 29) >> 8;
  return g;
}

/** Výřez původního obrázku zmenšený na nejvýš `max` bodů, tenké čáry zůstanou vidět. */
async function crop(b: Candidate["box"], pad: number, max: number, src: Uint8Array): Promise<Blob> {
  const x0 = Math.max(0, b[0] - pad), y0 = Math.max(0, b[1] - pad), x1 = Math.min(w, b[2] + pad + 1), y1 = Math.min(h, b[3] + pad + 1);
  const q = Math.max(1, Math.max(x1 - x0, y1 - y0) / max);
  const cw = Math.max(1, Math.round((x1 - x0) / q)), ch = Math.max(1, Math.round((y1 - y0) / q));
  const c = new OffscreenCanvas(cw, ch), ctx = c.getContext("2d")!, im = ctx.createImageData(cw, ch);
  for (let y = 0; y < ch; y++)
    for (let x = 0; x < cw; x++) {
      const ax = x0 + Math.floor(x * q), bx = Math.max(ax + 1, Math.min(x1, x0 + Math.floor((x + 1) * q)));
      const ay = y0 + Math.floor(y * q), by = Math.max(ay + 1, Math.min(y1, y0 + Math.floor((y + 1) * q)));
      let s = 0;
      for (let v = ay; v < by; v++) for (let u = ax; u < bx; u++) if (src[v * w + u]) s++;
      const t = Math.sqrt(s / ((bx - ax) * (by - ay))), i = (y * cw + x) * 4;
      im.data[i] = im.data[i + 1] = im.data[i + 2] = 255 - 215 * t;
      im.data[i + 3] = 255;
    }
  ctx.putImageData(im, 0, 0);
  return c.convertToBlob({ type: "image/png" });
}

async function split(k: number): Promise<PageInfo> {
  img = thick(w, h, m, k);
  found = candidates(w, h, img, m, lineOf(hist, k));
  drilled = new Map();
  info = { ...info!, k };
  const parts = await Promise.all(found.list.map(async (c) => ({
    box: c.box,
    holes: c.regions.filter((r) => r.hole).map((r) => r.id),
    found: c.regions.filter((r) => r.hole).length,
    thumb: await crop(c.box, 4, 180, img),
  })));
  return { ...info, parts };
}

async function run(r: Request): Promise<unknown> {
  if (r.op === "open") {
    m = img = new Uint8Array(0);   // uvolnit předchozí výkres
    found = { list: [], round: [], at: () => -1 };
    const d = await decode(r.file, r.page);
    [w, h] = [d.w, d.h];
    const best = detect(d);
    ({ m, hist } = best);
    info = { w, h, k: best.k, kMax: 9, page: r.page, pages: d.pages, dpi: d.dpi, zoom: d.zoom };
    const res = await split(best.k);
    if (!res.parts.length)
      throw new Problem("V obrázku jsem nenašel žádný uzavřený obrys. Pomůže ostřejší sken: aspoň 300 dpi, černobíle, rovně položený.");
    return res;
  }
  if (r.op === "line") return split(r.k);
  const part = found.list[r.part];
  if (r.op === "trace") {
    if (!drilled.has(r.part)) drilled.set(r.part, boresOf(w, h, m, part, found.round));
    return { traced: trace(w, h, img, part, new Set(r.holes), drilled.get(r.part)) } satisfies TraceInfo;
  }
  if (r.op === "image") return crop(part.box, PAD, 4200, m);
  // plocha pod kliknutím; na čáře se vezme nejbližší
  const [x, y] = [Math.round(r.x), Math.round(r.y)];
  for (let d = 0; d < 14; d++)
    for (let a = -d; a <= d; a++)
      for (const [dx, dy] of [[a, -d], [a, d], [-d, a], [d, a]]) {
        const [u, v] = [x + dx, y + dy];
        if (u < 0 || v < 0 || u >= w || v >= h) continue;
        const id = found.at(u, v);
        const hit = part.regions.find((q) => q.ids.includes(id));
        if (hit) return hit.id;
      }
  return null;
}

self.onmessage = async (e: MessageEvent<Request>) => {
  try {
    self.postMessage({ id: e.data.id, ok: await run(e.data) });
  } catch (err) {
    const text = err instanceof Problem ? err.message
      : err instanceof RangeError ? "Na tak velký výkres nemá zařízení dost paměti. Zkuste to na počítači."
      : "Obrázek se nepodařilo přečíst.";
    self.postMessage({ id: e.data.id, error: text });
  }
};
