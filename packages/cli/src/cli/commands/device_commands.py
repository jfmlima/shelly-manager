"""
Device-related Click commands.
"""

import sys
from typing import Any

import click
from core.domain.entities.exceptions import FirmwareConfigurationError
from core.domain.enums.enums import UpdateChannel
from core.domain.value_objects.action_result import ActionResult
from core.domain.value_objects.base_device_request import BaseDeviceRequest
from core.domain.value_objects.component_action_request import (
    ComponentActionRequest,
)
from core.use_cases.execute_component_action import ExecuteComponentActionUseCase
from core.use_cases.update_device_from_local import UpdateDeviceFromLocal
from rich.console import Console
from rich.markup import escape

from ..exceptions import EXIT_ERROR, EXIT_VALIDATION
from ..presentation.action_results import (
    display_action_results,
    display_actions_list,
)
from ..presentation.device_tables import ResultFormatter
from ..presentation.scan_results import display_scan_results
from ..presentation.styles import Messages
from .common import (
    async_command,
    common_options,
    create_scan_request,
    device_targeting_options,
    error_text,
)
from .device_runner import (
    list_actions,
    read_statuses,
    run_on_devices,
    scan_with_progress,
)


@click.group()
def device_commands() -> None:
    pass


@device_commands.command()
@click.argument("targets", nargs=-1)
@click.option("--use-mdns", is_flag=True, help="Use mDNS to discover devices")
@click.option(
    "--include-beta",
    is_flag=True,
    help="Count beta-only firmware updates as available (hidden by default)",
)
@click.option(
    "--show-unreachable",
    is_flag=True,
    help="List every address that did not answer, with the reason",
)
@device_targeting_options
@common_options
@click.pass_context
@async_command
async def scan(
    ctx: click.Context,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    use_mdns: bool,
    include_beta: bool,
    show_unreachable: bool,
    timeout: int,
    workers: int,
) -> None:
    """
    Discover Shelly devices by scanning IP targets or using mDNS.

    Examples:
      shelly-manager scan 192.168.1.1-50
      shelly-manager scan 192.168.1.0/24
      shelly-manager scan -t 192.168.1.100 -t 192.168.1.101
      shelly-manager scan --use-mdns
      shelly-manager scan 192.168.1.0/24 --include-beta
      shelly-manager scan -t 192.168.1.100 -t 192.168.1.101 --show-unreachable
    """
    console = ctx.obj.console
    container = ctx.obj.container

    request = create_scan_request(
        list(targets) + list(targets_opt),
        timeout,
        workers,
        use_mdns=use_mdns,
        include_failed=True,
    )

    devices_found = await scan_with_progress(
        console, container.get_scan_interactor(), request, "Scanning for devices..."
    )
    display_scan_results(
        console,
        devices_found,
        include_beta=include_beta,
        show_unreachable=show_unreachable,
    )


@device_commands.command("list")
@click.argument("targets", nargs=-1)
@click.option(
    "--include-beta",
    is_flag=True,
    help="Count beta-only firmware updates as available (hidden by default)",
)
@device_targeting_options
@common_options
@click.pass_context
@async_command
async def list_devices(
    ctx: click.Context,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    include_beta: bool,
    timeout: int,
    workers: int,
) -> None:
    """
    Similar to scan but optimized for listing known devices with full details in a table format.

    Examples:
      shelly-manager device list 192.168.1.0/24
      shelly-manager device list -t 192.168.1.100 -t 192.168.1.101
      shelly-manager device list 192.168.1.0/24 --include-beta
    """
    console = ctx.obj.console
    container = ctx.obj.container

    request = create_scan_request(list(targets) + list(targets_opt), timeout, workers)

    devices_found = await scan_with_progress(
        console, container.get_scan_interactor(), request, "Listing devices..."
    )

    if devices_found:
        display_scan_results(console, devices_found, include_beta=include_beta)
    else:
        console.print(f"\n{Messages.warning('No devices found')}")


@device_commands.command()
@click.argument("targets", nargs=-1, required=False)
@click.option(
    "--include-beta",
    is_flag=True,
    help="Include beta-only firmware updates in the update list (hidden by default)",
)
@device_targeting_options
@common_options
@click.pass_context
@async_command
async def status(
    ctx: click.Context,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    include_beta: bool,
    timeout: int,
    workers: int,
) -> None:
    """
    Get detailed status information including firmware versions, update availability,
    and device health metrics.

    Examples:
      shelly-manager status 192.168.1.100 192.168.1.101
      shelly-manager status -t 192.168.1.0/24
      shelly-manager status 192.168.1.100 --include-beta
    """
    console = ctx.obj.console
    container = ctx.obj.container

    try:
        request = create_scan_request(
            list(targets) + list(targets_opt), timeout, workers
        )
        results = await read_statuses(
            console,
            container.get_scan_interactor(),
            container.get_status_interactor(),
            request,
            ctx.obj.verbose,
        )
    except ValueError as e:
        _print_usage_error(
            console,
            e,
            "shelly-manager device status 192.168.1.100 192.168.1.101",
            "shelly-manager device status 192.168.1.0/24",
        )
        sys.exit(EXIT_VALIDATION)
    ResultFormatter(console).format_device_table(results, include_beta=include_beta)


@click.group()
def actions() -> None:
    """🎯 Component actions - execute actions on device components."""
    pass


@actions.command("list")
@click.argument("targets", nargs=-1)
@device_targeting_options
@click.option("--component-type", help="Filter by component type")
@common_options
@click.pass_context
@async_command
async def list_component_actions(
    ctx: click.Context,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    component_type: str | None,
    timeout: int,
    workers: int,
) -> None:
    """📋 List available actions for device components.

    Show all available actions that can be performed on device components.

    Examples:
      shelly-manager device actions list -t 192.168.1.100
      shelly-manager device actions list 192.168.1.0/24
      shelly-manager device actions list -t 192.168.1.100 --component-type switch
    """
    console = ctx.obj.console
    container = ctx.obj.container

    try:
        request = create_scan_request(
            list(targets) + list(targets_opt), timeout, workers
        )
        results = await list_actions(
            console,
            container.get_scan_interactor(),
            container.get_component_actions_interactor(),
            request,
            component_type,
        )
    except ValueError as e:
        _print_usage_error(
            console,
            e,
            "shelly-manager device actions list -t 192.168.1.100",
            "shelly-manager device actions list 192.168.1.0/24",
        )
        sys.exit(EXIT_VALIDATION)
    display_actions_list(console, results)


@actions.command("execute")
@click.argument("component_key")
@click.argument("action")
@click.argument("targets", nargs=-1)
@device_targeting_options
@click.option("--force", is_flag=True, help="Skip confirmation")
@common_options
@click.pass_context
@async_command
async def execute_component_action(
    ctx: click.Context,
    component_key: str,
    action: str,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    force: bool,
    timeout: int,
    workers: int,
) -> None:
    """🎯 Execute action on device components.

    Execute any available action on device components.

    The action may be bare or carry the namespace that "actions list" prints.

    Examples:
      shelly-manager device actions execute shelly Reboot -t 192.168.1.100
      shelly-manager device actions execute switch:0 Toggle -t 192.168.1.100
      shelly-manager device actions execute switch:0 Switch.Toggle -t 192.168.1.100
    """
    await _run_component_action(
        ctx,
        targets=list(targets) + list(targets_opt),
        timeout=timeout,
        workers=workers,
        force=force,
        component_key=component_key,
        action=action,
        examples=(
            "shelly-manager device actions execute shelly Reboot -t 192.168.1.100",
            "shelly-manager device actions execute switch:0 Toggle -t 192.168.1.0/24",
        ),
    )


device_commands.add_command(actions)


@device_commands.command("reboot")
@click.argument("targets", nargs=-1)
@device_targeting_options
@click.option("--force", is_flag=True)
@common_options
@click.pass_context
@async_command
async def reboot_devices(
    ctx: click.Context,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    force: bool,
    timeout: int,
    workers: int,
) -> None:
    """🔄 Reboot devices (shortcut for: actions execute shelly Reboot).

    Examples:
      shelly-manager device reboot -t 192.168.1.100
      shelly-manager device reboot 192.168.1.0/24 --force
    """
    await _run_component_action(
        ctx,
        targets=list(targets) + list(targets_opt),
        timeout=timeout,
        workers=workers,
        force=force,
        component_key="shelly",
        action="Reboot",
        examples=(
            "shelly-manager device reboot -t 192.168.1.100",
            "shelly-manager device reboot 192.168.1.0/24 --force",
        ),
    )


@device_commands.command("update")
@click.argument("targets", nargs=-1)
@device_targeting_options
@click.option(
    "--channel",
    type=click.Choice([channel.value for channel in UpdateChannel]),
    default=UpdateChannel.STABLE.value,
)
@click.option(
    "--source",
    type=click.Choice(["internet", "local"]),
    default="internet",
    help=(
        "Where the device fetches firmware from: internet (device downloads "
        "from Shelly) or local (cached in this host's firmware store and "
        "served to the device by the manager API, which must share it)"
    ),
)
@click.option("--force", is_flag=True)
@common_options
@click.pass_context
@async_command
async def update_firmware(
    ctx: click.Context,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    channel: str,
    source: str,
    force: bool,
    timeout: int,
    workers: int,
) -> None:
    """🚀 Update device firmware (shortcut for: actions execute shelly Update).

    Examples:
      shelly-manager device update -t 192.168.1.100
      shelly-manager device update 192.168.1.0/24 --channel beta
      shelly-manager device update -t 192.168.1.100 --source local
    """
    await _run_component_action(
        ctx,
        targets=list(targets) + list(targets_opt),
        timeout=timeout,
        workers=workers,
        force=force,
        component_key="shelly",
        action="Update",
        parameters=UpdateChannel(channel).to_update_parameters(),
        examples=(
            "shelly-manager device update -t 192.168.1.100",
            "shelly-manager device update 192.168.1.0/24 --channel beta",
        ),
        from_local_store=source == "local",
        channel=channel,
    )


@device_commands.command("toggle")
@click.argument("component_key")
@click.argument("targets", nargs=-1)
@device_targeting_options
@click.option("--force", is_flag=True)
@common_options
@click.pass_context
@async_command
async def toggle_component(
    ctx: click.Context,
    component_key: str,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    force: bool,
    timeout: int,
    workers: int,
) -> None:
    """🔄 Toggle switch component (shortcut for: actions execute switch:X Toggle).

    Examples:
      shelly-manager device toggle switch:0 -t 192.168.1.100
      shelly-manager device toggle switch:1 192.168.1.0/24
    """
    await _run_component_action(
        ctx,
        targets=list(targets) + list(targets_opt),
        timeout=timeout,
        workers=workers,
        force=force,
        component_key=component_key,
        action="Toggle",
        examples=(
            "shelly-manager device toggle switch:0 -t 192.168.1.100",
            "shelly-manager device toggle switch:1 192.168.1.0/24",
        ),
    )


def _print_usage_error(console: Console, error: Exception, *examples: str) -> None:
    console.print(Messages.error(escape(error_text(error))))
    console.print("\nExamples:")
    for example in examples:
        console.print(f"  {example}")


async def _run_component_action(
    ctx: click.Context,
    *,
    targets: list[str],
    timeout: float,
    workers: int,
    force: bool,
    component_key: str,
    action: str,
    examples: tuple[str, ...],
    parameters: dict[str, Any] | None = None,
    from_local_store: bool = False,
    channel: str = "stable",
) -> None:
    """Run one component action across every requested device.

    ``from_local_store`` serves a firmware update out of this host's own
    firmware store rather than leaving each device to fetch from the
    internet; ``channel`` picks the release it serves.
    """
    console = ctx.obj.console
    container = ctx.obj.container
    parameters = parameters or {}
    action_type = f"{component_key}.{action}"

    try:
        request = create_scan_request(targets, timeout, workers)
        if from_local_store:
            update_from_local: UpdateDeviceFromLocal = (
                container.get_update_device_from_local_interactor()
            )

            async def run_local_update(device_ip: str) -> ActionResult:
                return await update_from_local.execute(
                    BaseDeviceRequest(device_ip=device_ip), channel
                )

            results = await run_on_devices(
                console,
                container.get_scan_interactor(),
                request,
                run_local_update,
                action_type=action_type,
                summary="Update from local store",
                progress="Updating firmware from local store",
                failure="Failed to update from local store",
                force=force,
                fatal=(FirmwareConfigurationError,),
            )
        else:
            execute_action: ExecuteComponentActionUseCase = (
                container.get_execute_component_action_interactor()
            )

            async def run_action(device_ip: str) -> ActionResult:
                return await execute_action.execute(
                    ComponentActionRequest(
                        device_ip=device_ip,
                        component_key=component_key,
                        action=action,
                        parameters=parameters,
                    )
                )

            results = await run_on_devices(
                console,
                container.get_scan_interactor(),
                request,
                run_action,
                action_type=action_type,
                summary=f"{action} on {component_key}",
                progress=f"Executing {action} on {component_key}",
                failure=f"Failed to execute {action}",
                force=force,
            )
    except ValueError as e:
        _print_usage_error(console, e, *examples)
        sys.exit(EXIT_VALIDATION)
    display_action_results(console, results, component_key, action, parameters)
    if not results or not all(result.success for result in results):
        sys.exit(EXIT_ERROR)


__all__ = ["device_commands", "scan"]
