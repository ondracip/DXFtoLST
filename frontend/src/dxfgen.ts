/**
 * Generátor DXF: základní tvary + otvory -> kontury (úsečky, oblouky, kružnice) -> soubor DXF R12.
 * Čistá matematika bez Reactu a bez importů, aby šla testovat samostatně (backend/tests/test_generator.py).
 * Všechny rozměry jsou v mm, osa Y míří nahoru.
 */

export type P = [number, number];

export type GSeg =
  | { t: "line"; a: P; b: P }
  | { t: "arc"; c: P; r: number; a0: number; sweep: number } // úhly v radiánech, sweep > 0 = proti směru hodin
  | { t: "circle"; c: P; r: number };

export type Loop = GSeg[];

export type ShapeKind = "rect" | "circle" | "l" | "u" | "tri" | "trap" | "oval" | "ngon";
export type FeatureKind = "hole" | "corners" | "pattern" | "grid" | "slot" | "window";

export interface FieldDef {
  key: string;
  label: string;
  unit: string;
  def: string;
  min?: number;        // nejmenší povolená hodnota (včetně)
  positive?: boolean;  // musí být > 0
  int?: boolean;
  optional?: boolean;  // prázdné pole = automaticky / 0
}

export interface Feature {
  id: number;
  kind: FeatureKind;
  v: Record<string, string>;
}

/** Rozpracovaný výkres jednoho tvaru (hodnoty tak, jak jsou napsané v polích). */
export interface Draft {
  p: Record<string, string>;
  features: Feature[];
}

const mm = (key: string, label: string, def: string, o: Partial<FieldDef> = {}): FieldDef => ({
  key, label, def, unit: "mm", positive: true, ...o,
});
const zero = { positive: false, min: 0 };
const any = { positive: false };

export const SHAPES: Record<ShapeKind, { label: string; origin: string; fields: FieldDef[] }> = {
  rect: {
    label: "Obdélník", origin: "od levého dolního rohu",
    fields: [mm("w", "Šířka", "300"), mm("h", "Výška", "200"), mm("r", "Zaoblení rohů R", "0", zero), mm("c", "Sražení rohů", "0", zero)],
  },
  circle: {
    label: "Kruh / příruba", origin: "od středu",
    fields: [mm("d", "Vnější průměr Ø", "200"), mm("di", "Vnitřní průměr Ø", "80", zero)],
  },
  l: {
    label: "Tvar L", origin: "od levého dolního rohu",
    fields: [mm("w", "Šířka", "200"), mm("h", "Výška", "200"), mm("tv", "Šířka svislého ramene", "60"),
             mm("th", "Výška spodního ramene", "60"), mm("r", "Vnější rohy R", "0", zero), mm("ri", "Vnitřní roh R", "0", zero)],
  },
  u: {
    label: "Tvar U", origin: "od levého dolního rohu",
    fields: [mm("w", "Šířka", "200"), mm("h", "Výška", "150"), mm("tv", "Šířka ramen", "40"),
             mm("th", "Výška dna", "40"), mm("r", "Vnější rohy R", "0", zero), mm("ri", "Vnitřní rohy R", "0", zero)],
  },
  tri: {
    label: "Trojúhelník / výztuha", origin: "od pravého úhlu",
    fields: [mm("w", "Spodní odvěsna", "150"), mm("h", "Svislá odvěsna", "150"),
             mm("c", "Sražení pravého úhlu", "15", zero), mm("n", "Useknutí špiček", "10", zero)],
  },
  trap: {
    label: "Lichoběžník", origin: "od levého konce spodní hrany",
    fields: [mm("w", "Spodní hrana", "300"), mm("w2", "Horní hrana", "200"), mm("h", "Výška", "150"),
             mm("o", "Posun horní hrany", "", { ...any, optional: true }), mm("r", "Zaoblení rohů R", "0", zero)],
  },
  oval: {
    label: "Ovál", origin: "od levého dolního rohu",
    fields: [mm("w", "Celková délka", "200"), mm("h", "Šířka", "60")],
  },
  ngon: {
    label: "N-úhelník", origin: "od středu",
    fields: [{ key: "n", label: "Počet stran", unit: "", def: "6", min: 3, int: true },
             mm("s", "Rozměr přes plochy", "100"), mm("r", "Zaoblení rohů R", "0", zero)],
  },
};

const xy = [mm("x", "X středu", "0", any), mm("y", "Y středu", "0", any)];
const angle: FieldDef = { key: "a", label: "Natočení", unit: "°", def: "0" };

export const FEATURES: Record<FeatureKind, { label: string; fields: FieldDef[] }> = {
  hole: { label: "Díra", fields: [...xy, mm("d", "Průměr Ø", "20")] },
  corners: {
    label: "Díry v rozích",
    fields: [mm("ox", "Od svislé hrany", "25"), mm("oy", "Od vodorovné hrany", "25"), mm("d", "Průměr Ø", "14")],
  },
  pattern: {
    label: "Díry na kružnici",
    fields: [...xy, mm("D", "Roztečná kružnice Ø", "150"), { key: "n", label: "Počet děr", unit: "ks", def: "8", min: 1, int: true },
             mm("d", "Průměr díry Ø", "14"), { ...angle, label: "První díra pod úhlem" }],
  },
  grid: {
    label: "Řada / mřížka děr",
    fields: [mm("x", "X první díry", "0", any), mm("y", "Y první díry", "0", any),
             { key: "nx", label: "Počet vodorovně", unit: "ks", def: "3", min: 1, int: true },
             { key: "ny", label: "Počet svisle", unit: "ks", def: "2", min: 1, int: true },
             mm("dx", "Rozteč vodorovně", "40"), mm("dy", "Rozteč svisle", "40"), mm("d", "Průměr Ø", "14")],
  },
  slot: { label: "Drážka", fields: [...xy, mm("l", "Celková délka", "60"), mm("w", "Šířka", "18"), angle] },
  window: {
    label: "Obdélníkový otvor",
    fields: [...xy, mm("w", "Šířka", "60"), mm("h", "Výška", "40"), mm("r", "Zaoblení rohů R", "0", zero), angle],
  },
};

const MAX_SIZE = 10000;
const MAX_LOOPS = 500;
const MIN_WEB = 2;        // pod touto šířkou materiálu mezi otvory jen upozornění [mm]
const TOUCH = 0.05;       // blíž než tohle = otvory se prolínají
const TAU = 2 * Math.PI;

const defaults = (fields: FieldDef[]) => Object.fromEntries(fields.map((f) => [f.key, f.def]));

let nextId = 1;
export function newFeature(kind: FeatureKind, over: Record<string, string> = {}): Feature {
  return { id: nextId++, kind, v: { ...defaults(FEATURES[kind].fields), ...over } };
}

/** Výchozí výkresy; každý tvar má vlastní rozměry i otvory, přepnutí tvaru nic nepřepíše. */
export function initialDrafts(): Record<ShapeKind, Draft> {
  const d = Object.fromEntries(
    (Object.keys(SHAPES) as ShapeKind[]).map((k) => [k, { p: defaults(SHAPES[k].fields), features: [] as Feature[] }]),
  ) as unknown as Record<ShapeKind, Draft>;
  d.rect.features = [newFeature("corners")];
  d.circle.features = [newFeature("pattern")];
  return d;
}

// --- geometrie ---------------------------------------------------------------------------------------------------

const sub = (a: P, b: P): P => [a[0] - b[0], a[1] - b[1]];
const len = (a: P): number => Math.hypot(a[0], a[1]);
const along = (p: P, d: P, k: number): P => [p[0] + d[0] * k, p[1] + d[1] * k];

class GenError extends Error {}

interface Corner { r?: number; c?: number }

/** Mnohoúhelník (body proti směru hodin) se zaoblenými (r) nebo sraženými (c) rohy. */
function polygon(pts: P[], corners: Corner[]): Loop {
  const n = pts.length;
  const cut = pts.map((p, i) => {
    const a = sub(pts[(i + n - 1) % n], p);
    const b = sub(pts[(i + 1) % n], p);
    const u: P = [a[0] / len(a), a[1] / len(a)];
    const v: P = [b[0] / len(b), b[1] / len(b)];
    const { r = 0, c = 0 } = corners[i] ?? {};
    const half = Math.acos(Math.max(-1, Math.min(1, u[0] * v[0] + u[1] * v[1]))) / 2;
    const t = c > 0 ? c : r > 0 ? r / Math.tan(half) : 0;
    const convex = v[0] * u[1] - v[1] * u[0] > 0;
    const w = len([u[0] + v[0], u[1] + v[1]]);
    const center: P = r > 0 && !(c > 0) ? along(p, [(u[0] + v[0]) / w, (u[1] + v[1]) / w], r / Math.sin(half)) : p;
    return { p1: along(p, u, t), p2: along(p, v, t), t, r: c > 0 ? 0 : r, convex, center, sweep: Math.PI - 2 * half };
  });
  const out: Loop = [];
  for (let i = 0; i < n; i++) {
    const k = cut[i];
    const m = cut[(i + 1) % n];
    if (k.t + m.t > len(sub(pts[(i + 1) % n], pts[i])) + 1e-6)
      throw new GenError("Zaoblení nebo sražení rohů je na tyto rozměry moc velké.");
    if (k.r > 0) {
      const s = sub(k.p1, k.center);
      out.push({ t: "arc", c: k.center, r: k.r, a0: Math.atan2(s[1], s[0]), sweep: k.convex ? k.sweep : -k.sweep });
    } else if (k.t > 0) {
      out.push({ t: "line", a: k.p1, b: k.p2 });
    }
    if (len(sub(m.p1, k.p2)) > 1e-6) out.push({ t: "line", a: k.p2, b: m.p1 });
  }
  return out;
}

const circle = (c: P, d: number): Loop => [{ t: "circle", c, r: d / 2 }];

/** Obdélník (w × h) se středem c, zaoblením r a natočením a [°]; r = h/2 dá drážku. */
function box(c: P, w: number, h: number, r: number, a: number): Loop {
  const co = Math.cos((a * Math.PI) / 180);
  const si = Math.sin((a * Math.PI) / 180);
  const pts = ([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]] as P[]).map(
    ([x, y]): P => [c[0] + x * co - y * si, c[1] + x * si + y * co],
  );
  return polygon(pts, pts.map(() => ({ r })));
}

function slot(c: P, l: number, w: number, a: number): Loop {
  if (l < w - 1e-9) throw new GenError("Celková délka musí být alespoň taková jako šířka.");
  return l - w < 1e-6 ? circle(c, w) : box(c, l, w, w / 2, a);
}

/** Lomená čára po kontuře (oblouky s odchylkou do 0,01 mm) – pro náhled polohy, plochu a kontrolu odstupů. */
export function outline(loop: Loop): P[] {
  const pts: P[] = [];
  for (const s of loop) {
    if (s.t === "line") {
      pts.push(s.a);
      continue;
    }
    const a0 = s.t === "arc" ? s.a0 : 0;
    const sweep = s.t === "arc" ? s.sweep : TAU;
    const step = 2 * Math.acos(Math.max(0.5, 1 - 0.01 / s.r));
    const n = Math.max(4, Math.ceil(Math.abs(sweep) / step));
    for (let i = 0; i < n; i++) {
      const a = a0 + (sweep * i) / n;
      pts.push([s.c[0] + s.r * Math.cos(a), s.c[1] + s.r * Math.sin(a)]);
    }
  }
  return pts;
}

export interface Box { x: number; y: number; w: number; h: number }

function bounds(pts: P[]): Box {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of pts) {
    x0 = Math.min(x0, x); x1 = Math.max(x1, x);
    y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
}

/** Přesný ohraničující rámeček (krajní body oblouků, ne jen lomená čára). */
export function exactBounds(loop: Loop): Box {
  const pts = outline(loop);
  for (const s of loop) {
    if (s.t === "line") { pts.push(s.b); continue; }
    for (let q = 0; q < 4; q++) {
      const a = (q * Math.PI) / 2;
      if (s.t === "arc") {
        const d = s.sweep > 0 ? a - s.a0 : s.a0 - a;
        if (((d % TAU) + TAU) % TAU > Math.abs(s.sweep)) continue;
      }
      pts.push([s.c[0] + s.r * Math.cos(a), s.c[1] + s.r * Math.sin(a)]);
    }
  }
  return bounds(pts);
}

function inside(p: P, poly: P[]): boolean {
  let hit = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    if (yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) hit = !hit;
  }
  return hit;
}

function pointSeg(p: P, a: P, b: P): number {
  const d = sub(b, a);
  const l2 = d[0] * d[0] + d[1] * d[1];
  const t = l2 ? Math.max(0, Math.min(1, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / l2)) : 0;
  return len(sub(p, along(a, d, t)));
}

function crosses(a: P, b: P, c: P, d: P): boolean {
  const o = (p: P, q: P, r: P) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]);
  return o(a, b, c) * o(a, b, d) < 0 && o(c, d, a) * o(c, d, b) < 0;
}

interface Item { loop: Loop; pts: P[]; box: Box; feature: number }

/** Nejmenší vzdálenost dvou kontur (0 = protínají se); u kružnic přesně. */
function distance(a: Item, b: Item): number {
  const ca = a.loop[0].t === "circle" ? a.loop[0] : null;
  const cb = b.loop[0].t === "circle" ? b.loop[0] : null;
  if (ca && cb) {
    const d = len(sub(ca.c, cb.c));
    return Math.max(0, d - ca.r - cb.r, Math.abs(ca.r - cb.r) - d);
  }
  if (ca || cb) {
    const c = (ca ?? cb)!;
    const poly = ca ? b.pts : a.pts;
    let near = Infinity;
    let far = 0;
    for (let i = 0; i < poly.length; i++) {
      near = Math.min(near, pointSeg(c.c, poly[i], poly[(i + 1) % poly.length]));
      far = Math.max(far, len(sub(c.c, poly[i])));
    }
    return Math.max(0, near - c.r, c.r - far);
  }
  let best = Infinity;
  for (let i = 0; i < a.pts.length; i++) {
    const a1 = a.pts[i];
    const a2 = a.pts[(i + 1) % a.pts.length];
    for (let j = 0; j < b.pts.length; j++) {
      const b1 = b.pts[j];
      const b2 = b.pts[(j + 1) % b.pts.length];
      if (crosses(a1, a2, b1, b2)) return 0;
      best = Math.min(best, pointSeg(a1, b1, b2), pointSeg(b1, a1, a2));
    }
  }
  return best;
}

// --- sestavení výkresu ---------------------------------------------------------------------------------------------

function parse(fields: FieldDef[], v: Record<string, string>): Record<string, number> {
  const out: Record<string, number> = {};
  for (const f of fields) {
    const raw = (v[f.key] ?? "").trim().replace(",", ".");
    if (raw === "") {
      if (f.optional) { out[f.key] = NaN; continue; }
      if (f.min === 0) { out[f.key] = 0; continue; }
      throw new GenError(`Doplňte pole „${f.label}“.`);
    }
    if (!/^[+-]?(\d+\.?\d*|\.\d+)$/.test(raw)) throw new GenError(`„${f.label}“ není číslo.`);
    const n = Number(raw);
    if (f.int && !Number.isInteger(n)) throw new GenError(`„${f.label}“ musí být celé číslo.`);
    if (f.positive && !(n > 0)) throw new GenError(`„${f.label}“ musí být větší než 0.`);
    if (f.min !== undefined && n < f.min) throw new GenError(`„${f.label}“ musí být alespoň ${f.min}.`);
    if (Math.abs(n) > MAX_SIZE) throw new GenError(`„${f.label}“ může být nejvýše ${MAX_SIZE}.`);
    out[f.key] = n;
  }
  return out;
}

function shapeLoops(kind: ShapeKind, v: Record<string, number>): Loop[] {
  switch (kind) {
    case "rect":
      if (v.r > 0 && v.c > 0) throw new GenError("Zadejte buď zaoblení, nebo sražení rohů, ne obojí.");
      return [polygon([[0, 0], [v.w, 0], [v.w, v.h], [0, v.h]], Array(4).fill({ r: v.r, c: v.c }))];
    case "circle":
      if (v.di >= v.d) throw new GenError("Vnitřní průměr musí být menší než vnější.");
      return v.di > 0 ? [circle([0, 0], v.d), circle([0, 0], v.di)] : [circle([0, 0], v.d)];
    case "l": {
      if (v.tv >= v.w || v.th >= v.h) throw new GenError("Ramena musí být užší než celkový rozměr.");
      const o = { r: v.r };
      return [polygon([[0, 0], [v.w, 0], [v.w, v.th], [v.tv, v.th], [v.tv, v.h], [0, v.h]], [o, o, o, { r: v.ri }, o, o])];
    }
    case "u": {
      if (2 * v.tv >= v.w || v.th >= v.h) throw new GenError("Ramena a dno musí být užší než celkový rozměr.");
      const o = { r: v.r };
      const i = { r: v.ri };
      return [polygon(
        [[0, 0], [v.w, 0], [v.w, v.h], [v.w - v.tv, v.h], [v.w - v.tv, v.th], [v.tv, v.th], [v.tv, v.h], [0, v.h]],
        [o, o, o, o, i, i, o, o],
      )];
    }
    case "tri": {
      if (v.n >= v.w || v.n >= v.h) throw new GenError("Useknutí špiček je na tyto rozměry moc velké.");
      const pts: P[] = v.n > 0 ? [[0, 0], [v.w, 0], [v.w, v.n], [v.n, v.h], [0, v.h]] : [[0, 0], [v.w, 0], [0, v.h]];
      return [polygon(pts, [{ c: v.c }])];
    }
    case "trap": {
      const o = Number.isNaN(v.o) ? (v.w - v.w2) / 2 : v.o;
      return [polygon([[0, 0], [v.w, 0], [o + v.w2, v.h], [o, v.h]], Array(4).fill({ r: v.r }))];
    }
    case "oval":
      if (v.w < v.h) throw new GenError("Celková délka musí být alespoň taková jako šířka.");
      return [slot([v.w / 2, v.h / 2], v.w, v.h, 0)];
    case "ngon": {
      if (v.n > 60) throw new GenError("Mnohoúhelník může mít nejvýše 60 stran.");
      const R = v.s / 2 / Math.cos(Math.PI / v.n);
      const pts = Array.from({ length: v.n }, (_, i): P => {
        const a = -Math.PI / 2 - Math.PI / v.n + ((i + 1) * TAU) / v.n;  // spodní hrana vodorovně
        return [R * Math.cos(a), R * Math.sin(a)];
      });
      return [polygon(pts, pts.map(() => ({ r: v.r })))];
    }
  }
}

function featureLoops(kind: FeatureKind, v: Record<string, number>, part: Box): Loop[] {
  const c: P = [v.x, v.y];
  switch (kind) {
    case "hole":
      return [circle(c, v.d)];
    case "corners": {
      const xs = [part.x + v.ox, part.x + part.w - v.ox];
      const ys = [part.y + v.oy, part.y + part.h - v.oy];
      return ys.flatMap((y) => xs.map((x) => circle([x, y], v.d)));
    }
    case "pattern":
      if (v.n > MAX_LOOPS) throw new GenError(`Nejvýše ${MAX_LOOPS} děr.`);
      return Array.from({ length: v.n }, (_, i) => {
        const a = (v.a * Math.PI) / 180 + (i * TAU) / v.n;
        return circle([v.x + (v.D / 2) * Math.cos(a), v.y + (v.D / 2) * Math.sin(a)], v.d);
      });
    case "grid":
      if (v.nx * v.ny > MAX_LOOPS) throw new GenError(`Nejvýše ${MAX_LOOPS} děr.`);
      return Array.from({ length: v.nx * v.ny }, (_, i) =>
        circle([v.x + (i % v.nx) * v.dx, v.y + Math.floor(i / v.nx) * v.dy], v.d));
    case "slot":
      return [slot(c, v.l, v.w, v.a)];
    case "window":
      return [box(c, v.w, v.h, v.r, v.a)];
  }
}

export interface Drawing {
  outer: Loop | null;
  inner: { loop: Loop; feature: number }[];   // feature = index otvoru v seznamu; -1 = součást základního tvaru
  box: Box | null;
  errors: string[];                           // s chybou nejde DXF stáhnout
  warnings: string[];
  bad: number[];                              // otvory (indexy), kterých se týká chyba
  cut: number;                                // délka řezu [mm]
  area: number;                               // čistá plocha [mm²]
  name: string;                               // automatický název výkresu
  marks?: Loop[];                             // gravírované čáry (vrstva YELLOW), nemusí být uzavřené
  texts?: Label[];                            // gravírované popisy
}

/** Řádek popisu, který se gravíruje; x, y = levý dolní roh písma. */
export interface Label { s: string; x: number; y: number; h: number }

const segLen = (s: GSeg): number => (s.t === "line" ? len(sub(s.b, s.a)) : s.t === "circle" ? TAU * s.r : s.r * Math.abs(s.sweep));

function polyArea(p: P[]): number {
  let a = 0;
  for (let i = 0; i < p.length; i++) {
    const q = p[(i + 1) % p.length];
    a += p[i][0] * q[1] - q[0] * p[i][1];
  }
  return Math.abs(a / 2);
}

const fmt = (n: number): string => String(Math.round(n * 100) / 100).replace(".", ",");

const NAMES: Record<ShapeKind, string> = {
  rect: "OBDELNIK", circle: "KRUH", l: "L", u: "U", tri: "VYZTUHA", trap: "LICHO", oval: "OVAL", ngon: "NUHELNIK",
};

function autoName(kind: ShapeKind, v: Record<string, number>): string {
  const s = (n: number) => String(Math.round(n * 10) / 10).replace(".", "_");
  if (kind === "circle") return v.di > 0 ? `PRIRUBA_${s(v.d)}x${s(v.di)}` : `KRUH_${s(v.d)}`;
  if (kind === "ngon") return `${v.n}UHELNIK_${s(v.s)}`;
  return `${NAMES[kind]}_${s(v.w)}x${s(v.h)}`;
}

export function build(kind: ShapeKind, draft: Draft): Drawing {
  const d: Drawing = { outer: null, inner: [], box: null, errors: [], warnings: [], bad: [], cut: 0, area: 0, name: NAMES[kind] };
  const fail = (e: unknown, prefix = "") => {
    if (!(e instanceof GenError)) throw e;
    d.errors.push(prefix + e.message);
  };
  let own: Loop[];
  try {
    const v = parse(SHAPES[kind].fields, draft.p);
    own = shapeLoops(kind, v);
    d.name = autoName(kind, v);
  } catch (e) {
    fail(e);
    return d;
  }
  d.outer = own[0];
  d.box = exactBounds(own[0]);
  for (const loop of own.slice(1)) d.inner.push({ loop, feature: -1 });

  const label = (i: number) => (i < 0 ? "vnitřní průměr" : `otvor ${i + 1} (${FEATURES[draft.features[i].kind].label.toLowerCase()})`);
  const mark = (...idx: number[]) => idx.forEach((i) => i >= 0 && !d.bad.includes(i) && d.bad.push(i));
  draft.features.forEach((f, i) => {
    try {
      for (const loop of featureLoops(f.kind, parse(FEATURES[f.kind].fields, f.v), d.box!)) d.inner.push({ loop, feature: i });
    } catch (e) {
      fail(e, `Otvor ${i + 1}: `);
      mark(i);
    }
  });
  if (d.inner.length > MAX_LOOPS) {
    d.errors.push(`Otvorů je ${d.inner.length}, nejvýše jich může být ${MAX_LOOPS}.`);
    return d;
  }

  const item = (loop: Loop, feature: number): Item => {
    const pts = outline(loop);
    return { loop, pts, box: bounds(pts), feature };
  };
  const out = item(d.outer, -2);
  const items = d.inner.map((x) => item(x.loop, x.feature));
  const once = new Set<string>();
  const report = (list: string[], text: string) => {
    if (once.has(text)) return;
    once.add(text);
    list.push(text);
  };
  const cap = (s: string) => s[0].toUpperCase() + s.slice(1);
  // nejužší místo ke každé dvojici otvorů, aby se stejné upozornění neopakovalo pro každou díru mřížky
  const thin = new Map<string, number>();
  const web = (key: string, dist: number) => thin.set(key, Math.min(dist, thin.get(key) ?? Infinity));
  items.forEach((a, i) => {
    const edge = distance(a, out);
    if (!inside(a.pts[0], out.pts) || edge < TOUCH) {
      report(d.errors, `${cap(label(a.feature))} zasahuje mimo obrys dílu.`);
      mark(a.feature);
    } else if (edge < MIN_WEB) web(`Mezi obrysem a: ${label(a.feature)}`, edge);
    for (let j = i + 1; j < items.length; j++) {
      const b = items[j];
      if (a.box.x > b.box.x + b.box.w + MIN_WEB || b.box.x > a.box.x + a.box.w + MIN_WEB ||
          a.box.y > b.box.y + b.box.h + MIN_WEB || b.box.y > a.box.y + a.box.h + MIN_WEB) continue;
      const dist = distance(a, b);
      if (dist < TOUCH || inside(a.pts[0], b.pts) || inside(b.pts[0], a.pts)) {
        report(d.errors, a.feature === b.feature
          ? `${cap(label(a.feature))}: díry se navzájem překrývají.`
          : `${cap(label(a.feature))} se překrývá s: ${label(b.feature)}.`);
        mark(a.feature, b.feature);
      } else if (dist < MIN_WEB) {
        web(a.feature === b.feature ? `Mezi dírami: ${label(a.feature)}` : `Mezi: ${label(a.feature)} a ${label(b.feature)}`, dist);
      }
    }
  });
  for (const [k, v] of thin) d.warnings.push(`${k} zbývá jen ${fmt(v)} mm materiálu.`);

  const loops = [d.outer, ...d.inner.map((x) => x.loop)];
  d.cut = loops.reduce((s, l) => s + l.reduce((q, g) => q + segLen(g), 0), 0);
  d.area = Math.max(0, polyArea(out.pts) - items.reduce((s, x) => s + polyArea(x.pts), 0));
  return d;
}

/** Zrcadlení kontury kolem svislé přímky x = `x0`. */
export function mirrorLoop(loop: Loop, x0: number): Loop {
  const at = (q: P): P => [2 * x0 - q[0], q[1]];
  return loop.map((g): GSeg =>
    g.t === "line" ? { ...g, a: at(g.a), b: at(g.b) }
      : g.t === "arc" ? { ...g, c: at(g.c), a0: Math.PI - g.a0, sweep: -g.sweep } : { ...g, c: at(g.c) });
}

const segEnds = (g: GSeg): [P, P] => {
  if (g.t === "line") return [g.a, g.b];
  const at = (a: number): P => [g.c[0] + g.r * Math.cos(a), g.c[1] + g.r * Math.sin(a)];
  return g.t === "arc" ? [at(g.a0), at(g.a0 + g.sweep)] : [at(0), at(0)];
};

/** Průsečíky dvou úseků prodloužených na celé přímky a kružnice. */
function crossings(a: GSeg, b: GSeg): P[] {
  if (a.t === "circle" || b.t === "circle") return [];
  if (a.t === "line" && b.t === "line") {
    const u = [a.b[0] - a.a[0], a.b[1] - a.a[1]], v = [b.b[0] - b.a[0], b.b[1] - b.a[1]];
    const D = u[0] * v[1] - u[1] * v[0];
    if (Math.abs(D) < 1e-9 * Math.hypot(...u) * Math.hypot(...v)) return [];
    const t = ((b.a[0] - a.a[0]) * v[1] - (b.a[1] - a.a[1]) * v[0]) / D;
    return [[a.a[0] + u[0] * t, a.a[1] + u[1] * t]];
  }
  if (a.t === "arc" && b.t === "line") return crossings(b, a);
  // přímka × kružnice, u dvou kružnic jejich společná tětiva
  let o: P, d: P, c: P, r: number;
  if (a.t === "line" && b.t === "arc") {
    const L = Math.hypot(a.b[0] - a.a[0], a.b[1] - a.a[1]);
    [o, d, c, r] = [a.a, [(a.b[0] - a.a[0]) / L, (a.b[1] - a.a[1]) / L], b.c, b.r];
  } else if (a.t === "arc" && b.t === "arc") {
    const L = Math.hypot(b.c[0] - a.c[0], b.c[1] - a.c[1]);
    if (L < 1e-9) return [];
    const u: P = [(b.c[0] - a.c[0]) / L, (b.c[1] - a.c[1]) / L], m = (L * L + a.r * a.r - b.r * b.r) / (2 * L);
    [o, d, c, r] = [[a.c[0] + u[0] * m, a.c[1] + u[1] * m], [-u[1], u[0]], a.c, a.r];
  } else return [];
  const t0 = (c[0] - o[0]) * d[0] + (c[1] - o[1]) * d[1];
  const f: P = [o[0] + d[0] * t0, o[1] + d[1] * t0], h2 = r * r - (f[0] - c[0]) ** 2 - (f[1] - c[1]) ** 2;
  if (h2 < 0) return h2 > -1e-6 * r * r ? [f] : [];
  const h = Math.sqrt(h2);
  return [[f[0] + d[0] * h, f[1] + d[1] * h], [f[0] - d[0] * h, f[1] - d[1] * h]];
}

/** Obrys zvětšený na všech stranách o `d` (přídavek na obrobení); záporné `d` zmenšuje. Ostré rohy zůstanou ostré. */
export function growLoop(loop: Loop, d: number): Loop {
  if (!d || loop.length === 0) return loop;
  if (loop[0].t === "circle") return [{ ...loop[0], r: loop[0].r + d }];
  const pts = outline(loop);
  let twice = 0;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) twice += pts[j][0] * pts[i][1] - pts[i][0] * pts[j][1];
  const ccw = twice > 0 ? 1 : -1;
  // vnější strana je při obíhání proti směru hodin vpravo
  const moved = loop.flatMap((g): { g: GSeg; from: P; to: P }[] => {
    const [from, to] = segEnds(g);
    if (g.t === "line") {
      const L = Math.hypot(g.b[0] - g.a[0], g.b[1] - g.a[1]);
      if (L < 1e-6) return [];
      const n: P = [((g.b[1] - g.a[1]) / L) * d * ccw, (-(g.b[0] - g.a[0]) / L) * d * ccw];
      return [{ g: { t: "line", a: [g.a[0] + n[0], g.a[1] + n[1]], b: [g.b[0] + n[0], g.b[1] + n[1]] }, from, to }];
    }
    if (g.t !== "arc") return [];
    const r = g.r + (Math.sign(g.sweep) === ccw ? d : -d);
    return r > 1e-3 ? [{ g: { ...g, r }, from, to }] : [];   // vnitřní zaoblení menší než přídavek zmizí
  });
  const n = moved.length;
  if (n < 2) return loop;
  // společný bod sousedů: průsečík nejblíž původnímu rohu, bez něj krátká spojka
  const joint = moved.map((s, i): [P, P] => {
    const t = moved[(i + 1) % n], a = segEnds(s.g)[1], b = segEnds(t.g)[0];
    if (Math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-6) return [a, a];
    const best = crossings(s.g, t.g).map((q) => ({ q, e: Math.hypot(q[0] - s.to[0], q[1] - s.to[1]) })).sort((p, q) => p.e - q.e)[0];
    return best && best.e < Math.abs(d) * 6 + Math.hypot(s.to[0] - t.from[0], s.to[1] - t.from[1]) ? [best.q, best.q] : [a, b];
  });
  return moved.flatMap(({ g }, i): GSeg[] => {
    const a = joint[(i + n - 1) % n][1], [b, next] = joint[i];
    const link: GSeg[] = Math.hypot(b[0] - next[0], b[1] - next[1]) > 1e-6 ? [{ t: "line", a: b, b: next }] : [];
    if (g.t !== "arc") return [{ t: "line", a, b }, ...link];
    const a0 = Math.atan2(a[1] - g.c[1], a[0] - g.c[0]), T = 2 * Math.PI;
    let sweep = Math.atan2(b[1] - g.c[1], b[0] - g.c[0]) - a0;
    while (sweep - g.sweep > Math.PI) sweep -= T;
    while (sweep - g.sweep < -Math.PI) sweep += T;
    return [{ ...g, a0, sweep }, ...link];
  });
}

/** Úpravy dílu načteného z výkresu, stejné pro PDF i obrázek. Texty tak, jak jsou napsané v polích. */
export interface Finish {
  mirror: boolean;     // zrcadlený kus (pravé a levé provedení z jednoho výkresu)
  extra: string;       // přídavek na obrys na každé straně [mm]
  note: boolean;       // vygravírovat číslo výkresu a materiál
  material: string;
  noteHeight: string;  // výška písma [mm]
}
export const NO_FINISH: Finish = { mirror: false, extra: "", note: false, material: "", noteHeight: "14" };

const typed = (s: string) => (s.trim() ? parseFloat(s.trim().replace(",", ".")) : 0);

/** Přídavek na obrys; nesmyslná hodnota se ohlásí ve výkresu a nepoužije. */
export function allowance(f: Pick<Finish, "extra">): { d: number; error?: string } {
  const d = typed(f.extra);
  return d >= 0 && d <= 100 ? { d } : { d: 0, error: "Přídavek na obrys musí být 0 až 100 mm." };
}

/** Doplní do výkresu gravírovaný popis: na dané místo, jinak kam se vejde. */
export function addNote(d: Drawing, lines: string[], height: string, at: P | null = null): Drawing {
  if (!lines.length) return d;
  const h = typed(height);
  if (!(h >= 2 && h <= 200)) { d.errors.push("Výška písma popisu musí být 2 až 200 mm."); return d; }
  const spot = at ? { at, h } : findLabelSpot(d, lines, h);
  if (!spot) { d.warnings.push("Popis se do dílu nevejde, v DXF nebude. Zmenšete písmo."); return d; }
  d.texts = placeLabel(lines, spot.h, spot.at);
  if (spot.h < h) d.warnings.push(`Popis se vešel jen s písmem ${String(Math.round(spot.h * 100) / 100).replace(".", ",")} mm.`);
  return d;
}

/** Číslo výkresu a materiál jako řádky popisu. */
export const noteText = (f: Finish, name: string) => (f.note ? [name.trim(), f.material.trim()].filter(Boolean) : []);

/** Kontura zvětšená `k`× a posunutá tak, aby bod `o` (mm na papíře) byl v počátku. */
function placed(loop: Loop, o: P, k: number): Loop {
  const at = (p: P): P => [(p[0] - o[0]) * k, (p[1] - o[1]) * k];
  return loop.map((s): GSeg =>
    s.t === "line" ? { ...s, a: at(s.a), b: at(s.b) } : { ...s, c: at(s.c), r: s.r * k });
}

/** Výkres z hotových kontur (díl vybraný z PDF), levý dolní roh v počátku. `marks` = čáry ke gravírování. */
export function fromLoops(outer: Loop, inner: Loop[], k: number, name: string, marks: Loop[] = []): Drawing {
  const b = exactBounds(outer);
  const o: P = [b.x, b.y];
  const out = placed(outer, o, k);
  const loops = inner.map((l) => placed(l, o, k));
  return {
    outer: out,
    inner: loops.map((loop) => ({ loop, feature: -1 })),
    box: exactBounds(out),
    errors: [], warnings: [], bad: [],
    cut: [out, ...loops].reduce((s, l) => s + l.reduce((q, g) => q + segLen(g), 0), 0),
    area: Math.max(0, polyArea(outline(out)) - loops.reduce((s, l) => s + polyArea(outline(l)), 0)),
    name,
    marks: marks.map((l) => placed(l, o, k)),
  };
}

const WIDTH = 0.8;          // šířka znaku a mezery v násobku výšky písma (rezerva pro různá písma v CADu)
const LEADING = 1.7;        // rozteč řádků

export const labelBox = (lines: string[], h: number) =>
  ({ w: Math.max(...lines.map((l) => l.length)) * WIDTH * h, h: h * (1 + LEADING * (lines.length - 1)) });

/** Řádky popisu od levého dolního rohu bloku `at`. */
export const placeLabel = (lines: string[], h: number, at: P): Label[] =>
  lines.map((s, i) => ({ s, x: at[0], y: at[1] + (lines.length - 1 - i) * LEADING * h, h }));

/** Místo pro popis: uvnitř obrysu, mimo otvory a jiné gravírování. Když se nevejde, zkusí menší písmo; null = nevejde se. */
export function findLabelSpot(d: Drawing, lines: string[], height: number): { at: P; h: number } | null {
  if (!d.outer || !d.box || lines.length === 0) return null;
  const ring = outline(d.outer);
  const edges: [P, P][] = [];
  for (const l of [d.outer, ...d.inner.map((x) => x.loop)]) {
    const p = outline(l);
    p.forEach((a, i) => edges.push([a, p[(i + 1) % p.length]]));
  }
  for (const l of d.marks ?? [])
    for (const s of l) {
      const p = s.t === "line" ? [s.a, s.b] : [...outline([s]), end(s)];
      for (let i = 1; i < p.length; i++) edges.push([p[i - 1], p[i]]);
    }
  const solid = d.inner.map((x) => outline(x.loop));
  for (const h of [height, height * 0.7, height * 0.5].filter((v, i) => i === 0 || v >= 3)) {
    const b = labelBox(lines, h);
    const gap = Math.max(3, h * 0.4);
    let best: { at: P; score: number } | null = null;
    const n = 36;
    for (let i = 0; i <= n; i++)
      for (let j = 0; j <= n; j++) {
        const x = d.box.x + gap + ((d.box.w - b.w - 2 * gap) * i) / n;
        const y = d.box.y + gap + ((d.box.h - b.h - 2 * gap) * j) / n;
        if (d.box.w < b.w + 2 * gap || d.box.h < b.h + 2 * gap) continue;
        const c: P = [x + b.w / 2, y + b.h / 2];
        if (!within(c, ring) || solid.some((s) => within(c, s))) continue;
        const r = clearance(edges, x, y, x + b.w, y + b.h, h * 2);
        if (r < gap) continue;
        const score = Math.min(r, h * 2) - 0.02 * (i + j);          // dost místa kolem, jinak co nejblíž levému dolnímu rohu
        if (!best || score > best.score) best = { at: [x, y], score };
      }
    if (best) return { at: best.at, h };
  }
  return null;
}

const end = (s: Exclude<GSeg, { t: "line" }>): P => {
  const a = s.t === "arc" ? s.a0 + s.sweep : 0;
  return [s.c[0] + s.r * Math.cos(a), s.c[1] + s.r * Math.sin(a)];
};

function within(p: P, ring: P[]): boolean {
  let c = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [a, b] = [ring[i], ring[j]];
    if (a[1] > p[1] !== b[1] > p[1] && p[0] < ((b[0] - a[0]) * (p[1] - a[1])) / (b[1] - a[1]) + a[0]) c = !c;
  }
  return c;
}

/** Vzdálenost obdélníku od nejbližší čáry, nejvýš `cap`; 0 = čára jím prochází. */
function clearance(edges: [P, P][], x0: number, y0: number, x1: number, y1: number, cap: number): number {
  let best = cap;
  for (const [a, b] of edges) {
    if (Math.min(a[0], b[0]) > x1 + best || Math.max(a[0], b[0]) < x0 - best ||
        Math.min(a[1], b[1]) > y1 + best || Math.max(a[1], b[1]) < y0 - best) continue;
    // úsečka po krocích kratších než polovina dosavadní vzdálenosti; na odstup popisu to stačí
    const l = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const n = Math.max(1, Math.ceil(l / Math.max(1, Math.min(x1 - x0, y1 - y0) / 3)));
    for (let i = 0; i <= n; i++) {
      const x = a[0] + ((b[0] - a[0]) * i) / n, y = a[1] + ((b[1] - a[1]) * i) / n;
      const r = Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1));
      if (r < best) best = r;
      if (best <= 0) return 0;
    }
  }
  return best;
}

// --- zápis DXF -----------------------------------------------------------------------------------------------------

/** Vrstva a barva gravírování podle dodaných vzorů (žlutá = 2). */
export const ENGRAVE_LAYER = "YELLOW";

/** R12 nemá kódování češtiny a řádek nesmí přetéct do dalšího kódu. */
const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^\x20-\x7e]/g, "?");

/** DXF R12 (AC1009): umí ho otevřít prakticky každý CAD i TruTops. Souřadnice v mm. Vrstva 0 se pálí, YELLOW gravíruje. */
export function toDxf(d: Drawing): string {
  if (!d.outer || !d.box) throw new Error("prázdný výkres");
  const out: string[] = [];
  const put = (code: number, value: string | number) => {
    const v = typeof value === "number" ? value.toFixed(6).replace(/^-(0\.0+)$/, "$1") : value;
    out.push(String(code).padStart(3), v);
  };
  const pt = (p: P, k = 0) => { put(10 + k, p[0]); put(20 + k, p[1]); put(30 + k, 0); };
  const deg = (a: number) => ((((a * 180) / Math.PI) % 360) + 360) % 360;

  put(0, "SECTION"); put(2, "HEADER");
  put(9, "$ACADVER"); put(1, "AC1009");
  put(9, "$EXTMIN"); pt([d.box.x, d.box.y]);
  put(9, "$EXTMAX"); pt([d.box.x + d.box.w, d.box.y + d.box.h]);
  put(0, "ENDSEC");
  const texts = d.texts ?? [], marks = d.marks ?? [];
  if (marks.length || texts.length) {
    put(0, "SECTION"); put(2, "TABLES");
    put(0, "TABLE"); put(2, "LTYPE"); put(70, "1");
    put(0, "LTYPE"); put(2, "CONTINUOUS"); put(70, "0"); put(3, "Solid line"); put(72, "65"); put(73, "0"); put(40, 0);
    put(0, "ENDTAB");
    put(0, "TABLE"); put(2, "LAYER"); put(70, "2");
    for (const [name, color] of [["0", "7"], [ENGRAVE_LAYER, "2"]]) {
      put(0, "LAYER"); put(2, name); put(70, "0"); put(62, color); put(6, "CONTINUOUS");
    }
    put(0, "ENDTAB"); put(0, "ENDSEC");
  }
  put(0, "SECTION"); put(2, "ENTITIES");
  const write = (loop: Loop, layer: string) => {
    for (const s of loop) {
      if (s.t === "line") {
        put(0, "LINE"); put(8, layer); pt(s.a); pt(s.b, 1);
      } else if (s.t === "circle") {
        put(0, "CIRCLE"); put(8, layer); pt(s.c); put(40, s.r);
      } else {
        const [from, to] = s.sweep > 0 ? [s.a0, s.a0 + s.sweep] : [s.a0 + s.sweep, s.a0]; // ARC jde vždy proti směru hodin
        put(0, "ARC"); put(8, layer); pt(s.c); put(40, s.r); put(50, deg(from)); put(51, deg(to));
      }
    }
  };
  for (const loop of [d.outer, ...d.inner.map((x) => x.loop)]) write(loop, "0");
  for (const loop of marks) write(loop, ENGRAVE_LAYER);
  for (const t of texts) {
    put(0, "TEXT"); put(8, ENGRAVE_LAYER); pt([t.x, t.y]); put(40, t.h); put(1, plain(t.s));
  }
  put(0, "ENDSEC"); put(0, "EOF");
  return out.join("\r\n") + "\r\n";
}

/** Název souboru bez diakritiky a mezer (vychází z něj název NC programu). */
export function safeName(name: string): string {
  return name.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\.dxf$/i, "").trim()
    .replace(/[^A-Za-z0-9_-]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60);
}
