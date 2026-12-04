"""
API tests. The real model is NOT loaded here: the tests check validation,
error handling and the response format. Where a successful recognition is
needed, the engine's recognize() is replaced by a test double that returns a
known string. This only happens inside the tests; the application itself never
returns made-up results.
"""
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from model import RecognitionResult  # noqa: E402


@pytest.fixture
def client():
    with TestClient(main.app) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["model"]["state"] == "disabled"  # MATHOCR_LOAD_MODEL=0 in tests
    assert body["model"]["adapter"] == "ericmrib/math-ocr"


def test_frontend_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "MathOCR" in response.text


def test_missing_image(client):
    response = client.post("/api/recognize", data={"clean_up": "false"})
    assert response.status_code in (400, 422)


def test_unsupported_file(client):
    response = client.post("/api/recognize", files={"image": ("notes.docx", b"hello", "application/octet-stream")})
    assert response.status_code == 415
    assert "Unsupported file type" in response.json()["detail"]


def test_model_not_loaded_gives_clear_503(client, equation_png):
    response = client.post("/api/recognize", files={"image": ("eq.png", equation_png, "image/png")})
    assert response.status_code == 503
    assert "switched off" in response.json()["detail"]


def test_successful_recognition_format(client, equation_png, monkeypatch):
    monkeypatch.setattr(main.engine, "state", "ready")
    monkeypatch.setattr(main.engine, "device", "cpu")
    monkeypatch.setattr(main.engine, "recognize", lambda image: RecognitionResult("x^{2}+3x-1=0", "$x^{2}+3x-1=0$", 1.234))
    response = client.post(
        "/api/recognize",
        files={"image": ("eq.png", equation_png, "image/png")},
        data={"clean_up": "true"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["latex"] == "x^{2}+3x-1=0"
    assert body["image"] == {"width": 420, "height": 120, "filename": "eq.png"}
    assert body["processed_image"].startswith("data:image/png;base64,")
    assert body["seconds"] == 1.23


def test_inference_failure_is_safe(client, equation_png, monkeypatch):
    def broken(image):
        raise RuntimeError("CUDA out of memory at /secret/path")

    monkeypatch.setattr(main.engine, "state", "ready")
    monkeypatch.setattr(main.engine, "recognize", broken)
    response = client.post("/api/recognize", files={"image": ("eq.png", equation_png, "image/png")})
    assert response.status_code == 500
    assert "secret" not in response.text  # no internal details leak to the user


def test_empty_model_output(client, equation_png, monkeypatch):
    monkeypatch.setattr(main.engine, "state", "ready")
    monkeypatch.setattr(main.engine, "recognize", lambda image: RecognitionResult("", "", 0.5))
    response = client.post("/api/recognize", files={"image": ("eq.png", equation_png, "image/png")})
    assert response.status_code == 422
