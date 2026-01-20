from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from tests.lib.scenario_loader import ScenarioFile, ScenarioLoader, TestCase


# Default test models per provider
PROVIDER_DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-5.2",
    "gemini": "gemini-3-flash-preview",
}


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    root = Path(__file__).resolve().parents[1]

    scenarios_dir = (root / "tests" / "scenarios") if args.scenarios_dir is None else Path(args.scenarios_dir)

    include_tags = _parse_tag_args(args.tags or [])
    if args.exclude_tags is None:
        # Default behavior: skip known-backend-compatibility scenarios unless explicitly requested.
        exclude_tags = set() if include_tags else {"compatibility"}
    else:
        exclude_tags = _parse_tag_args(args.exclude_tags)

    if args.list:
        from tests.lib.scenario_loader import ScenarioLoader

        loader = ScenarioLoader(scenarios_dir=scenarios_dir)
        scenarios = _load_requested_scenarios(loader, scenarios_dir, args.scenarios)
        scenarios = _filter_scenarios_by_tags(scenarios, include=include_tags, exclude=exclude_tags)
        for s in scenarios:
            print(s.path.stem.strip())
        return 0

    try:
        from dotenv import load_dotenv  # type: ignore[import-not-found]
    except Exception:
        # `python-dotenv` is listed in tests/requirements-test.txt; if it's not installed,
        # tests can still run as long as env vars are otherwise set.
        def load_dotenv(*_args: object, **_kwargs: object) -> bool:  # type: ignore[misc]
            return False

    load_dotenv(root / ".env")

    from tests.lib.docker_orchestrator import DockerOrchestrator
    from tests.lib.http_client import ProxyClient
    from tests.lib.reporter import TestReporter
    from tests.lib.scenario_loader import ScenarioLoader
    from tests.lib.streaming_validator import StreamingValidator
    from tests.lib.validators import ResponseValidator

    loader = ScenarioLoader(scenarios_dir=scenarios_dir)

    api_key = _resolve_api_key()
    if not api_key:
        print("Missing API key for tests. Set LLM_PROXY_TEST_API_KEY or LLM_PROXY_API_KEYS.", file=sys.stderr)
        return 2

    backend_overrides = _parse_backend_overrides(args.backend or [])
    effective_backend = _effective_backend_config(backend_overrides)
    backend_provider = _extract_provider_from_backend(backend_overrides)

    reporter = TestReporter(verbose=args.verbose)
    orchestrator: DockerOrchestrator | None = None
    if not args.no_docker:
        orchestrator = DockerOrchestrator(
            compose_file=(root / "docker-compose.yml") if args.compose_file is None else Path(args.compose_file),
            base_url=args.url,
            verbose=args.verbose,
        )

    client = ProxyClient(base_url=args.url, api_key=api_key, timeout_s=args.timeout, verbose=args.verbose)
    validator = ResponseValidator()
    stream_validator = StreamingValidator()

    scenarios = _load_requested_scenarios(loader, scenarios_dir, args.scenarios)
    scenarios = _filter_scenarios_by_tags(scenarios, include=include_tags, exclude=exclude_tags)
    reporter.start_test_run(total_scenarios=len(scenarios))

    try:
        if orchestrator:
            ok = orchestrator.start(backend_config=backend_overrides)
            if not ok:
                print("Proxy did not become healthy in time.", file=sys.stderr)
                return 2

        for scenario in scenarios:
            scenario_name = scenario.path.stem
            reporter.start_scenario(scenario_name, scenario.description)

            if not _scenario_compatible_with_backend(scenario, effective_backend):
                reason = _scenario_skip_reason(scenario, effective_backend)
                for t in scenario.tests:
                    reporter.record(scenario=scenario_name, test=t.name, status="skip", details=reason)
                continue

            scenario_vars: dict[str, Any] = {}
            for t in scenario.tests:
                _run_test_case(
                    client=client,
                    scenario_name=scenario_name,
                    test=t,
                    reporter=reporter,
                    validator=validator,
                    stream_validator=stream_validator,
                    backend_provider=backend_provider,
                    scenario_vars=scenario_vars,
                )

    finally:
        client.close()
        if orchestrator:
            orchestrator.stop()

    return reporter.print_summary()


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Scenario-based tests for llm-proxy")
    p.add_argument("scenarios", nargs="*", help="Scenario name(s) (stem) or paths")
    p.add_argument("--list", action="store_true", help="List available scenarios")
    p.add_argument("--no-docker", action="store_true", help="Do not start/stop docker-compose (proxy already running)")
    p.add_argument("--url", default="http://localhost:8000", help="Base URL for the proxy")
    p.add_argument("--timeout", type=float, default=60.0, help="HTTP timeout (seconds)")
    p.add_argument("--verbose", action="store_true", help="Verbose request/response logging")
    p.add_argument(
        "--backend",
        action="append",
        help="Backend config override like 'openai:responses' or 'gemini:chat_completions' (repeatable)",
    )
    p.add_argument(
        "--tags",
        action="append",
        help="Run only scenarios with any of these tags (repeatable, comma-separated)",
    )
    p.add_argument(
        "--exclude-tags",
        action="append",
        default=None,
        help='Exclude scenarios with any of these tags (repeatable, comma-separated). Default: exclude "compatibility".',
    )
    p.add_argument("--compose-file", help="Path to docker-compose.yml")
    p.add_argument("--scenarios-dir", help="Path to scenarios directory")
    return p.parse_args(argv)


def _list_scenarios(scenarios_dir: Path) -> list[str]:
    if not scenarios_dir.exists():
        return []
    names: list[str] = []
    for p in sorted(scenarios_dir.iterdir()):
        if not p.is_file():
            continue
        if p.suffix.lower() not in (".yaml", ".yml", ".json"):
            continue
        names.append(p.stem)
    return names


def _resolve_api_key() -> str | None:
    key = os.environ.get("LLM_PROXY_TEST_API_KEY", "").strip()
    if key:
        return key
    keys_raw = os.environ.get("LLM_PROXY_API_KEYS", "").strip()
    if not keys_raw:
        return None
    return keys_raw.split(",")[0].strip() or None


def _parse_backend_overrides(pairs: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in pairs:
        if not item:
            continue
        if ":" not in item:
            raise SystemExit(f"Invalid --backend '{item}' (expected provider:api_type)")
        provider, api_type = item.split(":", 1)
        provider = provider.strip().lower()
        api_type = api_type.strip().lower()
        if provider not in ("openai", "gemini"):
            raise SystemExit(f"Invalid --backend provider '{provider}' (expected openai or gemini)")
        if api_type not in ("chat_completions", "responses"):
            raise SystemExit(f"Invalid --backend api_type '{api_type}' (expected chat_completions or responses)")
        if provider == "openai":
            out["LLM_PROXY_BACKEND_OPENAI_API_TYPE"] = api_type
        else:
            out["LLM_PROXY_BACKEND_GEMINI_API_TYPE"] = api_type
    return out


def _extract_provider_from_backend(backend_overrides: dict[str, str]) -> str | None:
    """Extract the provider from backend config overrides.

    Args:
        backend_overrides: Dict like {"LLM_PROXY_BACKEND_OPENAI_API_TYPE": "responses"}

    Returns:
        Provider name ("openai" or "gemini") or None if not specified
    """
    for key in backend_overrides:
        if key.startswith("LLM_PROXY_BACKEND_"):
            # Extract provider from key: LLM_PROXY_BACKEND_OPENAI_API_TYPE → openai
            provider_part = key.replace("LLM_PROXY_BACKEND_", "").replace("_API_TYPE", "")
            return provider_part.lower()
    return None


def _effective_backend_config(overrides: dict[str, str]) -> dict[str, str]:
    # Used only for scenario compatibility checks.
    return {
        "openai_api_type": overrides.get("LLM_PROXY_BACKEND_OPENAI_API_TYPE") or os.environ.get("LLM_PROXY_BACKEND_OPENAI_API_TYPE") or "chat_completions",
        "gemini_api_type": overrides.get("LLM_PROXY_BACKEND_GEMINI_API_TYPE") or os.environ.get("LLM_PROXY_BACKEND_GEMINI_API_TYPE") or "chat_completions",
    }


def _load_requested_scenarios(loader: ScenarioLoader, scenarios_dir: Path, requested: list[str]) -> list[ScenarioFile]:
    if not requested:
        return [loader.load_scenario(scenarios_dir / f"{name}.yaml") for name in loader.list_scenarios()]

    scenarios: list[ScenarioFile] = []
    for item in requested:
        p = Path(item)
        if p.suffix.lower() in (".yaml", ".yml", ".json") or p.as_posix().startswith(".") or "/" in item:
            scenarios.append(loader.load_scenario(p))
        else:
            scenarios.append(loader.load_scenario(scenarios_dir / f"{item}.yaml"))
    return scenarios


def _parse_tag_args(values: list[str]) -> set[str]:
    out: set[str] = set()
    for v in values:
        if v is None:
            continue
        for part in str(v).split(","):
            s = part.strip().lower()
            if s:
                out.add(s)
    return out


def _filter_scenarios_by_tags(
    scenarios: list[ScenarioFile], *, include: set[str], exclude: set[str]
) -> list[ScenarioFile]:
    out: list[ScenarioFile] = []
    for s in scenarios:
        scenario_tags = set(getattr(s, "tags", []) or [])
        if include and not (scenario_tags & include):
            continue
        if exclude and (scenario_tags & exclude):
            continue
        out.append(s)
    return out


def _scenario_compatible_with_backend(scenario: ScenarioFile, backend: dict[str, str]) -> bool:
    requires = scenario.requires.get("backend_config") or {}
    if not isinstance(requires, dict):
        return True

    want_openai = str(requires.get("openai_api_type") or "any").strip().lower()
    want_gemini = str(requires.get("gemini_api_type") or "any").strip().lower()

    if want_openai not in ("any", backend.get("openai_api_type")):
        return False
    if want_gemini not in ("any", backend.get("gemini_api_type")):
        return False
    return True


def _scenario_skip_reason(scenario: ScenarioFile, backend: dict[str, str]) -> str:
    requires = scenario.requires.get("backend_config") or {}
    if not isinstance(requires, dict):
        return "scenario requires mismatch"
    return f"requires backend_config={requires} (current={backend})"


def _run_test_case(
    *,
    client: ProxyClient,
    scenario_name: str,
    test: TestCase,
    reporter: TestReporter,
    validator: ResponseValidator,
    stream_validator: StreamingValidator,
    backend_provider: str | None = None,
    scenario_vars: dict[str, Any] | None = None,
) -> None:
    # Override model based on backend provider if specified
    request_data = dict(test.request)

    if backend_provider and "model" in request_data:
        default_model = PROVIDER_DEFAULT_MODELS.get(backend_provider)
        if default_model:
            request_data["model"] = default_model

    if scenario_vars:
        request_data = _substitute_vars(request_data, scenario_vars)

    started = time.time()
    resp_json: Any = None
    try:
        if test.is_streaming:
            from tests.lib.streaming_validator import StreamingValidationInput

            sresp = client.request_streaming(test.method, test.endpoint, request_data)
            expect = dict(test.expect)
            result = stream_validator.validate(
                StreamingValidationInput(status_code=sresp.status_code, events=sresp.events),
                expect,
            )
        else:
            resp = client.request(test.method, test.endpoint, request_data)
            result = validator.validate(resp, test.expect)
            try:
                resp_json = resp.json()
            except Exception:
                resp_json = None
    except Exception as exc:
        reporter.record(
            scenario=scenario_name,
            test=test.name,
            status="fail",
            details=str(exc),
            duration_ms=int((time.time() - started) * 1000),
            errors=[{"kind": "exception", "error": str(exc)}],
        )
        return

    duration_ms = int((time.time() - started) * 1000)
    if result.passed:
        if scenario_vars is not None and isinstance(resp_json, (dict, list)):
            _apply_captures(expectations=test.expect, payload=resp_json, scenario_vars=scenario_vars)
        reporter.record(scenario=scenario_name, test=test.name, status="pass", duration_ms=duration_ms)
    else:
        reporter.record(
            scenario=scenario_name,
            test=test.name,
            status="fail",
            details=result.errors[0].get("kind") if result.errors else "validation_failed",
            duration_ms=duration_ms,
            errors=result.errors,
        )


def _substitute_vars(obj: Any, vars: dict[str, Any]) -> Any:
    if isinstance(obj, str):
        # Exact match: allow non-string substitution.
        if obj.startswith("${") and obj.endswith("}") and obj.count("${") == 1:
            key = obj[2:-1]
            if key in vars:
                return vars[key]
        # Inline: string substitution.
        out = obj
        for k, v in vars.items():
            out = out.replace("${" + k + "}", str(v))
        return out
    if isinstance(obj, list):
        return [_substitute_vars(v, vars) for v in obj]
    if isinstance(obj, dict):
        return {k: _substitute_vars(v, vars) for k, v in obj.items()}
    return obj


def _apply_captures(*, expectations: dict[str, Any], payload: Any, scenario_vars: dict[str, Any]) -> None:
    captures = expectations.get("capture") or []
    if not captures or not isinstance(captures, list):
        return
    try:
        from jsonpath_ng import parse as jsonpath_parse
    except Exception:
        return
    for cap in captures:
        if not isinstance(cap, dict):
            continue
        name = cap.get("name")
        path = cap.get("path")
        if not isinstance(name, str) or not name:
            continue
        if not isinstance(path, str) or not path:
            continue
        try:
            expr = jsonpath_parse(path)
            matches = [m.value for m in expr.find(payload)]
        except Exception:
            continue
        if matches:
            scenario_vars[name] = matches[0]


if __name__ == "__main__":
    raise SystemExit(main())
