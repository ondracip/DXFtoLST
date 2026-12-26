import { useEffect, useMemo, useRef, useState } from "react";
import DxfConverter from "./components/DxfConverter";
import DxfCheck from "./components/DxfCheck";
import PathPreview from "./components/PathPreview";
import DxfGenerator from "./components/DxfGenerator";
import DrawingPreview from "./components/DrawingPreview";
import PdfImport from "./components/PdfImport";
import PdfPreview from "./components/PdfPreview";
import { pdfDrawing } from "./pdfmarks";
import type { PdfState } from "./pdfmarks";
import RasterImport from "./components/RasterImport";
import RasterPreview from "./components/RasterPreview";
import { useRaster } from "./useRaster";
import { build, initialDrafts } from "./dxfgen";
import type { ShapeKind } from "./dxfgen";
import { pingHealth } from "./api";
import type { CheckResult, ConvertResponse, Incoming } from "./types";

export default function App() {
  const [result, setResult] = useState<ConvertResponse | null>(null);
  const previewRef = useRef<HTMLDivElement | null>(null);
  const [check, setCheck] = useState<CheckResult | null>(null);

  // generátor DXF: stav je tady, aby přepnutí záložky rozpracovaný výkres nesmazalo
  const [tab, setTab] = useState<"convert" | "draw">("convert");
  const [shape, setShape] = useState<ShapeKind>("rect");
  const [drafts, setDrafts] = useState(initialDrafts);
  const [drawName, setDrawName] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [incoming, setIncoming] = useState<Incoming[]>([]);
  const drawing = useMemo(() => build(shape, drafts[shape]), [shape, drafts]);
  const [source, setSource] = useState<"form" | "pdf">("form");
  const [pdfs, setPdfs] = useState<PdfState[]>([]);
  const [pdfActive, setPdfActive] = useState(0);
  const raster = useRaster();
  const [asImage, setAsImage] = useState(false);   // naposledy vybraný výkres je obrázek, ne PDF
  const fromPdfs = useMemo(() => pdfs.map(pdfDrawing), [pdfs]);
  const fromPdf = fromPdfs[pdfActive] ?? null;
  const use = (items: Incoming[]) => {
    setIncoming(items);
    setTab("convert");
    window.scrollTo({ top: 0 });
  };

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

      <nav className="segmented self-start" aria-label="Režim aplikace">
        <button type="button" aria-pressed={tab === "convert"} onClick={() => setTab("convert")}>Generování LST</button>
        <button type="button" aria-pressed={tab === "draw"} onClick={() => setTab("draw")}>Generování DXF</button>
      </nav>

      <main className="grid flex-1 grid-cols-1 gap-6 lg:grid-cols-[400px_1fr]">
        {/* převod zůstává připojený i při kreslení, aby se neztratily nahrané výkresy a nastavení */}
        <div className={`panel self-start ${tab === "convert" ? "" : "hidden"}`}>
          <DxfConverter onResult={setResult} onCheck={setCheck} incoming={incoming} />
        </div>
        {tab === "draw" && (
          <>
            {/* na mobilu je náhled nahoře a drží se při posouvání, aby byla změna rozměru hned vidět */}
            <div className="panel sticky top-0 z-10 !bg-slate-950 lg:order-last lg:top-4 lg:self-start">
              {source === "form" ? (
                <DrawingPreview drawing={drawing} selected={selected} onSelect={setSelected} />
              ) : asImage ? (
                <RasterPreview r={raster} />
              ) : fromPdf ? (
                <PdfPreview key={pdfs[pdfActive].file} state={pdfs[pdfActive]} drawing={fromPdf}
                            onChange={(s) => setPdfs((prev) => prev.map((p, i) => (i === pdfActive ? s : p)))} />
              ) : (
                <div className="flex min-h-[170px] items-center justify-center rounded-xl border border-dashed border-slate-600
                                p-4 text-center text-sm text-slate-400">
                  Po nahrání výkresu se zde zobrazí vybraný díl.
                </div>
              )}
            </div>
            <div className="panel flex min-w-0 flex-col gap-4 self-start">
              <div className="segmented self-start" role="group" aria-label="Z čeho vytvořit DXF">
                <button type="button" aria-pressed={source === "form"} onClick={() => setSource("form")}>Popis a rozměry</button>
                <button type="button" aria-pressed={source === "pdf"} onClick={() => setSource("pdf")}>Výkres PDF, TIF, JPG</button>
              </div>
              {source === "pdf" ? (
                <>
                  <PdfImport items={pdfs} hidden={asImage} drawings={fromPdfs} active={pdfActive} onUse={use}
                             onItems={(f) => { setPdfs(() => f(pdfs)); setAsImage(false); }} onActive={setPdfActive}
                             onImage={(f) => { setAsImage(true); raster.open(f); }} />
                  {asImage && pdfs.length > 0 && (
                    <button type="button" className="self-start text-xs text-sky-300 hover:underline" onClick={() => setAsImage(false)}>
                      Zpět na výkresy PDF ({pdfs.length})
                    </button>
                  )}
                  {!asImage && raster.file && (
                    <button type="button" className="self-start text-xs text-sky-300 hover:underline" onClick={() => setAsImage(true)}>
                      Zpět na obrázek {raster.file}
                    </button>
                  )}
                  {asImage && <RasterImport r={raster} onUse={(file) => use([{ file }])} />}
                </>
              ) : (
              <DxfGenerator
                kind={shape}
                draft={drafts[shape]}
                drawing={drawing}
                name={drawName}
                selected={selected}
                onKind={(k) => {
                  setShape(k);
                  setSelected(null);
                }}
                onDraft={(d) => setDrafts((all) => ({ ...all, [shape]: d }))}
                onName={setDrawName}
                onSelect={setSelected}
                onParsed={(k, d) => {
                  setShape(k);
                  setDrafts((all) => ({ ...all, [k]: d }));
                  setSelected(null);
                }}
                onUse={(file) => use([{ file }])}
              />
              )}
            </div>
          </>
        )}

        <div ref={previewRef} className={`panel min-h-[420px] scroll-mt-2 ${tab === "convert" ? "" : "hidden"}`}>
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
