from fastapi import APIRouter

from ..desktop.dependencies import RuntimeDep
from .schemas import ExternalPlaybackRequest, Playback, PlaybackCommand, PlayRequest


router = APIRouter(prefix="/playback", tags=["playback"])


@router.get("", response_model=Playback)
async def playback_state(runtime: RuntimeDep):
    return await runtime.dispatcher.call(runtime.services.playback.snapshot)


@router.post("/start", response_model=Playback)
async def start_playback(body: PlayRequest, runtime: RuntimeDep):
    return await runtime.dispatcher.call(lambda: runtime.services.playback.play(**body.model_dump()))


@router.post("/command", response_model=Playback)
async def playback_command(body: PlaybackCommand, runtime: RuntimeDep):
    return await runtime.dispatcher.call(lambda: runtime.services.playback.command(body.action, body.value))


@router.post("/external", response_model=Playback)
async def external_playback(body: ExternalPlaybackRequest, runtime: RuntimeDep):
    return await runtime.dispatcher.call(lambda: runtime.services.playback.play_external(body.id, body.kind, body.program))


@router.post("/next-episode", response_model=Playback)
async def play_next_episode(runtime: RuntimeDep):
    return await runtime.dispatcher.call(runtime.services.playback.play_next)


@router.post("/leave", response_model=Playback)
async def leave_playback(runtime: RuntimeDep):
    return await runtime.dispatcher.call(runtime.services.playback.navigate_away)
