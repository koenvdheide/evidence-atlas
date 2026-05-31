import shutil
from pathlib import Path
from typing import Any

import yaml

from atlas.adverse_effect_coverage import render_adverse_effect_coverage_report


def _copy_curation(tmp_path: Path) -> Path:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    return curation_dir


def _write_yaml_list(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(yaml.safe_dump(rows, sort_keys=False), encoding="utf-8")


def _read_yaml_list(path: Path) -> list[dict[str, Any]]:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    assert isinstance(loaded, list)
    return loaded


def _append_target_only_claim(curation_dir: Path) -> None:
    claims_path = curation_dir / "plasticity_claims.yaml"
    claims = _read_yaml_list(claims_path)
    claims.append(
        {
            "id": "htr2a-target-only-plasticity",
            "claim_type": "mechanism",
            "evidence_source": "peer_reviewed_primary",
            "study_type": "in_vitro",
            "support_direction": "supports",
            "claim_text": "A target-only record should not add a denominator compound.",
            "source_db": "pubmed",
            "license_or_terms": "pubmed_nlm_terms",
            "subject_id": "htr2a",
            "subject_types": ["target"],
            "target_id": "htr2a",
            "pmid": "29514282",
            "claim_qualifiers_json": {"assay_context": "target-only control"},
        }
    )
    _write_yaml_list(claims_path, claims)


def _write_adverse_effect_rows(curation_dir: Path) -> None:
    # Remove pimavanserin from plasticity_claims so it becomes an out-of-denominator compound.
    claims = _read_yaml_list(curation_dir / "plasticity_claims.yaml")
    claims = [c for c in claims if c.get("compound_id") != "pimavanserin"]
    _write_yaml_list(curation_dir / "plasticity_claims.yaml", claims)

    _write_yaml_list(
        curation_dir / "adverse_effects.yaml",
        [
            {
                "id": "ae-trazodone-cv",
                "compound_id": "trazodone",
                "effect_term": "blood pressure monitoring",
                "body_system": "cardiovascular",
                "timeframe": "acute",
                "evidence_tier": "label_human",
                "causality_language": "warned",
                "source_db": "dailymed",
                "safety_flag_id": "hERG_QT_or_cardiovascular",
                "source_record_id": "trazodone-label-2026",
                "source_url": (
                    "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm"
                    "?setid=trazodone-label-2026"
                ),
                "cardiovascular_category": "blood_pressure_heart_rate",
            },
            {
                "id": "ae-vortioxetine-other",
                "compound_id": "vortioxetine",
                "effect_term": "nausea",
                "body_system": "other",
                "timeframe": "unknown",
                "evidence_tier": "literature_human",
                "causality_language": "reported",
                "source_db": "pubmed",
                "pmid": "29514282",
            },
            {
                "id": "ae-pimavanserin-trial",
                "compound_id": "pimavanserin",
                "effect_term": "anxiety",
                "body_system": "neuropsychiatric",
                "timeframe": "acute",
                "evidence_tier": "trial_human",
                "causality_language": "reported",
                "source_db": "clinicaltrials",
                "source_record_id": "NCT00000001",
                "source_url": "https://clinicaltrials.gov/study/NCT00000001",
            },
        ],
    )


def test_coverage_report_summarizes_denominator_and_buckets(tmp_path: Path) -> None:
    curation_dir = _copy_curation(tmp_path)
    _append_target_only_claim(curation_dir)
    _write_adverse_effect_rows(curation_dir)

    report = render_adverse_effect_coverage_report(
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:00:00Z",
    )

    assert report.startswith("# Adverse-Effect Coverage Report\n\n")
    assert "Generated at: 2026-05-24T12:00:00Z\n" in report
    assert f"Curation directory: {curation_dir}\n" in report
    assert "Denominator: compounds with curated plasticity claims\n" in report
    assert "- Compounds with plasticity claims: 4\n" in report
    assert "- Compounds with adverse-effect records: 2\n" in report
    assert "- Compounds missing adverse-effect records: 2\n" in report
    assert "- Compounds with DailyMed or ClinicalTrials source coverage: 1\n" in report
    assert "- Compounds with cardiovascular body-system coverage: 1\n" in report
    assert "- Compounds with only weakly classified coverage: 1\n" in report
    assert "- Out-of-denominator adverse-effect compounds: 1\n" in report
    assert (
        "### Has DailyMed Or ClinicalTrials Source\n\n"
        "- trazodone: source_dbs=dailymed; adverse_effect_rows=ae-trazodone-cv\n"
    ) in report
    assert (
        "### Cardiovascular Body-System Coverage Present\n\n"
        "- trazodone: cardiovascular_categories=blood_pressure_heart_rate; "
        "safety_flag_ids=hERG_QT_or_cardiovascular; adverse_effect_rows=ae-trazodone-cv\n"
    ) in report
    assert (
        "### Unknown Timeframe Or Other Body System Only\n\n"
        "- vortioxetine: body_systems=other; timeframes=unknown; "
        "adverse_effect_rows=ae-vortioxetine-other\n"
    ) in report
    assert (
        "## Out-of-Denominator Adverse-Effect Rows\n\n"
        "- pimavanserin: adverse_effect_rows=ae-pimavanserin-trial; source_dbs=clinicaltrials\n"
    ) in report
    assert "- fluoxetine\n" in report
    assert "- mirtazapine\n" in report
    assert "htr2a-target-only-plasticity" not in report


def test_coverage_report_renders_per_compound_details_without_effect_terms(
    tmp_path: Path,
) -> None:
    curation_dir = _copy_curation(tmp_path)
    _write_adverse_effect_rows(curation_dir)

    report = render_adverse_effect_coverage_report(
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:00:00Z",
    )

    assert (
        "### trazodone\n\n"
        "- Plasticity claim IDs: trazodone-ampar-plasticity\n"
        "- Adverse-effect row IDs: ae-trazodone-cv\n"
        "- Source DBs: dailymed\n"
        "- Body systems: cardiovascular\n"
        "- Timeframes: acute\n"
        "- Evidence tiers: label_human\n"
        "- Cardiovascular categories: blood_pressure_heart_rate\n"
        "- Safety flag IDs: hERG_QT_or_cardiovascular\n"
    ) in report
    assert (
        "### fluoxetine\n\n"
        "- Plasticity claim IDs: fluoxetine-cortical-plasticity\n"
        "- Adverse-effect row IDs: none\n"
        "- Source DBs: none\n"
        "- Body systems: none\n"
        "- Timeframes: none\n"
        "- Evidence tiers: none\n"
        "- Cardiovascular categories: none\n"
        "- Safety flag IDs: none\n"
    ) in report
    assert "blood pressure monitoring" not in report
    assert "source language" not in report


def test_coverage_report_renders_empty_sections_and_empty_denominator(
    tmp_path: Path,
) -> None:
    curation_dir = _copy_curation(tmp_path)
    _write_yaml_list(curation_dir / "plasticity_claims.yaml", [])
    _write_yaml_list(curation_dir / "adverse_effects.yaml", [])

    report = render_adverse_effect_coverage_report(
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:00:00Z",
    )

    assert "- Compounds with plasticity claims: 0\n" in report
    assert "No direct compound-linked plasticity claims were found.\n" in report
    assert "## Missing Adverse-Effect Records\n\n- none\n" in report
    assert "### Has DailyMed Or ClinicalTrials Source\n\n- none\n" in report
    assert "## Out-of-Denominator Adverse-Effect Rows\n\n- none\n" in report


def test_coverage_report_ignores_candidate_run_files(tmp_path: Path) -> None:
    curation_dir = _copy_curation(tmp_path)
    _write_adverse_effect_rows(curation_dir)
    candidate_file = (
        tmp_path
        / "data"
        / "candidates"
        / "adverse-effects"
        / "2026-05-24T120000Z"
        / "dailymed_label.candidates.yaml"
    )
    candidate_file.parent.mkdir(parents=True)
    candidate_file.write_text("this: is: invalid: yaml:", encoding="utf-8")

    report = render_adverse_effect_coverage_report(
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:00:00Z",
    )

    assert "# Adverse-Effect Coverage Report\n" in report
    assert "dailymed_label.candidates.yaml" not in report
