from __future__ import annotations

import json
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
    ResponseAPIUsage,
    ResponseInputItem,
    ResponseObject,
    ResponseOutputMessage,
    ResponseOutputText,
    ResponsesInputMessage,
)

def convert_tools_chat_to_responses(tools: Any) -> Any:
    """
    Convert Chat Completions-style tools to Responses API-style tools.

    Chat Completions typically uses:
      {"type":"function","function":{"name":...,"description":...,"parameters":...,"strict":...}}

    Responses API expects a flattened schema:
      {"type":"function","name":...,"description":...,"parameters":...,"strict":...}
    """
    if not isinstance(tools, list):
        return tools
    converted: list[Any] = []
    for tool in tools:
        if not isinstance(tool, dict):
            converted.append(tool)
            continue
        tool_dict = dict(tool)

        if tool_dict.get("type") == "function":
            function = tool_dict.get("function")

            # If the tool is already flattened, keep it as-is (but normalize schema key).
            if "name" in tool_dict and not isinstance(function, dict):
                if "parameters" not in tool_dict and "input_schema" in tool_dict:
                    tool_dict["parameters"] = tool_dict.pop("input_schema")
                converted.append(tool_dict)
                continue

            # Convert nested function shape -> flattened Responses API shape.
            if isinstance(function, dict):
                function_dict = dict(function)
                name = tool_dict.get("name") or function_dict.get("name")
                description = tool_dict.get("description") or function_dict.get("description")
                strict = tool_dict.get("strict") if "strict" in tool_dict else function_dict.get("strict")
                parameters = tool_dict.get("parameters")
                if parameters is None:
                    parameters = function_dict.get("parameters")
                if parameters is None:
                    parameters = function_dict.get("input_schema")

                flattened = dict(tool_dict)
                flattened.pop("function", None)
                flattened.pop("input_schema", None)
                if name is not None:
                    flattened["name"] = name
                if description is not None:
                    flattened["description"] = description
                if parameters is not None:
                    flattened["parameters"] = parameters
                if strict is not None:
                    flattened["strict"] = strict
                converted.append(flattened)
                continue

        converted.append(tool_dict)
    return converted


def convert_tools_responses_to_chat(tools: Any) -> Any:
    """
    Convert Responses API-style tools to Chat Completions-style tools.

    Responses API typically uses:
      {"type":"function","name":...,"description":...,"parameters":...,"strict":...}

    Chat Completions expects:
      {"type":"function","function":{"name":...,"description":...,"parameters":...,"strict":...}}
    """
    if not isinstance(tools, list):
        return tools
    converted: list[Any] = []
    for tool in tools:
        if not isinstance(tool, dict):
            converted.append(tool)
            continue
        tool_dict = dict(tool)

        if tool_dict.get("type") == "function":
            function = tool_dict.get("function")

            # Nested function schema (Chat-style) might already be present; just normalize schema key.
            if isinstance(function, dict):
                function_dict = dict(function)
                if "parameters" not in function_dict and "input_schema" in function_dict:
                    function_dict["parameters"] = function_dict.pop("input_schema")
                tool_dict["function"] = function_dict
                converted.append(tool_dict)
                continue

            # Flattened Responses schema -> nested Chat schema.
            if "name" in tool_dict:
                function_dict: dict[str, Any] = {"name": tool_dict.get("name")}
                if "description" in tool_dict:
                    function_dict["description"] = tool_dict.get("description")
                if "parameters" in tool_dict:
                    function_dict["parameters"] = tool_dict.get("parameters")
                elif "input_schema" in tool_dict:
                    function_dict["parameters"] = tool_dict.get("input_schema")
                if "strict" in tool_dict:
                    function_dict["strict"] = tool_dict.get("strict")

                nested = dict(tool_dict)
                for k in ("name", "description", "parameters", "input_schema", "strict"):
                    nested.pop(k, None)
                nested["function"] = function_dict
                converted.append(nested)
                continue

        converted.append(tool_dict)
    return converted


def convert_tool_choice_chat_to_responses(tool_choice: Any) -> Any:
    # Chat Completions may use: {"type":"function","function":{"name":"..."}}.
    # Responses API expects: {"type":"function","name":"..."}.
    if not isinstance(tool_choice, dict):
        return tool_choice
    tc = dict(tool_choice)
    if tc.get("type") != "function":
        return tool_choice
    name = tc.get("name")
    function = tc.get("function")
    if name is None and isinstance(function, dict):
        name = function.get("name")
    if name is None:
        return tool_choice
    out: dict[str, Any] = {"type": "function", "name": name}
    for k, v in tc.items():
        if k in ("type", "name", "function"):
            continue
        out[k] = v
    return out


def convert_tool_choice_responses_to_chat(tool_choice: Any) -> Any:
    if isinstance(tool_choice, str) and tool_choice == "required":
        return "auto"
    # Responses API may use: {"type":"function","name":"..."}.
    # Chat Completions expects: {"type":"function","function":{"name":"..."}}.
    if not isinstance(tool_choice, dict):
        return tool_choice
    tc = dict(tool_choice)
    if tc.get("type") != "function":
        return tool_choice
    name = tc.get("name")
    function = tc.get("function")
    if name is None and isinstance(function, dict):
        name = function.get("name")
    if name is None:
        return tool_choice
    out: dict[str, Any] = {"type": "function", "function": {"name": name}}
    for k, v in tc.items():
        if k in ("type", "name", "function"):
            continue
        out[k] = v
    return out


def convert_content_chat_to_responses(content: Any) -> Any:
    """
    Convert Chat Completions message content into Responses API content.

    Rules:
    - str/None: pass through unchanged (backward compatible).
    - list parts:
      - {"type":"text"} -> {"type":"input_text"}
      - {"type":"image_url","image_url":{"url":...,"detail":...}} -> {"type":"input_image","image_url": "...", "detail": ...}
      - unknown types: pass through unchanged
    """
    if not isinstance(content, list):
        return content

    out: list[Any] = []
    for part in content:
        if not isinstance(part, dict):
            out.append(part)
            continue

        part_type = part.get("type")
        if part_type == "text":
            p = dict(part)
            p["type"] = "input_text"
            out.append(p)
            continue

        if part_type == "image_url":
            nested = part.get("image_url")
            url: Any = None
            detail: Any = None

            if isinstance(nested, dict):
                url = nested.get("url")
                detail = nested.get("detail")
            elif isinstance(nested, str):
                # Some clients may send a flat string already.
                url = nested

            # Prefer the nested detail, but support top-level detail too.
            if detail is None and "detail" in part:
                detail = part.get("detail")

            # If we can't find a usable URL, keep the part unchanged.
            if url is None:
                out.append(dict(part))
                continue

            p = {k: v for k, v in part.items() if k not in ("type", "image_url")}
            p["type"] = "input_image"
            p["image_url"] = url
            if detail is not None:
                p["detail"] = detail
            out.append(p)
            continue

        out.append(dict(part))

    return out


def convert_content_responses_to_chat(content: Any) -> Any:
    """
    Convert Responses API message content into Chat Completions content.

    Rules:
    - str/None: pass through unchanged (backward compatible).
    - list parts:
      - {"type":"input_text"} -> {"type":"text"}
      - {"type":"input_image","image_url":"...","detail":"high"} -> {"type":"image_url","image_url":{"url":"...","detail":"high"}}
      - unknown types: pass through unchanged
    """
    if not isinstance(content, list):
        return content

    out: list[Any] = []
    for part in content:
        if not isinstance(part, dict):
            out.append(part)
            continue

        part_type = part.get("type")
        if part_type == "input_text":
            p = dict(part)
            p["type"] = "text"
            out.append(p)
            continue

        if part_type == "input_image":
            image_url_val: Any = part.get("image_url")
            detail: Any = part.get("detail")

            if isinstance(image_url_val, dict):
                # Some providers may already nest this.
                if detail is None:
                    detail = image_url_val.get("detail")
                image_url_val = image_url_val.get("url")

            if not isinstance(image_url_val, str):
                out.append(dict(part))
                continue

            p = {k: v for k, v in part.items() if k not in ("type", "image_url", "detail")}
            p["type"] = "image_url"
            nested: dict[str, Any] = {"url": image_url_val}
            if detail is not None:
                nested["detail"] = detail
            p["image_url"] = nested
            out.append(p)
            continue

        out.append(dict(part))

    return out


def chat_to_responses(chat: ChatCompletionRequest) -> ResponseCreateRequest:
    payload = chat.model_dump(exclude_none=True)
    messages = payload.pop("messages", [])
    stream = bool(payload.pop("stream", False))
    model = str(payload.pop("model", chat.model))

    tools = convert_tools_chat_to_responses(payload.pop("tools", None))
    tool_choice = convert_tool_choice_chat_to_responses(payload.pop("tool_choice", None))

    # Prefer `instructions` over `role=system` messages for better Responses API compatibility.
    system_chunks: list[str] = []

    # Always use list format for broad backend compatibility.
    #
    # Important: Chat Completions can include assistant `tool_calls` and `tool` role messages.
    # Many Responses API implementations do NOT accept `tool_calls` as a field on input messages.
    # Instead, represent tool calls / outputs as typed input items.
    input_value: list[dict[str, Any]] = []
    for m in messages:
        msg = dict(m) if isinstance(m, dict) else (m.model_dump(exclude_none=True) if hasattr(m, "model_dump") else {})
        role = str(msg.get("role") or "user")
        content = msg.get("content")

        if role == "system":
            # Accumulate system text for `instructions` and do not emit system messages into `input`.
            if content not in (None, ""):
                if isinstance(content, str):
                    system_chunks.append(content)
                else:
                    system_chunks.append(json.dumps(content, ensure_ascii=False, default=str))
            continue

        # Convert assistant tool calls into typed input items.
        tool_calls = msg.get("tool_calls")
        if role == "assistant" and isinstance(tool_calls, list):
            # Preserve any assistant text content (if present).
            if content not in (None, ""):
                input_value.append({"role": "assistant", "content": convert_content_chat_to_responses(content)})

            for tc in tool_calls:
                if not isinstance(tc, dict):
                    continue
                fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
                call_id = str(tc.get("id") or tc.get("call_id") or f"call_{uuid.uuid4().hex}")
                name = fn.get("name") or tc.get("name")
                arguments = fn.get("arguments") or tc.get("arguments") or ""
                input_value.append(
                    {
                        "type": "function_call",
                        "call_id": call_id,
                        "name": str(name or ""),
                        "arguments": str(arguments or ""),
                    }
                )
            continue

        # Convert tool outputs into typed input items.
        if role == "tool":
            call_id = msg.get("tool_call_id") or msg.get("call_id") or msg.get("id")
            output = content
            if not isinstance(output, str):
                output = json.dumps(output, ensure_ascii=False, default=str)
            if call_id is not None:
                input_value.append({"type": "function_call_output", "call_id": str(call_id), "output": output})
            else:
                # Fallback: send as plain text input if we can't link it to a call.
                input_value.append({"role": "user", "content": output})
            continue

        # Default: keep only role + content to avoid unknown-parameter rejections upstream.
        input_value.append({"role": role, "content": convert_content_chat_to_responses(content)})

    if system_chunks and payload.get("instructions") is None:
        payload["instructions"] = "\n\n".join(system_chunks)

    if tools is not None:
        payload["tools"] = tools
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice

    return ResponseCreateRequest(**{**payload, "model": model, "input": input_value, "stream": stream})


def responses_to_chat(responses: ResponseCreateRequest) -> ChatCompletionRequest:
    payload = responses.model_dump(exclude_none=True)
    input_value = payload.pop("input", "")
    stream = bool(payload.pop("stream", False))
    model = str(payload.pop("model", responses.model))

    tools = convert_tools_responses_to_chat(payload.pop("tools", None))
    tool_choice = convert_tool_choice_responses_to_chat(payload.pop("tool_choice", None))

    instructions = payload.pop("instructions", None)

    if isinstance(input_value, str):
        messages = [ChatMessage(role="user", content=input_value)]
    else:
        items = cast(list[Any], input_value)
        messages = []
        for item in items:
            if isinstance(item, ResponsesInputMessage):
                item_payload: dict[str, Any] = item.model_dump(exclude_none=True)
                item_payload.setdefault("content", item.content)
                messages.append(
                    ChatMessage(
                        **{
                            **item_payload,
                            "role": item.role,
                            "content": convert_content_responses_to_chat(item_payload.get("content")),
                        }
                    )
                )
            elif isinstance(item, ResponseInputItem):
                item_payload = item.model_dump(exclude_none=True)
                item_type = item_payload.get("type")
                if item_type == "message":
                    messages.append(
                        ChatMessage(
                            role=str(item_payload.get("role") or "user"),
                            content=convert_content_responses_to_chat(item_payload.get("content")),
                            name=item_payload.get("name"),
                        )
                    )
                elif item_type == "function_call_output":
                    call_id_val = item_payload.get("call_id") or item_payload.get("id")
                    messages.append(
                        ChatMessage(
                            role="tool",
                            tool_call_id=str(call_id_val) if call_id_val is not None else None,
                            content=item_payload.get("output"),
                        )
                    )
                elif item_type == "function_call":
                    call_id = str(item_payload.get("id") or item_payload.get("call_id") or f"call_{uuid.uuid4().hex}")
                    name = str(item_payload.get("name") or "")
                    arguments = str(item_payload.get("arguments") or "")
                    messages.append(
                        ChatMessage(
                            role="assistant",
                            content=None,
                            tool_calls=[
                                {
                                    "id": call_id,
                                    "type": "function",
                                    "function": {"name": name, "arguments": arguments},
                                }
                            ],
                        )
                    )
            elif isinstance(item, dict):
                item_payload = dict(item)
                item_type = item_payload.get("type")
                if item_type == "message":
                    messages.append(
                        ChatMessage(
                            role=str(item_payload.get("role") or "user"),
                            content=convert_content_responses_to_chat(item_payload.get("content")),
                            name=item_payload.get("name"),
                        )
                    )
                elif item_type == "function_call_output":
                    call_id_val = item_payload.get("call_id") or item_payload.get("id")
                    messages.append(
                        ChatMessage(
                            role="tool",
                            tool_call_id=str(call_id_val) if call_id_val is not None else None,
                            content=item_payload.get("output"),
                        )
                    )
                elif item_type == "function_call":
                    call_id = str(item_payload.get("id") or item_payload.get("call_id") or f"call_{uuid.uuid4().hex}")
                    name = str(item_payload.get("name") or "")
                    arguments = str(item_payload.get("arguments") or "")
                    messages.append(
                        ChatMessage(
                            role="assistant",
                            content=None,
                            tool_calls=[
                                {
                                    "id": call_id,
                                    "type": "function",
                                    "function": {"name": name, "arguments": arguments},
                                }
                            ],
                        )
                    )
                else:
                    item_payload.setdefault("role", "user")
                    item_payload.setdefault("content", None)
                    item_payload["content"] = convert_content_responses_to_chat(item_payload.get("content"))
                    messages.append(ChatMessage(**item_payload))

    if isinstance(instructions, str) and instructions.strip():
        messages = [ChatMessage(role="system", content=instructions)] + messages

    if tools is not None:
        payload["tools"] = tools
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice

    return ChatCompletionRequest(**{**payload, "model": model, "messages": messages, "stream": stream})


def _extract_response_output_text_and_tool_calls(
    resp: ResponseObject | dict[str, Any],
) -> tuple[str, list[dict[str, Any]]]:
    output = resp.output if isinstance(resp, ResponseObject) else resp.get("output", [])
    chunks: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    for item in output or []:
        if isinstance(item, ResponseOutputMessage):
            for part in item.content:
                if isinstance(part, ResponseOutputText):
                    chunks.append(part.text)
                elif isinstance(part, dict) and part.get("type") == "output_text":
                    chunks.append(str(part.get("text", "")))
                elif isinstance(part, dict) and part.get("type") == "function_call":
                    tool_calls.append(_response_function_call_part_to_chat_tool_call(part))
        elif isinstance(item, dict) and item.get("type") == "function_call":
            # Some providers return tool calls as top-level output items rather than as
            # parts inside a "message" output item.
            tool_calls.append(_response_function_call_part_to_chat_tool_call(item))
        elif isinstance(item, dict) and item.get("type") == "message":
            for part in item.get("content", []) or []:
                if isinstance(part, dict) and part.get("type") == "output_text":
                    chunks.append(str(part.get("text", "")))
                elif isinstance(part, dict) and part.get("type") == "function_call":
                    tool_calls.append(_response_function_call_part_to_chat_tool_call(part))
    return "".join(chunks), tool_calls


def _response_function_call_part_to_chat_tool_call(part: dict[str, Any]) -> dict[str, Any]:
    call_id = part.get("id") or part.get("call_id") or f"call_{uuid.uuid4().hex}"
    name = part.get("name")
    arguments = part.get("arguments")
    if name is None and isinstance(part.get("function"), dict):
        name = part["function"].get("name")
    if arguments is None and isinstance(part.get("function"), dict):
        arguments = part["function"].get("arguments")
    return {
        "id": str(call_id),
        "type": "function",
        "function": {
            "name": str(name or ""),
            "arguments": str(arguments or ""),
        },
    }


def response_object_to_chat_completion(resp: ResponseObject | dict[str, Any]) -> ChatCompletionResponse:
    output_text, tool_calls = _extract_response_output_text_and_tool_calls(resp)
    resp_status = resp.status if isinstance(resp, ResponseObject) else str(resp.get("status") or "")
    if resp_status == "requires_action" or tool_calls:
        finish_reason = "tool_calls"
    elif resp_status == "incomplete":
        finish_reason = "length"
    else:
        finish_reason = "stop"

    message = ChatCompletionResponseMessage(
        role="assistant",
        content=output_text or None,
        tool_calls=tool_calls or None,
    )
    resp_id = resp.id if isinstance(resp, ResponseObject) else str(resp.get("id") or f"chatcmpl-{uuid.uuid4().hex}")
    created = resp.created if isinstance(resp, ResponseObject) else int(resp.get("created") or time.time())
    model = resp.model if isinstance(resp, ResponseObject) else str(resp.get("model") or "")

    usage_payload: Any
    if isinstance(resp, ResponseObject):
        usage_payload = resp.usage.model_dump(exclude_none=True) if resp.usage else None
    else:
        usage_payload = resp.get("usage")
    usage_model: ChatCompletionUsage | None = None
    if isinstance(usage_payload, dict):
        mapped = dict(usage_payload)
        # Normalize common Responses usage keys into Chat Completions usage keys.
        if mapped.get("prompt_tokens") is None and mapped.get("input_tokens") is not None:
            mapped["prompt_tokens"] = mapped.get("input_tokens")
        if mapped.get("completion_tokens") is None and mapped.get("output_tokens") is not None:
            mapped["completion_tokens"] = mapped.get("output_tokens")
        if mapped.get("total_tokens") is None:
            prompt = mapped.get("prompt_tokens")
            completion = mapped.get("completion_tokens")
            if isinstance(prompt, int) and isinstance(completion, int):
                mapped["total_tokens"] = prompt + completion
        usage_model = ChatCompletionUsage(**mapped)

    # Preserve commonly-used OpenAI response fields if present in the raw payload.
    extras: dict[str, Any] = {}
    raw = resp.model_dump(exclude_none=True) if isinstance(resp, ResponseObject) else resp
    if isinstance(raw, dict):
        for k in ("system_fingerprint", "service_tier"):
            if raw.get(k) is not None:
                extras[k] = raw.get(k)

    return ChatCompletionResponse(
        id=resp_id,
        created=created,
        model=model,
        choices=[ChatCompletionChoice(index=0, message=message, finish_reason=finish_reason)],
        usage=usage_model,
        **extras,
    )


def chat_completion_to_response_object(chat: ChatCompletionResponse | dict[str, Any]) -> ResponseObject:
    chat_dict = chat.model_dump() if isinstance(chat, ChatCompletionResponse) else chat
    resp_id = str(chat_dict.get("id") or f"resp_{uuid.uuid4().hex}")
    created = int(chat_dict.get("created") or time.time())
    model = str(chat_dict.get("model") or "")

    content = ""
    tool_calls: Any = None
    finish_reason: str | None = None
    try:
        choices = chat_dict.get("choices") or []
        if choices:
            choice0 = choices[0] or {}
            message = choice0.get("message") or {}
            content = str(message.get("content") or "")
            tool_calls = message.get("tool_calls")
            finish_reason = choice0.get("finish_reason")
    except Exception:
        content = ""

    usage_payload = chat_dict.get("usage") or None
    usage_obj: ResponseAPIUsage | None = None
    if isinstance(usage_payload, dict):
        usage_obj = ResponseAPIUsage(**usage_payload)

    content_items: list[Any] = []
    if content:
        content_items.append({"type": "output_text", "text": content})

    function_call_items: list[dict[str, Any]] = []
    if isinstance(tool_calls, list):
        for tool_call in tool_calls:
            if not isinstance(tool_call, dict):
                continue
            function = tool_call.get("function")
            name = None
            arguments = None
            if isinstance(function, dict):
                name = function.get("name")
                arguments = function.get("arguments")
            if name is None:
                name = tool_call.get("name")
            if arguments is None:
                arguments = tool_call.get("arguments")
            function_call_items.append(
                {
                    "type": "function_call",
                    "id": str(tool_call.get("id") or f"call_{uuid.uuid4().hex}"),
                    "name": str(name or ""),
                    "arguments": str(arguments or ""),
                }
            )

    content_items.extend(function_call_items)

    status = "requires_action" if (finish_reason == "tool_calls" or function_call_items) else "completed"
    output = [
        ResponseOutputMessage(
            role="assistant",
            content=content_items or [{"type": "output_text", "text": ""}],
        )
    ]

    extras: dict[str, Any] = {}
    for k in ("system_fingerprint", "service_tier"):
        if chat_dict.get(k) is not None:
            extras[k] = chat_dict.get(k)

    return ResponseObject(id=resp_id, created=created, model=model, status=status, output=output, usage=usage_obj, **extras)
