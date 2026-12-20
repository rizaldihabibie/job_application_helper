import ast
import shutil
import sys
from pathlib import Path


import run_match

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
SCHEMAS = ROOT / "schemas"

MATCHING_ROOTS = [
    "normalize_job",
    "extract_requirements",
    "match_requirements",
    "resolve_matches",
    "kb_index",
    "score_match",
    "render_match_report",
    "run_match",
    "config",
    "ids",
    "schemas.job",
    "schemas.match",
    "schemas.career",
    "schemas.evidence",
]

FORBIDDEN_MODULES = {
    "schemas.tailored",
    "schemas.traceability",
    "select_content",
    "rewrite_cv",
    "validate_tailored_cv",
    "render_cv",
    "validate_pdf",
    "generate_cv",
}

FORBIDDEN_TEXT = ("data/tailored", "tailored/", "tailored_cv")

FIXTURES = Path(__file__).parent / "fixtures" / "jobs"
JD_PATH = FIXTURES / "backend-engineer.txt"
REQUIREMENTS_PATH = FIXTURES / "backend-engineer_requirements.json"
ASSESSMENTS_PATH = FIXTURES / "backend-engineer_assessments.json"
KB_PATH = FIXTURES / "kb_min.json"
GENERATED_AT = "2026-11-30T00:00:00Z"


MODULE_DIRS = (
    SCRIPTS,
    SCRIPTS / "job",
    SCRIPTS / "cv" / "extraction",
    SCRIPTS / "cv" / "knowledge_base",
)


def module_path(name: str) -> Path | None:
    if name.startswith("schemas."):
        return SCHEMAS / f"{name.split('.', 1)[1]}.py"

    if name.startswith("scripts."):
        name = name.split(".", 1)[1]

    for directory in MODULE_DIRS:
        candidate = directory / f"{name}.py"
        if candidate.is_file():
            return candidate

    return SCRIPTS / f"{name}.py"


def parse_module(path: Path) -> tuple[set[str], list[str]]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imports.add(module)
            for alias in node.names:
                imports.add(f"{module}.{alias.name}" if module else alias.name)

    return imports, [source]


def is_forbidden_module(name: str) -> bool:
    return any(
        name == forbidden or name.startswith(f"{forbidden}.")
        for forbidden in FORBIDDEN_MODULES
    )


def walk_matching_graph() -> tuple[dict[str, Path], list[str]]:
    visited: dict[str, Path] = {}
    violations: list[str] = []
    pending = list(MATCHING_ROOTS)

    while pending:
        name = pending.pop()
        if name in visited:
            continue

        path = module_path(name)
        if path is None or not path.is_file():
            continue

        visited[name] = path
        imports, sources = parse_module(path)

        for imported in sorted(imports):
            if is_forbidden_module(imported):
                violations.append(
                    f"{path.relative_to(ROOT)} imports {imported}"
                )

        for source in sources:
            for token in FORBIDDEN_TEXT:
                if token in source:
                    violations.append(
                        f"{path.relative_to(ROOT)} references {token!r}"
                    )

        pending.extend(sorted(imports))

    return visited, violations


def test_matching_modules_do_not_depend_on_tailored_cv_generation():
    visited, violations = walk_matching_graph()

    assert violations == []
    assert {
        "run_match",
        "score_match",
        "render_match_report",
        "match_requirements",
        "schemas.match",
        "config",
    } <= set(visited)


def test_no_matching_source_mentions_the_tailored_output_tree():
    visited, _ = walk_matching_graph()

    for path in visited.values():
        source = path.read_text(encoding="utf-8")
        for token in FORBIDDEN_TEXT:
            assert token not in source, (
                f"{path.relative_to(ROOT)} references {token!r}"
            )


def test_matching_pipeline_reads_only_kb_jd_and_own_artifacts(
    monkeypatch,
    tmp_path,
):
    prefix = "test-candidate_backend-engineer"
    shutil.copyfile(
        REQUIREMENTS_PATH,
        tmp_path / f"{prefix}_requirements.json",
    )
    shutil.copyfile(
        ASSESSMENTS_PATH,
        tmp_path / f"{prefix}_assessments.json",
    )

    reads: list[Path] = []
    original_read_text = Path.read_text

    def spy(self, *args, **kwargs):
        reads.append(self.resolve())
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", spy)

    def no_model_call(*_args, **_kwargs):
        raise AssertionError("gold fixtures must not call the model")

    monkeypatch.setattr(run_match, "extract_requirement_set", no_model_call)
    monkeypatch.setattr(run_match, "build_assessment_set", no_model_call)
    monkeypatch.setattr(run_match, "_now", lambda: GENERATED_AT)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_match",
            "--kb",
            str(KB_PATH),
            "--jd",
            str(JD_PATH),
            "--slug",
            "backend-engineer",
            "--candidate",
            "test-candidate",
            "--out-dir",
            str(tmp_path),
        ],
    )

    run_match.main()

    allowed = [
        KB_PATH.resolve(),
        JD_PATH.resolve(),
        tmp_path.resolve(),
    ]
    for path in reads:
        assert any(path == root or root in path.parents for root in allowed), (
            f"unexpected read: {path}"
        )
        assert "tailored" not in str(path)

    assert KB_PATH.resolve() in reads
    assert any("_requirements.json" in str(path) for path in reads)
    assert any("_assessments.json" in str(path) for path in reads)
