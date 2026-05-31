import json

import pytest
from typer.testing import CliRunner

from atlas.__main__ import app
from atlas.config import SNAPSHOT_RUN_ID
from atlas.constants import SourceDb
from atlas.ingest.base import ingest_fixtures
from atlas.schemas import SnapshotManifestSchema
from atlas.snapshots import SnapshotValidationError, validate_promoted_snapshot, write_manifest


runner = CliRunner()


def test_ingest_writes_promoted_manifests(tmp_path, monkeypatch):
    monkeypatch.setattr("atlas.config.SNAPSHOT_DIR", tmp_path / "snapshots")
    result = runner.invoke(app, ["ingest", "--source", "all", "--run-id", SNAPSHOT_RUN_ID])
    assert result.exit_code == 0
    manifest = tmp_path / "snapshots" / "chembl" / SNAPSHOT_RUN_ID / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["status"] == "promoted"
    assert data["record_count"] == 2
    assert data["query_parameters"] == {"fixture": "chembl/mirtazapine.json"}
    assert data["retrieval_timestamp"] == SNAPSHOT_RUN_ID
    assert data["generated_files"] == [f"chembl/{SNAPSHOT_RUN_ID}/mirtazapine.json"]


def test_validate_snapshot_rejects_missing_manifest(tmp_path):
    with pytest.raises(SnapshotValidationError):
        validate_promoted_snapshot(tmp_path, SNAPSHOT_RUN_ID, sources=[SourceDb.chembl])


def test_ingest_rejects_traversal_run_id_without_writing_outside_snapshot_root(
    tmp_path, monkeypatch
):
    snapshot_root = tmp_path / "snapshots"
    monkeypatch.setattr("atlas.config.SNAPSHOT_DIR", snapshot_root)

    with pytest.raises(SnapshotValidationError):
        ingest_fixtures("chembl", "../../escaped-run")

    assert not (tmp_path / "escaped-run").exists()
    assert not (tmp_path / "mirtazapine.json").exists()


def test_validate_snapshot_rejects_traversal_generated_file_even_if_it_exists(tmp_path):
    snapshot_root = tmp_path / "snapshots"
    escaped_file = tmp_path / "outside.txt"
    escaped_file.write_text("outside", encoding="utf-8")
    manifest_dir = snapshot_root / SourceDb.chembl.value / SNAPSHOT_RUN_ID
    manifest_dir.mkdir(parents=True)
    manifest = SnapshotManifestSchema(
        snapshot_run_id=SNAPSHOT_RUN_ID,
        source=SourceDb.chembl,
        query_parameters={"fixture": "chembl/mirtazapine.json"},
        retrieval_timestamp=SNAPSHOT_RUN_ID,
        source_version="fixture",
        status="promoted",
        record_count=1,
        generated_files=["../outside.txt"],
    )
    (manifest_dir / "manifest.json").write_text(
        json.dumps(manifest.to_json_dict(), indent=2, sort_keys=True),
        encoding="utf-8",
    )

    with pytest.raises(SnapshotValidationError):
        validate_promoted_snapshot(snapshot_root, SNAPSHOT_RUN_ID, sources=[SourceDb.chembl])


def test_write_manifest_rejects_cross_source_generated_file(tmp_path):
    with pytest.raises(SnapshotValidationError):
        write_manifest(
            snapshot_root=tmp_path / "snapshots",
            source=SourceDb.chembl,
            snapshot_run_id=SNAPSHOT_RUN_ID,
            generated_files=[f"pubmed/{SNAPSHOT_RUN_ID}/fluoxetine.xml"],
            record_count=1,
            query_parameters={"fixture": "chembl/mirtazapine.json"},
            retrieval_timestamp=SNAPSHOT_RUN_ID,
        )


def test_validate_snapshot_rejects_mismatched_manifest_metadata(tmp_path):
    snapshot_root = tmp_path / "snapshots"
    manifest_dir = snapshot_root / SourceDb.chembl.value / SNAPSHOT_RUN_ID
    manifest_dir.mkdir(parents=True)
    manifest = SnapshotManifestSchema(
        snapshot_run_id="2026-05-22T160000Z",
        source=SourceDb.pubmed,
        query_parameters={"fixture": "chembl/mirtazapine.json"},
        retrieval_timestamp=SNAPSHOT_RUN_ID,
        source_version="fixture",
        status="promoted",
        record_count=0,
        generated_files=[],
    )
    (manifest_dir / "manifest.json").write_text(
        json.dumps(manifest.to_json_dict(), indent=2, sort_keys=True),
        encoding="utf-8",
    )

    with pytest.raises(SnapshotValidationError):
        validate_promoted_snapshot(snapshot_root, SNAPSHOT_RUN_ID, sources=[SourceDb.chembl])


def test_validate_snapshot_rejects_wrong_source_generated_file_even_if_it_exists(tmp_path):
    snapshot_root = tmp_path / "snapshots"
    wrong_source_file = snapshot_root / SourceDb.pubmed.value / SNAPSHOT_RUN_ID / "fluoxetine.xml"
    wrong_source_file.parent.mkdir(parents=True)
    wrong_source_file.write_text("<PubmedArticleSet />", encoding="utf-8")
    manifest_dir = snapshot_root / SourceDb.chembl.value / SNAPSHOT_RUN_ID
    manifest_dir.mkdir(parents=True)
    manifest = SnapshotManifestSchema(
        snapshot_run_id=SNAPSHOT_RUN_ID,
        source=SourceDb.chembl,
        query_parameters={"fixture": "chembl/mirtazapine.json"},
        retrieval_timestamp=SNAPSHOT_RUN_ID,
        source_version="fixture",
        status="promoted",
        record_count=1,
        generated_files=[f"pubmed/{SNAPSHOT_RUN_ID}/fluoxetine.xml"],
    )
    (manifest_dir / "manifest.json").write_text(
        json.dumps(manifest.to_json_dict(), indent=2, sort_keys=True),
        encoding="utf-8",
    )

    with pytest.raises(SnapshotValidationError):
        validate_promoted_snapshot(snapshot_root, SNAPSHOT_RUN_ID, sources=[SourceDb.chembl])


def test_ingest_rejects_windows_unsafe_run_id_before_creating_directory(tmp_path, monkeypatch):
    snapshot_root = tmp_path / "snapshots"
    monkeypatch.setattr("atlas.config.SNAPSHOT_DIR", snapshot_root)

    with pytest.raises(SnapshotValidationError):
        ingest_fixtures("chembl", "foo:bar")

    assert not (snapshot_root / SourceDb.chembl.value / "foo:bar").exists()
