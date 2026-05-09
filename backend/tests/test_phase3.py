"""Tests for Phase 3 — File Upload Pipeline."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from backend.services.file_parser import validate_file, extract_text
from backend.main import app
from fastapi.testclient import TestClient
from io import BytesIO
from docx import Document

client = TestClient(app)


# ── File validator tests ─────────────────────────────────────────────────

def test_valid_extensions():
    validate_file("report.pdf", 1000)
    validate_file("report.docx", 1000)


def test_invalid_extension():
    try:
        validate_file("notes.txt", 1000)
        assert False, "Should have rejected .txt"
    except ValueError as e:
        assert ".txt" in str(e)


def test_oversized_file():
    try:
        validate_file("big.pdf", 11 * 1024 * 1024)
        assert False, "Should have rejected oversized file"
    except ValueError as e:
        assert "10 MB" in str(e)


# ── Upload endpoint tests ────────────────────────────────────────────────

def test_upload_no_file():
    response = client.post("/upload")
    assert response.status_code == 422


def test_upload_wrong_type():
    response = client.post(
        "/upload",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert response.status_code == 422
    assert "Unsupported" in response.json()["detail"]


def test_upload_valid_pdf():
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
    data = response.json()
    assert data["status"] == "success"
    assert data["file_type"] == "pdf"
    assert data["filename"] == "test.pdf"
    assert isinstance(data["char_count"], int)


def test_upload_valid_docx():
    doc = Document()
    doc.add_paragraph("Hello from DOCX test.")
    doc.add_paragraph("This is paragraph two.")
    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)

    response = client.post(
        "/upload",
        files={
            "file": (
                "test.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument"
                ".wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["file_type"] == "docx"
    assert "Hello from DOCX" in data["text"]


def test_upload_oversized():
    response = client.post(
        "/upload",
        files={"file": ("big.pdf", b"x" * 11 * 1024 * 1024, "application/pdf")},
    )
    assert response.status_code == 422
    assert "10 MB" in response.json()["detail"]


def test_health_still_works():
    response = client.get("/health")
    assert response.status_code == 200


def test_humanize_still_works():
    # Validate schema acceptance only (avoids Ollama timeout in CI)
    from backend.main import HumanizeRequest
    req = HumanizeRequest(text="Hello world")
    assert req.tone == "professional"
    assert req.strength == "medium"
