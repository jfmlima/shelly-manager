"""
Bulk operations commands for the CLI.
"""

import json
from pathlib import Path

import click
from core.domain.entities.config_snapshot import (
    CONFIGURABLE_COMPONENT_TYPES,
    EXPORTABLE_COMPONENT_TYPES,
)
from core.use_cases.scan_devices import ScanDevicesUseCase
from rich.markup import escape

from cli.commands.common import (
    async_command,
    confirm_action,
    create_scan_request,
    device_targeting_options,
)
from cli.commands.device_commands import reboot_devices, update_firmware

DEFAULT_TIMEOUT = 3.0


@click.group()
def bulk() -> None:
    """
    🔄 Bulk operations on multiple devices.

    Perform actions on multiple Shelly devices.
    Supports IP addresses, ranges, and CIDR notation.
    """
    pass


bulk.add_command(reboot_devices, "reboot")
bulk.add_command(update_firmware, "update")


@bulk.group()
def config() -> None:
    """
    ⚙️ Bulk configuration operations.

    Export and apply component configurations across multiple devices.
    """
    pass


@config.command()
@click.argument("targets", nargs=-1)
@device_targeting_options
@click.option(
    "--components",
    required=True,
    help="Comma-separated list of component types (e.g., switch,input,cover)",
)
@click.option(
    "--output",
    "-o",
    required=True,
    type=click.Path(),
    help="Output file path for exported configuration",
)
@click.option("--force", is_flag=True, help="Overwrite output file if it exists")
@click.option(
    "--workers",
    type=int,
    default=10,
    help="Number of concurrent operations (default: 10)",
)
@click.pass_context
@async_command
async def export(
    ctx: click.Context,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    components: str,
    output: str,
    force: bool,
    workers: int,
) -> None:
    """
    📤 Export component configurations from multiple devices.

    Examples:
      shelly-manager bulk config export 192.168.1.0/24 --components switch,input --output configs.json
      shelly-manager bulk config export -t 192.168.1.100 -t 192.168.1.101 --components switch -o switch-configs.json
    """
    console = ctx.obj.console
    container = ctx.obj.container

    component_types = [comp.strip() for comp in components.split(",")]
    invalid_types = [
        comp for comp in component_types if comp not in EXPORTABLE_COMPONENT_TYPES
    ]
    if invalid_types:
        raise ValueError(f"Invalid component types: {invalid_types}")

    output_path = Path(output)
    if output_path.exists() and not force:
        console.print(
            f"[red]Error: Output file '{escape(output)}' already exists. "
            "Use --force to overwrite."
        )
        raise click.Abort()

    device_ips = await _device_ips(
        container.get_scan_interactor(), list(targets) + list(targets_opt), workers
    )
    result = await container.get_bulk_operations_interactor().export_bulk_config(
        device_ips, component_types
    )

    try:
        with open(output, "w") as f:
            json.dump(result, f, indent=2)
        console.print(f"[green]Configuration exported to {escape(output)}")
    except Exception as e:
        console.print(f"[red]Error writing to file: {escape(str(e))}")
        raise click.Abort() from e


@config.command()
@click.argument("targets", nargs=-1)
@device_targeting_options
@click.option(
    "--component",
    required=True,
    help="Single component type to apply configuration to (e.g., switch, input)",
)
@click.option(
    "--config-file",
    type=click.Path(exists=True),
    help="Path to JSON configuration file",
)
@click.option(
    "--config",
    help="JSON configuration string (alternative to --config-file)",
)
@click.option("--force", is_flag=True, help="Skip confirmation prompts")
@click.option(
    "--workers",
    type=int,
    default=10,
    help="Number of concurrent operations (default: 10)",
)
@click.pass_context
@async_command
async def apply(
    ctx: click.Context,
    targets: tuple[str, ...],
    targets_opt: tuple[str, ...],
    component: str,
    config_file: str | None,
    config: str | None,
    force: bool,
    workers: int,
) -> None:
    """
    📥 Apply configuration to component type on multiple devices.

    ⚠️  SAFETY WARNING: This will modify device configurations.
    Consider creating backups before applying configurations.

    Examples:
      shelly-manager bulk config apply 192.168.1.0/24 --component switch --config-file switch.json
      shelly-manager bulk config apply -t 192.168.1.100 -t 192.168.1.101 --component switch --config '{"in_mode":"flip"}'
    """
    console = ctx.obj.console
    container = ctx.obj.container
    all_targets = list(targets) + list(targets_opt)

    if component not in CONFIGURABLE_COMPONENT_TYPES:
        raise ValueError(f"Invalid component type: {component}")

    if not config_file and not config:
        raise ValueError("Either --config-file or --config must be provided.")

    if config_file and config:
        raise ValueError("Cannot use both --config-file and --config options.")

    config_source = ""

    if config_file:
        try:
            with open(config_file) as f:
                config_data = json.load(f)
            config_source = f"file: {config_file}"
        except (FileNotFoundError, json.JSONDecodeError) as e:
            raise ValueError(f"Error reading config file: {e}") from e
    else:
        try:
            assert config is not None
            config_data = json.loads(config)
            config_source = "command line"
        except json.JSONDecodeError as e:
            raise ValueError(f"Error parsing config JSON: {e}") from e

    if not isinstance(config_data, dict):
        raise ValueError("Configuration must be a JSON object")

    if not force:
        device_count = len(all_targets) if all_targets else "discovered"
        console.print(
            f"[yellow]⚠️  You are about to apply configuration to [bold]{component}[/bold] components on [bold]{device_count}[/bold] devices."
        )
        console.print(f"[yellow]Configuration source: {config_source}")
        console.print(f"[yellow]Configuration: {json.dumps(config_data, indent=2)}")

        if not confirm_action("Do you want to continue?"):
            console.print("Operation cancelled.")
            raise click.Abort()

    device_ips = await _device_ips(
        container.get_scan_interactor(), all_targets, workers
    )
    results = await container.get_bulk_operations_interactor().apply_bulk_config(
        device_ips, component, config_data
    )

    successful = len([r for r in results if r.success])
    failed = len([r for r in results if not r.success])

    console.print(
        f"[green]Configuration applied successfully to {successful} components"
    )
    if failed > 0:
        console.print(f"[red]{failed} components failed")
        for result in results:
            if not result.success:
                console.print(f"[red]  {result.device_ip}: {escape(str(result.error))}")


async def _device_ips(
    scan: ScanDevicesUseCase, targets: list[str], workers: int
) -> list[str]:
    request = create_scan_request(targets, DEFAULT_TIMEOUT, workers)
    device_ips = [device.ip for device in await scan.execute(request)]
    if not device_ips:
        raise ValueError("No devices found or specified")
    return device_ips
