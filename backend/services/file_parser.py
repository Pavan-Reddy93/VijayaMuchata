"""Extract text from PDF, DOCX, and image files."""

import os
from io import BytesIO

import fitz
import docx
from PIL import Image


ALLOWED_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
_OCR_READER = None


# ── OCR lazy singleton ─────────────────────────────────────────────────────

def _get_ocr_reader():
    """Return the EasyOCR reader, initialising it once on first call."""
    global _OCR_READER
    if _OCR_READER is None:
        import easyocr
        _OCR_READER = easyocr.Reader(["en"], gpu=False, verbose=False)
    return _OCR_READER


def _ocr_available() -> bool:
    """Check whether EasyOCR models can be loaded (downloaded if needed)."""
    try:
        _get_ocr_reader()
        return True
    except Exception:
        return False


# ── PDF  ───────────────────────────────────────────────────────────────────

def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract all text from a PDF file using PyMuPDF."""
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    text_parts = []
    for page in doc:
        text_parts.append(page.get_text())
    doc.close()
    return "\n".join(text_parts).strip()


# ── DOCX ───────────────────────────────────────────────────────────────────

def extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract all text from a DOCX file using python-docx."""
    doc = docx.Document(BytesIO(file_bytes))
    text_parts = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n".join(text_parts).strip()


# ── Image / OCR ────────────────────────────────────────────────────────────

def extract_text_from_image(file_bytes: bytes) -> str:
    """Extract printed text from an image using EasyOCR (CPU)."""
    image = Image.open(BytesIO(file_bytes))

    if image.mode != "RGB":
        image = image.convert("RGB")

    max_dim = 2000
    if max(image.size) > max_dim:
        ratio = max_dim / max(image.size)
        new_size = (int(image.size[0] * ratio), int(image.size[1] * ratio))
        image = image.resize(new_size, Image.LANCZOS)

    import numpy as np
    img_array = np.array(image)

    reader = _get_ocr_reader()
    results = reader.readtext(img_array)

    text_parts = [r[1] for r in results if r[1].strip()]
    return "\n".join(text_parts).strip()


# ── Router ─────────────────────────────────────────────────────────────────

def extract_text(file_bytes: bytes, filename: str) -> str:
    """Route to the correct extractor based on file extension."""
    ext = get_extension(filename)
    if ext == ".pdf":
        return extract_text_from_pdf(file_bytes)
    elif ext == ".docx":
        return extract_text_from_docx(file_bytes)
    elif ext in {".png", ".jpg", ".jpeg"}:
        return extract_text_from_image(file_bytes)
    else:
        raise ValueError(f"Unsupported file type: {ext}")


# ── Helpers ────────────────────────────────────────────────────────────────

def get_extension(filename: str) -> str:
    """Return lowercase file extension including the dot."""
    _, ext = os.path.splitext(filename)
    return ext.lower()


def validate_file(filename: str, file_size: int) -> None:
    """Raise ValueError if the file is invalid."""
    ext = get_extension(filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext}'. Allowed: "
            f"{', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )
    if file_size > MAX_FILE_SIZE:
        raise ValueError(
            f"File too large ({file_size / 1024 / 1024:.1f} MB). "
            f"Maximum allowed: {MAX_FILE_SIZE / 1024 / 1024:.0f} MB"
        )
