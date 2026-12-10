"""Per-device steps that the device commands share."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from core.domain.entities import DeviceStatus
from core.domain.entities.discovered_device import DiscoveredDevice
from core.domain.enums.enums import Status
from core.domain.value_objects.action_result import ActionResult
from core.domain.value_objects.check_device_status_request import (
    CheckDeviceStatusRequest,
)
from core.domain.value_objects.get_component_actions_request import (
    GetComponentActionsRequest,
)
from core.domain.value_objects.scan_request import ScanRequest
from core.use_cases.check_device_status import CheckDeviceStatusUseCase
from core.use_cases.get_component_actions import GetComponentActionsUseCase
from core.use_cases.scan_devices import FOUND_STATUSES, ScanDevicesUseCase
from core.utils.target_parser import parse_target
from rich.console import Console
from rich.markup import escape

from ..exceptions import OperationCancelledError
from ..presentation.action_results import ComponentActionsListResult
from ..presentation.device_tables import FailedStatus
from ..presentation.progress import ProgressTracker
from ..presentation.scan_results import split_failures
from ..presentation.styles import Messages
from .common import confirm_action

logger = logging.getLogger(__name__)


async def scan_with_progress(
    console: Console,
    scan: ScanDevicesUseCase,
    request: ScanRequest,
    description: str,
) -> list[DiscoveredDevice]:
    async with ProgressTracker(console).track_progress(description, total=None) as task:
        results = await scan.execute(request)
        devices, _ = split_failures(results)
        task.update(f"Found {len(devices)} devices")

    return results


async def read_statuses(
    console: Console,
    scan: ScanDevicesUseCase,
    status: CheckDeviceStatusUseCase,
    request: ScanRequest,
    verbose: bool,
) -> list[DeviceStatus | FailedStatus]:
    device_ips = [device.ip for device in await scan.execute(request)]
    results: list[DeviceStatus | FailedStatus] = []
    if not device_ips:
        return results

    async with ProgressTracker(console).track_progress(
        "Checking device status...", total=len(device_ips)
    ) as task:
        for device_ip in device_ips:
            try:
                device_status = await status.execute(
                    CheckDeviceStatusRequest(device_ip=device_ip)
                )
                results.append(
                    device_status or FailedStatus(ip=device_ip, error="No response")
                )
            except Exception as e:
                if verbose:
                    console.print(Messages.device_error(device_ip, escape(str(e))))
                results.append(FailedStatus(ip=device_ip, error=str(e)))

            task.advance()

    return results


async def list_actions(
    console: Console,
    scan: ScanDevicesUseCase,
    actions: GetComponentActionsUseCase,
    request: ScanRequest,
    component_type: str | None,
) -> list[ComponentActionsListResult]:
    device_ips = [device.ip for device in await scan.execute(request)]
    results: list[ComponentActionsListResult] = []
    if not device_ips:
        return results

    async with ProgressTracker(console).track_progress(
        "Getting available actions", total=len(device_ips)
    ) as task:
        for device_ip in device_ips:
            try:
                available = await actions.execute(
                    GetComponentActionsRequest(device_ip=device_ip)
                )
                if component_type:
                    available = {
                        key: names
                        for key, names in available.items()
                        if key.startswith(component_type)
                    }
                results.append(
                    ComponentActionsListResult(
                        ip=device_ip, available_actions=available
                    )
                )
            except Exception as e:
                logger.error(f"Failed to get actions for {device_ip}: {e}")
                results.append(ComponentActionsListResult(ip=device_ip, error=str(e)))

            task.advance()

    return results


async def run_on_devices(
    console: Console,
    scan: ScanDevicesUseCase,
    request: ScanRequest,
    run: Callable[[str], Awaitable[ActionResult]],
    *,
    action_type: str,
    summary: str,
    progress: str,
    failure: str,
    force: bool,
    fatal: tuple[type[Exception], ...] = (),
) -> list[ActionResult]:
    """Run one action on every device at the targets, one device at a time.

    Asks for confirmation unless ``force`` is set. An exception from ``run``
    becomes a failed row with the ``failure`` message, except the ``fatal``
    types, which stop the run.

    Returns one result per device, then one per address that failed.
    """
    device_ips, unanswered = await _discover_targets(scan, request, action_type)

    if not device_ips:
        return unanswered

    if not force:
        devices = ", ".join(device_ips[:3]) + (
            f" and {len(device_ips)-3} more" if len(device_ips) > 3 else ""
        )

        console.print(f"\n[yellow]About to execute:[/yellow] {summary}")
        console.print(f"[yellow]Target devices:[/yellow] {devices}")
        console.print()

        if not confirm_action("Continue?"):
            raise OperationCancelledError("Operation cancelled by user")

    results: list[ActionResult] = []

    async with ProgressTracker(console).track_progress(
        progress, total=len(device_ips)
    ) as task:
        for device_ip in device_ips:
            try:
                results.append(await run(device_ip))
            except fatal:
                raise
            except Exception as e:
                results.append(
                    ActionResult(
                        success=False,
                        action_type=action_type,
                        device_ip=device_ip,
                        message=failure,
                        error=str(e),
                    )
                )

            task.advance()

    return results + unanswered


async def _discover_targets(
    scan: ScanDevicesUseCase, request: ScanRequest, action_type: str
) -> tuple[list[str], list[ActionResult]]:
    """Split the targets into devices to act on and failed result rows.

    An address that does not answer is a failure only when it was named on
    its own: the silent addresses of a range or CIDR are expected.
    """
    device_list: list[Any] = await scan.execute(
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
