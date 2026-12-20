"""Shared structured-output LLM helper.

Ollama is the only supported provider for now; a full provider client is doc 04
T2. The model id always comes from the resolved config profile.
"""

from __future__ import annotations

import re
import time
from typing import Any, TypeVar

from ollama import Client
from pydantic import BaseModel

import config

T = TypeVar("T", bound=BaseModel)

DEFAULT_PREFILL = "{"


def parse_json_content(content: str) -> str:
    text = content.strip()

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:
        raise ValueError("Model response does not contain a JSON object")

    return text[start : end + 1]


def call_structured(
    prompt: str,
    schema: type[T],
    profile: config.ModelProfile,
    *,
    client: Any | None = None,
    prefill: str = DEFAULT_PREFILL,
    sleep=time.sleep,
) -> T:
    """Call the model and validate its JSON against ``schema``.

    Retries transient failures. Any parse/validation failure that survives the
    retries is raised, never silently degraded.
    """
    profile = config.require_ollama(profile)

    if client is None:
        client = Client(timeout=profile.timeout_s)

    last_error: Exception | None = None

    for attempt in range(profile.retries + 1):
        try:
            messages = [{"role": "user", "content": prompt}]
            if prefill:
                messages.append({"role": "assistant", "content": prefill})

            response = client.chat(
                model=profile.model,
                messages=messages,
                format=schema.model_json_schema(),
                options={
                    "temperature": profile.temperature,
                    "num_predict": profile.max_tokens,
                },
            )

            content = (response.message.content or "").strip()

            if not content:
                raise ValueError("Model returned an empty response")

            if prefill and not content.lstrip().startswith("{"):
                content = prefill + content

            return schema.model_validate_json(parse_json_content(content))
        except Exception as error:
            last_error = error

            if attempt < profile.retries:
                sleep(1)

    raise last_error
