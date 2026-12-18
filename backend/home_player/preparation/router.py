from fastapi import APIRouter

from ..desktop.dependencies import RuntimeDep
from .schemas import PreparationHint, PreparationRequest


router = APIRouter(prefix="/preparation", tags=["preparation"])


@router.post("/existing")
async def prepare_existing(runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(runtime.services.preparation.prepare_existing)


@router.post("/download")
async def prepare_download(body: PreparationRequest, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.preparation.prepare_download(body.id))


@router.post("/hint")
async def answer_hint(body: PreparationHint, runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(lambda: runtime.services.preparation.answer(body.id, body.hint))


@router.post("/resume")
async def resume_preparation(runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(runtime.services.preparation.resume)


@router.post("/retry")
async def retry_preparation(runtime: RuntimeDep) -> None:
    await runtime.dispatcher.call(runtime.services.preparation.retry_failed)
