import { useEffect, useRef, useState } from "react";
import DxfConverter from "./components/DxfConverter";
import DxfCheck from "./components/DxfCheck";
import PathPreview from "./components/PathPreview";
import type { CheckResult, ConvertResponse } from "./types";

export default function App() {
  const [result, setResult] = useState<ConvertResponse | null>(null);
  const previewRef = useRef<HTMLDivElement | null>(null);
  const [check, setCheck] = useState<CheckResult | null>(null);

  // na mobilu (náhled je pod formulářem) po převodu odrolovat na dráhu řezu
  useEffect(() => {
    if (result && window.innerWidth < 1024) previewRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [result]);

  return (
    <div className="mx-auto flex min-h-screen max-w-[1500px] flex-col gap-6 p-4 lg:p-6">
      <header>
        <h1 className="text-xl font-semibold">DXF → LST</h1>
        <p className="text-sm text-slate-500">
          Pálicí plán pro Trumpf TruLaser (Sinumerik 840D): díry před obrysem, nájezd z odpadu, přesah, přejezdy mimo
          vyříznuté díry.
        </p>
      </header>

      <main className="grid flex-1 grid-cols-1 gap-6 lg:grid-cols-[360px_1fr]">
        <DxfConverter onResult={setResult} onCheck={setCheck} />

        <div ref={previewRef} className="min-h-[420px] scroll-mt-2">
          {result ? (
            <PathPreview preview={result.preview} />
          ) : check ? (
            <DxfCheck check={check} />
          ) : (
            <div className="flex h-full min-h-[420px] items-center justify-center rounded-xl border border-dashed
                            border-slate-300 text-sm text-slate-500 dark:border-slate-700">
              Po nahrání DXF se zde zobrazí kontrola výkresu, po převodu dráha řezu na tabuli.
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
