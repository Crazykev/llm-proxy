from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tests.lib.validators import ValidationResult, _apply_rule

__all__ = ["StreamingValidationInput", "StreamingValidator"]


@dataclass(frozen=True)
class StreamingValidationInput:
    status_code: int
    events: list[dict[str, Any]]


class StreamingValidator:
    def validate(self, stream: StreamingValidationInput, expectations: dict[str, Any]) -> ValidationResult:
        errors: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []

        want_status = expectations.get("status_code")
        if isinstance(want_status, int) and stream.status_code != want_status:
            errors.append(
                {
                    "kind": "status_code",
                    "expected": want_status,
                    "actual": stream.status_code,
                }
            )

        spec = expectations.get("streaming") or {}
        if spec and not isinstance(spec, dict):
            return ValidationResult(passed=False, errors=[{"kind": "streaming", "error": "streaming must be an object"}], warnings=warnings)

        if not stream.events:
            errors.append({"kind": "streaming", "error": "no SSE events parsed"})
            return ValidationResult(passed=False, errors=errors, warnings=warnings)

        first_rules = spec.get("first_chunk") or []
        if first_rules:
            if not isinstance(first_rules, list):
                errors.append({"kind": "streaming", "error": "first_chunk must be a list"})
            else:
                for rule in first_rules:
                    if isinstance(rule, dict):
                        _apply_rule(stream.events[0], rule, errors)
                    else:
                        errors.append({"kind": "streaming_rule", "error": "rule must be an object", "rule": rule})

        last_rules = spec.get("last_chunk") or []
        if last_rules:
            if not isinstance(last_rules, list):
                errors.append({"kind": "streaming", "error": "last_chunk must be a list"})
            else:
                for rule in last_rules:
                    if isinstance(rule, dict):
                        _apply_rule(stream.events[-1], rule, errors)
                    else:
                        errors.append({"kind": "streaming_rule", "error": "rule must be an object", "rule": rule})

        all_rules = spec.get("all_chunks") or []
        if all_rules:
            if not isinstance(all_rules, list):
                errors.append({"kind": "streaming", "error": "all_chunks must be a list"})
            else:
                for i, ev in enumerate(stream.events):
                    for rule in all_rules:
                        if isinstance(rule, dict):
                            _apply_rule(ev, rule, errors)
                        else:
                            errors.append({"kind": "streaming_rule", "error": "rule must be an object", "index": i, "rule": rule})

        any_rules = spec.get("any_chunks") or []
        if any_rules:
            if not isinstance(any_rules, list):
                errors.append({"kind": "streaming", "error": "any_chunks must be a list"})
            else:
                for rule in any_rules:
                    if not isinstance(rule, dict):
                        errors.append({"kind": "streaming_rule", "error": "rule must be an object", "rule": rule})
                        continue

                    matched = False
                    last_errs: list[dict[str, Any]] = []
                    for ev in stream.events:
                        tmp: list[dict[str, Any]] = []
                        _apply_rule(ev, rule, tmp)
                        if not tmp:
                            matched = True
                            break
                        last_errs = tmp

                    if not matched:
                        errors.append(
                            {
                                "kind": "any_chunks",
                                "error": "rule did not match any chunk",
                                "rule": rule,
                                "sample_error": last_errs[0] if last_errs else None,
                            }
                        )

        agg_spec = spec.get("aggregated_content") or {}
        if agg_spec:
            if not isinstance(agg_spec, dict):
                errors.append({"kind": "streaming", "error": "aggregated_content must be an object"})
            else:
                aggregated = _aggregate_text(stream.events)
                contains = agg_spec.get("contains") or []
                if isinstance(contains, str):
                    contains = [contains]
                if isinstance(contains, list):
                    for needle in contains:
                        if isinstance(needle, str) and needle not in aggregated:
                            errors.append({"kind": "aggregated_contains", "expected": needle, "actual_preview": aggregated[:200]})
                else:
                    errors.append({"kind": "aggregated_content", "error": "contains must be a string or list"})

                regex = agg_spec.get("regex")
                if isinstance(regex, str):
                    import re

                    if re.search(regex, aggregated) is None:
                        errors.append({"kind": "aggregated_regex", "pattern": regex, "actual_preview": aggregated[:200]})

        return ValidationResult(passed=not errors, errors=errors, warnings=warnings)


def _aggregate_text(events: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for ev in events:
        # Chat Completions chunks: {"choices":[{"delta":{"content":"..."}}]}
        try:
            choices0 = (ev.get("choices") or [])[0] or {}
        except Exception:
            choices0 = {}
        if isinstance(choices0, dict):
            delta = choices0.get("delta") or {}
            if isinstance(delta, dict) and isinstance(delta.get("content"), str):
                parts.append(delta["content"])
                continue

        # Responses events from our proxy: {"delta":"...","__event":"response.output_text.delta"}
        if isinstance(ev.get("__event"), str) and ev["__event"] == "response.output_text.delta":
            if isinstance(ev.get("delta"), str):
                parts.append(ev["delta"])
                continue

        # Some providers may include delta at top-level.
        if isinstance(ev.get("delta"), str):
            parts.append(ev["delta"])

    return "".join(parts)
