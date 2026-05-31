from pathlib import Path

import yaml  # type: ignore[import-untyped]

from atlas.adverse_effect_candidates.models import (
    AdverseEffectCandidate,
    CandidateManifest,
)
from atlas.snapshots import validate_safe_snapshot_run_id


def candidate_run_dir(candidate_root: Path, run_id: str) -> Path:
    return candidate_root / validate_safe_snapshot_run_id(run_id)


def write_candidate_run(
    candidate_root: Path,
    manifest: CandidateManifest,
    candidates: list[AdverseEffectCandidate],
) -> None:
    run_dir = candidate_run_dir(candidate_root, manifest.run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "manifest.yaml").write_text(
        yaml.safe_dump(manifest.to_json_dict(), sort_keys=False),
        encoding="utf-8",
    )
    candidates_path = run_dir / f"{manifest.source_kind.value}.candidates.yaml"
    if not candidates:
        candidates_path.unlink(missing_ok=True)
        return
    (run_dir / f"{manifest.source_kind.value}.candidates.yaml").write_text(
        yaml.safe_dump([candidate.to_json_dict() for candidate in candidates], sort_keys=False),
        encoding="utf-8",
    )


def read_candidate_run(
    candidate_root: Path,
    run_id: str,
) -> tuple[CandidateManifest, list[AdverseEffectCandidate]]:
    run_dir = candidate_run_dir(candidate_root, run_id)
    manifest_data = yaml.safe_load((run_dir / "manifest.yaml").read_text(encoding="utf-8"))
    manifest = CandidateManifest.model_validate(manifest_data)
    candidates_path = run_dir / f"{manifest.source_kind.value}.candidates.yaml"
    if not candidates_path.exists():
        return manifest, []
    candidate_data = yaml.safe_load(candidates_path.read_text(encoding="utf-8")) or []
    return manifest, [AdverseEffectCandidate.model_validate(item) for item in candidate_data]
