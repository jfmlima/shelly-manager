"""
Device gateway interface.
"""

from abc import ABC, abstractmethod
from typing import Any

from ...domain.entities.device_status import DeviceStatus
from ...domain.entities.discovered_device import DiscoveredDevice
from ...domain.value_objects.action_result import ActionResult


class DeviceGateway(ABC):
    timeout: float = 10.0

    @abstractmethod
    async def discover_device(
        self, ip: str, timeout: float | None = None
    ) -> DiscoveredDevice | None:
        pass

    @abstractmethod
    async def get_device_status(self, ip: str) -> DeviceStatus | None:
        """Get device components and status information."""
        pass

    async def get_legacy_settings(self, ip: str) -> dict[str, Any] | None:
        """Raw Gen1 ``/settings`` payload; ``None`` unless the gateway speaks the
        legacy HTTP path."""
        return None

    async def hold_identity(self, ip: str) -> None:
        """Ask the device at ``ip`` who it is once for the requests that follow,
        until ``release_identity``. Only the legacy HTTP path asks each time."""
        return None

    async def release_identity(self, ip: str) -> None:
        return None

    @abstractmethod
    async def execute_component_action(
        self,
        ip: str,
        component_key: str,
        action: str,
        parameters: dict[str, Any] | None = None,
    ) -> ActionResult:
        """Execute validated action on any component type."""
        pass

    @abstractmethod
    async def get_component_keys(self, ip: str, component_type: str) -> list[str]:
        """Get component keys matching a type (e.g. 'cover' -> ['cover:0'])."""
        pass
