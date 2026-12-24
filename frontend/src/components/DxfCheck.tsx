import { useMemo } from "react";
import type { CheckResult, Pt } from "../types";

function toPath(pts: Pt[]): string {
  if (pts.length === 0) return "";
  let d = `M${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length; i++) d += `L${pts[i][0]} ${pts[i][1]}`;
  return d;
}

/** Náhled kontroly DXF: v pořádku šedě, otevřené řetězce a duplicity červeně, díl větší než tabule červený rámeček. */
export default function DxfCheck({ check }: { check: CheckResult }) {
  const box = check.bbox;
  const view = useMemo(() => {
    const pts: Pt[] = [...check.gaps];
    for (const p of [...check.ok_paths, ...check.open_paths, ...check.dup_paths]) pts.push(...p);
    if (pts.length === 0) return { x: 0, y: 0, w: 100, h: 100 };
    const xs = pts.map((p) => p[0]);
    const ys = pts.map((p) => p[1]);
    const x0 = Math.min(...xs);
    const y0 = Math.min(...ys);
    const w = Math.max(...xs) - x0 || 1;
    const h = Math.max(...ys) - y0 || 1;
    const pad = 0.05 * Math.max(w, h);
    return { x: x0 - pad, y: y0 - pad, w: w + 2 * pad, h: h + 2 * pad };
  }, [check]);

  const stroke = Math.max(view.w, view.h) / 700;
  const red = "#f87171";
  return (
    <figure className="flex h-full flex-col gap-2">
      <svg
        role="img"
        aria-label="Náhled kontroly DXF"
        viewBox={`${view.x} ${-(view.y + view.h)} ${view.w} ${view.h}`}
        className="h-[60vh] min-h-[320px] w-full rounded-xl border border-slate-800 bg-slate-950/80"
      >
        <g transform="scale(1,-1)" fill="none" strokeLinejoin="round" strokeLinecap="round">
          {check.ok_paths.map((p, i) => (
            <path key={`o${i}`} d={toPath(p)} stroke="#cbd5e1" strokeWidth={stroke} />
          ))}
          {check.dup_paths.map((p, i) => (
            <path key={`d${i}`} d={toPath(p)} stroke={red} strokeWidth={stroke * 3} strokeDasharray={`${stroke * 6} ${stroke * 4}`} />
          ))}
          {check.open_paths.map((p, i) => (
            <path key={`n${i}`} d={toPath(p)} stroke={red} strokeWidth={stroke * 2.5} />
          ))}
          {(check.spur_paths ?? []).map((p, i) => (
            <path key={`s${i}`} d={toPath(p)} stroke="#fbbf24" strokeWidth={stroke * 2} strokeDasharray={`${stroke * 4} ${stroke * 3}`} />
          ))}
          {(check.repaired ?? []).map((g, i) => (
            <circle key={`r${i}`} cx={g[0]} cy={g[1]} r={stroke * 6} stroke="#34d399" strokeWidth={stroke * 2} />
          ))}
          {(check.bridges ?? []).map((g, i) => (
            <circle key={`b${i}`} cx={g[0]} cy={g[1]} r={stroke * 6} stroke="#fb923c" strokeWidth={stroke * 2} />
          ))}
          {check.gaps.map((g, i) => (
            <circle key={`g${i}`} cx={g[0]} cy={g[1]} r={stroke * 7} stroke={red} strokeWidth={stroke * 2} />
          ))}
          {check.oversize && box && (
            <rect x={box[0]} y={box[1]} width={box[2] - box[0]} height={box[3] - box[1]} stroke={red}
                  strokeWidth={stroke * 3} strokeDasharray={`${stroke * 12} ${stroke * 6}`} />
          )}
        </g>
      </svg>
      <figcaption className="text-xs text-slate-400">
        Kontrola před převodem: šedě uzavřené kontury, <span className="text-orange-400">oranžově</span> můstky
        (nepálí se), <span className="text-emerald-400">zeleně</span> spojené mezery,{" "}
        <span className="text-amber-300">žlutě</span> vynechané přečnívající čáry, <span className="text-red-400">červeně</span>{" "}
        neopravené otevřené řetězce (kroužky = konce), duplicity (čárkovaně) a díl větší než tabule (rámeček).
      </figcaption>
    </figure>
  );
}
