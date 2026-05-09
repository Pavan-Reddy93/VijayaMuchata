"""Tests for Phase 4 — OCR Pipeline."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from backend.services.file_parser import (
    ALLOWED_EXTENSIONS,
    validate_file,
    extract_text,
    _ocr_available,
)
from backend.main import app
from fastapi.testclient import TestClient
from io import BytesIO
from PIL import Image

client = TestClient(app)


# ── Extension tests ───────────────────────────────────────────────────────

def test_image_extensions_accepted():
    assert ".png" in ALLOWED_EXTENSIONS
    assert ".jpg" in ALLOWED_EXTENSIONS
    assert ".jpeg" in ALLOWED_EXTENSIONS


def test_validate_image_files():
    validate_file("screenshot.png", 1000)
    validate_file("photo.jpg", 1000)
    validate_file("photo.jpeg", 1000)


# ── OCR availability check ────────────────────────────────────────────────

def _ocr_models_cached():
    """Check if EasyOCR detection and recognition model files exist."""
    import os, glob
    model_dir = os.path.join(os.path.expanduser("~"), ".EasyOCR", "model")
    if not os.path.isdir(model_dir):
        return False
    # Look for .pth model files (not partial downloads)
    pth_files = glob.glob(os.path.join(model_dir, "*.pth"))
    zip_files = glob.glob(os.path.join(model_dir, "*.zip"))
    # Both .pth files should exist and have reasonable size (>1MB)
    large_files = [f for f in pth_files if os.path.getsize(f) > 1_000_000]
    # Also accept fully-downloaded zips
    large_zips = [f for f in zip_files if os.path.getsize(f) > 1_000_000]
    return len(large_files) >= 2 or len(large_zips) >= 2


REQUIRES_OCR = _ocr_models_cached()


# ── Upload endpoint tests ────────────────────────────────────────────────

def test_upload_valid_png():
    if not REQUIRES_OCR:
        return
    img = Image.new("RGB", (100, 30), color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    response = client.post(
        "/upload",
        files={"file": ("test.png", buf.getvalue(), "image/png")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["file_type"] == "png"


def test_upload_valid_jpg():
    if not REQUIRES_OCR:
        return
    img = Image.new("RGB", (100, 30), color="white")
    buf = BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)

    response = client.post(
        "/upload",
        files={"file": ("photo.jpg", buf.getvalue(), "image/jpeg")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["file_type"] == "jpg"


def test_upload_corrupted_image():
    """Corrupted image bytes should return 422."""
    response = client.post(
        "/upload",
        files={"file": ("broken.png", b"not-a-real-image", "image/png")},
    )
    assert response.status_code == 422


def test_upload_oversized_image():
    """Image over 10 MB should be rejected."""
    response = client.post(
        "/upload",
        files={
            "file": (
                "big.png",
                b"x" * 11 * 1024 * 1024,
                "image/png",
            )
        },
    )
    assert response.status_code == 422
    assert "10 MB" in response.json()["detail"]


def test_upload_unsupported_image_format():
    """GIF should be rejected."""
    response = client.post(
        "/upload",
        files={"file": ("anim.gif", b"gif-content", "image/gif")},
    )
    assert response.status_code == 422
    assert "Unsupported" in response.json()["detail"]


# ── Existing functionality still works ────────────────────────────────────

def test_upload_pdf_still_works():
    minimal_pdf = (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R"
        b"/Resources<<>>>>endobj\nxref\n0 4\n0000000000 65535 f \n"
        b"0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF"
    )
    response = client.post(
        "/upload",
        files={"file": ("test.pdf", minimal_pdf, "application/pdf")},
    )
    assert response.status_code == 200


def test_health_still_works():
    response = client.get("/health")
    assert response.status_code == 200


def test_validation_still_works():
    from backend.main import HumanizeRequest
    req = HumanizeRequest(text="Hello")
    assert req.tone == "professional"
