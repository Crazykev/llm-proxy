# Scenario Tests

This directory contains scenario definitions for `tests/test_runner.py`.

## Scenario format (YAML)

```yaml
version: "1.0"
description: "What this scenario covers"
tags: ["compatibility"]              # optional: list of tags for filtering (e.g. compatibility)

requires:
  backend_config:
    openai_api_type: "any"           # any|chat_completions|responses
    gemini_api_type: "any"           # any|chat_completions|responses

tests:
  - name: "Test name"
    endpoint: "/v1/chat/completions" # or: /v1/responses
    method: "POST"
    request:                          # request JSON body
      model: "gpt-4o"
      stream: false
      messages: [{role: user, content: "Hello"}]

    expect:
      status_code: 200
      response_type: "json"           # json|sse
      capture:                        # optional: capture JSONPath values into scenario vars
        - name: "resp_id"
          path: "$.id"
      schema:                         # JSONPath rules (non-streaming only)
        - path: "$.choices[0].message.content"
          type: "string"
          regex: "(?i)hello"

      streaming:                      # streaming-only expectations
        first_chunk:
          - path: "$.choices[0].delta.role"
            value: "assistant"
        last_chunk:
          - path: "$.choices[0].finish_reason"
            exists: true
        all_chunks:
          - path: "$.object"
            value: "chat.completion.chunk"
        any_chunks:                   # each rule must match at least one chunk
          - path: "$.choices[0].delta.tool_calls[0].function.name"
            value: "get_weather"
        # Optional rules: only enforced when the path exists in the chunk.
        # Useful for backend-dependent fields like tool call deltas.
        #   - path: "$.choices[0].delta.tool_calls[0].function.name"
        #     optional: true
        #     value: "get_weather"
        aggregated_content:
          contains: ["HELLO", "WORLD"]
```

## Tags

Scenarios may include an optional top-level `tags` field:

```yaml
tags: ["compatibility"]
```

Tags are used by `tests/test_runner.py` to include/exclude groups of scenarios.

Examples:

```bash
# Default: run all scenarios except those tagged "compatibility"
python tests/test_runner.py

# Run only compatibility scenarios
python tests/test_runner.py --tags compatibility

# Run all scenarios (including compatibility)
python tests/test_runner.py --exclude-tags ''

# Exclude multiple tags (comma-separated or repeatable)
python tests/test_runner.py --exclude-tags compatibility,flaky
python tests/test_runner.py --exclude-tags compatibility --exclude-tags flaky
```

## Streaming event notes

The proxy emits two common SSE shapes:

- Chat Completions streaming: `data: { ...chunk json... }` (no SSE `event:` field)
- Responses streaming: `event: response.*` + `data: { ...event json... }`

For Responses streaming events, the runner adds `__event` to the parsed JSON payload so you can validate the SSE event name with JSONPath:

```yaml
streaming:
  all_chunks:
    - path: "$.__event"
      value: "response.output_text.delta"

## Capturing values across tests (within a scenario)

Non-streaming tests can capture values from the JSON response body and reference them in later requests using `${var}` substitution:

```yaml
tests:
  - name: "First request"
    endpoint: "/v1/responses"
    method: "POST"
    request: { model: "gpt-4o", input: "Hello" }
    expect:
      status_code: 200
      capture:
        - name: "prev_id"
          path: "$.id"

  - name: "Second request"
    endpoint: "/v1/responses"
    method: "POST"
    request:
      model: "gpt-4o"
      previous_response_id: "${prev_id}"
      input: "Continue"
    expect:
      status_code: 200
```
