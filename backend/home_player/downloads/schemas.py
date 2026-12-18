from pydantic import BaseModel


class DownloadJob(BaseModel):
    id: int
    title: str
    audio: bool
    state: str
    error: str
    progress: tuple[str, str, str]
    media: str | None
    available: bool
    collections: list[int]


class Downloads(BaseModel):
    rows: list[DownloadJob]
    paused: bool
    owns: bool


class DownloadRequest(BaseModel):
    links: str
    audio: bool
    collection: int | None = None


class DownloadReference(BaseModel):
    id: int
