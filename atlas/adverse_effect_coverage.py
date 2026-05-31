from collections.abc import Iterable
from pathlib import Path

from atlas.adverse_effects import AdverseEffectBodySystem, AdverseEffectTimeframe
from atlas.constants import SourceDb
from atlas.curation import load_curation
from atlas.schemas import AdverseEffectCuration, PlasticityClaimCuration


DAILYMED_OR_CLINICALTRIALS: set[SourceDb] = {SourceDb.dailymed, SourceDb.clinicaltrials}


def render_adverse_effect_coverage_report(
    *,
    curation_dir: Path,
    generated_at: str,
) -> str:
    curation = load_curation(curation_dir)
    denominator = _denominator_compound_ids(curation.plasticity_claims)
    claim_ids_by_compound = _claim_ids_by_compound(curation.plasticity_claims, denominator)
    adverse_by_compound = _group_adverse_effects(curation.adverse_effects)
    denominator_rows = {
        compound_id: adverse_by_compound.get(compound_id, []) for compound_id in denominator
    }
    out_of_denominator_rows = {
        compound_id: rows
        for compound_id, rows in adverse_by_compound.items()
        if compound_id not in denominator
    }

    covered = [compound_id for compound_id, rows in denominator_rows.items() if rows]
    missing = [compound_id for compound_id, rows in denominator_rows.items() if not rows]
    source_covered = [
        compound_id
        for compound_id, rows in denominator_rows.items()
        if _daily_or_clinicaltrials_rows(rows)
    ]
    cardiovascular_covered = [
        compound_id
        for compound_id, rows in denominator_rows.items()
        if _cardiovascular_rows(rows)
    ]
    weakly_classified = [
        compound_id
        for compound_id, rows in denominator_rows.items()
        if rows and all(_row_is_weakly_classified(row) for row in rows)
    ]

    lines = [
        "# Adverse-Effect Coverage Report",
        "",
        f"Generated at: {generated_at}",
        f"Curation directory: {curation_dir}",
        "Denominator: compounds with curated plasticity claims",
        "",
        "## Summary",
        "",
        f"- Compounds with plasticity claims: {len(denominator)}",
        f"- Compounds with adverse-effect records: {len(covered)}",
        f"- Compounds missing adverse-effect records: {len(missing)}",
        f"- Compounds with DailyMed or ClinicalTrials source coverage: {len(source_covered)}",
        f"- Compounds with cardiovascular body-system coverage: {len(cardiovascular_covered)}",
        f"- Compounds with only weakly classified coverage: {len(weakly_classified)}",
        f"- Out-of-denominator adverse-effect compounds: {len(out_of_denominator_rows)}",
        "",
    ]
    if not denominator:
        lines.extend(["No direct compound-linked plasticity claims were found.", ""])

    lines.extend(_render_missing_section(missing))
    lines.extend(_render_coverage_buckets(denominator_rows))
    lines.extend(_render_out_of_denominator_section(out_of_denominator_rows))
    lines.extend(_render_per_compound_details(denominator_rows, claim_ids_by_compound))
    lines.extend(
        [
            "## Interpretation Guardrails",
            "",
            (
                "This report describes curation coverage and provenance only. It does not "
                "describe incidence, severity, comparative safety, clinical risk, or "
                "medical advice."
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _denominator_compound_ids(claims: list[PlasticityClaimCuration]) -> list[str]:
    return sorted({claim.compound_id for claim in claims if claim.compound_id is not None})


def _claim_ids_by_compound(
    claims: list[PlasticityClaimCuration],
    denominator: list[str],
) -> dict[str, list[str]]:
    claim_ids: dict[str, list[str]] = {compound_id: [] for compound_id in denominator}
    for claim in claims:
        compound_id = claim.compound_id
        if compound_id is not None and compound_id in claim_ids:
            claim_ids[compound_id].append(claim.id)
    return {compound_id: sorted(ids) for compound_id, ids in claim_ids.items()}


def _group_adverse_effects(
    rows: list[AdverseEffectCuration],
) -> dict[str, list[AdverseEffectCuration]]:
    grouped: dict[str, list[AdverseEffectCuration]] = {}
    for row in rows:
        grouped.setdefault(row.compound_id, []).append(row)
    return {
        compound_id: sorted(items, key=lambda row: row.id)
        for compound_id, items in sorted(grouped.items())
    }


def _render_missing_section(missing: list[str]) -> list[str]:
    return [
        "## Missing Adverse-Effect Records",
        "",
        *_render_simple_items(missing),
        "",
    ]


def _render_coverage_buckets(
    denominator_rows: dict[str, list[AdverseEffectCuration]],
) -> list[str]:
    source_lines = []
    cardiovascular_lines = []
    weak_lines = []
    for compound_id, rows in denominator_rows.items():
        source_rows = _daily_or_clinicaltrials_rows(rows)
        if source_rows:
            source_lines.append(
                f"- {compound_id}: "
                f"source_dbs={_csv(row.source_db.value for row in source_rows)}; "
                f"adverse_effect_rows={_csv(row.id for row in source_rows)}"
            )
        cardiovascular_rows = _cardiovascular_rows(rows)
        if cardiovascular_rows:
            cardiovascular_lines.append(
                f"- {compound_id}: "
                "cardiovascular_categories="
                f"{_csv(_cardiovascular_categories(cardiovascular_rows))}; "
                f"safety_flag_ids={_csv(row.safety_flag_id for row in cardiovascular_rows)}; "
                f"adverse_effect_rows={_csv(row.id for row in cardiovascular_rows)}"
            )
        if rows and all(_row_is_weakly_classified(row) for row in rows):
            weak_lines.append(
                f"- {compound_id}: body_systems={_csv(row.body_system.value for row in rows)}; "
                f"timeframes={_csv(row.timeframe.value for row in rows)}; "
                f"adverse_effect_rows={_csv(row.id for row in rows)}"
            )
    return [
        "## Coverage Buckets",
        "",
        "### Has DailyMed Or ClinicalTrials Source",
        "",
        *_render_lines_or_none(source_lines),
        "",
        "### Cardiovascular Body-System Coverage Present",
        "",
        *_render_lines_or_none(cardiovascular_lines),
        "",
        "### Unknown Timeframe Or Other Body System Only",
        "",
        *_render_lines_or_none(weak_lines),
        "",
    ]


def _render_out_of_denominator_section(
    out_of_denominator_rows: dict[str, list[AdverseEffectCuration]],
) -> list[str]:
    lines = [
        f"- {compound_id}: adverse_effect_rows={_csv(row.id for row in rows)}; "
        f"source_dbs={_csv(row.source_db.value for row in rows)}"
        for compound_id, rows in sorted(out_of_denominator_rows.items())
    ]
    return [
        "## Out-of-Denominator Adverse-Effect Rows",
        "",
        *_render_lines_or_none(lines),
        "",
    ]


def _render_per_compound_details(
    denominator_rows: dict[str, list[AdverseEffectCuration]],
    claim_ids_by_compound: dict[str, list[str]],
) -> list[str]:
    lines = ["## Per-Compound Details", ""]
    for compound_id, rows in denominator_rows.items():
        lines.extend(
            [
                f"### {compound_id}",
                "",
                f"- Plasticity claim IDs: {_csv(claim_ids_by_compound[compound_id])}",
                f"- Adverse-effect row IDs: {_csv(row.id for row in rows)}",
                f"- Source DBs: {_csv(row.source_db.value for row in rows)}",
                f"- Body systems: {_csv(row.body_system.value for row in rows)}",
                f"- Timeframes: {_csv(row.timeframe.value for row in rows)}",
                f"- Evidence tiers: {_csv(row.evidence_tier.value for row in rows)}",
                f"- Cardiovascular categories: {_csv(_cardiovascular_categories(rows))}",
                f"- Safety flag IDs: {_csv(row.safety_flag_id for row in rows)}",
                "",
            ]
        )
    return lines


def _daily_or_clinicaltrials_rows(
    rows: list[AdverseEffectCuration],
) -> list[AdverseEffectCuration]:
    return [row for row in rows if row.source_db in DAILYMED_OR_CLINICALTRIALS]


def _cardiovascular_rows(
    rows: list[AdverseEffectCuration],
) -> list[AdverseEffectCuration]:
    return [row for row in rows if row.body_system == AdverseEffectBodySystem.cardiovascular]


def _cardiovascular_categories(rows: list[AdverseEffectCuration]) -> list[str]:
    return [
        row.cardiovascular_category.value
        for row in rows
        if row.cardiovascular_category is not None
    ]


def _row_is_weakly_classified(row: AdverseEffectCuration) -> bool:
    return (
        row.body_system == AdverseEffectBodySystem.other
        or row.timeframe == AdverseEffectTimeframe.unknown
    )


def _render_simple_items(items: list[str]) -> list[str]:
    return [f"- {item}" for item in items] or ["- none"]


def _render_lines_or_none(lines: list[str]) -> list[str]:
    return lines or ["- none"]


def _csv(values: Iterable[str | None]) -> str:
    rendered = sorted({value for value in values if value is not None})
    return ", ".join(rendered) if rendered else "none"
