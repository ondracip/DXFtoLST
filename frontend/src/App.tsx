import { useState } from "react";
import DxfConverter from "./components/DxfConverter";
import PathPreview from "./components/PathPreview";
import type { ConvertResponse } from "./types";

export default function App() {
  const [result, setResult] = useState<ConvertResponse | null>(null);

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
        <DxfConverter onResult={setResult} />

        <div className="min-h-[420px]">
          {result ? (
            <PathPreview preview={result.preview} />
          ) : (
            <div className="flex h-full min-h-[420px] items-center justify-center rounded-xl border border-dashed
                            border-slate-300 text-sm text-slate-500 dark:border-slate-700">
              Zde se po převodu zobrazí dráha řezu na tabuli.
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
