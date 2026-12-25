import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { ApiError, checkDxf, convertDxf, convertMany, downloadLst, fetchLeadDefaults } from "../api";
import type { CheckIssue, CheckResult, ConvertParams, ConvertResponse, Incoming } from "../types";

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
  repair_gap: string;
  gap_mode: "bridge" | "join";
  corner_loops: boolean;
  rotate_parts: boolean;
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
  repair_gap: "",
  gap_mode: "bridge",
  corner_loops: true,
  rotate_parts: true,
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
    repair_gap: num(f.repair_gap),
    gap_mode: f.gap_mode,
    corner_loops: f.corner_loops,
    rotate_parts: f.rotate_parts,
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
  /** Výkresy ze záložky DXF; přidají se do seznamu stejně jako nahrané soubory, i s tloušťkou a kusy z výkresu. */
  incoming?: Incoming[];
}

export default function DxfConverter({ onResult, onCheck, incoming }: Props) {
  const [files, setFiles] = useState<{ file: File; qty: string; thickness?: number }[]>([]);
  const [active, setActive] = useState(0);
  const file: File | null = files[active]?.file ?? files[0]?.file ?? null;
  const multi = files.length > 1;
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
      checkDxf(file, multi ? { ...toParams(form), quantity: 1 } : toParams(form), ac.signal)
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
  }, [file, multi, form.thickness, form.quantity, form.sheet_x, form.sheet_y, form.margin, form.part_gap, form.repair_gap, form.gap_mode, form.corner_loops, form.rotate_parts]);

  const addFiles = useCallback(
    (list: FileList | File[] | null | undefined, known?: Incoming[]) => {
      const arr = Array.from(list ?? []);
      if (arr.length === 0) return;
      abortRef.current?.abort();
      onResult(null);
      const bad = arr.find((f) => !/\.dxf$/i.test(f.name));
      if (bad) {
        setStatus({ kind: "error", message: `${bad.name}: vyberte soubor ve formátu DXF (.dxf).` });
        return;
      }
      const big = arr.find((f) => f.size > MAX_BYTES);
      if (big) {
        setStatus({ kind: "error", message: `${big.name} je větší než 25 MB.` });
        return;
      }
      setFiles((prev) => {
        const keep = prev.filter((p) => !arr.some((a) => a.name === p.file.name));
        const next = [...keep, ...arr.map((f, i) => ({ file: f, qty: String(known?.[i].qty ?? 1), thickness: known?.[i].thickness }))];
        setActive(next.length - 1);
        return next.slice(0, 30);
      });
      setStatus({ kind: "idle" });
    },
    [onResult],
  );

  useEffect(() => {
    if (!incoming?.length) return;
    addFiles(incoming.map((i) => i.file), incoming);
    const { thickness, qty } = incoming[0];
    setForm((f) => ({ ...f, thickness: thickness ? String(thickness) : f.thickness, quantity: qty ? String(qty) : f.quantity }));
  }, [incoming, addFiles]);

  const removeFile = (k: number) => {
    abortRef.current?.abort();
    onResult(null);
    setFiles((prev) => prev.filter((_, i) => i !== k));
    setActive(0);
    setStatus({ kind: "idle" });
  };

  const onInput = (e: ChangeEvent<HTMLInputElement>) => {
    addFiles(e.target.files);
    e.target.value = ""; // umožní vybrat stejný soubor znovu
  };

  const onDrop = (e: DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setDragOver(false);
    addFiles(e.dataTransfer.files);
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
      const result = multi
        ? await convertMany(
            files.map((f) => ({ file: f.file, qty: Math.max(0, Math.round(num(f.qty) ?? 0)) })),
            { ...toParams(form), quantity: undefined },
            ac.signal,
          )
        : await convertDxf(file, toParams(form), ac.signal);
      setStatus({ kind: "done", result });
      onResult(result);
    } catch (err) {
      if (ac.signal.aborted) return;
      const message =
        err instanceof ApiError ? err.message : "Server neodpovídá. Běží backend (uvicorn) na portu 8000?";
      setStatus({ kind: "error", message });
    }
  }, [file, files, multi, form, onResult]);

  // jen textová pole formuláře (optimize_order je přepínač)
  type TextKey = Exclude<keyof FormState, "optimize_order" | "gap_mode" | "corner_loops" | "rotate_parts">;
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
  const mixed = files.filter((f) => f.thickness !== undefined && f.thickness !== num(form.thickness));
  const tNow = num(form.thickness);
  const sheetNow = `${num(form.sheet_x)}x${num(form.sheet_y)}`;
  const ADV: TextKey[] = ["pierce_len", "approach_len", "arc_radius", "overcut", "out_arc_radius", "margin", "part_gap", "repair_gap"];
  const changed = ADV.filter((k) => form[k].trim() !== "").length + (form.gap_mode !== "bridge" ? 1 : 0) + (form.corner_loops ? 0 : 1) + (form.rotate_parts ? 0 : 1);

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
        <input type="file" accept=".dxf" multiple className="sr-only" onChange={onInput} />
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
          <span className="truncate font-medium">
            {multi ? `${files.length} výkresů DXF` : file ? file.name : "Přetáhněte DXF nebo klikněte"}
          </span>
          <span className="text-sm text-slate-400">
            {file
              ? "kliknutím nebo přetažením přidáte další výkres"
              : "jeden nebo více výkresů najednou (2D: úsečky, oblouky, kružnice)"}
          </span>
        </span>
      </label>

      {multi && (
        <div className="card gap-2">
          <div className="card-title">
            <span className="step">≡</span>Seznam dílů
            <span className="ml-auto text-xs font-normal normal-case tracking-normal text-slate-400">
              celkem {files.reduce((a, f) => a + Math.max(0, Math.round(num(f.qty) ?? 0)), 0)} ks
            </span>
          </div>
          <ul className="flex flex-col gap-1.5">
            {files.map((f, k) => (
              <li
                key={f.file.name}
                className={`flex items-center gap-2 rounded-lg border px-2 py-1.5 ${
                  k === active ? "border-sky-600/70 bg-sky-500/10" : "border-slate-800 bg-slate-950/50"
                }`}
              >
                <button
                  type="button"
                  onClick={() => setActive(k)}
                  className="min-w-0 flex-1 truncate text-left text-sm hover:text-white"
                  title="Zobrazit kontrolu výkresu"
                >
                  {f.file.name}
                </button>
                <span className="field-box w-20">
                  <input
                    type="text"
                    inputMode="numeric"
                    aria-label={`Počet kusů ${f.file.name}`}
                    value={f.qty}
                    disabled={loading}
                    onChange={(e) => {
                      const v = e.target.value;
                      setFiles((prev) => prev.map((p, i) => (i === k ? { ...p, qty: v } : p)));
                    }}
                  />
                  <span className="field-unit">ks</span>
                </span>
                <button
                  type="button"
                  onClick={() => removeFile(k)}
                  disabled={loading}
                  aria-label={`Odebrat ${f.file.name}`}
                  className="grid h-8 w-8 place-items-center rounded-md text-slate-400 hover:bg-slate-800 hover:text-red-300"
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
          <p className="text-xs text-slate-500">
            Všechny díly se rozloží na jednu tabuli do jednoho LST. Co se nevejde, se vynechá a aplikace napíše kolik.
            Kliknutím na název zobrazíte kontrolu výkresu.
          </p>
        </div>
      )}

      {mixed.length > 0 && (
        <p role="alert" className="rounded-lg border border-amber-700/60 bg-amber-950/60 px-3 py-2 text-sm text-amber-200">
          Podle výkresu je z jiné tloušťky: {mixed.map((f) => `${f.file.name} (${String(f.thickness).replace(".", ",")} mm)`).join(", ")}.
          Odeberte tyto díly, nebo opravte tloušťku.
        </p>
      )}

      <fieldset className="card" disabled={loading}>
        <legend className="sr-only">Tloušťka a počet kusů</legend>
        <div className="card-title"><span className="step">1</span>Tloušťka a počet kusů</div>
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
        <div className="grid grid-cols-2 gap-2.5">
          {field("thickness", "Jiná tloušťka", "mm")}
          {multi ? (
            <div className="flex flex-col justify-end gap-1 text-sm">
              <span className="text-slate-400">Počet kusů</span>
              <span className="rounded-lg border border-dashed border-slate-700 px-2.5 py-1.5 text-slate-400">v seznamu dílů</span>
            </div>
          ) : (
            field("quantity", "Počet kusů", "ks")
          )}
        </div>
        {tNow !== undefined && known.length > 0 && !known.includes(tNow) && (
          <span className="text-xs text-amber-300">Tloušťka mimo ověřené tabulky.</span>
        )}
      </fieldset>

      <fieldset className="card" disabled={loading}>
        <legend className="sr-only">Formát tabule</legend>
        <div className="card-title"><span className="step">2</span>Formát tabule</div>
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
        <div className="grid grid-cols-2 gap-2.5">
          {field("sheet_x", "Délka X", "mm")}
          {field("sheet_y", "Šířka Y", "mm")}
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
            {field("repair_gap", "Opravit mezery do", "mm", { auto: true })}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="text-slate-400">Mezery v kresbě nad 0,1 mm</span>
            <div className="segmented" role="group" aria-label="Mezery v kresbě">
              <button type="button" aria-pressed={form.gap_mode === "bridge"}
                      onClick={() => setForm({ ...form, gap_mode: "bridge", corner_loops: true, rotate_parts: true })}>můstky</button>
              <button type="button" aria-pressed={form.gap_mode === "join"}
                      onClick={() => setForm({ ...form, gap_mode: "join" })}>spojit</button>
            </div>
          </div>
          <p className="-mt-1 text-xs text-slate-500">
            Můstky: mezera zůstane nepropálená, úseky mezi ní se pálí zvlášť. Spojit: mezera se propálí rovnou čarou.
          </p>
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="text-slate-400">Otáčet díly o 90°</span>
            <div className="segmented" role="group" aria-label="Otáčet díly">
              <button type="button" aria-pressed={form.rotate_parts}
                      onClick={() => setForm({ ...form, rotate_parts: true })}>ano</button>
              <button type="button" aria-pressed={!form.rotate_parts}
                      onClick={() => setForm({ ...form, rotate_parts: false })}>ne</button>
            </div>
          </div>
          <p className="-mt-1 text-xs text-slate-500">
            Díl se otočí, jen když se tak na tabuli vejde víc kusů nebo zabere méně místa. Vypněte, když záleží na směru válcování.
          </p>
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="text-slate-400">Smyčky na rozích (od 8 mm)</span>
            <div className="segmented" role="group" aria-label="Smyčky na rozích">
              <button type="button" aria-pressed={form.corner_loops}
                      onClick={() => setForm({ ...form, corner_loops: true })}>ano</button>
              <button type="button" aria-pressed={!form.corner_loops}
                      onClick={() => setForm({ ...form, corner_loops: false })}>ne</button>
            </div>
          </div>
          <p className="-mt-1 text-xs text-slate-500">
            Jako TruTops: na pravoúhlém vnějším rohu laser objede malou smyčku v odpadu, aby se roh nepřepálil.
          </p>
          {changed > 0 && (
            <button
              type="button"
              className="self-start text-xs text-sky-300 underline-offset-2 hover:underline"
              onClick={() => setForm({ ...form, ...Object.fromEntries(ADV.map((k) => [k, ""])), gap_mode: "bridge" })}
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
  const [openOk, setOpenOk] = useState(false);
  const many = s.files && s.files.length > 1;
  const rows: [string, string][] = [
    many
      ? ["Počet kusů", `${s.copies} z ${s.requested ?? s.copies} ks (${s.files!.length} dílů)`]
      : ["Počet kusů", `${s.copies} × ${s.contours_per_part} kontur`],
    ["Kontur celkem", `${s.contours} (${s.holes} děr + ${s.outlines} obrysů)`],
    ["Materiál", `${s.thickness_mm} mm, tabule ${s.sheet_x_mm} × ${s.sheet_y_mm} mm`],
    ...(many ? [] : [["Rozměr dílu", `${s.part_w_mm} × ${s.part_h_mm} mm`] as [string, string]]),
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

      {many && (
        <table className="w-full overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60 text-sm">
          <thead className="text-left text-xs text-slate-400">
            <tr>
              <th className="px-3 py-1.5 font-normal">Díl</th>
              <th className="px-3 py-1.5 text-right font-normal">Na tabuli</th>
            </tr>
          </thead>
          <tbody>
            {s.files!.map((f) => (
              <tr key={f.name} className="border-t border-slate-800">
                <td className="break-all px-3 py-1.5">{f.name}</td>
                <td className={`px-3 py-1.5 text-right tabular-nums ${f.placed < f.requested ? "text-amber-300" : ""}`}>
                  {f.placed}/{f.requested} ks
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {result.warnings.length > 0 && (
        <ul className="list-disc space-y-1 rounded-lg border border-amber-700/60 bg-amber-950/60 py-2 pl-7 pr-3 text-sm
                       text-amber-200">
          {result.warnings.slice(0, 6).map((w, i) => (
            <li key={i}>{w}</li>
          ))}
          {result.warnings.length > 6 && (
            <li className="list-none -ml-4">
              <details>
                <summary className="cursor-pointer text-amber-300 underline-offset-2 hover:underline">
                  … a dalších {result.warnings.length - 6} upozornění
                </summary>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  {result.warnings.slice(6).map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </details>
            </li>
          )}
        </ul>
      )}

      {(s.open_chains ?? 0) > 0 && (
        <label className="flex items-start gap-2 rounded-lg border border-red-800/70 bg-red-950/70 px-3 py-2 text-sm text-red-200">
          <input type="checkbox" checked={openOk} onChange={(e) => setOpenOk(e.target.checked)} className="mt-1 accent-sky-500" />
          <span>
            Rozumím, že {s.open_chains} otevřených řetězců z výkresu se nepálí a v programu chybí (červeně v kontrole DXF).
          </span>
        </label>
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
        disabled={(!s.tech_matched && !confirmed) || ((s.open_chains ?? 0) > 0 && !openOk)}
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
