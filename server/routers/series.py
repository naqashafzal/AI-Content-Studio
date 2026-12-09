"""
server/routers/series.py

Milestone 4 API Router: Character & Series Continuity Vault + Director Guardrails.
"""

from fastapi import APIRouter, HTTPException
from server.core.series_vault import (
    SeriesBible,
    list_series_bibles,
    save_series_bible,
    delete_series_bible,
    build_continuity_prompt,
)

router = APIRouter()


@router.get("/")
def get_all_series():
    return {"series": list_series_bibles()}


@router.post("/")
def upsert_series(bible: SeriesBible):
    if not bible.name.strip():
        raise HTTPException(400, "Series name is required")
    saved = save_series_bible(bible)
    return {"message": "Series Bible saved", "series": saved}


@router.get("/{series_id}/prompt")
def get_series_prompt(series_id: str):
    block = build_continuity_prompt(series_id)
    if not block:
        raise HTTPException(404, "Series Bible not found")
    return {"series_id": series_id, "prompt_block": block}


@router.delete("/{series_id}")
def remove_series(series_id: str):
    if not delete_series_bible(series_id):
        raise HTTPException(404, "Series Bible not found")
    return {"message": "Series Bible deleted"}
