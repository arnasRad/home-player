from typing import Literal

from pydantic import BaseModel, Field


class Collection(BaseModel):
    id: int
    name: str
    description: str | None
    artwork: bool
    tracks: list[str]
    modes: dict[str, Literal["audio", "video"]]


class CollectionReference(BaseModel):
    id: int


class CollectionSave(BaseModel):
    id: int | None = None
    name: str
    description: str | None = None
    artwork: str | None = None


class CollectionImport(BaseModel):
    collection: int
    paths: list[str] = Field(default_factory=list)
    ids: list[str] = Field(default_factory=list)


class TrackSelection(BaseModel):
    collection: int
    ids: list[str]


class CollectionMode(TrackSelection):
    mode: Literal["audio", "video"]
