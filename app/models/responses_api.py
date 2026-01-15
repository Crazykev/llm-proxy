from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ResponsesInputMessage(BaseModel):
    model_config = ConfigDict(extra="allow")

    role: Literal["system", "user", "assistant", "tool", "developer"]
    content: Any
    tool_call_id: str | None = None
    tool_calls: Any | None = None


class ResponseCreateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str
    input: str | list[ResponsesInputMessage] | list[dict[str, Any]]
    stream: bool | None = Field(default=False)


class ResponseOutputText(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["output_text"] = "output_text"
    text: str


class ResponseOutputMessage(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["message"] = "message"
    role: Literal["assistant"] = "assistant"
    content: list[Any] = Field(default_factory=list)


class ResponseAPIUsage(BaseModel):
    model_config = ConfigDict(extra="allow")

    # Common token usage fields (provider/backends may add more).
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    image_tokens: int | None = None


class ResponseObject(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    object: Literal["response"] = "response"
    created: int
    model: str
    status: str = "completed"
    # Responses API output items are heterogeneous (e.g. "message", "function_call", ...).
    # Keep this permissive and let converters interpret the structure.
    output: list[Any] = Field(default_factory=list)
    usage: ResponseAPIUsage | None = None
