import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { NO_FINISH, safeName } from "./dxfgen";
import type { Finish } from "./dxfgen";
import { assemble, finished, num, outlineNodes, pixelWidth, shortEdges } from "./raster";
import type { Added, HoleEdit, OutlineEdit, Part } from "./raster";
import type { Traced } from "./trace";
import type { PageInfo, Request, TraceInfo } from "./trace.worker";

export type Tool = "edit" | "area" | "add";
export type Selected = { t: "hole"; key: string } | { t: "edge"; i: number } | { t: "node"; i: number } | null;
type Ask = Request extends infer R ? (R extends { id: number } ? Omit<R, "id"> : never) : never;

const IMAGE = /\.(tiff?|jpe?g|png|webp|bmp)$/i;
export const isImage = (f: File) => IMAGE.test(f.name) || /^image\//.test(f.type);

/** Stav výkresu z obrázku; počítá se ve vlákně, takže se stránka při čtení nezasekne. */
export function useRaster() {
  const worker = useRef<Worker | null>(null);
  const wait = useRef(new Map<number, { ok: (v: never) => void; bad: (e: Error) => void }>());
  const seq = useRef(0);
  const fileRef = useRef<File | null>(null);
  const run = useRef(0);          // starší odpovědi se zahodí

  const [file, setFile] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [page, setPage] = useState<PageInfo | null>(null);
  const [index, setIndex] = useState(0);
  const [holes, setHoles] = useState<number[]>([]);
  const [traced, setTraced] = useState<Traced | null>(null);
  const [image, setImage] = useState("");
  const [width, setWidth] = useState("");
  const [edits, setEdits] = useState<Record<string, HoleEdit>>({});
  const [outline, setOutline] = useState<OutlineEdit[]>([]);
  const [added, setAdded] = useState<Added[]>([]);
  const [selected, setSelected] = useState<Selected>(null);
  const [tool, setTool] = useState<Tool>("edit");
  const [name, setName] = useState("");
  const [finish, setFinish] = useState<Finish>(NO_FINISH);

  const stop = useCallback((why: string) => {
    worker.current?.terminate();
    worker.current = null;
    wait.current.forEach((w) => w.bad(new Error(why)));
    wait.current.clear();
  }, []);
  useEffect(() => () => stop("konec"), [stop]);

  const ask = useCallback(<T,>(r: Ask): Promise<T> => {
    if (!worker.current) {
      const w = new Worker(new URL("./trace.worker.ts", import.meta.url), { type: "module" });
      w.onmessage = (e: MessageEvent<{ id: number; ok?: never; error?: string }>) => {
        const p = wait.current.get(e.data.id);
        wait.current.delete(e.data.id);
        if (e.data.error) p?.bad(new Error(e.data.error)); else p?.ok(e.data.ok as never);
      };
      w.onerror = () => stop("Obrázek se nepodařilo přečíst. Na velký výkres nejspíš nestačí paměť, zkuste to na počítači.");
      worker.current = w;
    }
    const id = ++seq.current;
    return new Promise<T>((ok, bad) => {
      wait.current.set(id, { ok: ok as (v: never) => void, bad });
      worker.current!.postMessage({ ...r, id });
    });
  }, [stop]);

  const retrace = useCallback(async (part: number, list: number[], token: number) => {
    const { traced: t } = await ask<TraceInfo>({ op: "trace", part, holes: list });
    if (token !== run.current) return;
    if (!t) throw new Error("Nezbyla žádná plocha z materiálu. Vraťte některou zpět.");
    setTraced(t);
  }, [ask]);

  const show = useCallback(async (p: PageInfo, part: number, token: number) => {
    setIndex(part);
    setHoles(p.parts[part].holes);
    setEdits({});
    setOutline([]);
    setAdded([]);
    setSelected(null);
    setTraced(null);
    setWidth("");
    setTool("edit");
    const blob = await ask<Blob>({ op: "image", part });
    if (token !== run.current) return;
    setImage(URL.createObjectURL(blob));
    await retrace(part, p.parts[part].holes, token);
  }, [ask, retrace]);
  useEffect(() => () => { if (image) URL.revokeObjectURL(image); }, [image]);

  /** Spustí práci ve vlákně; chyby ukáže, výsledky staršího zadání zahodí. */
  const job = useCallback(async (text: string, f: (token: number) => Promise<void>) => {
    const token = ++run.current;
    setBusy(text);
    setError("");
    try {
      await f(token);
    } catch (e) {
      if (token === run.current) setError(e instanceof Error ? e.message : "Obrázek se nepodařilo přečíst.");
    } finally {
      if (token === run.current) setBusy("");
    }
  }, []);

  const open = useCallback((f: File, at = 0) => {
    fileRef.current = f;
    setFile(f.name);
    setPage(null);
    setTraced(null);
    setImage("");
    if (at === 0) setName("");
    setFinish((f) => ({ ...f, mirror: false, extra: "" }));   // popis a materiál bývají u série výkresů stejné
    stop("nový výkres");           // předchozí výkres hned uvolní paměť
    void job("Hledám ve výkresu díly, u velkých skenů to trvá i půl minuty…", async (token) => {
      const p = await ask<PageInfo>({ op: "open", file: f, page: at });
      if (token !== run.current) return;
      setPage(p);
      await show(p, 0, token);
    });
  }, [ask, job, show, stop]);

  const setLine = (k: number) => void job("Hledám díly…", async (token) => {
    const p = await ask<PageInfo>({ op: "line", k });
    if (token !== run.current) return;
    if (!p.parts.length) throw new Error("Při této síle čáry obrys není uzavřený. Zkuste menší.");
    setPage(p);
    await show(p, 0, token);
  });
  const choose = (part: number) => page && void job("Obkresluji díl…", (token) => show(page, part, token));

  const toggle = (list: number[]) => {
    setHoles(list);
    setOutline([]);                // jiný obrys, staré úpravy hran by nepasovaly
    setSelected(null);
    void job("Obkresluji díl…", (token) => retrace(index, list, token));
  };
  const hit = async (x: number, y: number) => {
    try {
      const id = await ask<number | null>({ op: "hit", part: index, x, y });
      if (id !== null) toggle(holes.includes(id) ? holes.filter((q) => q !== id) : [...holes, id]);
    } catch { /* výkres se mezitím vyměnil */ }
  };

  const real = num(width);
  const sized = real > 0 && real <= 20000;
  const auto = safeName(file.replace(/\.[a-z0-9]+$/i, "")) || "DIL";
  // bez zadaného rozměru se díl ukáže v bodech obrázku, stáhnout nejde
  const part: Part | null = useMemo(
    () => (traced ? assemble(traced, sized ? real : pixelWidth(traced), edits, outline, added, auto) : null),
    [traced, sized, real, edits, outline, added, auto],
  );
  const output = useMemo(() => (part && sized ? finished(part, finish, name) : null), [part, sized, finish, name]);
  const nodes = part && outlineNodes(part.outer);
  const short = part ? shortEdges(nodes, 3.2 * part.k) : [];

  return {
    file, busy, error, page, index, holes, traced, image, width, setWidth, sized, edits, setEdits, outline, setOutline, added, setAdded,
    selected, setSelected, tool, setTool, name, setName, finish, setFinish, output, part, nodes, short, open, setLine, choose, hit,
    openPage: (at: number) => fileRef.current && open(fileRef.current, at),
  };
}

export type Raster = ReturnType<typeof useRaster>;
