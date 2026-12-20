import config
import extract_semantics as module
from schemas.semantic import SemanticExtraction

PROFILE = config.PROFILES["ollama-omnicoder"]


class FakeMessage:
    content = (
        '{"skills": ["API Development"], "technologies": [], '
        '"achievement": null, "themes": []}'
    )


class FakeResponse:
    message = FakeMessage()


class FakeClient:
    last_kwargs = None

    def __init__(self, timeout):
        self.timeout = timeout

    def chat(self, **kwargs):
        FakeClient.last_kwargs = kwargs
        return FakeResponse()


def test_call_llm_uses_prefill_schema_and_coercion(monkeypatch):
    monkeypatch.setattr(module, "Client", FakeClient)

    result = module.call_llm("prompt", PROFILE)

    assert result.skills == ["API Development"]
    assert result.achievement == []
    assert FakeClient.last_kwargs["messages"][-1] == {
        "role": "assistant",
        "content": "{",
    }
    assert FakeClient.last_kwargs["format"] == (
        SemanticExtraction.model_json_schema()
    )
    assert FakeClient.last_kwargs["options"]["temperature"] == 0.0


def test_call_llm_retries_transient_failures(monkeypatch):
    calls = {"count": 0}

    class FlakyClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def chat(self, **kwargs):
            calls["count"] += 1

            if calls["count"] == 1:
                raise RuntimeError("transient")

            return FakeResponse()

    monkeypatch.setattr(module, "Client", FlakyClient)
    monkeypatch.setattr(module.time, "sleep", lambda _seconds: None)

    result = module.call_llm("prompt", PROFILE)

    assert result.skills == ["API Development"]
    assert calls["count"] == 2


def test_call_llm_raises_after_retries(monkeypatch):
    class FailingClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def chat(self, **kwargs):
            raise RuntimeError("permanent")

    monkeypatch.setattr(module, "Client", FailingClient)
    monkeypatch.setattr(module.time, "sleep", lambda _seconds: None)

    try:
        module.call_llm("prompt", PROFILE)
    except RuntimeError as error:
        assert str(error) == "permanent"
    else:
        raise AssertionError("call_llm did not raise")


def test_extract_semantics_replaces_text(monkeypatch):
    captured = {}

    class CapturingClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def chat(self, **kwargs):
            captured["prompt"] = kwargs["messages"][0]["content"]
            return FakeResponse()

    monkeypatch.setattr(module, "Client", CapturingClient)

    result = module.extract_semantics(
        "CV: {{TEXT}}",
        "Built APIs.",
        PROFILE,
    )

    assert captured["prompt"] == "CV: Built APIs."
    assert result.technologies == []
