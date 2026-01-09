from __future__ import annotations

from typing import Any

from app.models.converters import chat_completion_to_response_object, response_object_to_chat_completion
from app.models.responses import ChatCompletionResponse
from app.models.responses_api import ResponseObject


def detect_object_type(payload: Any) -> str | None:
    if isinstance(payload, dict):
        obj = payload.get("object")
        if isinstance(obj, str):
            return obj
    if isinstance(payload, ChatCompletionResponse):
        return payload.object
    if isinstance(payload, ResponseObject):
        return payload.object
    return None


def ensure_chat_completion(payload: Any) -> ChatCompletionResponse:
    obj = detect_object_type(payload)
    if obj == "chat.completion":
        return payload if isinstance(payload, ChatCompletionResponse) else ChatCompletionResponse(**payload)
    if obj == "response":
        return response_object_to_chat_completion(payload)
    return ChatCompletionResponse(**payload)


def ensure_response_object(payload: Any) -> ResponseObject:
    obj = detect_object_type(payload)
    if obj == "response":
        return payload if isinstance(payload, ResponseObject) else ResponseObject(**payload)
    if obj == "chat.completion":
        return chat_completion_to_response_object(payload)
    return ResponseObject(**payload)

