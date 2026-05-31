import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator

from atlas.constants import LicenseOrTerms, SourceDb
from atlas.curation import load_curation
from atlas.snapshots import validate_safe_snapshot_run_id


class DiscoveryBaseModel(BaseModel):
    def to_json_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)


class DiscoverySource(DiscoveryBaseModel):
    source_db: SourceDb
    license_or_terms: LicenseOrTerms
    query: dict[str, Any] = Field(default_factory=dict)
    record_count_available: int
    raw_files: list[str] = Field(default_factory=list)


class DiscoveryCurationFollowUp(DiscoveryBaseModel):
    promoted_search_terms: list[str] = Field(default_factory=list)
    promoted_clinical_programs: list[str] = Field(default_factory=list)
    promoted_claims: list[str] = Field(default_factory=list)
    notes: str | None = None


class DiscoveryManifest(DiscoveryBaseModel):
    run_id: str
    created_at_utc: str
    scope: str
    status: str
    curation_changes_made: bool = False
    curation_follow_up: DiscoveryCurationFollowUp | None = None
    sources: list[DiscoverySource]

    @model_validator(mode="after")
    def validate_run_id(self) -> "DiscoveryManifest":
        validate_safe_snapshot_run_id(self.run_id)
        return self

    @model_validator(mode="after")
    def validate_sources_present(self) -> "DiscoveryManifest":
        if not self.sources:
            raise ValueError("DiscoveryManifest requires at least one source")
        return self


@dataclass(frozen=True)
class DiscoveryRun:
    run_dir: Path
    manifest_path: Path
    manifest: DiscoveryManifest


@dataclass(frozen=True)
class RawFileStatus:
    relative_path: str
    absolute_path: Path
    exists: bool


@dataclass(frozen=True)
class CurationFollowUpReferenceStatus:
    reference_kind: str
    reference_id: str
    exists: bool


@dataclass(frozen=True)
class SourceRecordCountStatus:
    source_db: str
    expected_count: int
    observed_count: int | None
    raw_file: str | None
    matches: bool | None


def discovery_run_dir(discovery_root: Path, run_id: str) -> Path:
    return discovery_root / validate_safe_snapshot_run_id(run_id)


def read_discovery_run(discovery_root: Path, run_id: str) -> DiscoveryRun:
    run_dir = discovery_run_dir(discovery_root, run_id)
    manifest_path = run_dir / "manifest.json"
    manifest = DiscoveryManifest.model_validate(
        json.loads(manifest_path.read_text(encoding="utf-8"))
    )
    return DiscoveryRun(run_dir=run_dir, manifest_path=manifest_path, manifest=manifest)


def raw_file_statuses(run: DiscoveryRun) -> list[RawFileStatus]:
    statuses: list[RawFileStatus] = []
    for source in run.manifest.sources:
        for raw_file in source.raw_files:
            raw_path = _resolve_run_file(run.run_dir, raw_file)
            statuses.append(
                RawFileStatus(
                    relative_path=raw_file,
                    absolute_path=raw_path,
                    exists=raw_path.exists(),
                )
            )
    return statuses


def curation_follow_up_reference_statuses(
    run: DiscoveryRun, curation_dir: Path
) -> list[CurationFollowUpReferenceStatus]:
    follow_up = run.manifest.curation_follow_up
    if follow_up is None:
        return []

    curation = load_curation(curation_dir)
    known_ids = {
        "promoted_search_term": {item.id for item in curation.search_terms},
        "promoted_clinical_program": {item.id for item in curation.clinical_programs},
        "promoted_claim": {item.id for item in curation.plasticity_claims},
    }
    requested = [
        ("promoted_search_term", follow_up.promoted_search_terms),
        ("promoted_clinical_program", follow_up.promoted_clinical_programs),
        ("promoted_claim", follow_up.promoted_claims),
    ]
    return [
        CurationFollowUpReferenceStatus(
            reference_kind=reference_kind,
            reference_id=reference_id,
            exists=reference_id in known_ids[reference_kind],
        )
        for reference_kind, reference_ids in requested
        for reference_id in reference_ids
        if reference_id
    ]


def source_record_count_statuses(run: DiscoveryRun) -> list[SourceRecordCountStatus]:
    statuses: list[SourceRecordCountStatus] = []
    for source in run.manifest.sources:
        observed_count: int | None = None
        count_raw_file: str | None = None
        for raw_file in source.raw_files:
            raw_path = _resolve_run_file(run.run_dir, raw_file)
            if not raw_path.exists() or raw_path.suffix.casefold() != ".json":
                continue
            observed_count = _extract_json_record_count(raw_path)
            if observed_count is not None:
                count_raw_file = raw_file
                # One source status reports the manifest-level count once.
                break
        statuses.append(
            SourceRecordCountStatus(
                source_db=source.source_db.value,
                expected_count=source.record_count_available,
                observed_count=observed_count,
                raw_file=count_raw_file,
                matches=(
                    None
                    if observed_count is None
                    else observed_count == source.record_count_available
                ),
            )
        )
    return statuses


def render_discovery_run_report(
    *,
    discovery_root: Path,
    run_id: str,
    curation_dir: Path | None = None,
    generated_at: str,
) -> str:
    run = read_discovery_run(discovery_root, run_id)
    manifest = run.manifest
    statuses = raw_file_statuses(run)
    count_statuses = source_record_count_statuses(run)
    present = [status for status in statuses if status.exists]
    missing = [status for status in statuses if not status.exists]
    follow_up_references = (
        curation_follow_up_reference_statuses(run, curation_dir)
        if curation_dir is not None
        else None
    )
    lines = [
        "# Evidence Discovery Run Report",
        "",
        f"Generated at: {generated_at}",
        f"Discovery root: {discovery_root}",
        f"Discovery run: {manifest.run_id}",
        f"Run directory: {run.run_dir}",
        f"Manifest: {run.manifest_path}",
        f"Created at: {manifest.created_at_utc}",
        f"Status: {manifest.status}",
        f"Scope: {manifest.scope}",
        "",
        "## Summary",
        "",
        f"- Sources: {len(manifest.sources)}",
        f"- Raw files referenced: {len(statuses)}",
        f"- Raw files present: {len(present)}",
        f"- Raw files missing: {len(missing)}",
        f"- Total records available: {sum(source.record_count_available for source in manifest.sources)}",
        f"- Curation changes made: {_yes_no(manifest.curation_changes_made)}",
        "",
        "## Sources",
        "",
        *_source_lines(manifest.sources),
        "",
        "## Source Record Count Check",
        "",
        *_source_record_count_lines(count_statuses),
        "",
        "## Curation Follow-Up",
        "",
        *_curation_follow_up_lines(manifest.curation_follow_up),
        "",
        "## Curation Follow-Up Reference Check",
        "",
        *_curation_follow_up_reference_lines(follow_up_references),
        "",
        "## Raw File Check",
        "",
        *_raw_file_lines(statuses),
        "",
        "## Interpretation Guardrails",
        "",
        (
            "Discovery records are source-review candidates only. They are not efficacy, "
            "safety, dosing, treatment, procurement, or compound-ranking guidance."
        ),
    ]
    return "\n".join(lines) + "\n"


def _source_lines(sources: list[DiscoverySource]) -> list[str]:
    return [
        f"- {source.source_db.value}: records={source.record_count_available}; "
        f"license_or_terms={source.license_or_terms.value}; raw_files={len(source.raw_files)}"
        for source in sources
    ] or ["- none"]


def _source_record_count_lines(statuses: list[SourceRecordCountStatus]) -> list[str]:
    if not statuses:
        return ["- none"]
    lines: list[str] = []
    for status in statuses:
        if status.matches is None:
            lines.append(
                f"- not checked {status.source_db}: expected={status.expected_count}; "
                "no count-bearing raw JSON file"
            )
            continue
        prefix = "matched" if status.matches else "mismatch"
        lines.append(
            f"- {prefix} {status.source_db}: expected={status.expected_count} "
            f"observed={status.observed_count} raw_file={status.raw_file}"
        )
    return lines


def _curation_follow_up_lines(follow_up: DiscoveryCurationFollowUp | None) -> list[str]:
    if follow_up is None:
        return [
            "- Promoted search terms: none",
            "- Promoted clinical programs: none",
            "- Promoted claims: none",
            "- Notes: none",
        ]
    return [
        f"- Promoted search terms: {_csv(follow_up.promoted_search_terms)}",
        f"- Promoted clinical programs: {_csv(follow_up.promoted_clinical_programs)}",
        f"- Promoted claims: {_csv(follow_up.promoted_claims)}",
        f"- Notes: {follow_up.notes or 'none'}",
    ]


def _curation_follow_up_reference_lines(
    statuses: list[CurationFollowUpReferenceStatus] | None,
) -> list[str]:
    if statuses is None:
        return ["- not checked: curation directory not provided"]
    return [
        f"- {'present' if status.exists else 'missing'} "
        f"{status.reference_kind}: {status.reference_id}"
        for status in statuses
    ] or ["- none"]


def _raw_file_lines(statuses: list[RawFileStatus]) -> list[str]:
    return [
        f"- {'present' if status.exists else 'missing'}: {status.relative_path}"
        for status in statuses
    ] or ["- none"]


def _resolve_run_file(run_dir: Path, raw_file: str) -> Path:
    candidate = (run_dir / raw_file).resolve()
    candidate.relative_to(run_dir.resolve())
    return candidate


def _extract_json_record_count(raw_path: Path) -> int | None:
    try:
        data = json.loads(raw_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    esearch_result = data.get("esearchresult")
    if isinstance(esearch_result, dict):
        count = esearch_result.get("count")
        if isinstance(count, int):
            return count
        if isinstance(count, str) and count.isdigit():
            return int(count)
    total_count = data.get("totalCount")
    if isinstance(total_count, int):
        return total_count
    if isinstance(total_count, str) and total_count.isdigit():
        return int(total_count)
    studies = data.get("studies")
    if isinstance(studies, list):
        return len(studies)
    return None


def _csv(values: Iterable[str]) -> str:
    rendered = sorted({value for value in values if value})
    return ", ".join(rendered) if rendered else "none"


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"
