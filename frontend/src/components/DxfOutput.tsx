import { safeName, toDxf } from "../dxfgen";
import type { Drawing } from "../dxfgen";

interface Props {
  drawing: Drawing | null;
  name: string;
  onName: (n: string) => void;
  onUse: (file: File) => void;
}

/** Název výkresu, stažení DXF a předání do převodu na LST (společné pro kreslení i PDF). */
export default function DxfOutput({ drawing, name, onName, onUse }: Props) {
  const ok = drawing !== null && drawing.outer !== null && drawing.errors.length === 0;
  const fileName = `${safeName(name) || drawing?.name || "DIL"}.dxf`;
  const file = () => new File([toDxf(drawing!)], fileName, { type: "application/dxf" });
  const download = () => {
    const url = URL.createObjectURL(file());
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };
  return (
    <>
      <label className="flex flex-col gap-1 text-sm">
        <span className="text-slate-400">Název výkresu</span>
        <span className="field-box">
          <input type="text" className="!text-left" value={name} placeholder={drawing?.name} onChange={(e) => onName(e.target.value)} />
          <span className="field-unit">.dxf</span>
        </span>
      </label>
      <button type="button" disabled={!ok} onClick={() => onUse(file())} className="btn-primary">
        Použít pro převod na LST
      </button>
      <button type="button" disabled={!ok} onClick={download} className="btn-ghost">Stáhnout DXF</button>
      <p className="text-xs text-slate-500">
        Při použití pro převod se díl přidá k výkresům, které už jsou v převodu nahrané.
      </p>
    </>
  );
}
