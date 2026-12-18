from fastapi import APIRouter

from ..desktop.dependencies import RuntimeDep
from .schemas import SettingsPatch


router = APIRouter(prefix="/settings", tags=["settings"])


@router.post("")
async def update_settings(body: SettingsPatch, runtime: RuntimeDep) -> None:
    values = {key: value for key, value in body.model_dump(exclude_unset=True).items()
              if value is not None or key == "collection"}
    await runtime.dispatcher.call(lambda: runtime.services.settings.update(values))
