import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from atlas.discovery_runs import (
    curation_follow_up_reference_statuses,
    read_discovery_run,
    render_discovery_run_report,
    raw_file_statuses,
    source_record_count_statuses,
)


def _write_discovery_run(root: Path) -> Path:
    run_dir = root / "2026-05-26T140508Z"
    raw_dir = run_dir / "raw"
    raw_dir.mkdir(parents=True)
    (raw_dir / "pubmed.json").write_text(
        json.dumps({"esearchresult": {"count": "1"}}), encoding="utf-8"
    )
    (run_dir / "manifest.json").write_text(
        json.dumps(
            {
                "run_id": "2026-05-26T140508Z",
                "created_at_utc": "2026-05-26T14:05:08Z",
                "scope": "Read-only fluoxetine discovery slice",
                "status": "review_only",
                "curation_changes_made": True,
                "curation_follow_up": {
                    "promoted_search_terms": ["fluoxetine-search"],
                    "promoted_clinical_programs": [],
                    "promoted_claims": ["fluoxetine-cortical-plasticity"],
                    "notes": "Promoted after review.",
                },
                "sources": [
                    {
                        "source_db": "pubmed",
                        "license_or_terms": "pubmed_nlm_terms",
                        "query": {
                            "endpoint": "esearch",
                            "params": {"term": "fluoxetine plasticity"},
                        },
                        "record_count_available": 1,
                        "raw_files": ["raw/pubmed.json", "raw/missing.json"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return run_dir


def test_read_discovery_run_validates_manifest_and_preserves_followup(tmp_path: Path) -> None:
    _write_discovery_run(tmp_path)

    run = read_discovery_run(tmp_path, "2026-05-26T140508Z")

    assert run.manifest.run_id == "2026-05-26T140508Z"
    assert run.manifest.sources[0].source_db == "pubmed"
    assert run.manifest.curation_follow_up is not None
    assert run.manifest.curation_follow_up.promoted_claims == ["fluoxetine-cortical-plasticity"]


def test_raw_file_statuses_reports_present_and_missing_files(tmp_path: Path) -> None:
    _write_discovery_run(tmp_path)
    run = read_discovery_run(tmp_path, "2026-05-26T140508Z")

    statuses = raw_file_statuses(run)

    assert [(status.relative_path, status.exists) for status in statuses] == [
        ("raw/pubmed.json", True),
        ("raw/missing.json", False),
    ]


def test_read_discovery_run_rejects_manifest_without_sources(tmp_path: Path) -> None:
    run_dir = tmp_path / "2026-05-26T140508Z"
    run_dir.mkdir()
    (run_dir / "manifest.json").write_text(
        json.dumps(
            {
                "run_id": "2026-05-26T140508Z",
                "created_at_utc": "2026-05-26T14:05:08Z",
                "scope": "Empty source control",
                "status": "review_only",
                "sources": [],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="at least one source"):
        read_discovery_run(tmp_path, "2026-05-26T140508Z")


def test_source_record_count_statuses_reports_count_mismatch(tmp_path: Path) -> None:
    run_dir = _write_discovery_run(tmp_path)
    (run_dir / "raw" / "pubmed.json").write_text(
        json.dumps({"esearchresult": {"count": "2"}}), encoding="utf-8"
    )
    run = read_discovery_run(tmp_path, "2026-05-26T140508Z")

    statuses = source_record_count_statuses(run)

    assert [
        (
            status.source_db,
            status.expected_count,
            status.observed_count,
            status.raw_file,
            status.matches,
        )
        for status in statuses
    ] == [("pubmed", 1, 2, "raw/pubmed.json", False)]

    report = render_discovery_run_report(
        discovery_root=tmp_path,
        run_id="2026-05-26T140508Z",
        generated_at="2026-05-26T15:00:00Z",
    )
    assert "- mismatch pubmed: expected=1 observed=2 raw_file=raw/pubmed.json\n" in report


def test_source_record_count_statuses_prefers_total_count_over_page_size(
    tmp_path: Path,
) -> None:
    run_dir = _write_discovery_run(tmp_path)
    (run_dir / "raw" / "clinicaltrials.json").write_text(
        json.dumps({"totalCount": 42, "studies": [{"id": "NCT1"}, {"id": "NCT2"}]}),
        encoding="utf-8",
    )
    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["sources"][0].update(
        {
            "source_db": "clinicaltrials",
            "license_or_terms": "clinicaltrials_public_domain",
            "record_count_available": 42,
            "raw_files": ["raw/clinicaltrials.json"],
        }
    )
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    run = read_discovery_run(tmp_path, "2026-05-26T140508Z")

    statuses = source_record_count_statuses(run)

    assert [
        (status.source_db, status.expected_count, status.observed_count, status.matches)
        for status in statuses
    ] == [("clinicaltrials", 42, 42, True)]


def test_source_record_count_statuses_treats_malformed_json_as_unchecked(
    tmp_path: Path,
) -> None:
    run_dir = _write_discovery_run(tmp_path)
    (run_dir / "raw" / "pubmed.json").write_text("{bad json", encoding="utf-8")
    run = read_discovery_run(tmp_path, "2026-05-26T140508Z")

    statuses = source_record_count_statuses(run)

    assert [
        (
            status.source_db,
            status.expected_count,
            status.observed_count,
            status.raw_file,
            status.matches,
        )
        for status in statuses
    ] == [("pubmed", 1, None, None, None)]

    report = render_discovery_run_report(
        discovery_root=tmp_path,
        run_id="2026-05-26T140508Z",
        generated_at="2026-05-26T15:00:00Z",
    )
    assert "- not checked pubmed: expected=1; no count-bearing raw JSON file\n" in report


def test_render_discovery_run_report_includes_followup_and_file_status(tmp_path: Path) -> None:
    _write_discovery_run(tmp_path)

    report = render_discovery_run_report(
        discovery_root=tmp_path,
        run_id="2026-05-26T140508Z",
        curation_dir=Path("curation"),
        generated_at="2026-05-26T15:00:00Z",
    )

    assert report.startswith("# Evidence Discovery Run Report\n\n")
    assert "Generated at: 2026-05-26T15:00:00Z\n" in report
    assert "Discovery run: 2026-05-26T140508Z\n" in report
    assert "- Curation changes made: yes\n" in report
    assert "- Promoted search terms: fluoxetine-search\n" in report
    assert "- Promoted clinical programs: none\n" in report
    assert "- Promoted claims: fluoxetine-cortical-plasticity\n" in report
    assert "- pubmed: records=1; license_or_terms=pubmed_nlm_terms; raw_files=2\n" in report
    assert "- matched pubmed: expected=1 observed=1 raw_file=raw/pubmed.json\n" in report
    assert "- present promoted_search_term: fluoxetine-search\n" in report
    assert "- present promoted_claim: fluoxetine-cortical-plasticity\n" in report
    assert "- present: raw/pubmed.json\n" in report
    assert "- missing: raw/missing.json\n" in report
    assert "source-review candidates only" in report


def test_curation_follow_up_reference_statuses_report_missing_ids(tmp_path: Path) -> None:
    run_dir = _write_discovery_run(tmp_path)
    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["curation_follow_up"]["promoted_claims"].append("missing-promoted-claim")
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    run = read_discovery_run(tmp_path, "2026-05-26T140508Z")

    statuses = curation_follow_up_reference_statuses(run, Path("curation"))

    assert [(status.reference_kind, status.reference_id, status.exists) for status in statuses] == [
        ("promoted_search_term", "fluoxetine-search", True),
        ("promoted_claim", "fluoxetine-cortical-plasticity", True),
        ("promoted_claim", "missing-promoted-claim", False),
    ]

    report = render_discovery_run_report(
        discovery_root=tmp_path,
        run_id="2026-05-26T140508Z",
        curation_dir=Path("curation"),
        generated_at="2026-05-26T15:00:00Z",
    )
    assert "- missing promoted_claim: missing-promoted-claim\n" in report
