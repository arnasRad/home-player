from pydantic import BaseModel


class PreparationJob(BaseModel):
    id: str
    title: str
    state: str
    message: str


class Preparation(BaseModel):
    rows: list[PreparationJob]
    counts: dict[str, int]
    owns: bool
    paused: bool
    error: str
    active: bool


class PreparationRequest(BaseModel):
    id: str


class PreparationHint(PreparationRequest):
    hint: str
