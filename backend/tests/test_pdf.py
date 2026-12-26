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


# --- výkres s popisy vytištěnými jako čáry, rozvinem a gravírováním -------------------------------------------------

def stroke_drawing(yellow=False, legend=False, frame=True) -> bytes:
    """Rozvin 1000 × 400 v měřítku 1:10; kóty i nadpis jsou čáry, šipky vyšrafované, uvnitř 12 poloh plechů a 2 díry."""
    from app.vector_text import _GLYPHS

    buf = io.BytesIO()
    c = canvas_mod.Canvas(buf, pagesize=(420 * MM, 297 * MM))
    c.scale(MM, MM)

    def poly(pts):
        p = c.beginPath()
        p.moveTo(*pts[0])
        for q in pts[1:]:
            p.lineTo(*q)
        c.drawPath(p)

    def word(s, x, y, h, up=False):
        for ch in s:
            for ln in _GLYPHS[ch]:
                g = [((q[0] + 28) / 100 * h, q[1] / 100 * h) for q in ln]
                poly([(x - b, y + a) if up else (x + a, y + b) for a, b in g])
            x, y = (x, y + 0.78 * h) if up else (x + 0.78 * h, y)

    def arrow(x, y, dx, dy):
        tip, a, b = (x, y), (x - 3.5 * dx - 0.45 * dy, y - 3.5 * dy + 0.45 * dx), (x - 3.5 * dx + 0.45 * dy, y - 3.5 * dy - 0.45 * dx)
        for p, q in ((tip, a), (a, b), (b, tip)):
            poly([p, q])
        for i in range(1, 6):
            poly([tip, (a[0] + (b[0] - a[0]) * i / 6, a[1] + (b[1] - a[1]) * i / 6)])

    if frame:
        c.setLineWidth(0.7)
        c.rect(10, 10, 400, 277)
    c.setLineWidth(0.25)
    ox, oy, w, h = 60, 60, 100, 40
    c.rect(ox, oy, w, h)
    for x in (10, 90):
        c.circle(ox + x, oy + 20, 0.6 if x == 10 else 1.0)
    if yellow:
        c.setStrokeColorRGB(1, 1, 0)
    for i in range(12):
        c.rect(ox + 15 + 5 * i, oy + 5, 1, 12)
    poly([(ox + 5, oy + 35), (ox + 95, oy + 35)])                # otevřená čára
    c.setStrokeColorRGB(0, 0, 0)
    for x in (ox, ox + w):
        poly([(x, oy), (x, oy - 12)])
    poly([(ox, oy - 10), (ox + w, oy - 10)])
    arrow(ox, oy - 10, -1, 0)
    arrow(ox + w, oy - 10, 1, 0)
    word("1000", ox + 45, oy - 9, 3.5)
    for y in (oy, oy + h):
        poly([(ox, y), (ox - 12, y)])
    poly([(ox - 10, oy), (ox - 10, oy + h)])
    arrow(ox - 10, oy, 0, -1)
    arrow(ox - 10, oy + h, 0, 1)
    word("400", ox - 11, oy + 16, 3.5, up=True)
    if legend:
        c.setFont("Helvetica", 4)
        c.drawString(300, 200, "GRAVIROVAT")
    c.save()
    return buf.getvalue()


def test_text_and_arrows_drawn_as_lines() -> None:
    p = read_pdf(stroke_drawing())["parts"][0]
    assert p["scale"] == 10 and p["checked"] == [2, 2]
    assert (round(p["w"] * 10), round(p["h"] * 10)) == (1000, 400)
    assert len(p["inner"]) == 14                                 # i díra Ø 12, která má na papíře jen 1,2 mm
    assert len(p["engraved"]) == 12 and p["engrave_from"] == "shape"


def test_yellow_lines_are_engraving() -> None:
    p = read_pdf(stroke_drawing(yellow=True))["parts"][0]
    assert len(p["inner"]) == 2 and p["engraved"] == []
    assert p["engrave_from"] == "colour" and sum(m["on"] for m in p["marks"]) == 13


def test_legend_engraves_everything_inside() -> None:
    p = read_pdf(stroke_drawing(legend=True))["parts"][0]
    assert p["engrave_from"] == "legend" and len(p["engraved"]) == len(p["inner"]) == 14
    assert all(m["on"] for m in p["marks"]) and p["marks"]


def test_plain_drawing_has_no_engraving() -> None:
    p = read_pdf(drawing())["parts"][0]
    assert p["engraved"] == [] and p["engrave_from"] is None and not any(m["on"] for m in p["marks"])


def test_size_and_thickness_from_text() -> None:
    buf = io.BytesIO()
    c = canvas_mod.Canvas(buf, pagesize=(297 * MM, 210 * MM))
    c.drawString(40, 560, "3,2x150x400")
    c.drawString(40, 540, "400 x 150 mm")
    c.rect(60 * MM, 40 * MM, 110 * MM, 41.25 * MM)
    c.save()
    p = read_pdf(buf.getvalue())["parts"][0]
    assert p["scale_from"] == "size" and p["w"] * p["scale"] == pytest.approx(400, abs=0.01)
    assert p["label"]["thickness"] == 3.2


@pytest.mark.parametrize("layer", ["YELLOW", "Gravirovat", "ENGRAVING"])
def test_engraving_layer_is_not_cut(layer) -> None:
    import ezdxf

    from app.dxf_reader import read_dxf

    doc = ezdxf.new("R12")
    m = doc.modelspace()
    m.add_circle((50, 50), 20)
    m.add_circle((50, 50), 5, dxfattribs={"layer": layer})
    m.add_text("DIL-1", dxfattribs={"layer": layer})
    s = io.StringIO()
    doc.write(s)
    d = read_dxf(s.getvalue().encode())
    assert len(d.segs) == 1 and d.engraved == 2
    assert any("Gravírování" in w for w in d.warnings) and not d.skipped


def test_scanned_pdf_becomes_image() -> None:
    pytest.importorskip("pypdfium2")
    from fastapi.testclient import TestClient
    from PIL import Image, ImageDraw
    from reportlab.lib.utils import ImageReader

    from app.main import app

    img = Image.new("L", (1240, 877), 255)
    ImageDraw.Draw(img).rectangle((200, 200, 1000, 600), outline=0, width=5)
    buf = io.BytesIO()
    c = canvas_mod.Canvas(buf, pagesize=(297 * MM, 210 * MM))
    for _ in range(2):
        c.drawImage(ImageReader(img), 0, 0, 297 * MM, 210 * MM)
        c.showPage()
    c.save()
    client = TestClient(app)
    files = {"file": ("sken.pdf", buf.getvalue(), "application/pdf")}
    assert client.post("/api/pdf", files=files).status_code == 415
    r = client.post("/api/pdf-image", files=files)
    assert r.status_code == 200 and r.headers["x-pages"] == "2"
    png = Image.open(io.BytesIO(r.content))
    assert png.mode == "L" and png.width >= 1240
    assert png.getpixel((png.width // 2, round(png.height * 202 / 877))) < 100
    assert client.post("/api/pdf-image", files={"file": ("x.pdf", b"nic", "application/pdf")}).status_code == 422


def test_extension_line_over_corner_does_not_open_outline() -> None:
    """Vynášecí čára začíná na hraně pod rohem a vede přes něj ven; výřez hned pod rohem dělá hranu krátkou."""
    buf = io.BytesIO()
    c = canvas_mod.Canvas(buf, pagesize=(297 * MM, 210 * MM))
    c.scale(MM, MM)
    c.setLineWidth(0.25)                                        # všechny čáry stejně silné, tloušťka nepomůže
    p = [(50, 100), (150, 100), (150, 140), (50, 140), (50, 138.1), (50.6, 138.1), (50.6, 136.6), (50, 136.6), (50, 100)]
    for a, b in zip(p, p[1:]):
        c.line(*a, *b)
    c.line(50, 136.6, 50, 155)
    c.line(150, 140, 150, 155)
    c.save()
    part = read_pdf(buf.getvalue())["parts"][0]
    assert len(part["outer"]) == 8
