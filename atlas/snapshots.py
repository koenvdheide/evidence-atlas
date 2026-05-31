import json
import re
from pathlib import Path

from pydantic import ValidationError

from atlas.constants import SourceDb
from atlas.schemas import SnapshotManifestSchema


class SnapshotValidationError(ValueError):
    pass


SNAPSHOT_RUN_ID_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{6}Z")


def validate_safe_snapshot_run_id(snapshot_run_id: str) -> str:
    run_path = Path(snapshot_run_id)
    if (
        not snapshot_run_id
        or run_path.is_absolute()
        or snapshot_run_id in {".", ".."}
        or len(run_path.parts) != 1
        or "/" in snapshot_run_id
        or "\\" in snapshot_run_id
        or SNAPSHOT_RUN_ID_PATTERN.fullmatch(snapshot_run_id) is None
    ):
        raise SnapshotValidationError(f"unsafe snapshot run id: {snapshot_run_id!r}")
    return snapshot_run_id


def resolve_generated_file(
    snapshot_root: Path, source: SourceDb, snapshot_run_id: str, generated_file: str
) -> Path:
    snapshot_run_id = validate_safe_snapshot_run_id(snapshot_run_id)
    relative_path = Path(generated_file)
    if relative_path.is_absolute():
        raise SnapshotValidationError(f"generated file must be relative: {generated_file!r}")
    if any(part in {".", ".."} for part in relative_path.parts):
        raise SnapshotValidationError(f"unsafe generated file path: {generated_file!r}")

    expected_root = (snapshot_root / source.value / snapshot_run_id).resolve()
    resolved_path = (snapshot_root / relative_path).resolve()
    try:
        resolved_path.relative_to(expected_root)
    except ValueError as exc:
        raise SnapshotValidationError(
            f"generated file escapes source snapshot directory: {generated_file!r}"
        ) from exc
    return resolved_path


def write_manifest(
    snapshot_root: Path,
    source: SourceDb,
    snapshot_run_id: str,
    generated_files: list[str],
    record_count: int,
    query_parameters: dict[str, str],
    retrieval_timestamp: str,
    source_version: str = "fixture",
) -> SnapshotManifestSchema:
    snapshot_run_id = validate_safe_snapshot_run_id(snapshot_run_id)
    for generated_file in generated_files:
        resolve_generated_file(snapshot_root, source, snapshot_run_id, generated_file)

    manifest = SnapshotManifestSchema(
        snapshot_run_id=snapshot_run_id,
        source=source,
        query_parameters=query_parameters,
        retrieval_timestamp=retrieval_timestamp,
        source_version=source_version,
        status="promoted",
        record_count=record_count,
        generated_files=generated_files,
    )

    manifest_path = snapshot_root / source.value / snapshot_run_id / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest.to_json_dict(), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return manifest


def validate_promoted_snapshot(
    snapshot_root: Path, snapshot_run_id: str, sources: list[SourceDb]
) -> list[SnapshotManifestSchema]:
    snapshot_run_id = validate_safe_snapshot_run_id(snapshot_run_id)
    manifests: list[SnapshotManifestSchema] = []
    for source in sources:
        manifest_path = snapshot_root / source.value / snapshot_run_id / "manifest.json"
        if not manifest_path.exists():
            raise SnapshotValidationError(f"missing manifest: {manifest_path}")

        try:
            manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = SnapshotManifestSchema.model_validate(manifest_data)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise SnapshotValidationError(f"invalid manifest: {manifest_path}") from exc

        if manifest.source != source:
            raise SnapshotValidationError(
                f"manifest source mismatch for {manifest_path}: {manifest.source}"
            )
        if manifest.snapshot_run_id != snapshot_run_id:
            raise SnapshotValidationError(
                "manifest snapshot_run_id mismatch for "
                f"{manifest_path}: {manifest.snapshot_run_id}"
            )
        if manifest.status != "promoted":
            raise SnapshotValidationError(
                f"snapshot is not promoted for {source.value}: {manifest.status}"
            )

        missing_files = []
        for generated_file in manifest.generated_files:
            generated_path = resolve_generated_file(
                snapshot_root, source, snapshot_run_id, generated_file
            )
            if not generated_path.exists():
                missing_files.append(generated_file)
        if missing_files:
            raise SnapshotValidationError(
                f"snapshot missing generated files for {source.value}: {missing_files}"
            )

        manifests.append(manifest)

    return manifests
