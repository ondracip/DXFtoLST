import { useEffect, useState } from "react";
import { edgeAxis, groups } from "../raster";
import type { Hole, HoleEdit } from "../raster";
import type { Raster } from "../useRaster";
import DxfOutput from "./DxfOutput";
import { NoteFields, ShapeFields } from "./FinishFields";

const show = (n: number, d = 1) => String(Math.round(n * 10 ** d) / 10 ** d).replace(".", ",");
const num = (s: string) => parseFloat(s.trim().replace(",", "."));
const KIND = { circle: "kruh", slot: "drážka", rect: "obdélník", free: "jiný tvar" };
const SCALES = [1, 2, 5, 10, 20];

/** Číselné pole: změna se použije po opuštění pole nebo Enteru, aby se výkres nepřekresloval po každé číslici. */
function Num({ label, value, unit = "mm", disabled, onSet }: {
  label: string; value: string; unit?: string; disabled?: boolean; onSet: (v: string) => void;
}) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  const done = () => {
    if (text.trim() === value) return;
    if (Number.isFinite(num(text))) onSet(text.trim()); else setText(value);
  };
  return (
    <label className="flex min-w-0 flex-col gap-1 text-sm">
      <span className="text-slate-400">{label}</span>
      <span className="field-box">
        <input type="text" inputMode="decimal" value={text} disabled={disabled} onChange={(e) => setText(e.target.value)} onBlur={done}
               onKeyDown={(e) => { if (e.key === "Enter") done(); }} />
        <span className="field-unit">{unit}</span>
      </span>
    </label>
  );
}

/** Výkres z obrázku (TIF, JPG, PNG): výběr dílu, skutečný rozměr, opravy otvorů a obrysu, výstup do DXF. */
export default function RasterImport({ r, onUse }: { r: Raster; onUse: (file: File) => void }) {
  const [all, setAll] = useState(false);
  const { page, part } = r;
  if (r.error && !page) return <p role="alert" className="rounded-lg border border-red-800/70 bg-red-950/70 px-3 py-2 text-sm text-red-200">{r.file}: {r.error}</p>;
  if (!page) return <p className="text-sm text-slate-300">{r.file && `${r.file}: `}{r.busy}</p>;

  const visible = all ? page.parts : page.parts.slice(0, 6);
  const pxW = part ? part.drawing.box!.w / part.k : 0;
  const byScale = (s: number) => show((pxW * 25.4 * s) / page.dpi!, 1);
  const list = part ? groups(part.holes, part.k) : [];
  const setGroup = (g: Hole[], e: HoleEdit) => {
    const auto = g.filter((h) => !h.key.startsWith("+"));
    r.setEdits((prev) => ({ ...prev, ...Object.fromEntries(auto.map((h) => [h.key, { ...prev[h.key], ...e }])) }));
    const ids = g.filter((h) => h.key.startsWith("+")).map((h) => Number(h.key.slice(1)));
    if (ids.length) r.setAdded((prev) =>
      e.removed ? prev.filter((a) => !ids.includes(a.id)) : prev.map((a) => (ids.includes(a.id) ? { ...a, x: e.x ?? a.x, y: e.y ?? a.y, d: e.d ?? a.d } : a)));
  };

  return (
    <>
      {r.error && <p role="alert" className="rounded-lg border border-red-800/70 bg-red-950/70 px-3 py-2 text-sm text-red-200">{r.error}</p>}
      <div className="card">
        <div className="card-title"><span className="step">1</span>Který díl z výkresu</div>
        <p className="-mt-1 truncate text-xs text-slate-400">{r.file}</p>
        {page.pages > 1 && (
          <div className="flex flex-wrap items-center gap-1.5 text-sm" role="group" aria-label="Strana">
            <span className="text-slate-400">Strana</span>
            {Array.from({ length: Math.min(page.pages, 12) }, (_, i) => (
              <button key={i} type="button" className={`chip ${i === page.page ? "chip-on" : ""}`} aria-pressed={i === page.page}
                      disabled={r.busy !== ""} onClick={() => r.openPage(i)}>{i + 1}</button>
            ))}
          </div>
        )}
        <div className="grid grid-cols-3 gap-1.5" role="group" aria-label="Díly ve výkresu">
          {visible.map((p, i) => (
            <button key={`${page.k}-${i}`} type="button" aria-pressed={i === r.index} disabled={r.busy !== ""} onClick={() => r.choose(i)}
                    className={`chip flex flex-col items-center gap-1 !p-1.5 !text-xs ${i === r.index ? "chip-on" : ""}`}>
              <Thumb blob={p.thumb} />
              {p.found} otv.
            </button>
          ))}
        </div>
        {page.parts.length > visible.length && (
          <button type="button" onClick={() => setAll(true)} className="self-start text-xs text-sky-300 hover:underline">
            Ukázat všech {page.parts.length}
          </button>
        )}
        <p className="text-xs text-slate-400">U ohýbaného dílu vyberte rozvinutý tvar, ne pohled na ohnutý díl.</p>
        <details>
          <summary className="cursor-pointer text-xs text-sky-300 underline-offset-2 hover:underline">Obrys chybí, nebo jsou v něm kóty</summary>
          <div className="mt-2 flex items-center gap-2 text-sm">
            <span className="text-slate-400">Síla čáry obrysu</span>
            <button type="button" className="chip" aria-label="Tenčí" disabled={page.k <= 1 || r.busy !== ""} onClick={() => r.setLine(page.k - 1)}>−</button>
            <span className="tabular-nums">{page.k}</span>
            <button type="button" className="chip" aria-label="Silnější" disabled={page.k >= page.kMax || r.busy !== ""} onClick={() => r.setLine(page.k + 1)}>+</button>
          </div>
          <p className="mt-1 text-xs text-slate-500">Menší číslo bere i tenčí čáry, větší vynechá víc kót. Změna zruší provedené opravy.</p>
        </details>
      </div>

      {part && (
        <>
          <div className="card">
            <div className="card-title"><span className="step">2</span>Skutečný rozměr</div>
            <Num label="Šířka dílu podle kóty (vodorovně)" value={r.width} onSet={r.setWidth} />
            {page.dpi && (
              <div className="flex flex-wrap items-center gap-1.5 text-sm" role="group" aria-label="Měřítko výkresu">
                <span className="text-xs text-slate-400">nebo měřítko z razítka</span>
                {SCALES.map((s) => (
                  <button key={s} type="button" className={`chip !px-2 !py-1 !text-xs ${r.width === byScale(s) ? "chip-on" : ""}`}
                          onClick={() => r.setWidth(byScale(s))}>1:{s}</button>
                ))}
              </div>
            )}
            {r.sized ? (
              <p className="text-xs text-slate-300">
                Výška vychází {show(part.drawing.box!.h)} mm. Porovnejte ji s kótou. Naměřené polohy a rozměry se od kót
                mohou lišit o {show(part.k)} až {show(2 * part.k)} mm, proto důležité míry přepište podle výkresu.
              </p>
            ) : (
              <p className="text-xs text-amber-200">Obrázek nemá skutečné rozměry. Opište šířku dílu z kóty, ostatní se dopočítá.</p>
            )}
          </div>

          {r.sized && (
            <>
              <Selection r={r} setGroup={setGroup} />
              {list.length > 0 && (
                <div className="card">
                  <div className="card-title"><span className="step">3</span>Otvory podle kót</div>
                  <p className="-mt-1 text-xs text-slate-400">Naměřené rozměry přepište podle výkresu, změní se celá skupina.</p>
                  <ul className="flex max-h-80 flex-col gap-2 overflow-y-auto">
                    {list.map((g) => {
                      const [h] = g;
                      if (h.shape.note === "thread" && h.removed) return (
                        <li key={h.key} className="flex items-center gap-1.5 text-sm text-slate-300">
                          <button type="button" title="Ukázat v náhledu" className="flex-1 text-left hover:text-white" onClick={() => r.setSelected({ t: "hole", key: h.key })}>
                            {g.length}× závit, nevypaluje se
                          </button>
                          <button type="button" className="chip !text-xs" onClick={() => setGroup(g, { removed: false })}>Vypálit díru</button>
                        </li>
                      );
                      return (
                        <li key={h.key} className="flex items-end gap-1.5">
                          <button type="button" title="Ukázat v náhledu" onClick={() => r.setSelected({ t: "hole", key: h.key })}
                                  className="w-24 shrink-0 pb-1.5 text-left text-sm hover:text-white">
                            {g.length}× {h.shape.note === "thread" ? "závit" : h.shape.note === "sink" ? "zahloubení" : KIND[h.shape.kind]}
                          </button>
                          <div className="grid min-w-0 flex-1 grid-cols-2 gap-1.5">
                            {h.shape.kind === "circle" ? (
                              <Num label="Ø" value={show(h.l)} onSet={(d) => setGroup(g, { d })} />
                            ) : (
                              <>
                                <Num label="Délka" value={show(h.l)} disabled={h.shape.kind === "free"} onSet={(l) => setGroup(g, { l })} />
                                <Num label="Šířka" value={show(h.w)} disabled={h.shape.kind === "free"} onSet={(w) => setGroup(g, { w })} />
                              </>
                            )}
                          </div>
                          <button type="button" aria-label={`Odebrat ${g.length}× ${KIND[h.shape.kind]}`} title="Nejsou to otvory"
                                  onClick={() => setGroup(g, { removed: true })}
                                  className="grid h-9 w-8 shrink-0 place-items-center rounded-md text-slate-400 hover:bg-slate-800 hover:text-red-300">
                            ×
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                  {part.holes.some((h) => h.shape.note === "sink" && !h.removed) && (
                    <p className="text-xs text-slate-400">U zahloubení se pálí jen menší průměr. U tlustých plechů, kde se díra vrtá celá, ji křížkem odeberte.</p>
                  )}
                  {part.holes.some((h) => h.removed && h.shape.note !== "thread") && (
                    <button type="button" className="self-start text-xs text-sky-300 hover:underline"
                            onClick={() => r.setEdits((prev) => Object.fromEntries(Object.entries(prev).map(([k, e]) => [k, { ...e, removed: undefined }])))}>
                      Vrátit odebrané otvory ({part.holes.filter((h) => h.removed && h.shape.note !== "thread").length})
                    </button>
                  )}
                </div>
              )}
              {r.short.length > 0 && (
                <p className="rounded-lg border border-amber-700/60 bg-amber-950/60 px-3 py-2 text-sm text-amber-200">
                  Na obrysu jsou velmi krátké úseky ({r.short.length}), v náhledu žlutě. Může to být zbytek kóty: klikněte na roh a odeberte ho.
                </p>
              )}
            </>
          )}
          {r.sized && (
            <div className="card">
              <div className="card-title"><span className="step">4</span>Úpravy pro výrobu</div>
              <ShapeFields f={r.finish} onChange={(c) => r.setFinish((f) => ({ ...f, ...c }))} />
              <NoteFields f={r.finish} onChange={(c) => r.setFinish((f) => ({ ...f, ...c }))} />
              {(r.finish.mirror || r.finish.note || r.finish.extra) && r.output?.box && (
                <p className="text-xs text-slate-400">V DXF bude díl {show(r.output.box.w, 2)} × {show(r.output.box.h, 2)} mm{r.finish.mirror ? ", zrcadlený" : ""}. Náhled ukazuje původní výkres.</p>
              )}
              {[...(r.output?.errors ?? []), ...(r.output?.warnings ?? [])].map((t) => <p key={t} className="text-sm text-amber-200">{t}</p>)}
            </div>
          )}
          <DxfOutput drawing={r.output} name={r.name} onName={r.setName} onUse={onUse} />
        </>
      )}
    </>
  );
}

function Thumb({ blob }: { blob: Blob }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    const u = URL.createObjectURL(blob);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [blob]);
  return <span className="block h-14 w-full rounded bg-white p-0.5">{url && <img src={url} alt="" className="h-full w-full object-contain" />}</span>;
}

/** Oprava vybraného otvoru, hrany nebo rohu. */
function Selection({ r, setGroup }: { r: Raster; setGroup: (g: Hole[], e: HoleEdit) => void }) {
  const { selected: s, part, nodes } = r;
  if (!part) return null;
  const close = (
    <button type="button" className="ml-auto text-xs font-normal normal-case tracking-normal text-slate-400 hover:text-white" onClick={() => r.setSelected(null)}>
      zavřít
    </button>
  );
  if (s?.t === "hole") {
    const h = part.holes.find((q) => q.key === s.key);
    if (!h) return null;
    // díry ve stejné řadě: souřadnice se opraví najednou
    const live = part.holes.filter((q) => !q.removed);
    const tol = 0.7 * part.k;
    const row = live.filter((q) => Math.abs(q.y - h.y) < tol), col = live.filter((q) => Math.abs(q.x - h.x) < tol);
    const free = h.shape.kind === "free";
    return (
      <div className="card !border-violet-600/70">
        <div className="card-title">Vybraný otvor{close}</div>
        <div className="grid grid-cols-2 gap-2.5">
          <Num label="X středu zleva" value={show(h.x, 2)} onSet={(x) => setGroup([h], { x })} />
          <Num label="Y středu zdola" value={show(h.y, 2)} onSet={(y) => setGroup([h], { y })} />
          {h.shape.kind === "circle" ? <Num label="Ø" value={show(h.l, 2)} onSet={(d) => setGroup([h], { d })} /> : (
            <>
              <Num label="Délka" value={show(h.l, 2)} disabled={free} onSet={(l) => setGroup([h], { l })} />
              <Num label="Šířka" value={show(h.w, 2)} disabled={free} onSet={(w) => setGroup([h], { w })} />
            </>
          )}
        </div>
        {row.length > 1 && <Num label={`Y pro celou řadu (${row.length})`} value={show(h.y, 2)} onSet={(y) => setGroup(row, { y })} />}
        {col.length > 1 && <Num label={`X pro celý sloupec (${col.length})`} value={show(h.x, 2)} onSet={(x) => setGroup(col, { x })} />}
        <button type="button" className="chip self-start" onClick={() => { setGroup([h], { removed: !h.removed }); r.setSelected(null); }}>
          {h.removed ? "Vrátit otvor" : "Není to otvor, odebrat"}
        </button>
      </div>
    );
  }
  if (s?.t === "edge" && nodes) {
    const e = edgeAxis(nodes, s.i);
    const b = part.drawing.box!;
    const base = e && Math.abs(e.v) < 0.02;     // levá a dolní hrana jsou počátek
    return (
      <div className="card !border-violet-600/70">
        <div className="card-title">Vybraná hrana{close}</div>
        {!e ? <p className="text-sm text-slate-300">Šikmou hranu upravíte posunutím sousedních hran.</p>
          : base ? <p className="text-sm text-slate-300">Od této hrany se měří, má polohu 0.</p>
          : e.axis === 0 && Math.abs(e.v - b.w) < 0.02 ? <p className="text-sm text-slate-300">Pravý okraj určuje šířka dílu v kroku 2.</p>
          : <Num label={e.axis === 0 ? "Vzdálenost zleva" : "Vzdálenost zdola"} value={show(e.v, 2)}
                 onSet={(v) => r.setOutline((p) => [...p, { t: "edge", i: s.i, v: num(v) }])} />}
        {r.outline.length > 0 && <Undo r={r} />}
      </div>
    );
  }
  if (s?.t === "node" && nodes?.[s.i]) {
    const q = nodes[s.i], before = nodes[(s.i + nodes.length - 1) % nodes.length];
    return (
      <div className="card !border-violet-600/70">
        <div className="card-title">Vybraný roh{close}</div>
        {!q.bulge && !before.bulge && (
          <Num label="Zaoblení R (0 = ostrý roh)" value={show(q.r, 2)} onSet={(v) => r.setOutline((p) => [...p, { t: "radius", i: s.i, v: num(v) }])} />
        )}
        <button type="button" className="chip self-start" disabled={nodes.length < 4}
                onClick={() => { r.setOutline((p) => [...p, { t: "drop", i: s.i }]); r.setSelected(null); }}>
          Odebrat roh
        </button>
        {r.outline.length > 0 && <Undo r={r} />}
      </div>
    );
  }
  return r.outline.length > 0 ? <Undo r={r} /> : null;
}

const Undo = ({ r }: { r: Raster }) => (
  <button type="button" className="self-start text-xs text-sky-300 hover:underline" onClick={() => { r.setOutline((p) => p.slice(0, -1)); r.setSelected(null); }}>
    Vrátit poslední úpravu obrysu
  </button>
);
