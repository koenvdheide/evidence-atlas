import json
import shutil
from pathlib import Path

import pytest
import yaml
from sqlalchemy import create_engine, func, select

from atlas import config
from atlas.constants import EvidenceSubjectType, SafetyState, SourceDb, StudyType
from atlas.ingest.base import ingest_fixtures
from atlas.load import REQUIRED_SOURCES, _clinical_trial_study_type, load_snapshot
from atlas.models import (
    AssayActivity,
    Base,
    Compound,
    DiseaseAssociation,
    EvidenceItem,
    EvidenceSubject,
    Publication,
    SafetyState as SafetyStateRow,
    SnapshotManifest,
    Trial,
)
from atlas.snapshots import SnapshotValidationError, write_manifest
from atlas.curation import load_curation


def build_fixture_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    run_id = "2026-05-22T153000Z"
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "snapshots")
    ingest_fixtures(source="all", snapshot_run_id=run_id)
    return run_id


def build_malformed_chembl_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    run_id = "2026-05-22T153000Z"
    snapshot_root = tmp_path / "snapshots"
    monkeypatch.setattr(config, "SNAPSHOT_DIR", snapshot_root)
    ingest_fixtures(source="all", snapshot_run_id=run_id)
    snapshot_dir = snapshot_root / SourceDb.chembl.value / run_id
    payload = {
        "activities": [
            {
                "molecule_chembl_id": "CHEMBL99999",
                "target_chembl_id": "CHEMBL_T_MALFORMED",
                "standard_type": "Ki",
                "standard_value": "10",
            }
        ],
        "molecule": {"molecule_chembl_id": "CHEMBL99999", "pref_name": "COMPOUND-MALFORMED"},
    }
    generated_file = f"{SourceDb.chembl.value}/{run_id}/compound-malformed.json"
    (snapshot_dir / "compound-malformed.json").write_text(json.dumps(payload), encoding="utf-8")
    write_manifest(
        snapshot_root=snapshot_root,
        source=SourceDb.chembl,
        snapshot_run_id=run_id,
        generated_files=[generated_file],
        record_count=1,
        query_parameters={"fixture": "malformed"},
        retrieval_timestamp=run_id,
    )
    return run_id


def build_duplicate_source_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    snapshot_root = tmp_path / "snapshots"

    duplicate_trial = json.loads(
        Path("tests/fixtures/clinicaltrials/vortioxetine.json").read_text(encoding="utf-8")
    )
    (snapshot_root / SourceDb.clinicaltrials.value / run_id / "fluoxetine.json").write_text(
        json.dumps(duplicate_trial),
        encoding="utf-8",
    )
    write_manifest(
        snapshot_root=snapshot_root,
        source=SourceDb.clinicaltrials,
        snapshot_run_id=run_id,
        generated_files=[
            f"{SourceDb.clinicaltrials.value}/{run_id}/vortioxetine.json",
            f"{SourceDb.clinicaltrials.value}/{run_id}/fluoxetine.json",
        ],
        record_count=2,
        query_parameters={"fixture": "duplicate-clinicaltrials"},
        retrieval_timestamp=run_id,
    )

    duplicate_pubmed = Path("tests/fixtures/pubmed/fluoxetine.xml").read_text(encoding="utf-8")
    (snapshot_root / SourceDb.pubmed.value / run_id / "mirtazapine.xml").write_text(
        duplicate_pubmed,
        encoding="utf-8",
    )
    write_manifest(
        snapshot_root=snapshot_root,
        source=SourceDb.pubmed,
        snapshot_run_id=run_id,
        generated_files=[
            f"{SourceDb.pubmed.value}/{run_id}/fluoxetine.xml",
            f"{SourceDb.pubmed.value}/{run_id}/mirtazapine.xml",
        ],
        record_count=2,
        query_parameters={"fixture": "duplicate-pubmed"},
        retrieval_timestamp=run_id,
    )

    return run_id


def test_load_rejects_missing_snapshot_run(tmp_path: Path) -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with pytest.raises(SnapshotValidationError):
        load_snapshot(engine, Path("curation"), tmp_path / "snapshots", "2026-05-22T153000Z")


def test_load_requires_all_source_manifests(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run_id = "2026-05-22T153000Z"
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "snapshots")
    ingest_fixtures(source="chembl", snapshot_run_id=run_id)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with pytest.raises(SnapshotValidationError, match="clinicaltrials"):
        load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)


def test_load_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)
    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        assert connection.execute(select(func.count()).select_from(Compound)).scalar_one() == 5


def test_core_database_schema_includes_contracted_tables() -> None:
    assert {
        "snapshot_run",
        "snapshot_manifest",
        "compound",
        "compound_alias",
        "target",
        "compound_target_link",
        "assay_activity",
        "evidence_item",
        "evidence_subject",
        "clinical_program",
        "safety_flag",
        "safety_state",
        "safety_check_result",
        "publication",
        "trial",
        "disease_association",
        "publication_compound",
        "trial_compound",
        "disease_association_target",
    } <= set(Base.metadata.tables)


def test_evidence_item_model_includes_claim_contract_fields() -> None:
    assert {"claim_value", "claim_unit", "curated_at", "manual_curation_note"} <= set(
        EvidenceItem.__table__.columns.keys()
    )


def test_chembl_evidence_carries_claim_value_and_unit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        row = connection.execute(
            select(EvidenceItem.claim_value, EvidenceItem.claim_unit).where(
                EvidenceItem.id == "chembl:1518466"
            )
        ).one()

    assert row == ("69.0", "nM")


def test_chembl_assay_activity_loads_contract_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        row = connection.execute(
            select(
                AssayActivity.compound_name,
                AssayActivity.chembl_molecule_id,
                AssayActivity.confidence_score,
            ).where(AssayActivity.source_record_id == "1518466")
        ).one()

    assert row == ("MIRTAZAPINE", "CHEMBL654", 9)


def test_compounds_without_chembl_rows_get_unavailable_source_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        evidence = connection.execute(
            select(
                EvidenceItem.id,
                EvidenceItem.source_db,
                EvidenceItem.source_unavailable_reason,
                EvidenceItem.snapshot_run_id,
            ).where(EvidenceItem.id == "chembl-unavailable:fluoxetine")
        ).one()
        subject_count = connection.execute(
            select(func.count())
            .select_from(EvidenceSubject)
            .where(
                EvidenceSubject.evidence_item_id == "chembl-unavailable:fluoxetine",
                EvidenceSubject.subject_type == "compound",
                EvidenceSubject.subject_id == "fluoxetine",
            )
        ).scalar_one()

    assert evidence == (
        "chembl-unavailable:fluoxetine",
        SourceDb.unavailable_source,
        "source_record_not_found",
        run_id,
    )
    assert subject_count == 1


def test_malformed_chembl_rows_do_not_emit_unavailable_source_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_malformed_chembl_snapshot(tmp_path, monkeypatch)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        assay_count = connection.execute(
            select(func.count())
            .select_from(AssayActivity)
            .where(AssayActivity.compound_id == "compound-malformed")
        ).scalar_one()
        unavailable_count = connection.execute(
            select(func.count())
            .select_from(EvidenceItem)
            .where(EvidenceItem.id == "chembl-unavailable:compound-malformed")
        ).scalar_one()

    assert assay_count == 0
    assert unavailable_count == 0


def test_source_record_rows_and_evidence_provenance_load_for_all_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        manifest_sources = {
            row[0] for row in connection.execute(select(SnapshotManifest.source)).all()
        }
        trial = connection.execute(
            select(
                Trial.nct_id,
                Trial.phase,
                Trial.sponsor,
                Trial.conditions_json,
                Trial.interventions_json,
                Trial.overall_status,
                Trial.last_update_date,
                Trial.source_url,
                Trial.source_record_id,
                Trial.snapshot_run_id,
            ).where(Trial.source_record_id == "NCT02709655")
        ).one()
        trial_link = connection.execute(
            select(
                Base.metadata.tables["trial_compound"].c.trial_id,
                Base.metadata.tables["trial_compound"].c.compound_id,
            ).where(Base.metadata.tables["trial_compound"].c.trial_id == "clinicaltrials:NCT02709655")
        ).one()
        publication = connection.execute(
            select(
                Publication.pmid,
                Publication.title,
                Publication.journal,
                Publication.publication_date,
                Publication.publication_year,
                Publication.publication_types_json,
                Publication.doi,
                Publication.source_url,
                Publication.source_record_id,
                Publication.snapshot_run_id,
            ).where(Publication.source_record_id == "18420937")
        ).one()
        publication_link = connection.execute(
            select(
                Base.metadata.tables["publication_compound"].c.publication_id,
                Base.metadata.tables["publication_compound"].c.compound_id,
            ).where(Base.metadata.tables["publication_compound"].c.publication_id == "pubmed:18420937")
        ).one()
        association = connection.execute(
            select(
                DiseaseAssociation.target_id,
                DiseaseAssociation.disease_id,
                DiseaseAssociation.disease_name,
                DiseaseAssociation.score,
                DiseaseAssociation.source_url,
                DiseaseAssociation.source_record_id,
                DiseaseAssociation.snapshot_run_id,
            ).where(DiseaseAssociation.source_record_id == "ENSG00000102468:MONDO_0002009")
        ).one()
        association_link = connection.execute(
            select(
                Base.metadata.tables["disease_association_target"].c.disease_association_id,
                Base.metadata.tables["disease_association_target"].c.atlas_target_id,
            ).where(
                Base.metadata.tables["disease_association_target"].c.disease_association_id
                == "opentargets:ENSG00000102468:MONDO_0002009"
            )
        ).one()
        evidence_rows = {
            row[0]: row
            for row in connection.execute(
                select(
                    EvidenceItem.id,
                    EvidenceItem.claim_type,
                    EvidenceItem.source_db,
                    EvidenceItem.evidence_source,
                    EvidenceItem.study_type,
                    EvidenceItem.license_or_terms,
                    EvidenceItem.source_record_id,
                    EvidenceItem.snapshot_run_id,
                    EvidenceItem.claim_value,
                ).where(
                    EvidenceItem.id.in_(
                        [
                            "chembl:1518466",
                            "clinicaltrials:NCT02709655",
                            "pubmed:18420937",
                            "opentargets:ENSG00000102468:MONDO_0002009",
                        ]
                    )
                )
            ).all()
        }
        subjects_by_evidence_id = {
            evidence_id: {
                (row[1], row[2])
                for row in connection.execute(
                    select(
                        EvidenceSubject.evidence_item_id,
                        EvidenceSubject.subject_type,
                        EvidenceSubject.subject_id,
                    ).where(EvidenceSubject.evidence_item_id == evidence_id)
                ).all()
            }
            for evidence_id in evidence_rows
        }

    assert manifest_sources == {source.value for source in REQUIRED_SOURCES}
    assert trial == (
        "NCT02709655",
        "Phase 3",
        "H. Lundbeck A/S",
        '["Depressive Disorder, Major"]',
        '["Vortioxetine 10 mg/day", "Vortioxetine 20 mg/day", "Fluoxetine 20mg/day", "Placebo"]',
        "Completed",
        "2022-09-22",
        "https://clinicaltrials.gov/study/NCT02709655",
        "NCT02709655",
        run_id,
    )
    assert trial_link == ("clinicaltrials:NCT02709655", "vortioxetine")
    assert publication == (
        "18420937",
        "The antidepressant fluoxetine restores plasticity in the adult visual cortex.",
        "Science (New York, N.Y.)",
        "2008",
        2008,
        '["Journal Article", "Research Support, Non-U.S. Gov\'t"]',
        "10.1126/science.1150516",
        "https://pubmed.ncbi.nlm.nih.gov/18420937/",
        "18420937",
        run_id,
    )
    assert publication_link == ("pubmed:18420937", "fluoxetine")
    assert association == (
        "ENSG00000102468",
        "MONDO_0002009",
        "major depressive disorder",
        0.7034,
        "https://platform.opentargets.org/target/ENSG00000102468",
        "ENSG00000102468:MONDO_0002009",
        run_id,
    )
    assert association_link == (
        "opentargets:ENSG00000102468:MONDO_0002009",
        "htr2a",
    )
    assert evidence_rows["clinicaltrials:NCT02709655"] == (
        "clinicaltrials:NCT02709655",
        "clinical_trial",
        "clinicaltrials",
        "trial_registry",
        "human_phase3",
        "clinicaltrials_public_domain",
        "NCT02709655",
        run_id,
        None,
    )
    assert evidence_rows["pubmed:18420937"] == (
        "pubmed:18420937",
        "target_metadata",
        "pubmed",
        "peer_reviewed_primary",
        None,
        "pubmed_nlm_terms",
        "18420937",
        run_id,
        None,
    )
    assert evidence_rows["opentargets:ENSG00000102468:MONDO_0002009"] == (
        "opentargets:ENSG00000102468:MONDO_0002009",
        "disease_association",
        "opentargets",
        "public_database",
        None,
        "opentargets_cc0",
        "ENSG00000102468:MONDO_0002009",
        run_id,
        "0.7034",
    )
    assert subjects_by_evidence_id["clinicaltrials:NCT02709655"] == {
        ("compound", "vortioxetine")
    }
    assert subjects_by_evidence_id["pubmed:18420937"] == {("compound", "fluoxetine")}
    assert subjects_by_evidence_id["opentargets:ENSG00000102468:MONDO_0002009"] == {
        ("target", "htr2a")
    }


def test_duplicate_source_records_keep_all_owner_linkages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_duplicate_source_snapshot(tmp_path, monkeypatch)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        trial_rows = connection.execute(
            select(Trial.source_record_id).where(Trial.source_record_id == "NCT02709655")
        ).all()
        publication_rows = connection.execute(
            select(Publication.source_record_id).where(Publication.source_record_id == "18420937")
        ).all()
        trial_links = {
            row
            for row in connection.execute(
                select(
                    Base.metadata.tables["trial_compound"].c.trial_id,
                    Base.metadata.tables["trial_compound"].c.compound_id,
                )
            ).all()
        }
        publication_links = {
            row
            for row in connection.execute(
                select(
                    Base.metadata.tables["publication_compound"].c.publication_id,
                    Base.metadata.tables["publication_compound"].c.compound_id,
                )
            ).all()
        }
        clinical_subjects = {
            (row[0], row[1])
            for row in connection.execute(
                select(EvidenceSubject.subject_type, EvidenceSubject.subject_id).where(
                    EvidenceSubject.evidence_item_id == "clinicaltrials:NCT02709655"
                )
            ).all()
        }
        pubmed_subjects = {
            (row[0], row[1])
            for row in connection.execute(
                select(EvidenceSubject.subject_type, EvidenceSubject.subject_id).where(
                    EvidenceSubject.evidence_item_id == "pubmed:18420937"
                )
            ).all()
        }

    assert trial_rows == [("NCT02709655",)]
    assert publication_rows == [("18420937",)]
    assert {
        ("clinicaltrials:NCT02709655", "vortioxetine"),
        ("clinicaltrials:NCT02709655", "fluoxetine"),
    } <= trial_links
    assert {
        ("pubmed:18420937", "fluoxetine"),
        ("pubmed:18420937", "mirtazapine"),
    } <= publication_links
    assert {("compound", "vortioxetine"), ("compound", "fluoxetine")} <= clinical_subjects
    assert {("compound", "fluoxetine"), ("compound", "mirtazapine")} <= pubmed_subjects


def test_provenance_integrity_for_loaded_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        evidence_ids = {
            row[0] for row in connection.execute(select(EvidenceItem.id)).all()
        }
        source_values = {
            row[0] for row in connection.execute(select(EvidenceItem.source_db)).all()
        }
        evidence_ids_with_subjects = {
            row[0] for row in connection.execute(select(EvidenceSubject.evidence_item_id)).all()
        }
        subject_types = {
            row[0] for row in connection.execute(select(EvidenceSubject.subject_type)).all()
        }
        bad_locator_count = connection.execute(
            select(func.count())
            .select_from(EvidenceItem)
            .where(
                EvidenceItem.source_record_id.is_(None),
                EvidenceItem.pmid.is_(None),
                EvidenceItem.doi.is_(None),
                EvidenceItem.source_url.is_(None),
                EvidenceItem.source_unavailable_reason.is_(None),
            )
        ).scalar_one()
        source_without_snapshot_count = connection.execute(
            select(func.count())
            .select_from(EvidenceItem)
            .where(
                EvidenceItem.source_db != SourceDb.unavailable_source,
                EvidenceItem.source_db != SourceDb.dailymed,
                EvidenceItem.source_record_id.is_not(None),
                EvidenceItem.snapshot_run_id.is_(None),
            )
        ).scalar_one()
        chembl_source_ids = {
            row[0]
            for row in connection.execute(
                select(EvidenceItem.source_record_id).where(EvidenceItem.source_db == SourceDb.chembl)
            ).all()
        }
        assay_ids = {
            row[0] for row in connection.execute(select(AssayActivity.source_record_id)).all()
        }

    assert evidence_ids <= evidence_ids_with_subjects
    assert source_values <= {source.value for source in SourceDb}
    assert subject_types <= {item.value for item in EvidenceSubjectType}
    assert bad_locator_count == 0
    assert source_without_snapshot_count == 0
    assert chembl_source_ids <= assay_ids


def test_clinical_trial_study_type_accepts_compact_phase_codes() -> None:
    assert _clinical_trial_study_type("PHASE1") == StudyType.human_phase1.value
    assert _clinical_trial_study_type("EARLY_PHASE1") == StudyType.human_phase1.value
    assert _clinical_trial_study_type("PHASE2") == StudyType.human_phase2.value
    assert _clinical_trial_study_type("PHASE3") == StudyType.human_phase3.value


def test_safety_state_rows_derive_triggered_flags_from_linked_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        trazodone_herg = connection.execute(
            select(SafetyStateRow.state, SafetyStateRow.evidence_item_ids_json).where(
                SafetyStateRow.compound_id == "trazodone",
                SafetyStateRow.safety_flag_id == "hERG_QT_or_cardiovascular",
            )
        ).one()
        fluoxetine_human_absent = connection.execute(
            select(SafetyStateRow.state, SafetyStateRow.evidence_item_ids_json).where(
                SafetyStateRow.compound_id == "fluoxetine",
                SafetyStateRow.safety_flag_id == "human_evidence_absent",
            )
        ).one()

    assert trazodone_herg == (
        SafetyState.triggered.value,
        '["trazodone-blood-pressure-label"]',
    )
    assert fluoxetine_human_absent == (
        SafetyState.unknown_or_not_ingested.value,
        "[]",
    )


def test_non_supporting_safety_evidence_does_not_trigger_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    claims_path = curation_dir / "plasticity_claims.yaml"
    claims = yaml.safe_load(claims_path.read_text(encoding="utf-8"))
    claims.append(
        {
            "id": "fluoxetine-human-evidence-refuted",
            "claim_type": "safety",
            "evidence_source": "peer_reviewed_primary",
            "study_type": "human_phase1",
            "support_direction": "refutes",
            "claim_text": "Example non-triggering safety claim for loader precedence.",
            "source_db": "pubmed",
            "subject_id": "fluoxetine",
            "subject_types": ["compound", "safety_flag"],
            "compound_id": "fluoxetine",
            "safety_flag_id": "human_evidence_absent",
            "doi": "10.0000/example.nontriggering",
            "source_url": "https://doi.org/10.0000/example.nontriggering",
        }
    )
    claims_path.write_text(yaml.safe_dump(claims, sort_keys=False), encoding="utf-8")
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, curation_dir, tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        fluoxetine_human_absent = connection.execute(
            select(SafetyStateRow.state, SafetyStateRow.evidence_item_ids_json).where(
                SafetyStateRow.compound_id == "fluoxetine",
                SafetyStateRow.safety_flag_id == "human_evidence_absent",
            )
        ).one()

    assert fluoxetine_human_absent == (
        SafetyState.unknown_or_not_ingested.value,
        "[]",
    )


def test_partial_safety_evidence_subject_links_do_not_trigger_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    claims_path = curation_dir / "plasticity_claims.yaml"
    claims = yaml.safe_load(claims_path.read_text(encoding="utf-8"))
    claims.extend(
        [
            {
                "id": "fluoxetine-compound-only-supporting-safety",
                "claim_type": "safety",
                "evidence_source": "peer_reviewed_primary",
                "study_type": "human_phase1",
                "support_direction": "supports",
                "claim_text": "Example compound-only safety claim for loader subject coverage.",
                "source_db": "pubmed",
                "subject_id": "fluoxetine",
                "subject_types": ["compound"],
                "compound_id": "fluoxetine",
                "doi": "10.0000/example.compound-only",
                "source_url": "https://doi.org/10.0000/example.compound-only",
            },
            {
                "id": "human-evidence-flag-only-supporting-safety",
                "claim_type": "safety",
                "evidence_source": "peer_reviewed_primary",
                "study_type": "human_phase1",
                "support_direction": "supports",
                "claim_text": "Example safety-flag-only claim for loader subject coverage.",
                "source_db": "pubmed",
                "subject_id": "human_evidence_absent",
                "subject_types": ["safety_flag"],
                "safety_flag_id": "human_evidence_absent",
                "doi": "10.0000/example.flag-only",
                "source_url": "https://doi.org/10.0000/example.flag-only",
            },
        ]
    )
    claims_path.write_text(yaml.safe_dump(claims, sort_keys=False), encoding="utf-8")
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, curation_dir, tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        partial_claim_ids = {
            row[0]
            for row in connection.execute(
                select(EvidenceItem.id).where(
                    EvidenceItem.id.in_(
                        [
                            "fluoxetine-compound-only-supporting-safety",
                            "human-evidence-flag-only-supporting-safety",
                        ]
                    )
                )
            ).all()
        }
        fluoxetine_human_absent = connection.execute(
            select(SafetyStateRow.state, SafetyStateRow.evidence_item_ids_json).where(
                SafetyStateRow.compound_id == "fluoxetine",
                SafetyStateRow.safety_flag_id == "human_evidence_absent",
            )
        ).one()

    assert partial_claim_ids == {
        "fluoxetine-compound-only-supporting-safety",
        "human-evidence-flag-only-supporting-safety",
    }
    assert fluoxetine_human_absent == (
        SafetyState.unknown_or_not_ingested.value,
        "[]",
    )


def test_adverse_effect_curation_loads_as_evidence_item(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "trazodone-blood-pressure-monitoring-label",
                    "compound_id": "trazodone",
                    "effect_term": "blood pressure monitoring",
                    "safety_flag_id": "hERG_QT_or_cardiovascular",
                    "body_system": "cardiovascular",
                    "timeframe": "acute",
                    "evidence_tier": "label_human",
                    "causality_language": "monitored",
                    "source_db": "dailymed",
                    "source_record_id": "dailymed-trazodone-label",
                    "source_url": "https://dailymed.nlm.nih.gov/dailymed/",
                    "cardiovascular_category": "blood_pressure_heart_rate",
                },
                {
                    "id": "trazodone-cognitive-effects-pmid-123456",
                    "compound_id": "trazodone",
                    "effect_term": "cognitive effects",
                    "body_system": "cognitive",
                    "timeframe": "acute",
                    "evidence_tier": "case_report_human",
                    "causality_language": "reported",
                    "source_db": "pubmed",
                    "pmid": "123456",
                },
            ],
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, curation_dir, tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        evidence = connection.execute(
            select(
                EvidenceItem.claim_type,
                EvidenceItem.evidence_source,
                EvidenceItem.study_type,
                EvidenceItem.support_direction,
                EvidenceItem.claim_text,
                EvidenceItem.source_db,
                EvidenceItem.source_record_id,
                EvidenceItem.license_or_terms,
                EvidenceItem.curated_at,
                EvidenceItem.retrieved_at,
                EvidenceItem.snapshot_run_id,
                EvidenceItem.claim_qualifiers_json,
            ).where(EvidenceItem.id == "trazodone-blood-pressure-monitoring-label")
        ).one()
        subjects = {
            (row[0], row[1])
            for row in connection.execute(
                select(EvidenceSubject.subject_type, EvidenceSubject.subject_id).where(
                    EvidenceSubject.evidence_item_id
                    == "trazodone-blood-pressure-monitoring-label"
                )
            ).all()
        }

    expected_qualifiers = {
        "body_system": "cardiovascular",
        "cardiovascular_category": "blood_pressure_heart_rate",
        "causality_language": "monitored",
        "effect_term": "blood pressure monitoring",
        "evidence_tier": "label_human",
        "timeframe": "acute",
    }
    assert evidence == (
        "adverse_effect",
        "public_database",
        None,
        "neutral",
        "Adverse-effect evidence record: blood pressure monitoring; "
        "source language: monitored.",
        "dailymed",
        "dailymed-trazodone-label",
        "dailymed_nlm_terms",
        None,
        None,
        None,
        json.dumps(expected_qualifiers, sort_keys=True),
    )
    assert json.loads(evidence.claim_qualifiers_json) == expected_qualifiers
    assert subjects == {
        ("compound", "trazodone"),
        ("safety_flag", "hERG_QT_or_cardiovascular"),
    }


def test_adverse_effect_with_safety_flag_triggers_parent_safety_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "pimavanserin-qt-report-pmid-123456",
                    "compound_id": "pimavanserin",
                    "effect_term": "QT report",
                    "safety_flag_id": "hERG_QT_or_cardiovascular",
                    "body_system": "cardiovascular",
                    "timeframe": "acute",
                    "evidence_tier": "case_report_human",
                    "causality_language": "reported",
                    "source_db": "pubmed",
                    "pmid": "123456",
                    "cardiovascular_category": "hERG_QT",
                }
            ],
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, curation_dir, tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        row = connection.execute(
            select(SafetyStateRow.state, SafetyStateRow.evidence_item_ids_json).where(
                SafetyStateRow.compound_id == "pimavanserin",
                SafetyStateRow.safety_flag_id == "hERG_QT_or_cardiovascular",
            )
        ).one()

    assert row == (SafetyState.triggered.value, '["pimavanserin-qt-report-pmid-123456"]')


def test_adverse_effect_without_safety_flag_does_not_trigger_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = build_fixture_snapshot(tmp_path, monkeypatch)
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "fluoxetine-general-review-pmid-999999",
                    "compound_id": "fluoxetine",
                    "effect_term": "general information",
                    "body_system": "general",
                    "timeframe": "unknown",
                    "evidence_tier": "review_only",
                    "causality_language": "not_assessed",
                    "source_db": "pubmed",
                    "pmid": "999999",
                }
            ],
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    load_snapshot(engine, curation_dir, tmp_path / "snapshots", run_id)

    with engine.connect() as connection:
        row = connection.execute(
            select(SafetyStateRow.state, SafetyStateRow.evidence_item_ids_json).where(
                SafetyStateRow.compound_id == "fluoxetine",
                SafetyStateRow.safety_flag_id == "hERG_QT_or_cardiovascular",
            )
        ).one()

    assert row == (SafetyState.unknown_or_not_ingested.value, "[]")


def test_candidate_files_do_not_affect_named_curation_loader(tmp_path: Path) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    baseline_ids = [effect.id for effect in load_curation(curation_dir).adverse_effects]
    candidate_dir = tmp_path / "data" / "candidates" / "adverse-effects" / "2026-05-23T120000Z"
    candidate_dir.mkdir(parents=True)
    (candidate_dir / "dailymed_label.candidates.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "candidate-only",
                    "compound_id": "compound-a",
                    "effect_term": "candidate-only effect",
                }
            ],
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    bundle = load_curation(curation_dir)

    assert [effect.id for effect in bundle.adverse_effects] == baseline_ids
