"""PDF z CADu -> díly: syntetické výkresy s rámečkem, razítkem, kótami, osami a bočním pohledem."""
from __future__ import annotations

import io
import math

import pytest

pytest.importorskip("pdfminer")
canvas_mod = pytest.importorskip("reportlab.pdfgen.canvas")

from app.pdf_reader import PT, PdfError, read_pdf  # noqa: E402

MM = 1 / PT


def drawing(scale=2.0, poly=False, same_width=False, split=True, text="Měřítko 1:2", dims=True) -> bytes:
    """Deska 200 × 120, R15, 4× Ø14 (25 od kraje), drážka 60 × 18 uprostřed; na papíře zmenšená ``scale``×."""
    buf = io.BytesIO()
    c = canvas_mod.Canvas(buf, pagesize=(297 * MM, 210 * MM))
    c.scale(MM, MM)
    thick, thin = (0.25, 0.25) if same_width else (0.5, 0.18)
    c.setLineWidth(thick)
    c.rect(10, 10, 277, 190)                                    # rámeček
    c.setLineWidth(thin)
    for i in range(4):
        c.rect(187, 10 + 8 * i, 60, 8)                          # razítko
        c.rect(247, 10 + 8 * i, 40, 8)
    c.setFont("Helvetica", 4)
    c.drawString(190, 12, text)
    ox, oy, k = 60, 90, 1 / scale

    def P(x, y):
        return ox + x * k, oy + y * k

    def line(x0, y0, x1, y1):
        c.line(*P(x0, y0), *P(x1, y1))

    def arc(cx, cy, r, a0, sweep):
        x, y = P(cx, cy)
        r *= k
        if poly:                                                # CAD, který oblouky kreslí úsečkami
            n = max(8, int(abs(sweep) / 7.5))
            p = [(x + r * math.cos(math.radians(a0 + sweep * i / n)), y + r * math.sin(math.radians(a0 + sweep * i / n)))
                 for i in range(n + 1)]
            for a, b in zip(p, p[1:]):
                c.line(*a, *b)
        else:
            c.arc(x - r, y - r, x + r, y + r, a0, sweep)

    c.setLineWidth(thick)
    W, H, R = 200, 120, 15
    line(R, 0, W - R, 0); line(W, R, W, H - R); line(W - R, H, R, H); line(0, H - R, 0, R)   # noqa: E702
    arc(W - R, R, R, -90, 90); arc(W - R, H - R, R, 0, 90); arc(R, H - R, R, 90, 90); arc(R, R, R, 180, 90)  # noqa: E702
    for x in (25, W - 25):
        for y in (25, H - 25):
            arc(x, y, 7, 0, 360)
    line(79, 51, 121, 51); line(79, 69, 121, 69); arc(121, 60, 9, -90, 180); arc(79, 60, 9, 90, 180)  # noqa: E702
    c.rect(*P(230, 0), 10 * k, H * k)                           # boční pohled
    if dims:
        c.setLineWidth(thin)
        c.setDash([3, 1])
        line(-8, 60, W + 8, 60)
        c.setDash([])
        for x in (0, W):
            line(x, -2, x, -24)
        line(0, -20, W, -20)
        for x, s in ((0, 1), (W, -1)):                          # vyplněné šipky
            p = c.beginPath()
            p.moveTo(*P(x, -20)); p.lineTo(*P(x + 6 * s, -19)); p.lineTo(*P(x + 6 * s, -21)); p.close()   # noqa: E702
            c.drawPath(p, stroke=1, fill=1)
    c.save()
    return buf.getvalue()


@pytest.mark.parametrize("kw", [{}, {"poly": True}, {"same_width": True}, {"same_width": True, "poly": True}, {"scale": 5.0, "text": "M 1:5"}])
def test_finds_part_with_holes(kw) -> None:
    r = read_pdf(drawing(**kw))
    s = kw.get("scale", 2.0)
    p = r["parts"][0]
    assert p["scale"] == s and p["scale_from"] == "text"
    assert p["w"] * s == pytest.approx(200, abs=0.1) and p["h"] * s == pytest.approx(120, abs=0.1)
    kinds = sorted("".join(sorted(x["t"][0] for x in loop)) for loop in p["inner"])
    assert kinds == ["aall", "c", "c", "c", "c"]
    assert "".join(sorted(x["t"][0] for x in p["outer"])) == "aaaallll"
    for loop in p["inner"]:
        if loop[0]["t"] == "circle":
            assert loop[0]["r"] * s == pytest.approx(7, abs=0.05)
    assert [x["r"] * s for x in p["outer"] if x["t"] == "arc"] == pytest.approx([15] * 4, abs=0.1)


@pytest.mark.parametrize("poly", [False, True])
def test_contours_are_closed_exactly(poly) -> None:
    """Po zvětšení nesmí mezi prvky zůstat mezera (převod by ji bral jako můstek)."""
    def ends(s):
        if s["t"] == "line":
            return s["a"], s["b"]
        at = lambda a: (s["c"][0] + s["r"] * math.cos(a), s["c"][1] + s["r"] * math.sin(a))  # noqa: E731
        return at(s["a0"]), at(s["a0"] + s["sweep"])

    p = read_pdf(drawing(poly=poly))["parts"][0]
    for loop in [p["outer"], *p["inner"]]:
        if loop[0]["t"] == "circle":
            continue
        for a, b in zip(loop, loop[1:] + loop[:1]):
            assert math.dist(ends(a)[1], ends(b)[0]) < 1e-4


def test_scan_and_garbage_are_refused() -> None:
    from reportlab.lib.utils import ImageReader
    from PIL import Image

    buf = io.BytesIO()
    c = canvas_mod.Canvas(buf)
    c.drawImage(ImageReader(Image.new("RGB", (50, 50), "white")), 0, 0, 200, 200)
    c.save()
    with pytest.raises(PdfError, match="obrázek"):
        read_pdf(buf.getvalue())
    with pytest.raises(PdfError):
        read_pdf(b"%PDF-1.4 nesmysl")
    with pytest.raises(PdfError, match="není PDF"):
        read_pdf(b"abc")


def test_api() -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).post("/api/pdf", files={"file": ("a.pdf", drawing())})
    assert r.status_code == 200 and r.json()["parts"][0]["scale"] == 2 and len(r.json()["parts"][0]["inner"]) == 5
    assert TestClient(app).post("/api/pdf", files={"file": ("a.pdf", b"x")}).status_code == 422


def test_scale_from_dimensions_vertical_text_and_label() -> None:
    """Díl přes skoro celou stránku, bez rámečku a měřítka: rozměr dají kóty, tloušťku a kusy popisek."""
    buf = io.BytesIO()
    c = canvas_mod.Canvas(buf, pagesize=(297 * MM, 210 * MM))
    c.scale(MM, MM)
    W, H, k, ox, oy = 1750, 1330, 1 / 7.3, 30, 20
    c.setLineWidth(0.5)
    c.rect(ox, oy, W * k, H * k)
    c.setLineWidth(0.18)

    def arrow(x, y, dx, dy):
        p = c.beginPath()
        p.moveTo(x, y)
        p.lineTo(x + 3 * dx - 0.5 * dy, y + 3 * dy + 0.5 * dx)
        p.lineTo(x + 3 * dx + 0.5 * dy, y + 3 * dy - 0.5 * dx)
        p.close()
        c.drawPath(p, stroke=0, fill=1)

    x1, y1 = ox + W * k, oy + H * k
    c.line(ox, 10, x1, 10); c.line(ox, oy, ox, 8); c.line(x1, oy, x1, 8)                    # noqa: E702
    arrow(ox, 10, 1, 0); arrow(x1, 10, -1, 0)                                              # noqa: E702
    c.line(20, oy, 20, y1); c.line(ox, oy, 18, oy); c.line(ox, y1, 18, y1)                  # noqa: E702
    arrow(20, oy, 0, 1); arrow(20, y1, 0, -1)                                              # noqa: E702
    c.setFont("Helvetica", 4)
    c.drawString(140, 11, "1750")
    c.drawString(120, 100, "20mm, S235JR, 6x")
    c.saveState()
    c.translate(19, 100)
    c.rotate(90)
    c.drawString(0, 0, "1330")
    c.restoreState()
    c.save()
    p = read_pdf(buf.getvalue())["parts"][0]
    assert p["scale_from"] == "dims" and p["checked"] == [2, 2]
    assert p["w"] * p["scale"] == pytest.approx(W, abs=0.3) and p["h"] * p["scale"] == pytest.approx(H, abs=0.3)
    assert p["label"]["thickness"] == 20 and p["label"]["quantity"] == 6 and p["label"]["material"] == "S235JR"
