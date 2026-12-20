import pytest
from pydantic import BaseModel

import config
from llm_client import call_structured, parse_json_content


class Sample(BaseModel):
    value: str


class FakeMessage:
    def __init__(self, content: str):
        self.content = content


class FakeResponse:
    def __init__(self, content: str):
        self.message = FakeMessage(content)


class FakeClient:
    def __init__(self, responses: list):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)

        if isinstance(item, Exception):
            raise item

        return FakeResponse(item)


def ollama_profile(**overrides):
    return config.resolve_profile("ollama-default", overrides or None)


def test_call_structured_returns_validated_model():
    client = FakeClient(['{"value": "ok"}'])

    result = call_structured(
        "prompt",
        Sample,
        ollama_profile(),
        client=client,
        sleep=lambda _: None,
    )

    assert result.value == "ok"

    call = client.calls[0]
    assert call["model"] == "qwen3:8b"
    assert call["format"] == Sample.model_json_schema()
    assert call["messages"][-1] == {"role": "assistant", "content": "{"}


def test_call_structured_retries_then_succeeds():
    client = FakeClient([ValueError("boom"), '{"value": "ok"}'])

    result = call_structured(
        "prompt",
        Sample,
        ollama_profile(),
        client=client,
        sleep=lambda _: None,
    )

    assert result.value == "ok"
    assert len(client.calls) == 2


def test_call_structured_raises_after_retries():
    client = FakeClient(
        [ValueError("boom"), ValueError("boom"), ValueError("boom")]
    )

    with pytest.raises(ValueError, match="boom"):
        call_structured(
            "prompt",
            Sample,
            ollama_profile(),
            client=client,
            sleep=lambda _: None,
        )

    assert len(client.calls) == 3


def test_call_structured_rejects_empty_response():
    client = FakeClient(["", "", ""])

    with pytest.raises(ValueError, match="empty response"):
        call_structured(
            "prompt",
            Sample,
            ollama_profile(),
            client=client,
            sleep=lambda _: None,
        )


def test_call_structured_prefills_missing_opening_brace():
    client = FakeClient(['"value": "ok"}'])

    result = call_structured(
        "prompt",
        Sample,
        ollama_profile(),
        client=client,
        sleep=lambda _: None,
    )

    assert result.value == "ok"


def test_call_structured_prefills_with_nested_braces():
    class Nested(BaseModel):
        items: list[Sample]

    client = FakeClient(['\n  "items": [\n    {"value": "ok"}\n  ]\n}'])

    result = call_structured(
        "prompt",
        Nested,
        ollama_profile(),
        client=client,
        sleep=lambda _: None,
    )

    assert result.items[0].value == "ok"


def test_call_structured_rejects_non_ollama_profile():
    profile = config.resolve_profile("opencode-default")

    with pytest.raises(RuntimeError, match="only supports"):
        call_structured(
            "prompt",
            Sample,
            profile,
            client=FakeClient([]),
        )


def test_parse_json_content_strips_code_fences():
    assert parse_json_content('```json\n{"value": "ok"}\n```') == (
        '{"value": "ok"}'
    )


def test_parse_json_content_requires_object():
    with pytest.raises(ValueError, match="does not contain"):
        parse_json_content("no json here")
