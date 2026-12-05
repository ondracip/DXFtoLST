import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { ApiError, checkDxf, convertDxf, downloadLst, fetchLeadDefaults } from "../api";
import type { CheckIssue, CheckResult, ConvertParams, ConvertResponse } from "../types";

const MAX_BYTES = 25 * 1024 * 1024; // shodně s backendem

type Status =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "done"; result: ConvertResponse };

interface FormState {
  thickness: string;
  quantity: string;
  sheet_x: string;
  sheet_y: string;
  // prázdné = automaticky podle tloušťky (v poli je vidět dopočtená hodnota)
  pierce_len: string;
  approach_len: string;
  arc_radius: string;
  overcut: string;
  out_arc_radius: string;
  margin: string;
  part_gap: string;
  optimize_order: boolean;
}

const DEFAULTS: FormState = {
  thickness: "5",
  quantity: "1",
  sheet_x: "3650",
  sheet_y: "1500",
  pierce_len: "",
  approach_len: "",
  arc_radius: "",
  overcut: "",
  out_arc_radius: "",
  margin: "",
  part_gap: "",
  optimize_order: true,
};

const num = (s: string): number | undefined => {
  const v = parseFloat(s.trim().replace(",", "."));
  return Number.isFinite(v) ? v : undefined;
};

function toParams(f: FormState): ConvertParams {
  return {
    thickness: num(f.thickness),
    quantity: num(f.quantity) === undefined ? undefined : Math.round(num(f.quantity) as number),
    sheet_x: num(f.sheet_x),
    sheet_y: num(f.sheet_y),
    pierce_len: num(f.pierce_len),
    approach_len: num(f.approach_len),
    arc_radius: num(f.arc_radius),
    overcut: num(f.overcut),
    out_arc_radius: num(f.out_arc_radius),
    margin: num(f.margin),
    part_gap: num(f.part_gap),
    optimize_order: f.optimize_order,
  };
}

function fmtMin(min: number): string {
  const s = Math.round(min * 60);
  return `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
}

interface Props {
  /** Předá výsledek (nebo null při novém souboru / chybě) komponentě s náhledem dráhy. */
  onResult: (result: ConvertResponse | null) => void;
  /** Předá výsledek kontroly DXF (nebo null) – náhled ho vykreslí červeně. */
  onCheck: (check: CheckResult | null) => void;
}

export default function DxfConverter({ onResult, onCheck }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [form, setForm] = useState<FormState>(DEFAULTS);
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const [dragOver, setDragOver] = useState(false);
  const [auto, setAuto] = useState<Record<string, number>>({});
  const [techNote, setTechNote] = useState("");
  const [known, setKnown] = useState<number[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [issues, setIssues] = useState<CheckIssue[]>([]);
  const abortRef = useRef<AbortController | null>(null);

  // automatické hodnoty pro zadanou tloušťku (zobrazí se jako šedý návrh v prázdných polích)
  useEffect(() => {
    const t = num(form.thickness);
    if (t === undefined) return;
    const ac = new AbortController();
    const id = window.setTimeout(() => {
      fetchLeadDefaults(t, ac.signal)
        .then((d) => {
          setAuto(d.values);
          setTechNote(d.note);
          setKnown(d.known_thicknesses);
        })
        .catch(() => {
          /* neplatná tloušťka / server neběží – chybu ukáže až převod */
        });
    }, 300);
    return () => {
      window.clearTimeout(id);
      ac.abort();
    };
  }, [form.thickness]);

  // kontrola DXF hned po výběru souboru a po změně tabule / počtu kusů / odsazení
  useEffect(() => {
    if (!file) {
      setIssues([]);
      onCheck(null);
      return;
    }
    const ac = new AbortController();
    const id = window.setTimeout(() => {
      checkDxf(file, toParams(form), ac.signal)
        .then((c) => {
          setIssues(c.issues);
          onCheck(c);
        })
        .catch((err) => {
          if (ac.signal.aborted) return;
          setIssues([{ level: "error", code: "check", text: err instanceof ApiError ? err.message : "Kontrolu DXF se nepodařilo provést." }]);
          onCheck(null);
        });
    }, 400);
    return () => {
      window.clearTimeout(id);
      ac.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file, form.thickness, form.quantity, form.sheet_x, form.sheet_y, form.margin, form.part_gap]);

  const pickFile = useCallback(
    (f: File | undefined) => {
      if (!f) return;
      abortRef.current?.abort();
      onResult(null);
      onCheck(null);
      setFile(null);
      if (!/\.dxf$/i.test(f.name)) {
        setStatus({ kind: "error", message: "Vyberte soubor ve formátu DXF (.dxf)." });
        return;
      }
      if (f.size > MAX_BYTES) {
        setStatus({ kind: "error", message: "Soubor je větší než 25 MB." });
        return;
      }
      setFile(f);
      setStatus({ kind: "idle" });
    },
    [onResult, onCheck],
  );

  const onInput = (e: ChangeEvent<HTMLInputElement>) => {
    pickFile(e.target.files?.[0]);
    e.target.value = ""; // umožní vybrat stejný soubor znovu
  };

  const onDrop = (e: DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setDragOver(false);
    pickFile(e.dataTransfer.files?.[0]);
  };

  const run = useCallback(async () => {
    if (!file) return;
    abortRef.current?.abort();
    const ac = new AbortController();
    abortRef.current = ac;
    setStatus({ kind: "loading" });
    setConfirmed(false);
    onResult(null);
    try {
      const result = await convertDxf(file, toParams(form), ac.signal);
      setStatus({ kind: "done", result });
      onResult(result);
    } catch (err) {
      if (ac.signal.aborted) return;
      const message =
        err instanceof ApiError ? err.message : "Server neodpovídá. Běží backend (uvicorn) na portu 8000?";
      setStatus({ kind: "error", message });
    }
  }, [file, form, onResult]);

  const field = (key: keyof FormState, label: string, unit: string, opts?: { auto?: boolean; wide?: boolean; list?: string }) => (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-slate-600 dark:text-slate-300">{label}</span>
      <span className="flex items-center gap-2">
        <input
          type="text"
          inputMode="decimal"
          list={opts?.list}
          value={form[key]}
          placeholder={opts?.auto && auto[key] !== undefined ? `${auto[key]} (auto)` : undefined}
          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
          className={`${opts?.wide ? "w-28" : "w-24"} rounded-md border border-slate-300 bg-white px-2 py-1 text-right
                      tabular-nums dark:border-slate-700 dark:bg-slate-900`}
        />
        <span className="text-slate-500">{unit}</span>
      </span>
    </label>
  );

  const loading = status.kind === "loading";

  return (
    <section className="flex flex-col gap-5" aria-label="Převod DXF na LST">
      <label
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
        className={`flex cursor-pointer flex-col items-center gap-1 rounded-xl border-2 border-dashed px-4 py-8
                    text-center transition-colors focus-within:ring-2 focus-within:ring-blue-500
                    ${
                      dragOver
                        ? "border-blue-500 bg-blue-50 dark:bg-blue-950"
                        : "border-slate-300 hover:border-slate-400 dark:border-slate-700"
                    }`}
      >
        <input type="file" accept=".dxf" className="sr-only" onChange={onInput} />
        <span className="font-medium">{file ? file.name : "Přetáhněte DXF nebo klikněte pro výběr"}</span>
        <span className="text-sm text-slate-500">
          {file ? `${(file.size / 1024).toFixed(0)} kB` : "2D kontura: úsečky, oblouky, kružnice, polylinie"}
        </span>
      </label>

      <fieldset className="flex flex-wrap gap-5" disabled={loading}>
        <legend className="mb-2 text-sm font-semibold">Materiál a tabule</legend>
        {field("thickness", "Tloušťka materiálu", "mm", { list: "known-thickness" })}
        <datalist id="known-thickness">
          {known.map((k) => (
            <option key={k} value={String(k)} />
          ))}
        </datalist>
        {field("quantity", "Počet kusů na tabuli", "ks")}
        {field("sheet_x", "Tabule – délka X", "mm", { wide: true })}
        {field("sheet_y", "Tabule – šířka Y", "mm", { wide: true })}
      </fieldset>

      {techNote !== "" && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900
                      dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200">
          {techNote}
        </p>
      )}

      {issues.length > 0 && (
        <ul aria-label="Kontrola DXF" className="flex flex-col gap-1 text-sm">
          {issues.map((i, k) => (
            <li
              key={k}
              className={`rounded-lg border px-3 py-2 ${
                i.level === "error"
                  ? "border-red-300 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200"
                  : i.level === "warn"
                    ? "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200"
                    : "border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-200"
              }`}
            >
              {i.text}
            </li>
          ))}
        </ul>
      )}

      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={form.optimize_order}
          onChange={(e) => setForm({ ...form, optimize_order: e.target.checked })}
        />
        Optimalizovat pořadí řezání (kratší přejezdy)
      </label>

      <fieldset disabled={loading}>
        <legend className="mb-2 text-sm font-semibold">
          Nájezdy, výjezdy a vzdálenosti <span className="font-normal text-slate-500">(prázdné = automaticky podle tloušťky)</span>
        </legend>
        <div className="flex flex-wrap gap-5">
          {field("pierce_len", "Délka nájezdu (propal)", "mm", { auto: true, wide: true })}
          {field("approach_len", "Přímý přísun", "mm", { auto: true, wide: true })}
          {field("arc_radius", "Poloměr nájezdu", "mm", { auto: true, wide: true })}
          {field("overcut", "Přesah (overcut)", "mm", { auto: true, wide: true })}
          {field("out_arc_radius", "Poloměr výjezdu", "mm", { auto: true, wide: true })}
          {field("margin", "Odsazení od okraje tabule", "mm", { auto: true, wide: true })}
          {field("part_gap", "Mezera mezi kusy", "mm", { auto: true, wide: true })}
        </div>
      </fieldset>

      <button
        type="button"
        onClick={run}
        disabled={!file || loading}
        className="rounded-lg bg-blue-600 px-4 py-2.5 font-medium text-white transition-colors
                   hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {loading ? "Převádím…" : "Převést na LST"}
      </button>

      <div aria-live="polite" className="flex flex-col gap-4">
        {status.kind === "error" && (
          <p role="alert" className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800
                                     dark:border-red-900 dark:bg-red-950 dark:text-red-200">
            {status.message}
          </p>
        )}

        {status.kind === "done" && (
          <Result result={status.result} confirmed={confirmed} onConfirm={setConfirmed} />
        )}
      </div>
    </section>
  );
}

function Result({
  result,
  confirmed,
  onConfirm,
}: {
  result: ConvertResponse;
  confirmed: boolean;
  onConfirm: (v: boolean) => void;
}) {
  const s = result.stats;
  const rows: [string, string][] = [
    ["Počet kusů", `${s.copies} × ${s.contours_per_part} kontur`],
    ["Kontur celkem", `${s.contours} (${s.holes} děr + ${s.outlines} obrysů)`],
    ["Materiál", `${s.thickness_mm} mm, tabule ${s.sheet_x_mm} × ${s.sheet_y_mm} mm`],
    ["Rozměr dílu", `${s.part_w_mm} × ${s.part_h_mm} mm`],
    ["Délka řezu", `${(s.cut_length_mm / 1000).toFixed(2)} m`],
    ["Přejezdy", `${(s.rapid_length_mm / 1000).toFixed(2)} m` + (s.order_gain_mm > 0 ? ` (−${(s.order_gain_mm / 1000).toFixed(2)} m optimalizací)` : "")],
    ["Odhad času", fmtMin(s.est_time_min)],
    ["Program", s.program],
  ];
  return (
    <>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-slate-500">{k}</dt>
            <dd className="text-right tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>

      {result.warnings.length > 0 && (
        <ul className="list-disc space-y-1 rounded-lg border border-amber-300 bg-amber-50 py-2 pl-7 pr-3 text-sm
                       text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200">
          {result.warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      )}

      {!s.tech_matched && (
        <label className="flex items-start gap-2 rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm
                          text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
          <input type="checkbox" checked={confirmed} onChange={(e) => onConfirm(e.target.checked)} className="mt-1" />
          <span>
            Rozumím, že NC program pro {s.thickness_mm} mm neodpovídá postupu TruTops (viz upozornění výše)
            a před pálením ho překontroluji v TruTops.
          </span>
        </label>
      )}

      <button
        type="button"
        onClick={() => downloadLst(result)}
        disabled={!s.tech_matched && !confirmed}
        className="rounded-lg border border-blue-600 px-4 py-2.5 font-medium text-blue-700 transition-colors
                   hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-50
                   dark:text-blue-300 dark:hover:bg-blue-950"
      >
        Stáhnout {result.filename}
      </button>
      <p className="text-xs text-slate-500">
        Před prvním použitím na stroji program vždy zkontrolujte v simulaci.
      </p>
    </>
  );
}
