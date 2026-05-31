from pathlib import Path
from typing import TypeVar, cast

import yaml  # type: ignore[import-untyped]
from pydantic import BaseModel

from atlas.schemas import (
    AdverseEffectCuration,
    ClinicalProgramCuration,
    CompoundCuration,
    CurationBundle,
    PlasticityClaimCuration,
    SafetyFlagsCuration,
    SearchTermsCuration,
    TargetCuration,
)

T = TypeVar("T", bound=BaseModel)


def _load_list(path: Path, model: type[T]) -> list[T]:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or []
    items = cast(list[object], data)
    return [model.model_validate(item) for item in items]


def load_curation(curation_dir: Path) -> CurationBundle:
    safety_data = yaml.safe_load(
        (curation_dir / "safety_flags.yaml").read_text(encoding="utf-8")
    )
    return CurationBundle(
        compounds=_load_list(curation_dir / "compounds.yaml", CompoundCuration),
        targets=_load_list(curation_dir / "targets.yaml", TargetCuration),
        clinical_programs=_load_list(
            curation_dir / "clinical_programs.yaml", ClinicalProgramCuration
        ),
        plasticity_claims=_load_list(
            curation_dir / "plasticity_claims.yaml", PlasticityClaimCuration
        ),
        adverse_effects=_load_list(curation_dir / "adverse_effects.yaml", AdverseEffectCuration),
        safety_flags=SafetyFlagsCuration.model_validate(safety_data),
        search_terms=_load_list(curation_dir / "search_terms.yaml", SearchTermsCuration),
    )
