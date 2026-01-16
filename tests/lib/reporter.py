from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from rich.console import Console
from rich.table import Table


@dataclass(frozen=True)
class TestReportItem:
    scenario: str
    test: str
    status: str  # pass|fail|skip
    details: str = ""
    duration_ms: int | None = None


class TestReporter:
    def __init__(self, *, verbose: bool = False) -> None:
        self.console = Console()
        self.verbose = verbose
        self.items: list[TestReportItem] = []

    def start_test_run(self, total_scenarios: int) -> None:
        self.console.print(f"Running {total_scenarios} scenario(s)")

    def start_scenario(self, scenario_name: str, description: str) -> None:
        self.console.print()
        self.console.print(f"[bold]{scenario_name}[/bold] - {description}")

    def record(
        self,
        *,
        scenario: str,
        test: str,
        status: str,
        details: str = "",
        duration_ms: int | None = None,
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.items.append(TestReportItem(scenario=scenario, test=test, status=status, details=details, duration_ms=duration_ms))
        if status == "pass":
            self.console.print(f"  [green]PASS[/green] {test}")
        elif status == "skip":
            self.console.print(f"  [yellow]SKIP[/yellow] {test} - {details}")
        else:
            self.console.print(f"  [red]FAIL[/red] {test} - {details}")
            if errors:
                for err in errors[:8]:
                    self.console.print(f"        - {err}")

    def print_summary(self) -> int:
        passed = sum(1 for i in self.items if i.status == "pass")
        failed = sum(1 for i in self.items if i.status == "fail")
        skipped = sum(1 for i in self.items if i.status == "skip")

        self.console.print()
        table = Table(title="Scenario Test Summary")
        table.add_column("Passed", justify="right")
        table.add_column("Failed", justify="right")
        table.add_column("Skipped", justify="right")
        table.add_row(str(passed), str(failed), str(skipped))
        self.console.print(table)
        return 1 if failed else 0

