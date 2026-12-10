"""
Component actions CLI use case.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

from core.domain.entities.discovered_device import DiscoveredDevice
from core.domain.entities.exceptions import FirmwareConfigurationError
from core.domain.enums.enums import Status
from core.domain.value_objects.action_result import ActionResult
from core.domain.value_objects.base_device_request import BaseDeviceRequest
from core.domain.value_objects.component_action_request import (
    ComponentActionRequest,
)
from core.domain.value_objects.get_component_actions_request import (
    GetComponentActionsRequest,
)
from core.domain.value_objects.scan_request import ScanRequest
from core.use_cases.scan_devices import FOUND_STATUSES
from core.utils.target_parser import parse_target
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from cli.dependencies.container import CLIContainer
from cli.exceptions import OperationCancelledError

from ..common.progress_tracking import ProgressTracker
from ..common.result_formatting import ResultFormatter

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ComponentActionsListResult:
    ip: str
    available_actions: dict[str, list[str]] = field(default_factory=dict)
    error: str | None = None


class ComponentActionsUseCase:
    """Unified CLI use case for all component actions."""

    def __init__(self, container: CLIContainer, console: Console):
        self._container = container
        self._console = console
        self._progress_tracker = ProgressTracker(console)
        self._result_formatter = ResultFormatter(console)

    async def execute_action(
        self,
        request: ScanRequest,
        component_key: str,
        action: str,
        parameters: dict[str, Any],
        force: bool,
    ) -> list[ActionResult]:
        """Execute component action on multiple devices with progress tracking.

        Args:
            request: The targets to look for devices at
            component_key: Component to act on (e.g., 'switch:0', 'shelly')
            action: Action to execute (e.g., 'Toggle', 'Reboot')
            parameters: Action-specific parameters
            force: Whether to skip the confirmation prompt

        Returns:
            One result per device, then one per address that failed
        """
        action_type = f"{component_key}.{action}"
        device_ips, unanswered = await self._discover_targets(request, action_type)

        if not device_ips:
            return unanswered

        if not force:
            action_desc = f"{action} on {component_key}"
            devices = ", ".join(device_ips[:3]) + (
                f" and {len(device_ips)-3} more" if len(device_ips) > 3 else ""
            )

            self._console.print(f"\n[yellow]About to execute:[/yellow] {action_desc}")
            self._console.print(f"[yellow]Target devices:[/yellow] {devices}")

            if not self._console.input("\nContinue? [y/N]: ").lower().startswith("y"):
                raise OperationCancelledError("Operation cancelled by user")

        results = []
        execute_interactor = self._container.get_execute_component_action_interactor()

        async with self._progress_tracker.track_progress(
            f"Executing {action} on {component_key}",
            total=len(device_ips),
        ) as progress:
            for device_ip in device_ips:
                try:
                    core_request = ComponentActionRequest(
                        device_ip=device_ip,
                        component_key=component_key,
                        action=action,
                        parameters=parameters,
                    )
                    results.append(await execute_interactor.execute(core_request))

                except Exception as e:
                    results.append(
                        _failure(
                            device_ip, action_type, f"Failed to execute {action}", e
                        )
                    )

                progress.advance()

        return results + unanswered

    async def execute_local_update(
        self, request: ScanRequest, channel: str, force: bool
    ) -> list[ActionResult]:
        """Update devices with firmware served from the manager's local store.

        Same discovery, confirmation and progress flow as ``execute_action``,
        but each device goes through the local-update interactor, which caches
        the bundle on the manager host and points the device at it.
        """
        action_type = "shelly.Update"
        device_ips, unanswered = await self._discover_targets(request, action_type)

        if not device_ips:
            return unanswered

        if not force:
            devices = ", ".join(device_ips[:3]) + (
                f" and {len(device_ips)-3} more" if len(device_ips) > 3 else ""
            )

            self._console.print(
                "\n[yellow]About to execute:[/yellow] Update from local store"
            )
            self._console.print(f"[yellow]Target devices:[/yellow] {devices}")

            if not self._console.input("\nContinue? [y/N]: ").lower().startswith("y"):
                raise OperationCancelledError("Operation cancelled by user")

        results = []
        update_interactor = self._container.get_update_device_from_local_interactor()

        async with self._progress_tracker.track_progress(
            "Updating firmware from local store",
            total=len(device_ips),
        ) as progress:
            for device_ip in device_ips:
                try:
                    results.append(
                        await update_interactor.execute(
                            BaseDeviceRequest(device_ip=device_ip), channel
                        )
                    )

                except FirmwareConfigurationError:
                    raise

                except Exception as e:
                    results.append(
                        _failure(
                            device_ip,
                            action_type,
                            "Failed to update from local store",
                            e,
                        )
                    )

                progress.advance()

        return results + unanswered

    async def list_actions(
        self, request: ScanRequest, component_type: str | None
    ) -> list[ComponentActionsListResult]:
        """List available component actions for devices.

        Args:
            request: The targets to look for devices at
            component_type: Only list the components of this type

        Returns:
            List of component actions list results
        """
        device_list = await self._container.get_scan_interactor().execute(request)
        device_ips = [d.ip for d in device_list]

        if not device_ips:
            return []

        results = []
        actions_interactor = self._container.get_component_actions_interactor()

        async with self._progress_tracker.track_progress(
            "Getting available actions", total=len(device_ips)
        ) as progress:
            for device_ip in device_ips:
                try:
                    core_request = GetComponentActionsRequest(device_ip=device_ip)
                    actions = await actions_interactor.execute(core_request)

                    if component_type:
                        filtered_actions = {
                            k: v
                            for k, v in actions.items()
                            if k.startswith(component_type)
                        }
                        actions = filtered_actions

                    results.append(
                        ComponentActionsListResult(
                            ip=device_ip, available_actions=actions
                        )
                    )

                except Exception as e:
                    logger.error(f"Failed to get actions for {device_ip}: {e}")
                    results.append(
                        ComponentActionsListResult(ip=device_ip, error=str(e))
                    )

                progress.advance()

        return results

    def display_action_results(
        self,
        results: list[ActionResult],
        component_key: str,
        action: str,
        parameters: dict[str, Any],
    ) -> None:
        """Display component action results in Rich table.

        Args:
            results: List of component action results to display
            component_key: Component the action ran on, for the table title
            action: Action that ran, for the table title
            parameters: Parameters the action ran with, for the table title
        """
        if not results:
            self._console.print(
                "\n[yellow]No device answered at the given targets[/yellow]"
            )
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
            status = (
                "[green]✓ Success[/green]" if result.success else "[red]✗ Failed[/red]"
            )
            if result.success:
                successful += 1

            table.add_row(
                result.device_ip,
                status,
                result.message or "No message",
            )

        self._console.print()
        self._console.print(table)

        total = len(results)
        failed = total - successful
        summary = f"[green]{successful} successful[/green]"
        if failed > 0:
            summary += f", [red]{failed} failed[/red]"
        summary += f" out of {total} devices"

        self._console.print(f"\n{summary}")

    def display_actions_list(self, results: list[ComponentActionsListResult]) -> None:
        """Display available component actions in Rich panels.

        Args:
            results: List of component actions list results to display
        """
        if not results:
            self._console.print("\n[yellow]No results to display[/yellow]")
            return

        for result in results:
            if result.error is not None:
                self._console.print(
                    f"\n[red]Failed to get actions for {result.ip}: {result.error}[/red]"
                )
                continue

            if not result.available_actions:
                self._console.print(
                    f"\n[yellow]No actions available for {result.ip}[/yellow]"
                )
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
            self._console.print(panel)

    async def _discover_targets(
        self, request: ScanRequest, action_type: str
    ) -> tuple[list[str], list[ActionResult]]:
        """Split the targets into devices to act on and failed result rows.

        An address that does not answer is a failure only when it was named on
        its own: the silent addresses of a range or CIDR are expected.
        """
        device_list: list[
            DiscoveredDevice
        ] = await self._container.get_scan_interactor().execute(
            request.model_copy(update={"include_failed": True})
        )
        named = _single_addresses(request.targets)

        device_ips: list[str] = []
        unanswered: list[ActionResult] = []
        for device in device_list:
            if device.status in FOUND_STATUSES:
                device_ips.append(device.ip)
                continue
            silent = device.status == Status.UNREACHABLE
            if silent and device.ip not in named:
                continue
            reason = device.error_message or "no answer"
            unanswered.append(
                ActionResult(
                    success=False,
                    action_type=action_type,
                    device_ip=device.ip,
                    message=(
                        f"Did not answer: {reason}" if silent else f"Failed: {reason}"
                    ),
                    error=reason,
                )
            )
        return device_ips, unanswered


def _single_addresses(targets: list[str]) -> set[str]:
    named: set[str] = set()
    for target in targets:
        addresses = list(parse_target(target))
        if len(addresses) == 1:
            named.add(addresses[0])
    return named


def _failure(
    device_ip: str, action_type: str, message: str, error: Exception
) -> ActionResult:
    return ActionResult(
        success=False,
        action_type=action_type,
        device_ip=device_ip,
        message=message,
        error=str(error),
    )
