import { useEffect, useRef, useState } from "react";
import DxfConverter from "./components/DxfConverter";
import DxfCheck from "./components/DxfCheck";
import PathPreview from "./components/PathPreview";
import { pingHealth } from "./api";
import type { CheckResult, ConvertResponse } from "./types";

export default function App() {
  const [result, setResult] = useState<ConvertResponse | null>(null);
  const previewRef = useRef<HTMLDivElement | null>(null);
  const [check, setCheck] = useState<CheckResult | null>(null);

  // Bezplatný Render uspává server: hned po otevření ho probudit; trvá-li odpověď déle, ukázat proč se čeká.
  const [waking, setWaking] = useState(false);
  useEffect(() => {
    let done = false;
    const t = window.setTimeout(() => {
      if (!done) setWaking(true);
    }, 2500);
    pingHealth().finally(() => {
      done = true;
      window.clearTimeout(t);
      setWaking(false);
    });
    return () => window.clearTimeout(t);
  }, []);

  // na mobilu (náhled je pod formulářem) po převodu odrolovat na dráhu řezu
  useEffect(() => {
    if (result && window.innerWidth < 1024) previewRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [result]);

  return (
    <div className="mx-auto flex min-h-screen max-w-[1500px] flex-col gap-6 p-4 lg:p-6">
      <header className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <h1 className="m-0">
          <img src="/logo.webp" width={245} height={95} alt="DXF → LST – CNC Laser File Converter"
               className="h-16 w-auto sm:h-[95px]" />
        </h1>
        <p className="max-w-xl text-sm text-slate-300">
          Pálicí plán pro Trumpf TruLaser (Sinumerik 840D): díry před obrysem, nájezd z odpadu, přesah, přejezdy mimo
          vyříznuté díry.
        </p>
      </header>
      {waking && (
        <p role="status" className="rounded-lg border border-sky-800 bg-sky-950/80 px-3 py-2 text-sm text-sky-200">
          Probouzím server – bezplatný hosting ho po čtvrthodině nečinnosti uspí, první spuštění trvá asi minutu.
          Mezitím můžete nahrát DXF.
        </p>
      )}

      <main className="grid flex-1 grid-cols-1 gap-6 lg:grid-cols-[400px_1fr]">
        <div className="panel self-start">
          <DxfConverter onResult={setResult} onCheck={setCheck} />
        </div>

        <div ref={previewRef} className="panel min-h-[420px] scroll-mt-2">
          {result ? (
            <PathPreview preview={result.preview} />
          ) : check ? (
            <DxfCheck check={check} />
          ) : (
            <div className="flex h-full min-h-[420px] items-center justify-center rounded-xl border border-dashed
                            border-slate-600 text-sm text-slate-400">
              Po nahrání DXF se zde zobrazí kontrola výkresu, po převodu dráha řezu na tabuli.
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
