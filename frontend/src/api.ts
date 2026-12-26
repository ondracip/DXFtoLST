import type { CheckResult, ConvertParams, ConvertResponse, LeadDefaults, PdfResult } from "./types";

const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const body: unknown = await res.json();
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (detail !== undefined) return JSON.stringify(detail);
  } catch {
    /* odpověď není JSON */
  }
  return `${res.status} ${res.statusText}`.trim();
}

export async function convertDxf(
  file: File,
  params: ConvertParams,
  signal?: AbortSignal,
): Promise<ConvertResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("params", JSON.stringify(params));
  const res = await fetch(`${API_BASE}/api/convert`, { method: "POST", body: form, signal });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  return (await res.json()) as ConvertResponse;
}

export async function convertMany(
  items: { file: File; qty: number }[],
  params: ConvertParams,
  signal?: AbortSignal,
): Promise<ConvertResponse> {
  const form = new FormData();
  for (const it of items) form.append("files", it.file);
  form.append("quantities", JSON.stringify(items.map((it) => it.qty)));
  form.append("params", JSON.stringify(params));
  const res = await fetch(`${API_BASE}/api/convert-many`, { method: "POST", body: form, signal });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  return (await res.json()) as ConvertResponse;
}

export async function checkDxf(file: File, params: ConvertParams, signal?: AbortSignal): Promise<CheckResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("params", JSON.stringify(params));
  const res = await fetch(`${API_BASE}/api/check`, { method: "POST", body: form, signal });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  return (await res.json()) as CheckResult;
}

export async function fetchLeadDefaults(thickness: number, signal?: AbortSignal): Promise<LeadDefaults> {
  const res = await fetch(`${API_BASE}/api/lead-defaults?thickness=${encodeURIComponent(thickness)}`, { signal });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  return (await res.json()) as LeadDefaults;
}

/** Díly nalezené ve výkresu PDF z CADu. */
export async function readPdf(file: File): Promise<PdfResult> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/api/pdf`, { method: "POST", body: form });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  return (await res.json()) as PdfResult;
}

/** První strana naskenovaného PDF jako obrázek PNG. */
export async function pdfScan(file: File): Promise<{ file: File; pages: number }> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/api/pdf-image`, { method: "POST", body: form });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  const png = await res.blob();
  return { file: new File([png], file.name.replace(/\.pdf$/i, "") + ".png", { type: "image/png" }), pages: Number(res.headers.get("X-Pages")) || 1 };
}

/** Base64 -> bajty (LST je v cp1250, proto se nesmí převádět přes text). */
export function lstBlob(base64: string): Blob {
  const bin = atob(base64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type: "application/octet-stream" });
}

export function downloadLst(result: ConvertResponse): void {
  const url = URL.createObjectURL(lstBlob(result.lst_base64));
  const a = document.createElement("a");
  a.href = url;
  a.download = result.filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** Probuzení serveru (bezplatný hosting ho po nečinnosti uspí). Chyby se ignorují. */
export async function pingHealth(): Promise<void> {
  try {
    await fetch(`${API_BASE}/api/health`, { cache: "no-store" });
  } catch {
    /* server nedostupný – ukáže se až u převodu */
  }
}
