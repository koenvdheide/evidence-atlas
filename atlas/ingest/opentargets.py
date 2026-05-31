from dataclasses import asdict, dataclass
import math
from typing import Any


@dataclass(frozen=True)
class OpenTargetsAssociationRecord:
    target_id: str
    disease_id: str
    disease_name: str
    score: float
    source_url: str

    def to_json_dict(self) -> dict[str, object]:
        return asdict(self)


def parse_opentargets_records(payload: dict[str, Any]) -> list[OpenTargetsAssociationRecord]:
    associations = payload.get("associations", [])
    if not isinstance(associations, list):
        return []

    records: list[OpenTargetsAssociationRecord] = []
    for association in associations:
        if not isinstance(association, dict):
            continue

        target_id = _string_or_none(association.get("target_id"))
        disease_id = _string_or_none(association.get("disease_id"))
        disease_name = _string_or_none(association.get("disease_name"))
        score = _float_or_none(association.get("score"))
        source_url = _string_or_none(association.get("source_url"))
        if (
            target_id is None
            or disease_id is None
            or disease_name is None
            or score is None
            or source_url is None
        ):
            continue

        records.append(
            OpenTargetsAssociationRecord(
                target_id=target_id,
                disease_id=disease_id,
                disease_name=disease_name,
                score=score,
                source_url=source_url,
            )
        )

    return sorted(records, key=lambda record: (record.target_id, record.disease_id))[:25]


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _float_or_none(value: object) -> float | None:
    try:
        number = float(str(value))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number
