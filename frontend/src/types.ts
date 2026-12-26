import type { Loop } from "./dxfgen";

/** Tvary odpovídají odpovědi POST /api/convert (backend/app/main.py, pipeline.py). */

export type Pt = [number, number];

export interface PreviewOp {
  n: number;                      // pořadí pálení (1..n)
  kind: "inner" | "outer";        // díra | obrys
  pierce: Pt;                     // bod propalu
  travel: Pt[];                   // přejezd (rapid) z konce předchozí kontury do propalu
  cut: Pt[];                      // řezná dráha: nájezd + kontura + přesah + výjezd
  lifted: boolean;                // přejezd nešlo vést mimo vyříznuté plochy
  part: number;                   // číslo kusu (1..počet kusů)
}

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface Preview {
  sheet: { x: number; y: number };
  part: Rect;                     // první kus
  parts: Rect[];                  // všechny kusy na tabuli
  ops: PreviewOp[];
}

export interface Stats {
  contours: number;
  holes: number;
  outlines: number;
  cut_length_mm: number;
  rapid_length_mm: number;
  est_time_min: number;
  part_w_mm: number;
  part_h_mm: number;
  net_area_mm2: number;
  crossing_moves: number;
  program: string;
  copies: number;
  contours_per_part: number;
  order_gain_mm: number;          // o kolik mm optimalizace pořadí zkrátila přejezdy
  thickness_mm: number;
  sheet_x_mm: number;
  sheet_y_mm: number;
  tech_matched: boolean;          // false = technologie v LST odpovídá jen 5 mm St37-50
  open_chains?: number;          // neuzavřené řetězce z DXF, které se nepálí
  files?: { name: string; requested: number; placed: number }[];   // seznam více DXF
  requested?: number;
  effective: Record<string, number>; // skutečně použité nájezdy / výjezdy / odstupy
}

export interface ConvertResponse {
  filename: string;
  lst_base64: string;             // obsah LST v kódování cp1250, base64
  stats: Stats;
  warnings: string[];
  preview: Preview;
}

/** Parametry převodu (mm); nezadané hodnoty dopočte backend z tloušťky (viz config.py). */
export interface ConvertParams {
  thickness?: number;
  quantity?: number;
  sheet_x?: number;
  sheet_y?: number;
  part_gap?: number;
  repair_gap?: number;
  gap_mode?: "bridge" | "join";
  corner_loops?: boolean;
  rotate_parts?: boolean;
  overcut?: number;
  out_arc_radius?: number;
  pierce_len?: number;
  approach_len?: number;
  arc_radius?: number;
  margin?: number;
  optimize_order?: boolean;
}

/** Odpověď GET /api/lead-defaults: automatické hodnoty pro danou tloušťku. */
export interface LeadDefaults {
  thickness: number;
  values: Record<string, number>;
  tech_matched: boolean;
  note: string;                   // vysvětlení, proč technologie neodpovídá (prázdné = odpovídá)
  table: string;                  // technologická tabulka použitá pro tuto tloušťku
  known_thicknesses: number[];    // tloušťky s profilem vytěženým z programů LST
}

export interface CheckIssue {
  level: "ok" | "warn" | "error";
  code: string;
  text: string;
}

/** Odpověď POST /api/check (backend/app/check.py); kresba je v souřadnicích DXF. */
export interface CheckResult {
  ok: boolean;
  issues: CheckIssue[];
  counts: { contours: number; open: number; duplicates: number; repaired?: number; spurs?: number };
  ok_paths: Pt[][];
  open_paths: Pt[][];
  dup_paths: Pt[][];
  spur_paths?: Pt[][];
  repaired?: Pt[];
  bridges?: Pt[];
  gaps: Pt[];
  bbox: [number, number, number, number] | null;
  oversize: boolean;
  sheet: { x: number; y: number; margin: number };
}

/** Jeden díl nalezený v PDF; souřadnice v mm na papíře (backend/app/pdf_reader.py). */
export interface PdfPart {
  outer: Loop;
  inner: Loop[];
  engraved: number[];             // které kontury z inner se podle výkresu gravírují místo pálení
  marks: { lines: Loop[]; on: boolean }[]; // čáry a nápisy uvnitř dílu (skupina = jedna značka), on = gravírovat
  engrave_from: "legend" | "colour" | "shape" | null; // podle čeho se gravírování poznalo
  unfold: boolean;                // je u něj nadpis Rozvin / Abwicklung
  x: number;
  y: number;
  w: number;
  h: number;
  page: number;
  table: boolean;                 // vypadá jako rohové razítko
  scale: number | null;           // měřítko (5 = 1:5), null = nenalezeno
  scale_from: "dims" | "size" | "text" | null; // z kót, z popisu „400 x 150 mm“, nebo jen z razítka
  checked: [number, number];      // kolik přečtených kót odpovídá kresbě
  label: { thickness?: number | null; quantity?: number | null; material?: string | null }; // popisek „20mm, S235JR, 6x“
}

/** Výkres předaný do převodu na LST; tloušťka a kusy jen když jsou ve výkresu napsané. */
export interface Incoming {
  file: File;
  qty?: number;
  thickness?: number;
}

export interface PdfResult {
  parts: PdfPart[];               // nejpravděpodobnější díl první
  pages: number;
  views: boolean;                 // více detailů a řezů: nejspíš ohýbaný díl, z PDF nejde rozvinout
}
