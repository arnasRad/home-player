from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..desktop.dependencies import RuntimeDep
from .schemas import Library, LibraryRoot, MediaDetailsUpdate, MediaReference, MediaSelection, RootPath, SearchGroup


router = APIRouter(tags=["library"])


@router.get("/library", response_model=Library)
async def library_snapshot(runtime: RuntimeDep):
    return await runtime.dispatcher.call(runtime.services.library_snapshot)


@router.get("/search", response_model=list[SearchGroup])
async def search_library(query: str, runtime: RuntimeDep):
    return await runtime.dispatcher.call(lambda: runtime.services.library.search(query))


@router.get("/artwork/{media_id}", response_class=FileResponse)
async def read_artwork(media_id: str, runtime: RuntimeDep, variant: Literal["normal", "hero"] = "normal"):
    path = await runtime.dispatcher.call(lambda: runtime.services.library.artwork(media_id, variant))
    if path is None:
        raise HTTPException(404)
    return FileResponse(path)


@router.post("/library/scan")
async def scan_library(runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(runtime.services.library.scan)


@router.post("/library/roots")
async def set_root(body: LibraryRoot, runtime: RuntimeDep) -> bool:
    return await runtime.dispatcher.call(lambda: runtime.services.library.set_root(body.path, body.category))


@router.post("/library/roots/remove")
async def remove_root(body: RootPath, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.library.remove_root(body.path))


@router.post("/library/videos/import")
async def import_videos(body: MediaSelection, runtime: RuntimeDep) -> tuple[int, int, int]:
    return await runtime.dispatcher.call(lambda: runtime.services.library.import_videos(body.paths, body.ids))


@router.post("/library/videos/remove")
async def remove_video(body: MediaReference, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.library.remove_video(body.id))


@router.post("/library/details")
async def edit_details(body: MediaDetailsUpdate, runtime: RuntimeDep) -> None:
    changes = body.changes.model_dump(exclude_unset=True)
    await runtime.dispatcher.call(lambda: runtime.services.library.edit_details(body.id, changes))
