"""Console output of component actions."""

from dataclasses import dataclass, field
from typing import Any

from core.domain.value_objects.action_result import ActionResult
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table


@dataclass(frozen=True)
class ComponentActionsListResult:
    ip: str
    available_actions: dict[str, list[str]] = field(default_factory=dict)
    error: str | None = None


def display_action_results(
    console: Console,
    results: list[ActionResult],
    component_key: str,
    action: str,
    parameters: dict[str, Any],
) -> None:
    if not results:
        console.print("\n[yellow]No device answered at the given targets[/yellow]")
        return

    title = f"Component Action Results: {component_key}.{action}"
    if parameters:
        params_str = ", ".join(f"{k}={v}" for k, v in parameters.items())
        title += f" ({params_str})"

    table = Table(title=title)
    table.add_column("Device IP", style="cyan")
    table.add_column("Status", style="bold")
    table.add_column("Message", style="white")

    successful = 0
    for result in results:
        status = "[green]✓ Success[/green]" if result.success else "[red]✗ Failed[/red]"
        if result.success:
            successful += 1

        table.add_row(
            result.device_ip,
            status,
            escape(result.message or "No message"),
        )

    console.print()
    console.print(table)

    total = len(results)
    failed = total - successful
    summary = f"[green]{successful} successful[/green]"
    if failed > 0:
        summary += f", [red]{failed} failed[/red]"
    summary += f" out of {total} devices"

    console.print(f"\n{summary}")


def display_actions_list(
    console: Console, results: list[ComponentActionsListResult]
) -> None:
    if not results:
        console.print("\n[yellow]No results to display[/yellow]")
        return

    for result in results:
        if result.error is not None:
            console.print(
                f"\n[red]Failed to get actions for {result.ip}: {escape(result.error)}[/red]"
            )
            continue

        if not result.available_actions:
            console.print(f"\n[yellow]No actions available for {result.ip}[/yellow]")
            continue

        content = []
        for component_key, actions in result.available_actions.items():
            if actions:
                actions_str = ", ".join(actions)
                content.append(f"[cyan]{component_key}[/cyan]: {actions_str}")
            else:
                content.append(
                    f"[cyan]{component_key}[/cyan]: [dim]No actions available[/dim]"
                )

        panel = Panel(
            "\n".join(content),
            title=f"[bold]Available Actions - {result.ip}[/bold]",
            expand=False,
            border_style="blue",
        )
        console.print(panel)
