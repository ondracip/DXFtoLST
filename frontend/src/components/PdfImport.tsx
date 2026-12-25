import { useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { ApiError, readPdf } from "../api";
import { fromLoops, safeName, toDxf } from "../dxfgen";
import type { Drawing } from "../dxfgen";
import type { Incoming, PdfPart, PdfResult } from "../types";
import { zipFiles } from "../zip";
import DxfOutput, { saveBlob } from "./DxfOutput";
import { toPath } from "./DrawingPreview";

export interface PdfState {
  file: string;
  result: PdfResult;
  index: number;
  width: string;       // skutečná šířka dílu [mm]; určuje měřítko
  name: string;        // název výkresu, prázdné = podle souboru
}

const num = (s: string) => parseFloat(s.trim().replace(",", "."));
const nf = new Intl.NumberFormat("cs-CZ", { maximumFractionDigits: 2 });
const show = (n: number) => String(Math.round(n * 100) / 100).replace(".", ",");
const pick = (s: Pick<PdfState, "file" | "result" | "name">, index: number): PdfState => {
  const p = s.result.parts[index];
  return { file: s.file, result: s.result, name: s.name, index, width: show(p.w * (p.scale ?? 1)) };
};

export function pdfDrawing(s: PdfState): Drawing | null {
  const part = s.result.parts[s.index];
  const w = num(s.width);
  if (!(w > 0) || w > 10000) return null;
  return fromLoops(part.outer, part.inner, w / part.w, safeName(s.file.replace(/\.pdf$/i, "")) || "DIL");
}

const labelText = ({ label }: PdfPart) =>
  [label.thickness && `${nf.format(label.thickness)} mm`, label.material, label.quantity && `${label.quantity} ks`].filter(Boolean).join(", ");

interface Props {
  items: PdfState[];
  drawings: (Drawing | null)[];   // výkres ke každé položce items
  active: number;
  onItems: (update: (prev: PdfState[]) => PdfState[]) => void;
  onActive: (i: number) => void;
  onUse: (items: Incoming[]) => void;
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

/** Načtení výkresů PDF z CADu: výběr dílu, kontrola měřítka a děr, výstup do DXF (i pro více výkresů najednou). */
export default function PdfImport({ items, drawings, active, onItems, onActive, onUse }: Props) {
  const [busy, setBusy] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const [over, setOver] = useState(false);
  const [all, setAll] = useState(false);

  const load = async (list: FileList | null) => {
    const files = Array.from(list ?? []);
    if (busy || files.length === 0) return;
    const bad: string[] = [];
    const loaded: PdfState[] = [];
    setErrors([]);
    for (const [i, f] of files.entries()) {
      if (/\.(jpe?g|png|bmp|tiff?|webp|heic)$/i.test(f.name)) {
        bad.push(`${f.name}: obrázky aplikace nečte. Pošlete výkres do projektu, kde vám z něj DXF připravím, nebo díl popište textem.`);
      } else if (!/\.pdf$/i.test(f.name)) {
        bad.push(`${f.name}: vyberte soubor PDF.`);
      } else if (f.size > 25 * 1024 * 1024) {
        bad.push(`${f.name}: soubor je větší než 25 MB.`);
      } else {
        setBusy(files.length > 1 ? `Čtu výkres ${i + 1} z ${files.length}…` : "Čtu výkres…");
        try {
          loaded.push(pick({ file: f.name, result: await readPdf(f), name: "" }, 0));
        } catch (err) {
          bad.push(`${f.name}: ${err instanceof ApiError ? err.message : "Server neodpovídá. Zkuste to za chvíli znovu."}`);
        }
      }
    }
    setBusy("");
    setErrors(bad);
    if (loaded.length === 0) return;
    const keep = items.filter((p) => !loaded.some((n) => n.file === p.file));   // stejný soubor znovu = nahradit
    onItems(() => [...keep, ...loaded]);
    onActive(keep.length);
    setAll(false);
  };

  const state = items[active];
  const drawing = drawings[active] ?? null;
  const part = state?.result.parts[state.index];
  const change = (s: PdfState) => onItems((prev) => prev.map((p, i) => (i === active ? s : p)));
  const remove = (i: number) => {
    onItems((prev) => prev.filter((_, j) => j !== i));
    onActive(Math.max(0, active > i || active === items.length - 1 ? active - 1 : active));
  };

  const k = state && part ? num(state.width) / part.w : NaN;
  const parts = state?.result.parts ?? [];
  const visible = all ? parts : parts.slice(0, 6);
  const holes = new Map<string, number>();
  if (part && k > 0)
    for (const l of part.inner) {
      const key = l[0].t === "circle" ? `Ø ${nf.format(2 * l[0].r * k)}` : "jiný otvor";
      holes.set(key, (holes.get(key) ?? 0) + 1);
    }

  // hotové výkresy; stejné názvy dostanou číslo, aby se v ZIPu ani v převodu nepřepsaly
  const used = new Set<string>();
  const ready = items.flatMap((s, i) => {
    const d = drawings[i];
    if (!d) return [];
    const base = safeName(s.name) || d.name;
    let name = base;
    for (let n = 2; used.has(name.toLowerCase()); n++) name = `${base}_${n}`;
    used.add(name.toLowerCase());
    return [{ i, name: `${name}.dxf`, d, label: s.result.parts[s.index].label }];
  });
  const pass = (r: (typeof ready)[number], file = new File([toDxf(r.d)], r.name, { type: "application/dxf" })): Incoming => ({
    file, qty: r.label.quantity ?? undefined, thickness: r.label.thickness ?? undefined,
  });
  const bulk = ready.filter((r) => !items[r.i].result.views);   // ohýbané díly nejsou rozvin, hromadně je nevydávat
  // na jednu tabuli patří jen díly stejné tloušťky jako právě vybraný
  const t = part?.label.thickness;
  const same = t ? ready.filter((r) => r.label.thickness === t) : [];

  return (
    <section className="flex flex-col gap-4" aria-label="DXF z výkresu PDF">
      <label
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e: DragEvent) => { e.preventDefault(); setOver(false); void load(e.dataTransfer.files); }}
        className={`flex cursor-pointer flex-col rounded-xl border-2 border-dashed px-4 py-4 transition focus-within:ring-2
                    focus-within:ring-sky-500 ${over ? "border-sky-400 bg-sky-500/10" : "border-slate-700 hover:border-slate-500"}`}
      >
        <input type="file" accept=".pdf" multiple className="sr-only" disabled={busy !== ""}
               onChange={(e: ChangeEvent<HTMLInputElement>) => { void load(e.target.files); e.target.value = ""; }} />
        <span className="truncate font-medium" aria-live="polite">
          {busy || (items.length ? "Přidat další výkresy PDF" : "Přetáhněte PDF nebo klikněte")}
        </span>
        <span className="text-sm text-slate-400">jeden nebo více výkresů uložených do PDF přímo z CADu, ne sken ani fotka</span>
      </label>
      {errors.length > 0 && (
        <ul role="alert" className="space-y-1 rounded-lg border border-red-800/70 bg-red-950/70 px-3 py-2 text-sm text-red-200">
          {errors.map((e) => <li key={e}>{e}</li>)}
        </ul>
      )}

      {items.length > 1 && (
        <div className="card">
          <div className="card-title">Výkresy ({items.length})</div>
          <ul className="flex max-h-72 flex-col gap-1.5 overflow-y-auto">
            {items.map((s, i) => {
              const p = s.result.parts[s.index];
              const d = drawings[i];
              const sure = !s.result.views && p.checked[1] > 0 && p.checked[0] === p.checked[1];
              return (
                <li key={s.file} className={`flex items-center gap-1 rounded-lg border ${i === active ? "border-sky-600/70 bg-sky-500/10" : "border-slate-800"}`}>
                  <button type="button" aria-pressed={i === active} onClick={() => { onActive(i); setAll(false); }}
                          className="min-w-0 flex-1 px-2.5 py-1.5 text-left text-sm">
                    <span className="block truncate font-medium">{s.file.replace(/\.pdf$/i, "")}</span>
                    <span className={`block truncate text-xs ${d && sure ? "text-slate-400" : "text-amber-200"}`}>
                      {d?.box ? `${nf.format(d.box.w)} × ${nf.format(d.box.h)}` : "chybí šířka"}
                      {labelText(p) && ` · ${labelText(p)}`}
                      {!sure && " · zkontrolujte rozměr"}
                    </span>
                  </button>
                  <button type="button" onClick={() => remove(i)} aria-label={`Odebrat ${s.file}`}
                          className="grid h-9 w-9 shrink-0 place-items-center rounded-md text-slate-400 hover:bg-slate-800 hover:text-red-300">
                    ×
                  </button>
                </li>
              );
            })}
          </ul>
          <button type="button" className="btn-ghost" disabled={bulk.length === 0}
                  onClick={() => saveBlob(zipFiles(bulk.map((r) => ({ name: r.name, text: toDxf(r.d) }))), "vykresy-dxf.zip")}>
            Stáhnout všechna DXF ({bulk.length})
          </button>
          {same.length > 1 && (
            <button type="button" className="btn-ghost" onClick={() => onUse(same.map((r) => pass(r)))}>
              Převést na LST všechny díly {nf.format(t!)} mm ({same.length})
            </button>
          )}
        </div>
      )}

      {state && part && (
        <>
          <div className="card">
            <div className="card-title"><span className="step">1</span>Který díl z výkresu</div>
            <p className="-mt-1 truncate text-xs text-slate-400">{state.file}</p>
            <div className="grid grid-cols-3 gap-1.5" role="group" aria-label="Díly ve výkresu">
              {visible.map((p, i) => (
                <button key={i} type="button" aria-pressed={i === state.index} onClick={() => change(pick(state, i))}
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
            {state.result.views && (
              <p className="text-sm text-amber-200">
                Výkres má více detailů a řezů, nejspíš jde o ohýbaný díl. Rozvin z něj aplikace neudělá, pošlete model STP do projektu.
              </p>
            )}
            {labelText(part) && <p className="text-sm">Podle popisku: {labelText(part)}</p>}
          </div>

          <div className="card">
            <div className="card-title"><span className="step">2</span>Skutečný rozměr</div>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-slate-400">Šířka dílu (vodorovně)</span>
              <span className="field-box">
                <input type="text" inputMode="decimal" value={state.width} onChange={(e) => change({ ...state, width: e.target.value })} />
                <span className="field-unit">mm</span>
              </span>
            </label>
            <ScaleNote part={part} />
            {holes.size > 0 && (
              <p className="text-sm">Otvory: {[...holes].map(([d, n]) => `${n}× ${d}`).join(", ")}</p>
            )}
            <p className="text-xs text-slate-400">Průměry porovnejte s kótami, PDF má čáry mírně zaokrouhlené.</p>
          </div>
          {!drawing && <p role="alert" className="text-sm text-red-300">Zadejte skutečnou šířku dílu v mm.</p>}
          <DxfOutput drawing={drawing} name={state.name} onName={(name) => change({ ...state, name })}
                     onUse={(file) => onUse([pass(ready.find((r) => r.i === active)!, file)])} />
        </>
      )}
    </section>
  );
}

function ScaleNote({ part }: { part: PdfPart }) {
  const [agree, read] = part.checked;
  if (!part.scale)
    return <p className="text-xs text-amber-200">Měřítko jsem ve výkresu nenašel. Přepište šířku podle kóty, ostatní rozměry se přepočtou.</p>;
  if (read > 0 && agree === read)
    return <p className="text-xs text-emerald-300">Všechny přečtené kóty ({read}) souhlasí s kresbou.</p>;
  if (read > 0)
    return <p className="text-xs text-amber-200">S kresbou souhlasí {agree} z {read} přečtených kót. Porovnejte rozměry s výkresem.</p>;
  return (
    <p className="text-xs text-slate-400">
      Měřítko {part.scale >= 1 ? `1:${nf.format(part.scale)}` : `${nf.format(1 / part.scale)}:1`} je z razítka. Porovnejte šířku
      s kótou, a když nesedí, přepište ji.
    </p>
  );
}
