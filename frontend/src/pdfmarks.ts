/** Co se z dílu načteného z PDF pálí, gravíruje a vynechá. Čistá logika bez Reactu. */
import { NO_FINISH, addNote, allowance, exactBounds, fromLoops, growLoop, mirrorLoop, noteText, safeName } from "./dxfgen.ts";
import type { Drawing, Finish, Loop, P } from "./dxfgen.ts";
import type { PdfPart, PdfResult } from "./types";

export type Use = "cut" | "mark" | "skip";

export interface PdfState extends Finish {
  file: string;
  result: PdfResult;
  index: number;
  width: string;       // skutečná šířka dílu [mm]; určuje měřítko
  name: string;        // název výkresu, prázdné = podle souboru
  uses: Use[];         // ke každé kontuře z part.inner
  on: boolean[];       // ke každé značce z part.marks: gravírovat?
  same: boolean;       // přepínat najednou všechny kontury stejného tvaru
  noteAt: P | null;    // ručně určené místo popisu, null = najít
}

export const num = (s: string) => parseFloat(s.trim().replace(",", "."));
const show = (n: number) => String(Math.round(n * 100) / 100).replace(".", ",");

type Base = Pick<PdfState, "file" | "result"> & Partial<PdfState>;

/** Vybere díl a nastaví ho podle výkresu; volby popisu a název zůstanou. */
export function pick(s: Base, index: number): PdfState {
  const p = s.result.parts[index];
  const engraved = new Set(p.engraved);
  return {
    file: s.file, result: s.result, name: s.name ?? "", index, width: show(p.w * (p.scale ?? 1)),
    uses: p.inner.map((_, i) => (engraved.has(i) ? "mark" : "cut")),
    on: p.marks.map((m) => m.on),
    ...NO_FINISH, note: s.note ?? false, material: s.material ?? p.label.material ?? "", noteHeight: s.noteHeight ?? NO_FINISH.noteHeight,
    same: s.same ?? true, noteAt: null,
  };
}

export const baseName = (s: PdfState) => s.file.replace(/\.pdf$/i, "");
export const noteLines = (s: PdfState) => noteText(s, s.name.trim() || baseName(s));

/** Vybraný díl tak, jak se má vyrobit, tedy případně zrcadlený kolem svislé osy. */
const mirrored = new WeakMap<PdfPart, PdfPart>();
export function shownPart(s: PdfState): PdfPart {
  const p = s.result.parts[s.index];
  if (!s.mirror) return p;
  let m = mirrored.get(p);
  if (!m) {
    const turn = (l: Loop): Loop => mirrorLoop(l, p.x + p.w / 2);
    m = { ...p, outer: turn(p.outer), inner: p.inner.map(turn), marks: p.marks.map((k) => ({ ...k, lines: k.lines.map(turn) })) };
    mirrored.set(p, m);
  }
  return m;
}

const cache = new WeakMap<PdfState, { d: Drawing | null }>();

export function pdfDrawing(s: PdfState): Drawing | null {
  const known = cache.get(s);
  if (known) return known.d;
  const d = make(s);
  cache.set(s, { d });
  return d;
}

function make(s: PdfState): Drawing | null {
  const part = shownPart(s);
  const w = num(s.width);
  if (!(w > 0) || w > 15000) return null;
  const marks = [...part.inner.filter((_, i) => s.uses[i] === "mark"), ...part.marks.flatMap((m, i) => (s.on[i] ? m.lines : []))];
  const k = w / part.w, extra = allowance(s);
  const d = fromLoops(growLoop(part.outer, extra.d / k), part.inner.filter((_, i) => s.uses[i] === "cut"), k, safeName(baseName(s)) || "DIL", marks);
  if (extra.error) d.errors.push(extra.error);
  return addNote(d, noteLines(s), s.noteHeight, s.noteAt);
}

function alike(a: Loop, b: Loop): boolean {
  if (a.length !== b.length || a[0].t !== b[0].t) return false;
  const [p, q] = [exactBounds(a), exactBounds(b)];
  const near = (x: number, y: number) => Math.abs(x - y) <= 0.02 * Math.max(x, y) + 0.05;
  return (near(p.w, q.w) && near(p.h, q.h)) || (near(p.w, q.h) && near(p.h, q.w));
}

/** Ťuknutí na konturu: první přepne pálit ↔ gravírovat, druhé vynechá, třetí vrátí původní stav. */
export function cycle(s: PdfState, i: number): PdfState {
  const { inner, engraved } = s.result.parts[s.index];
  const order: Use[] = engraved.includes(i) ? ["mark", "cut", "skip"] : ["cut", "mark", "skip"];
  const to = order[(order.indexOf(s.uses[i]) + 1) % 3];
  return { ...s, uses: s.uses.map((u, j) => (j === i || (s.same && alike(inner[i], inner[j])) ? to : u)) };
}

export const flip = (s: PdfState, i: number): PdfState => ({ ...s, on: s.on.map((v, j) => (j === i ? !v : v)) });

export const setAll = (s: PdfState, use: Use): PdfState => ({ ...s, uses: s.uses.map(() => use) });

/** Proč je něco předem označené ke gravírování. */
export function engraveNote(p: PdfPart): string | null {
  if (p.engrave_from === "legend")
    return "Výkres má legendu pro gravírování, ale v PDF jsou všechny čáry stejné. Pálí se jen obrys, vše uvnitř se gravíruje. Otvory, které se mají pálit, přepněte v náhledu.";
  if (p.engrave_from === "colour") return "Žluté čáry z výkresu se gravírují, ostatní se pálí.";
  if (p.engrave_from === "shape")
    return "Úzké obdélníky a trojúhelníky vypadají jako poloha přivařených dílů, proto se gravírují. Zkontrolujte to v náhledu.";
  return null;
}
