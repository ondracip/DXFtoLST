import type { Drawing, GSeg, Loop, P } from "../dxfgen";

const end = (s: Extract<GSeg, { t: "arc" }>, a: number): P => [s.c[0] + s.r * Math.cos(a), s.c[1] + s.r * Math.sin(a)];

/** Kontura jako SVG cesta; Y je otočené, aby šlo psát texty bez zrcadlení. */
export function toPath(loop: Loop, close = true): string {
  let d = "";
  loop.forEach((s, i) => {
    if (s.t === "circle") {
      const [x, y] = [s.c[0], -s.c[1]];
      d += `M${x - s.r} ${y}a${s.r} ${s.r} 0 1 0 ${2 * s.r} 0a${s.r} ${s.r} 0 1 0 ${-2 * s.r} 0`;
    } else if (s.t === "line") {
      if (i === 0) d += `M${s.a[0]} ${-s.a[1]}`;
      d += `L${s.b[0]} ${-s.b[1]}`;
    } else {
      const a = end(s, s.a0);
      const b = end(s, s.a0 + s.sweep);
      if (i === 0) d += `M${a[0]} ${-a[1]}`;
      d += `A${s.r} ${s.r} 0 ${Math.abs(s.sweep) > Math.PI ? 1 : 0} ${s.sweep > 0 ? 0 : 1} ${b[0]} ${-b[1]}`;
    }
  });
  return close ? `${d}Z` : d;
}

function anchor(loop: Loop): P {
  const s = loop[0];
  if (s.t === "circle") return s.c;
  const pts = loop.map((g): P => (g.t === "line" ? g.a : g.c));
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
}

const nf = new Intl.NumberFormat("cs-CZ", { maximumFractionDigits: 2 });

interface Props {
  drawing: Drawing;
  selected: number | null;
  onSelect: (i: number | null) => void;
}

/** Náhled kresleného dílu s celkovými kótami, čísly otvorů a osami, od kterých se měří polohy. */
export default function DrawingPreview({ drawing, selected, onSelect }: Props) {
  const { box, outer } = drawing;
  if (!box || !outer) {
    return (
      <div className="flex h-full min-h-[200px] items-center justify-center rounded-xl border border-dashed border-slate-600
                      p-4 text-center text-sm text-slate-400">
        {drawing.errors[0] ?? "Zadejte rozměry dílu."}
      </div>
    );
  }
  const size = Math.max(box.w, box.h * 1.4);
  const u = size / 100;                       // jednotka pro čáry a texty, nezávislá na velikosti dílu
  const [x0, x1, y0, y1] = [box.x, box.x + box.w, -box.y - box.h, -box.y];
  const vb = [x0 - 11 * u, y0 - 4 * u, box.w + 15 * u, box.h + 15 * u];
  const seen = new Set<number>();
  const dim = { stroke: "#64748b", strokeWidth: u * 0.18 };
  const txt = { fill: "#cbd5e1", fontSize: u * 3, textAnchor: "middle" as const };
  const tick = (x: number, y: number) => (
    <line x1={x - u * 0.7} y1={y + u * 0.7} x2={x + u * 0.7} y2={y - u * 0.7} {...dim} strokeWidth={u * 0.3} />
  );
  return (
    <figure className="flex h-full flex-col gap-2">
      <svg
        role="img"
        aria-label={`Náhled dílu ${nf.format(box.w)} × ${nf.format(box.h)} mm`}
        viewBox={vb.join(" ")}
        className="h-[28vh] min-h-[170px] w-full rounded-xl border border-slate-800 bg-slate-950/80 lg:h-[70vh]"
        onClick={() => onSelect(null)}
      >
        <path
          d={toPath(outer) + drawing.inner.map((x) => toPath(x.loop)).join("")}
          fill="rgba(148,163,184,0.14)" fillRule="evenodd" stroke="#e2e8f0" strokeWidth={u * 0.35} strokeLinejoin="round"
        />
        {drawing.inner.map(({ loop, feature }, i) => {
          if (feature < 0) return null;
          const bad = drawing.bad.includes(feature);
          const on = selected === feature;
          const first = !seen.has(feature);
          seen.add(feature);
          const [ax, ay] = anchor(loop);
          return (
            <g key={i} className="cursor-pointer" onClick={(e) => { e.stopPropagation(); onSelect(feature); }}>
              <path d={toPath(loop)} fill={on ? "rgba(14,165,233,0.25)" : "rgba(2,6,23,0.6)"}
                    stroke={bad ? "#f87171" : on ? "#38bdf8" : "#e2e8f0"} strokeWidth={u * (bad || on ? 0.55 : 0.35)} />
              {first && (
                <text x={ax} y={-ay + u} {...txt} fill={bad ? "#fca5a5" : "#7dd3fc"} stroke="#020617" strokeWidth={u * 0.5}
                      paintOrder="stroke">{feature + 1}</text>
              )}
            </g>
          );
        })}
        {/* osy počátku */}
        <g stroke="#facc15" strokeWidth={u * 0.35} fill="none" pointerEvents="none">
          <path d={`M0 ${-8 * u}V0H${8 * u}`} />
          <path d={`M${-0.8 * u} ${-6.6 * u}L0 ${-8 * u}L${0.8 * u} ${-6.6 * u}M${6.6 * u} ${-0.8 * u}L${8 * u} 0L${6.6 * u} ${0.8 * u}`} />
        </g>
        <g pointerEvents="none">
          <text {...txt} fill="#facc15" x={9.8 * u} y={u}>X</text>
          <text {...txt} fill="#facc15" x={0} y={-9 * u}>Y</text>
          {/* celkové kóty */}
          <path d={`M${x0} ${y1 + u}V${y1 + 6 * u}M${x1} ${y1 + u}V${y1 + 6 * u}M${x0} ${y1 + 5 * u}H${x1}`} {...dim} />
          {tick(x0, y1 + 5 * u)}{tick(x1, y1 + 5 * u)}
          <text {...txt} x={(x0 + x1) / 2} y={y1 + 9 * u}>{nf.format(box.w)}</text>
          <path d={`M${x0 - u} ${y0}H${x0 - 6 * u}M${x0 - u} ${y1}H${x0 - 6 * u}M${x0 - 5 * u} ${y0}V${y1}`} {...dim} />
          {tick(x0 - 5 * u, y0)}{tick(x0 - 5 * u, y1)}
          <text {...txt} transform={`translate(${x0 - 6.5 * u} ${(y0 + y1) / 2}) rotate(-90)`}>{nf.format(box.h)}</text>
        </g>
      </svg>
      <figcaption className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-400">
        <span>Rozměr {nf.format(box.w)} × {nf.format(box.h)} mm</span>
        <span>Otvorů: {drawing.inner.length}</span>
        {drawing.errors.length === 0 && (
          <>
            <span>Délka řezu {nf.format(drawing.cut / 1000)} m</span>
            <span>Plocha {nf.format(drawing.area / 100)} cm²</span>
          </>
        )}
      </figcaption>
    </figure>
  );
}
