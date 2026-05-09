"""Multi-pass humanization engine — sequential LLM passes for higher quality."""

import time
import logging
from backend.humanizer import humanize_text, MODEL_NAME, MULTI_PASS_PROMPTS

logger = logging.getLogger("vijayamuchata")

PASS_LABELS = {
    1: "Structural rewrite",
    2: "Flow polishing",
    3: "Robotic phrase cleanup",
}


def multi_pass_humanize(
    text: str,
    tone: str = "professional",
    strength: str = "medium",
    passes: int = 3,
    model_name: str | None = None,
) -> dict:
    """Run multiple humanization passes sequentially.

    Each pass feeds its output as input to the next pass.

    Parameters
    ----------
    text : str
        The original text to humanize.
    tone : str
        Writing tone applied to every pass.
    strength : str
        Rewrite strength applied to every pass.
    passes : int
        Number of passes (1, 2, or 3).
    model_name : str or None
        Override the model. If None, uses env default.

    Returns
    -------
    dict
        Keys: status, humanized_text, model_used, passes_requested,
        passes_completed, latency_ms (on success) or status, error (on failure).
    """
    t_start = time.perf_counter()
    model = model_name or MODEL_NAME
    current = text
    completed = 0

    for i in range(1, passes + 1):
        t_pass_start = time.perf_counter()

        if i == 1:
            result = humanize_text(
                current, tone=tone, strength=strength, model_name=model_name,
            )
        else:
            prompt = (
                MULTI_PASS_PROMPTS[i]
                + "\n\nText:\n{text}\n\nRewritten text:"
            )
            result = humanize_text(
                current,
                tone=tone,
                strength=strength,
                prompt_override=prompt,
                model_name=model_name,
            )

        pass_elapsed = int((time.perf_counter() - t_pass_start) * 1000)
        logger.info(
            "Multi-pass pass %d/%d: %s (%d chars → %d chars) in %d ms",
            i, passes, PASS_LABELS[i],
            len(current), len(result.get("humanized_text", "")),
            pass_elapsed,
        )

        if result["status"] == "error":
            result["passes_completed"] = completed
            logger.error("Multi-pass failed on pass %d after %d ms", i, pass_elapsed)
            return result

        current = result["humanized_text"]
        completed = i

    total_elapsed = int((time.perf_counter() - t_start) * 1000)
    logger.info(
        "Multi-pass complete: %d passes, %d total chars, %d ms total",
        passes, len(current), total_elapsed,
    )

    return {
        "status": "success",
        "humanized_text": current,
        "model_used": model,
        "passes_requested": passes,
        "passes_completed": completed,
        "latency_ms": total_elapsed,
    }
