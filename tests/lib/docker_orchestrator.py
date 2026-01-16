from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx


class DockerOrchestrator:
    def __init__(
        self,
        *,
        compose_file: Path,
        service_name: str = "llm-proxy",
        base_url: str = "http://localhost:8000",
        verbose: bool = False,
    ) -> None:
        self.compose_file = compose_file
        self.service_name = service_name
        self.base_url = base_url.rstrip("/")
        self.verbose = verbose

        self._compose_cmd = _detect_compose_cmd()
        self._tmp_env_file: str | None = None

    def start(self, backend_config: dict[str, Any] | None = None) -> bool:
        env = os.environ.copy()
        env_file = self._build_env_file(backend_config or {})
        if env_file:
            env["LLM_PROXY_ENV_FILE"] = env_file

        cmd = f"{self._compose_cmd} -f {shlex_quote(str(self.compose_file))} up -d --build"
        self._run(cmd, env=env)
        return self.wait_for_health(f"{self.base_url}/healthz", timeout_s=60)

    def stop(self) -> None:
        env = os.environ.copy()
        if self._tmp_env_file:
            env["LLM_PROXY_ENV_FILE"] = self._tmp_env_file
        try:
            cmd = f"{self._compose_cmd} -f {shlex_quote(str(self.compose_file))} down --remove-orphans"
            self._run(cmd, env=env, check=False)
        finally:
            if self._tmp_env_file:
                try:
                    os.unlink(self._tmp_env_file)
                except OSError:
                    pass
                self._tmp_env_file = None

    def wait_for_health(self, url: str, timeout_s: int) -> bool:
        deadline = time.time() + timeout_s
        last_err: str | None = None
        with httpx.Client(timeout=httpx.Timeout(2.0)) as client:
            while time.time() < deadline:
                try:
                    r = client.get(url)
                    if r.status_code == 200:
                        return True
                    last_err = f"status={r.status_code}"
                except Exception as exc:
                    last_err = str(exc)
                time.sleep(0.5)
        if self.verbose:
            print(f"[docker] health check failed: {last_err}")
        return False

    def is_running(self) -> bool:
        env = os.environ.copy()
        if self._tmp_env_file:
            env["LLM_PROXY_ENV_FILE"] = self._tmp_env_file
        cmd = f"{self._compose_cmd} -f {shlex_quote(str(self.compose_file))} ps --status running"
        cp = self._run(cmd, env=env, check=False)
        return self.service_name in (cp.stdout or "")

    def _build_env_file(self, overrides: dict[str, Any]) -> str | None:
        if not overrides:
            return None

        base_env_path = self.compose_file.parent / ".env"
        base_text = ""
        if base_env_path.exists():
            base_text = base_env_path.read_text(encoding="utf-8")

        tmp = tempfile.NamedTemporaryFile(prefix="llm-proxy-test-env-", suffix=".env", delete=False, mode="w", encoding="utf-8")
        self._tmp_env_file = tmp.name
        tmp.write(base_text)
        if base_text and not base_text.endswith("\n"):
            tmp.write("\n")
        for k, v in overrides.items():
            tmp.write(f"{k}={v}\n")
        tmp.close()
        return self._tmp_env_file

    def _run(self, cmd: str, *, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
        if self.verbose:
            print(f"[docker] $ {cmd}")
        return subprocess.run(cmd, shell=True, text=True, capture_output=True, env=env, check=check)


def _detect_compose_cmd() -> str:
    if shutil.which("docker"):
        try:
            subprocess.run(["docker", "compose", "version"], check=True, capture_output=True, text=True)
            return "docker compose"
        except Exception:
            pass
    if shutil.which("docker-compose"):
        return "docker-compose"
    raise RuntimeError("Neither 'docker compose' nor 'docker-compose' found in PATH")


def shlex_quote(s: str) -> str:
    # Avoid importing shlex (tiny), keep a safe quote for shell=True commands.
    return "'" + s.replace("'", "'\"'\"'") + "'"

