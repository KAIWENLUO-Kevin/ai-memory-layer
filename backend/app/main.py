from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.routes import router
from app.core.config import Settings, settings


def create_app(config: Settings) -> FastAPI:
    app = FastAPI()
    # Browser read policy only. Keep this unauthenticated API on loopback.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_allow_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )
    app.include_router(router)
    return app


app = create_app(settings)
