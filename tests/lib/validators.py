from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import httpx
from jsonpath_ng import parse as jsonpath_parse


@dataclass
class ValidationResult:
    passed: bool
    errors: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)


_TYPE_MAP: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "object": (dict,),
    "array": (list,),
    "boolean": (bool,),
    "null": (type(None),),
}


class ResponseValidator:
    def validate(self, response: httpx.Response, expectations: dict[str, Any]) -> ValidationResult:
        errors: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []

        want_status = expectations.get("status_code")
        if isinstance(want_status, int) and response.status_code != want_status:
            errors.append(
                {
                    "kind": "status_code",
                    "expected": want_status,
                    "actual": response.status_code,
                    "body_preview": response.text[:2000],
                }
            )
            return ValidationResult(passed=False, errors=errors, warnings=warnings)

        response_type = str(expectations.get("response_type") or "json").strip().lower()
        if response_type != "json":
            warnings.append({"kind": "response_type", "note": f"Non-JSON response_type '{response_type}' ignored in JSON validator"})

        try:
            payload = response.json()
        except Exception as exc:
            errors.append({"kind": "json_parse", "error": str(exc), "body_preview": response.text[:2000]})
            return ValidationResult(passed=False, errors=errors, warnings=warnings)

        schema = expectations.get("schema") or []
        if schema and not isinstance(schema, list):
            errors.append({"kind": "schema", "error": "schema must be a list"})
            return ValidationResult(passed=False, errors=errors, warnings=warnings)

        for rule in schema:
            if not isinstance(rule, dict):
                errors.append({"kind": "schema_rule", "error": "rule must be an object", "rule": rule})
                continue
            _apply_rule(payload, rule, errors)

        return ValidationResult(passed=not errors, errors=errors, warnings=warnings)


def _apply_rule(payload: Any, rule: dict[str, Any], errors: list[dict[str, Any]]) -> None:
    path = rule.get("path")
    if not isinstance(path, str) or not path.strip():
        errors.append({"kind": "schema_rule", "error": "missing/invalid path", "rule": rule})
        return

    try:
        expr = jsonpath_parse(path)
        matches = [m.value for m in expr.find(payload)]
    except Exception as exc:
        errors.append({"kind": "jsonpath", "path": path, "error": str(exc)})
        return

    # Optional rules: if the path does not match anything, skip validation rather than failing.
    if bool(rule.get("optional")) and not matches:
        return

    exists = rule.get("exists")
    if exists is None:
        exists = True
    if bool(exists) and not matches:
        errors.append({"kind": "missing_path", "path": path})
        return
    if not bool(exists) and matches:
        errors.append({"kind": "unexpected_path", "path": path, "matches": matches[:5]})
        return
    if not matches:
        return

    value = matches[0] if len(matches) == 1 else matches

    want_type = rule.get("type")
    if isinstance(want_type, str):
        allowed = _TYPE_MAP.get(want_type.strip().lower())
        if not allowed:
            errors.append({"kind": "type", "path": path, "error": f"unknown type '{want_type}'"})
        else:
            to_check = matches if isinstance(value, list) else [value]
            for v in to_check:
                if not isinstance(v, allowed):
                    errors.append(
                        {
                            "kind": "type",
                            "path": path,
                            "expected": want_type,
                            "actual": type(v).__name__,
                            "value_preview": _preview(v),
                        }
                    )
                    return

    if "value" in rule:
        want_value = rule.get("value")
        if value != want_value:
            errors.append({"kind": "value", "path": path, "expected": want_value, "actual": _preview(value)})
            return

    if "one_of" in rule:
        options = rule.get("one_of")
        if not isinstance(options, list):
            errors.append({"kind": "one_of", "path": path, "error": "one_of must be a list"})
            return
        to_check = value if isinstance(value, list) else [value]
        for v in to_check:
            if v not in options:
                errors.append({"kind": "one_of", "path": path, "expected": options, "actual": _preview(value)})
                return

    if "contains" in rule:
        needle = rule.get("contains")
        if isinstance(value, str):
            if not isinstance(needle, str) or needle not in value:
                errors.append({"kind": "contains", "path": path, "expected": needle, "actual": _preview(value)})
                return
        elif isinstance(value, list):
            if needle not in value:
                errors.append({"kind": "contains", "path": path, "expected": needle, "actual": _preview(value)})
                return
        else:
            errors.append({"kind": "contains", "path": path, "error": f"contains not supported for {type(value).__name__}"})
            return

    if "regex" in rule:
        pattern = rule.get("regex")
        if not isinstance(pattern, str):
            errors.append({"kind": "regex", "path": path, "error": "regex must be a string"})
            return
        if not isinstance(value, str):
            errors.append({"kind": "regex", "path": path, "error": "regex requires string value", "actual": type(value).__name__})
            return
        if re.search(pattern, value) is None:
            errors.append({"kind": "regex", "path": path, "pattern": pattern, "actual": _preview(value)})
            return

    if "min" in rule or "max" in rule:
        if not isinstance(value, (int, float)):
            errors.append({"kind": "range", "path": path, "error": "min/max require numeric value", "actual": type(value).__name__})
            return
        if "min" in rule and isinstance(rule.get("min"), (int, float)) and value < rule["min"]:
            errors.append({"kind": "min", "path": path, "expected": rule["min"], "actual": value})
            return
        if "max" in rule and isinstance(rule.get("max"), (int, float)) and value > rule["max"]:
            errors.append({"kind": "max", "path": path, "expected": rule["max"], "actual": value})
            return


def _preview(v: Any) -> Any:
    if isinstance(v, str):
        return v[:200]
    if isinstance(v, (int, float, bool)) or v is None:
        return v
    try:
        s = str(v)
    except Exception:
        return type(v).__name__
    return s[:200]
