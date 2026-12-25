/**
 * Popis dílu běžnou češtinou -> tvar, rozměry a otvory generátoru (pevná pravidla, bez umělé inteligence, zdarma).
 * Co pravidla nepoznají, vrátí v `unused`, aby se nic neztratilo potichu.
 */
import { SHAPES, initialDrafts, newFeature } from "./dxfgen.ts";
import type { Draft, Feature, FeatureKind, ShapeKind } from "./dxfgen.ts";

export interface Parsed {
  kind: ShapeKind;
  draft: Draft;
  notes: string[];    // co se doplnilo odhadem nebo patří jinam
  unused: string[];   // čemu se nerozumělo
}

export const EXAMPLES = [
  "Obdélník 300 x 200, zaoblení R10, 4 díry Ø14 v rozích 25 od kraje",
  "Příruba Ø220, vnitřní Ø90, 8 děr Ø18 na kružnici 170",
  "Výztuha 150 x 100, sražení 15, špičky 10, díra Ø20 x 45 y 35",
];

const N = "(\\d+(?:\\.\\d+)?)";
const S = "(-?\\d+(?:\\.\\d+)?)";       // se znaménkem (poloha, úhel)
const DIM = `${N}\\s*(?:mm)?\\s*x\\s*${N}`;
const COUNTS: Record<string, number> = {
  jedna: 1, jednu: 1, jeden: 1, dve: 2, dva: 2, dvema: 2, tri: 3, tremi: 3, ctyri: 4, ctyrmi: 4, pet: 5, sest: 6,
  sesti: 6, sedm: 7, osm: 8, osmi: 8, devet: 9, deset: 10, dvanact: 12,
};
const STOP = new RegExp(
  "\\b(?:mm|a|s|se|ma|ve?|na|o|od|do|z|ze|je|jsou|po|pro|dil|dilu|kazd[aeyou]+|kus|material|plech\\w*|desk\\w*|destick\\w*|tvar\\w*|" +
  "rozmer\\w*|velikost\\w*|celkem|vsechn\\w*|stejn\\w*|bude|budou|chci|potrebuju|potrebuji|prosim|udelej|nakresli|vytvor|" +
  "kruhov\\w*|pravouhl\\w*|ocelov\\w*|jeho|jej[ií]|stred\\w*|stran\\w*|hran\\w*|kraj\\w*|okraj\\w*|roh\\w*|prumer\\w*)\\b", "g");

/** Malá písmena bez diakritiky, desetinná tečka, jednotné „x“ a „ø“. */
export function normalize(text: string): string {
  return text
    .toLowerCase()
    .replace(/[øØ⌀∅]/g, " ø ")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/\b(na|pozic[ei]|poloha) (-?\d+),(\d+)(?![\d,]|\s*(?:mm)?\s*x)/g, "$1 $2;$3")   // „na 100,50“ = X 100, Y 50
    .replace(/(\d),(\d)/g, "$1.$2")
    .replace(/[×✕*]/g, "x")
    .replace(/(\d)\s*krat\s*(?=\d)/g, "$1 x ")
    .replace(/(\d)([a-z])/g, "$1 $2").replace(/\b(x|y|r|d)(\d)/g, "$1 $2")
    .replace(/\bprumer\w*|\bpr\.|\bd\s*=?\s*(?=\d)/g, " ø ")
    .replace(/\b(x|y|r)\s*[=:]\s*/g, "$1 ")
    .replace(/°/g, " stupnu ")
    .replace(/\s+/g, " ").trim();
}

/** Kus textu, ze kterého se rozpoznané části postupně vymazávají. */
class Scan {
  s: string;
  constructor(s: string) { this.s = s; }
  take(re: string): RegExpMatchArray | null {
    const m = this.s.match(new RegExp(re));
    if (m && m.index !== undefined) this.s = `${this.s.slice(0, m.index)} | ${this.s.slice(m.index + m[0].length)}`;
    return m;
  }
  num(re: string): string | undefined {
    return this.take(re)?.[1];
  }
}

const SHAPE_WORDS: [ShapeKind, string, string?][] = [
  ["ngon", "\\btrojuhelnik\\w* rovnostrann\\w*|\\brovnostrann\\w* trojuhelnik\\w*", "3"],
  ["tri", "\\b(?:pravouhl\\w* )?trojuhelnik\\w*|\\bvyztuh\\w*|\\bzebr\\w*"],
  ["ngon", "\\bpetiuhelnik\\w*", "5"], ["ngon", "\\bsestihran\\w*|\\bsestiuhelnik\\w*", "6"],
  ["ngon", "\\bosmihran\\w*|\\bosmiuhelnik\\w*", "8"],
  ["trap", "\\blichobezn\\w*"],
  ["oval", "\\boval\\w*"],
  ["l", "\\btvar\\w* l\\b|\\bl[- ]?(?:profil|tvar|plech)\\w*|\\bl(?= \\d)"],
  ["u", "\\btvar\\w* u\\b|\\bu[- ]?(?:profil|tvar|plech)\\w*|\\bu(?= \\d)"],
  ["circle", "\\bprirub\\w*|\\bmezikruz\\w*|\\bkotouc\\w*|\\bkrouz\\w*|\\bkruh(?!ov)\\w*|\\bpodlozk\\w*"],
  ["rect", "\\bobdelnik\\w*|\\bctver(?:ec|ce|cem)\\b"],
];

// začátky popisu otvorů; před nimi může stát počet
const COUNT = `(?:\\b(?:\\d+|${Object.keys(COUNTS).join("|")})\\s*(?:x|ks|kus\\w*)?\\s*)?`;
const FEATURE = new RegExp(
  `(?:\\b(?:uprostred|ve? stredu|doprostred|svisl\\w*|vodorovn\\w*|radu|rada|mrizk\\w*(?:\\s*\\d+\\s*x\\s*\\d+)?)\\s+)*${COUNT}` +
  `(?:\\b(?:kruhov\\w*|obdelnikov\\w*|ctvercov\\w*|podeln\\w*|montazn\\w*|svisl\\w*|vodorovn\\w*)\\s+)*` +
  `(?:\\bdir\\w*|\\bder\\b|\\botvor\\w*|\\bdrazk\\w*|\\bdrazek\\b|\\boken\\b|\\bokn[oay]\\b|\\bvyrez\\w*)|\\b\\d+\\s*x\\s*(?=ø)`, "g");

function parseFeature(raw: string, kind: ShapeKind, box: { cx: number; cy: number }, out: Feature[], notes: string[]): string {
  const t = new Scan(raw);
  const no = out.length + 1;
  const r1 = (n: number) => String(Math.round(n * 100) / 100);
  const isSlot = /\bdrazk|\bdrazek/.test(raw);
  const isWindow = !isSlot && /\bobdelnikov|\bctvercov|\bokn[oay]\b|\boken\b|\bvyrez/.test(raw);
  const grid = t.take(`\\bmrizk\\w*\\s*(?:${DIM})?`);
  const row = t.take("\\b(?:v rade|radu|rada)\\b");
  const centre = t.take("\\b(?:uprostred|(?:ve?|do|na)\\s+stred\\w*|doprostred)\\b");
  const vertical = t.take("\\bsvisl\\w*");
  t.take("\\bvodorovn\\w*");
  let word = t.take(`^[\\s|]*(\\d+(?!\\.)|${Object.keys(COUNTS).join("|")})\\b\\s*(?:x|ks|kus\\w*)?(?=\\s*(?:ø|[a-z]))`)?.[1];
  t.take("(?:\\b(?:obdelnikov\\w*|ctvercov\\w*|podeln\\w*|montazn\\w*)\\s+)*(?:\\bdir\\w*|\\bder\\b|\\botvor\\w*|\\bdraz\\w*|\\boken\\b|\\bokn[oay]\\b|\\bvyrez\\w*)");
  if (!word && !isSlot && !isWindow && /\b(?:diry|otvory)\b/.test(raw)) word = t.num("^[\\s|]*(\\d+)\\s*x\\s*(?=ø?\\s*\\d)");   // „otvory 4x 9 mm“
  const count = word ? COUNTS[word] ?? Number(word) : 1;

  const corners = t.take("\\b(?:v|do|na)?\\s*(?:kazdem\\s+)?roh(?:u|y|ach)?\\b|\\bv\\s+kazdem\\s+rohu\\b|\\bv rozich\\b");
  const edge = t.take(`(?:${N}\\s*(?:mm)?\\s*x\\s*)?${N}\\s*(?:mm)?\\s*od\\s*(?:kraj\\w*|okraj\\w*|hran\\w*)`)
    ?? t.take(`\\bod\\s*(?:kraj\\w*|okraj\\w*|hran\\w*)\\s*(?:${N}\\s*(?:mm)?\\s*x\\s*)?${N}`);
  const pitchD = t.num(`\\b(?:na\\s+)?(?:roztecn\\w*\\s+)?(?:kruznic\\w*|kruhu)\\s*ø?\\s*${N}`)
    ?? t.num(`\\b(?:na|roztecn\\w*)\\s+ø\\s*${N}`) ?? (kind === "circle" ? t.num(`\\broztec\\w*\\s*ø?\\s*${N}(?!\\s*(?:mm)?\\s*x)`) : undefined);
  const pitch = t.take(`\\broztec\\w*\\s*(?:${DIM}|${N})`) ?? t.take(`\\bpo\\s*(?:${DIM}|${N})(?:\\s*mm)?`);
  const pos = t.take(`\\bx\\s+${S}\\s*(?:mm)?[\\s,;a]*\\by\\s+${S}`) ?? t.take(`(?:\\b(?:na pozici|pozice|poloha|na)\\s*|[[(])${S}\\s*[;,/x]\\s*${S}\\s*[\\])]?`);
  const angle = t.num(`\\b(?:pod uhlem|uhel|natocen\\w*(?:\\s+o)?|otocen\\w*(?:\\s+o)?)\\s*${S}(?:\\s*stupn\\w*)?`) ?? t.num(`${S}\\s*stupn\\w*`);
  const r = isWindow ? t.num(`\\b(?:zaoblen\\w*|radius\\w*|r)\\s*r?\\s*${N}`) : undefined;

  const px = pos?.[1];
  const py = pos?.[2];
  const at = { x: px ?? r1(box.cx), y: py ?? r1(box.cy) };
  const add = (k: FeatureKind, v: Record<string, string>) => out.push(newFeature(k, v));

  if (isSlot || isWindow) {
    const m = t.take(DIM);
    const one = m ? undefined : t.num(`ø?\\s*${N}`);
    const w = m?.[1] ?? one;
    const h = m?.[2] ?? one;
    if (!w || !h || (isSlot && !m)) {
      notes.push(`Otvor ${no}: chybí rozměr, například „${isSlot ? "drážka 60 x 18" : "okno 80 x 40"}“. Doplňte ho ve formuláři.`);
    }
    const a = angle ?? (vertical ? "90" : "0");
    const size: Record<string, string> = w && h ? (isSlot ? { l: w, w: h } : { w, h }) : {};
    if (count > 1) notes.push(`Otvor ${no}: vložil jsem jen jeden z ${count}, u drážek a oken zadejte polohu každého zvlášť.`);
    else if (px === undefined && !centre) notes.push(`Otvor ${no}: poloha v popisu není, dal jsem ho doprostřed.`);
    add(isSlot ? "slot" : "window", { ...at, ...size, a, ...(r ? { r } : {}) });
    return t.s;
  }

  const d = t.num(`ø\\s*${N}`) ?? t.num(`(?<![\\d.x]\\s*)${N}(?!\\s*(?:mm)?\\s*x)`);
  if (!d) notes.push(`Otvor ${no}: chybí průměr díry, doplňte ho ve formuláři.`);
  const dv: Record<string, string> = { d: d ?? "" };
  if (pitchD) {
    add("pattern", { x: px ?? (kind === "circle" ? "0" : at.x), y: py ?? (kind === "circle" ? "0" : at.y), D: pitchD, n: String(count), a: angle ?? "0", ...dv });
  } else if (grid || row || (pitch && count > 1)) {
    const nx = grid?.[1] ?? String(count);
    const ny = grid?.[2] ?? "1";
    const [cx, cy] = !grid && vertical ? [ny, nx] : [nx, ny];
    const dx = pitch?.[1] ?? pitch?.[3];
    const dy = pitch?.[2] ?? pitch?.[3];
    if (!dx) notes.push(`Otvor ${no}: chybí rozteč děr, doplňte ji ve formuláři.`);
    const start = px !== undefined
      ? at
      : { x: r1(box.cx - ((Number(cx) - 1) * Number(dx ?? 0)) / 2), y: r1(box.cy - ((Number(cy) - 1) * Number(dy ?? 0)) / 2) };
    if (px === undefined && !centre) notes.push(`Otvor ${no}: poloha v popisu není, mřížku děr jsem vystředil.`);
    add("grid", { ...start, nx: cx, ny: cy, dx: dx ?? "", dy: dy ?? "", ...dv });
  } else if (corners || (edge && count === 4)) {
    if (kind !== "rect") notes.push(`Otvor ${no}: díry v rozích umím jen u obdélníku, zkontrolujte polohu.`);
    if (corners && word && count !== 4) notes.push(`Otvor ${no}: v rozích jsou vždy 4 díry, v popisu je ${count}.`);
    if (!edge) notes.push(`Otvor ${no}: chybí vzdálenost od kraje, dal jsem 25 mm.`);
    add("corners", { ox: edge?.[1] ?? edge?.[2] ?? "25", oy: edge?.[2] ?? "25", ...dv });
  } else {
    if (count > 1) notes.push(`Otvor ${no}: v popisu není, kde má být ${count} děr. Vložil jsem jednu doprostřed.`);
    else if (px === undefined && !centre) notes.push(`Otvor ${no}: poloha v popisu není, dal jsem ho doprostřed.`);
    add("hole", { ...at, ...dv });
  }
  return t.s;
}

export function parseText(text: string): Parsed | { error: string } {
  const all = new Scan(normalize(text));
  const thick = all.num(`\\b(?:tl|tloust\\w*)\\s*\\.?\\s*${N}(?:\\s*mm)?`);
  const pieces = all.num("\\b(\\d+)\\s*(?:ks|kusu|kusy)\\b(?!\\s*(?:der|dir|otvor|draz|ok[ne]))");
  const src = all.s.trim();
  if (!src) return { error: "Napište popis dílu." };
  const notes: string[] = [];

  // rozdělit na popis tvaru (před prvním otvorem) a jednotlivé otvory
  const starts = [...src.matchAll(FEATURE)].map((m) => m.index as number);
  let head = src.slice(0, starts[0] ?? src.length);
  const parts = starts.map((s, i) => src.slice(s, starts[i + 1] ?? src.length));

  // údaje o tvaru mohou být i za otvory („…, zaoblené rohy 10“)
  parts.forEach((p, i) => {
    const window = /\bobdelnikov|\bokn[oay]\b|\boken\b|\bvyrez/.test(p);
    const m = p.match(new RegExp(`(?:[,;.]\\s*(?:a\\s+)?|\\ba\\s+)(?:(?:vnejsi\\s+|vsechny\\s+)?(?:rohy\\s+)?(?:zaoblen\\w*|srazen\\w*|rohy\\b)|spick\\w*|tl\\b|tloust\\w*${window ? "" : "|r \\d"}).*$`));
    if (m && m.index !== undefined) {
      head += ` , ${m[0]}`;
      parts[i] = p.slice(0, m.index);
    }
  });

  const t = new Scan(head);
  let kind: ShapeKind | undefined;
  let sides = "";
  const many = t.take("\\b(\\d+)\\s*-?\\s*uhelnik\\w*");
  if (many) { kind = "ngon"; sides = many[1]; }
  const square = /\bctver(?:ec|ce|cem)\b/.test(t.s);
  for (const [k, re, n] of SHAPE_WORDS) {
    if (kind) break;
    if (t.take(re)) { kind = k; sides = n ?? ""; }
  }

  if (thick) notes.push(`Tloušťku ${thick.replace(".", ",")} mm zadejte až v převodu na LST, v DXF není.`);
  if (pieces) notes.push(`Počet kusů (${pieces}) zadejte až v převodu na LST.`);

  const p: Record<string, string> = {};
  const set = (key: string, v?: string) => { if (v !== undefined) p[key] = v; };

  if (!kind) {
    if (new RegExp(DIM).test(t.s)) kind = "rect";
    else if (/ø/.test(t.s)) kind = "circle";
    else return { error: "Nepoznal jsem tvar dílu. Začněte třeba „Obdélník 300 x 200“ nebo „Příruba Ø200“." };
  }

  // rohy
  const inner = t.num(`\\bvnitrni\\w*\\s+(?:roh\\w*\\s+)?(?:zaoblen\\w*\\s+)?(?:r|radius)\\s*${N}`);
  const chamfer = t.num(`\\b(?:rohy\\s+)?(?:srazen\\w*|zkosen\\w*)(?:\\s+(?:roh\\w*|hran\\w*|praveho uhlu|pravy uhel))?(?:\\s+(?:o|na))?\\s*${N}(?:\\s*x\\s*45(?:\\s*stupn\\w*)?)?`);
  const radius = t.num(`\\b(?:vnejsi\\s+)?(?:rohy\\s+)?(?:zaoblen\\w*|radius\\w*)(?:\\s+roh\\w*)?(?:\\s+(?:o|na))?\\s*r?\\s*${N}`)
    ?? t.num(`\\b(?:vnejsi\\s+)?(?:rohy\\s+)?r\\s*${N}`);
  if (kind === "l" || kind === "u") set("ri", inner);
  if (kind === "rect" || kind === "tri") set("c", chamfer);
  else if (chamfer) notes.push("Sražení rohů u tohoto tvaru generátor zatím neumí, vynechal jsem ho.");
  if (SHAPES[kind].fields.some((f) => f.key === "r")) set("r", radius);
  else if (radius) notes.push("Zaoblení rohů u tohoto tvaru generátor zatím neumí, vynechal jsem ho.");

  const width = (words: string) => t.num(`\\b(?:${words})\\s*${N}`);
  const need: string[] = [];
  if (kind === "circle") {
    set("di", t.num(`\\bvnitrni\\w*\\s*ø?\\s*${N}`) ?? t.num(`\\b(?:s\\s+)?(?:stredov\\w*|vnitrn\\w*)\\s*ø?\\s*${N}`));
    const outer = t.num(`\\bvnejsi\\w*\\s*ø?\\s*${N}`) ?? t.num(`ø\\s*${N}`);
    const pair = outer ? null : t.take(`${N}\\s*(?:mm)?\\s*[x/]\\s*${N}`);
    set("d", outer ?? pair?.[1] ?? t.num(N));
    if (p.di === undefined) set("di", pair?.[2] ?? t.num(`[/x]\\s*ø?\\s*${N}`) ?? t.num(`ø\\s*${N}`) ?? "0");
    if (!p.d) need.push("vnější průměr");
  } else if (kind === "ngon") {
    set("n", sides);
    set("s", t.num(`(?:\\bklic\\w*|\\bpres plochy|ø)\\s*${N}`) ?? t.num(N));
    if (!p.s) need.push("rozměr přes plochy");
  } else {
    const leg = kind === "l" || kind === "u" ? width("ramen[oay]?(?:\\s+sirok\\w*)?|sirk\\w* ramen\\w*") : undefined;
    if (leg) { p.tv = leg; p.th = leg; }
    if (kind === "tri") set("n", width("spick\\w*|useknut\\w*(?:\\s+spic\\w*)?"));
    if (kind === "trap") {
      set("w", width("spodni\\w*(?:\\s+hran\\w*)?|doln\\w*(?:\\s+hran\\w*)?"));
      set("w2", width("horni\\w*(?:\\s+hran\\w*)?"));
    }
    const m = t.take(DIM);
    set("h", width("vysk\\w*|vysok\\w*") ?? m?.[2]);
    if (p.w === undefined) set("w", width("sirk\\w*|sirok\\w*|delk\\w*|dlouh\\w*|stran[ay]") ?? m?.[1]);
    if (square && p.w === undefined) set("w", t.num(N));
    if (kind === "oval" && p.h === undefined) set("h", width("sirk\\w*|sirok\\w*"));
    if (square && p.h === undefined) set("h", p.w);
    if (p.w === undefined) need.push(SHAPES[kind].fields[0].label.toLowerCase());
    if (p.h === undefined) need.push(kind === "oval" ? "šířka" : "výška");
    if (kind === "trap" && p.w2 === undefined) need.push("horní hrana");
    if (leg === undefined && (kind === "l" || kind === "u")) need.push("šířka ramen");
  }
  if (need.length) notes.push(`V popisu chybí: ${need.join(", ")}. Doplňte ve formuláři.`);

  // co v popisu chybí, zůstane prázdné (povinné) nebo nulové – nic se potichu nevymýšlí
  const base: Record<string, string> = {};
  for (const f of SHAPES[kind].fields) base[f.key] = f.min === 0 ? "0" : "";
  const draft: Draft = { p: { ...base, ...p }, features: [] };

  const W = Number(p.w) || 0;
  const H = Number(p.h) || 0;
  const box = kind === "circle" || kind === "ngon" ? { cx: 0, cy: 0 } : { cx: W / 2, cy: H / 2 };
  const rest = [t.s, ...parts.map((f) => parseFeature(f, kind!, box, draft.features, notes))];

  const unused = rest.flatMap((s) => s.split(/[|,;:()]|\.(?!\d)|\s-\s/))
    .map((s) => s.replace(STOP, " ").replace(/\s+/g, " ").trim())
    .filter((s) => /[a-z0-9ø]/.test(s) && s !== "x" && s !== "ø");
  return { kind, draft: { p: { ...initialDrafts()[kind].p, ...draft.p }, features: draft.features }, notes, unused };
}
