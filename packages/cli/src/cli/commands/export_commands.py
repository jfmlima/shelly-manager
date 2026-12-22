"""
Export-related Click commands.
"""

import sys
from pathlib import Path
from typing import Any

import click
from core.domain.entities import DeviceStatus
from core.domain.entities.config_snapshot import EXPORTABLE_COMPONENT_TYPES
from core.domain.value_objects.check_device_status_request import (
    CheckDeviceStatusRequest,
)
from core.use_cases.bulk_operations import BulkOperationsUseCase
from core.use_cases.check_device_status import CheckDeviceStatusUseCase
from core.utils.target_parser import expand_targets
from rich.console import Console
from rich.markup import escape

from ..exceptions import EXIT_VALIDATION, OperationCancelledError
from ..presentation.export_files import (
    build_export_data,
    display_export_summary,
    write_export,
)
from .common import (
    NO_TARGETS,
    async_command,
    confirm_action,
    device_targeting_options,
)


@click.group()
def export_commands() -> None:
    pass


@export_commands.command()
@click.argument("targets", nargs=-1)
@click.option(
    "--output", "-o", type=click.Path(), help="Output file path (default: devices.json)"
)
@click.option(
    "--format",
    type=click.Choice(["json", "csv", "yaml"], case_sensitive=False),
    default="json",
    help="Export format (default: json)",
)
@device_targeting_options
@click.option(
    "--timeout",
    type=float,
    default=5.0,
    help="Request timeout in seconds (default: 5.0)",
)
@click.option(
    "--include-config", is_flag=True, help="Include device configuration in export"
)
@click.option("--pretty", is_flag=True, help="Pretty-print JSON output")
@click.option("--force", is_flag=True, help="Overwrite existing output file")
@click.pass_context
@async_command
async def devices(
    ctx: click.Context,
    output: str,
    format: str,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    timeout: float,
    include_config: bool,
    pretty: bool,
    force: bool,
) -> None:
    """
    📤 Export device information and configurations.

    Export device data to JSON, CSV, or YAML format. Supports IP addresses, ranges,
    and CIDR notation via the targeting system.

    Examples:
      shelly-manager export devices 192.168.1.0/24 --format csv
      shelly-manager export devices -t 192.168.1.100 -t 192.168.1.101 --include-config -o my-devices.json
    """
    console = ctx.obj.console
    container = ctx.obj.container
    format = format.lower()
    all_targets = list(targets) + list(targets_opt)
    output_path = Path(output or f"devices.{format}")

    if (
        output_path.exists()
        and not force
        and not confirm_action(f"File {output_path} already exists. Overwrite?")
    ):
        console.print("[yellow]Export cancelled[/yellow]")
        raise OperationCancelledError("Export cancelled by user")

    if not all_targets:
        console.print(f"[red]❌ {NO_TARGETS}[/red]")
        sys.exit(EXIT_VALIDATION)

    devices = await _read_statuses(
        console, container.get_status_interactor(), all_targets
    )
    if not devices:
        raise click.Abort()

    console.print(
        f"[blue]💾 Exporting {len(devices)} devices to "
        f"{escape(str(output_path))}...[/blue]"
    )
    try:
        config_data = {}
        if include_config:
            config_data = await _read_configurations(
                console, container.get_bulk_operations_interactor(), devices
            )

        export_data = build_export_data(
            devices, all_targets, timeout, format, include_config, config_data
        )
        write_export(export_data, output_path, format, pretty)

        file_size = output_path.stat().st_size
        console.print(
            f"[green]✅ Exported {len(devices)} devices to "
            f"{escape(str(output_path))} ({file_size} bytes)[/green]"
        )
        display_export_summary(
            console,
            output_path,
            format,
            len(devices),
            file_size,
            include_config,
            pretty,
        )
    except Exception as e:
        console.print(f"[red]❌ Error during export: {escape(str(e))}[/red]")
        raise


async def _read_statuses(
    console: Console, status: CheckDeviceStatusUseCase, targets: list[str]
) -> list[DeviceStatus]:
    """Read the status at every target address. Leaves out the ones that fail."""
    try:
        device_ips = expand_targets(targets)
    except ValueError as e:
        console.print(f"[red]❌ Error parsing targets: {escape(str(e))}[/red]")
        return []

    if not device_ips:
        return []

    devices: list[DeviceStatus] = []
    console.print(f"[blue]📊 Getting status from {len(device_ips)} devices...[/blue]")

    for ip in device_ips:
        try:
            device = await status.execute(CheckDeviceStatusRequest(device_ip=ip))
            if device is not None:
                devices.append(device)
                console.print(f"[green]✅ {ip}[/green]")
            else:
                console.print(f"[yellow]⚠️ {ip}: No response[/yellow]")
        except Exception as e:
            console.print(f"[red]❌ {ip}: {escape(str(e))}[/red]")

    if not devices:
        console.print("[yellow]⚠️ No devices responded[/yellow]")

    return devices


async def _read_configurations(
    console: Console,
    bulk_operations: BulkOperationsUseCase,
    devices: list[DeviceStatus],
) -> dict[str, dict[str, Any]]:
    console.print("[blue]⚙️ Retrieving device configurations...[/blue]")

    try:
        device_ips = [device.device_ip for device in devices]
        exported = await bulk_operations.export_bulk_config(
            device_ips, sorted(EXPORTABLE_COMPONENT_TYPES)
        )
        devices_data = exported.get("devices", {})

        result = {}
        for device_ip in device_ips:
            if device_ip in devices_data:
                result[device_ip] = devices_data[device_ip].get("components", {})
                console.print(f"[green]✅ Config for {device_ip}[/green]")
            else:
                console.print(
                    f"[yellow]⚠️ Config for {device_ip}: Device not found in bulk export[/yellow]"
                )

        return result

    except Exception as e:
        console.print(f"[red]❌ Error getting configurations: {escape(str(e))}[/red]")
        return {}


__all__ = ["export_commands"]
