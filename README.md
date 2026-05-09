# VijayaMuchata
<<<<<<< HEAD

**Humanize AI-generated text locally using Ollama.**

Upload PDFs, DOCX files, or images — extract text via OCR — rewrite with controllable tone, strength, and model — export as PDF. All running locally with no cloud dependency.

---

## Features

- **Intelligent Document Chunking** — Long documents (up to 50,000 chars) are split at paragraph/sentence boundaries and processed independently, then merged
- **Model Selection** — Choose between Fast (gemma2:2b), Balanced (gemma2:9b), or Experimental (qwen3:8b) modes
- **Tone Control** — Professional, Casual, Academic, or Friendly
- **Strength Control** — Light (minimal edits), Medium (balanced), Aggressive (heavy rewrite)
- **Multi-Pass Engine** — 1-3 sequential LLM passes for higher quality
- **SSE Streaming Progress** — Real-time progress bar showing chunk X of Y during processing
- **PDF Upload** — Extract text from PDF files (PyMuPDF)
- **DOCX Upload** — Extract text from Word documents (python-docx)
- **OCR Pipeline** — Extract text from PNG/JPG images (EasyOCR, CPU)
- **PDF Export** — Download humanized output as a styled PDF (ReportLab)
- **React Frontend** — Clean TailwindCSS UI with drag-and-drop upload
- **100% Local** — No cloud APIs, no data leaves your machine

---

## Architecture

```
┌─────────────┐     ┌──────────────────────────────────────────┐     ┌──────────┐
│  React/Vite  │────▶│          FastAPI Backend                │────▶│  Ollama   │
│  Frontend    │     │                                          │     │  Gemma2   │
│  (Vercel)    │     │  /health  /humanize  /humanize/multi    │     │  Qwen3    │
│              │     │  /humanize/chunked  /upload  /export/pdf │     │           │
└─────────────┘     │                                          │     └──────────┘
                    │  chunker.py         (text chunking)       │
                    │  humanizer.py       (Ollama integration)  │
                    │  multi_pass.py      (Multi-pass engine)   │
                    │  services/                                │
                    │    file_parser.py   (PDF/DOCX/OCR)        │
                    │    pdf_exporter.py  (ReportLab PDF)       │
                    └──────────────────────────────────────────┘
```

**Frontend** serves on `:5173` (dev), proxies `/api/*` to backend on `:8000`.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.10+, FastAPI, Uvicorn |
| LLM | Gemma2:2b/9b, Qwen3:8b via Ollama (local) |
| Frontend | React 18, Vite 5, TailwindCSS 3 |
| PDF Parsing | PyMuPDF (fitz) |
| DOCX Parsing | python-docx |
| OCR | EasyOCR (CPU, no GPU needed) |
| PDF Export | ReportLab |
| Validation | Pydantic v2 |

---

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+
- [Ollama](https://ollama.com) installed and running

### 1. Clone and install

```bash
git clone <repo-url>
cd VijayaMuchata

python -m venv venv
# Windows: venv\Scripts\activate
# macOS/Linux: source venv/bin/activate

pip install -r requirements.txt
```

### 2. Pull LLM models

```bash
# At least one model is required:
ollama pull gemma2:2b       # Fast mode (recommended default)
ollama pull gemma2:9b       # Balanced mode
ollama pull qwen3:8b        # Experimental mode

# Keep Ollama running:
ollama serve
```

### 3. Configure environment

```bash
cp .env.example .env
# Edit .env to set MODEL_NAME, OLLAMA_TIMEOUT, etc.
```

### 4. Install and run frontend

```bash
cd frontend
npm install
npm run dev
```

### 5. Start the backend

```bash
# From project root (with venv active)
python -m uvicorn backend.main:app --reload

# Or use the startup script:
# Windows: start.bat
# macOS/Linux: bash start.sh
```

Open **http://localhost:5173** in your browser.

---

## Usage

1. **Paste or upload** — Type text, paste from clipboard, or drag-and-drop a PDF/DOCX/image
2. **Choose tone** — Professional, Casual, Academic, or Friendly
3. **Choose strength** — Light (minimal edits), Medium (balanced), Aggressive (heavy rewrite)
4. **Choose passes** — 1 (standard), 2 (rewrite + polish), 3 (rewrite + polish + cleanup)
5. **Choose model** — Fast (gemma2:2b), Balanced (gemma2:9b), or Experimental (qwen3:8b)
6. **Click Humanize** — Progress bar shows real-time chunk processing
7. **Copy or export** — Copy to clipboard or download as PDF

For short text (under 1,200 chars, single pass), the system uses the direct `/humanize` endpoint.
For longer text or multi-pass, it automatically routes to the chunked SSE endpoint with progress tracking.

---

## Supported Platforms

| Platform | Status | Notes |
|----------|--------|-------|
| Windows 10/11 | ✅ Tested | Full support via `start.bat` |
| macOS (Intel) | ✅ Compatible | Requires Ollama for macOS |
| macOS (Apple Silicon M1/M2/M3) | ✅ Compatible | Performs significantly better — see hardware recommendations |
| Linux (Ubuntu/Debian/Fedora) | ✅ Compatible | Full support via `start.sh` |

---

## Hardware Recommendations

### CPU-Only Laptops

| RAM | Recommended Model | Expected Latency | Notes |
|-----|-------------------|-----------------|-------|
| 8 GB | gemma2:2b | 3–10s per chunk | Default model, works on most laptops |
| 16 GB | gemma2:9b | 15–60s per chunk | Slower but better academic tone |
| 16 GB | qwen3:8b | 20–90s per chunk | May timeout on extended multi-pass |

### Apple Silicon Macs (M1/M2/M3)

| Model | RAM | Recommended Model | Expected Latency |
|-------|-----|-------------------|-----------------|
| Any | 8 GB+ | gemma2:2b | 2–6s per chunk |
| Any | 16 GB+ | gemma2:9b | 5–15s per chunk |
| Any | 16 GB+ | qwen3:8b | 8–25s per chunk |

> Apple Silicon's unified memory architecture provides significantly faster inference than CPU-only x86 systems.

### GPU-Enabled Systems

| GPU | VRAM | Recommended Model | Expected Latency |
|-----|------|-------------------|-----------------|
| NVIDIA GTX/RTX | 4 GB+ | gemma2:2b / gemma2:9b | 1–5s per chunk |
| NVIDIA RTX | 8 GB+ | qwen3:8b / qwen3.5:9b | 2–10s per chunk |

---

## Recommended Models Per Hardware

| Use Case | Hardware | Recommended Model | Rationale |
|----------|----------|-------------------|-----------|
| Quick rewrites, resumes | Any laptop | gemma2:2b | Fastest inference, lowest RAM |
| Academic papers, reports | 16 GB+ CPU / Apple Silicon | gemma2:9b | Better academic phrasing, balanced speed |
| Analytical / technical docs | 16 GB+ CPU / GPU | qwen3:8b | Strong analytical rewriting, slower on CPU |
| Maximum quality | 16 GB+ GPU | qwen3.5:9b | Best rewrite quality, requires GPU |

---

## Performance Expectations

| Operation | gemma2:2b | gemma2:9b | qwen3:8b |
|-----------|-----------|-----------|----------|
| Single pass, short text (<1,200 chars) | 3–10s | 15–60s | 20–90s |
| Single pass, chunked (10,000 chars) | 30–90s | 2–10 min | 3–15 min |
| Multi-pass (3 passes), chunked | 1–4 min | 5–30 min | 8–45 min |
| Model load time (first request) | 2–5s | 10–30s | 15–45s |
| Warmup (preload) | 1–3s | 5–15s | 8–25s |

> Times are estimates for CPU-only systems. Apple Silicon and GPU systems will be significantly faster.

---

## Ollama Installation

### Windows

1. Download the installer from [ollama.com/download](https://ollama.com/download)
2. Run the installer — Ollama will start automatically as a background service
3. Verify installation:
   ```powershell
   ollama --version
   ```
4. The `start.bat` script in this project will start Ollama if it is not already running.

### macOS

```bash
# Option 1: Download from ollama.com
# Visit https://ollama.com/download and install the .dmg

# Option 2: Homebrew
brew install ollama

# Start Ollama
ollama serve
```

> Apple Silicon (M1/M2/M3) is fully supported and runs models efficiently using the GPU via Metal.

### Linux

```bash
# Option 1: Official install script
curl -fsSL https://ollama.com/install.sh | sh

# Option 2: Manual install (Ubuntu/Debian)
sudo apt update && sudo apt install curl -y
curl -fsSL https://ollama.com/install.sh | sh

# Start Ollama service
sudo systemctl start ollama
# Or run directly:
ollama serve
```

After installation, pull at least one model:
```bash
ollama pull gemma2:2b
```

---

## Cross-Platform Notes

- **Tested on Windows 11** — Primary development platform. All features verified.
- **Compatible with macOS and Linux** — Uses standard Python and Node.js tooling. No platform-specific dependencies.
- **Apple Silicon performance** — The Metal backend in Ollama provides 3–5x faster inference on M1/M2/M3 Macs compared to CPU-only x86 systems. Apple Silicon machines can comfortably run larger models (gemma2:9b, qwen3:8b) that may be slow on CPU-only hardware.
- **File paths** — The application uses `os.path` for cross-platform path handling. Both `start.bat` (Windows) and `start.sh` (macOS/Linux) startup scripts are provided.
- **Case sensitivity** — File systems on macOS (APFS) and Linux (ext4) are case-sensitive. Ensure model names in `.env` match exactly (e.g., `gemma2:2b` not `Gemma2:2b`).
- **Line endings** — If you encounter issues with `start.sh` on Linux, run `dos2unix start.sh` to convert Windows line endings.

---

## Model Selection Guide

| Mode | Model | Per-Chunk Speed | Best Use |
|------|-------|----------------|----------|
| Fast | gemma2:2b | 3–10s | Resumes, assignments, quick rewrites |
| Balanced | gemma2:9b | 15–60s | Research papers, academic reports, SOPs |
| Experimental | qwen3:8b | 20–90s | Analytical rewriting, technical documentation |

### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Service health + Ollama status |
| POST | `/humanize` | Single-pass humanization (max 5,000 chars) |
| POST | `/humanize/multi` | Multi-pass humanization (max 5,000 chars) |
| POST | `/humanize/chunked` | Long-document humanization with SSE streaming (up to 50,000 chars) |
| POST | `/upload` | Upload PDF/DOCX/image → extract text |
| POST | `/export/pdf` | Download humanized text as PDF |

### SSE Stream Events (`/humanize/chunked`)

```
data: {"type": "start", "total_chunks": N}
data: {"type": "progress", "chunk": 1, "total": N}
data: {"type": "progress", "chunk": 2, "total": N}
...
data: {"type": "complete", "status": "success", "humanized_text": "...", "chunks_total": N, "latency_ms": M}
```

On error:
```
data: {"type": "error", "detail": "...", "chunk": N}
```

---

## Project Structure

```
VijayaMuchata/
├── backend/
│   ├── main.py              # FastAPI app, routes, models, SSE streaming
│   ├── humanizer.py         # Ollama integration, prompt builder, thinking suppression
│   ├── multi_pass.py        # Multi-pass engine
│   ├── chunker.py           # Intelligent text chunking (paragraph/sentence boundaries)
│   ├── services/
│   │   ├── file_parser.py   # PDF/DOCX/OCR extraction
│   │   └── pdf_exporter.py  # PDF generation (ReportLab)
│   └── tests/
│       ├── test_phase1.py   # Tone + strength tests
│       ├── test_phase3.py   # Upload tests
│       └── test_phase4.py   # OCR tests
├── frontend/
│   ├── src/
│   │   ├── App.jsx          # Main React component
│   │   ├── api.js           # API client + SSE stream reader
│   │   ├── main.jsx         # React entry point
│   │   └── index.css        # TailwindCSS imports
│   ├── index.html
│   ├── vite.config.js       # Vite config + API proxy
│   ├── tailwind.config.js
│   ├── vercel.json          # Vercel deployment config
│   └── package.json
├── .env                     # Local environment config
├── .env.example             # Environment template
├── .env.production          # Production env template
├── requirements.txt         # Python dependencies
├── start.bat                # Windows startup script
├── start.sh                 # macOS/Linux startup script
└── README.md
```

---

## Configuration (.env)

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_URL` | `http://localhost:11434` | Ollama server URL |
| `MODEL_NAME` | `gemma2:2b` | Default model for humanization |
| `OLLAMA_TIMEOUT` | `120` | Fallback per-request timeout (see per-model overrides below) |
| `GEMMA2_2B_TIMEOUT` | `120` | Timeout for gemma2:2b |
| `GEMMA2_9B_TIMEOUT` | `240` | Timeout for gemma2:9b |
| `QWEN3_8B_TIMEOUT` | `300` | Timeout for qwen3:8b |
| `QWEN3_5_9B_TIMEOUT` | `360` | Timeout for qwen3.5:9b |
| `MAX_TOKENS` | `2048` | Max tokens in model response |
| `CHUNK_MAX_CHARS` | `50000` | Max total chars for chunked processing |
| `CHUNK_SIZE` | `1200` | Target chunk size in characters |
| `CHUNK_MIN_SIZE` | `800` | Minimum chunk size before merging |
| `RATE_LIMIT` | `20` | Max requests per rate window |
| `RATE_WINDOW` | `60` | Rate window in seconds |

---

## Known Limitations

- **OCR is CPU-only** — Takes 5-30s per image depending on size
- **EasyOCR first run** — Downloads ~200MB of model files on first use (cached afterward)
- **Multi-pass is slow** — 3 passes on each chunk = 3 sequential LLM calls per chunk
- **No handwriting support** — EasyOCR is configured for printed text only
- **Chunked processing is sequential** — Each chunk waits for the previous one to finish
- **Ollama required locally** — Cannot be deployed to serverless platforms

---

## Deployment

### Frontend → Vercel

```bash
cd frontend
npm install
npx vercel --prod
```

The `vercel.json` rewrite rules proxy `/api/*` requests to your backend.

### Backend → Local / Self-hosted

```bash
# Start with production settings
ALLOWED_ORIGINS=https://your-frontend.vercel.app python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

### Backend → Render / HuggingFace Spaces

- **Render**: Use a Web Service (not free tier — needs 4GB+ RAM)
- **HuggingFace Spaces**: Use a Docker space with CPU (larger RAM tier)

> **Note:** Ollama requires local GPU/CPU access and cannot run on serverless platforms.

---

## Development

### Running tests

```bash
# From project root (with venv active)
python -m pytest backend/tests/ -v
```

### Testing chunking manually

```bash
python -c "
from backend.chunker import chunk_text
text = 'Paragraph one.\n\n' * 100
chunks = chunk_text(text)
print(f'{len(chunks)} chunks generated')
for i, c in enumerate(chunks[:3]):
    print(f'  Chunk {i+1}: {len(c)} chars')
"
```

---

## License

MIT
=======
AI-powered forensic analysis and document intelligence platform
>>>>>>> 8df22280c6a0274841061c293bc04b6b68612893
