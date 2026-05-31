import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import typer
import yaml  # type: ignore[import-untyped]
from pydantic import ValidationError

from atlas.adverse_effect_candidates.acquire import (
    acquire_candidates_from_file,
    list_candidate_summaries,
)
from atlas.adverse_effect_candidates.io import candidate_run_dir
from atlas.adverse_effect_candidates.promote import promote_candidate_run
from atlas.adverse_effect_candidate_qa import render_candidate_run_qa_report
from atlas.adverse_effect_coverage import render_adverse_effect_coverage_report
from atlas.config import (
    CANDIDATE_DIR,
    CURATION_DIR,
    DATA_DIR,
    DISCOVERY_DIR,
    SNAPSHOT_DIR,
    SNAPSHOT_RUN_ID,
    SQLITE_PATH,
)
from atlas.curation import load_curation
from atlas.db import create_atlas_engine
from atlas.discovery_runs import (
    curation_follow_up_reference_statuses,
    discovery_run_dir,
    raw_file_statuses,
    read_discovery_run,
    render_discovery_run_report,
    source_record_count_statuses,
)
from atlas.ingest.base import ingest_fixtures
from atlas.load import REQUIRED_SOURCES, load_snapshot
from atlas.models import Base
from atlas.snapshots import SnapshotValidationError, validate_promoted_snapshot

app = typer.Typer(no_args_is_help=True)
adverse_effects_app = typer.Typer(no_args_is_help=True)
discovery_app = typer.Typer(no_args_is_help=True)
app.add_typer(adverse_effects_app, name="adverse-effects")
app.add_typer(discovery_app, name="discovery")


@app.command()
def ingest(
    source: str = typer.Option("all", help="Source: all, chembl, clinicaltrials, pubmed, opentargets"),
    run_id: str = typer.Option(SNAPSHOT_RUN_ID, help="Windows-safe UTC run ID"),
) -> None:
    try:
        manifests = ingest_fixtures(source=source, snapshot_run_id=run_id)
    except SnapshotValidationError as exc:
        raise typer.BadParameter(str(exc), param_hint="--run-id") from exc
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--source") from exc
    typer.echo(f"ingested snapshot_run={run_id} manifests={len(manifests)}")


@app.command()
def load(
    snapshot_run: str = typer.Option(..., help="Snapshot run ID such as 2026-05-22T153000Z")
) -> None:
    _load_generated_sqlite(snapshot_run)
    typer.echo(f"loaded snapshot_run={snapshot_run} sqlite_path={SQLITE_PATH}")


@adverse_effects_app.command("acquire")
def acquire_adverse_effect_candidates(
    source: str = typer.Option(..., help="Source: dailymed or clinicaltrials"),
    run_id: str = typer.Option(..., help="Windows-safe UTC run ID"),
    input_path: Path = typer.Option(..., "--input", exists=True, dir_okay=False),
    retrieved_at: str = typer.Option(..., help="Source retrieval timestamp"),
) -> None:
    manifest = acquire_candidates_from_file(
        source=source,
        run_id=run_id,
        input_path=input_path,
        candidate_root=CANDIDATE_DIR,
        curation_dir=CURATION_DIR,
        retrieved_at=retrieved_at,
    )
    typer.echo(
        f"candidate_run={manifest.run_id} source_kind={manifest.source_kind.value} "
        f"candidates={manifest.candidate_counts['total']}"
    )


@adverse_effects_app.command("list-candidates")
def list_adverse_effect_candidates(
    candidate_run: str = typer.Option(..., help="Candidate run ID"),
) -> None:
    summaries = list_candidate_summaries(CANDIDATE_DIR, candidate_run)
    if not summaries:
        typer.echo("no candidates")
        return
    for summary in summaries:
        typer.echo(
            f"{summary['id']} {summary['compound_id']} {summary['effect_term']} "
            f"status={summary['status']} review={summary['review']}"
        )


@adverse_effects_app.command("promote")
def promote_adverse_effect_candidates(
    candidate_run: str = typer.Option(..., help="Candidate run ID"),
    promoter: str | None = typer.Option(None, help="Promoter identity"),
    reviewer: str | None = typer.Option(None, help="Reviewer identity override"),
    promoted_at: str = typer.Option(..., help="Promotion timestamp"),
) -> None:
    identity = promoter or _git_identity()
    if identity is None:
        raise typer.BadParameter("promoter identity is required", param_hint="--promoter")
    report = promote_candidate_run(
        candidate_root=CANDIDATE_DIR,
        run_id=candidate_run,
        curation_dir=CURATION_DIR,
        promoter=identity,
        reviewer=reviewer,
        promoted_at=promoted_at,
    )
    typer.echo(report.validation_summary)


@adverse_effects_app.command("coverage-report")
def coverage_report_adverse_effects(
    curation_dir: Path = typer.Option(
        CURATION_DIR,
        "--curation-dir",
        exists=True,
        dir_okay=True,
        file_okay=False,
        help="Curation directory to inspect",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        dir_okay=False,
        help="Optional Markdown output path",
    ),
) -> None:
    report = render_adverse_effect_coverage_report(
        curation_dir=curation_dir,
        generated_at=_utc_timestamp(),
    )
    if output is None:
        typer.echo(report, nl=False)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    typer.echo(f"wrote coverage report: {output}")


@adverse_effects_app.command("qa-report")
def qa_report_adverse_effect_candidates(
    candidate_run: str = typer.Option(..., help="Candidate run ID"),
    candidate_root: Path = typer.Option(
        CANDIDATE_DIR,
        "--candidate-root",
        exists=True,
        dir_okay=True,
        file_okay=False,
        help="Adverse-effect candidate root directory",
    ),
    curation_dir: Path = typer.Option(
        CURATION_DIR,
        "--curation-dir",
        exists=True,
        dir_okay=True,
        file_okay=False,
        help="Curation directory to validate against",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        dir_okay=False,
        help="Optional Markdown output path",
    ),
) -> None:
    try:
        manifest_path = candidate_run_dir(candidate_root, candidate_run) / "manifest.yaml"
    except SnapshotValidationError as exc:
        raise typer.BadParameter(str(exc), param_hint="--candidate-run") from exc
    if not manifest_path.exists():
        raise typer.BadParameter(
            f"candidate run manifest not found for {candidate_run}: {manifest_path}",
            param_hint="--candidate-run",
        )
    _validate_curation_dir(curation_dir)
    try:
        report = render_candidate_run_qa_report(
            candidate_root=candidate_root,
            run_id=candidate_run,
            curation_dir=curation_dir,
            generated_at=_utc_timestamp(),
        )
    except FileNotFoundError as exc:
        if _file_not_found_under(exc, curation_dir):
            raise typer.BadParameter(str(exc), param_hint="--curation-dir") from exc
        raise
    if output is None:
        typer.echo(report, nl=False)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    typer.echo(f"wrote QA report: {output}")


@discovery_app.command("qa-report")
def qa_report_discovery_run(
    discovery_run: str = typer.Option(..., help="Discovery run ID"),
    discovery_root: Path = typer.Option(
        DISCOVERY_DIR,
        "--discovery-root",
        exists=True,
        dir_okay=True,
        file_okay=False,
        help="Evidence discovery root directory",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        dir_okay=False,
        help="Optional Markdown output path",
    ),
    curation_dir: Path = typer.Option(
        CURATION_DIR,
        "--curation-dir",
        exists=True,
        dir_okay=True,
        file_okay=False,
        help="Curation directory to validate follow-up references against",
    ),
    strict: bool = typer.Option(
        False,
        "--strict",
        help=(
            "Exit non-zero when raw files or curation follow-up references are "
            "missing, or record count mismatches are found"
        ),
    ),
) -> None:
    try:
        manifest_path = discovery_run_dir(discovery_root, discovery_run) / "manifest.json"
    except SnapshotValidationError as exc:
        raise typer.BadParameter(str(exc), param_hint="--discovery-run") from exc
    if not manifest_path.exists():
        raise typer.BadParameter(
            f"discovery run manifest not found for {discovery_run}: {manifest_path}",
            param_hint="--discovery-run",
        )
    _validate_curation_dir(curation_dir)
    report = render_discovery_run_report(
        discovery_root=discovery_root,
        run_id=discovery_run,
        curation_dir=curation_dir,
        generated_at=_utc_timestamp(),
    )
    if output is None:
        typer.echo(report, nl=False)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(report, encoding="utf-8")
        typer.echo(f"wrote discovery report: {output}")
    if strict and _discovery_report_has_strict_failures(
        discovery_root=discovery_root,
        discovery_run=discovery_run,
        curation_dir=curation_dir,
    ):
        raise typer.Exit(1)


def _load_generated_sqlite(snapshot_run: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    validate_promoted_snapshot(SNAPSHOT_DIR, snapshot_run, sources=REQUIRED_SOURCES)
    temp_path = SQLITE_PATH.with_name(f"{SQLITE_PATH.name}.{uuid4().hex}.tmp")
    engine = create_atlas_engine(_sqlite_url(temp_path))
    loaded = False
    try:
        Base.metadata.create_all(engine)
        load_snapshot(engine, CURATION_DIR, SNAPSHOT_DIR, snapshot_run)
        loaded = True
    finally:
        engine.dispose()
        if loaded:
            temp_path.replace(SQLITE_PATH)
        else:
            _remove_sqlite_files(temp_path)


def _sqlite_url(path: Path) -> str:
    return f"sqlite:///{path}"


def _file_not_found_under(exc: FileNotFoundError, root: Path) -> bool:
    if exc.filename is None:
        return False
    missing_path = Path(exc.filename)
    try:
        missing_path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _validate_curation_dir(curation_dir: Path) -> None:
    try:
        _ = load_curation(curation_dir)
    except (FileNotFoundError, yaml.YAMLError, ValidationError) as exc:
        raise typer.BadParameter(str(exc), param_hint="--curation-dir") from exc


def _discovery_report_has_strict_failures(
    *,
    discovery_root: Path,
    discovery_run: str,
    curation_dir: Path,
) -> bool:
    run = read_discovery_run(discovery_root, discovery_run)
    return any(not status.exists for status in raw_file_statuses(run)) or any(
        not status.exists for status in curation_follow_up_reference_statuses(run, curation_dir)
    ) or any(
        status.matches is False for status in source_record_count_statuses(run)
    )


def _remove_sqlite_files(path: Path) -> None:
    for candidate in (path, path.with_name(f"{path.name}-journal"), path.with_name(f"{path.name}-wal"), path.with_name(f"{path.name}-shm")):
        candidate.unlink(missing_ok=True)


def _utc_timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _git_identity() -> str | None:
    name = _git_config("user.name")
    email = _git_config("user.email")
    if not name or not email:
        return None
    return f"{name} <{email}>"


def _git_config(key: str) -> str | None:
    result = subprocess.run(
        ["git", "config", "--get", key],
        check=False,
        capture_output=True,
        text=True,
    )
    value = result.stdout.strip()
    return value or None


if __name__ == "__main__":
    app()
