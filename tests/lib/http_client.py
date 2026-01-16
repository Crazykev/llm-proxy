from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class StreamingResponse:
    status_code: int
    headers: dict[str, str]
    events: list[dict[str, Any]]
    raw_events: list[dict[str, Any]]


class ProxyClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_s: float = 60.0,
        verbose: bool = False,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_s = timeout_s
        self.verbose = verbose

        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout_s),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )

    def close(self) -> None:
        self._client.close()

    def request(self, method: str, endpoint: str, data: dict[str, Any]) -> httpx.Response:
        if self.verbose:
            print(f"[http] {method} {endpoint} -> {self.base_url}{endpoint}")
            print(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=True))
        resp = self._client.request(method, endpoint, json=data)
        if self.verbose:
            print(f"[http] <- {resp.status_code} {resp.headers.get('content-type','')}")
            print(resp.text[:4000])
        return resp

    def request_streaming(self, method: str, endpoint: str, data: dict[str, Any]) -> StreamingResponse:
        # Note: We fully consume the stream into memory for validation simplicity.
        if self.verbose:
            print(f"[http] (stream) {method} {endpoint} -> {self.base_url}{endpoint}")
            print(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=True))

        raw_events: list[dict[str, Any]] = []
        parsed_events: list[dict[str, Any]] = []
        with self._client.stream(method, endpoint, json=data) as resp:
            for msg in _iter_sse_messages(resp):
                raw_events.append(msg)
                event_obj = _sse_message_to_validation_object(msg)
                if event_obj is not None:
                    parsed_events.append(event_obj)

            headers = {k: v for k, v in resp.headers.items()}
            status_code = resp.status_code

        if self.verbose:
            print(f"[http] (stream) <- {status_code} events={len(parsed_events)}")
            if parsed_events:
                print(json.dumps(parsed_events[0], indent=2, sort_keys=True, ensure_ascii=True)[:4000])

        return StreamingResponse(status_code=status_code, headers=headers, events=parsed_events, raw_events=raw_events)


def _iter_sse_messages(resp: httpx.Response) -> list[dict[str, Any]]:
    """
    Parse an SSE stream into a sequence of messages:
      {"event": <str|None>, "data": <str>}
    """
    event_name: str | None = None
    data_lines: list[str] = []
    out: list[dict[str, Any]] = []

    def flush() -> None:
        nonlocal event_name, data_lines
        if not data_lines and event_name is None:
            return
        data = "\n".join(data_lines)
        out.append({"event": event_name, "data": data})
        event_name = None
        data_lines = []

    for line in resp.iter_lines():
        if line is None:
            continue
        if line == "":
            flush()
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_name = line[len("event:") :].strip() or None
            continue
        if line.startswith("data:"):
            data_lines.append(line[len("data:") :].lstrip())
            continue
        # Unknown field; ignore.
    flush()
    return out


def _sse_message_to_validation_object(msg: dict[str, Any]) -> dict[str, Any] | None:
    event = msg.get("event")
    data_str = msg.get("data")

    if data_str == "[DONE]":
        return None

    parsed: Any
    try:
        parsed = json.loads(data_str)
    except Exception:
        parsed = data_str

    # For uniform validation: if we have an event name, attach it as `__event`.
    if isinstance(parsed, dict):
        if isinstance(event, str) and event:
            parsed = dict(parsed)
            parsed["__event"] = event
        return parsed

    obj: dict[str, Any] = {"__data": parsed}
    if isinstance(event, str) and event:
        obj["__event"] = event
    return obj

