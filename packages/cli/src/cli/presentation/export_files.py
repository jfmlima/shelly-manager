"""Files and console summary of a device export."""

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from core.domain.entities import DeviceStatus
from rich.console import Console
from rich.table import Table

CSV_FIELDS = [
    "ip",
    "device_name",
    "device_type",
    "firmware_version",
    "mac_address",
    "status",
    "last_updated",
    "switch_count",
    "input_count",
    "cover_count",
    "total_power",
    "cloud_connected",
    "has_updates",
    "restart_required",
]


def build_export_data(
    devices: list[DeviceStatus],
    targets: list[str],
    timeout: float,
    format: str,
    include_config: bool,
    config_data: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    export_data: dict[str, Any] = {
        "metadata": {
            "export_timestamp": datetime.now().isoformat(),
            "export_type": "device_export",
            "format": format,
            "include_config": include_config,
            "total_devices": len(devices),
            "scan_settings": {"targets": targets, "timeout": timeout},
        },
        "devices": [],
    }

    for device in devices:
        export_data["devices"].append(
            _device_to_dict(device, config_data.get(device.device_ip))
        )

    return export_data


def write_export(
    data: dict[str, Any], output_path: Path, format: str, pretty: bool
) -> None:
    if format == "json":
        _write_json(data, output_path, pretty)
    elif format == "yaml":
        _write_yaml(data, output_path)
    elif format == "csv":
        _write_csv(data["devices"], output_path)
    else:
        raise ValueError(f"Unsupported export format: {format}")


def display_export_summary(
    console: Console,
    output_path: Path,
    format: str,
    device_count: int,
    file_size: int,
    include_config: bool,
    pretty: bool,
) -> None:
    console.print("\n[bold blue]📋 Export Summary[/bold blue]")

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Property", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Output File", str(output_path))
    table.add_row("Format", format.upper())
    table.add_row("Device Count", str(device_count))
    table.add_row("File Size", f"{file_size} bytes")
    table.add_row("Include Config", "Yes" if include_config else "No")
    table.add_row("Pretty Format", "Yes" if pretty else "No")

    console.print(table)


def _device_to_dict(
    device: DeviceStatus, device_config: dict[str, Any] | None
) -> dict[str, Any]:
    device_dict: dict[str, Any] = {
        "ip": device.device_ip,
        "device_name": device.device_name,
        "device_type": device.device_type,
        "firmware_version": device.firmware_version,
        "mac_address": device.mac_address,
        "last_updated": (
            device.last_updated.isoformat() if device.last_updated else None
        ),
    }

    summary = device.get_device_summary()
    device_dict["summary"] = {
        "switch_count": summary["switch_count"],
        "input_count": summary["input_count"],
        "cover_count": summary["cover_count"],
        "total_power": summary["total_power"],
        "any_switch_on": summary["any_switch_on"],
        "cloud_connected": summary["cloud_connected"],
        "has_updates": summary["has_updates"],
        "restart_required": summary["restart_required"],
    }

    if device_config:
        device_dict["configuration"] = device_config

    return device_dict


def _write_json(data: dict[str, Any], output_path: Path, pretty: bool) -> None:
    with open(output_path, "w", encoding="utf-8") as f:
        if pretty:
            json.dump(data, f, indent=2, ensure_ascii=False)
        else:
            json.dump(data, f, ensure_ascii=False)


def _write_yaml(data: dict[str, Any], output_path: Path) -> None:
    try:
        import yaml
    except ImportError as e:
        raise ImportError(
            "PyYAML is required for YAML export. Install with: pip install pyyaml"
        ) from e

    with open(output_path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True)


def _write_csv(device_data: list[dict[str, Any]], output_path: Path) -> None:
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()

        for device_dict in device_data:
            csv_device = device_dict.copy()

            if "summary" in csv_device:
                summary = csv_device.pop("summary")
                csv_device.update(summary)

            writer.writerow({field: csv_device.get(field, "") for field in CSV_FIELDS})
