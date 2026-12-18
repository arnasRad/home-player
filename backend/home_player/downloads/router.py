from fastapi import APIRouter

from ..desktop.dependencies import RuntimeDep
from .schemas import DownloadReference, DownloadRequest


router = APIRouter(prefix="/downloads", tags=["downloads"])


@router.post("")
async def enqueue_downloads(body: DownloadRequest, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.downloads.enqueue(body.links, body.audio, body.collection))


@router.post("/resume")
async def resume_downloads(runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(runtime.services.downloads.resume)


@router.post("/retry")
async def retry_download(body: DownloadReference, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.downloads.retry(body.id))


@router.post("/cancel")
async def cancel_download(body: DownloadReference, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.downloads.cancel(body.id))
