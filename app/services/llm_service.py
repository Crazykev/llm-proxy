from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import litellm

from app.config import Settings
from app.core.exceptions import InvalidRequestError, ProxyError, RateLimitError
from app.models.converters import chat_to_responses, response_object_to_chat_completion
from app.models.requests import ChatCompletionRequest
from app.models.responses_api import ResponseCreateRequest
from app.services.format_converter import ensure_chat_completion
from app.services.format_converter import ensure_response_object
from app.services.streaming import chat_chunks_from_responses_events


def resolve_model(model: str, *, settings: Settings) -> str:
    aliases = settings.get_model_aliases()
    if model in aliases:
        return aliases[model]
    if "/" in model:
        return model
    provider = settings.default_provider.strip()
    return f"{provider}/{model}" if provider else model


def _to_dict(obj: Any) -> Any:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    return obj


def _raise_as_proxy_error(exc: Exception) -> ProxyError:
    status = getattr(exc, "status_code", None)
    message = str(getattr(exc, "message", None) or exc)

    if status == 429:
        return RateLimitError(message)
    if status in (400, 404, 422):
        return InvalidRequestError(message)
    return ProxyError(message, status_code=int(status or 500))


def backend_api_type_for_resolved_model(resolved_model: str, *, settings: Settings) -> str:
    if "/" not in resolved_model:
        return "chat_completions"
    provider = resolved_model.split("/", 1)[0].strip().lower()
    return settings.get_backend_api_type(provider)


def _apply_provider_api_base(payload: dict[str, Any], *, resolved_model: str, settings: Settings) -> None:
    if "/" not in resolved_model:
        return
    provider = resolved_model.split("/", 1)[0].strip().lower()
    if provider == "openai" and settings.openai_api_base is not None:
        base = settings.openai_api_base.strip()
        if base:
            payload["api_base"] = base
    if provider == "gemini" and settings.gemini_api_base is not None:
        base = settings.gemini_api_base.strip()
        if base:
            payload["api_base"] = base


def create_responses_api(request: ResponseCreateRequest, *, settings: Settings) -> Any:
    payload = request.model_dump(exclude_none=True)
    requested_model = str(payload.get("model", request.model))
    resolved_model = resolve_model(requested_model, settings=settings)
    payload["model"] = resolved_model
    payload.pop("stream", None)
    payload.pop("stream_options", None)
    _apply_provider_api_base(payload, resolved_model=resolved_model, settings=settings)

    try:
        resp = litellm.responses(**payload)  # type: ignore[attr-defined]
    except Exception as exc:
        raise _raise_as_proxy_error(exc) from exc

    normalized = ensure_response_object(_to_dict(resp))
    out = normalized.model_dump(exclude_none=True)
    out["model"] = requested_model
    return out


def stream_responses_api(request: ResponseCreateRequest, *, settings: Settings) -> Iterable[Any]:
    payload = request.model_dump(exclude_none=True)
    requested_model = str(payload.get("model", request.model))
    resolved_model = resolve_model(requested_model, settings=settings)
    payload["model"] = resolved_model
    payload["stream"] = True
    payload.pop("stream_options", None)
    _apply_provider_api_base(payload, resolved_model=resolved_model, settings=settings)

    try:
        return litellm.responses(**payload)  # type: ignore[attr-defined]
    except Exception as exc:
        raise _raise_as_proxy_error(exc) from exc


def create_chat_completion(request: ChatCompletionRequest, *, settings: Settings) -> Any:
    payload = request.model_dump(exclude_none=True)
    requested_model = payload.get("model", request.model)
    resolved_model = resolve_model(requested_model, settings=settings)
    backend_api_type = backend_api_type_for_resolved_model(resolved_model, settings=settings)

    if backend_api_type == "responses":
        responses_req = chat_to_responses(request)
        resp_payload = create_responses_api(responses_req, settings=settings)
        chat_resp = response_object_to_chat_completion(resp_payload).model_dump(exclude_none=True)
        chat_resp["model"] = requested_model
        return chat_resp

    payload["model"] = resolved_model
    payload["messages"] = [m.model_dump(exclude_none=True) for m in request.messages]
    payload.pop("stream", None)
    payload.pop("stream_options", None)
    _apply_provider_api_base(payload, resolved_model=resolved_model, settings=settings)

    try:
        resp = litellm.completion(**payload)
    except Exception as exc:
        raise _raise_as_proxy_error(exc) from exc

    normalized = ensure_chat_completion(_to_dict(resp))
    out = normalized.model_dump(exclude_none=True)
    out["model"] = requested_model
    return out


def stream_chat_completion(request: ChatCompletionRequest, *, settings: Settings) -> Iterable[Any]:
    payload = request.model_dump(exclude_none=True)
    requested_model = payload.get("model", request.model)
    resolved_model = resolve_model(requested_model, settings=settings)
    backend_api_type = backend_api_type_for_resolved_model(resolved_model, settings=settings)

    if backend_api_type == "responses":
        responses_req = chat_to_responses(request)
        events = stream_responses_api(responses_req, settings=settings)
        return chat_chunks_from_responses_events(events, requested_model=str(requested_model))

    payload["model"] = resolved_model
    payload["messages"] = [m.model_dump(exclude_none=True) for m in request.messages]
    payload["stream"] = True
    payload.pop("stream_options", None)
    _apply_provider_api_base(payload, resolved_model=resolved_model, settings=settings)

    try:
        return litellm.completion(**payload)
    except Exception as exc:
        raise _raise_as_proxy_error(exc) from exc
