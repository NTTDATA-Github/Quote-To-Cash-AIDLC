from __future__ import annotations

import base64
import io
import json

from src.shared.llm.foundry import AzureFoundryLlmClient


def test_ask_with_document_sends_the_pdf_as_a_base64_document_block(
    monkeypatch,
) -> None:
    """Same `document` content block as `AnthropicLlmClient` — Foundry serves the same
    Anthropic Messages API, just through its own endpoint/auth header."""
    captured: dict[str, object] = {}

    def fake_urlopen(request, timeout=0):  # type: ignore[no-untyped-def]
        captured["url"] = request.full_url
        captured["api_key"] = request.get_header("Api-key")
        captured["body"] = json.loads(request.data)
        body = json.dumps({"content": [{"type": "text", "text": "extracted"}]}).encode()
        return io.BytesIO(body)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    client = AzureFoundryLlmClient(
        "https://my-foundry.api.foundry.azure.com", api_key="fk-test", model_id="claude-haiku-5-5"
    )
    text = client.ask_with_document("sys", "usr", b"%PDF-1.4 fake bytes")

    assert text == "extracted"
    assert captured["url"] == "https://my-foundry.api.foundry.azure.com/v1/messages"
    assert captured["api_key"] == "fk-test"
    content = captured["body"]["messages"][0]["content"]  # type: ignore[index]
    assert content[0]["type"] == "document"
    assert base64.b64decode(content[0]["source"]["data"]) == b"%PDF-1.4 fake bytes"
    assert content[1] == {"type": "text", "text": "usr"}
