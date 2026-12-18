from fastapi import FastAPI

from ..collections.router import router as collections
from ..downloads.router import router as downloads
from ..library.router import router as library
from ..playback.router import router as playback
from ..preparation.router import router as preparation
from ..settings.router import router as settings


def create_api():
    app = FastAPI(title="Home Player desktop", docs_url=None, redoc_url=None, openapi_url=None)
    for router in (library, collections, playback, downloads, preparation, settings):
        app.include_router(router, prefix="/api")
    return app
