from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from app.config import Settings, get_settings
from app.core.auth import require_bearer_token
from app.models.converters import chat_to_responses, response_object_to_chat_completion
from app.models.requests import ChatCompletionRequest
from app.services.llm_service import (
    backend_api_type_for_resolved_model,
    create_chat_completion,
    create_responses_api,
    resolve_model,
    stream_chat_completion,
    stream_responses_api,
)
from app.services.streaming import chat_chunks_from_responses_events, chat_completion_sse_events


router = APIRouter()


@router.post("/chat/completions")
def chat_completions(
    request: ChatCompletionRequest,
    _: str = Depends(require_bearer_token),
    settings: Settings = Depends(get_settings),
):
    resolved_model = resolve_model(request.model, settings=settings)
    backend_api_type = backend_api_type_for_resolved_model(resolved_model, settings=settings)

    if request.stream:
        if backend_api_type == "responses":
            responses_req = chat_to_responses(request)
            events = stream_responses_api(responses_req, settings=settings)
            chunks = chat_chunks_from_responses_events(events, requested_model=request.model)
        else:
            chunks = stream_chat_completion(request, settings=settings)
        return EventSourceResponse(
            chat_completion_sse_events(chunks, requested_model=request.model),
            media_type="text/event-stream",
        )

    if backend_api_type == "responses":
        responses_req = chat_to_responses(request)
        resp_payload = create_responses_api(responses_req, settings=settings)
        payload = response_object_to_chat_completion(resp_payload).model_dump(exclude_none=True)
        payload["model"] = request.model
    else:
        payload = create_chat_completion(request, settings=settings)
    return JSONResponse(content=payload)
