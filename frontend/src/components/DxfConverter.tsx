import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { ApiError, checkDxf, convertDxf, downloadLst, fetchLeadDefaults } from "../api";
import type { CheckIssue, CheckResult, ConvertParams, ConvertResponse } from "../types";

const MAX_BYTES = 25 * 1024 * 1024; // shodně s backendem

// běžné formáty tabulí (mm) pro rychlou volbu; jiný rozměr jde zadat ručně
const SHEETS: [number, number][] = [
  [2500, 1250],
  [3000, 1500],
  [3650, 1500],
  [4000, 2000],
];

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

  // jen textová pole formuláře (optimize_order je přepínač)
  type TextKey = Exclude<keyof FormState, "optimize_order">;
  const field = (key: TextKey, label: string, unit: string, opts?: { auto?: boolean; className?: string }) => (
    <label className={`flex min-w-0 flex-col gap-1 text-sm ${opts?.className ?? ""}`}>
      <span className="truncate text-slate-400">{label}</span>
      <span className="field-box">
        <input
          type="text"
          inputMode="decimal"
          value={form[key]}
          placeholder={opts?.auto && auto[key] !== undefined ? `${auto[key]} auto` : undefined}
          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
        />
        <span className="field-unit">{unit}</span>
      </span>
    </label>
  );

  const loading = status.kind === "loading";
  const tNow = num(form.thickness);
  const sheetNow = `${num(form.sheet_x)}x${num(form.sheet_y)}`;
  const ADV: TextKey[] = ["pierce_len", "approach_len", "arc_radius", "overcut", "out_arc_radius", "margin", "part_gap"];
  const changed = ADV.filter((k) => form[k].trim() !== "").length;

  return (
    <section className="flex flex-col gap-4" aria-label="Převod DXF na LST">
      <label
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
        className={`group flex cursor-pointer items-center gap-3 rounded-xl border-2 border-dashed px-4 py-4
                    transition focus-within:ring-2 focus-within:ring-sky-500
                    ${
                      dragOver
                        ? "border-sky-400 bg-sky-500/10"
                        : file
                          ? "border-sky-700/70 bg-sky-500/5 hover:border-sky-500"
                          : "border-slate-700 hover:border-slate-500 hover:bg-slate-900/50"
                    }`}
      >
        <input type="file" accept=".dxf" className="sr-only" onChange={onInput} />
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-lg bg-slate-800 text-sky-300 group-hover:bg-slate-700">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
               strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            {file ? (
              <>
                <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
                <path d="M14 3v5h5M9 14l2 2 4-4" />
              </>
            ) : (
              <path d="M12 16V4m0 0-4 4m4-4 4 4M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />
            )}
          </svg>
        </span>
        <span className="flex min-w-0 flex-col">
          <span className="truncate font-medium">{file ? file.name : "Přetáhněte DXF nebo klikněte"}</span>
          <span className="text-sm text-slate-400">
            {file ? `${(file.size / 1024).toFixed(0)} kB · kliknutím vyberete jiný` : "2D kontura: úsečky, oblouky, kružnice, polylinie"}
          </span>
        </span>
      </label>

      <fieldset className="card" disabled={loading}>
        <legend className="sr-only">Materiál</legend>
        <div className="card-title"><span className="step">1</span>Tloušťka materiálu</div>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Rychlá volba tloušťky">
          {known.map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={tNow === k}
              onClick={() => setForm({ ...form, thickness: String(k) })}
              className={`chip min-w-[2.75rem] ${tNow === k ? "chip-on" : ""}`}
            >
              {k}
            </button>
          ))}
        </div>
        <div className="flex items-end gap-3">
          {field("thickness", "Jiná tloušťka", "mm", { className: "w-32" })}
          {tNow !== undefined && known.length > 0 && !known.includes(tNow) && (
            <span className="pb-2 text-xs text-amber-300">mimo ověřené tabulky</span>
          )}
        </div>
      </fieldset>

      <fieldset className="card" disabled={loading}>
        <legend className="sr-only">Tabule a kusy</legend>
        <div className="card-title"><span className="step">2</span>Tabule a počet kusů</div>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Formát tabule">
          {SHEETS.map(([x, y]) => (
            <button
              key={`${x}x${y}`}
              type="button"
              aria-pressed={sheetNow === `${x}x${y}`}
              onClick={() => setForm({ ...form, sheet_x: String(x), sheet_y: String(y) })}
              className={`chip ${sheetNow === `${x}x${y}` ? "chip-on" : ""}`}
            >
              {x} × {y}
            </button>
          ))}
        </div>
        <div className="grid grid-cols-[1fr_1fr_5rem] gap-2">
          {field("sheet_x", "Délka X", "mm")}
          {field("sheet_y", "Šířka Y", "mm")}
          {field("quantity", "Kusů", "ks")}
        </div>
      </fieldset>

      {techNote !== "" && (
        <p className="rounded-lg border border-amber-700/60 bg-amber-950/60 px-3 py-2 text-sm text-amber-200">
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
                  ? "border-red-800/70 bg-red-950/70 text-red-200"
                  : i.level === "warn"
                    ? "border-amber-700/60 bg-amber-950/60 text-amber-200"
                    : "border-emerald-800/60 bg-emerald-950/60 text-emerald-200"
              }`}
            >
              {i.text}
            </li>
          ))}
        </ul>
      )}

      <details className="card gap-0" open={changed > 0 || undefined}>
        <summary className="flex cursor-pointer items-center gap-2">
          <span className="card-title"><span className="step">3</span>Nájezdy a vzdálenosti</span>
          <span className={`ml-auto whitespace-nowrap rounded-full px-2 py-0.5 text-xs ${changed ? "bg-amber-500/15 text-amber-300" : "bg-slate-800 text-slate-400"}`}>
            {changed ? `upraveno ${changed}` : "auto"}
          </span>
          <svg className="chev h-4 w-4 shrink-0 text-slate-400 transition" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
            <path d="M5.3 7.3a1 1 0 0 1 1.4 0L10 10.6l3.3-3.3a1 1 0 1 1 1.4 1.4l-4 4a1 1 0 0 1-1.4 0l-4-4a1 1 0 0 1 0-1.4z" />
          </svg>
        </summary>
        <fieldset disabled={loading} className="mt-3 flex flex-col gap-3">
          <legend className="sr-only">Nájezdy, výjezdy a vzdálenosti</legend>
          <p className="text-xs text-slate-500">Prázdné pole = hodnota z tabulky pro danou tloušťku (šedě).</p>
          <div className="grid grid-cols-2 gap-2.5">
            {field("pierce_len", "Délka nájezdu", "mm", { auto: true })}
            {field("approach_len", "Přímý přísun", "mm", { auto: true })}
            {field("arc_radius", "Poloměr nájezdu", "mm", { auto: true })}
            {field("out_arc_radius", "Poloměr výjezdu", "mm", { auto: true })}
            {field("overcut", "Přesah", "mm", { auto: true })}
            {field("margin", "Okraj tabule", "mm", { auto: true })}
            {field("part_gap", "Mezera mezi kusy", "mm", { auto: true })}
          </div>
          {changed > 0 && (
            <button
              type="button"
              className="self-start text-xs text-sky-300 underline-offset-2 hover:underline"
              onClick={() => setForm({ ...form, ...Object.fromEntries(ADV.map((k) => [k, ""])) })}
            >
              Vrátit vše na automatické hodnoty
            </button>
          )}
        </fieldset>
      </details>

      <div className="flex items-center justify-between gap-3 px-1 text-sm">
        <span id="opt-label" className="text-slate-300">
          Optimalizovat pořadí řezání <span className="text-slate-500">(kratší přejezdy)</span>
        </span>
        <button
          type="button"
          role="switch"
          aria-checked={form.optimize_order}
          aria-labelledby="opt-label"
          onClick={() => setForm({ ...form, optimize_order: !form.optimize_order })}
          className="switch"
        >
          <span />
        </button>
      </div>

      <button type="button" onClick={run} disabled={!file || loading} className="btn-primary">
        {loading ? (
          <span className="inline-flex items-center gap-2">
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            Převádím…
          </span>
        ) : (
          "Převést na LST"
        )}
      </button>

      <div aria-live="polite" className="flex flex-col gap-4">
        {status.kind === "error" && (
          <p role="alert" className="rounded-lg border border-red-800/70 bg-red-950/70 px-3 py-2 text-sm text-red-200">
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
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-slate-400">{k}</dt>
            <dd className="text-right tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>

      {result.warnings.length > 0 && (
        <ul className="list-disc space-y-1 rounded-lg border border-amber-700/60 bg-amber-950/60 py-2 pl-7 pr-3 text-sm
                       text-amber-200">
          {result.warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      )}

      {!s.tech_matched && (
        <label className="flex items-start gap-2 rounded-lg border border-red-800/70 bg-red-950/70 px-3 py-2 text-sm text-red-200">
          <input type="checkbox" checked={confirmed} onChange={(e) => onConfirm(e.target.checked)} className="mt-1 accent-sky-500" />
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
        className="btn-ghost"
      >
        Stáhnout {result.filename}
      </button>
      <p className="text-xs text-slate-500">
        Před prvním použitím na stroji program vždy zkontrolujte v simulaci.
      </p>
    </>
  );
}
