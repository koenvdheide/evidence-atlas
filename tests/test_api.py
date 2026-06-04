import json
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from atlas import config
from atlas.api import app, get_repository
from atlas.constants import SourceDb
from atlas.ingest.base import ingest_fixtures
from atlas.load import load_snapshot
from atlas.models import Base, CompoundTargetLink, EvidenceSubject
from atlas.repository import AtlasRepository
from atlas.snapshots import write_manifest


@pytest.fixture
def seeded_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    run_id = "2026-05-22T153000Z"
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "snapshots")
    ingest_fixtures(source="all", snapshot_run_id=run_id)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)

    def override_repository() -> AtlasRepository:
        return AtlasRepository(engine)

    app.dependency_overrides[get_repository] = override_repository
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def duplicate_seeded_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    run_id = "2026-05-22T153000Z"
    snapshot_root = tmp_path / "snapshots"
    monkeypatch.setattr(config, "SNAPSHOT_DIR", snapshot_root)
    ingest_fixtures(source="all", snapshot_run_id=run_id)
    _add_duplicate_source_files(snapshot_root, run_id)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    load_snapshot(engine, Path("curation"), snapshot_root, run_id)

    def override_repository() -> AtlasRepository:
        return AtlasRepository(engine)

    app.dependency_overrides[get_repository] = override_repository
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def checked_only_seeded_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    run_id = "2026-05-22T153000Z"
    snapshot_root = tmp_path / "snapshots"
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    safety_flags_path = curation_dir / "safety_flags.yaml"
    safety_flags = yaml.safe_load(safety_flags_path.read_text(encoding="utf-8"))
    safety_flags["checks"].append(
        {
            "compound_id": "fluoxetine",
            "flag_id": "human_evidence_absent",
            "state": "checked_not_triggered",
            "evidence_item_ids": [],
            "notes": "Test-only checked state with no linked triggered evidence.",
        }
    )
    safety_flags_path.write_text(
        yaml.safe_dump(safety_flags, sort_keys=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "SNAPSHOT_DIR", snapshot_root)
    ingest_fixtures(source="all", snapshot_run_id=run_id)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    load_snapshot(engine, curation_dir, snapshot_root, run_id)

    def override_repository() -> AtlasRepository:
        return AtlasRepository(engine)

    app.dependency_overrides[get_repository] = override_repository
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def adverse_effect_seeded_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    run_id = "2026-05-22T153000Z"
    snapshot_root = tmp_path / "snapshots"
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "trazodone-blood-pressure-monitoring-label",
                    "compound_id": "trazodone",
                    "safety_flag_id": "hERG_QT_or_cardiovascular",
                    "effect_term": "blood pressure monitoring",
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
                    "effect_term": "cognitive effects report",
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
    monkeypatch.setattr(config, "SNAPSHOT_DIR", snapshot_root)
    ingest_fixtures(source="all", snapshot_run_id=run_id)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    load_snapshot(engine, curation_dir, snapshot_root, run_id)

    def override_repository() -> AtlasRepository:
        return AtlasRepository(engine)

    app.dependency_overrides[get_repository] = override_repository
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def multi_safety_flag_adverse_effect_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    run_id = "2026-05-22T153000Z"
    snapshot_root = tmp_path / "snapshots"
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "trazodone-blood-pressure-monitoring-label",
                    "compound_id": "trazodone",
                    "safety_flag_id": "hERG_QT_or_cardiovascular",
                    "effect_term": "blood pressure monitoring",
                    "body_system": "cardiovascular",
                    "timeframe": "acute",
                    "evidence_tier": "label_human",
                    "causality_language": "monitored",
                    "source_db": "dailymed",
                    "source_record_id": "dailymed-trazodone-label",
                    "source_url": "https://dailymed.nlm.nih.gov/dailymed/",
                    "cardiovascular_category": "blood_pressure_heart_rate",
                },
            ],
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "SNAPSHOT_DIR", snapshot_root)
    ingest_fixtures(source="all", snapshot_run_id=run_id)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    load_snapshot(engine, curation_dir, snapshot_root, run_id)
    with Session(engine) as session:
        session.add(
            EvidenceSubject(
                evidence_item_id="trazodone-blood-pressure-monitoring-label",
                subject_type="safety_flag",
                subject_id="mania_psychosis_vulnerability",
            )
        )
        session.commit()

    def override_repository() -> AtlasRepository:
        return AtlasRepository(engine)

    app.dependency_overrides[get_repository] = override_repository
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _add_duplicate_source_files(snapshot_root: Path, run_id: str) -> None:
    duplicate_trial = json.loads(
        Path("tests/fixtures/clinicaltrials/vortioxetine.json").read_text(encoding="utf-8")
    )
    (snapshot_root / SourceDb.clinicaltrials.value / run_id / "trazodone.json").write_text(
        json.dumps(duplicate_trial),
        encoding="utf-8",
    )
    write_manifest(
        snapshot_root=snapshot_root,
        source=SourceDb.clinicaltrials,
        snapshot_run_id=run_id,
        generated_files=[
            f"{SourceDb.clinicaltrials.value}/{run_id}/vortioxetine.json",
            f"{SourceDb.clinicaltrials.value}/{run_id}/trazodone.json",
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


def test_openapi_declares_compound_response_models(seeded_client: TestClient) -> None:
    schema = seeded_client.get("/openapi.json").json()

    compounds_schema = schema["paths"]["/compounds"]["get"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]
    compound_schema = schema["paths"]["/compounds/{compound_id}"]["get"]["responses"][
        "200"
    ]["content"]["application/json"]["schema"]

    assert compounds_schema["items"]["$ref"].endswith("/CompoundSummaryResponse")
    assert compound_schema["$ref"].endswith("/CompoundDetailResponse")


def test_response_model_rejects_extra_repository_fields() -> None:
    class ExtraFieldRepository:
        def list_compounds(self) -> list[dict[str, object]]:
            return [
                {
                    "id": "extra-field-compound",
                    "name": "Extra Field Compound",
                    "aliases": [],
                    "compound_class": "test",
                    "public_status": "test",
                    "plasticity_relevance": "test",
                    "known_liability_tags": [],
                    "primary_targets": [],
                    "target_labels": [],
                    "clinical_programs": [],
                    "clinical_status_badges": [],
                    "safety_summary": "unknown_or_not_ingested",
                    "snapshot_timestamp": None,
                    "latest_snapshot_timestamp": None,
                    "unexpected": "repository drift",
                }
            ]

    app.dependency_overrides[get_repository] = ExtraFieldRepository
    try:
        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/compounds")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500


def test_compounds_returns_alphabetical_rows_without_scores(seeded_client: TestClient) -> None:
    response = seeded_client.get("/compounds")

    assert response.status_code == 200
    rows = response.json()
    assert [row["name"] for row in rows] == sorted(row["name"] for row in rows)
    forbidden = {"rank", "rank_score", "score", "evidence_score", "safety_score"}
    assert all(forbidden.isdisjoint(row) for row in rows)
    expected_fields = {
        "clinical_programs",
        "primary_targets",
        "clinical_status_badges",
        "safety_summary",
        "latest_snapshot_timestamp",
    }
    assert all(expected_fields <= set(row) for row in rows)
    summaries = {row["id"]: row for row in rows}
    assert summaries["trazodone"]["safety_summary"] == "triggered"
    assert summaries["trazodone"]["known_liability_tags"] == ["hERG_QT_or_cardiovascular"]
    assert summaries["fluoxetine"]["safety_summary"] == "unknown_or_not_ingested"


def test_compounds_allows_local_vite_origin(seeded_client: TestClient) -> None:
    response = seeded_client.get("/compounds", headers={"Origin": "http://localhost:5173"})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_compounds_summary_returns_checked_not_triggered_when_only_checks_are_visible(
    checked_only_seeded_client: TestClient,
) -> None:
    response = checked_only_seeded_client.get("/compounds")

    assert response.status_code == 200
    summaries = {row["id"]: row for row in response.json()}
    assert summaries["fluoxetine"]["safety_summary"] == "checked_not_triggered"


def test_compound_card_returns_loaded_chembl_and_provenance_data(
    seeded_client: TestClient,
) -> None:
    response = seeded_client.get("/compounds/mirtazapine")

    assert response.status_code == 200
    card = response.json()
    assert card["aliases"] == ["Remeron"]
    assert card["clinical_programs"] == []
    assert card["assay_activities"][0]["source_record_id"] == "1518466"
    assert card["assay_activities"][0]["source_db"] == "chembl"
    assert card["assay_activities"][0]["snapshot_run_id"] == "2026-05-22T153000Z"
    assert card["assay_activities"][0]["license_or_terms"] == "chembl_cc_by_sa_3"
    assert card["assay_activities"][0]["source_url"] == (
        "https://www.ebi.ac.uk/chembl/api/data/activity/1518466"
    )
    assert card["assay_activities"][0]["compound_name"] == "MIRTAZAPINE"
    assert card["assay_activities"][0]["confidence_score"] == 9
    chembl_evidence = next(item for item in card["evidence_items"] if item["id"] == "chembl:1518466")
    assert chembl_evidence["claim_value"] == "69.0"
    assert chembl_evidence["claim_unit"] == "nM"
    assert card["safety_states"]
    assert card["evidence_items"]
    assert card["snapshot_timestamp"] == "2026-05-22T153000Z"


def test_compound_cards_return_derived_safety_states(seeded_client: TestClient) -> None:
    trazodone = seeded_client.get("/compounds/trazodone").json()
    fluoxetine = seeded_client.get("/compounds/fluoxetine").json()

    assert trazodone["known_liability_tags"] == ["hERG_QT_or_cardiovascular"]

    trazodone_states = {
        state["flag_id"]: state for state in trazodone["safety_states"]
    }
    assert (
        trazodone_states["hERG_QT_or_cardiovascular"]["state"]
        == "triggered"
    )
    assert trazodone_states["hERG_QT_or_cardiovascular"]["evidence_item_ids"] == [
        "trazodone-blood-pressure-label"
    ]

    fluoxetine_states = {
        state["flag_id"]: state for state in fluoxetine["safety_states"]
    }
    assert (
        fluoxetine_states["human_evidence_absent"]["state"]
        == "unknown_or_not_ingested"
    )


def test_compound_card_returns_adverse_effects_and_cv_summary(
    adverse_effect_seeded_client: TestClient,
) -> None:
    response = adverse_effect_seeded_client.get("/compounds/trazodone")

    assert response.status_code == 200
    card = response.json()
    adverse_effect_ids = [
        row["evidence_item_id"] for row in card["adverse_effects"]
    ]
    assert len(adverse_effect_ids) == len(set(adverse_effect_ids)) == 2
    records = {row["evidence_item_id"]: row for row in card["adverse_effects"]}
    assert records["trazodone-blood-pressure-monitoring-label"] == {
        "evidence_item_id": "trazodone-blood-pressure-monitoring-label",
        "compound_id": "trazodone",
        "effect_term": "blood pressure monitoring",
        "body_system": "cardiovascular",
        "timeframe": "acute",
        "evidence_tier": "label_human",
        "causality_language": "monitored",
        "source_db": "dailymed",
        "source_record_id": "dailymed-trazodone-label",
        "pmid": None,
        "doi": None,
        "license_or_terms": "dailymed_nlm_terms",
        "source_url": "https://dailymed.nlm.nih.gov/dailymed/",
        "source_unavailable_reason": None,
        "notes": None,
        "cardiovascular_category": "blood_pressure_heart_rate",
        "fatal_outcome_marker": None,
        "safety_flag_id": "hERG_QT_or_cardiovascular",
        "safety_flag_label": "hERG, QT, or cardiovascular concern",
    }
    cognitive_record = records["trazodone-cognitive-effects-pmid-123456"]
    assert cognitive_record["evidence_tier"] == "case_report_human"
    assert cognitive_record["license_or_terms"] == "pubmed_nlm_terms"
    assert cognitive_record["safety_flag_id"] is None
    assert cognitive_record["safety_flag_label"] is None
    categories = card["cardiovascular_summary"]["categories"]
    assert categories[-1]["category"] == "long_term_cardiac_followup"
    coverage_by_category = {row["category"]: row["coverage"] for row in categories}
    assert coverage_by_category["blood_pressure_heart_rate"] == "curated_records_present"
    assert coverage_by_category["5HT2B_valvulopathy"] == "not_yet_curated"
    assert "risk estimates" in card["cardiovascular_summary"]["general_caveat"]


def test_compound_card_returns_one_adverse_effect_record_per_evidence_item(
    multi_safety_flag_adverse_effect_client: TestClient,
) -> None:
    response = multi_safety_flag_adverse_effect_client.get("/compounds/trazodone")

    assert response.status_code == 200
    adverse_effect_ids = [
        row["evidence_item_id"] for row in response.json()["adverse_effects"]
    ]
    assert adverse_effect_ids.count("trazodone-blood-pressure-monitoring-label") == 1


def test_adverse_effects_are_not_returned_as_curated_claims(
    adverse_effect_seeded_client: TestClient,
) -> None:
    card = adverse_effect_seeded_client.get("/compounds/trazodone").json()

    assert "trazodone-blood-pressure-monitoring-label" in {
        item["id"] for item in card["evidence_items"]
    }
    assert "trazodone-blood-pressure-monitoring-label" not in {
        item["id"] for item in card["curated_claims"]
    }


def test_compound_card_evidence_items_use_controlled_source_values(
    seeded_client: TestClient,
) -> None:
    allowed_sources = {source.value for source in SourceDb}
    compound_ids = [row["id"] for row in seeded_client.get("/compounds").json()]

    for compound_id in compound_ids:
        response = seeded_client.get(f"/compounds/{compound_id}")

        assert response.status_code == 200
        assert {
            item["source_db"] for item in response.json()["evidence_items"]
        } <= allowed_sources


def test_vortioxetine_card_includes_clinicaltrials_trial_data(
    seeded_client: TestClient,
) -> None:
    response = seeded_client.get("/compounds/vortioxetine")

    assert response.status_code == 200
    card = response.json()
    assert card["trials"] == [
        {
            "source_db": "clinicaltrials",
            "source_record_id": "NCT02709655",
            "source_url": "https://clinicaltrials.gov/study/NCT02709655",
            "snapshot_run_id": "2026-05-22T153000Z",
            "license_or_terms": "clinicaltrials_public_domain",
            "nct_id": "NCT02709655",
            "compound_id": "vortioxetine",
            "phase": "Phase 3",
            "sponsor": "H. Lundbeck A/S",
            "conditions": ["Depressive Disorder, Major"],
            "interventions": ["Vortioxetine 10 mg/day", "Vortioxetine 20 mg/day", "Fluoxetine 20mg/day", "Placebo"],
            "overall_status": "Completed",
            "last_update_date": "2022-09-22",
        }
    ]


def test_fluoxetine_card_includes_pubmed_publication_data(
    seeded_client: TestClient,
) -> None:
    response = seeded_client.get("/compounds/fluoxetine")

    assert response.status_code == 200
    card = response.json()
    assert card["publications"] == [
        {
            "source_db": "pubmed",
            "source_record_id": "18420937",
            "source_url": "https://pubmed.ncbi.nlm.nih.gov/18420937/",
            "snapshot_run_id": "2026-05-22T153000Z",
            "license_or_terms": "pubmed_nlm_terms",
            "pmid": "18420937",
            "compound_id": "fluoxetine",
            "title": "The antidepressant fluoxetine restores plasticity in the adult visual cortex.",
            "journal": "Science (New York, N.Y.)",
            "publication_date": "2008",
            "publication_year": 2008,
            "publication_types": ["Journal Article", "Research Support, Non-U.S. Gov't"],
            "doi": "10.1126/science.1150516",
        }
    ]


def test_htr2a_linked_compound_card_includes_opentargets_association_data(
    seeded_client: TestClient,
) -> None:
    response = seeded_client.get("/compounds/mirtazapine")

    assert response.status_code == 200
    card = response.json()
    assert "score" not in card
    assert {target["id"] for target in card["target_links"]} == {"htr2a"}
    assert card["disease_associations"] == [
        {
            "source_db": "opentargets",
            "target_id": "ENSG00000102468",
            "atlas_target_id": "htr2a",
            "disease_id": "MONDO_0002009",
            "disease_name": "major depressive disorder",
            "score": 0.7034,
            "source_url": "https://platform.opentargets.org/target/ENSG00000102468",
            "source_record_id": "ENSG00000102468:MONDO_0002009",
            "snapshot_run_id": "2026-05-22T153000Z",
            "license_or_terms": "opentargets_cc0",
        }
    ]


def test_target_links_use_compound_target_link_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = "2026-05-22T153000Z"
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "snapshots")
    ingest_fixtures(source="all", snapshot_run_id=run_id)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    load_snapshot(engine, Path("curation"), tmp_path / "snapshots", run_id)
    with Session(engine) as session:
        session.merge(
            CompoundTargetLink(
                compound_id="fluoxetine",
                target_id="htr2a",
                source="review-fixture",
                snapshot_run_id=None,
            )
        )
        session.commit()

    card = AtlasRepository(engine).get_compound_card("fluoxetine")

    assert card is not None
    assert {target["id"] for target in card["target_links"]} >= {"htr2a"}
    evidence_ids = {item["id"] for item in card["evidence_items"]}
    assert "opentargets:ENSG00000102468:MONDO_0002009" in evidence_ids
    assert "chembl:1518466" not in evidence_ids


def test_duplicate_source_records_surface_on_each_linked_compound_card(
    duplicate_seeded_client: TestClient,
) -> None:
    vortioxetine = duplicate_seeded_client.get("/compounds/vortioxetine").json()
    trazodone = duplicate_seeded_client.get("/compounds/trazodone").json()
    fluoxetine = duplicate_seeded_client.get("/compounds/fluoxetine").json()
    mirtazapine = duplicate_seeded_client.get("/compounds/mirtazapine").json()

    assert {trial["source_record_id"] for trial in vortioxetine["trials"]} == {"NCT02709655"}
    assert {trial["source_record_id"] for trial in trazodone["trials"]} == {"NCT02709655"}
    assert vortioxetine["trials"][0]["compound_id"] == "vortioxetine"
    assert trazodone["trials"][0]["compound_id"] == "trazodone"
    assert "clinicaltrials:NCT02709655" in {
        item["id"] for item in vortioxetine["evidence_items"]
    }
    assert "clinicaltrials:NCT02709655" in {item["id"] for item in trazodone["evidence_items"]}

    assert {publication["source_record_id"] for publication in fluoxetine["publications"]} == {
        "18420937"
    }
    assert {publication["source_record_id"] for publication in mirtazapine["publications"]} == {
        "18420937"
    }
    assert fluoxetine["publications"][0]["compound_id"] == "fluoxetine"
    assert mirtazapine["publications"][0]["compound_id"] == "mirtazapine"
    assert "pubmed:18420937" in {item["id"] for item in fluoxetine["evidence_items"]}
    assert "pubmed:18420937" in {item["id"] for item in mirtazapine["evidence_items"]}


def test_chembl_unavailable_evidence_is_not_returned_as_curated_claim(
    seeded_client: TestClient,
) -> None:
    response = seeded_client.get("/compounds/fluoxetine")

    assert response.status_code == 200
    card = response.json()
    unavailable_id = "chembl-unavailable:fluoxetine"
    assert unavailable_id not in {item["id"] for item in card["curated_claims"]}
    assert unavailable_id in {item["id"] for item in card["evidence_items"]}


def test_api_routes_do_not_use_httpx(
    monkeypatch: pytest.MonkeyPatch, seeded_client: TestClient
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("FastAPI routes must not call external HTTP")

    monkeypatch.setattr("httpx.get", fail)
    monkeypatch.setattr("httpx.post", fail)
    assert seeded_client.get("/compounds").status_code == 200
    assert seeded_client.get("/compounds/mirtazapine").status_code == 200
