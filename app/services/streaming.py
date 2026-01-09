from __future__ import annotations

import json
import time
import uuid
from collections.abc import Generator, Iterable
from typing import Any


def _to_dict(obj: Any) -> Any:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    return obj


def _json_dumps(data: Any) -> str:
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False, default=str)


def _responses_event_name_and_data(event: Any) -> tuple[str | None, Any]:
    payload = _to_dict(event)
    if isinstance(payload, dict):
        if isinstance(payload.get("event"), str) and "data" in payload:
            return payload.get("event"), payload.get("data")
        if isinstance(payload.get("type"), str):
            name = payload.get("type")
            data = {k: v for k, v in payload.items() if k != "type"}
            return name, data
    return None, payload


def responses_sse_events_from_responses_events(
    events: Iterable[Any],
    *,
    requested_model: str,
) -> Generator[dict[str, str], None, None]:
    for event in events:
        name, data = _responses_event_name_and_data(event)
        if isinstance(data, dict):
            if "model" in data:
                data["model"] = requested_model
            if isinstance(data.get("response"), dict) and "model" in data["response"]:
                data["response"]["model"] = requested_model

        if name is None:
            yield {"data": _json_dumps(data)}
            continue

        if isinstance(data, str):
            data_str = data
        else:
            data_str = _json_dumps(data)
        yield {"event": name, "data": data_str}


def chat_chunks_from_responses_events(
    events: Iterable[Any],
    *,
    requested_model: str,
) -> Generator[dict[str, Any], None, None]:
    chat_id = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    sent_role = False

    for event in events:
        name, data = _responses_event_name_and_data(event)
        if not sent_role:
            sent_role = True
            yield {
                "id": chat_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": requested_model,
                "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
            }

        if name == "response.output_text.delta":
            delta = None
            if isinstance(data, dict):
                if isinstance(data.get("delta"), str):
                    delta = data.get("delta")
                elif isinstance(data.get("data"), dict) and isinstance(data["data"].get("delta"), str):
                    delta = data["data"].get("delta")
            if isinstance(delta, str) and delta:
                yield {
                    "id": chat_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": requested_model,
                    "choices": [{"index": 0, "delta": {"content": delta}, "finish_reason": None}],
                }

        if name in ("response.completed", "response.failed", "response.cancelled"):
            break

    yield {
        "id": chat_id,
        "object": "chat.completion.chunk",
        "created": created,
        "model": requested_model,
        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
    }


def chat_completion_sse_events(
    chunks: Iterable[Any],
    *,
    requested_model: str,
) -> Generator[dict[str, str], None, None]:
    for chunk in chunks:
        payload = _to_dict(chunk)
        if isinstance(payload, dict):
            payload["model"] = requested_model
        yield {"data": _json_dumps(payload)}
    yield {"data": "[DONE]"}


def responses_sse_events_from_chat_chunks(
    chunks: Iterable[Any],
    *,
    requested_model: str,
) -> Generator[dict[str, str], None, None]:
    response_id = f"resp_{uuid.uuid4().hex}"
    created = int(time.time())

    yield {
        "event": "response.created",
        "data": _json_dumps(
            {
                "id": response_id,
                "object": "response",
                "created": created,
                "model": requested_model,
                "status": "in_progress",
            }
        ),
    }

    yield {
        "event": "response.output_item.added",
        "data": _json_dumps(
            {
                "output_index": 0,
                "item": {"type": "message", "role": "assistant", "content": []},
            }
        ),
    }

    full_text: list[str] = []
    for chunk in chunks:
        payload = _to_dict(chunk)
        try:
            delta = (
                (payload.get("choices") or [])[0]
                .get("delta", {})
                .get("content")
            )
        except Exception:
            delta = None
        if isinstance(delta, str) and delta:
            full_text.append(delta)
            yield {
                "event": "response.output_text.delta",
                "data": _json_dumps(
                    {
                        "output_index": 0,
                        "content_index": 0,
                        "delta": delta,
                    }
                ),
            }

    completed_text = "".join(full_text)
    yield {
        "event": "response.completed",
        "data": _json_dumps(
            {
                "id": response_id,
                "object": "response",
                "created": created,
                "model": requested_model,
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": completed_text}],
                    }
                ],
            }
        ),
    }
