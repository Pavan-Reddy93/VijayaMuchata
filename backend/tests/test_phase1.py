"""Tests for Phase 1 — Tone + Strength Controls."""

import sys
import os
import requests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from backend.humanizer import (
    build_humanize_prompt,
    humanize_text,
    TONE_INSTRUCTIONS,
    STRENGTH_INSTRUCTIONS,
    STRENGTH_TEMPERATURE,
)
from backend.main import app, HumanizeRequest, ALLOWED_TONES, ALLOWED_STRENGTHS
from pydantic import ValidationError
from fastapi.testclient import TestClient

client = TestClient(app)

# ── Detect if Ollama is running ────────────────────────────────────────────
try:
    r = requests.get("http://localhost:11434/api/tags", timeout=3)
    OLLAMA_RUNNING = r.status_code == 200
except Exception:
    OLLAMA_RUNNING = False


# ── Prompt builder tests ───────────────────────────────────────────────────

def test_default_prompt():
    prompt = build_humanize_prompt("Hello world")
    assert "Tone:" in prompt
    assert "Strength:" in prompt
    assert "Make moderate changes" in prompt


def test_all_tone_values():
    for tone in TONE_INSTRUCTIONS:
        prompt = build_humanize_prompt("Hello", tone=tone)
        assert TONE_INSTRUCTIONS[tone][:20] in prompt, f"Tone '{tone}' instructions missing"


def test_all_strength_values():
    for strength in STRENGTH_INSTRUCTIONS:
        prompt = build_humanize_prompt("Hello", strength=strength)
        assert STRENGTH_INSTRUCTIONS[strength][:20] in prompt, f"Strength '{strength}' instructions missing"


def test_temperature_mapping():
    assert STRENGTH_TEMPERATURE["light"] == 0.3
    assert STRENGTH_TEMPERATURE["medium"] == 0.75
    assert STRENGTH_TEMPERATURE["aggressive"] == 0.9


# ── Validation tests ───────────────────────────────────────────────────────

def test_default_values():
    req = HumanizeRequest(text="Hello")
    assert req.tone == "professional"
    assert req.strength == "medium"


def test_explicit_valid_values():
    for tone in ALLOWED_TONES:
        req = HumanizeRequest(text="Hello", tone=tone)
        assert req.tone == tone
    for strength in ALLOWED_STRENGTHS:
        req = HumanizeRequest(text="Hello", strength=strength)
        assert req.strength == strength


def test_backward_compatibility():
    req = HumanizeRequest(text="Legacy call without tone/strength")
    assert req.tone == "professional"
    assert req.strength == "medium"


def test_invalid_tone_rejected():
    try:
        HumanizeRequest(text="Hello", tone="not_a_tone")
        assert False, "Should have rejected invalid tone"
    except ValidationError as e:
        assert "tone must be one of" in str(e)


def test_invalid_strength_rejected():
    try:
        HumanizeRequest(text="Hello", strength="super")
        assert False, "Should have rejected invalid strength"
    except ValidationError as e:
        assert "strength must be one of" in str(e)


def test_empty_text_still_rejected():
    try:
        HumanizeRequest(text="   ")
        assert False, "Should have rejected empty text"
    except ValidationError as e:
        assert "text cannot be empty" in str(e)


# ── API endpoint tests ─────────────────────────────────────────────────────

def test_health_still_works():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "VijayaMuchata"


def test_invalid_tone_via_api():
    response = client.post("/humanize", json={"text": "Hello", "tone": "bad"})
    assert response.status_code == 422
    data = response.json()
    assert any("tone" in str(err.get("loc", "")) for err in data.get("detail", []))


def test_invalid_strength_via_api():
    response = client.post("/humanize", json={"text": "Hello", "strength": "max"})
    assert response.status_code == 422
    data = response.json()
    assert any("strength" in str(err.get("loc", "")) for err in data.get("detail", []))


def test_chars_limit_still_works():
    long_text = "x" * 5001
    response = client.post("/humanize", json={"text": long_text})
    assert response.status_code == 422
    data = response.json()
    assert "5000 character limit" in data["detail"]


def test_backward_compat_no_tone_or_strength():
    """Old-style request without tone/strength is accepted (validates via schema)."""
    # Validate the serialization layer only — HumanizeRequest accepts no tone/strength
    req = HumanizeRequest(text="Hello world")
    assert req.tone == "professional"
    assert req.strength == "medium"
    assert req.text == "Hello world"


# ── Live integration tests (require Ollama) ────────────────────────────────

def test_live_humanize_with_casual_aggressive():
    """This test only runs when Ollama is reachable."""
    if not OLLAMA_RUNNING:
        return
    from backend.humanizer import OLLAMA_URL
    result = humanize_text("The implementation of the protocol was executed.", tone="casual", strength="aggressive")
    assert result["status"] == "success"
    assert result["humanized_text"].strip()
