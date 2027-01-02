"""Vercel Python ASGI entrypoint for SignalIntel FastAPI backend (M08.04).

Vercel detects the exported `app` ASGI callable in `api/index.py` when
Root Directory is set to `apps/api`. This reuses the single canonical
FastAPI application instance from `app.main` with all middleware,
exception handlers, and v1 routers intact.
"""

from app.main import app

__all__ = ["app"]
