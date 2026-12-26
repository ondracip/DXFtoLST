import { useState } from "react";
import type { MouseEvent } from "react";
import type { Drawing } from "../dxfgen";
import { cycle, flip, shownPart } from "../pdfmarks";
import type { PdfState } from "../pdfmarks";
import { toPath } from "./DrawingPreview";

const nf = new Intl.NumberFormat("cs-CZ", { maximumFractionDigits: 2 });
const COLOR = { cut: "#e2e8f0", mark: "#facc15", skip: "#64748b" };

interface Props {
  state: PdfState;
  drawing: Drawing;
  onChange: (s: PdfState) => void;
}

/** Náhled dílu z PDF: bíle se pálí, žlutě gravíruje, šedě čárkovaně se vynechá. Ťuknutím se to přepíná. */
export default function PdfPreview({ state, drawing, onChange }: Props) {
  const [moving, setMoving] = useState(false);
  const part = shownPart(state);
  const k = (drawing.box?.w ?? part.w) / part.w;                 // mm na papíře → skutečné mm
  const pad = Math.max(part.w, part.h) * 0.04;
  const hit = Math.max(part.w, part.h) * 0.012;
  const order = part.inner.map((_, i) => i);
  const texts = drawing.texts ?? [];

  const place = (e: MouseEvent<SVGSVGElement>) => {
    const m = e.currentTarget.getScreenCTM();
    if (!moving || !m) return;
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse());
    onChange({ ...state, noteAt: [(p.x - part.x) * k, (-p.y - part.y) * k] });
    setMoving(false);
  };
  const stroke = { fill: "none", vectorEffect: "non-scaling-stroke" as const, strokeLinejoin: "round" as const };

  return (
    <figure className="flex h-full flex-col gap-2">
      <svg
        role="img"
        aria-label={`Náhled dílu ${nf.format(part.w * k)} × ${nf.format(part.h * k)} mm`}
        viewBox={`${part.x - pad} ${-(part.y + part.h) - pad} ${part.w + 2 * pad} ${part.h + 2 * pad}`}
        className={`h-[34vh] min-h-[200px] w-full rounded-xl border border-slate-800 bg-slate-950/80 lg:h-[70vh] ${moving ? "cursor-crosshair" : ""}`}
        onClick={place}
      >
        <path d={toPath(part.outer)} {...stroke} fill="rgba(148,163,184,0.14)" stroke={COLOR.cut} strokeWidth="1.6" />
        <g className={moving ? "pointer-events-none" : "cursor-pointer"}>
          {order.map((i) => {
            const use = state.uses[i];
            return (
              <g key={i} onClick={() => onChange(cycle(state, i))} data-use={use}>
                <path d={toPath(part.inner[i])} {...stroke} fill={use === "cut" ? "rgba(2,6,23,0.75)" : "rgba(0,0,0,0.001)"}
                      stroke={COLOR[use]} strokeWidth="1.4" strokeDasharray={use === "skip" ? "3 3" : undefined} />
              </g>
            );
          })}
          {part.marks.map((m, i) => {
            const d = m.lines.map((l) => toPath(l, false)).join("");
            return (
              <g key={`m${i}`} onClick={() => onChange(flip(state, i))} data-mark={state.on[i] ? "on" : "off"}>
                <path d={d} fill="none" stroke="transparent" strokeWidth={hit} pointerEvents="stroke" />
                <path d={d} {...stroke} stroke={state.on[i] ? COLOR.mark : COLOR.skip} strokeWidth="1.2"
                      strokeDasharray={state.on[i] ? undefined : "3 3"} />
              </g>
            );
          })}
        </g>
        {texts.map((t) => (
          <text key={t.s} x={part.x + t.x / k} y={-(part.y + t.y / k)} fontSize={(t.h / k) * 1.35} fill={COLOR.mark}
                fontFamily="ui-monospace, monospace" textLength={(t.s.length * 0.8 * t.h) / k} pointerEvents="none">{t.s}</text>
        ))}
      </svg>
      <figcaption className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-slate-400">
        <span>Rozměr {nf.format(part.w * k)} × {nf.format(part.h * k)} mm</span>
        <span className="text-slate-200">Bílá: pálí se ({drawing.inner.length + 1})</span>
        <span className="text-yellow-300">Žlutá: gravíruje se</span>
        <span>Šedá: vynechá se</span>
        {texts.length > 0 && (
          <button type="button" aria-pressed={moving} onClick={() => setMoving(!moving)} className={`chip !text-xs ${moving ? "chip-on" : ""}`}>
            {moving ? "Klikněte na nové místo popisu" : "Posunout popis"}
          </button>
        )}
      </figcaption>
      {(part.inner.length > 0 || part.marks.length > 0) && (
        <p className="text-xs text-slate-400">Kliknutím na otvor nebo čáru přepnete, jestli se pálí, gravíruje, nebo vynechá.</p>
      )}
    </figure>
  );
}
