from __future__ import annotations

import time
import uuid
from typing import Any, cast

from app.models.requests import ChatCompletionRequest, ChatMessage
from app.models.responses import (
    ChatCompletionChoice,
    ChatCompletionResponse,
    ChatCompletionResponseMessage,
    ChatCompletionUsage,
)
from app.models.responses_api import (
    ResponseCreateRequest,
    ResponseObject,
    ResponseOutputMessage,
    ResponseOutputText,
    ResponsesInputMessage,
)


def chat_to_responses(chat: ChatCompletionRequest) -> ResponseCreateRequest:
    payload = chat.model_dump(exclude_none=True)
    messages = payload.pop("messages", [])
    stream = bool(payload.pop("stream", False))
    model = str(payload.pop("model", chat.model))

    # Always use list format for broad backend compatibility.
    input_value: list[ResponsesInputMessage] = [
        ResponsesInputMessage(role=m.get("role", "user"), content=m.get("content"))
        for m in messages
    ]

    return ResponseCreateRequest(**{**payload, "model": model, "input": input_value, "stream": stream})


def responses_to_chat(responses: ResponseCreateRequest) -> ChatCompletionRequest:
    payload = responses.model_dump(exclude_none=True)
    input_value = payload.pop("input", "")
    stream = bool(payload.pop("stream", False))
    model = str(payload.pop("model", responses.model))

    if isinstance(input_value, str):
        messages = [ChatMessage(role="user", content=input_value)]
    else:
        items = cast(list[Any], input_value)
        messages = []
        for item in items:
            if isinstance(item, ResponsesInputMessage):
                messages.append(ChatMessage(role=item.role, content=item.content))
            elif isinstance(item, dict):
                role = item.get("role", "user")
                content = item.get("content")
                messages.append(ChatMessage(role=role, content=content))
    return ChatCompletionRequest(**{**payload, "model": model, "messages": messages, "stream": stream})


def _extract_response_output_text(resp: ResponseObject | dict[str, Any]) -> str:
    output = resp.output if isinstance(resp, ResponseObject) else resp.get("output", [])
    chunks: list[str] = []
    for item in output or []:
        if isinstance(item, ResponseOutputMessage):
            for part in item.content:
                if isinstance(part, ResponseOutputText):
                    chunks.append(part.text)
                elif isinstance(part, dict) and part.get("type") == "output_text":
                    chunks.append(str(part.get("text", "")))
        elif isinstance(item, dict) and item.get("type") == "message":
            for part in item.get("content", []) or []:
                if isinstance(part, dict) and part.get("type") == "output_text":
                    chunks.append(str(part.get("text", "")))
    return "".join(chunks)


def response_object_to_chat_completion(resp: ResponseObject | dict[str, Any]) -> ChatCompletionResponse:
    message = ChatCompletionResponseMessage(role="assistant", content=_extract_response_output_text(resp))
    resp_id = resp.id if isinstance(resp, ResponseObject) else str(resp.get("id") or f"chatcmpl-{uuid.uuid4().hex}")
    created = resp.created if isinstance(resp, ResponseObject) else int(resp.get("created") or time.time())
    model = resp.model if isinstance(resp, ResponseObject) else str(resp.get("model") or "")
    return ChatCompletionResponse(
        id=resp_id,
        created=created,
        model=model,
        choices=[ChatCompletionChoice(index=0, message=message, finish_reason="stop")],
        usage=None,
    )


def chat_completion_to_response_object(chat: ChatCompletionResponse | dict[str, Any]) -> ResponseObject:
    chat_dict = chat.model_dump() if isinstance(chat, ChatCompletionResponse) else chat
    resp_id = str(chat_dict.get("id") or f"resp_{uuid.uuid4().hex}")
    created = int(chat_dict.get("created") or time.time())
    model = str(chat_dict.get("model") or "")

    content = ""
    try:
        choices = chat_dict.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            content = str(message.get("content") or "")
    except Exception:
        content = ""

    usage = chat_dict.get("usage") or None
    if isinstance(usage, dict):
        usage_obj: ChatCompletionUsage | None = ChatCompletionUsage(**usage)
    else:
        usage_obj = None

    output = [
        ResponseOutputMessage(
            role="assistant",
            content=[ResponseOutputText(text=content)],
        )
    ]

    return ResponseObject(id=resp_id, created=created, model=model, status="completed", output=output, usage=usage_obj)  # type: ignore[arg-type]
