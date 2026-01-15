from __future__ import annotations

from contextlib import asynccontextmanager

import warnings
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
from app.services.litellm_patches import patch_responses_api_usage_rewrite


log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings

    if settings.patch_litellm_responses_usage_rewrite:
        ok = patch_responses_api_usage_rewrite()
        log.info("llm_proxy.litellm_patch", patch="responses_api_usage_rewrite", applied=ok)

    if settings.suppress_pydantic_serializer_warnings:
        # LiteLLM/OpenAI response objects can contain type mismatches (e.g. `usage` as a dict)
        # that trigger Pydantic v2 serialization warnings. This does not affect the JSON output.
        warnings.filterwarnings(
            "ignore",
            category=UserWarning,
            module=r"pydantic\\.main",
            message=r"^Pydantic serializer warnings:",
        )

    # LiteLLM debug logging is controlled via LITELLM_LOG environment variable
    # We also call _turn_on_debug() to fully enable debugging and suppress warnings
    if settings.is_debug_enabled():
        import litellm
        litellm._turn_on_debug()
        log.info("llm_proxy.debug_enabled", litellm_debug_via_env=True)

    log.info("llm_proxy.startup", host=settings.host, port=settings.port, log_level=settings.log_level)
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
