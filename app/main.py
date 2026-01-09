from __future__ import annotations

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import router as v1_router
from app.config import get_settings
from app.core.errors import (
    http_exception_handler,
    proxy_error_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.exceptions import ProxyError


log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    log.info("llm_proxy.startup", host=settings.host, port=settings.port)
    yield
    log.info("llm_proxy.shutdown")


app = FastAPI(title="LLM Proxy", version="0.1.0", lifespan=lifespan)

settings = get_settings()
origins = settings.get_cors_allow_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(ProxyError, proxy_error_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

app.include_router(v1_router)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}

