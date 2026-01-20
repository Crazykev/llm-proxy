from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ResponsesInputMessage(BaseModel):
    model_config = ConfigDict(extra="allow")

    role: Literal["system", "user", "assistant", "tool", "developer"]
    content: Any
    tool_call_id: str | None = None
    tool_calls: Any | None = None


class ResponseInputItem(BaseModel):
    """Typed input item base for Responses-style `input` arrays."""

    model_config = ConfigDict(extra="allow")

    type: str


class ResponseInputMessage(ResponseInputItem):
    model_config = ConfigDict(extra="allow")

    type: Literal["message"] = "message"
    role: Literal["user", "assistant", "system", "developer"]
    content: str | list[dict[str, Any]]


class ResponseInputFunctionCall(ResponseInputItem):
    model_config = ConfigDict(extra="allow")

    type: Literal["function_call"] = "function_call"
    # Providers vary on whether this is called `id` or `call_id`.
    id: str | None = None
    call_id: str | None = None
    name: str | None = None
    arguments: str | None = None


class ResponseInputFunctionCallOutput(ResponseInputItem):
    model_config = ConfigDict(extra="allow")

    type: Literal["function_call_output"] = "function_call_output"
    call_id: str
    output: str


class ResponseInputReasoning(ResponseInputItem):
    model_config = ConfigDict(extra="allow")

    type: Literal["reasoning"] = "reasoning"
    id: str | None = None
    content: str | None = None


class ResponseCreateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str
    input: str | list[ResponsesInputMessage] | list[ResponseInputItem] | list[dict[str, Any]]
    stream: bool | None = Field(default=False)

    # System-level instruction text.
    instructions: str | None = None

    # Modalities + reasoning configuration (varies by model).
    modalities: list[Literal["text", "image", "audio"]] | None = None
    reasoning: dict[str, Any] | None = None

    # Output format configuration (varies by backend; commonly includes text format settings).
    text: dict[str, Any] | None = None

    # Multi-turn conversation state.
    previous_response_id: str | None = None

    # Tools.
    tools: Any | None = None
    tool_choice: Any | None = None
    parallel_tool_calls: bool | None = None

    # Metadata.
    metadata: dict[str, str] | None = None

    # Sampling / length.
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    max_completion_tokens: int | None = None


class ResponseOutputText(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["output_text"] = "output_text"
    text: str


class ResponseOutputRefusal(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["refusal"] = "refusal"
    refusal: str


class ResponseOutputReasoning(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["reasoning"] = "reasoning"
    id: str | None = None
    content: str | None = None


class ResponseOutputFunctionCall(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["function_call"] = "function_call"
    id: str | None = None
    call_id: str | None = None
    name: str
    arguments: str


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
    reasoning_tokens: int | None = None
    cached_tokens: int | None = None
    audio_tokens: int | None = None


class ResponseObject(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    object: Literal["response"] = "response"
    created: int
    model: str
    status: str = "completed"
    incomplete_details: dict[str, Any] | None = None
    reasoning_content: list[Any] | None = None
    # Responses API output items are heterogeneous (e.g. "message", "function_call", ...).
    # Keep this permissive and let converters interpret the structure.
    output: list[Any] = Field(default_factory=list)
    usage: ResponseAPIUsage | None = None
