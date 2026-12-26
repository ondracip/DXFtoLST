import { useEffect, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { shapeLoop } from "../raster";
import { PAD } from "../trace";
import type { Raster, Tool } from "../useRaster";
import { toPath } from "./DrawingPreview";

const TOOLS: [Tool, string, string][] = [
  ["edit", "Vybrat", "Klikněte na otvor, hranu nebo roh a vlevo opravte rozměr."],
  ["area", "Materiál / odpad", "Klikněte na plochu: materiál se změní na odpad a naopak."],
  ["add", "Přidat díru", "Klikněte tam, kde má být střed díry."],
];
const nf = new Intl.NumberFormat("cs-CZ", { maximumFractionDigits: 1 });

/** Původní obrázek a přes něj obkreslený díl. Posun tažením, zvětšení kolečkem, dvěma prsty nebo tlačítky. */
export default function RasterPreview({ r }: { r: Raster }) {
  const svg = useRef<SVGSVGElement | null>(null);
  const touch = useRef(new Map<number, { x: number; y: number }>());
  const moved = useRef(0);
  const box = r.page?.parts[r.index]?.box;
  const full = box && r.page && {
    x: Math.max(0, box[0] - PAD), y: Math.max(0, box[1] - PAD),
    w: Math.min(r.page.w, box[2] + PAD + 1) - Math.max(0, box[0] - PAD), h: Math.min(r.page.h, box[3] + PAD + 1) - Math.max(0, box[1] - PAD),
  };
  const [view, setView] = useState(full);
  useEffect(() => { setView(full); /* nový díl = celý pohled */ // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [r.image]);

  const v = view ?? full;
  // velikost jednoho bodu obrazovky v bodech obrázku (viewBox se vejde celý)
  const unit = () => {
    const b = svg.current?.getBoundingClientRect();
    return b && v ? Math.max(v.w / b.width, v.h / b.height) : 1;
  };
  const toImage = (cx: number, cy: number) => {
    const b = svg.current!.getBoundingClientRect(), u = unit();
    return { x: v!.x + v!.w / 2 + (cx - b.left - b.width / 2) * u, y: v!.y + v!.h / 2 + (cy - b.top - b.height / 2) * u };
  };
  const zoom = (f: number, cx?: number, cy?: number) => setView((o) => {
    if (!o || !full) return o;
    const q = Math.min(1.5 * full.w / o.w, Math.max(40 / o.w, f));
    const c = cx === undefined || cy === undefined ? { x: o.x + o.w / 2, y: o.y + o.h / 2 } : { x: cx, y: cy };
    return { x: c.x - (c.x - o.x) * q, y: c.y - (c.y - o.y) * q, w: o.w * q, h: o.h * q };
  });

  // kolečko nesmí posouvat stránku, proto vlastní posluchač (React ho má jen pasivní)
  const wheel = useRef<(e: WheelEvent) => void>(() => undefined);
  wheel.current = (e) => {
    if (!v) return;
    e.preventDefault();
    const p = toImage(e.clientX, e.clientY);
    zoom(e.deltaY > 0 ? 1.25 : 0.8, p.x, p.y);
  };
  useEffect(() => {
    const el = svg.current;
    const f = (e: WheelEvent) => wheel.current(e);
    el?.addEventListener("wheel", f, { passive: false });
    return () => el?.removeEventListener("wheel", f);
  }, [r.image]);

  if (!v || !r.image || !box) {
    return (
      <div role="status" className="flex min-h-[170px] items-center justify-center rounded-xl border border-dashed border-slate-600 p-4
                                    text-center text-sm text-slate-400 lg:h-[70vh]">
        {r.busy || r.error || "Po nahrání obrázku se zde zobrazí výkres a přes něj nalezený díl."}
      </div>
    );
  }

  const down = (e: PointerEvent) => {
    touch.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (touch.current.size === 1) moved.current = 0;
  };
  const move = (e: PointerEvent) => {
    const a = touch.current.get(e.pointerId);
    if (!a) return;
    const [dx, dy] = [e.clientX - a.x, e.clientY - a.y];
    const others = [...touch.current].filter(([id]) => id !== e.pointerId);
    moved.current += Math.hypot(dx, dy);
    if (moved.current < 5) return;
    svg.current?.setPointerCapture(e.pointerId);
    if (others.length) {
      const o = others[0][1];
      const d0 = Math.hypot(a.x - o.x, a.y - o.y), d1 = Math.hypot(e.clientX - o.x, e.clientY - o.y);
      const c = toImage((e.clientX + o.x) / 2, (e.clientY + o.y) / 2);
      if (d1 > 10) zoom(d0 / d1, c.x, c.y);
    } else {
      const u = unit();
      setView((q) => q && { ...q, x: q.x - dx * u, y: q.y - dy * u });
    }
    touch.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
  };
  const up = (e: PointerEvent) => { touch.current.delete(e.pointerId); };

  const click = (cx: number, cy: number) => {
    if (moved.current >= 5 || r.busy) return;
    const p = toImage(cx, cy);
    if (r.tool === "area") void r.hit(p.x, p.y);
    else if (r.tool === "add" && r.part) {
      const [x, y] = r.part.at([p.x, p.y]);
      const id = Math.max(0, ...r.added.map((a) => a.id)) + 1;
      const last = r.added[r.added.length - 1];
      const t = (n: number) => String(Math.round(n * 10) / 10).replace(".", ",");
      r.setAdded([...r.added, { id, x: t(x), y: t(y), d: last?.d ?? t(Math.max(20 * r.part.k, 1)) }]);
      r.setSelected({ t: "hole", key: `+${id}` });
    } else r.setSelected(null);
  };

  const part = r.part;
  const o = part && { ...part, x0: part.at([0, 0]) };
  const u = unit();
  const mm = part?.k ?? 1;
  const pick = r.tool === "edit";
  const sel = r.selected;
  return (
    <figure className="flex h-full flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <div className="segmented" role="group" aria-label="Co dělá kliknutí">
          {TOOLS.map(([t, label]) => (
            <button key={t} type="button" aria-pressed={r.tool === t} onClick={() => r.setTool(t)}>{label}</button>
          ))}
        </div>
        <div className="ml-auto flex gap-1.5">
          <button type="button" className="chip" aria-label="Zmenšit" onClick={() => zoom(1.5)}>−</button>
          <button type="button" className="chip" aria-label="Zvětšit" onClick={() => zoom(0.66)}>+</button>
          <button type="button" className="chip" onClick={() => setView(full)}>Celý díl</button>
        </div>
      </div>
      <svg
        ref={svg}
        role="img"
        aria-label="Výkres s nalezeným dílem"
        viewBox={`${v.x} ${v.y} ${v.w} ${v.h}`}
        className={`h-[34vh] min-h-[200px] w-full touch-none select-none rounded-xl border border-slate-700 bg-white lg:h-[66vh]
                    ${r.tool === "edit" ? "cursor-grab" : "cursor-crosshair"} ${r.busy ? "opacity-60" : ""}`}
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onPointerLeave={up}
        onClick={(e) => click(e.clientX, e.clientY)}
      >
        <image href={r.image} x={full!.x} y={full!.y} width={full!.w} height={full!.h} preserveAspectRatio="none" />
        {part && o && (
          // kontury jsou v mm s osou Y nahoru (toPath ji otáčí); počátek leží v levém dolním rohu dílu
          <g transform={`translate(${-o.x0[0] / mm} ${o.x0[1] / mm}) scale(${1 / mm})`} strokeLinejoin="round" fill="none">
            <path d={toPath(part.outerLoop) + part.holes.filter((h) => !h.removed).map((h) => toPath(shapeLoop(h.shape))).join("")}
                  fill="rgba(14,165,233,0.16)" fillRule="evenodd" stroke="none" pointerEvents="none" />
            <path d={toPath(part.outerLoop)} stroke="#dc2626" strokeWidth={2 * u * mm} pointerEvents="none" />
            {r.nodes?.map((q, i) => {
              const b = r.nodes![(i + 1) % r.nodes!.length];
              const on = sel?.t === "edge" && sel.i === i;
              const bad = r.short.includes(i);
              return (
                <g key={i}>
                  {(on || bad) && <path d={`M${q.p[0]} ${-q.p[1]}L${b.p[0]} ${-b.p[1]}`} stroke={on ? "#7c3aed" : "#f59e0b"}
                                        strokeWidth={(on ? 5 : 7) * u * mm} strokeLinecap="round" pointerEvents="none" />}
                  {pick && !q.bulge && (
                    <path d={`M${q.p[0]} ${-q.p[1]}L${b.p[0]} ${-b.p[1]}`} stroke="transparent" strokeWidth={12 * u * mm} className="cursor-pointer"
                          onClick={(e) => { if (moved.current < 5) { e.stopPropagation(); r.setSelected({ t: "edge", i }); } }} />
                  )}
                </g>
              );
            })}
            {part.holes.map((h) => {
              const on = sel?.t === "hole" && sel.key === h.key;
              if (h.removed && !on) return null;
              const d = toPath(shapeLoop(h.shape));
              return (
                <g key={h.key} className={pick ? "cursor-pointer" : undefined} pointerEvents={pick ? undefined : "none"}
                   onClick={(e) => { if (moved.current < 5) { e.stopPropagation(); r.setSelected({ t: "hole", key: h.key }); } }}>
                  <path d={d} fill="rgba(0,0,0,0.001)" stroke="transparent" strokeWidth={10 * u * mm} />
                  <path d={d} fill={on ? "rgba(124,58,237,0.3)" : "none"} stroke={on ? "#7c3aed" : "#16a34a"} strokeWidth={(on ? 3 : 2) * u * mm} />
                </g>
              );
            })}
            {pick && r.nodes?.map((q, i) => {
              const on = sel?.t === "node" && sel.i === i, s = (on ? 5 : u > 2 ? 1.5 : 3) * u * mm;
              return (
                <g key={i} className="cursor-pointer" onClick={(e) => { if (moved.current < 5) { e.stopPropagation(); r.setSelected({ t: "node", i }); } }}>
                  <circle cx={q.p[0]} cy={-q.p[1]} r={8 * u * mm} fill="transparent" />
                  <rect x={q.p[0] - s} y={-q.p[1] - s} width={2 * s} height={2 * s} fill={on ? "#7c3aed" : "#dc2626"} />
                </g>
              );
            })}
          </g>
        )}
      </svg>
      <figcaption className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-400">
        <span className="text-slate-300">{TOOLS.find(([t]) => t === r.tool)![2]}</span>
        {r.busy && <span role="status">{r.busy}</span>}
        {part?.drawing.box && r.sized && <span>Rozměr {nf.format(part.drawing.box.w)} × {nf.format(part.drawing.box.h)} mm</span>}
        {part && <span>Otvorů: {part.drawing.inner.length}</span>}
      </figcaption>
    </figure>
  );
}
