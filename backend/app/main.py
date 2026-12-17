from collections.abc import Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from redis.asyncio import Redis

from app.config import Settings, get_settings
from app.places.providers import FakePlacesProvider, GooglePlacesProvider, PlacesProvider
from app.places.service import PlacesService
from app.realtime import RoomHub
from app.rooms.router import router as rooms_router
from app.rooms.service import RoomService


def create_app(
    settings: Settings | None = None,
    redis_factory: Callable[[], Redis] | None = None,
    provider: PlacesProvider | None = None,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        redis = redis_factory() if redis_factory else Redis.from_url(settings.redis_url, decode_responses=True)
        http = httpx.AsyncClient(timeout=httpx.Timeout(5.0))
        places_provider = provider
        if places_provider is None:
            if settings.places_provider == "google":
                if not settings.google_places_api_key:
                    raise RuntimeError("PLACES_PROVIDER=google requires GOOGLE_PLACES_API_KEY")
                places_provider = GooglePlacesProvider(settings.google_places_api_key, http, settings.nearby_radius_m)
            else:
                places_provider = FakePlacesProvider()

        app.state.settings = settings
        app.state.redis = redis
        app.state.rooms = RoomService(redis, PlacesService(places_provider, redis, settings), settings)
        app.state.hub = RoomHub(redis)
        await app.state.hub.start()
        try:
            yield
        finally:
            await app.state.hub.stop()
            await http.aclose()
            await redis.aclose()

    app = FastAPI(title="Nomsensus", lifespan=lifespan)
    app.include_router(rooms_router)

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"ok": True}

    dist = settings.frontend_dist.resolve()
    if (dist / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def spa(path: str) -> FileResponse:
            if path.startswith("api/"):
                raise HTTPException(status_code=404)
            file = (dist / path).resolve()
            if path and file.is_file() and dist in file.parents:
                return FileResponse(file)
            # Client-side routes like /r/ABC123 all load the app shell.
            return FileResponse(dist / "index.html")

    return app


app = create_app()
