from typing import Literal

from pydantic import BaseModel


class PlayRequest(BaseModel):
    id: str
    mode: Literal["audio", "video"]
    restart: bool = False
    collection: int | None = None


class PlaybackCommand(BaseModel):
    action: Literal["pause", "stop", "seek", "volume", "previous", "next", "jump", "cancelUpNext"]
    value: float = 0


class UpNext(BaseModel):
    id: str
    title: str
    external: bool
    seconds: int | None


class Playback(BaseModel):
    id: str | None
    active: bool
    title: str
    mode: Literal["audio", "video", "external"]
    playing: bool
    position: float
    duration: float
    volume: int
    seekable: bool
    fullscreen: bool
    collection: int | None
    previous: bool
    next: bool
    error: str
    upNext: UpNext | None
    upcoming: list[str]


class Players(BaseModel):
    mpv: bool
    vlc: bool


class ExternalPlaybackRequest(BaseModel):
    id: str
    kind: Literal["mpv", "vlc", "default", "custom"]
    program: str | None = None
