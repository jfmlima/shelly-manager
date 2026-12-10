"""
Bulk operations CLI use case.
"""

from typing import Any

from core.domain.value_objects.action_result import ActionResult
from core.domain.value_objects.scan_request import ScanRequest
from rich.console import Console

from cli.dependencies.container import CLIContainer


class BulkOperationsUseCase:
    """CLI use case for bulk operations on devices."""

    def __init__(self, container: CLIContainer, console: Console):
        self._container = container
        self._console = console
        self._bulk_operations_interactor = container.get_bulk_operations_interactor()

    async def execute_bulk_config_export(
        self, request: ScanRequest, component_types: list[str]
    ) -> dict[str, Any]:
        device_ips = await self._resolve_device_ips(request)

        if not device_ips:
            raise ValueError("No devices found or specified")

        return await self._bulk_operations_interactor.export_bulk_config(
            device_ips, component_types
        )

    async def execute_bulk_config_apply(
        self, request: ScanRequest, component_type: str, config_data: dict[str, Any]
    ) -> list[ActionResult]:
        device_ips = await self._resolve_device_ips(request)

        if not device_ips:
            raise ValueError("No devices found or specified")

        return await self._bulk_operations_interactor.apply_bulk_config(
            device_ips, component_type, config_data
        )

    async def _resolve_device_ips(self, request: ScanRequest) -> list[str]:
        device_list = await self._container.get_scan_interactor().execute(request)
        return [d.ip for d in device_list]
