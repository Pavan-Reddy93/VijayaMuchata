"""Intelligent text chunking for long document processing.

Splits long text into chunks at natural boundaries (paragraphs > sentences)
so each chunk is independently humanizable without losing context.

Chunk size: 800-1200 characters by default.
"""

import re


def chunk_text(
    text: str,
    max_chunk_size: int = 1200,
    min_chunk_size: int = 800,
) -> list[str]:
    """Split text into chunks at natural boundaries.

    Strategy (priority order):
    1. Paragraph boundaries (double newlines) — preferred split
    2. Sentence boundaries (for paragraphs exceeding max_chunk_size)
    3. Accumulate into chunks between min_chunk_size and max_chunk_size

    Parameters
    ----------
    text : str
        The full text to split into chunks.
    max_chunk_size : int
        Upper bound for each chunk in characters.
    min_chunk_size : int
        Lower bound — chunks below this will merge with the next.

    Returns
    -------
    list[str]
        Non-empty text chunks.
    """
    if not text or not text.strip():
        return []

    text = text.replace("\r\n", "\n").strip()
    paragraphs = [p.strip() for p in re.split(r"\n\n+", text) if p.strip()]

    if not paragraphs:
        return []

    chunks: list[str] = []
    buffer: list[str] = []
    buffer_len = 0

    def _flush():
        nonlocal buffer, buffer_len
        if buffer:
            chunks.append("\n\n".join(buffer))
        buffer = []
        buffer_len = 0

    for para in paragraphs:
        para_len = len(para)

        # Fits in current buffer — add and continue
        if buffer_len + para_len + 2 <= max_chunk_size:
            buffer.append(para)
            buffer_len += para_len + (2 if buffer_len > 0 else 0)
            continue

        # Buffer is already substantial — flush it first
        if buffer_len >= min_chunk_size:
            _flush()

        # Paragraph fits in a single chunk on its own
        if para_len <= max_chunk_size:
            buffer.append(para)
            buffer_len = para_len
            continue

        # Paragraph is too large — split by sentences
        sentences = re.split(r"(?<=[.!?])\s+", para)
        sent_buffer: list[str] = []
        sent_len = 0

        for sent in sentences:
            sl = len(sent)
            if sent_len + sl > max_chunk_size and sent_buffer:
                chunks.append(" ".join(sent_buffer))
                sent_buffer = [sent]
                sent_len = sl
            else:
                sent_buffer.append(sent)
                sent_len += sl + (1 if sent_len > 0 else 0)

        if sent_buffer:
            buffer = sent_buffer
            buffer_len = sent_len

    _flush()
    return [c for c in chunks if c.strip()]


def estimate_chunks(
    text: str,
    max_chunk_size: int = 1200,
    min_chunk_size: int = 800,
) -> int:
    """Return the estimated number of chunks without building them.

    Useful for progress estimation before processing starts.
    """
    return len(chunk_text(text, max_chunk_size, min_chunk_size))
