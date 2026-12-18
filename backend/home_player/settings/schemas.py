from typing import Literal

from pydantic import BaseModel


Theme = Literal["system", "light", "dark"]


class Settings(BaseModel):
    theme: Theme
    jump: int
    autoplay: bool
    sidebarPinned: bool
    sidebarWidth: int
    collection: int | None


class SettingsPatch(BaseModel, extra="forbid"):
    theme: Theme | None = None
    jump: Literal[5, 10, 15] | None = None
    autoplay: bool | None = None
    sidebarPinned: bool | None = None
    sidebarWidth: int | None = None
    collection: int | None = None
