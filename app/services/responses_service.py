from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import os

# LiteLLM crashes on import if LITELLM_LOG is set but empty (it does getattr(logging, "")).
# This can happen with docker-compose env var interpolation when the variable is unset.
if os.environ.get("LITELLM_LOG", "").strip() == "":
    os.environ.pop("LITELLM_LOG", None)

import litellm

from app.config import Settings
from app.models.converters import chat_completion_to_response_object, responses_to_chat
from app.models.responses_api import ResponseCreateRequest
from app.services.llm_service import (
    _apply_provider_api_base,
    _raise_as_proxy_error,
    _strip_temperature,
    backend_api_type_for_resolved_model,
    create_responses_api,
    resolve_model,
    stream_responses_api,
)


def _to_dict(obj: Any) -> Any:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        # Avoid noisy Pydantic serializer warnings from third-party models.
        try:
            return obj.model_dump(warnings="none", serialize_as_any=True)
        except TypeError:
            return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    return obj


def create_response(request: ResponseCreateRequest, *, settings: Settings) -> Any:
    requested_model = request.model
    resolved = resolve_model(requested_model, settings=settings)
    backend_api_type = backend_api_type_for_resolved_model(resolved, settings=settings)

    if backend_api_type == "responses":
        return create_responses_api(request, settings=settings)

    # Convert to chat completion, call litellm.completion, convert back.
    chat_req = responses_to_chat(request)
    chat_payload = chat_req.model_dump(exclude_none=True)
    chat_payload["model"] = resolved
    chat_payload["messages"] = [m.model_dump(exclude_none=True) for m in chat_req.messages]
    chat_payload.pop("stream", None)
    chat_payload.pop("stream_options", None)
    _apply_provider_api_base(chat_payload, resolved_model=resolved, settings=settings)
    _strip_temperature(chat_payload, settings=settings)
    try:
        chat_resp = litellm.completion(**chat_payload)
    except Exception as exc:
        raise _raise_as_proxy_error(exc) from exc

    resp_obj = chat_completion_to_response_object(_to_dict(chat_resp))
    out = resp_obj.model_dump(exclude_none=True)
    out["model"] = requested_model
    return out


def stream_response_via_responses_events(
    request: ResponseCreateRequest,
    *,
    settings: Settings,
) -> Iterable[Any]:
    return stream_responses_api(request, settings=settings)


def stream_response_via_chat_chunks(
    request: ResponseCreateRequest,
    *,
    settings: Settings,
) -> Iterable[Any]:
    requested_model = request.model
    resolved = resolve_model(requested_model, settings=settings)
    backend_api_type = backend_api_type_for_resolved_model(resolved, settings=settings)
    if backend_api_type == "responses":
        return stream_responses_api(request, settings=settings)

    chat_req = responses_to_chat(request)
    payload = chat_req.model_dump(exclude_none=True)
    payload["model"] = resolved
    payload["messages"] = [m.model_dump(exclude_none=True) for m in chat_req.messages]
    payload["stream"] = True
    payload.pop("stream_options", None)
    _apply_provider_api_base(payload, resolved_model=resolved, settings=settings)
    _strip_temperature(payload, settings=settings)
    try:
        return litellm.completion(**payload)
    except Exception as exc:
        raise _raise_as_proxy_error(exc) from exc
