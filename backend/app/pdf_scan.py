"""Naskenované PDF -> obrázek PNG v původním rozlišení skenu. Díl z něj pak přečte prohlížeč (frontend/src/trace.ts)."""
from __future__ import annotations

import io
import threading
from typing import Tuple

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from .pdf_reader import PdfError

MAX_PIXELS = 32e6           # paměť bezplatného hostingu; A2 na 300 dpi se vejde celá
_LOCK = threading.Lock()    # PDFium neumí běžet ve více vláknech najednou


def scan_png(content: bytes) -> Tuple[bytes, int]:
    """První strana PDF jako šedý obrázek a počet stran."""
    with _LOCK:
        try:
            pdf = pdfium.PdfDocument(content)
        except pdfium.PdfiumError as exc:
            raise PdfError("PDF se nepodařilo otevřít.") from exc
        try:
            page = pdf[0]
            w, h = page.get_size()
            if w <= 0 or h <= 0:
                raise PdfError("Strana v PDF nemá velikost.")
            image = page.render(scale=min(_native(page, w), (MAX_PIXELS / (w * h)) ** 0.5), grayscale=True).to_pil().convert("L")
            pages = len(pdf)
        except pdfium.PdfiumError as exc:
            raise PdfError("Stranu z PDF se nepodařilo převést na obrázek.") from exc
        finally:
            pdf.close()
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=3)
    return out.getvalue(), pages


def _native(page: "pdfium.PdfPage", width: float) -> float:
    """Zvětšení, při kterém má největší obrázek na straně své původní rozlišení (aspoň 200 dpi)."""
    best, scale = 0.0, 200 / 72
    for o in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]):
        x0, y0, x1, y1 = o.get_bounds()
        px, py = o.get_px_size()
        area = (x1 - x0) * (y1 - y0)
        if area > best and x1 > x0 and y1 > y0:
            # otočená strana může mít obrázek na ležato
            best, scale = area, max(200 / 72, (px * py / area) ** 0.5)
    return scale
