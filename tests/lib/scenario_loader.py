from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class TestCase:
    name: str
    endpoint: str
    method: str
    request: dict[str, Any]
    expect: dict[str, Any]
    is_streaming: bool


@dataclass(frozen=True)
class ScenarioFile:
    version: str
    description: str
    tags: list[str]
    requires: dict[str, Any]
    tests: list[TestCase]
    path: Path


class ScenarioLoader:
    def __init__(self, scenarios_dir: Path) -> None:
        self.scenarios_dir = scenarios_dir

    def list_scenarios(self) -> list[str]:
        if not self.scenarios_dir.exists():
            return []
        names: list[str] = []
        for p in sorted(self.scenarios_dir.iterdir()):
            if not p.is_file():
                continue
            if p.suffix.lower() not in (".yaml", ".yml", ".json"):
                continue
            names.append(p.stem)
        return names

    def load_all_scenarios(self) -> list[ScenarioFile]:
        scenarios: list[ScenarioFile] = []
        for name in self.list_scenarios():
            scenarios.append(self.load_scenario(self.scenarios_dir / f"{name}.yaml"))
        return scenarios

    def load_scenario(self, path: Path) -> ScenarioFile:
        if path.is_dir():
            raise ValueError(f"Scenario path is a directory: {path}")
        if not path.exists():
            # If user passed a stem, try .yaml/.yml/.json.
            stem = path
            for ext in (".yaml", ".yml", ".json"):
                candidate = stem.with_suffix(ext)
                if candidate.exists():
                    path = candidate
                    break
        raw = self._load_file(path)
        if not isinstance(raw, dict):
            raise ValueError(f"Scenario file must parse to an object: {path}")

        version = str(raw.get("version") or "1.0")
        description = str(raw.get("description") or "").strip()
        tags = self._parse_tags(raw.get("tags"), path=path)
        requires = raw.get("requires") or {}
        tests_raw = raw.get("tests") or []

        if not description:
            raise ValueError(f"Scenario missing description: {path}")
        if not isinstance(requires, dict):
            raise ValueError(f"Scenario requires must be an object: {path}")
        if not isinstance(tests_raw, list) or not tests_raw:
            raise ValueError(f"Scenario tests must be a non-empty list: {path}")

        tests: list[TestCase] = []
        for i, t in enumerate(tests_raw):
            if not isinstance(t, dict):
                raise ValueError(f"Test case #{i} must be an object: {path}")
            tests.append(self._parse_test_case(t, path=path, index=i))

        return ScenarioFile(
            version=version,
            description=description,
            tags=tags,
            requires=requires,
            tests=tests,
            path=path,
        )

    def _parse_tags(self, raw_tags: Any, *, path: Path) -> list[str]:
        if raw_tags is None:
            return []
        if isinstance(raw_tags, str):
            tags_in: list[Any] = [raw_tags]
        elif isinstance(raw_tags, list):
            tags_in = raw_tags
        else:
            raise ValueError(f"Scenario tags must be a string or list of strings: {path}")

        out: list[str] = []
        seen: set[str] = set()
        for t in tags_in:
            if not isinstance(t, str):
                raise ValueError(f"Scenario tags must contain only strings: {path}")
            s = t.strip().lower()
            if not s or s in seen:
                continue
            seen.add(s)
            out.append(s)
        return out

    def _parse_test_case(self, t: dict[str, Any], *, path: Path, index: int) -> TestCase:
        name = str(t.get("name") or f"test_{index}").strip()
        endpoint = str(t.get("endpoint") or "").strip()
        method = str(t.get("method") or "POST").strip().upper()
        request = t.get("request") or {}
        expect = t.get("expect") or {}

        if not name:
            raise ValueError(f"Test case #{index} missing name: {path}")
        if not endpoint.startswith("/"):
            raise ValueError(f"Test case '{name}' endpoint must start with '/': {path}")
        if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            raise ValueError(f"Test case '{name}' has unsupported method '{method}': {path}")
        if not isinstance(request, dict):
            raise ValueError(f"Test case '{name}' request must be an object: {path}")
        if not isinstance(expect, dict):
            raise ValueError(f"Test case '{name}' expect must be an object: {path}")

        response_type = str(expect.get("response_type") or "").strip().lower()
        is_streaming = bool(request.get("stream") is True) or response_type == "sse" or "streaming" in expect

        return TestCase(
            name=name,
            endpoint=endpoint,
            method=method,
            request=request,
            expect=expect,
            is_streaming=is_streaming,
        )

    def _load_file(self, path: Path) -> Any:
        if not path.exists():
            raise FileNotFoundError(path)
        if path.suffix.lower() in (".yaml", ".yml"):
            return yaml.safe_load(path.read_text(encoding="utf-8"))
        if path.suffix.lower() == ".json":
            return json.loads(path.read_text(encoding="utf-8"))
        raise ValueError(f"Unsupported scenario file extension: {path.suffix}")
