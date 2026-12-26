import type { Finish } from "../dxfgen";

const CHECK = "h-4 w-4 accent-sky-500";

/** Zrcadlení a přídavek na obrys. */
export function ShapeFields({ f, onChange }: { f: Finish; onChange: (c: Partial<Finish>) => void }) {
  return (
    <>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" className={CHECK} checked={f.mirror} onChange={(e) => onChange({ mirror: e.target.checked })} />
        Zrcadlit díl (opačné provedení)
      </label>
      <label className="flex flex-col gap-1 text-sm">
        <span className="text-slate-400">Přídavek na obrys (na každé straně)</span>
        <span className="field-box">
          <input type="text" inputMode="decimal" value={f.extra} placeholder="0" onChange={(e) => onChange({ extra: e.target.value })} />
          <span className="field-unit">mm</span>
        </span>
      </label>
    </>
  );
}

/** Gravírovaný popis: číslo výkresu a materiál. */
export function NoteFields({ f, onChange }: { f: Finish; onChange: (c: Partial<Finish>) => void }) {
  return (
    <>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" className={CHECK} checked={f.note} onChange={(e) => onChange({ note: e.target.checked })} />
        Vygravírovat číslo výkresu a materiál
      </label>
      {f.note && (
        <div className="grid grid-cols-2 gap-2.5">
          <label className="flex min-w-0 flex-col gap-1 text-sm">
            <span className="text-slate-400">Materiál</span>
            <span className="field-box">
              <input type="text" className="!text-left" value={f.material} placeholder="S355MC" onChange={(e) => onChange({ material: e.target.value })} />
            </span>
          </label>
          <label className="flex min-w-0 flex-col gap-1 text-sm">
            <span className="text-slate-400">Výška písma</span>
            <span className="field-box">
              <input type="text" inputMode="decimal" value={f.noteHeight} onChange={(e) => onChange({ noteHeight: e.target.value })} />
              <span className="field-unit">mm</span>
            </span>
          </label>
        </div>
      )}
    </>
  );
}
