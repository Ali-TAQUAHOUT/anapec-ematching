"""Application FastAPI : assemblage, middlewares, supervision des requêtes."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from . import __version__, routes_catalog, routes_matching
from .config import Settings
from .context import AppContext
from .errors import install_error_handlers
from .matching import Matcher
from .monitoring import MetricsRegistry
from .prom import PrometheusMetrics, install_prometheus
from .seeding import seed_if_empty
from .store import Store
from .taxonomy import Taxonomy
from .ui import install_ui

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}


def build_context(settings: Settings) -> AppContext:
    """Assemble les objets partagés à partir des paramètres."""
    taxonomy = Taxonomy()
    return AppContext(
        settings=settings,
        store=Store(settings.db_path),
        taxonomy=taxonomy,
        matcher=Matcher(taxonomy, settings.weights, settings.model_version),
        metrics=MetricsRegistry(),
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Crée l'application (utilisée par uvicorn et par les tests)."""
    settings = settings or Settings.from_env()
    ctx = build_context(settings)
    seed_if_empty(ctx, settings.seed_dir)
    prom = PrometheusMetrics(ctx)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        ctx.store.close()

    app = FastAPI(
        lifespan=lifespan,
        title="ANAPEC e-matching (prototype)",
        version=__version__,
        description="Rapprochement explicable offres / chercheurs d'emploi.",
    )
    app.state.ctx = ctx
    install_error_handlers(app)
    app.include_router(routes_matching.build_router(ctx, prom))
    app.include_router(routes_catalog.build_router(ctx))

    @app.middleware("http")
    async def observe(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        label = f"{request.method} {getattr(route, 'path', request.url.path)}"
        ctx.metrics.record(label, time.perf_counter() - started, response.status_code)
        response.headers["X-Request-Id"] = uuid.uuid4().hex
        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value
        return response

    install_prometheus(app, prom)
    install_ui(app)
    return app


def app_factory() -> FastAPI:
    """Point d'entrée pour `uvicorn --factory ematching.api:app_factory`."""
    return create_app()
