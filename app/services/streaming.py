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
        # Streaming event objects may come from third-party libraries and can contain
        # type mismatches (e.g. `usage` as a dict). Silence serializer warnings here.
        try:
            return obj.model_dump(warnings="none", serialize_as_any=True)
        except TypeError:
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
    tool_call_id_to_index: dict[str, int] = {}
    tool_call_id_to_name: dict[str, str] = {}
    saw_tool_calls = False
    final_finish_reason = "stop"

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

        if name == "response.function_call.added":
            call_payload: Any = data
            if isinstance(data, dict):
                if isinstance(data.get("item"), dict):
                    call_payload = data.get("item")
                elif isinstance(data.get("function_call"), dict):
                    call_payload = data.get("function_call")
            if isinstance(call_payload, dict):
                call_id = str(call_payload.get("id") or call_payload.get("call_id") or f"call_{uuid.uuid4().hex}")
                if call_id not in tool_call_id_to_index:
                    tool_call_id_to_index[call_id] = len(tool_call_id_to_index)
                call_index = tool_call_id_to_index[call_id]

                name_value = call_payload.get("name")
                if name_value is None and isinstance(call_payload.get("function"), dict):
                    name_value = call_payload["function"].get("name")
                if isinstance(name_value, str):
                    tool_call_id_to_name[call_id] = name_value

                saw_tool_calls = True
                yield {
                    "id": chat_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": requested_model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": call_index,
                                        "id": call_id,
                                        "type": "function",
                                        "function": {
                                            "name": tool_call_id_to_name.get(call_id, ""),
                                            "arguments": "",
                                        },
                                    }
                                ]
                            },
                            "finish_reason": None,
                        }
                    ],
                }

        if name == "response.function_call_arguments.delta":
            call_id: str | None = None
            delta: str | None = None
            if isinstance(data, dict):
                call_id = data.get("call_id") or data.get("id")
                if isinstance(data.get("delta"), str):
                    delta = data.get("delta")
                elif isinstance(data.get("data"), dict) and isinstance(data["data"].get("delta"), str):
                    delta = data["data"].get("delta")
                if call_id is None and isinstance(data.get("item"), dict):
                    call_id = data["item"].get("id") or data["item"].get("call_id")
            if isinstance(call_id, str) and isinstance(delta, str) and delta:
                if call_id not in tool_call_id_to_index:
                    tool_call_id_to_index[call_id] = len(tool_call_id_to_index)
                call_index = tool_call_id_to_index[call_id]
                saw_tool_calls = True
                yield {
                    "id": chat_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": requested_model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": call_index,
                                        "function": {"arguments": delta},
                                    }
                                ]
                            },
                            "finish_reason": None,
                        }
                    ],
                }

        if name in ("response.completed", "response.failed", "response.cancelled"):
            if name == "response.completed" and isinstance(data, dict):
                resp_payload: Any = data.get("response") if isinstance(data.get("response"), dict) else data
                if isinstance(resp_payload, dict) and str(resp_payload.get("status") or "") == "requires_action":
                    saw_tool_calls = True
            break

    if saw_tool_calls:
        final_finish_reason = "tool_calls"

    yield {
        "id": chat_id,
        "object": "chat.completion.chunk",
        "created": created,
        "model": requested_model,
        "choices": [{"index": 0, "delta": {}, "finish_reason": final_finish_reason}],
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

    content_items: list[dict[str, Any]] = []
    output_text_index: int | None = None
    tool_call_content_index_by_index: dict[int, int] = {}
    tool_call_state_by_index: dict[int, dict[str, Any]] = {}
    finish_reason_seen: str | None = None

    for chunk in chunks:
        payload = _to_dict(chunk)
        choice0: dict[str, Any] = {}
        try:
            choice0 = (payload.get("choices") or [])[0] or {}
        except Exception:
            choice0 = {}

        if isinstance(choice0.get("finish_reason"), str):
            finish_reason_seen = choice0.get("finish_reason")

        delta_obj = choice0.get("delta") or {}
        if isinstance(delta_obj, dict):
            text_delta = delta_obj.get("content")
            if isinstance(text_delta, str) and text_delta:
                if output_text_index is None:
                    output_text_index = len(content_items)
                    content_items.append({"type": "output_text", "text": ""})
                content_items[output_text_index]["text"] = str(content_items[output_text_index].get("text") or "") + text_delta
                yield {
                    "event": "response.output_text.delta",
                    "data": _json_dumps(
                        {
                            "output_index": 0,
                            "content_index": output_text_index,
                            "delta": text_delta,
                        }
                    ),
                }

            tool_deltas = delta_obj.get("tool_calls")
            if isinstance(tool_deltas, list):
                for tool_delta in tool_deltas:
                    if not isinstance(tool_delta, dict):
                        continue
                    call_index = tool_delta.get("index")
                    if not isinstance(call_index, int):
                        continue

                    state = tool_call_state_by_index.setdefault(call_index, {"id": None, "name": None, "arguments": ""})
                    if isinstance(tool_delta.get("id"), str):
                        state["id"] = tool_delta.get("id")

                    function_obj = tool_delta.get("function")
                    if isinstance(function_obj, dict):
                        if isinstance(function_obj.get("name"), str):
                            state["name"] = function_obj.get("name")
                        arguments_delta = function_obj.get("arguments")
                    else:
                        arguments_delta = None

                    if call_index not in tool_call_content_index_by_index:
                        content_index = len(content_items)
                        tool_call_content_index_by_index[call_index] = content_index
                        call_id = str(state.get("id") or f"call_{uuid.uuid4().hex}")
                        state["id"] = call_id
                        name_value = str(state.get("name") or "")
                        item = {"type": "function_call", "id": call_id, "name": name_value, "arguments": ""}
                        content_items.append(item)
                        yield {
                            "event": "response.function_call.added",
                            "data": _json_dumps(
                                {
                                    "output_index": 0,
                                    "content_index": content_index,
                                    "item": item,
                                }
                            ),
                        }

                    if isinstance(arguments_delta, str) and arguments_delta:
                        content_index = tool_call_content_index_by_index[call_index]
                        content_items[content_index]["arguments"] = (
                            str(content_items[content_index].get("arguments") or "") + arguments_delta
                        )
                        state["arguments"] = str(state.get("arguments") or "") + arguments_delta
                        yield {
                            "event": "response.function_call_arguments.delta",
                            "data": _json_dumps(
                                {
                                    "output_index": 0,
                                    "content_index": content_index,
                                    "call_id": state.get("id"),
                                    "delta": arguments_delta,
                                }
                            ),
                        }

    if output_text_index is None and not content_items:
        output_text_index = 0
        content_items.append({"type": "output_text", "text": ""})

    status = "requires_action" if (finish_reason_seen == "tool_calls" or tool_call_content_index_by_index) else "completed"
    yield {
        "event": "response.completed",
        "data": _json_dumps(
            {
                "id": response_id,
                "object": "response",
                "created": created,
                "model": requested_model,
                "status": status,
                "output": [
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": content_items,
                    }
                ],
            }
        ),
    }
