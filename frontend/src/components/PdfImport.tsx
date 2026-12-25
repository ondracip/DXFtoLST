import { useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { ApiError, readPdf } from "../api";
import { fromLoops, safeName } from "../dxfgen";
import type { Drawing } from "../dxfgen";
import type { PdfPart, PdfResult } from "../types";
import DxfOutput from "./DxfOutput";
import { toPath } from "./DrawingPreview";

export interface PdfState {
  file: string;
  result: PdfResult;
  index: number;
  width: string;       // skutečná šířka dílu [mm]; určuje měřítko
}

const num = (s: string) => parseFloat(s.trim().replace(",", "."));
const nf = new Intl.NumberFormat("cs-CZ", { maximumFractionDigits: 2 });
const show = (n: number) => String(Math.round(n * 100) / 100).replace(".", ",");

export function pdfDrawing(s: PdfState | null): Drawing | null {
  if (!s) return null;
  const part = s.result.parts[s.index];
  const w = num(s.width);
  if (!(w > 0) || w > 10000) return null;
  return fromLoops(part.outer, part.inner, w / part.w, safeName(s.file.replace(/\.pdf$/i, "")) || "DIL");
}

interface Props {
  state: PdfState | null;
  drawing: Drawing | null;
  name: string;
  onState: (s: PdfState | null) => void;
  onName: (n: string) => void;
  onUse: (file: File) => void;
}

function Thumb({ part }: { part: PdfPart }) {
  const pad = Math.max(part.w, part.h) * 0.06;
  return (
    <svg viewBox={`${part.x - pad} ${-(part.y + part.h) - pad} ${part.w + 2 * pad} ${part.h + 2 * pad}`} className="h-16 w-full" aria-hidden="true">
      <path d={toPath(part.outer) + part.inner.map(toPath).join("")} fill="rgba(148,163,184,0.18)" fillRule="evenodd"
            stroke="currentColor" strokeWidth="1.2" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** Načtení výkresu PDF z CADu: výběr dílu, kontrola měřítka a děr, výstup do DXF. */
export default function PdfImport({ state, drawing, name, onState, onName, onUse }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);
  const [all, setAll] = useState(false);

  const pick = (s: { file: string; result: PdfResult }, index: number) => {
    const p = s.result.parts[index];
    onState({ ...s, index, width: show(p.w * (s.result.scale ?? 1)) });
  };

  const load = async (f: File | undefined) => {
    if (!f) return;
    setError("");
    if (/\.(jpe?g|png|bmp|tiff?|webp|heic)$/i.test(f.name)) {
      setError("Obrázky aplikace nečte. Pošlete výkres do projektu, kde vám z něj DXF připravím, nebo díl popište textem.");
      return;
    }
    if (!/\.pdf$/i.test(f.name)) {
      setError("Vyberte soubor PDF.");
      return;
    }
    if (f.size > 25 * 1024 * 1024) {
      setError("Soubor je větší než 25 MB.");
      return;
    }
    setBusy(true);
    try {
      const result = await readPdf(f);
      setAll(false);
      onName("");
      pick({ file: f.name, result }, 0);
    } catch (err) {
      onState(null);
      setError(err instanceof ApiError ? err.message : "Server neodpovídá. Zkuste to za chvíli znovu.");
    } finally {
      setBusy(false);
    }
  };

  const part = state?.result.parts[state.index];
  const k = state && part ? num(state.width) / part.w : NaN;
  const parts = state?.result.parts ?? [];
  const visible = all ? parts : parts.slice(0, 6);
  const holes = new Map<string, number>();
  if (part && k > 0)
    for (const l of part.inner) {
      const key = l[0].t === "circle" ? `Ø ${nf.format(2 * l[0].r * k)}` : "jiný otvor";
      holes.set(key, (holes.get(key) ?? 0) + 1);
    }

  return (
    <section className="flex flex-col gap-4" aria-label="DXF z výkresu PDF">
      <label
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e: DragEvent) => { e.preventDefault(); setOver(false); void load(e.dataTransfer.files[0]); }}
        className={`flex cursor-pointer flex-col rounded-xl border-2 border-dashed px-4 py-4 transition focus-within:ring-2
                    focus-within:ring-sky-500 ${over ? "border-sky-400 bg-sky-500/10" : "border-slate-700 hover:border-slate-500"}`}
      >
        <input type="file" accept=".pdf" className="sr-only" disabled={busy}
               onChange={(e: ChangeEvent<HTMLInputElement>) => { void load(e.target.files?.[0]); e.target.value = ""; }} />
        <span className="truncate font-medium">{busy ? "Čtu výkres…" : state ? state.file : "Přetáhněte PDF nebo klikněte"}</span>
        <span className="text-sm text-slate-400">výkres uložený do PDF přímo z CADu, ne sken ani fotka</span>
      </label>
      {error && (
        <p role="alert" className="rounded-lg border border-red-800/70 bg-red-950/70 px-3 py-2 text-sm text-red-200">{error}</p>
      )}

      {state && part && (
        <>
          <div className="card">
            <div className="card-title"><span className="step">1</span>Který díl z výkresu</div>
            <div className="grid grid-cols-3 gap-1.5" role="group" aria-label="Díly ve výkresu">
              {visible.map((p, i) => (
                <button key={i} type="button" aria-pressed={i === state.index} onClick={() => pick(state, i)}
                        className={`chip flex flex-col items-center !p-1.5 !text-xs ${i === state.index ? "chip-on" : ""}`}>
                  <Thumb part={p} />
                  {p.table ? "razítko" : `${p.inner.length} otv.`}{state.result.pages > 1 ? `, str. ${p.page}` : ""}
                </button>
              ))}
            </div>
            {parts.length > visible.length && (
              <button type="button" onClick={() => setAll(true)} className="self-start text-xs text-sky-300 hover:underline">
                Ukázat všech {parts.length}
              </button>
            )}
          </div>

          <div className="card">
            <div className="card-title"><span className="step">2</span>Skutečný rozměr</div>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-slate-400">Šířka dílu (vodorovně)</span>
              <span className="field-box">
                <input type="text" inputMode="decimal" value={state.width} onChange={(e) => onState({ ...state, width: e.target.value })} />
                <span className="field-unit">mm</span>
              </span>
            </label>
            <p className={`text-xs ${state.result.scale ? "text-slate-400" : "text-amber-200"}`}>
              {state.result.scale
                ? `Měřítko ${state.result.scale >= 1 ? `1:${nf.format(state.result.scale)}` : `${nf.format(1 / state.result.scale)}:1`} je z výkresu. Porovnejte šířku s kótou, a když nesedí, přepište ji.`
                : "Měřítko jsem ve výkresu nenašel. Přepište šířku podle kóty, ostatní rozměry se přepočtou."}
            </p>
            {holes.size > 0 && (
              <p className="text-sm">Otvory: {[...holes].map(([d, n]) => `${n}× ${d}`).join(", ")}</p>
            )}
            <p className="text-xs text-slate-400">Průměry porovnejte s kótami, PDF má čáry mírně zaokrouhlené.</p>
          </div>
          {!drawing && <p role="alert" className="text-sm text-red-300">Zadejte skutečnou šířku dílu v mm.</p>}
          <DxfOutput drawing={drawing} name={name} onName={onName} onUse={onUse} />
        </>
      )}
    </section>
  );
}
