"""FastAPI: nahrání DXF -> LST + náhled dráhy.

Spuštění:  uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import base64
import json
import os
from typing import Any, Dict, List, Literal, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from .config import DEFAULT_SETTINGS, MAX_QUANTITY, MAX_THICKNESS, MIN_THICKNESS, thickness_rules
from .profiles import known_thicknesses
from .check import check_dxf
from .pipeline import ConversionError, ConvertResult, convert_dxf, convert_many

MAX_UPLOAD_BYTES = 25 * 1024 * 1024

app = FastAPI(title="DXF -> LST (Trumpf TruLaser)", version="1.0.0")
# komprese odpovědí: náhled drah (JSON) a soubory frontendu jsou 3–5× menší
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def _cache_headers(request, call_next):
    """Soubory z vite buildu (/assets/… s otiskem v názvu) se nemění – prohlížeč je smí držet napořád."""
    resp = await call_next(request)
    path = request.url.path
    if path.startswith("/assets/"):
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif path.endswith((".webp", ".png")):
        resp.headers["Cache-Control"] = "public, max-age=604800"
    return resp


app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Pages"],
)


class ConvertParams(BaseModel):
    """Volitelná přepsání výchozí technologie (vše v mm). Nezadané = hodnoty z config.py."""

    overcut: Optional[float] = Field(None, ge=0, le=10)
    out_arc_radius: Optional[float] = Field(None, ge=0, le=5)
    pierce_len: Optional[float] = Field(None, ge=0.5, le=30)
    approach_len: Optional[float] = Field(None, ge=0.1, le=5)
    arc_radius: Optional[float] = Field(None, ge=0.1, le=5)   # 2 mm má automaticky 0,15
    pierce_clearance: Optional[float] = Field(None, ge=0.5, le=50)
    line_clearance: Optional[float] = Field(None, ge=0, le=10)
    margin: Optional[float] = Field(None, ge=0, le=200)
    thickness: Optional[float] = Field(None, ge=MIN_THICKNESS, le=MAX_THICKNESS)
    quantity: Optional[int] = Field(None, ge=1, le=MAX_QUANTITY)
    sheet_x: Optional[float] = Field(None, ge=100, le=10000)
    sheet_y: Optional[float] = Field(None, ge=100, le=10000)
    part_gap: Optional[float] = Field(None, ge=0, le=500)
    join_tol: Optional[float] = Field(None, gt=0, le=1)
    repair_gap: Optional[float] = Field(None, ge=0, le=5)
    gap_mode: Optional[Literal["bridge", "join"]] = None
    corner_loops: Optional[bool] = None
    rotate_parts: Optional[bool] = None
    optimize_order: Optional[bool] = None

    def overrides(self) -> Dict[str, Any]:
        return self.model_dump(exclude_none=True)


async def _read(file: UploadFile, params: str):
    try:
        overrides = ConvertParams(**json.loads(params or "{}")).overrides()
    except (json.JSONDecodeError, ValidationError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=f"Neplatné parametry: {exc}") from exc

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Soubor je příliš velký (limit 25 MB).")
    if not content:
        raise HTTPException(status_code=422, detail="Soubor je prázdný.")
    return content, overrides


async def _run(file: UploadFile, params: str) -> ConvertResult:
    content, overrides = await _read(file, params)
    try:
        return await run_in_threadpool(convert_dxf, content, file.filename or "part.dxf", overrides)
    except ConversionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


MAX_FILES = 30


@app.post("/api/convert-many")
async def convert_many_api(files: List[UploadFile] = File(...), quantities: str = Form("[]"),
                           params: str = Form("{}")) -> Dict[str, Any]:
    """Více DXF (každý s počtem kusů) na jednu tabuli → jeden LST. ``quantities`` = JSON seznam počtů."""
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=422, detail=f"Najednou lze převést nejvýše {MAX_FILES} DXF.")
    try:
        qty = [int(q) for q in json.loads(quantities or "[]")]
        overrides = ConvertParams(**json.loads(params or "{}")).overrides()
    except (json.JSONDecodeError, ValidationError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Neplatné parametry: {exc}") from exc
    if len(qty) != len(files) or any(q < 0 or q > MAX_QUANTITY for q in qty):
        raise HTTPException(status_code=422, detail=f"Počet kusů u každého DXF musí být 0–{MAX_QUANTITY}.")
    items = []
    total = 0
    for f, q in zip(files, qty):
        content = await f.read(MAX_UPLOAD_BYTES + 1)
        total += len(content)
        if len(content) > MAX_UPLOAD_BYTES or total > 2 * MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Soubory jsou příliš velké (limit 25 MB na soubor, 50 MB celkem).")
        if not content:
            raise HTTPException(status_code=422, detail=f"Soubor {f.filename} je prázdný.")
        items.append((f.filename or "part.dxf", content, q))
    try:
        r = await run_in_threadpool(convert_many, items, overrides)
    except ConversionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "filename": r.filename,
        "lst_base64": base64.b64encode(r.lst).decode("ascii"),
        "stats": r.stats,
        "warnings": r.warnings,
        "preview": r.preview,
    }


@app.post("/api/check")
async def check(file: UploadFile = File(...), params: str = Form("{}")) -> Dict[str, Any]:
    """Kontrola DXF před převodem: otevřené kontury, duplicity, velikost vůči tabuli + kresba k obarvení."""
    content, overrides = await _read(file, params)
    try:
        return await run_in_threadpool(check_dxf, content, overrides)
    except ConversionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


_NO_PDF = ("Chybí knihovna pro PDF. Ve složce backend spusťte: "
           ".venv\\Scripts\\python.exe -m pip install -r requirements.txt")


@app.post("/api/pdf")
async def pdf_parts(file: UploadFile = File(...)) -> Dict[str, Any]:
    """Díly (obrys + otvory) nalezené ve vektorovém PDF; měřítko a výběr potvrzuje uživatel ve frontendu."""
    try:
        from .pdf_reader import PdfError, PdfScan, read_pdf
    except ImportError as exc:      # místní instalace bez nové knihovny – zbytek aplikace musí běžet dál
        raise HTTPException(status_code=501, detail=_NO_PDF) from exc
    content = await _pdf_bytes(file)
    try:
        return await run_in_threadpool(read_pdf, content)
    except PdfScan as exc:          # 415 = frontend si řekne o obrázek (/api/pdf-image)
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except PdfError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/pdf-image")
async def pdf_image(file: UploadFile = File(...)) -> Response:
    """První strana naskenovaného PDF jako PNG; díl v ní hledá prohlížeč stejně jako u TIF."""
    try:
        from .pdf_reader import PdfError
        from .pdf_scan import scan_png
    except ImportError as exc:
        raise HTTPException(status_code=501, detail=_NO_PDF) from exc
    content = await _pdf_bytes(file)
    try:
        png, pages = await run_in_threadpool(scan_png, content)
    except PdfError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(png, media_type="image/png", headers={"X-Pages": str(pages), "Cache-Control": "no-store"})


async def _pdf_bytes(file: UploadFile) -> bytes:
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Soubor je příliš velký (limit 25 MB).")
    return content


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/lead-defaults")
def lead_defaults(thickness: float = 5.0) -> Dict[str, Any]:
    """Automaticky dopočtené hodnoty pro danou tloušťku (zobrazují se ve formuláři jako výchozí)."""
    try:
        rules = thickness_rules(thickness)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    cfg = DEFAULT_SETTINGS.with_overrides({"thickness": thickness})
    return {
        "thickness": thickness,
        "values": {**rules, "repair_gap": DEFAULT_SETTINGS.repair_gap},
        "tech_matched": cfg.tech_matched,
        "note": cfg.tech_note(),
        "table": cfg.tech.table,
        "known_thicknesses": known_thicknesses(),
    }


@app.post("/api/convert")
async def convert(file: UploadFile = File(...), params: str = Form("{}")) -> Dict[str, Any]:
    """JSON: LST (base64, kódování cp1250), statistiky, varování a náhled drah."""
    r = await _run(file, params)
    return {
        "filename": r.filename,
        "lst_base64": base64.b64encode(r.lst).decode("ascii"),
        "stats": r.stats,
        "warnings": r.warnings,
        "preview": r.preview,
    }


@app.post("/api/convert/lst")
async def convert_raw(file: UploadFile = File(...), params: str = Form("{}")) -> Response:
    """Přímo soubor .LST ke stažení (pro curl / skripty)."""
    r = await _run(file, params)
    return Response(
        content=r.lst,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{r.filename}"'},
    )


# --- Nasazení na web: hotový frontend (vite build) se servíruje ze stejné adresy jako API ---------------------
_STATIC = os.environ.get("STATIC_DIR", "")
if _STATIC and os.path.isdir(_STATIC):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_STATIC, html=True), name="frontend")
