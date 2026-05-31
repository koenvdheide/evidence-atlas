from pathlib import Path

from atlas.adverse_effects import (
    SOURCE_REVIEW_DISALLOWED_PATTERNS,
    SOURCE_REVIEW_DISALLOWED_PHRASES,
)


ROOT = Path(__file__).resolve().parents[1]

REQUIRED_README_PHRASES = [
    "does not provide medical advice",
    "dosing guidance",
    "synthesis instructions",
    "procurement advice",
    "compound optimization guidance",
    "self-experimentation guidance",
    "therapeutic recommendations",
    "evidence labels are triage aids for source review",
]

REQUIRED_METHODOLOGY_ADVERSE_EFFECT_PHRASES = [
    "adverse-effect evidence is source triage",
    "fatal-outcome records are source reports or associations",
    "DailyMed is a source-attribution value for curated adverse-effect rows",
    (
        "FAERS analytics, frequency buckets, source severity classifications, "
        "and MedDRA mapping are deferred; absence is a scope boundary, not "
        "evidence that an effect is absent."
    ),
]

IGNORED_DIRS = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "dist",
    "node_modules",
}

IGNORED_MARKDOWN_FILES: set[str] = set()


def public_markdown_files() -> list[Path]:
    markdown_files: list[Path] = []
    for path in ROOT.rglob("*.md"):
        relative = path.relative_to(ROOT)
        parts = set(relative.parts)
        if parts & IGNORED_DIRS:
            continue
        if path.name in IGNORED_MARKDOWN_FILES:
            continue
        if relative.parts[:2] == ("docs", "superpowers"):
            continue
        if path.name.endswith("-lock.md") or path.name == "package-lock.md":
            continue
        markdown_files.append(path)
    return sorted(markdown_files)


def test_readme_states_safety_boundary() -> None:
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8").casefold()

    missing = [phrase for phrase in REQUIRED_README_PHRASES if phrase not in text]

    assert not missing


def test_public_markdown_does_not_include_disallowed_guidance() -> None:
    hits: list[str] = []
    for path in public_markdown_files():
        text = path.read_text(encoding="utf-8").casefold()
        for phrase, pattern in zip(
            SOURCE_REVIEW_DISALLOWED_PHRASES,
            SOURCE_REVIEW_DISALLOWED_PATTERNS,
            strict=True,
        ):
            if pattern.search(text):
                hits.append(f"{path.relative_to(ROOT)} contains {phrase!r}")

    assert not hits


def test_methodology_documents_controlled_adverse_effect_values() -> None:
    methodology = ROOT / "docs" / "methodology.md"
    lines = methodology.read_text(encoding="utf-8").splitlines()
    source_db_line = next(line for line in lines if line.startswith("`source_db` values"))
    claim_type_line = next(line for line in lines if line.startswith("`claim_type` values"))

    assert "`dailymed`" in source_db_line
    assert "`adverse_effect`" in claim_type_line


def test_methodology_documents_adverse_effect_boundaries() -> None:
    methodology = ROOT / "docs" / "methodology.md"
    text = methodology.read_text(encoding="utf-8").casefold()

    missing = [
        phrase
        for phrase in REQUIRED_METHODOLOGY_ADVERSE_EFFECT_PHRASES
        if phrase.casefold() not in text
    ]

    assert not missing
