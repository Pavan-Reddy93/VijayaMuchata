"""VijayaMuchata FastAPI backend — entry point and route definitions."""

import os
import json
import time
import logging
import requests
from collections import defaultdict
from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel, field_validator

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("vijayamuchata")


# ── Rate limiter (in-memory, simple) ─────────────────────────────────────────
_rate_limit_store: dict[str, list[float]] = defaultdict(list)
RATE_LIMIT = int(os.getenv("RATE_LIMIT", "20"))       # max requests
RATE_WINDOW = int(os.getenv("RATE_WINDOW", "60"))      # per N seconds


async def rate_limiter_middleware(request: Request, call_next):
    """Simple sliding-window rate limiter per IP."""
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = _rate_limit_store[client_ip]
    # Remove timestamps outside the current window
    while window and window[0] < now - RATE_WINDOW:
        window.pop(0)
    if len(window) >= RATE_LIMIT:
        logger.warning(f"Rate limit hit for {client_ip}")
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests. Please wait and try again."},
        )
    window.append(now)
    return await call_next(request)

from backend.humanizer import humanize_text, check_ollama_connection, MODEL_NAME, MODEL_TIMEOUTS, OLLAMA_TIMEOUT
from backend.multi_pass import multi_pass_humanize
from backend.chunker import chunk_text
from backend.services.file_parser import extract_text, validate_file
from backend.services.pdf_exporter import generate_pdf

# ── App setup ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="VijayaMuchata API",
    description="Humanize AI-generated text using a local Ollama model.",
    version="1.0.0",
)

# ── Middleware (order matters: rate limiter runs first) ───────────────────────
app.middleware("http")(rate_limiter_middleware)

# CORS — allow all origins in dev, restrict in production via ALLOWED_ORIGINS
import os as _os
_allowed = _os.getenv("ALLOWED_ORIGINS", "*")
_origins = [o.strip() for o in _allowed.split(",")] if _allowed != "*" else ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / Response models ─────────────────────────────────────────────────

ALLOWED_TONES = {"professional", "casual", "academic", "friendly"}
ALLOWED_STRENGTHS = {"light", "medium", "aggressive"}
ALLOWED_MODELS = {"gemma2:2b", "gemma2:9b", "qwen3:8b", "qwen3.5:9b"}

CHUNK_MAX_CHARS = int(os.getenv("CHUNK_MAX_CHARS", "50000"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1200"))
CHUNK_MIN_SIZE = int(os.getenv("CHUNK_MIN_SIZE", "800"))


class HumanizeRequest(BaseModel):
    """Input payload for the /humanize endpoint."""
    model_config = {"protected_namespaces": ()}
    text: str
    tone: str = "professional"
    strength: str = "medium"
    model_name: str = ""

    @field_validator("text")
    @classmethod
    def text_must_not_be_empty(cls, v: str) -> str:
        """Reject blank or whitespace-only input."""
        if not v.strip():
            raise ValueError("text cannot be empty or whitespace")
        return v

    @field_validator("tone")
    @classmethod
    def tone_must_be_valid(cls, v: str) -> str:
        """Normalize to lowercase and check against allowed tones."""
        normalized = v.lower()
        if normalized not in ALLOWED_TONES:
            raise ValueError(
                f"tone must be one of: {', '.join(sorted(ALLOWED_TONES))}"
            )
        return normalized

    @field_validator("strength")
    @classmethod
    def strength_must_be_valid(cls, v: str) -> str:
        """Normalize to lowercase and check against allowed strengths."""
        normalized = v.lower()
        if normalized not in ALLOWED_STRENGTHS:
            raise ValueError(
                f"strength must be one of: {', '.join(sorted(ALLOWED_STRENGTHS))}"
            )
        return normalized

    @field_validator("model_name")
    @classmethod
    def model_must_be_valid(cls, v: str) -> str:
        if v and v not in ALLOWED_MODELS:
            raise ValueError(
                f"model_name must be one of: {', '.join(sorted(ALLOWED_MODELS))}"
            )
        return v


class HumanizeResponse(BaseModel):
    """Successful response from the /humanize endpoint."""
    model_config = {"protected_namespaces": ()}
    status: str
    humanized_text: str
    model_used: str
    tone: str
    strength: str


class MultiPassResponse(BaseModel):
    """Response from the /humanize/multi endpoint."""
    model_config = {"protected_namespaces": ()}
    status: str
    humanized_text: str
    model_used: str
    passes_requested: int
    passes_completed: int
    tone: str
    strength: str


class ChunkedHumanizeRequest(BaseModel):
    """Input payload for the /humanize/chunked endpoint (SSE stream)."""
    model_config = {"protected_namespaces": ()}
    text: str
    tone: str = "professional"
    strength: str = "medium"
    passes: int = 1
    model_name: str = ""

    @field_validator("text")
    @classmethod
    def text_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text cannot be empty or whitespace")
        return v

    @field_validator("tone")
    @classmethod
    def tone_must_be_valid(cls, v: str) -> str:
        normalized = v.lower()
        if normalized not in ALLOWED_TONES:
            raise ValueError(
                f"tone must be one of: {', '.join(sorted(ALLOWED_TONES))}"
            )
        return normalized

    @field_validator("strength")
    @classmethod
    def strength_must_be_valid(cls, v: str) -> str:
        normalized = v.lower()
        if normalized not in ALLOWED_STRENGTHS:
            raise ValueError(
                f"strength must be one of: {', '.join(sorted(ALLOWED_STRENGTHS))}"
            )
        return normalized

    @field_validator("passes")
    @classmethod
    def passes_must_be_valid(cls, v: int) -> int:
        if v not in {1, 2, 3}:
            raise ValueError("passes must be 1, 2, or 3")
        return v

    @field_validator("model_name")
    @classmethod
    def model_must_be_valid(cls, v: str) -> str:
        if v and v not in ALLOWED_MODELS:
            raise ValueError(
                f"model_name must be one of: {', '.join(sorted(ALLOWED_MODELS))}"
            )
        return v


class ChunkedHumanizeResponse(BaseModel):
    """Final response from /humanize/chunked after all chunks processed."""
    model_config = {"protected_namespaces": ()}
    status: str
    humanized_text: str
    model_used: str
    tone: str
    strength: str
    passes: int
    chunks_total: int
    latency_ms: int


class UploadResponse(BaseModel):
    """Response from the /upload endpoint."""
    status: str
    filename: str
    file_type: str
    text: str
    char_count: int


class HealthResponse(BaseModel):
    """Response from the /health endpoint."""
    status: str
    service: str
    ollama_reachable: bool
    model: str


# ── Helpers ───────────────────────────────────────────────────────────────────

def _check_model_available(model_name: str) -> bool:
    """Return True if the model is available in Ollama."""
    try:
        r = requests.get(f"{os.getenv('OLLAMA_URL', 'http://localhost:11434')}/api/tags", timeout=5)
        if r.status_code == 200:
            models = [m.get("name", "") for m in r.json().get("models", [])]
            # Ollama may return names like "gemma2:2b" or "gemma2:2b (quant)"
            return any(model_name in m for m in models)
        return False
    except Exception:
        return True  # If we can't check, assume available (defer error to actual call)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Return API status and whether Ollama is reachable."""
    return HealthResponse(
        status="ok",
        service="VijayaMuchata",
        ollama_reachable=check_ollama_connection(),
        model=MODEL_NAME,
    )


@app.post("/upload", response_model=UploadResponse)
async def upload_file(file: UploadFile = File(...)) -> UploadResponse:
    """Accept a PDF, DOCX, or image and return extracted text."""
    filename = file.filename or "untitled"
    contents = await file.read()
    file_size = len(contents)
    logger.info("Upload: %s (%.1f KB)", filename, file_size / 1024)

    try:
        validate_file(filename, file_size)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    try:
        text = extract_text(contents, filename)
    except Exception as e:
        raise HTTPException(
            status_code=422,
            detail=f"Could not extract text from '{filename}': {str(e)}",
        )

    _, ext = os.path.splitext(filename)

    return UploadResponse(
        status="success",
        filename=filename,
        file_type=ext.lower().lstrip("."),
        text=text,
        char_count=len(text),
    )


@app.post("/humanize", response_model=HumanizeResponse)
def humanize(request: HumanizeRequest) -> HumanizeResponse:
    """Accept text and return a humanized version from the local LLM."""
    model = request.model_name or MODEL_NAME

    logger.info(
        "Humanize: %d chars, tone=%s, strength=%s, model=%s",
        len(request.text), request.tone, request.strength, model,
    )
    MAX_CHARS = 5000
    if len(request.text) > MAX_CHARS:
        raise HTTPException(
            status_code=422,
            detail=f"Text exceeds {MAX_CHARS} character limit ({len(request.text)} chars received).",
        )

    if not _check_model_available(model):
        raise HTTPException(
            status_code=503,
            detail=(
                f"Model '{model}' is not available in Ollama. "
                f"Run: ollama pull {model}"
            ),
        )

    result = humanize_text(
        request.text,
        tone=request.tone,
        strength=request.strength,
        model_name=model,
    )

    if result["status"] == "error":
        # 503 = service unavailable — Ollama is down or the model isn't loaded
        raise HTTPException(status_code=503, detail=result["error"])

    return HumanizeResponse(
        status=result["status"],
        humanized_text=result["humanized_text"],
        model_used=result["model_used"],
        tone=request.tone,
        strength=request.strength,
    )


class MultiPassRequest(BaseModel):
    """Input payload for the /humanize/multi endpoint."""
    model_config = {"protected_namespaces": ()}
    text: str
    tone: str = "professional"
    strength: str = "medium"
    passes: int = 3
    model_name: str = ""

    @field_validator("text")
    @classmethod
    def text_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text cannot be empty or whitespace")
        return v

    @field_validator("tone")
    @classmethod
    def tone_must_be_valid(cls, v: str) -> str:
        normalized = v.lower()
        if normalized not in ALLOWED_TONES:
            raise ValueError(
                f"tone must be one of: {', '.join(sorted(ALLOWED_TONES))}"
            )
        return normalized

    @field_validator("strength")
    @classmethod
    def strength_must_be_valid(cls, v: str) -> str:
        normalized = v.lower()
        if normalized not in ALLOWED_STRENGTHS:
            raise ValueError(
                f"strength must be one of: {', '.join(sorted(ALLOWED_STRENGTHS))}"
            )
        return normalized

    @field_validator("passes")
    @classmethod
    def passes_must_be_valid(cls, v: int) -> int:
        if v not in {1, 2, 3}:
            raise ValueError("passes must be 1, 2, or 3")
        return v

    @field_validator("model_name")
    @classmethod
    def model_must_be_valid(cls, v: str) -> str:
        if v and v not in ALLOWED_MODELS:
            raise ValueError(
                f"model_name must be one of: {', '.join(sorted(ALLOWED_MODELS))}"
            )
        return v


@app.post("/humanize/multi", response_model=MultiPassResponse)
def humanize_multi(request: MultiPassRequest) -> MultiPassResponse:
    """Humanize text using multiple sequential LLM passes."""
    model = request.model_name or MODEL_NAME

    logger.info(
        "Multi-pass: %d chars, tone=%s, strength=%s, passes=%d, model=%s",
        len(request.text), request.tone, request.strength, request.passes, model,
    )
    MAX_CHARS = 5000
    if len(request.text) > MAX_CHARS:
        raise HTTPException(
            status_code=422,
            detail=f"Text exceeds {MAX_CHARS} character limit.",
        )

    if not _check_model_available(model):
        raise HTTPException(
            status_code=503,
            detail=(
                f"Model '{model}' is not available in Ollama. "
                f"Run: ollama pull {model}"
            ),
        )

    result = multi_pass_humanize(
        request.text,
        tone=request.tone,
        strength=request.strength,
        passes=request.passes,
        model_name=model,
    )

    if result["status"] == "error":
        raise HTTPException(status_code=503, detail=result["error"])

    return MultiPassResponse(
        status=result["status"],
        humanized_text=result["humanized_text"],
        model_used=result["model_used"],
        passes_requested=result["passes_requested"],
        passes_completed=result["passes_completed"],
        tone=request.tone,
        strength=request.strength,
    )


@app.post("/humanize/chunked")
def humanize_chunked(request: ChunkedHumanizeRequest):
    """Humanize long text by chunking, processing independently, then merging.

    Streams Server-Sent Events (SSE) for progress tracking:
      - data: {"type": "start", "total_chunks": N}
      - data: {"type": "progress", "chunk": N, "total": M}
      - data: {"type": "error", "detail": "..."}
      - data: {"type": "complete", ...final response...}
    """
    logger.info(
        "Chunked: %d chars, tone=%s, strength=%s, passes=%d, model=%s",
        len(request.text), request.tone, request.strength, request.passes,
        request.model_name or MODEL_NAME,
    )

    if len(request.text) > CHUNK_MAX_CHARS:
        raise HTTPException(
            status_code=422,
            detail=f"Text exceeds {CHUNK_MAX_CHARS} character limit ({len(request.text)} chars received).",
        )

    model = request.model_name or MODEL_NAME

    # Verify the model is available in Ollama before starting
    if not _check_model_available(model):
        raise HTTPException(
            status_code=503,
            detail=(
                f"Model '{model}' is not available in Ollama. "
                f"Run: ollama pull {model}"
            ),
        )

    def event_stream():
        t_start = time.perf_counter()
        chunks = chunk_text(request.text, max_chunk_size=CHUNK_SIZE, min_chunk_size=CHUNK_MIN_SIZE)
        total = len(chunks)
        yield f"data: {json.dumps({'type': 'start', 'total_chunks': total})}\n\n"

        last_keepalive = time.perf_counter()
        results = []

        for idx, chunk in enumerate(chunks):
            chunk_idx = idx + 1
            logger.info("Chunk %d/%d (%d chars)", chunk_idx, total, len(chunk))

            yield f"data: {json.dumps({'type': 'progress', 'chunk': chunk_idx, 'total': total})}\n\n"

            # SSE keepalive — sends a comment every 10s to keep connection alive
            now = time.perf_counter()
            if now - last_keepalive > 10:
                yield ": keepalive\n\n"
                last_keepalive = now

            t_chunk_start = time.perf_counter()
            try:
                if request.passes > 1:
                    result = multi_pass_humanize(
                        chunk,
                        tone=request.tone,
                        strength=request.strength,
                        passes=request.passes,
                        model_name=model,
                    )
                else:
                    result = humanize_text(
                        chunk,
                        tone=request.tone,
                        strength=request.strength,
                        model_name=model,
                    )

                chunk_ms = int((time.perf_counter() - t_chunk_start) * 1000)
                chunk_status = result["status"]
                chunk_out_len = len(result.get("humanized_text", "")) if chunk_status == "success" else 0
                logger.info(
                    "Chunk timing: chunk=%d/%d | chars_in=%d | chars_out=%d | %d ms | status=%s",
                    chunk_idx, total, len(chunk), chunk_out_len, chunk_ms, chunk_status,
                )

                if result["status"] == "error":
                    yield f"data: {json.dumps({'type': 'error', 'detail': result['error'], 'chunk': chunk_idx})}\n\n"
                    return

                results.append(result["humanized_text"])

            except Exception as e:
                logger.error("Chunk %d failed: %s", chunk_idx, str(e))
                yield f"data: {json.dumps({'type': 'error', 'detail': str(e), 'chunk': chunk_idx})}\n\n"
                return

        t_merge_start = time.perf_counter()
        merged = "\n\n".join(results)
        merge_ms = int((time.perf_counter() - t_merge_start) * 1000)
        total_ms = int((time.perf_counter() - t_start) * 1000)

        logger.info(
            "Chunked complete: chunks=%d | total_chars_in=%d | total_chars_out=%d | "
            "merge=%d ms | total=%d ms",
            total, len(request.text), len(merged), merge_ms, total_ms,
        )

        complete_data = {
            "type": "complete",
            "status": "success",
            "humanized_text": merged,
            "model_used": model,
            "tone": request.tone,
            "strength": request.strength,
            "passes": request.passes,
            "chunks_total": total,
            "latency_ms": total_ms,
        }
        yield f"data: {json.dumps(complete_data)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


class ExportPdfRequest(BaseModel):
    """Input payload for the /export/pdf endpoint."""
    model_config = {"protected_namespaces": ()}
    text: str
    title: str = "Humanized Text"
    model_used: str = ""
    tone: str = ""
    strength: str = ""
    passes: int = 1
    chunks_total: int = 1
    latency_ms: int = 0
    char_count: int = 0

    @field_validator("text")
    @classmethod
    def text_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text cannot be empty or whitespace")
        return v


class WarmupRequest(BaseModel):
    """Input payload for the /warmup endpoint."""
    model_config = {"protected_namespaces": ()}
    model_name: str = ""


@app.post("/export/pdf")
def export_pdf(request: ExportPdfRequest):
    """Generate a downloadable PDF report with metadata and analytics."""
    MAX_EXPORT_CHARS = 50000
    if len(request.text) > MAX_EXPORT_CHARS:
        raise HTTPException(
            status_code=422,
            detail=f"Text exceeds {MAX_EXPORT_CHARS} character limit for PDF export.",
        )

    try:
        from datetime import datetime
        meta = {
            "title": request.title,
            "generated": datetime.now().strftime("%B %d, %Y at %I:%M %p"),
            "model_used": request.model_used or None,
            "tone": request.tone or None,
            "strength": request.strength or None,
            "passes": request.passes,
            "latency_ms": request.latency_ms,
            "chunks_total": request.chunks_total,
            "char_count": request.char_count or len(request.text),
        }
        # Strip None values
        meta = {k: v for k, v in meta.items() if v is not None}

        pdf_buf = generate_pdf(request.text, meta)
        return StreamingResponse(
            pdf_buf,
            media_type="application/pdf",
            headers={
                "Content-Disposition": "attachment; filename=vijayamuchata-output.pdf",
                "Content-Length": str(pdf_buf.getbuffer().nbytes),
            },
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to generate PDF: {str(e)}"
        )


class WarmupResponse(BaseModel):
    """Response from the /warmup endpoint."""
    model_config = {"protected_namespaces": ()}
    status: str
    model: str
    latency_ms: int


@app.post("/warmup", response_model=WarmupResponse)
def warmup_model(request: WarmupRequest) -> WarmupResponse:
    """Preload a model into Ollama memory by sending a trivial prompt.

    Use this endpoint to warm up a model before sending humanize requests,
    reducing first-request latency.
    """
    model = request.model_name or MODEL_NAME
    timeout_sec = MODEL_TIMEOUTS.get(model, OLLAMA_TIMEOUT)
    logger.info("Warmup: model=%s (timeout=%ss)", model, timeout_sec)

    t_start = time.perf_counter()
    try:
        response = requests.post(
            f"{os.getenv('OLLAMA_URL', 'http://localhost:11434')}/api/generate",
            json={
                "model": model,
                "prompt": "Return OK.",
                "stream": False,
                "options": {"num_predict": 10},
            },
            timeout=timeout_sec,
        )
        response.raise_for_status()
        elapsed_ms = int((time.perf_counter() - t_start) * 1000)
        logger.info("Warmup complete: model=%s in %d ms", model, elapsed_ms)
        return WarmupResponse(status="ok", model=model, latency_ms=elapsed_ms)

    except requests.exceptions.ConnectionError:
        logger.error("Warmup connection failed for model=%s", model)
        raise HTTPException(
            status_code=503,
            detail=f"Cannot connect to Ollama. Run: ollama serve",
        )
    except requests.exceptions.Timeout:
        elapsed_ms = int((time.perf_counter() - t_start) * 1000)
        logger.error("Warmup timeout for model=%s after %d ms", model, elapsed_ms)
        raise HTTPException(
            status_code=503,
            detail=(
                f"Warmup timed out after {timeout_sec}s for '{model}'. "
                f"The model may still be loading — try again."
            ),
        )
    except Exception as e:
        logger.error("Warmup failed for model=%s: %s", model, str(e))
        raise HTTPException(
            status_code=503,
            detail=f"Failed to warm up model '{model}': {str(e)}",
        )
