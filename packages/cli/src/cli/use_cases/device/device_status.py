"""
Device status checking use case for CLI operations.
"""

from typing import Any

from core.domain.value_objects.check_device_status_request import (
    CheckDeviceStatusRequest,
)
from core.domain.value_objects.scan_request import ScanRequest
from rich.console import Console

from cli.dependencies.container import CLIContainer
from cli.presentation.styles import Messages

from ..common.progress_tracking import ProgressTracker
from ..common.result_formatting import ResultFormatter


class DeviceStatusUseCase:
    """
    Use case for checking status of Shelly devices.

    Handles the CLI orchestration for device status checking including:
    - Device discovery
    - Status checking with progress tracking
    - Error handling and result formatting
    """

    def __init__(self, container: CLIContainer, console: Console):
        self._container = container
        self._console = console
        self._progress_tracker = ProgressTracker(console)
        self._result_formatter = ResultFormatter(console)

    async def execute(self, request: ScanRequest, verbose: bool) -> list[Any]:
        """
        Execute device status checking operation.

        Args:
            request: The targets to look for devices at
            verbose: Whether to print each failed status read as it happens

        Returns:
            List of status results
        """
        device_list = await self._container.get_scan_interactor().execute(request)
        device_ips = [d.ip for d in device_list]

        if not device_ips:
            return []

        return await self._check_device_status(device_ips, verbose)

    def display_results(self, results: list[Any], include_beta: bool = False) -> None:
        """Display status results to console."""
        self._result_formatter.format_device_table(results, include_beta=include_beta)

    async def _check_device_status(
        self, device_ips: list[str], verbose: bool
    ) -> list[Any]:
        """Check status for all devices with progress tracking."""
        status_interactor = self._container.get_status_interactor()
        results: list[Any] = []

        async with self._progress_tracker.track_progress(
            "Checking device status...", total=len(device_ips)
        ) as task:
            for device_ip in device_ips:
                try:
                    status_request = CheckDeviceStatusRequest(device_ip=device_ip)
                    status_result = await status_interactor.execute(status_request)
                    results.append(status_result)
                except Exception as e:
                    if verbose:
                        self._console.print(Messages.device_error(device_ip, str(e)))
                    results.append(
                        {"ip": device_ip, "status": "error", "error": str(e)}
                    )

                task.advance()

        return results
