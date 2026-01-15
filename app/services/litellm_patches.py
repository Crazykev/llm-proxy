from __future__ import annotations

from typing import Any

import structlog

log = structlog.get_logger()


def patch_responses_api_usage_rewrite() -> bool:
    """
    Work around LiteLLM mutating `ResponsesAPIResponse.usage` into chat-style usage.

    LiteLLM's logging path converts Responses API usage (input/output/total tokens) into
    chat-style usage (prompt/completion/total tokens) and assigns it back onto a
    `ResponsesAPIResponse` model (field is annotated as `ResponseAPIUsage`).
    Under Pydantic v2 this can trigger `PydanticSerializationUnexpectedValue` warnings.
    """
    try:
        import litellm

        # Import inside the function so import failures don't break app startup.
        from litellm.litellm_core_utils import litellm_logging
        from litellm.types.llms.openai import ResponsesAPIResponse

        original = litellm_logging.Logging._success_handler_helper_fn

        # Avoid double-patching on hot reloads.
        if getattr(litellm, "_llm_proxy_patched_responses_usage", False) is True:
            return True

        def wrapped(self: Any, *args: Any, **kwargs: Any):
            # Capture the original usage before LiteLLM's helper rewrites it.
            original_usage = None
            result = kwargs.get("result")
            if isinstance(result, ResponsesAPIResponse):
                original_usage = result.usage

            start_time, end_time, out = original(self, *args, **kwargs)

            # Restore the original Responses API usage type to avoid serializer warnings.
            if original_usage is not None and isinstance(out, ResponsesAPIResponse):
                try:
                    out = out.model_copy()
                    setattr(out, "usage", original_usage)
                except Exception:
                    try:
                        setattr(out, "usage", original_usage)
                    except Exception:
                        pass
            return start_time, end_time, out

        litellm_logging.Logging._success_handler_helper_fn = wrapped  # type: ignore[assignment]
        setattr(litellm, "_llm_proxy_patched_responses_usage", True)
        return True
    except Exception as exc:  # pragma: no cover - best-effort patch
        log.debug("litellm.patch_failed", patch="responses_api_usage_rewrite", error=str(exc))
        return False

