import pytest

from ids import (
    achievement_id,
    experience_id,
    extract_year,
    project_id,
    requirement_id,
    responsibility_id,
    skill_id,
    slugify,
    theme_id,
    unique_id,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("POS Malaysia", "pos-malaysia"),
        ("PT Pura Nusapersada", "pt-pura-nusapersada"),
        ("Careem  Networks", "careem-networks"),
        ("  ReturnKey  ", "returnkey"),
        ("C++ / C#", "c-c"),
        ("Rizaldi Habibie", "rizaldi-habibie"),
        ("Hijra", "hijra"),
    ],
)
def test_slugify(text, expected):
    assert slugify(text) == expected


@pytest.mark.parametrize(
    ("date_text", "expected"),
    [
        ("Nov 2024", "2024"),
        ("September 2022", "2022"),
        ("2010 - 2015", "2010"),
        ("Present", "unknown"),
        (None, "unknown"),
        ("", "unknown"),
    ],
)
def test_extract_year(date_text, expected):
    assert extract_year(date_text) == expected


def test_experience_id_uses_company_and_start_year():
    assert experience_id("POS Malaysia", "Nov 2024") == "pos-malaysia-2024"


def test_experience_id_without_year_is_marked_unknown():
    assert experience_id("Careem", "Present") == "careem-unknown"


def test_unique_id_returns_base_when_free():
    assert unique_id("hijra-2022", set()) == "hijra-2022"


def test_unique_id_appends_suffix_on_collision():
    taken = {"hijra-2022", "hijra-2022-2"}

    assert unique_id("hijra-2022", taken) == "hijra-2022-3"


def test_experience_id_handles_collisions():
    taken = {"hijra-2022"}

    assert experience_id("Hijra", "September 2022", taken) == "hijra-2022-2"


def test_responsibility_id_is_zero_padded():
    assert responsibility_id("pos-malaysia-2024", 1) == "pos-malaysia-2024-r01"
    assert responsibility_id("pos-malaysia-2024", 12) == "pos-malaysia-2024-r12"


def test_achievement_id_uses_experience_prefix():
    assert achievement_id("pos-malaysia-2024", 3) == "pos-malaysia-2024-a03"


def test_skill_and_theme_ids_are_prefixed_slugs():
    assert skill_id("System Integration") == "skill-system-integration"
    assert theme_id("Enterprise Integration") == "theme-enterprise-integration"


def test_project_id_is_prefixed_slug():
    assert project_id("Building Materials Online Store") == (
        "project-building-materials-online-store"
    )


def test_requirement_id_is_prefixed_slug():
    assert requirement_id("Experience with Go and Kubernetes.") == (
        "req-experience-with-go-and-kubernetes"
    )


def test_requirement_id_handles_collisions():
    taken = {"req-experience-with-go"}

    assert requirement_id("Experience with Go", taken) == (
        "req-experience-with-go-2"
    )


def test_requirement_id_rejects_unsluggable_text():
    with pytest.raises(ValueError, match="requirement text"):
        requirement_id("...")
