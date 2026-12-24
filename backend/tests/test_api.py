"""Testy HTTP API (vyžadují fastapi, httpx, ezdxf, shapely; jinak se přeskočí)."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

pytest.importorskip("ezdxf")
pytest.importorskip("shapely")
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

SAMPLE = Path(__file__).parent / "data" / "PEW00265.dxf"
client = TestClient(app)


def test_health() -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_convert_returns_lst_stats_and_preview() -> None:
    r = client.post("/api/convert", files={"file": ("PEW00265.dxf", SAMPLE.read_bytes())})
    assert r.status_code == 200
    body = r.json()
    assert body["filename"].endswith(".LST")
    lst = base64.b64decode(body["lst_base64"]).decode("cp1250")
    assert "BEGIN_PROGRAMM" in lst and "TC_LASER_ON" in lst
    assert body["stats"]["contours"] == 162
    assert len(body["preview"]["ops"]) == 162


def test_convert_raw_lst_download() -> None:
    r = client.post("/api/convert/lst", files={"file": ("PEW00265.dxf", SAMPLE.read_bytes())})
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"] and ".LST" in r.headers["content-disposition"]
    assert r.content.startswith(b"BD\r\n")


def test_parameters_are_applied() -> None:
    params = json.dumps({"overcut": 2.0})
    r = client.post("/api/convert", files={"file": ("PEW00265.dxf", SAMPLE.read_bytes())}, data={"params": params})
    assert r.status_code == 200


def test_garbage_file_is_422() -> None:
    r = client.post("/api/convert", files={"file": ("x.dxf", b"tohle neni dxf")})
    assert r.status_code == 422 and "detail" in r.json()


def test_empty_file_is_422() -> None:
    r = client.post("/api/convert", files={"file": ("x.dxf", b"")})
    assert r.status_code == 422


def test_bad_params_are_422() -> None:
    r = client.post("/api/convert", files={"file": ("x.dxf", b"x")}, data={"params": "{\"overcut\": -5}"})
    assert r.status_code == 422


def test_lead_defaults_follow_thickness() -> None:
    a = client.get("/api/lead-defaults", params={"thickness": 5}).json()
    b = client.get("/api/lead-defaults", params={"thickness": 10}).json()
    c = client.get("/api/lead-defaults", params={"thickness": 7}).json()
    assert a["tech_matched"] and b["tech_matched"] and not c["tech_matched"]   # 10 mm: postup EINST se generuje
    assert a["values"]["pierce_len"] == 5.7 and b["values"]["pierce_len"] > 5.7
    assert client.get("/api/lead-defaults", params={"thickness": 99}).status_code == 422


def test_new_params_validated() -> None:
    for bad in ('{"quantity": 0}', '{"thickness": 100}', '{"sheet_x": 5}'):
        r = client.post("/api/convert", files={"file": ("x.dxf", b"x")}, data={"params": bad})
        assert r.status_code == 422


def test_check_endpoint_reports_open_chain():
    import json

    pytest = __import__("pytest")
    pytest.importorskip("fastapi")
    pytest.importorskip("ezdxf")
    from fastapi.testclient import TestClient

    from app.main import app

    dxf = "0\nSECTION\n2\nENTITIES\n0\nLINE\n8\n0\n10\n0\n20\n0\n11\n100\n21\n0\n0\nLINE\n8\n0\n10\n100\n20\n0\n11\n100\n21\n50\n0\nENDSEC\n0\nEOF\n"
    r = TestClient(app).post("/api/check", files={"file": ("a.dxf", dxf.encode())}, data={"params": json.dumps({})})
    assert r.status_code == 200
    body = r.json()
    assert body["counts"]["open"] == 1 and not body["ok"]
