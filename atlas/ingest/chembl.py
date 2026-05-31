from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class AssayActivityRecord:
    compound_id: str
    compound_name: str | None
    chembl_molecule_id: str | None
    target_chembl_id: str
    target_name: str | None
    standard_type: str
    standard_value: float
    standard_units: str | None
    assay_type: str | None
    organism: str | None
    confidence_score: int | None
    document_chembl_id: str | None
    source_record_id: str

    def to_json_dict(self) -> dict[str, str | float | None]:
        return asdict(self)


def parse_chembl_activity_records(
    payload: dict[str, Any], compound_id: str
) -> list[AssayActivityRecord]:
    activities = payload.get("activities", [])
    if not isinstance(activities, list):
        return []

    records: list[AssayActivityRecord] = []
    compound_name = _compound_name(payload)
    for activity in activities:
        if not isinstance(activity, dict):
            continue

        standard_type = _string_or_none(activity.get("standard_type"))
        standard_value = _float_or_none(activity.get("standard_value"))
        target_chembl_id = _string_or_none(activity.get("target_chembl_id"))
        if standard_type is None or standard_value is None or target_chembl_id is None:
            continue

        source_record_id = _string_or_none(activity.get("activity_id"))
        if source_record_id is None:
            continue
        records.append(
            AssayActivityRecord(
                compound_id=compound_id,
                compound_name=compound_name,
                chembl_molecule_id=_string_or_none(activity.get("molecule_chembl_id")),
                target_chembl_id=target_chembl_id,
                target_name=_string_or_none(activity.get("target_name")),
                standard_type=standard_type,
                standard_value=standard_value,
                standard_units=_string_or_none(activity.get("standard_units")),
                assay_type=_string_or_none(activity.get("assay_type")),
                organism=_string_or_none(activity.get("organism")),
                confidence_score=_int_or_none(activity.get("confidence_score")),
                document_chembl_id=_string_or_none(activity.get("document_chembl_id")),
                source_record_id=source_record_id,
            )
        )

    return sorted(
        records,
        key=lambda record: (
            record.target_chembl_id,
            record.standard_type,
            record.document_chembl_id or "",
            record.source_record_id,
        ),
    )[:100]


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _compound_name(payload: dict[str, Any]) -> str | None:
    molecule = payload.get("molecule")
    if not isinstance(molecule, dict):
        return None
    return _string_or_none(molecule.get("pref_name"))


def _float_or_none(value: object) -> float | None:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def _int_or_none(value: object) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None
