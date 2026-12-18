from typing import Literal

from pydantic import BaseModel, Field

from ..collections.schemas import Collection
from ..downloads.schemas import Downloads
from ..playback.schemas import Players
from ..preparation.schemas import Preparation
from ..settings.schemas import Settings


class Media(BaseModel):
    id: str
    title: str
    kind: Literal["audio", "video"]
    name: str
    available: bool
    videoPosition: float
    audioPosition: float
    listeningUpdated: float
    series: str | None
    season: int | None
    episode: int | None
    artist: str | None
    album: str | None
    year: int | None
    duration: float | None
    description: str | None
    source: str | None
    prepared: str | None
    preparationMessage: str | None
    youtube: bool
    imported: bool
    watched: bool
    artwork: bool
    arrival: int | None


class Episode(BaseModel):
    id: str
    season: int
    label: str


class Series(BaseModel):
    name: str
    art: str
    description: str | None
    episodes: list[Episode]
    continue_: str | None = Field(alias="continue")


class ShelfItem(BaseModel):
    id: str
    label: str


class RecentVideo(ShelfItem):
    series: str | None


class LibraryRoot(BaseModel):
    path: str
    category: Literal["video", "audio", "both"]


class Library(BaseModel):
    items: list[Media]
    watching: list[ShelfItem]
    watchingAll: list[ShelfItem]
    featured: str | None
    listening: list[str]
    recentVideos: list[RecentVideo]
    recentMusic: list[str]
    videos: list[str]
    tracks: list[str]
    series: list[Series]
    collections: list[Collection]
    roots: list[LibraryRoot]
    settings: Settings
    preparation: Preparation
    downloads: Downloads
    scanning: bool
    scanError: str
    players: Players


class SearchResult(BaseModel):
    title: str
    description: str
    kind: Literal["video", "audio", "series", "collection"]
    id: str | int
    series: str | None


class SearchGroup(BaseModel):
    name: str
    rows: list[SearchResult]


class RootPath(BaseModel):
    path: str


class MediaReference(BaseModel):
    id: str


class MediaSelection(BaseModel):
    paths: list[str] = Field(default_factory=list)
    ids: list[str] = Field(default_factory=list)


class DetailsPatch(BaseModel, extra="forbid"):
    title: str | None = None
    description: str | None = None
    year: int | None = None
    artist: str | None = None
    album: str | None = None
    series: str | None = None
    season: int | None = None
    episode: int | None = None
    artwork: str | None = None


class MediaDetailsUpdate(MediaReference):
    changes: DetailsPatch
