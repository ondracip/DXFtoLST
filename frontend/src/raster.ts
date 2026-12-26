/**
 * Díl přečtený z obrázku (trace.ts, body obrázku) -> kontury v mm a ruční opravy.
 * Čistá matematika bez Reactu. Počátek je levý dolní roh dílu, Y míří nahoru.
 */
import { addNote, allowance, exactBounds, fromLoops, growLoop, mirrorLoop, noteText } from "./dxfgen.ts";
import type { Drawing, Finish, Loop, P } from "./dxfgen.ts";
import type { Node, Shape, Traced } from "./trace";

export type HoleKind = Shape["kind"];

/** Hodnoty tak, jak jsou napsané v polích; prázdné = naměřeno. */
export interface HoleEdit { x?: string; y?: string; d?: string; l?: string; w?: string; removed?: boolean }

export interface Hole {
  key: string;
  shape: Shape;              // v mm
  x: number; y: number;      // střed
  l: number; w: number;      // rozměry (kružnice: průměr)
  removed: boolean;
}

export type OutlineEdit =
  | { t: "edge"; i: number; v: number }     // vodorovná / svislá hrana posunutá na danou polohu
  | { t: "radius"; i: number; v: number }
  | { t: "drop"; i: number };               // vrchol navíc

export interface Added { id: number; x: string; y: string; d: string }

export interface Part {
  outer: Shape;
  outerLoop: Loop;
  holes: Hole[];
  k: number;                 // mm na bod obrázku
  at: (p: P) => P;           // bod obrázku -> mm
  drawing: Drawing;
}

export const num = (s: string) => parseFloat(s.trim().replace(",", "."));

const len = Math.hypot;

/** Vrcholy se zaoblením a oblouky -> úsečky a oblouky. */
export function nodesToLoop(nodes: Node[]): Loop {
  const n = nodes.length;
  const out: Loop = [];
  // zaoblení se nesmí překrýt se sousedním
  const cut = nodes.map((q, i) => {
    const a = nodes[(i + n - 1) % n], b = nodes[(i + 1) % n];
    if (!(q.r > 0) || q.bulge || a.bulge) return null;
    const u: P = [q.p[0] - a.p[0], q.p[1] - a.p[1]], v: P = [b.p[0] - q.p[0], b.p[1] - q.p[1]];
    const lu = len(...u), lv = len(...v);
    if (lu < 1e-6 || lv < 1e-6) return null;
    const turn = Math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]);
    const tan = Math.tan(Math.abs(turn) / 2);
    if (tan < 1e-4) return null;
    const room = Math.min(lu / (a.r ? 2 : 1), lv / (b.r ? 2 : 1));
    const t = Math.min(q.r * tan, room * 0.999), r = t / tan;
    const A: P = [q.p[0] - (u[0] / lu) * t, q.p[1] - (u[1] / lu) * t], B: P = [q.p[0] + (v[0] / lv) * t, q.p[1] + (v[1] / lv) * t];
    const s = Math.sign(turn);
    const c: P = [A[0] - (u[1] / lu) * r * s, A[1] + (u[0] / lu) * r * s];
    return { A, B, arc: { t: "arc" as const, c, r, a0: Math.atan2(A[1] - c[1], A[0] - c[0]), sweep: turn } };
  });
  for (let i = 0; i < n; i++) {
    const q = nodes[i], j = (i + 1) % n;
    const c = cut[i];
    if (c) out.push(c.arc);
    const from = c ? c.B : q.p, to = cut[j] ? cut[j]!.A : nodes[j].p;
    const d = len(to[0] - from[0], to[1] - from[1]);
    if (d < 1e-6) continue;
    if (!q.bulge) { out.push({ t: "line", a: from, b: to }); continue; }
    const sweep = 4 * Math.atan(q.bulge);
    const r = d / 2 / Math.sin(sweep / 2), h = r * Math.cos(sweep / 2);
    const ctr: P = [(from[0] + to[0]) / 2 - ((to[1] - from[1]) / d) * h, (from[1] + to[1]) / 2 + ((to[0] - from[0]) / d) * h];
    out.push({ t: "arc", c: ctr, r: Math.abs(r), a0: Math.atan2(from[1] - ctr[1], from[0] - ctr[0]), sweep });
  }
  return out;
}

const rectNodes = (s: Extract<Shape, { kind: "rect" }>): Node[] => {
  const [ca, sa] = [Math.cos(s.a), Math.sin(s.a)];
  return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([i, j]) => {
    const u = (i * s.l) / 2, v = (j * s.w) / 2;
    return { p: [s.c[0] + u * ca - v * sa, s.c[1] + u * sa + v * ca] as P, r: s.r, bulge: 0 };
  });
};

export function shapeLoop(s: Shape): Loop {
  if (s.kind === "circle") return [{ t: "circle", c: s.c, r: s.d / 2 }];
  if (s.kind === "free") return nodesToLoop(s.nodes);
  if (s.kind === "rect") return nodesToLoop(rectNodes(s));
  const nodes = rectNodes({ ...s, kind: "rect", l: Math.max(1e-3, s.l - s.w), r: 0 });
  nodes[1].bulge = 1;
  nodes[3].bulge = 1;
  return nodesToLoop(nodes);
}

function convert(s: Shape, at: (p: P) => P, k: number): Shape {
  // osa Y se otáčí, tedy i smysl oblouků a natočení
  if (s.kind === "circle") return { ...s, c: at(s.c), d: s.d * k };
  if (s.kind === "slot") return { ...s, c: at(s.c), l: s.l * k, w: s.w * k, a: -s.a };
  if (s.kind === "rect") return { ...s, c: at(s.c), l: s.l * k, w: s.w * k, r: s.r * k, a: -s.a };
  return { kind: "free", nodes: s.nodes.map((q) => ({ p: at(q.p), r: q.r * k, bulge: -q.bulge })) };
}

/** Hrana i obrysu, pokud je vodorovná nebo svislá: osa (0 = X, 1 = Y) a poloha. */
export function edgeAxis(nodes: Node[], i: number): { axis: 0 | 1; v: number } | null {
  const a = nodes[i], b = nodes[(i + 1) % nodes.length];
  if (!a || !b || a.bulge) return null;
  const dx = Math.abs(a.p[0] - b.p[0]), dy = Math.abs(a.p[1] - b.p[1]);
  if (dx < 0.02 && dy > dx) return { axis: 0, v: (a.p[0] + b.p[0]) / 2 };
  if (dy < 0.02 && dx > dy) return { axis: 1, v: (a.p[1] + b.p[1]) / 2 };
  return null;
}

function editOutline(s: Shape, edits: OutlineEdit[]): Shape {
  if (s.kind === "circle" || !edits.length) return s;
  let nodes = (s.kind === "free" ? s.nodes : s.kind === "rect" ? rectNodes(s) : null)?.map((q) => ({ ...q, p: [...q.p] as P }));
  if (!nodes) return s;
  for (const e of edits) {
    if (!nodes[e.i]) continue;
    if (e.t === "drop") {
      if (nodes.length > 3) nodes = nodes.filter((_, i) => i !== e.i);
    } else if (e.t === "radius") nodes[e.i].r = Math.max(0, e.v);
    else {
      const ax = edgeAxis(nodes, e.i);
      if (!ax) continue;
      nodes[e.i].p[ax.axis] = e.v;
      nodes[(e.i + 1) % nodes.length].p[ax.axis] = e.v;
    }
  }
  return { kind: "free", nodes };
}

/** Obrys jako vrcholy (kvůli úpravám); kruh a drážka vrcholy nemají. */
export const outlineNodes = (s: Shape): Node[] | null => (s.kind === "free" ? s.nodes : s.kind === "rect" ? rectNodes(s) : null);

export const holeKey = (s: Shape) => {
  const c = s.kind === "free" ? s.nodes[0].p : s.c;
  return `${s.kind}:${c.map((v) => v.toFixed(1)).join(":")}`;
};

/** Šířka dílu v bodech obrázku. */
export const pixelWidth = (t: Traced) => exactBounds(shapeLoop(t.outer)).w;

export function assemble(t: Traced, width: number, edits: Record<string, HoleEdit>, outline: OutlineEdit[], added: Added[], name: string): Part {
  const b = exactBounds(shapeLoop(t.outer));
  const k = width / b.w;
  const at = (p: P): P => [(p[0] - b.x) * k, (b.y + b.h - p[1]) * k];
  const outer = editOutline(convert(t.outer, at, k), outline);
  const val = (s: string | undefined, d: number, min = -Infinity) => { const v = s === undefined ? NaN : num(s); return v > min ? v : d; };
  const holes: Hole[] = t.holes.map((s) => {
    const key = holeKey(s), e = edits[key] ?? {};
    let q = convert(s, at, k);
    if (q.kind === "circle") q = { ...q, c: [val(e.x, q.c[0]), val(e.y, q.c[1])], d: val(e.d, q.d, 0) };
    else if (q.kind !== "free") {
      q = { ...q, c: [val(e.x, q.c[0]), val(e.y, q.c[1])], l: val(e.l, q.l, 0), w: val(e.w, q.w, 0) };
      if (q.kind === "slot" && q.l < q.w) q = { ...q, l: q.w, w: q.l, a: q.a + Math.PI / 2 };
    } else if (e.x !== undefined || e.y !== undefined) {
      const o = exactBounds(nodesToLoop(q.nodes));
      const [dx, dy] = [val(e.x, o.x + o.w / 2) - o.x - o.w / 2, val(e.y, o.y + o.h / 2) - o.y - o.h / 2];
      q = { kind: "free", nodes: q.nodes.map((n) => ({ ...n, p: [n.p[0] + dx, n.p[1] + dy] as P })) };
    }
    return hole(key, q, e.removed ?? s.note === "thread");   // závit se nevypaluje, vyvrtá se až potom
  });
  for (const a of added) {
    const [x, y, d] = [num(a.x), num(a.y), num(a.d)];
    if (Number.isFinite(x) && Number.isFinite(y) && d > 0) holes.push(hole(`+${a.id}`, { kind: "circle", c: [x, y], d }, false));
  }
  const outerLoop = shapeLoop(outer);
  return { outer, outerLoop, holes, k, at, drawing: fromLoops(outerLoop, holes.filter((h) => !h.removed).map((h) => shapeLoop(h.shape)), 1, name) };
}

function hole(key: string, shape: Shape, removed: boolean): Hole {
  if (shape.kind === "circle") return { key, shape, x: shape.c[0], y: shape.c[1], l: shape.d, w: shape.d, removed };
  if (shape.kind !== "free") return { key, shape, x: shape.c[0], y: shape.c[1], l: shape.l, w: shape.w, removed };
  const o = exactBounds(nodesToLoop(shape.nodes));
  return { key, shape, x: o.x + o.w / 2, y: o.y + o.h / 2, l: o.w, w: o.h, removed };
}

/** Hotový výkres do DXF: zrcadlení, přídavek na obrys a gravírovaný popis. */
export function finished(p: Part, f: Finish, name: string): Drawing {
  const box = exactBounds(p.outerLoop), extra = allowance(f);
  const turn = (l: Loop) => (f.mirror ? mirrorLoop(l, box.x + box.w / 2) : l);
  const d = fromLoops(growLoop(turn(p.outerLoop), extra.d), p.holes.filter((h) => !h.removed).map((h) => turn(shapeLoop(h.shape))), 1, p.drawing.name);
  if (extra.error) d.errors.push(extra.error);
  return addNote(d, noteText(f, name || p.drawing.name), f.noteHeight);
}

/** Skupiny stejných otvorů (stejný druh a rozměry), největší počet první. */
export function groups(holes: Hole[], k: number): Hole[][] {
  const out: Hole[][] = [];
  for (const h of holes) {
    if (h.removed && h.shape.note !== "thread") continue;   // vynechané závity zůstanou v seznamu, aby šly vrátit
    const g = out.find(([q]) => q.shape.kind === h.shape.kind && q.shape.note === h.shape.note && q.removed === h.removed && Math.abs(q.l - h.l) < 0.5 * k && Math.abs(q.w - h.w) < 0.5 * k);
    if (g) g.push(h); else out.push([h]);
  }
  return out.sort((a, b) => b.length - a.length);
}

/** Úseky obrysu kratší než `min` mm: často zbytek kóty nalepený na čáře. */
export const shortEdges = (nodes: Node[] | null, min: number): number[] =>
  (nodes ?? []).flatMap((q, i) => {
    const b = nodes![(i + 1) % nodes!.length];
    return len(b.p[0] - q.p[0], b.p[1] - q.p[1]) < min ? [i] : [];
  });

