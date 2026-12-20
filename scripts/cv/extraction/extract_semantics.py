import json
import sys
import time
from pathlib import Path

from ollama import Client

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = Path(__file__).resolve().parents[2]
for path in (PROJECT_ROOT, SCRIPTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import config
from schemas.semantic import SemanticExtraction


PROMPT_PATH = config.PROMPTS_DIR / "extract_semantics.md"
OUTPUT_PATH = config.SEMANTICS_PATH
PARSED_PATH = config.PARSED_EXPERIENCES_PATH


def load_parsed_experiences() -> list[dict]:
    if not PARSED_PATH.exists():
        raise FileNotFoundError(
            f"Parsed experiences not found: {PARSED_PATH}. "
            "Run stage C2 (materialize_experiences.py) first."
        )

    document = json.loads(
        PARSED_PATH.read_text(encoding="utf-8")
    )

    return document["experiences"]


def load_prompt() -> str:
    return PROMPT_PATH.read_text(
        encoding="utf-8"
    )


def load_results() -> list[dict]:
    if not OUTPUT_PATH.exists():
        return []

    return json.loads(
        OUTPUT_PATH.read_text(
            encoding="utf-8"
        )
    )


def save_results(results: list[dict]):
    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        json.dumps(
            results,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def call_llm(
    prompt: str,
    profile: config.ModelProfile,
) -> SemanticExtraction:
    client = Client(timeout=profile.timeout_s)
    last_error = None

    for attempt in range(profile.retries + 1):
        try:
            response = client.chat(
                model=profile.model,
                messages=[
                    {
                        "role": "user",
                        "content": prompt,
                    },
                    {
                        "role": "assistant",
                        "content": "{",
                    },
                ],
                format=SemanticExtraction.model_json_schema(),
                options={
                    "temperature": profile.temperature,
                    "num_predict": profile.max_tokens,
                },
            )

            content = (response.message.content or "").strip()

            if not content.startswith("{"):
                content = "{" + content

            return SemanticExtraction.model_validate_json(content)
        except Exception as error:
            last_error = error

            if attempt < profile.retries:
                time.sleep(1)

    raise last_error


def extract_semantics(
    prompt_template: str,
    responsibility: str,
    profile: config.ModelProfile,
) -> SemanticExtraction:
    prompt = prompt_template.replace(
        "{{TEXT}}",
        responsibility,
    )

    return call_llm(prompt, profile)


def make_result_key(
    experience_id: str,
    responsibility: dict,
) -> str:
    return (
        f"{experience_id}:"
        f"{responsibility['description']}"
    )


def main():

    print("Reading parsed experiences...")

    experiences = load_parsed_experiences()

    prompt_template = load_prompt()

    results = load_results()

    processed_keys = {
        result["key"]
        for result in results
    }

    profile = None

    total_responsibilities = sum(
        len(experience["responsibilities"])
        for experience in experiences
    )

    print(
        f"Found {len(experiences)} experiences."
    )

    print(
        f"Found {total_responsibilities} responsibilities."
    )

    print(
        f"Already processed: "
        f"{len(processed_keys)}"
    )

    for experience in experiences:

        print()
        print("=" * 70)
        print(
            f"{experience['company']} "
            f"— {experience['title']}"
        )
        print("=" * 70)

        for index, responsibility in enumerate(
            experience["responsibilities"],
            start=1,
        ):

            key = make_result_key(
                experience["id"],
                responsibility,
            )

            if key in processed_keys:
                print()
                print(
                    f"[SKIP] Responsibility {index} "
                    f"already processed."
                )
                continue

            if profile is None:
                profile = config.require_ollama(
                    config.resolve_stage("semantic_extraction")
                )
                print(f"Model: {profile.model} ({profile.provider})")

            description = responsibility["description"]

            print()
            print(
                f"[PROCESS] Responsibility {index}:"
            )
            print(description)

            try:

                semantics = extract_semantics(
                    prompt_template,
                    description,
                    profile,
                )

                result = {
                    "key": key,
                    "experience_id": experience["id"],
                    "company": experience["company"],
                    "title": experience["title"],
                    "responsibility": responsibility,
                    "semantics": semantics.model_dump(mode="json"),
                    "resolved_model": profile.as_dict(),
                }

                results.append(result)

                save_results(results)

                processed_keys.add(key)

                print()
                print("Semantic extraction:")
                print(
                    json.dumps(
                        semantics.model_dump(mode="json"),
                        indent=2,
                    )
                )

                print(
                    f"Saved to: {OUTPUT_PATH}"
                )

            except Exception as error:

                print()
                print(
                    f"[ERROR] "
                    f"Could not process responsibility:"
                )
                print(error)

                print(
                    "Continuing with next responsibility..."
                )

    print()
    print("=" * 70)
    print("SUMMARY")
    print("=" * 70)

    print(
        f"Processed results: {len(results)}"
    )

    print(
        f"Output: {OUTPUT_PATH}"
    )


if __name__ == "__main__":
    main()