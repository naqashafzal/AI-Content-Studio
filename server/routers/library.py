"""All Videos: one place to see, play, download and delete every video the studio made."""
from typing import List

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from server.core import library

router = APIRouter()


class DeleteRequest(BaseModel):
    ids: List[str]


@router.get("")
def list_all_videos(source: str = ""):
    if source and source not in library.SOURCES:
        raise HTTPException(400, "Unknown tool")
    return library.build_library(source)


@router.get("/thumb")
def preview_picture(path: str = Query(...)):
    from server.core.security import media_path
    video = media_path(path, roots=("workspace", "outputs", "videofx_outputs"))
    picture = library.thumbnail(video)
    if not picture:
        raise HTTPException(404, "No preview picture for this video")
    return FileResponse(picture, media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=604800", "X-Content-Type-Options": "nosniff"})


@router.post("/delete")
def delete_videos(req: DeleteRequest):
    if not req.ids:
        raise HTTPException(400, "Choose at least one video")
    return library.delete_items(req.ids)
