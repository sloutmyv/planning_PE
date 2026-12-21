"""Planning PE — Point d'entrée FastAPI (Bloc 0.1 Hello World)."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

APP_VERSION = "0.1.0"
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Planning PE", version=APP_VERSION)


@app.get("/api/v1/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/hello")
async def hello() -> dict[str, str]:
    return {"message": "Hello World", "app": "Planning PE", "version": APP_VERSION}


# Frontend React buildé, servi par le même conteneur (fallback SPA sur index.html)
if STATIC_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str) -> FileResponse:
        candidate = STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(STATIC_DIR / "index.html")
