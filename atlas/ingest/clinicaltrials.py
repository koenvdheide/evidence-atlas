from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class ClinicalTrialRecord:
    nct_id: str
    compound_id: str
    phase: str | None
    sponsor: str | None
    conditions: list[str]
    interventions: list[str]
    overall_status: str | None
    last_update_date: str | None
    source_url: str

    def to_json_dict(self) -> dict[str, object]:
        return asdict(self)


def parse_clinicaltrials_records(
    payload: dict[str, Any], compound_id: str
) -> list[ClinicalTrialRecord]:
    studies = payload.get("studies", [])
    if not isinstance(studies, list):
        return []

    records: list[ClinicalTrialRecord] = []
    for study in studies:
        if not isinstance(study, dict):
            continue

        nct_id = _string_or_none(study.get("nct_id"))
        source_url = _string_or_none(study.get("url"))
        conditions = _list_of_strings(study.get("conditions"))
        interventions = _list_of_strings(study.get("interventions"))
        if nct_id is None or source_url is None or conditions is None or interventions is None:
            continue

        records.append(
            ClinicalTrialRecord(
                nct_id=nct_id,
                compound_id=compound_id,
                phase=_string_or_none(study.get("phase")),
                sponsor=_string_or_none(study.get("sponsor")),
                conditions=conditions,
                interventions=interventions,
                overall_status=_string_or_none(study.get("status")),
                last_update_date=_string_or_none(study.get("last_update")),
                source_url=source_url,
            )
        )

    return sorted(records, key=lambda record: record.nct_id)[:50]


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _list_of_strings(value: object) -> list[str] | None:
    if not isinstance(value, list):
        return None
    items = []
    for item in value:
        text = _string_or_none(item)
        if text is not None:
            items.append(text)
    return items
