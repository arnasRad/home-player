from fastapi import APIRouter

from ..desktop.dependencies import RuntimeDep
from .schemas import CollectionMode, CollectionImport, CollectionReference, CollectionSave, TrackSelection


router = APIRouter(prefix="/collections", tags=["collections"])


@router.post("")
async def save_collection(body: CollectionSave, runtime: RuntimeDep) -> int:
    return await runtime.dispatcher.call(lambda: runtime.services.collections.save(body.model_dump(exclude_unset=True)))


@router.post("/remove")
async def remove_collection(body: CollectionReference, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.collections.delete(body.id))


@router.post("/tracks")
async def add_tracks(body: CollectionImport, runtime: RuntimeDep) -> tuple[int, int, int]:
    return await runtime.dispatcher.call(lambda: runtime.services.collections.add_tracks(body.collection, body.paths, body.ids))


@router.post("/tracks/reorder")
async def reorder_tracks(body: TrackSelection, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.collections.reorder(body.collection, body.ids))


@router.post("/tracks/remove")
async def remove_tracks(body: TrackSelection, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.collections.remove_tracks(body.collection, body.ids))


@router.post("/tracks/mode")
async def set_collection_mode(body: CollectionMode, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.collections.set_mode(body.collection, body.ids, body.mode))
