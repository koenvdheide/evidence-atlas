import re
import shutil
from pathlib import Path

import pytest
import yaml
from sqlalchemy import create_engine, text
from typer.testing import CliRunner

from atlas import config
from atlas import __main__ as atlas_cli
from atlas.__main__ import app
from atlas.adverse_effect_candidates.acquire import acquire_candidates_from_file
from atlas.adverse_effect_candidates.io import read_candidate_run, write_candidate_run
from atlas.adverse_effect_candidates.models import ReviewDecision
from atlas.constants import SourceDb
from atlas.ingest.base import ingest_fixtures
from atlas.models import EvidenceItem, SnapshotRun
from atlas.snapshots import write_manifest
from _cli_output import assert_in_output, assert_not_in_output, in_output


runner = CliRunner()


def test_cli_lists_commands():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "ingest" in result.output
    assert "load" in result.output
    assert "discovery" in result.output


def test_load_requires_snapshot_run():
    result = runner.invoke(app, ["load"])
    assert result.exit_code != 0
    assert_in_output("--snapshot-run", result.output)


def test_ingest_invalid_run_id_reports_run_id_option():
    result = runner.invoke(app, ["ingest", "--source", "chembl", "--run-id", "foo:bar"])
    assert result.exit_code != 0
    assert_in_output("--run-id", result.output)


def test_load_rebuilds_stale_generated_sqlite_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = "2026-05-22T153000Z"
    snapshot_dir = tmp_path / "snapshots"
    sqlite_path = tmp_path / "atlas.sqlite"
    engine = create_engine(f"sqlite:///{sqlite_path}")
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE evidence_item (
                    id VARCHAR PRIMARY KEY,
                    claim_type VARCHAR NOT NULL,
                    evidence_source VARCHAR NOT NULL,
                    study_type VARCHAR,
                    support_direction VARCHAR,
                    claim_text TEXT NOT NULL,
                    source_db VARCHAR NOT NULL,
                    source_record_id VARCHAR,
                    retrieved_at VARCHAR,
                    snapshot_run_id VARCHAR,
                    license_or_terms VARCHAR,
                    source_unavailable_reason VARCHAR,
                    source_url TEXT,
                    pmid VARCHAR,
                    doi VARCHAR,
                    claim_qualifiers_json TEXT NOT NULL
                )
                """
            )
        )
    engine.dispose()

    monkeypatch.setattr(config, "SNAPSHOT_DIR", snapshot_dir)
    monkeypatch.setattr(atlas_cli, "SNAPSHOT_DIR", snapshot_dir)
    monkeypatch.setattr(atlas_cli, "DATA_DIR", tmp_path)
    monkeypatch.setattr(atlas_cli, "SQLITE_PATH", sqlite_path)
    ingest_fixtures(source="all", snapshot_run_id=run_id)

    result = runner.invoke(app, ["load", "--snapshot-run", run_id])

    assert result.exit_code == 0
    assert {"claim_value", "claim_unit", "curated_at", "manual_curation_note"} <= set(
        EvidenceItem.__table__.columns.keys()
    )
    loaded_engine = create_engine(f"sqlite:///{sqlite_path}")
    with loaded_engine.connect() as connection:
        row = connection.execute(
            text("SELECT claim_value, claim_unit FROM evidence_item WHERE id = 'chembl:1518466'")
        ).one()
    loaded_engine.dispose()
    assert row == ("69.0", "nM")


def test_failed_load_preserves_existing_generated_database_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot_dir = tmp_path / "snapshots"
    sqlite_path = tmp_path / "atlas.sqlite"
    engine = create_engine(f"sqlite:///{sqlite_path}")
    SnapshotRun.__table__.create(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO snapshot_run (id, started_at, finished_at, status, tool_version)
                VALUES ('existing-run', 'before', 'before', 'loaded', 'test')
                """
            )
        )
    engine.dispose()

    monkeypatch.setattr(atlas_cli, "SNAPSHOT_DIR", snapshot_dir)
    monkeypatch.setattr(atlas_cli, "DATA_DIR", tmp_path)
    monkeypatch.setattr(atlas_cli, "SQLITE_PATH", sqlite_path)

    result = runner.invoke(app, ["load", "--snapshot-run", "2026-05-22T153000Z"])

    assert result.exit_code != 0
    preserved_engine = create_engine(f"sqlite:///{sqlite_path}")
    with preserved_engine.connect() as connection:
        rows = connection.execute(text("SELECT id FROM snapshot_run")).all()
    preserved_engine.dispose()
    assert rows == [("existing-run",)]


def test_payload_parse_failure_preserves_existing_generated_database_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = "2026-05-22T153000Z"
    snapshot_dir = tmp_path / "snapshots"
    sqlite_path = tmp_path / "atlas.sqlite"
    engine = create_engine(f"sqlite:///{sqlite_path}")
    SnapshotRun.__table__.create(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO snapshot_run (id, started_at, finished_at, status, tool_version)
                VALUES ('existing-run', 'before', 'before', 'loaded', 'test')
                """
            )
        )
    engine.dispose()

    monkeypatch.setattr(config, "SNAPSHOT_DIR", snapshot_dir)
    ingest_fixtures(source="all", snapshot_run_id=run_id)

    payload_dir = snapshot_dir / SourceDb.chembl.value / run_id
    (payload_dir / "mirtazapine.json").write_text("{bad json", encoding="utf-8")
    write_manifest(
        snapshot_root=snapshot_dir,
        source=SourceDb.chembl,
        snapshot_run_id=run_id,
        generated_files=[f"{SourceDb.chembl.value}/{run_id}/mirtazapine.json"],
        record_count=1,
        query_parameters={"fixture": "malformed-json"},
        retrieval_timestamp=run_id,
    )

    monkeypatch.setattr(atlas_cli, "SNAPSHOT_DIR", snapshot_dir)
    monkeypatch.setattr(atlas_cli, "DATA_DIR", tmp_path)
    monkeypatch.setattr(atlas_cli, "SQLITE_PATH", sqlite_path)

    result = runner.invoke(app, ["load", "--snapshot-run", run_id])

    assert result.exit_code != 0
    preserved_engine = create_engine(f"sqlite:///{sqlite_path}")
    with preserved_engine.connect() as connection:
        rows = connection.execute(text("SELECT id FROM snapshot_run")).all()
    preserved_engine.dispose()
    assert rows == [("existing-run",)]


def test_adverse_effects_help_lists_candidate_commands() -> None:
    result = runner.invoke(app, ["adverse-effects", "--help"])

    assert result.exit_code == 0
    assert "acquire" in result.output
    assert "list-candidates" in result.output
    assert "promote" in result.output


def test_adverse_effects_help_lists_coverage_report() -> None:
    result = runner.invoke(app, ["adverse-effects", "--help"])

    assert result.exit_code == 0
    assert "coverage-report" in result.output


def test_adverse_effects_help_lists_qa_report() -> None:
    result = runner.invoke(app, ["adverse-effects", "--help"])

    assert result.exit_code == 0
    assert "qa-report" in result.output


def test_discovery_help_lists_qa_report() -> None:
    result = runner.invoke(app, ["discovery", "--help"])

    assert result.exit_code == 0
    assert "qa-report" in result.output


def test_discovery_qa_report_help_mentions_strict_count_mismatches() -> None:
    result = runner.invoke(app, ["discovery", "qa-report", "--help"])

    assert result.exit_code == 0
    assert "record count mismatches" in result.output


def test_discovery_qa_report_writes_markdown_to_stdout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    discovery_root = tmp_path / "discovery"
    run_dir = discovery_root / "2026-05-26T140508Z"
    (run_dir / "raw").mkdir(parents=True)
    (run_dir / "raw" / "pubmed.json").write_text("{}", encoding="utf-8")
    (run_dir / "manifest.json").write_text(
        (
            "{"
            '"run_id":"2026-05-26T140508Z",'
            '"created_at_utc":"2026-05-26T14:05:08Z",'
            '"scope":"Read-only discovery slice",'
            '"status":"review_only",'
            '"curation_changes_made":false,'
            '"sources":[{"source_db":"pubmed","license_or_terms":"pubmed_nlm_terms",'
            '"query":{"endpoint":"esearch"},'
            '"record_count_available":1,"raw_files":["raw/pubmed.json"]}]'
            "}"
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(atlas_cli, "_utc_timestamp", lambda: "2026-05-26T15:00:00Z")

    result = runner.invoke(
        app,
        [
            "discovery",
            "qa-report",
            "--discovery-run",
            "2026-05-26T140508Z",
            "--discovery-root",
            str(discovery_root),
        ],
    )

    assert result.exit_code == 0
    assert result.output.startswith("# Evidence Discovery Run Report\n")
    assert "Generated at: 2026-05-26T15:00:00Z\n" in result.output
    assert "Discovery run: 2026-05-26T140508Z\n" in result.output
    assert "wrote discovery report:" not in result.output


def test_discovery_qa_report_strict_fails_on_missing_followup_reference(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    discovery_root = tmp_path / "discovery"
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    run_dir = discovery_root / "2026-05-26T140508Z"
    (run_dir / "raw").mkdir(parents=True)
    (run_dir / "raw" / "pubmed.json").write_text("{}", encoding="utf-8")
    (run_dir / "manifest.json").write_text(
        (
            "{"
            '"run_id":"2026-05-26T140508Z",'
            '"created_at_utc":"2026-05-26T14:05:08Z",'
            '"scope":"Read-only discovery slice",'
            '"status":"review_only",'
            '"curation_changes_made":true,'
            '"curation_follow_up":{"promoted_claims":["missing-promoted-claim"]},'
            '"sources":[{"source_db":"pubmed","license_or_terms":"pubmed_nlm_terms",'
            '"query":{"endpoint":"esearch"},'
            '"record_count_available":1,"raw_files":["raw/pubmed.json"]}]'
            "}"
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(atlas_cli, "_utc_timestamp", lambda: "2026-05-26T15:00:00Z")

    result = runner.invoke(
        app,
        [
            "discovery",
            "qa-report",
            "--discovery-run",
            "2026-05-26T140508Z",
            "--discovery-root",
            str(discovery_root),
            "--curation-dir",
            str(curation_dir),
            "--strict",
        ],
    )

    assert result.exit_code == 1
    assert "# Evidence Discovery Run Report\n" in result.output
    assert "- missing promoted_claim: missing-promoted-claim\n" in result.output


def test_discovery_qa_report_strict_fails_on_record_count_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    discovery_root = tmp_path / "discovery"
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    run_dir = discovery_root / "2026-05-26T140508Z"
    (run_dir / "raw").mkdir(parents=True)
    (run_dir / "raw" / "pubmed.json").write_text(
        '{"esearchresult":{"count":"2"}}',
        encoding="utf-8",
    )
    (run_dir / "manifest.json").write_text(
        (
            "{"
            '"run_id":"2026-05-26T140508Z",'
            '"created_at_utc":"2026-05-26T14:05:08Z",'
            '"scope":"Read-only discovery slice",'
            '"status":"review_only",'
            '"curation_changes_made":false,'
            '"sources":[{"source_db":"pubmed","license_or_terms":"pubmed_nlm_terms",'
            '"query":{"endpoint":"esearch"},'
            '"record_count_available":1,"raw_files":["raw/pubmed.json"]}]'
            "}"
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(atlas_cli, "_utc_timestamp", lambda: "2026-05-26T15:00:00Z")

    result = runner.invoke(
        app,
        [
            "discovery",
            "qa-report",
            "--discovery-run",
            "2026-05-26T140508Z",
            "--discovery-root",
            str(discovery_root),
            "--curation-dir",
            str(curation_dir),
            "--strict",
        ],
    )

    assert result.exit_code == 1
    assert "- mismatch pubmed: expected=1 observed=2 raw_file=raw/pubmed.json\n" in result.output


def test_discovery_qa_report_strict_allows_unchecked_record_count(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    discovery_root = tmp_path / "discovery"
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    run_dir = discovery_root / "2026-05-26T140508Z"
    (run_dir / "raw").mkdir(parents=True)
    (run_dir / "raw" / "pubmed.json").write_text("{bad json", encoding="utf-8")
    (run_dir / "manifest.json").write_text(
        (
            "{"
            '"run_id":"2026-05-26T140508Z",'
            '"created_at_utc":"2026-05-26T14:05:08Z",'
            '"scope":"Read-only discovery slice",'
            '"status":"review_only",'
            '"curation_changes_made":false,'
            '"sources":[{"source_db":"pubmed","license_or_terms":"pubmed_nlm_terms",'
            '"query":{"endpoint":"esearch"},'
            '"record_count_available":1,"raw_files":["raw/pubmed.json"]}]'
            "}"
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(atlas_cli, "_utc_timestamp", lambda: "2026-05-26T15:00:00Z")

    result = runner.invoke(
        app,
        [
            "discovery",
            "qa-report",
            "--discovery-run",
            "2026-05-26T140508Z",
            "--discovery-root",
            str(discovery_root),
            "--curation-dir",
            str(curation_dir),
            "--strict",
        ],
    )

    assert result.exit_code == 0
    assert "- not checked pubmed: expected=1; no count-bearing raw JSON file\n" in result.output


def test_adverse_effects_coverage_report_writes_markdown_to_stdout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    monkeypatch.setattr(atlas_cli, "_utc_timestamp", lambda: "2026-05-24T12:00:00Z")

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "coverage-report",
            "--curation-dir",
            str(curation_dir),
        ],
    )

    assert result.exit_code == 0
    assert result.output.startswith("# Adverse-Effect Coverage Report\n")
    assert "Generated at: 2026-05-24T12:00:00Z\n" in result.output
    assert f"Curation directory: {curation_dir}\n" in result.output
    assert "- Compounds with plasticity claims: 5\n" in result.output
    assert "wrote coverage report:" not in result.output


def test_adverse_effects_coverage_report_writes_markdown_to_output_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curation_dir = tmp_path / "curation"
    output_path = tmp_path / "reports" / "coverage.md"
    shutil.copytree(Path("curation"), curation_dir)
    monkeypatch.setattr(atlas_cli, "_utc_timestamp", lambda: "2026-05-24T12:00:00Z")

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "coverage-report",
            "--curation-dir",
            str(curation_dir),
            "--output",
            str(output_path),
        ],
    )

    assert result.exit_code == 0
    assert result.output == f"wrote coverage report: {output_path}\n"
    written = output_path.read_text(encoding="utf-8")
    assert written.startswith("# Adverse-Effect Coverage Report\n")
    assert "Generated at: 2026-05-24T12:00:00Z\n" in written
    assert "# Adverse-Effect Coverage Report" not in result.output


def test_adverse_effects_coverage_report_accepts_explicit_curation_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curation_dir = tmp_path / "custom-curation"
    shutil.copytree(Path("curation"), curation_dir)
    monkeypatch.setattr(atlas_cli, "_utc_timestamp", lambda: "2026-05-24T12:00:00Z")

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "coverage-report",
            "--curation-dir",
            str(curation_dir),
        ],
    )

    assert result.exit_code == 0
    assert f"Curation directory: {curation_dir}\n" in result.output


def _prepare_qa_candidate_run(tmp_path: Path) -> tuple[Path, Path]:
    curation_dir = tmp_path / "curation"
    candidate_dir = tmp_path / "candidates"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-24T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=candidate_dir,
        curation_dir=curation_dir,
        retrieved_at="2026-05-24T120000Z",
    )
    return candidate_dir, curation_dir


def test_adverse_effects_qa_report_writes_markdown_to_stdout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    candidate_dir, curation_dir = _prepare_qa_candidate_run(tmp_path)
    monkeypatch.setattr(atlas_cli, "_utc_timestamp", lambda: "2026-05-24T12:30:00Z")

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "qa-report",
            "--candidate-run",
            "2026-05-24T120000Z",
            "--candidate-root",
            str(candidate_dir),
            "--curation-dir",
            str(curation_dir),
        ],
    )

    assert result.exit_code == 0
    assert result.output.startswith("# Adverse-Effect Candidate-Run QA Report\n")
    assert "Generated at: 2026-05-24T12:30:00Z\n" in result.output
    assert "Candidate run: 2026-05-24T120000Z\n" in result.output
    assert f"Candidate root: {candidate_dir}\n" in result.output
    assert f"Curation directory: {curation_dir}\n" in result.output
    assert "wrote QA report:" not in result.output


def test_adverse_effects_qa_report_writes_markdown_to_output_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    candidate_dir, curation_dir = _prepare_qa_candidate_run(tmp_path)
    output_path = tmp_path / "reports" / "qa" / "candidate-run.md"
    monkeypatch.setattr(atlas_cli, "_utc_timestamp", lambda: "2026-05-24T12:30:00Z")

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "qa-report",
            "--candidate-run",
            "2026-05-24T120000Z",
            "--candidate-root",
            str(candidate_dir),
            "--curation-dir",
            str(curation_dir),
            "--output",
            str(output_path),
        ],
    )

    assert result.exit_code == 0
    assert result.output == f"wrote QA report: {output_path}\n"
    written = output_path.read_text(encoding="utf-8")
    assert written.startswith("# Adverse-Effect Candidate-Run QA Report\n")
    assert "Generated at: 2026-05-24T12:30:00Z\n" in written
    assert "# Adverse-Effect Candidate-Run QA Report" not in result.output


def test_adverse_effects_qa_report_missing_run_reports_candidate_run_error(
    tmp_path: Path,
) -> None:
    candidate_dir, curation_dir = _prepare_qa_candidate_run(tmp_path)
    missing_run_id = "2026-05-24T130000Z"

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "qa-report",
            "--candidate-run",
            missing_run_id,
            "--candidate-root",
            str(candidate_dir),
            "--curation-dir",
            str(curation_dir),
        ],
    )

    assert result.exit_code != 0
    assert_in_output("--candidate-run", result.output)
    assert_in_output(missing_run_id, result.output)


def test_adverse_effects_qa_report_invalid_run_id_reports_candidate_run_error(
    tmp_path: Path,
) -> None:
    candidate_dir, curation_dir = _prepare_qa_candidate_run(tmp_path)

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "qa-report",
            "--candidate-run",
            "foo:bar",
            "--candidate-root",
            str(candidate_dir),
            "--curation-dir",
            str(curation_dir),
        ],
    )

    assert result.exit_code != 0
    assert_in_output("--candidate-run", result.output)
    assert in_output("foo:bar", result.output) or in_output("unsafe", result.output)
    assert "Traceback" not in result.output


def test_adverse_effects_qa_report_missing_curation_file_reports_curation_dir(
    tmp_path: Path,
) -> None:
    candidate_dir, curation_dir = _prepare_qa_candidate_run(tmp_path)
    manifest, candidates = read_candidate_run(candidate_dir, "2026-05-24T120000Z")
    for candidate in candidates:
        candidate.review.decision = ReviewDecision.accept
        candidate.review.reviewer = "Recorded Reviewer <reviewer@example.org>"
        candidate.review.reviewed_at = "2026-05-24T123000Z"
    write_candidate_run(candidate_dir, manifest, candidates)
    missing_path = curation_dir / "safety_flags.yaml"
    missing_path.unlink()

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "qa-report",
            "--candidate-run",
            "2026-05-24T120000Z",
            "--candidate-root",
            str(candidate_dir),
            "--curation-dir",
            str(curation_dir),
        ],
    )

    assert result.exit_code != 0
    assert_in_output("--curation-dir", result.output)
    assert_not_in_output("--candidate-run", result.output)
    assert_in_output("safety_flags.yaml", result.output)


def test_adverse_effects_qa_report_pending_only_missing_curation_file_reports_curation_dir(
    tmp_path: Path,
) -> None:
    candidate_dir, curation_dir = _prepare_qa_candidate_run(tmp_path)
    missing_path = curation_dir / "safety_flags.yaml"
    missing_path.unlink()

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "qa-report",
            "--candidate-run",
            "2026-05-24T120000Z",
            "--candidate-root",
            str(candidate_dir),
            "--curation-dir",
            str(curation_dir),
        ],
    )

    assert result.exit_code != 0
    assert_in_output("--curation-dir", result.output)
    assert_not_in_output("--candidate-run", result.output)
    assert_in_output("safety_flags.yaml", result.output)


def test_adverse_effects_qa_report_malformed_curation_file_reports_curation_dir(
    tmp_path: Path,
) -> None:
    candidate_dir, curation_dir = _prepare_qa_candidate_run(tmp_path)
    (curation_dir / "safety_flags.yaml").write_text("safety_flags: [\n", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "qa-report",
            "--candidate-run",
            "2026-05-24T120000Z",
            "--candidate-root",
            str(candidate_dir),
            "--curation-dir",
            str(curation_dir),
        ],
    )

    assert result.exit_code != 0
    assert_in_output("--curation-dir", result.output)
    assert in_output("safety_flags.yaml", result.output) or in_output("expected", result.output)
    assert "Traceback" not in result.output
    assert_not_in_output("--candidate-run", result.output)


def test_adverse_effects_qa_report_default_candidate_root_missing_run_error() -> None:
    missing_run_id = "2026-05-24T130000Z"

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "qa-report",
            "--candidate-run",
            missing_run_id,
        ],
    )

    assert result.exit_code != 0
    assert_in_output("--candidate-run", result.output)
    assert_in_output(missing_run_id, result.output)


def test_utc_timestamp_uses_second_precision_z_suffix() -> None:
    timestamp = atlas_cli._utc_timestamp()

    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", timestamp)


def test_adverse_effects_acquire_and_list_candidates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(atlas_cli, "CANDIDATE_DIR", tmp_path / "candidates")
    monkeypatch.setattr(atlas_cli, "CURATION_DIR", Path("curation"))

    acquire = runner.invoke(
        app,
        [
            "adverse-effects",
            "acquire",
            "--source",
            "dailymed",
            "--run-id",
            "2026-05-23T120000Z",
            "--input",
            "tests/fixtures/dailymed/trazodone-label.json",
            "--retrieved-at",
            "2026-05-23T120000Z",
        ],
    )
    listed = runner.invoke(
        app,
        ["adverse-effects", "list-candidates", "--candidate-run", "2026-05-23T120000Z"],
    )

    assert acquire.exit_code == 0
    assert "candidates=1" in acquire.output
    assert listed.exit_code == 0
    assert "labile blood pressure" in listed.output


def test_adverse_effects_promote_requires_identity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(atlas_cli, "CANDIDATE_DIR", tmp_path / "candidates")
    monkeypatch.setattr(atlas_cli, "CURATION_DIR", Path("curation"))
    monkeypatch.setattr(atlas_cli, "_git_identity", lambda: None)

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "promote",
            "--candidate-run",
            "2026-05-23T120000Z",
            "--promoted-at",
            "2026-05-23T124500Z",
        ],
    )

    assert result.exit_code != 0
    assert_in_output("promoter identity", result.output)


def test_adverse_effects_promote_preserves_candidate_reviewer_without_cli_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curation_dir = tmp_path / "curation"
    candidate_dir = tmp_path / "candidates"
    shutil.copytree(Path("curation"), curation_dir)
    (curation_dir / "adverse_effects.yaml").write_text("[]\n", encoding="utf-8")
    acquire_candidates_from_file(
        source="dailymed",
        run_id="2026-05-23T120000Z",
        input_path=Path("tests/fixtures/dailymed/trazodone-label.json"),
        candidate_root=candidate_dir,
        curation_dir=curation_dir,
        retrieved_at="2026-05-23T120000Z",
    )
    manifest, candidates = read_candidate_run(candidate_dir, "2026-05-23T120000Z")
    for candidate in candidates:
        candidate.review.decision = ReviewDecision.accept
        candidate.review.reviewer = "Recorded Reviewer <reviewer@example.org>"
        candidate.review.reviewed_at = "2026-05-23T123000Z"
    write_candidate_run(candidate_dir, manifest, candidates)
    monkeypatch.setattr(atlas_cli, "CANDIDATE_DIR", candidate_dir)
    monkeypatch.setattr(atlas_cli, "CURATION_DIR", curation_dir)
    monkeypatch.setattr(atlas_cli, "_git_identity", lambda: "Git User <git@example.org>")

    result = runner.invoke(
        app,
        [
            "adverse-effects",
            "promote",
            "--candidate-run",
            "2026-05-23T120000Z",
            "--promoted-at",
            "2026-05-23T124500Z",
        ],
    )

    report_path = candidate_dir / "2026-05-23T120000Z" / "promotion-report.yaml"
    report_data = yaml.safe_load(report_path.read_text(encoding="utf-8"))
    assert result.exit_code == 0
    assert report_data["promoter"] == "Git User <git@example.org>"
    assert report_data["reviewer"] == "Recorded Reviewer <reviewer@example.org>"


def test_in_output_reconstitutes_panel_wrapped_text() -> None:
    # Simulate a Rich error panel that wrapped a long path across bordered lines:
    # the filename "safety_flags.yaml" is split by a border char + newline + padding.
    wrapped = (
        "\x1b[31m╭─ Error ─────────────────────╮\x1b[0m\n"
        "\x1b[31m│\x1b[0m Missing curation file /tmp/x/curation/safety_flags.ya \x1b[31m│\x1b[0m\n"
        "\x1b[31m│\x1b[0m ml                                                    \x1b[31m│\x1b[0m\n"
        "\x1b[31m╰──────────────────────╯\x1b[0m\n"
    )
    assert in_output("safety_flags.yaml", wrapped)
    assert not in_output("nonexistent.yaml", wrapped)
