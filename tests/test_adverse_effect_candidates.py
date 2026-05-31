import json
import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

from atlas import config
from atlas.adverse_effect_candidates.acquire import (
    acquire_candidates_from_file,
    list_candidate_summaries,
)
from atlas.adverse_effect_candidates.boundaries import (
    candidate_needs_review_reasons,
    validate_promoted_candidate_text,
)
from atlas.adverse_effect_candidates.io import (
    candidate_run_dir,
    read_candidate_run,
    write_candidate_run,
)
from atlas.adverse_effect_candidates.matching import resolve_compound_match
from atlas.adverse_effect_candidates.models import (
    AdverseEffectCandidate,
    CandidateManifest,
    CandidateProposal,
    CandidateReview,
    CandidateReviewEdit,
    CandidateStatus,
    ClinicalTrialsCandidateFields,
    CompoundMatch,
    DailyMedCandidateFields,
    ReviewDecision,
    candidate_id,
)
from atlas.adverse_effect_candidates import promote as promote_module
from atlas.adverse_effect_candidates.promote import (
    promote_candidate_run,
    validate_candidate_promotions,
)
from atlas.adverse_effect_candidates.sources.clinicaltrials import parse_ctgov_candidates
from atlas.adverse_effect_candidates.sources.dailymed import parse_dailymed_candidates
from atlas.constants import SourceDb
from atlas.curation import load_curation
from atlas.ingest.base import ingest_fixtures
from atlas.load import load_snapshot
from atlas.models import Base, EvidenceItem, EvidenceSubject, SafetyState as SafetyStateRow
from atlas.repository import AtlasRepository


def test_candidate_models_serialize_strings_and_nested_fields() -> None:
    candidate = AdverseEffectCandidate(
        id="candidate-1",
        dedupe_key=(
            "dailymed_label|trazodone|set-1|2026-01-01|Warnings and Precautions|"
            "blood pressure monitoring"
        ),
        compound_id="trazodone",
        compound_match=CompoundMatch(
            matched_input_name="Trazodone",
            matched_alias="Trazodone",
            match_type="exact_alias",
            match_confidence_label="exact",
        ),
        source_kind="dailymed_label",
        source_db="dailymed",
        source_record_id="set-1",
        source_url="https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=set-1",
        retrieved_at="2026-05-23T120000Z",
        source_license_or_terms="dailymed_nlm_terms",
        candidate_status="proposed",
        raw_effect_term="blood pressure monitoring",
        source_excerpt_or_field_path="sections[0].effects[0]",
        proposed=CandidateProposal(
            effect_term="blood pressure monitoring",
            body_system="cardiovascular",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language="monitored",
            cardiovascular_category="blood_pressure_heart_rate",
            safety_flag_id="hERG_QT_or_cardiovascular",
        ),
        proposal_reasons=["dailymed.section.monitoring_language:sections[0]"],
        review=CandidateReview(),
        dailymed=DailyMedCandidateFields(
            set_id="set-1",
            effective_date_or_version="2026-01-01",
            label_section="Warnings and Precautions",
            field_path="sections[0].effects[0]",
            section_rule="monitoring_language",
        ),
    )

    dumped = candidate.to_json_dict()

    assert dumped["source_kind"] == "dailymed_label"
    assert dumped["source_db"] == "dailymed"
    assert dumped["candidate_status"] == "proposed"
    assert dumped["review"]["decision"] == "pending"
    assert dumped["proposed"]["safety_flag_id"] == "hERG_QT_or_cardiovascular"
    assert dumped["dailymed"]["label_section"] == "Warnings and Precautions"


def test_candidate_manifest_requires_counts_and_source_metadata() -> None:
    manifest = CandidateManifest(
        run_id="2026-05-23T120000Z",
        source_kind="dailymed_label",
        source_db="dailymed",
        retrieved_at="2026-05-23T120000Z",
        parser_version="0.1.0",
        source_license_or_terms="dailymed_nlm_terms",
        input_references=["tests/fixtures/dailymed/trazodone-label.json"],
        record_counts={"input_records": 1},
        candidate_counts={"total": 1},
        skipped_counts={"unmatched_compound": 0},
    )

    dumped = manifest.to_json_dict()

    assert dumped["source_kind"] == "dailymed_label"
    assert dumped["candidate_counts"] == {"total": 1}

    invalid = manifest.to_json_dict()
    invalid.pop("record_counts")
    with pytest.raises(ValidationError, match="record_counts"):
        CandidateManifest.model_validate(invalid)


def test_candidate_models_reject_source_kind_source_db_mismatch() -> None:
    candidate = AdverseEffectCandidate(
        id="dailymed_label-abc123abc123",
        dedupe_key=(
            "dailymed_label|trazodone|set-1|2026-01-01|Warnings and Precautions|"
            "blood pressure monitoring"
        ),
        compound_id="trazodone",
        compound_match=CompoundMatch(
            matched_input_name="Trazodone",
            matched_alias="Trazodone",
            match_type="exact_alias",
            match_confidence_label="exact",
        ),
        source_kind="dailymed_label",
        source_db="dailymed",
        source_record_id="set-1",
        source_url="https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=set-1",
        retrieved_at="2026-05-23T120000Z",
        source_license_or_terms="dailymed_nlm_terms",
        candidate_status="proposed",
        raw_effect_term="blood pressure monitoring",
        source_excerpt_or_field_path="sections[0].effects[0]",
        proposed=CandidateProposal(
            effect_term="blood pressure monitoring",
            body_system="cardiovascular",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language="monitored",
        ),
        dailymed=DailyMedCandidateFields(
            set_id="set-1",
            effective_date_or_version="2026-01-01",
            label_section="Warnings and Precautions",
            field_path="sections[0].effects[0]",
            section_rule="monitoring_language",
        ),
    )
    manifest = CandidateManifest(
        run_id="2026-05-23T120000Z",
        source_kind="ctgov_results",
        source_db="clinicaltrials",
        retrieved_at="2026-05-23T120000Z",
        source_license_or_terms="clinicaltrials_public_domain",
        input_references=["clinicaltrials.json"],
        record_counts={"input_records": 1},
        candidate_counts={"total": 1},
        skipped_counts={"unmatched_compound": 0},
    )

    invalid_candidate = candidate.to_json_dict()
    invalid_candidate["source_db"] = "pubmed"
    with pytest.raises(ValidationError, match="source_db=dailymed"):
        AdverseEffectCandidate.model_validate(invalid_candidate)

    invalid_manifest = manifest.to_json_dict()
    invalid_manifest["source_db"] = "pubmed"
    with pytest.raises(ValidationError, match="source_db=clinicaltrials"):
        CandidateManifest.model_validate(invalid_manifest)


def test_candidate_id_is_deterministic_sha1_prefix() -> None:
    key = (
        "dailymed_label|trazodone|set-1|2026-01-01|Warnings and Precautions|"
        "blood pressure monitoring"
    )

    assert candidate_id("dailymed_label", key) == candidate_id("dailymed_label", key)
    assert candidate_id("dailymed_label", key).startswith("dailymed_label-")
    assert len(candidate_id("dailymed_label", key)) == len("dailymed_label-") + 12


def test_candidate_run_io_writes_manifest_and_candidates(tmp_path: Path) -> None:
    manifest = CandidateManifest(
        run_id="2026-05-23T120000Z",
        source_kind="dailymed_label",
        source_db="dailymed",
        retrieved_at="2026-05-23T120000Z",
        source_license_or_terms="dailymed_nlm_terms",
        input_references=["tests/fixtures/dailymed/trazodone-label.json"],
        record_counts={"input_records": 1},
        candidate_counts={"total": 1},
        skipped_counts={"unmatched_compound": 0},
    )
    candidate = AdverseEffectCandidate(
        id="dailymed_label-abc123abc123",
        dedupe_key=(
            "dailymed_label|trazodone|set-1|2026-01-01|Warnings and Precautions|"
            "blood pressure monitoring"
        ),
        compound_id="trazodone",
        compound_match=CompoundMatch(
            matched_input_name="Trazodone",
            matched_alias="Trazodone",
            match_type="exact_alias",
            match_confidence_label="exact",
        ),
        source_kind="dailymed_label",
        source_db="dailymed",
        source_record_id="set-1",
        source_url="https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=set-1",
        retrieved_at="2026-05-23T120000Z",
        source_license_or_terms="dailymed_nlm_terms",
        candidate_status="proposed",
        raw_effect_term="blood pressure monitoring",
        source_excerpt_or_field_path="sections[0].effects[0]",
        proposed=CandidateProposal(
            effect_term="blood pressure monitoring",
            body_system="cardiovascular",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language="monitored",
            cardiovascular_category="blood_pressure_heart_rate",
            safety_flag_id="hERG_QT_or_cardiovascular",
        ),
        dailymed=DailyMedCandidateFields(
            set_id="set-1",
            effective_date_or_version="2026-01-01",
            label_section="Warnings and Precautions",
            field_path="sections[0].effects[0]",
            section_rule="monitoring_language",
        ),
    )

    write_candidate_run(tmp_path, manifest, [candidate])
    loaded_manifest, loaded_candidates = read_candidate_run(tmp_path, "2026-05-23T120000Z")

    run_dir = candidate_run_dir(tmp_path, "2026-05-23T120000Z")
    assert (run_dir / "manifest.yaml").exists()
    assert (run_dir / "dailymed_label.candidates.yaml").exists()
    assert loaded_manifest.run_id == "2026-05-23T120000Z"
    assert [item.id for item in loaded_candidates] == ["dailymed_label-abc123abc123"]


def test_zero_candidate_run_writes_manifest_without_candidate_file(tmp_path: Path) -> None:
    manifest = CandidateManifest(
        run_id="2026-05-23T120000Z",
        source_kind="ctgov_results",
        source_db="clinicaltrials",
        retrieved_at="2026-05-23T120000Z",
        source_license_or_terms="clinicaltrials_public_domain",
        input_references=["empty-results.json"],
        record_counts={"input_records": 1},
        candidate_counts={"total": 0},
        skipped_counts={"no_adverse_events": 1},
    )

    write_candidate_run(tmp_path, manifest, [])
    loaded_manifest, loaded_candidates = read_candidate_run(tmp_path, "2026-05-23T120000Z")

    run_dir = candidate_run_dir(tmp_path, "2026-05-23T120000Z")
    assert (run_dir / "manifest.yaml").exists()
    assert not (run_dir / "ctgov_results.candidates.yaml").exists()
    assert loaded_manifest.candidate_counts == {"total": 0}
    assert loaded_candidates == []


def test_resolve_compound_match_accepts_exact_id_and_alias() -> None:
    bundle = load_curation(Path("curation"))

    id_match = resolve_compound_match(bundle, "trazodone")
    alias_match = resolve_compound_match(bundle, "Remeron")

    assert id_match.compound_id == "trazodone"
    assert id_match.match.match_type == "exact_id"
    assert alias_match.compound_id == "mirtazapine"
    assert alias_match.match.match_type == "exact_alias"


def test_resolve_compound_match_marks_fuzzy_inputs_unresolved() -> None:
    bundle = load_curation(Path("curation"))

    match = resolve_compound_match(bundle, "compound-x hydrochloride")

    assert match.compound_id is None
    assert match.match.match_type == "fuzzy_review_required"
    assert match.match.match_confidence_label == "review_required"


@pytest.mark.parametrize(
    ("raw_text", "expected_reason"),
    [
        ("adverse event rate was compared with placebo", "raw_source.incidence_or_rate"),
        ("adverse event rate was compared with placebo", "raw_source.comparative_safety"),
        ("source described a severe risk signal", "raw_source.severity"),
        ("source ranked the safety score", "raw_source.ranking_or_score"),
        ("source claimed no adverse effects", "raw_source.absence_of_harm"),
        ("source described the event as safe", "raw_source.absence_of_harm"),
        ("source listed a procurement source", "raw_source.sourcing_or_regimen"),
        ("source said administer 10 mg daily", "raw_source.sourcing_or_regimen"),
    ],
)
def test_candidate_boundary_detection_marks_raw_source_review_reasons(
    raw_text: str,
    expected_reason: str,
) -> None:
    reasons = candidate_needs_review_reasons(raw_text)

    assert expected_reason in reasons


@pytest.mark.parametrize(
    ("field", "value", "expected_message"),
    [
        ("review_notes", "Incidence was low.", "incidence or rate"),
        ("curation_notes", "Compared with placebo.", "comparative safety"),
        ("curation_notes", "Severe risk was inferred.", "severity inference"),
        ("curation_notes", "Ranked above another option.", "ranking or scoring"),
        ("curation_notes", "No adverse effects were observed.", "disallowed adverse-effect text"),
        ("curation_notes", "3 of 20 participants were affected.", "count or reporting window"),
        ("curation_notes", "safe", "absence of harm"),
        ("effect_term", "where to buy details", "disallowed adverse-effect text"),
        ("curation_notes", "Administer 10 mg daily.", "actionable regimen"),
    ],
)
def test_promoted_candidate_text_rejects_boundary_language(
    field: str,
    value: str,
    expected_message: str,
) -> None:
    validate_promoted_candidate_text(
        effect_term="blood pressure monitoring",
        review_notes=None,
        curation_notes=None,
    )
    kwargs = {
        "effect_term": "headache",
        "review_notes": None,
        "curation_notes": None,
    }
    kwargs[field] = value
    with pytest.raises(ValueError, match=expected_message):
        validate_promoted_candidate_text(
            effect_term=kwargs["effect_term"],
            review_notes=kwargs["review_notes"],
            curation_notes=kwargs["curation_notes"],
        )


def test_parse_dailymed_candidates_maps_label_fields() -> None:
    payload = yaml.safe_load(Path("tests/fixtures/dailymed/trazodone-label.json").read_text())
    bundle = load_curation(Path("curation"))

    candidates = parse_dailymed_candidates(
        payload,
        curation=bundle,
        retrieved_at="2026-05-23T120000Z",
    )

    assert [candidate.proposed.effect_term for candidate in candidates] == [
        "labile blood pressure",
    ]
    assert candidates[0].source_kind == "dailymed_label"
    assert candidates[0].source_db == SourceDb.dailymed
    assert candidates[0].proposed.cardiovascular_category == "blood_pressure_heart_rate"
    assert candidates[0].dailymed is not None
    assert candidates[0].dailymed.section_rule == "warnings_and_precautions"
    assert candidates[0].source_excerpt_or_field_path == "warningsAndPrecautions.serotoninSyndrome"
    assert candidates[0].dailymed.field_path == "warningsAndPrecautions.serotoninSyndrome"
    assert (
        candidates[0].proposal_reasons[0]
        == "dailymed.section.warnings_and_precautions:warningsAndPrecautions.serotoninSyndrome"
    )


@pytest.mark.parametrize(
    ("section_rule", "expected_causality"),
    [
        ("boxed_warning", "warned"),
        ("warnings_and_precautions", "warned"),
        ("adverse_reactions", "reported"),
        ("postmarketing", "reported"),
        ("monitoring_language", "monitored"),
    ],
)
def test_parse_dailymed_candidates_maps_section_rule_to_causality(
    section_rule: str,
    expected_causality: str,
) -> None:
    payload = yaml.safe_load(Path("tests/fixtures/dailymed/trazodone-label.json").read_text())
    payload["sections"][0]["section_rule"] = section_rule
    bundle = load_curation(Path("curation"))

    candidates = parse_dailymed_candidates(
        payload,
        curation=bundle,
        retrieved_at="2026-05-23T120000Z",
    )

    assert candidates[0].proposed.causality_language == expected_causality


def test_parse_ctgov_results_candidates_keeps_counts_in_source_metadata() -> None:
    payload = yaml.safe_load(
        Path("tests/fixtures/clinicaltrials/trazodone-results.json").read_text()
    )
    bundle = load_curation(Path("curation"))

    candidates = parse_ctgov_candidates(
        payload,
        curation=bundle,
        retrieved_at="2026-05-23T120000Z",
    )

    assert [candidate.proposed.effect_term for candidate in candidates] == [
        "Nausea",
        "Dizziness",
    ]
    assert candidates[0].source_kind == "ctgov_results"
    assert candidates[0].source_db == SourceDb.clinicaltrials
    assert candidates[0].ctgov == ClinicalTrialsCandidateFields(
        nct_id="NCT00775203",
        arm_group="Trazodone Contramid OAD",
        event_term="Nausea",
        affected_count=42,
        at_risk_count=202,
        results_module_path="resultsSection.adverseEventsModule.otherEvents[4]",
        reporting_period=None,
    )
    assert "42 of 202" not in candidates[0].proposed.effect_term


def test_parse_ctgov_candidates_keeps_distinct_result_modules_for_same_event() -> None:
    payload = yaml.safe_load(
        Path("tests/fixtures/clinicaltrials/trazodone-results.json").read_text()
    )
    payload["adverse_events"].append(
        {
            "term": "Nausea",
            "organ_system": "Gastrointestinal disorders",
            "arm_group": "Trazodone Contramid OAD",
            "affected_count": 10,
            "at_risk_count": 202,
            "results_module_path": "resultsSection.adverseEventsModule.seriousEvents[0]",
            "reporting_period": None,
        }
    )
    bundle = load_curation(Path("curation"))

    candidates = parse_ctgov_candidates(
        payload,
        curation=bundle,
        retrieved_at="2026-05-23T120000Z",
    )
    nausea_candidates = [
        candidate
        for candidate in candidates
        if candidate.raw_effect_term == "Nausea"
    ]

    assert len(nausea_candidates) == 2
    assert {candidate.ctgov.results_module_path for candidate in nausea_candidates} == {
        "resultsSection.adverseEventsModule.otherEvents[4]",
        "resultsSection.adverseEventsModule.seriousEvents[0]",
    }
    assert len({candidate.dedupe_key for candidate in nausea_candidates}) == 2


def test_acquire_candidates_from_file_writes_dailymed_run(tmp_path: Path) -> None:
    manifest = acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path,
        curation_dir=Path("curation"),
        retrieved_at="2026-05-23T120000Z",
    )

    loaded_manifest, candidates = read_candidate_run(tmp_path, "2026-05-23T120000Z")

    assert manifest.candidate_counts == {"total": 1}
    assert manifest.source_license_or_terms == "dailymed_nlm_terms"
    assert manifest.retained_snapshot_files == []
    assert manifest.raw_source_files == []
    assert loaded_manifest.source_kind == "dailymed_label"
    assert [candidate.compound_id for candidate in candidates] == ["trazodone"]


def test_list_candidate_summaries_returns_review_status(tmp_path: Path) -> None:
    acquire_candidates_from_file(
        source="clinicaltrials",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/clinicaltrials/trazodone-results.json"),
        candidate_root=tmp_path,
        curation_dir=Path("curation"),
        retrieved_at="2026-05-23T120000Z",
    )

    loaded_manifest, _ = read_candidate_run(tmp_path, "2026-05-23T120000Z")
    summaries = list_candidate_summaries(tmp_path, "2026-05-23T120000Z")

    assert loaded_manifest.source_license_or_terms == "clinicaltrials_public_domain"
    assert loaded_manifest.retained_snapshot_files == []
    assert loaded_manifest.raw_source_files == []
    assert summaries[0]["review"] == "pending"
    assert summaries[0]["source_kind"] == "ctgov_results"
    assert {"id", "compound_id", "effect_term", "status"} <= set(summaries[0])


def test_acquire_candidates_preserves_prior_review_state_by_dedupe_key(
    tmp_path: Path,
) -> None:
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path,
        curation_dir=Path("curation"),
        retrieved_at="2026-05-23T120000Z",
    )
    manifest, candidates = read_candidate_run(tmp_path, "2026-05-23T120000Z")
    candidates[0].review.decision = ReviewDecision.reject
    candidates[0].review.reviewer = "Test Reviewer <reviewer@example.org>"
    candidates[0].review.reviewed_at = "2026-05-23T123000Z"
    candidates[0].review.notes = "Not a useful candidate."
    write_candidate_run(tmp_path, manifest, candidates)

    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T130000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path,
        curation_dir=Path("curation"),
        retrieved_at="2026-05-23T130000Z",
    )
    _, rerun_candidates = read_candidate_run(tmp_path, "2026-05-23T130000Z")

    carried = next(
        candidate
        for candidate in rerun_candidates
        if candidate.dedupe_key == candidates[0].dedupe_key
    )
    assert carried.review.decision == ReviewDecision.reject
    assert carried.review.notes == "Not a useful candidate."
    assert carried.candidate_status == "rejected"


def _accept_all_candidates(candidate_root: Path, run_id: str) -> None:
    manifest, candidates = read_candidate_run(candidate_root, run_id)
    for candidate in candidates:
        candidate.review.decision = ReviewDecision.accept
        candidate.review.reviewer = "Test Reviewer <reviewer@example.org>"
        candidate.review.reviewed_at = "2026-05-23T123000Z"
    write_candidate_run(candidate_root, manifest, candidates)


def test_validate_candidate_promotions_builds_adverse_effect_rows(tmp_path: Path) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    _accept_all_candidates(tmp_path / "candidates", "2026-05-23T120000Z")

    result = validate_candidate_promotions(
        candidate_root=tmp_path / "candidates",
        run_id="2026-05-23T120000Z",
        curation_dir=curation_dir,
    )

    assert len(result.rows) == 1
    assert all(row.id.startswith("dailymed_label-") for row in result.rows)
    assert result.rows[0].source_db == SourceDb.dailymed
    assert result.rows[0].source_record_id == "ed3039d8-3d27-4b71-a4b0-812943c9457f"
    assert result.warnings == []


def test_validate_candidate_promotions_allows_boxed_warning_dailymed_accept(
    tmp_path: Path,
) -> None:
    payload = yaml.safe_load(Path("tests/fixtures/dailymed/trazodone-label.json").read_text())
    payload["sections"][0]["section_rule"] = "boxed_warning"
    input_path = tmp_path / "boxed-warning-label.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=input_path,
        candidate_root=tmp_path,
        curation_dir=Path("curation"),
        retrieved_at="2026-05-23T120000Z",
    )
    _accept_all_candidates(tmp_path, "2026-05-23T120000Z")

    result = validate_candidate_promotions(
        candidate_root=tmp_path,
        run_id="2026-05-23T120000Z",
        curation_dir=Path("curation"),
    )

    boxed_warning = next(row for row in result.rows if row.effect_term == "labile blood pressure")
    assert boxed_warning.causality_language == "warned"


def test_validate_candidate_promotions_rejects_boxed_warning_reported_edit(
    tmp_path: Path,
) -> None:
    payload = yaml.safe_load(Path("tests/fixtures/dailymed/trazodone-label.json").read_text())
    payload["sections"][0]["section_rule"] = "boxed_warning"
    input_path = tmp_path / "boxed-warning-label.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=input_path,
        candidate_root=tmp_path,
        curation_dir=Path("curation"),
        retrieved_at="2026-05-23T120000Z",
    )
    manifest, candidates = read_candidate_run(tmp_path, "2026-05-23T120000Z")
    candidates[0].review.decision = ReviewDecision.accept_with_edits
    candidates[0].review.reviewer = "Test Reviewer <reviewer@example.org>"
    candidates[0].review.reviewed_at = "2026-05-23T123000Z"
    candidates[0].review.edited_fields.append(
        CandidateReviewEdit(
            field="causality_language",
            original_value="warned",
            reviewed_value="reported",
            reason="Exercise DailyMed section-rule validation.",
        )
    )
    write_candidate_run(tmp_path, manifest, candidates)

    with pytest.raises(ValueError, match="boxed_warning.*causality_language=warned"):
        validate_candidate_promotions(
            candidate_root=tmp_path,
            run_id="2026-05-23T120000Z",
            curation_dir=Path("curation"),
        )


def test_validate_candidate_promotions_rejects_ctgov_count_language_in_curated_notes(
    tmp_path: Path,
) -> None:
    acquire_candidates_from_file(
        source="clinicaltrials",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/clinicaltrials/trazodone-results.json"),
        candidate_root=tmp_path,
        curation_dir=Path("curation"),
        retrieved_at="2026-05-23T120000Z",
    )
    manifest, candidates = read_candidate_run(tmp_path, "2026-05-23T120000Z")
    candidates[0].review.decision = ReviewDecision.accept_with_edits
    candidates[0].review.edited_fields.append(
        CandidateReviewEdit(
            field="notes",
            original_value=None,
            reviewed_value="3 of 20 participants were affected.",
            reason="Exercise promotion boundary validation.",
        )
    )
    write_candidate_run(tmp_path, manifest, candidates)

    with pytest.raises(ValueError, match="count or reporting window"):
        validate_candidate_promotions(
            candidate_root=tmp_path,
            run_id="2026-05-23T120000Z",
            curation_dir=Path("curation"),
        )


def test_validate_candidate_promotions_rejects_ctgov_warned_causality(
    tmp_path: Path,
) -> None:
    acquire_candidates_from_file(
        source="clinicaltrials",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/clinicaltrials/trazodone-results.json"),
        candidate_root=tmp_path,
        curation_dir=Path("curation"),
        retrieved_at="2026-05-23T120000Z",
    )
    manifest, candidates = read_candidate_run(tmp_path, "2026-05-23T120000Z")
    candidates[0].review.decision = ReviewDecision.accept_with_edits
    candidates[0].review.edited_fields.append(
        CandidateReviewEdit(
            field="causality_language",
            original_value="reported",
            reviewed_value="warned",
            reason="Exercise CT.gov source-kind validation.",
        )
    )
    write_candidate_run(tmp_path, manifest, candidates)

    with pytest.raises(ValueError, match="ClinicalTrials.gov candidates require"):
        validate_candidate_promotions(
            candidate_root=tmp_path,
            run_id="2026-05-23T120000Z",
            curation_dir=Path("curation"),
        )


def test_validate_candidate_promotions_rejects_boundary_language_in_review_notes(
    tmp_path: Path,
) -> None:
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path,
        curation_dir=Path("curation"),
        retrieved_at="2026-05-23T120000Z",
    )
    manifest, candidates = read_candidate_run(tmp_path, "2026-05-23T120000Z")
    candidates[0].review.decision = ReviewDecision.accept
    candidates[0].review.notes = "Incidence was low."
    write_candidate_run(tmp_path, manifest, candidates)

    with pytest.raises(ValueError, match="incidence or rate"):
        validate_candidate_promotions(
            candidate_root=tmp_path,
            run_id="2026-05-23T120000Z",
            curation_dir=Path("curation"),
        )


def test_promote_candidate_run_writes_curated_yaml_and_report(tmp_path: Path) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    _accept_all_candidates(tmp_path / "candidates", "2026-05-23T120000Z")

    report = promote_candidate_run(
        candidate_root=tmp_path / "candidates",
        run_id="2026-05-23T120000Z",
        curation_dir=curation_dir,
        promoter="Test Promoter <promoter@example.org>",
        reviewer="Test Reviewer <reviewer@example.org>",
        promoted_at="2026-05-23T124500Z",
    )

    rows = yaml.safe_load((curation_dir / "adverse_effects.yaml").read_text(encoding="utf-8"))
    _, promoted_candidates = read_candidate_run(tmp_path / "candidates", "2026-05-23T120000Z")
    report_path = tmp_path / "candidates" / "2026-05-23T120000Z" / "promotion-report.yaml"
    report_data = yaml.safe_load(report_path.read_text(encoding="utf-8"))
    assert report.status == "success"
    assert len(rows) == 1
    assert "claim_text" not in rows[0]
    assert "pmid" not in rows[0]
    assert {candidate.candidate_status for candidate in promoted_candidates} == {
        CandidateStatus.promoted
    }
    assert report_data["promoter"] == "Test Promoter <promoter@example.org>"
    assert report_data["reviewer"] == "Test Reviewer <reviewer@example.org>"


def test_promote_candidate_run_uses_reviewer_from_promoted_candidates_only(
    tmp_path: Path,
) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    acquire_candidates_from_file(
        source="clinicaltrials",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/clinicaltrials/trazodone-results.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    manifest, candidates = read_candidate_run(tmp_path / "candidates", "2026-05-23T120000Z")
    candidates[0].review.decision = ReviewDecision.reject
    candidates[0].review.reviewer = "Rejected Reviewer <rejected@example.org>"
    candidates[0].review.reviewed_at = "2026-05-23T123000Z"
    candidates[1].review.decision = ReviewDecision.accept
    candidates[1].review.reviewer = "Accepted Reviewer <accepted@example.org>"
    candidates[1].review.reviewed_at = "2026-05-23T123500Z"
    write_candidate_run(tmp_path / "candidates", manifest, candidates)

    report = promote_candidate_run(
        candidate_root=tmp_path / "candidates",
        run_id="2026-05-23T120000Z",
        curation_dir=curation_dir,
        promoter="Test Promoter <promoter@example.org>",
        reviewer=None,
        promoted_at="2026-05-23T124500Z",
    )

    assert report.reviewer == "Accepted Reviewer <accepted@example.org>"


def test_promote_candidate_run_does_not_duplicate_already_promoted_rows(
    tmp_path: Path,
) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    _accept_all_candidates(tmp_path / "candidates", "2026-05-23T120000Z")
    promote_candidate_run(
        candidate_root=tmp_path / "candidates",
        run_id="2026-05-23T120000Z",
        curation_dir=curation_dir,
        promoter="Test Promoter <promoter@example.org>",
        reviewer="Test Reviewer <reviewer@example.org>",
        promoted_at="2026-05-23T124500Z",
    )

    report = promote_candidate_run(
        candidate_root=tmp_path / "candidates",
        run_id="2026-05-23T120000Z",
        curation_dir=curation_dir,
        promoter="Test Promoter <promoter@example.org>",
        reviewer="Test Reviewer <reviewer@example.org>",
        promoted_at="2026-05-23T130000Z",
    )

    rows = yaml.safe_load((curation_dir / "adverse_effects.yaml").read_text(encoding="utf-8"))
    assert len(rows) == 1
    assert report.promoted_candidate_ids == []
    assert report.validation_summary == "promoted 0 adverse-effect rows"


def test_acquire_after_promotion_preserves_review_without_terminal_promoted_status(
    tmp_path: Path,
) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    _accept_all_candidates(tmp_path / "candidates", "2026-05-23T120000Z")
    promote_candidate_run(
        candidate_root=tmp_path / "candidates",
        run_id="2026-05-23T120000Z",
        curation_dir=curation_dir,
        promoter="Test Promoter <promoter@example.org>",
        reviewer="Test Reviewer <reviewer@example.org>",
        promoted_at="2026-05-23T124500Z",
    )

    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T130000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T130000Z",
    )
    _, rerun_candidates = read_candidate_run(tmp_path / "candidates", "2026-05-23T130000Z")
    result = validate_candidate_promotions(
        candidate_root=tmp_path / "candidates",
        run_id="2026-05-23T130000Z",
        curation_dir=curation_dir,
    )

    assert {candidate.candidate_status for candidate in rerun_candidates} == {
        CandidateStatus.accepted
    }
    assert len(result.rows) == 1
    assert set(result.candidate_ids) == {candidate.id for candidate in rerun_candidates}
    assert any(warning.startswith("candidate-already-promoted:") for warning in result.warnings)

    report = promote_candidate_run(
        candidate_root=tmp_path / "candidates",
        run_id="2026-05-23T130000Z",
        curation_dir=curation_dir,
        promoter="Test Promoter <promoter@example.org>",
        reviewer="Test Reviewer <reviewer@example.org>",
        promoted_at="2026-05-23T134500Z",
    )
    rows = yaml.safe_load((curation_dir / "adverse_effects.yaml").read_text(encoding="utf-8"))
    assert len(rows) == 1
    assert any(warning.startswith("candidate-already-promoted:") for warning in report.warnings)


def test_promote_candidate_run_is_all_or_nothing_on_validation_failure(tmp_path: Path) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    original = (curation_dir / "adverse_effects.yaml").read_text(encoding="utf-8")
    acquire_candidates_from_file(
        source="clinicaltrials",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/clinicaltrials/trazodone-results.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    manifest, candidates = read_candidate_run(tmp_path / "candidates", "2026-05-23T120000Z")
    candidates[0].review.decision = ReviewDecision.accept_with_edits
    candidates[0].review.edited_fields.append(
        CandidateReviewEdit(
            field="notes",
            original_value=None,
            reviewed_value="Incidence was low.",
            reason="Exercise promotion boundary validation.",
        )
    )
    write_candidate_run(tmp_path / "candidates", manifest, candidates)

    with pytest.raises(ValueError, match="incidence or rate"):
        promote_candidate_run(
            candidate_root=tmp_path / "candidates",
            run_id="2026-05-23T120000Z",
            curation_dir=curation_dir,
            promoter="Test Promoter <promoter@example.org>",
            reviewer="Test Reviewer <reviewer@example.org>",
            promoted_at="2026-05-23T124500Z",
        )

    report_path = tmp_path / "candidates" / "2026-05-23T120000Z" / "promotion-report.yaml"
    report_data = yaml.safe_load(report_path.read_text(encoding="utf-8"))
    assert (curation_dir / "adverse_effects.yaml").read_text(encoding="utf-8") == original
    assert report_data["status"] == "failure"
    assert report_data["failed_candidate_ids"] == [candidates[0].id]


def test_promote_candidate_run_writes_failure_report_on_curation_write_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    original = (curation_dir / "adverse_effects.yaml").read_text(encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    _accept_all_candidates(tmp_path / "candidates", "2026-05-23T120000Z")

    def fail_write(_path: Path, _rows: list[object]) -> None:
        raise OSError("write failed")

    monkeypatch.setattr(promote_module, "_atomic_write_adverse_effects", fail_write)

    with pytest.raises(OSError, match="write failed"):
        promote_candidate_run(
            candidate_root=tmp_path / "candidates",
            run_id="2026-05-23T120000Z",
            curation_dir=curation_dir,
            promoter="Test Promoter <promoter@example.org>",
            reviewer="Test Reviewer <reviewer@example.org>",
            promoted_at="2026-05-23T124500Z",
        )

    report_path = tmp_path / "candidates" / "2026-05-23T120000Z" / "promotion-report.yaml"
    report_data = yaml.safe_load(report_path.read_text(encoding="utf-8"))
    _, candidates = read_candidate_run(tmp_path / "candidates", "2026-05-23T120000Z")
    assert (curation_dir / "adverse_effects.yaml").read_text(encoding="utf-8") == original
    assert {candidate.candidate_status for candidate in candidates} == {CandidateStatus.accepted}
    assert report_data["status"] == "failure"
    assert report_data["failed_candidate_ids"] == [candidate.id for candidate in candidates]


def test_promote_candidate_run_rolls_back_curation_when_candidate_marking_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    original = (curation_dir / "adverse_effects.yaml").read_text(encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    _accept_all_candidates(tmp_path / "candidates", "2026-05-23T120000Z")

    def fail_write_candidate_run(
        _candidate_root: Path,
        _manifest: CandidateManifest,
        _candidates: list[AdverseEffectCandidate],
    ) -> None:
        raise OSError("candidate write failed")

    monkeypatch.setattr(promote_module, "write_candidate_run", fail_write_candidate_run)

    with pytest.raises(OSError, match="candidate write failed"):
        promote_candidate_run(
            candidate_root=tmp_path / "candidates",
            run_id="2026-05-23T120000Z",
            curation_dir=curation_dir,
            promoter="Test Promoter <promoter@example.org>",
            reviewer="Test Reviewer <reviewer@example.org>",
            promoted_at="2026-05-23T124500Z",
        )

    report_path = tmp_path / "candidates" / "2026-05-23T120000Z" / "promotion-report.yaml"
    report_data = yaml.safe_load(report_path.read_text(encoding="utf-8"))
    assert (curation_dir / "adverse_effects.yaml").read_text(encoding="utf-8") == original
    assert report_data["status"] == "failure"
    assert report_data["failed_candidate_ids"]


def test_promoted_candidate_flows_through_loader_and_safety_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "snapshots")
    ingest_fixtures(source="all", snapshot_run_id="2026-05-22T153000Z")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=tmp_path / "candidates",
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    _accept_all_candidates(tmp_path / "candidates", "2026-05-23T120000Z")
    promote_candidate_run(
        candidate_root=tmp_path / "candidates",
        run_id="2026-05-23T120000Z",
        curation_dir=curation_dir,
        promoter="Test Promoter <promoter@example.org>",
        reviewer="Test Reviewer <reviewer@example.org>",
        promoted_at="2026-05-23T124500Z",
    )
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    load_snapshot(engine, curation_dir, tmp_path / "snapshots", "2026-05-22T153000Z")

    with engine.connect() as connection:
        promoted = connection.execute(
            select(EvidenceItem.claim_type, EvidenceItem.claim_text).where(
                EvidenceItem.id.like("dailymed_label-%")
            )
        ).first()
        subject = connection.execute(
            select(EvidenceSubject.subject_type, EvidenceSubject.subject_id).where(
                EvidenceSubject.subject_type == "safety_flag",
                EvidenceSubject.subject_id == "hERG_QT_or_cardiovascular",
            )
        ).first()
        state = connection.execute(
            select(SafetyStateRow.state).where(
                SafetyStateRow.compound_id == "trazodone",
                SafetyStateRow.safety_flag_id == "hERG_QT_or_cardiovascular",
            )
        ).one()
    card = AtlasRepository(engine).get_compound_card("trazodone")

    assert promoted is not None
    assert promoted.claim_type == "adverse_effect"
    assert promoted.claim_text.startswith("Adverse-effect evidence record:")
    assert subject == ("safety_flag", "hERG_QT_or_cardiovascular")
    assert state == ("triggered",)
    assert card is not None
    categories = {
        category["category"]: category
        for category in card["cardiovascular_summary"]["categories"]
    }
    assert categories["blood_pressure_heart_rate"]["coverage"] == "curated_records_present"
    assert any(
        record_id.startswith("dailymed_label-")
        for record_id in categories["blood_pressure_heart_rate"]["record_ids"]
    )
