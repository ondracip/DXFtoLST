import { useMemo, useState } from "react";
import { FEATURES, SHAPES, newFeature } from "../dxfgen";
import type { Draft, Drawing, FeatureKind, FieldDef, ShapeKind } from "../dxfgen";
import DxfOutput from "./DxfOutput";
import { EXAMPLES, parseText } from "../textparse";

interface Props {
  kind: ShapeKind;
  draft: Draft;
  drawing: Drawing;
  name: string;
  selected: number | null;
  onKind: (k: ShapeKind) => void;
  onDraft: (d: Draft) => void;
  onName: (n: string) => void;
  onSelect: (i: number | null) => void;
  /** Popis textem vyplní tvar i rozměry najednou. */
  onParsed: (k: ShapeKind, d: Draft) => void;
  /** Předá hotový výkres záložce s převodem na LST. */
  onUse: (file: File) => void;
}

/** Obrázek tvaru do tlačítka (viewBox 0 0 24 24). */
const ICONS: Record<ShapeKind, string> = {
  rect: "M3 6h18v12H3z",
  circle: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z",
  l: "M4 3h6v12h10v6H4z",
  u: "M3 4h5v11h8V4h5v16H3z",
  tri: "M6 21 4 19V4h2l15 15v2z",
  trap: "M7 6h10l4 12H3z",
  oval: "M8 7h8a5 5 0 0 1 0 10H8A5 5 0 0 1 8 7z",
  ngon: "M7 3.3h10L22 12l-5 8.7H7L2 12z",
};

function Fields({ fields, values, onChange, hints }: {
  fields: FieldDef[];
  values: Record<string, string>;
  onChange: (key: string, value: string) => void;
  hints?: Record<string, string>;
}) {
  return (
    <div className="grid grid-cols-2 gap-2.5">
      {fields.map((f) => (
        <label key={f.key} className="flex min-w-0 flex-col justify-end gap-1 text-sm">
          <span className="text-slate-400">{f.label}</span>
          <span className="field-box">
            <input
              type="text"
              inputMode={f.int ? "numeric" : f.positive || f.min === 0 ? "decimal" : "text"}
              autoComplete="off"
              value={values[f.key] ?? ""}
              placeholder={hints?.[f.key]}
              onChange={(e) => onChange(f.key, e.target.value)}
            />
            <span className="field-unit">{f.unit}</span>
          </span>
        </label>
      ))}
    </div>
  );
}

export default function DxfGenerator({ kind, draft, drawing, name, selected, onKind, onDraft, onName, onSelect, onParsed, onUse }: Props) {
  const shape = SHAPES[kind];
  const kinds = useMemo(
    () => (Object.keys(FEATURES) as FeatureKind[]).filter((k) => k !== "corners" || kind === "rect"),
    [kind],
  );

  const add = (k: FeatureKind) => {
    const b = drawing.box;
    // nový otvor doprostřed dílu (u L, U a výztuhy do materiálu v rohu); mřížka tak, aby byla vystředěná
    const f = newFeature(k);
    if (b && "x" in f.v) {
      const g = k === "grid";
      const r1 = (n: number) => String(Math.round(n * 10) / 10);
      const half = (key: string, size: number) => {
        const n = parseFloat((draft.p[key] ?? "").replace(",", "."));
        return n > 0 && n < size ? n / 2 : size / 2;
      };
      const leg = kind === "l" || kind === "u";
      const cx = kind === "tri" ? b.w / 3 : leg ? half("tv", b.w) : b.w / 2;
      const cy = kind === "tri" ? b.h / 3 : leg ? half("th", b.h) : b.h / 2;
      f.v.x = r1(b.x + cx - (g ? 40 : 0));
      f.v.y = r1(b.y + cy - (g ? 20 : 0));
    }
    onDraft({ ...draft, features: [...draft.features, f] });
    onSelect(draft.features.length);
  };

  return (
    <section className="flex flex-col gap-4" aria-label="Generátor DXF">
      <Describe onParsed={onParsed} />
      <div className="card">
        <div className="card-title"><span className="step">1</span>Tvar dílu</div>
        <div className="grid grid-cols-4 gap-1.5" role="group" aria-label="Tvar dílu">
          {(Object.keys(SHAPES) as ShapeKind[]).map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={k === kind}
              onClick={() => onKind(k)}
              className={`chip flex flex-col items-center gap-1 !px-1 text-center !text-xs leading-tight ${k === kind ? "chip-on" : ""}`}
            >
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"
                   strokeLinejoin="round" aria-hidden="true">
                <path d={ICONS[k]} />
              </svg>
              {SHAPES[k].label}
            </button>
          ))}
        </div>
      </div>

      <div className="card">
        <div className="card-title"><span className="step">2</span>Rozměry</div>
        <Fields
          fields={shape.fields}
          values={draft.p}
          hints={{ o: "na střed" }}
          onChange={(k, v) => onDraft({ ...draft, p: { ...draft.p, [k]: v } })}
        />
      </div>

      <div className="card">
        <div className="card-title"><span className="step">3</span>Otvory</div>
        <p className="-mt-1 text-xs text-slate-400">Polohy X a Y se měří {shape.origin} (žluté osy v náhledu).</p>
        {draft.features.map((f, i) => (
          <div
            key={f.id}
            onFocusCapture={() => onSelect(i)}
            className={`flex flex-col gap-2 rounded-lg border p-2.5 ${
              drawing.bad.includes(i)
                ? "border-red-500/70 bg-red-950/40"
                : selected === i
                  ? "border-sky-600/70 bg-sky-500/10"
                  : "border-slate-800 bg-slate-950/50"
            }`}
          >
            <div className="flex items-center text-sm">
              <button type="button" onClick={() => onSelect(i)} className="flex-1 text-left font-medium">
                {i + 1}. {FEATURES[f.kind].label}
              </button>
              <button
                type="button"
                onClick={() => {
                  onDraft({ ...draft, features: draft.features.filter((_, j) => j !== i) });
                  onSelect(null);
                }}
                aria-label={`Odebrat otvor ${i + 1}`}
                className="grid h-8 w-8 place-items-center rounded-md text-slate-400 hover:bg-slate-800 hover:text-red-300"
              >
                ×
              </button>
            </div>
            <Fields
              fields={FEATURES[f.kind].fields}
              values={f.v}
              onChange={(k, v) =>
                onDraft({ ...draft, features: draft.features.map((g, j) => (j === i ? { ...g, v: { ...g.v, [k]: v } } : g)) })
              }
            />
          </div>
        ))}
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Přidat otvor">
          {kinds.map((k) => (
            <button key={k} type="button" onClick={() => add(k)} className="chip">+ {FEATURES[k].label}</button>
          ))}
        </div>
      </div>

      <div aria-live="polite" className="flex flex-col gap-2 empty:hidden">
        {drawing.errors.length > 0 && (
          <ul role="alert" className="space-y-1 rounded-lg border border-red-800/70 bg-red-950/70 px-3 py-2 text-sm text-red-200">
            {drawing.errors.map((t) => <li key={t}>{t}</li>)}
          </ul>
        )}
        {drawing.warnings.length > 0 && (
          <ul className="space-y-1 rounded-lg border border-amber-700/60 bg-amber-950/60 px-3 py-2 text-sm text-amber-200">
            {drawing.warnings.map((t) => <li key={t}>{t}</li>)}
          </ul>
        )}
      </div>

      <DxfOutput drawing={drawing} name={name} onName={onName} onUse={onUse} />
    </section>
  );
}

/** Popis dílu slovy → vyplněný formulář (pravidla v textparse.ts, bez serveru). */
function Describe({ onParsed }: { onParsed: Props["onParsed"] }) {
  const [text, setText] = useState("");
  const [result, setResult] = useState<{ error?: string; notes: string[]; unused: string[] } | null>(null);
  const run = (t: string) => {
    const r = parseText(t);
    if ("error" in r) {
      setResult({ error: r.error, notes: [], unused: [] });
      return;
    }
    setResult({ notes: r.notes, unused: r.unused });
    onParsed(r.kind, r.draft);
  };
  return (
    <div className="card">
      <div className="card-title">Popis textem</div>
      <textarea
        value={text}
        rows={3}
        aria-label="Popis dílu"
        placeholder={EXAMPLES[0]}
        onChange={(e) => setText(e.target.value)}
        className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-2.5 py-2 text-base text-slate-100 outline-none
                   placeholder:text-slate-500 focus:border-sky-500 focus:ring-2 focus:ring-sky-500/30 sm:text-sm"
      />
      <button type="button" className="btn-ghost" disabled={!text.trim()} onClick={() => run(text)}>
        Vyplnit podle popisu
      </button>
      {result?.error && <p role="alert" className="text-sm text-red-300">{result.error}</p>}
      {result && !result.error && (
        <div aria-live="polite" className="flex flex-col gap-1 text-sm">
          <p className="text-emerald-300">Vyplněno. Zkontrolujte rozměry v náhledu.</p>
          {result.unused.length > 0 && (
            <p className="text-red-300">Těmto částem jsem nerozuměl a ve výkresu nejsou: {result.unused.map((u) => `„${u}“`).join(", ")}</p>
          )}
          {result.notes.map((n) => <p key={n} className="text-amber-200">{n}</p>)}
        </div>
      )}
      <details>
        <summary className="cursor-pointer text-xs text-sky-300 underline-offset-2 hover:underline">Příklady popisu</summary>
        <div className="mt-2 flex flex-col gap-1.5">
          {EXAMPLES.map((x) => (
            <button key={x} type="button" className="chip text-left !text-xs" onClick={() => { setText(x); run(x); }}>{x}</button>
          ))}
        </div>
      </details>
    </div>
  );
}
