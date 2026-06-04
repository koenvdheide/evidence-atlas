from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from atlas.db import create_atlas_engine
from atlas.repository import AtlasRepository
from atlas.schemas import CompoundDetailResponse, CompoundSummaryResponse

app = FastAPI(title="Evidence Atlas")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def get_repository() -> AtlasRepository:
    return AtlasRepository(create_atlas_engine())


@app.get("/compounds", response_model=list[CompoundSummaryResponse])
def list_compounds(
    repository: Annotated[AtlasRepository, Depends(get_repository)],
) -> list[dict[str, object]]:
    return repository.list_compounds()


@app.get("/compounds/{compound_id}", response_model=CompoundDetailResponse)
def get_compound(
    compound_id: str,
    repository: Annotated[AtlasRepository, Depends(get_repository)],
) -> dict[str, object]:
    card = repository.get_compound_card(compound_id)
    if card is None:
        raise HTTPException(status_code=404, detail="compound not found")
    return card
