import json
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from atlas import config
from atlas.constants import SourceDb
from atlas.schemas import SnapshotManifestSchema
from atlas.snapshots import validate_safe_snapshot_run_id, write_manifest


@dataclass(frozen=True)
class FixtureIngestSpec:
    source: SourceDb
    fixture_path: Path
    count_records: Callable[[Path], int]


def ingest_fixtures(source: str, snapshot_run_id: str) -> list[SnapshotManifestSchema]:
    snapshot_run_id = validate_safe_snapshot_run_id(snapshot_run_id)
    specs = _select_specs(source)
    manifests: list[SnapshotManifestSchema] = []
    for spec in specs:
        destination_dir = config.SNAPSHOT_DIR / spec.source.value / snapshot_run_id
        destination_dir.mkdir(parents=True, exist_ok=True)

        destination_path = destination_dir / spec.fixture_path.name
        shutil.copyfile(config.FIXTURE_DIR / spec.fixture_path, destination_path)

        generated_file = f"{spec.source.value}/{snapshot_run_id}/{spec.fixture_path.name}"
        manifests.append(
            write_manifest(
                snapshot_root=config.SNAPSHOT_DIR,
                source=spec.source,
                snapshot_run_id=snapshot_run_id,
                generated_files=[generated_file],
                record_count=spec.count_records(config.FIXTURE_DIR / spec.fixture_path),
                query_parameters={"fixture": spec.fixture_path.as_posix()},
                retrieval_timestamp=snapshot_run_id,
            )
        )

    return manifests


def _select_specs(source: str) -> list[FixtureIngestSpec]:
    specs = _fixture_specs()
    if source == "all":
        return list(specs.values())

    try:
        source_db = SourceDb(source)
    except ValueError as exc:
        raise ValueError(f"unknown source: {source}") from exc

    if source_db not in specs:
        raise ValueError(f"source is not ingestible: {source}")

    return [specs[source_db]]


def _fixture_specs() -> dict[SourceDb, FixtureIngestSpec]:
    return {
        SourceDb.chembl: FixtureIngestSpec(
            source=SourceDb.chembl,
            fixture_path=Path("chembl") / "mirtazapine.json",
            count_records=lambda path: len(_read_json(path)["activities"]),
        ),
        SourceDb.clinicaltrials: FixtureIngestSpec(
            source=SourceDb.clinicaltrials,
            fixture_path=Path("clinicaltrials") / "vortioxetine.json",
            count_records=lambda path: len(_read_json(path)["studies"]),
        ),
        SourceDb.pubmed: FixtureIngestSpec(
            source=SourceDb.pubmed,
            fixture_path=Path("pubmed") / "fluoxetine.xml",
            count_records=_count_pubmed_articles,
        ),
        SourceDb.opentargets: FixtureIngestSpec(
            source=SourceDb.opentargets,
            fixture_path=Path("opentargets") / "htr2a.json",
            count_records=lambda path: len(_read_json(path)["associations"]),
        ),
    }


def _read_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"expected JSON object fixture: {path}")
    return data


def _count_pubmed_articles(path: Path) -> int:
    tree = ET.parse(path)
    return len(tree.findall(".//PubmedArticle"))
