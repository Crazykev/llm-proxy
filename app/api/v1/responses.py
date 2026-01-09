from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from app.config import Settings, get_settings
from app.core.auth import require_bearer_token
from app.models.responses_api import ResponseCreateRequest
from app.services.llm_service import backend_api_type_for_resolved_model, resolve_model
from app.services.responses_service import (
    create_response,
    stream_response_via_chat_chunks,
    stream_response_via_responses_events,
)
from app.services.streaming import (
    responses_sse_events_from_chat_chunks,
    responses_sse_events_from_responses_events,
)


router = APIRouter()


@router.post("/responses")
def responses_create(
    request: ResponseCreateRequest,
    _: str = Depends(require_bearer_token),
    settings: Settings = Depends(get_settings),
):
    if request.stream:
        resolved_model = resolve_model(request.model, settings=settings)
        backend_api_type = backend_api_type_for_resolved_model(resolved_model, settings=settings)
        if backend_api_type == "responses":
            events = stream_response_via_responses_events(request, settings=settings)
            return EventSourceResponse(
                responses_sse_events_from_responses_events(events, requested_model=request.model),
                media_type="text/event-stream",
            )
        chunks = stream_response_via_chat_chunks(request, settings=settings)
        return EventSourceResponse(
            responses_sse_events_from_chat_chunks(chunks, requested_model=request.model),
            media_type="text/event-stream",
        )

    payload = create_response(request, settings=settings)
    return JSONResponse(content=payload)
