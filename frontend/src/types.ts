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
  thickness_mm: number;
  sheet_x_mm: number;
  sheet_y_mm: number;
  tech_matched: boolean;          // false = technologie v LST odpovídá jen 5 mm St37-50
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
  overcut?: number;
  out_arc_radius?: number;
  pierce_len?: number;
  approach_len?: number;
  arc_radius?: number;
  margin?: number;
}

/** Odpověď GET /api/lead-defaults: automatické hodnoty pro danou tloušťku. */
export interface LeadDefaults {
  thickness: number;
  values: Record<string, number>;
  tech_matched: boolean;
}
