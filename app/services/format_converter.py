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
    import time
    import uuid

    obj = detect_object_type(payload)
    if obj == "response":
        if isinstance(payload, ResponseObject):
            if isinstance(payload.usage, dict):
                from app.models.responses_api import ResponseAPIUsage

                payload.usage = ResponseAPIUsage(**payload.usage)
            return payload
        if isinstance(payload, dict):
            payload_copy = dict(payload)
            # Ensure required fields have defaults
            payload_copy.setdefault("id", f"resp_{uuid.uuid4().hex}")
            payload_copy.setdefault("created", int(time.time()))
            payload_copy.setdefault("model", "unknown")
            payload_copy.setdefault("status", "completed")
            payload_copy.setdefault("output", [])

            usage_data = payload_copy.get("usage")
            if isinstance(usage_data, dict):
                from app.models.responses_api import ResponseAPIUsage

                payload_copy["usage"] = ResponseAPIUsage(**usage_data)
            return ResponseObject(**payload_copy)
        return ResponseObject(**payload)
    if obj == "chat.completion":
        return chat_completion_to_response_object(payload)

    # For unknown types, add defaults
    if isinstance(payload, dict):
        payload_copy = dict(payload)
        payload_copy.setdefault("id", f"resp_{uuid.uuid4().hex}")
        payload_copy.setdefault("created", int(time.time()))
        payload_copy.setdefault("model", "unknown")
        payload_copy.setdefault("status", "completed")
        payload_copy.setdefault("output", [])
        return ResponseObject(**payload_copy)
    return ResponseObject(**payload)
