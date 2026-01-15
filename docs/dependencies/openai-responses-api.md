# OpenAI Responses API Reference

> **Source:** https://platform.openai.com/docs/api-reference/responses
> **Downloaded:** 2026-01-15
> **Purpose:** Reference documentation for implementing OpenAI Responses API compatibility in this proxy service

---

## Overview

OpenAI's most advanced interface for generating model responses. Supports:
- **Text and image inputs** with text outputs
- **Stateful interactions** using output of previous responses as input
- **Built-in tools** for file search, web search, computer use, and more
- **Function calling** to access external systems and data

## Related Guides
- [Quickstart](https://platform.openai.com/docs/quickstart?api-mode=responses)
- [Text inputs and outputs](https://platform.openai.com/docs/guides/text?api-mode=responses)
- [Image inputs](https://platform.openai.com/docs/guides/images?api-mode=responses)
- [Structured Outputs](https://platform.openai.com/docs/guides/structured-outputs?api-mode=responses)
- [Function calling](https://platform.openai.com/docs/guides/function-calling?api-mode=responses)
- [Conversation state](https://platform.openai.com/docs/guides/conversation-state?api-mode=responses)
- [Extend the models with tools](https://platform.openai.com/docs/guides/tools?api-mode=responses)

---

## API Endpoints

### 1. Create a Model Response

**Endpoint:** `POST https://api.openai.com/v1/responses`

Creates a model response with text, image, or file inputs to generate text or JSON outputs.

#### Request Body Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `background` | boolean | Optional | `false` | Run the model response in the background |
| `conversation` | string or object | Optional | `null` | The conversation this response belongs to |
| `include` | array | Optional | - | Additional output data to include (e.g., sources, logprobs) |
| `input` | string or array | Optional | - | Text, image, or file inputs to the model |
| `instructions` | string | Optional | - | System (developer) message for the model's context |
| `max_output_tokens` | integer | Optional | - | Upper bound for tokens including visible output and reasoning tokens |
| `max_tool_calls` | integer | Optional | - | Maximum total calls to built-in tools |
| `metadata` | map | Optional | - | Key-value pairs for storing additional information (max 16 pairs) |
| `model` | string | Optional | - | Model ID (e.g., `gpt-4o`, `o3`) |
| `parallel_tool_calls` | boolean | Optional | `true` | Allow model to run tool calls in parallel |
| `previous_response_id` | string | Optional | - | ID of previous response for multi-turn conversations |
| `prompt` | object | Optional | - | Reference to prompt template and variables |
| `prompt_cache_key` | string | Optional | - | Cache key for optimizing similar requests |
| `prompt_cache_retention` | string | Optional | - | Retention policy (e.g., `24h` for extended caching) |
| `reasoning` | object | Optional | - | Configuration for reasoning models (gpt-5, o-series) |
| `safety_identifier` | string | Optional | - | Stable identifier to detect policy violations |
| `service_tier` | string | Optional | `auto` | Processing type: `auto`, `default`, `flex`, or `priority` |
| `store` | boolean | Optional | `true` | Whether to store response for later retrieval |
| `stream` | boolean | Optional | `false` | Stream response data using server-sent events |
| `stream_options` | object | Optional | `null` | Options for streaming responses |
| `temperature` | number | Optional | `1.0` | Sampling temperature (0-2) |
| `text` | object | Optional | - | Configuration for text or JSON response format |
| `tool_choice` | string or object | Optional | - | How model should select tools |
| `tools` | array | Optional | - | Array of tools the model may call |
| `top_logprobs` | integer | Optional | - | Number of most likely tokens to return (0-20) |
| `top_p` | number | Optional | `1.0` | Nucleus sampling parameter |
| `truncation` | string | Optional | `disabled` | Truncation strategy: `auto` or `disabled` |
| `user` | string | Optional | - | **Deprecated** - Use `safety_identifier` and `prompt_cache_key` |

#### Include Parameter Options

- `web_search_call.action.sources` - Include sources of web search tool call
- `code_interpreter_call.outputs` - Include outputs of Python code execution
- `computer_call_output.output.image_url` - Include image URLs from computer call output
- `file_search_call.results` - Include file search results
- `message.input_image.image_url` - Include input message image URLs
- `message.output_text.logprobs` - Include logprobs with assistant messages
- `reasoning.encrypted_content` - Include encrypted reasoning tokens for stateless conversations

#### Response

Returns a [Response object](#the-response-object).

#### Example Request (cURL)

```bash
curl https://api.openai.com/v1/responses \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -d '{
    "model": "gpt-4.1",
    "input": "Tell me a three sentence bedtime story about a unicorn."
  }'
```

#### Example Response

```json
{
  "id": "resp_67ccd2bed1ec8190b14f964abc0542670bb6a6b452d3795b",
  "object": "response",
  "created_at": 1741476542,
  "status": "completed",
  "completed_at": 1741476543,
  "error": null,
  "incomplete_details": null,
  "instructions": null,
  "max_output_tokens": null,
  "model": "gpt-4.1-2025-04-14",
  "output": [
    {
      "type": "message",
      "id": "msg_67ccd2bf17f0819081ff3bb2cf6508e60bb6a6b452d3795b",
      "status": "completed",
      "role": "assistant",
      "content": [
        {
          "type": "output_text",
          "text": "In a peaceful grove beneath a silver moon, a unicorn named Lumina discovered a hidden pool that reflected the stars...",
          "annotations": []
        }
      ]
    }
  ],
  "parallel_tool_calls": true,
  "previous_response_id": null,
  "reasoning": {
    "effort": null,
    "summary": null
  },
  "store": true,
  "temperature": 1.0,
  "text": {
    "format": {
      "type": "text"
    }
  },
  "tool_choice": "auto",
  "tools": [],
  "top_p": 1.0,
  "truncation": "disabled",
  "usage": {
    "input_tokens": 36,
    "input_tokens_details": {
      "cached_tokens": 0
    },
    "output_tokens": 87,
    "output_tokens_details": {
      "reasoning_tokens": 0
    },
    "total_tokens": 123
  },
  "user": null,
  "metadata": {}
}
```

---

### 2. Get a Model Response

**Endpoint:** `GET https://api.openai.com/v1/responses/{response_id}`

Retrieves a model response with the given ID.

#### Path Parameters

- `response_id` (string, required) - The ID of the response to retrieve

#### Query Parameters

- `include` (array, optional) - Additional fields to include
- `include_obfuscation` (boolean, optional) - Enable stream obfuscation for security
- `starting_after` (integer, optional) - Sequence number of event after which to start streaming
- `stream` (boolean, optional) - Stream the response data

#### Response

Returns the [Response object](#the-response-object) matching the specified ID.

---

### 3. Delete a Model Response

**Endpoint:** `DELETE https://api.openai.com/v1/responses/{response_id}`

Deletes a model response with the given ID.

#### Path Parameters

- `response_id` (string, required) - The ID of the response to delete

#### Response

```json
{
  "id": "resp_6786a1bec27481909a17d673315b29f6",
  "object": "response",
  "deleted": true
}
```

---

### 4. Cancel a Response

**Endpoint:** `POST https://api.openai.com/v1/responses/{response_id}/cancel`

Cancels a model response with the given ID. Only responses created with `background: true` can be cancelled.

#### Path Parameters

- `response_id` (string, required) - The ID of the response to cancel

#### Response

Returns a [Response object](#the-response-object) with status `cancelled`.

---

### 5. Compact a Response

**Endpoint:** `POST https://api.openai.com/v1/responses/compact`

Runs a compaction pass over a conversation. Returns encrypted, opaque items.

#### Request Body

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `model` | string | Required | Model ID (e.g., `gpt-5`, `o3`) |
| `input` | string or array | Optional | Text, image, or file inputs |
| `instructions` | string | Optional | System message |
| `previous_response_id` | string | Optional | Previous response ID for conversation |

#### Response

Returns a [compacted response object](#the-compacted-response-object).

---

### 6. List Input Items

**Endpoint:** `GET https://api.openai.com/v1/responses/{response_id}/input_items`

Returns a list of input items for a given response.

#### Path Parameters

- `response_id` (string, required) - The response ID

#### Query Parameters

- `after` (string, optional) - Item ID for pagination
- `include` (array, optional) - Additional fields to include
- `limit` (integer, optional, default: 20) - Number of objects to return (1-100)
- `order` (string, optional) - Order: `asc` or `desc` (default: `desc`)

#### Response

Returns a list of input item objects.

---

### 7. Get Input Token Counts

**Endpoint:** `POST https://api.openai.com/v1/responses/input_tokens`

Returns input token counts of the request.

#### Request Body

Similar to response creation parameters (model, input, instructions, etc.)

#### Response

```json
{
  "object": "response.input_tokens",
  "input_tokens": 11
}
```

---

## Object Schemas

### The Response Object

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Unique identifier |
| `object` | string | Always `"response"` |
| `created_at` | number | Unix timestamp of creation |
| `status` | string | Status: `completed`, `failed`, `in_progress`, `cancelled`, `queued`, or `incomplete` |
| `completed_at` | number | Unix timestamp of completion (when status is `completed`) |
| `background` | boolean | Whether response ran in background |
| `conversation` | object | The conversation this response belonged to |
| `error` | object | Error object if model failed |
| `incomplete_details` | object | Details about why response is incomplete |
| `instructions` | string or array | System message inserted into model's context |
| `max_output_tokens` | integer | Upper bound for output tokens |
| `max_tool_calls` | integer | Maximum built-in tool calls |
| `metadata` | map | Key-value pairs (max 16) |
| `model` | string | Model ID used |
| `output` | array | Content items generated by model |
| `output_text` | string | (SDK only) Aggregated text output |
| `parallel_tool_calls` | boolean | Whether parallel tool calls are allowed |
| `previous_response_id` | string | Previous response ID for conversation |
| `prompt` | object | Prompt template reference |
| `prompt_cache_key` | string | Cache key for optimization |
| `prompt_cache_retention` | string | Cache retention policy |
| `reasoning` | object | Reasoning configuration (gpt-5, o-series) |
| `safety_identifier` | string | Identifier to detect policy violations |
| `service_tier` | string | Processing type used |
| `temperature` | number | Sampling temperature |
| `text` | object | Text response configuration |
| `tool_choice` | string or object | Tool selection strategy |
| `tools` | array | Available tools |
| `top_logprobs` | integer | Number of likely tokens to return |
| `top_p` | number | Nucleus sampling parameter |
| `truncation` | string | Truncation strategy |
| `usage` | object | Token usage details |
| `user` | string | **Deprecated** - User identifier |

### The Compacted Response Object

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Unique identifier for compacted response |
| `object` | string | Always `"response.compaction"` |
| `created_at` | integer | Unix timestamp of creation |
| `output` | array | Compacted list of output items |
| `usage` | object | Token usage details |

### The Input Item List

| Field | Type | Description |
|-------|------|-------------|
| `object` | string | Always `"list"` |
| `data` | array | List of input items |
| `first_id` | string | ID of first item |
| `last_id` | string | ID of last item |
| `has_more` | boolean | Whether more items available |

---

## Tool Categories

The Responses API supports three categories of tools:

1. **Built-in tools** - Provided by OpenAI (web search, file search, computer use, etc.)
2. **MCP Tools** - Third-party integrations via MCP servers or connectors (Google Drive, SharePoint)
3. **Function calls (custom tools)** - User-defined functions with typed arguments/outputs

---

## Key Features

### Conversation State

Use `previous_response_id` or `conversation` parameter to maintain context across multiple turns.

### Background Processing

Set `background: true` to run responses asynchronously. Monitor status and cancel if needed.

### Streaming

Set `stream: true` to receive response data via server-sent events as it's generated.

### Prompt Caching

Use `prompt_cache_key` to optimize cache hit rates. Set `prompt_cache_retention: "24h"` for extended caching.

### Truncation Strategies

- `auto` - Automatically truncate from beginning if context window exceeded
- `disabled` - Fail with 400 error if context window exceeded

---

## Implementation Notes

### For This Proxy Service

1. **API Compatibility**: This proxy should translate between Responses API format and Chat Completions format
2. **State Management**: Handle `previous_response_id` by storing conversation history
3. **Tools Translation**: Map built-in tools to equivalent capabilities
4. **Streaming**: Convert between SSE formats if needed
5. **Error Handling**: Properly translate error responses between formats

### Conversion Considerations

- Response `output` array maps to Chat Completions `choices`
- `input` parameter combines `messages` and additional context
- `instructions` maps to system message
- Tool calling formats differ between APIs
- Metadata and usage statistics need format translation

---

## References

- **Official Documentation**: https://platform.openai.com/docs/api-reference/responses
- **Conversation Guide**: https://platform.openai.com/docs/guides/conversation-state
- **Tools Guide**: https://platform.openai.com/docs/guides/tools
- **Streaming Events**: https://platform.openai.com/docs/api-reference/responses-streaming

---

_This documentation is maintained for reference when implementing Responses API compatibility in the LLM proxy service._
