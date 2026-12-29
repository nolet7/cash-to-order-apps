"""Serve a single-page app from a FastAPI service without shadowing its API.

Rules (ADR 0002, corrected in phase 2):
- Reserved prefixes (APIs, docs, ops endpoints) always return a JSON 404 when unmatched, never index.html.
- Missing files under /assets/ return a JSON 404, so a broken build reference fails loudly.
- Client-side routes return index.html with no-cache, so a new deploy is picked up on reload.
Register this last, after every API router, so explicit routes always win.
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

RESERVED_PREFIXES = ("/v1", "/v2", "/api", "/docs", "/redoc", "/openapi.json", "/healthz", "/readyz", "/metrics")


def _is_reserved(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in RESERVED_PREFIXES)


def _not_found() -> JSONResponse:
    return JSONResponse({"detail": "Not Found"}, status_code=404)


def mount_spa(app: FastAPI, static_dir: Path) -> None:
    index = static_dir / "index.html"
    assets_dir = (static_dir / "assets").resolve()

    @app.get("/assets/{file_path:path}", include_in_schema=False)
    def asset(file_path: str):
        target = (assets_dir / file_path).resolve()
        if not target.is_file() or assets_dir not in target.parents:
            return _not_found()
        return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"})

    @app.get("/", include_in_schema=False)
    def root():
        return _index(index)

    @app.get("/{full_path:path}", include_in_schema=False)
    def client_route(full_path: str):
        path = "/" + full_path
        if _is_reserved(path):
            return _not_found()
        last_segment = full_path.rsplit("/", 1)[-1]
        if "." in last_segment:  # a file request such as /favicon.ico that does not exist
            return _not_found()
        return _index(index)


def _index(index: Path):
    if not index.is_file():
        return JSONResponse({"detail": "Application build is missing"}, status_code=503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
