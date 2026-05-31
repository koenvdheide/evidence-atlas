import json
from pathlib import Path

from atlas.ingest.chembl import parse_chembl_activity_records


def test_parse_chembl_activity_records_normalizes_expected_fixture_row() -> None:
    payload = json.loads(Path("tests/fixtures/chembl/mirtazapine.json").read_text(encoding="utf-8"))

    records = parse_chembl_activity_records(payload, compound_id="mirtazapine")

    assert records[0].to_json_dict() == {
        "compound_id": "mirtazapine",
        "compound_name": "MIRTAZAPINE",
        "chembl_molecule_id": "CHEMBL654",
        "target_chembl_id": "CHEMBL224",
        "target_name": "5-hydroxytryptamine receptor 2A",
        "standard_type": "Ki",
        "standard_value": 69.0,
        "standard_units": "nM",
        "assay_type": "B",
        "organism": "Homo sapiens",
        "confidence_score": 9,
        "document_chembl_id": "CHEMBL1142715",
        "source_record_id": "1518466",
    }


def test_parse_chembl_activity_records_filters_orders_and_caps_records() -> None:
    activities = [
        {
            "activity_id": f"ACT_{index:03d}",
            "confidence_score": index % 10,
            "molecule_chembl_id": "CHEMBL742",
            "target_chembl_id": f"TARGET_{index % 10:02d}",
            "target_name": f"Target {index % 10}",
            "standard_type": "Ki" if index % 2 else "IC50",
            "standard_value": str(index),
            "document_chembl_id": f"DOC_{index % 5:02d}",
        }
        for index in range(120, 0, -1)
    ]
    activities.extend(
        [
            {"activity_id": "missing_type", "standard_value": "1", "target_chembl_id": "TARGET_X"},
            {"activity_id": "missing_value", "standard_type": "Ki", "target_chembl_id": "TARGET_X"},
            {"activity_id": "missing_target", "standard_type": "Ki", "standard_value": "1"},
        ]
    )

    records = parse_chembl_activity_records({"activities": activities}, compound_id="compound-a")

    sort_keys = [
        (
            record.target_chembl_id,
            record.standard_type,
            record.document_chembl_id or "",
            record.source_record_id,
        )
        for record in records
    ]
    assert len(records) == 100
    assert sort_keys == sorted(sort_keys)
    assert {record.source_record_id for record in records}.isdisjoint(
        {"missing_type", "missing_value", "missing_target"}
    )


def test_parse_chembl_activity_records_skips_rows_without_activity_id() -> None:
    payload_one = {
        "activities": [
            {
                "molecule_chembl_id": "CHEMBL1",
                "target_chembl_id": "CHEMBL_T1",
                "standard_type": "Ki",
                "standard_value": "10",
            }
        ]
    }
    payload_two = {
        "activities": [
            {
                "molecule_chembl_id": "CHEMBL2",
                "target_chembl_id": "CHEMBL_T2",
                "standard_type": "Ki",
                "standard_value": "20",
            }
        ]
    }

    assert parse_chembl_activity_records(payload_one, compound_id="compound-one") == []
    assert parse_chembl_activity_records(payload_two, compound_id="compound-two") == []
