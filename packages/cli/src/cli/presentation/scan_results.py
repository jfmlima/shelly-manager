"""Console output of a device scan."""

from typing import Any

from core.domain.enums.enums import Status
from rich.console import Console
from rich.markup import escape

from cli.presentation.device_tables import ResultFormatter
from cli.presentation.styles import Messages


def display_scan_results(
    console: Console,
    results: list[Any],
    include_beta: bool = False,
    show_unreachable: bool = False,
) -> None:
    """Print the devices found, then a count or the addresses that failed.

    ``show_unreachable`` lists every address that did not answer, not only
    the ones that failed.
    """
    devices, failures = split_failures(results)

    ResultFormatter(console).format_device_table(devices, include_beta=include_beta)

    if failures:
        _display_failures(console, devices, failures, show_unreachable)
    elif devices:
        console.print(f"\n{Messages.success(f'Found {len(devices)} devices')}")
    else:
        console.print(f"\n{Messages.warning('No devices found')}")


def split_failures(results: list[Any]) -> tuple[list[Any], list[Any]]:
    devices = []
    failures = []
    for result in results:
        status = getattr(result, "status", None)
        if status in (Status.UNREACHABLE, Status.ERROR):
            failures.append(result)
        else:
            devices.append(result)
    return devices, failures


def _display_failures(
    console: Console, devices: list[Any], failures: list[Any], show_unreachable: bool
) -> None:
    unanswered = [d for d in failures if d.status == Status.UNREACHABLE]
    errored = [d for d in failures if d.status != Status.UNREACHABLE]
    scanned = len(devices) + len(failures)
    console.print(
        "\n"
        + Messages.warning(
            f"Scanned {scanned} addresses: {len(devices)} devices, "
            f"{len(unanswered)} did not answer, {len(errored)} failed"
        )
    )
    for device in errored:
        console.print(
            f"  {device.ip}  failed: {escape(device.error_message or 'unknown')}"
        )
    if show_unreachable:
        for device in unanswered:
            reason = escape(device.error_message or "no answer")
            console.print(f"  {device.ip}  did not answer: {reason}")
    elif unanswered:
        console.print(
            Messages.muted(
                f"  Run again with --show-unreachable to list the "
                f"{len(unanswered)} addresses that did not answer."
            )
        )
