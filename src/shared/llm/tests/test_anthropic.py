from __future__ import annotations

import io
import json

import pytest
from src.shared.llm.anthropic import AnthropicLlmClient


def test_ask_posts_to_the_messages_api_and_extracts_text(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_urlopen(request, timeout=0):  # type: ignore[no-untyped-def]
        captured["url"] = request.full_url
        captured["api_key"] = request.get_header("X-api-key")
        captured["body"] = json.loads(request.data)
        body = json.dumps({"content": [{"type": "text", "text": "hello"}]}).encode()
        return io.BytesIO(body)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    text = AnthropicLlmClient("claude-haiku-4-5-20251001", api_key="sk-test").ask("sys", "usr")

    assert text == "hello"
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["api_key"] == "sk-test"
    assert captured["body"] == {
        "model": "claude-haiku-4-5-20251001",
        "max_tokens": 4096,
        "system": "sys",
        "messages": [{"role": "user", "content": "usr"}],
        "temperature": 0,
    }


def test_no_api_key_raises_without_making_a_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def fail_urlopen(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("must not call out with no api key")

    monkeypatch.setattr("urllib.request.urlopen", fail_urlopen)

    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        AnthropicLlmClient("claude-haiku-4-5-20251001").ask("sys", "usr")


def test_api_key_falls_back_to_the_environment_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-from-env")
    captured: dict[str, object] = {}

    def fake_urlopen(request, timeout=0):  # type: ignore[no-untyped-def]
        captured["api_key"] = request.get_header("X-api-key")
        body = json.dumps({"content": [{"type": "text", "text": "ok"}]}).encode()
        return io.BytesIO(body)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    AnthropicLlmClient("claude-haiku-4-5-20251001").ask("sys", "usr")

    assert captured["api_key"] == "sk-from-env"


def test_ask_with_document_sends_the_pdf_as_a_base64_document_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """BE-14's PO-in: the whole PDF goes over as one `document` content block, next to
    the text instruction — no separate OCR step, Claude reads scanned pages itself."""
    captured: dict[str, object] = {}

    def fake_urlopen(request, timeout=0):  # type: ignore[no-untyped-def]
        captured["body"] = json.loads(request.data)
        body = json.dumps({"content": [{"type": "text", "text": "extracted"}]}).encode()
        return io.BytesIO(body)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    text = AnthropicLlmClient("claude-haiku-4-5-20251001", api_key="sk-test").ask_with_document(
        "sys", "usr", b"%PDF-1.4 fake bytes"
    )

    assert text == "extracted"
    content = captured["body"]["messages"][0]["content"]  # type: ignore[index]
    assert content[0]["type"] == "document"
    assert content[0]["source"]["media_type"] == "application/pdf"
    import base64

    assert base64.b64decode(content[0]["source"]["data"]) == b"%PDF-1.4 fake bytes"
    assert content[1] == {"type": "text", "text": "usr"}


def test_ask_with_document_without_an_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        AnthropicLlmClient("claude-haiku-4-5-20251001").ask_with_document("sys", "usr", b"%PDF")
