import { useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import type { Preview, Pt } from "../types";

const COLOR = {
  inner: "#60a5fa",   // díry (světlejší odstíny – náhled je na tmavém podkladu)
  outer: "#fb923c",   // obrys
  rapid: "#94a3b8",   // přejezd
  lifted: "#f87171",  // přejezd nad vyříznutou plochou
};

/** Zobrazované okno v souřadnicích tabule (y nahoru). */
interface View {
  x: number;
  y: number;
  w: number;
  h: number;
}

function toPath(pts: Pt[]): string {
  if (pts.length === 0) return "";
  let d = `M${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length; i++) d += `L${pts[i][0]} ${pts[i][1]}`;
  return d;
}

interface Props {
  preview: Preview;
}

export default function PathPreview({ preview }: Props) {
  const { sheet, part, ops } = preview;
  const parts = preview.parts.length > 0 ? preview.parts : [part];
  const full: View = useMemo(() => ({ x: 0, y: 0, w: sheet.x, h: sheet.y }), [sheet.x, sheet.y]);
  const [view, setView] = useState<View>(full);
  const [step, setStep] = useState(ops.length);
  const [playing, setPlaying] = useState(false);
  const [showRapids, setShowRapids] = useState(true);
  const [zoomMode, setZoomMode] = useState<"full" | "part" | "free">("full");
  const svgRef = useRef<SVGSVGElement | null>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);

  // nový výsledek -> celé zobrazení, všechny operace
  useEffect(() => {
    setView(full);
    setZoomMode("full");
    setStep(ops.length);
    setPlaying(false);
  }, [full, ops.length]);

  // přehrávání pořadí pálení
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      setStep((s) => {
        if (s >= ops.length) {
          setPlaying(false);
          return s;
        }
        return s + 1;
      });
    }, 90);
    return () => window.clearInterval(id);
  }, [playing, ops.length]);

  const paths = useMemo(
    () => ops.map((o) => ({ cut: toPath(o.cut), travel: toPath(o.travel) })),
    [ops],
  );

  // ---- převod pixelů na souřadnice tabule (SVG: preserveAspectRatio = meet)
  const scaleOf = (r: DOMRect, v: View) => Math.min(r.width / v.w, r.height / v.h);

  const toWorld = (clientX: number, clientY: number, v: View): Pt | null => {
    const svg = svgRef.current;
    if (!svg) return null;
    const r = svg.getBoundingClientRect();
    const s = scaleOf(r, v);
    const offX = (r.width - v.w * s) / 2;
    const offY = (r.height - v.h * s) / 2;
    return [v.x + (clientX - r.left - offX) / s, v.y + v.h - (clientY - r.top - offY) / s];
  };

  // kolečko = zoom kolem kurzoru (nativní listener kvůli preventDefault)
  const viewRef = useRef(view);
  viewRef.current = view;
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const v = viewRef.current;
      const p = toWorld(e.clientX, e.clientY, v);
      if (!p) return;
      const f = e.deltaY < 0 ? 0.8 : 1.25;
      const w = Math.min(Math.max(v.w * f, 5), full.w * 1.5);
      const k = w / v.w;
      setZoomMode("free");
      setView({ x: p[0] - (p[0] - v.x) * k, y: p[1] - (p[1] - v.y) * k, w, h: v.h * k });
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [full.w]);

  const onPointerDown = (e: ReactPointerEvent<SVGSVGElement>) => {
    drag.current = { x: e.clientX, y: e.clientY };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: ReactPointerEvent<SVGSVGElement>) => {
    const d = drag.current;
    const svg = svgRef.current;
    if (!d || !svg) return;
    const s = scaleOf(svg.getBoundingClientRect(), view);
    const dx = (e.clientX - d.x) / s;
    const dy = (e.clientY - d.y) / s;
    drag.current = { x: e.clientX, y: e.clientY };
    if (dx !== 0 || dy !== 0) setZoomMode("free");
    setView((v) => ({ ...v, x: v.x - dx, y: v.y + dy }));
  };
  const onPointerUp = () => {
    drag.current = null;
  };

  const fitPart = () =>
    setView({ x: part.x - 20, y: part.y - 20, w: part.w + 40, h: Math.max(part.h + 40, 1) });

  const current = step > 0 ? ops[step - 1] : null;
  const markerR = view.w / 280;
  // viewBox je v souřadnicích s osou y dolů; skupina níž převrací tabuli (y nahoru)
  const viewBox = `${view.x} ${sheet.y - (view.y + view.h)} ${view.w} ${view.h}`;

  return (
    <div className="flex h-full min-h-[420px] flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2.5 text-sm">
        <button
          type="button"
          onClick={() => {
            if (step >= ops.length) setStep(0);
            setPlaying((p) => !p);
          }}
          aria-label={playing ? "Pauza" : "Přehrát pořadí"}
          className="inline-flex items-center gap-2 rounded-lg bg-sky-500/15 px-3 py-1.5 font-medium text-sky-200
                     ring-1 ring-sky-500/50 transition hover:bg-sky-500/25"
        >
          <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            {playing ? <path d="M4 2h3v12H4zM9 2h3v12H9z" /> : <path d="M4 2.5v11l9-5.5z" />}
          </svg>
          {playing ? "Pauza" : "Přehrát"}
        </button>
        <input
          type="range"
          min={0}
          max={ops.length}
          value={step}
          onChange={(e) => {
            setPlaying(false);
            setStep(Number(e.target.value));
          }}
          aria-label="Pořadí pálení"
          className="min-w-40 flex-1"
        />
        <span className="min-w-[7.5rem] rounded-md bg-slate-900/80 px-2 py-1 text-center text-xs tabular-nums text-slate-300">
          {current
            ? `${current.n}/${ops.length} · ${current.kind === "inner" ? "díra" : "obrys"}${
                parts.length > 1 ? ` · kus ${current.part}/${parts.length}` : ""
              }`
            : `0/${ops.length}`}
        </span>
        <div className="flex w-full flex-wrap items-center gap-2.5 sm:w-auto">
          <button
            type="button"
            aria-pressed={showRapids}
            onClick={() => setShowRapids((v) => !v)}
            className={`chip py-1 ${showRapids ? "chip-on" : ""}`}
          >
            přejezdy
          </button>
          <div className="segmented" role="group" aria-label="Zobrazení">
            <button type="button" aria-pressed={zoomMode === "full"} onClick={() => { setView(full); setZoomMode("full"); }}>
              celá tabule
            </button>
            <button type="button" aria-pressed={zoomMode === "part"} onClick={() => { fitPart(); setZoomMode("part"); }}>
              díl
            </button>
          </div>
        </div>
      </div>

      <svg
        ref={svgRef}
        viewBox={viewBox}
        preserveAspectRatio="xMidYMid meet"
        className="min-h-0 flex-1 touch-none cursor-grab rounded-xl border border-slate-800 bg-slate-950/80
                   active:cursor-grabbing"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        role="img"
        aria-label="Náhled dráhy řezu na tabuli"
      >
        <g transform={`translate(0 ${sheet.y}) scale(1 -1)`} fill="none">
          <rect x={0} y={0} width={sheet.x} height={sheet.y} stroke="#94a3b8" strokeWidth={1.5}
                vectorEffect="non-scaling-stroke" />
          {parts.map((p, i) => (
            <rect key={i} x={p.x} y={p.y} width={p.w} height={p.h} stroke="#94a3b8" strokeWidth={1}
                  strokeDasharray="6 4" vectorEffect="non-scaling-stroke" />
          ))}

          {ops.map((o, i) => {
            if (i >= step) return null;
            const isCurrent = i === step - 1;
            return (
              <g key={o.n}>
                {showRapids && o.travel.length > 1 && (
                  <path
                    d={paths[i].travel}
                    stroke={o.lifted ? COLOR.lifted : COLOR.rapid}
                    strokeWidth={isCurrent ? 2 : 1}
                    strokeDasharray="5 4"
                    vectorEffect="non-scaling-stroke"
                  />
                )}
                <path
                  d={paths[i].cut}
                  stroke={COLOR[o.kind]}
                  strokeWidth={isCurrent ? 3 : 1.5}
                  strokeLinejoin="round"
                  vectorEffect="non-scaling-stroke"
                />
              </g>
            );
          })}

          {current && (
            <circle cx={current.pierce[0]} cy={current.pierce[1]} r={markerR} fill="#16a34a" stroke="none" />
          )}
        </g>
      </svg>

      <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-slate-400">
        <Legend color={COLOR.inner} label="díry (pálí se první)" />
        <Legend color={COLOR.outer} label="vnější obrys (naposled)" />
        <Legend color={COLOR.rapid} label="přejezd mimo vyříznuté díry" dashed />
        <Legend color={COLOR.lifted} label="přejezd nad vyříznutou plochou" dashed />
        <span>kolečko = zoom, tažení = posun</span>
      </div>
    </div>
  );
}

function Legend({ color, label, dashed = false }: { color: string; label: string; dashed?: boolean }) {
  return (
    <span className="flex items-center gap-1.5">
      <svg width="22" height="6" aria-hidden="true">
        <line x1="0" y1="3" x2="22" y2="3" stroke={color} strokeWidth="2" strokeDasharray={dashed ? "5 3" : undefined} />
      </svg>
      {label}
    </span>
  );
}
