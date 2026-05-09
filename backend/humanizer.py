"""Ollama integration and prompt logic for text humanization.

Model recommendations (configurable via MODEL_NAME in .env):
  - qwen3:8b       (fast mode,     CPU-friendly, 4-bit quantised, ~5-15s)
  - gemma2:2b      (fast mode,     very small, fastest inference, ~3-8s)
  - gemma2:9b      (balanced mode, good quality/speed trade-off, ~8-20s)
  - qwen3.5:9b     (quality mode,  best rewrite quality, ~15-40s on CPU)

For academic/research rewriting, gemma2:9b or qwen3.5:9b are recommended.
For fast local CPU inference, gemma2:2b is the best choice.
"""

import os
import re
import time
import logging
import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("vijayamuchata")

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL_NAME = os.getenv("MODEL_NAME", "qwen3:8b")
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "120"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "2048"))

MODEL_TIMEOUTS: dict[str, int] = {
    "gemma2:2b": int(os.getenv("GEMMA2_2B_TIMEOUT", "120")),
    "gemma2:9b": int(os.getenv("GEMMA2_9B_TIMEOUT", "240")),
    "qwen3:8b": int(os.getenv("QWEN3_8B_TIMEOUT", "300")),
    "qwen3.5:9b": int(os.getenv("QWEN3_5_9B_TIMEOUT", "360")),
}


# ── Qwen thinking suppression ────────────────────────────────────────────────
#
# Root cause: Qwen3/3.5 models natively emit a reasoning chain (wrapped in
# <think>...</think> tags) *before* the final answer.  On CPU this takes
# 30-120+ seconds and the response contains both the thinking trace and the
# rewritten text, often causing timeout errors (503 after 120 s).
#
# Fix strategy (applied to every prompt + response):
#
#   1.  Prompt prefix — a "no thinking" instruction at the very start
#       (appended to EVERY prompt).
#   2.  Ollama option — pass "think": false if the model supports it.
#   3.  Response stripper — remove any <think>…</think> artifacts that leak
#       through despite the above measures.
#   4.  Aggressive num_predict (MAX_TOKENS) — cap total tokens so the model
#       cannot afford to waste generations on reasoning.
#

_NO_THINKING_PREFIX = (
    "CRITICAL: Do NOT think, reason, analyze, or explain. "
    "Do NOT output any thinking, reasoning, chain-of-thought, or deliberation. "
    "Skip the thinking phase entirely. "
    "Return ONLY the rewritten text with no preamble, no explanation, "
    "no tags, and no labels.\n\n"
)

_THINK_RE_WHOLE = re.compile(r"<think>.*?</think>", re.DOTALL)
_THINK_RE_TAG = re.compile(r"</?think>")


def _strip_thinking(response: str) -> str:
    """Remove Qwen thinking/reasoning artifacts from model output."""
    text = _THINK_RE_WHOLE.sub("", response)
    text = _THINK_RE_TAG.sub("", text)
    return text.strip()


TONE_INSTRUCTIONS = {
    "professional": (
        "Use a professional, confident tone. Sound like a competent business "
        "professional \u2014 clear, direct, and polished. Avoid slang and overly "
        "casual expressions."
    ),
    "casual": (
        "Use a casual, conversational tone. Write like you are explaining something "
        "to a friend \u2014 relaxed, natural, and easygoing. Contractions (like "
        "don't, it's, you're) are welcome."
    ),
    "academic": (
        "Use a scholarly, academic tone suitable for research and technical writing. "
        "Employ precise disciplinary terminology, nuanced arguments, and varied "
        "sentence structures. Avoid repetitive transitional phrases such as "
        "'Moreover', 'Furthermore', 'In addition', 'It is important to note'. "
        "Write with the clarity and authority of an experienced researcher "
        "publishing in a peer-reviewed journal. Maintain technical accuracy "
        "while improving readability and natural flow."
    ),
    "friendly": (
        "Use a warm, friendly tone. Be approachable and personable. Write like a "
        "helpful colleague who genuinely wants the reader to understand."
    ),
}

STRENGTH_INSTRUCTIONS = {
    "light": (
        "Make minimal changes. Preserve the original structure and most of the "
        "original wording. Fix only the most obvious robotic or AI-sounding phrases."
    ),
    "medium": (
        "Make moderate changes. Restructure awkward sentences, vary sentence length, "
        "and improve overall flow. Keep the original meaning but significantly "
        "rework the expression."
    ),
    "aggressive": (
        "Make aggressive changes. Completely restructure the text for natural flow. "
        "Remove ALL traces of AI-generated phrasing. The output should read as if "
        "written entirely by a human with no constraints."
    ),
}

STRENGTH_TEMPERATURE = {
    "light": 0.3,
    "medium": 0.75,
    "aggressive": 0.9,
}


def build_humanize_prompt(
    text: str,
    tone: str = "professional",
    strength: str = "medium",
) -> str:
    """Build the system prompt that instructs the model to humanize text.

    Parameters
    ----------
    text : str
        The AI-generated or rough text to humanize.
    tone : str
        One of 'professional', 'casual', 'academic', 'friendly'.
    strength : str
        One of 'light', 'medium', 'aggressive'.

    Returns
    -------
    str
        The full prompt sent to the LLM.
    """
    tone_instruction = TONE_INSTRUCTIONS.get(tone, TONE_INSTRUCTIONS["professional"])
    strength_instruction = STRENGTH_INSTRUCTIONS.get(
        strength, STRENGTH_INSTRUCTIONS["medium"]
    )

    return f"""{_NO_THINKING_PREFIX}You are an expert academic writing editor. Your only job is to rewrite the text below so it sounds natural, clear, and written by a human expert.

Tone: {tone_instruction}
Strength: {strength_instruction}

Follow these rules strictly:
- Keep the same meaning and technical accuracy \u2014 do not add or remove information
- Remove robotic, repetitive, or overly formal phrasing
- Vary sentence length naturally (mix short and long sentences)
- Avoid filler phrases like "In conclusion", "It is important to note", "Furthermore", "Notably", "Moreover"
- Do NOT use transitional crutches that make text sound AI-generated
- Write in a direct, natural tone appropriate to the subject matter
- Return ONLY the rewritten text \u2014 no labels, no explanations, no extra commentary, no preamble

Text to rewrite:
{text}

Rewritten text:"""


MULTI_PASS_PROMPTS = {
    2: (
        "Polish the following text for better readability and natural flow. "
        "Vary sentence length, improve transitions between ideas, and make it "
        "sound more natural where appropriate. Keep the same meaning. "
        "Do NOT include any reasoning, explanation, or thinking."
    ),
    3: (
        "Do a final cleanup pass. Remove ANY remaining robotic, formal, or "
        "AI-sounding phrases. Make the text read as if it was written entirely "
        "by a human with no constraints. "
        "Do NOT include any reasoning, explanation, or thinking."
    ),
}


def _timeout_recommendation(model: str) -> str:
    """Return a human-readable recommendation for timeout errors based on model."""
    recommendations = {
        "gemma2:2b": (
            "This is the fastest model — the timeout may indicate Ollama is still "
            "loading the model into memory. Try again once the model is cached."
        ),
        "gemma2:9b": (
            "gemma2:9b is a larger model and may be slow on CPU-only systems. "
            "Consider switching to gemma2:2b for faster results."
        ),
        "qwen3:8b": (
            "qwen3:8b performs extensive reasoning and is best suited for systems "
            "with a GPU. On CPU, consider gemma2:2b for faster turnaround."
        ),
        "qwen3.5:9b": (
            "qwen3.5:9b is the largest model and requires significant compute. "
            "On CPU-only systems, gemma2:2b is strongly recommended."
        ),
    }
    return recommendations.get(model, (
        "Try a smaller model (gemma2:2b) for faster results on your hardware."
    ))


def humanize_text(
    text: str,
    tone: str = "professional",
    strength: str = "medium",
    prompt_override: str | None = None,
    model_name: str | None = None,
) -> dict:
    """Send text to Ollama and return the humanized result as a dict.

    Parameters
    ----------
    text : str
        The text to humanize.
    tone : str
        Writing tone: 'professional', 'casual', 'academic', or 'friendly'.
    strength : str
        Rewrite strength: 'light', 'medium', or 'aggressive'.
    prompt_override : str or None
        If provided, use this prompt template (must contain {text}) instead
        of the standard build_humanize_prompt.
    model_name : str or None
        Override the model (from MODEL_NAME env). If None, uses env default.

    Returns
    -------
    dict
        Keys: status, humanized_text, model_used, latency_ms (on success)
        or status, error (on failure).
    """
    t_start = time.perf_counter()
    model = model_name or MODEL_NAME

    if prompt_override:
        prompt = prompt_override.format(text=text)
    else:
        prompt = build_humanize_prompt(text, tone=tone, strength=strength)

    temperature = STRENGTH_TEMPERATURE.get(strength, 0.75)

    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": temperature,
            "top_p": 0.9,
            "num_predict": MAX_TOKENS,
            "think": False,
        },
    }

    timeout_sec = MODEL_TIMEOUTS.get(model, OLLAMA_TIMEOUT)

    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json=payload,
            timeout=timeout_sec,
        )
        response.raise_for_status()

        data = response.json()
        raw = data.get("response", "").strip()
        humanized = _strip_thinking(raw)

        elapsed_ms = int((time.perf_counter() - t_start) * 1000)
        generation_ms = elapsed_ms  # total includes network + inference
        input_chars = len(text)
        output_chars = len(humanized)
        chars_per_sec = output_chars / (elapsed_ms / 1000) if elapsed_ms > 0 else 0
        logger.info(
            "Timing: model=%s | chars_in=%d | chars_out=%d | "
            "generation=%d ms | speed=%.1f chars/s | tone=%s | strength=%s",
            model, input_chars, output_chars, generation_ms,
            chars_per_sec, tone, strength,
        )

        if not humanized:
            logger.warning("Empty response after stripping artifacts (raw was %d chars)", len(raw))
            return {
                "status": "error",
                "error": "Model returned an empty response. Try again.",
            }

        return {
            "status": "success",
            "humanized_text": humanized,
            "model_used": model,
            "latency_ms": elapsed_ms,
            "input_chars": input_chars,
            "output_chars": output_chars,
            "chars_per_sec": round(chars_per_sec, 1),
        }

    except requests.exceptions.ConnectionError:
        elapsed_ms = int((time.perf_counter() - t_start) * 1000)
        logger.error("Ollama connection failed after %d ms", elapsed_ms)
        return {
            "status": "error",
            "error": (
                "Cannot connect to Ollama at "
                + OLLAMA_URL
                + ". Run: ollama serve"
            ),
        }

    except requests.exceptions.Timeout:
        elapsed_ms = int((time.perf_counter() - t_start) * 1000)
        logger.error(
            "Ollama timeout after %d ms (timeout=%ss, model=%s)",
            elapsed_ms, timeout_sec, model,
        )
        elapsed_sec = elapsed_ms // 1000
        return {
            "status": "error",
            "error": (
                f"Request timed out after {elapsed_sec}s using {model}. "
                + _timeout_recommendation(model)
                + f" You can also increase the timeout (current: {timeout_sec}s) "
                  "via OLLAMA_TIMEOUT in .env."
            ),
        }

    except requests.exceptions.HTTPError as e:
        elapsed_ms = int((time.perf_counter() - t_start) * 1000)
        logger.error("Ollama HTTP error after %d ms: %s", elapsed_ms, e)
        return {
            "status": "error",
            "error": f"Ollama returned HTTP {e.response.status_code}: {e.response.text}",
        }

    except Exception as e:
        elapsed_ms = int((time.perf_counter() - t_start) * 1000)
        logger.error("Unexpected error after %d ms: %s", elapsed_ms, str(e))
        return {"status": "error", "error": str(e)}


def check_ollama_connection() -> bool:
    """Return True if Ollama is reachable, False otherwise."""
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        return r.status_code == 200
    except Exception:
        return False
