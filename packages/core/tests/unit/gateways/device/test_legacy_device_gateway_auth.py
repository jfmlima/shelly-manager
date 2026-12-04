from unittest.mock import AsyncMock, MagicMock

import pytest
from core.domain.credentials import Credential
from core.domain.entities.discovered_device import DiscoveredDevice
from core.domain.entities.exceptions import (
    ConfigurationError,
    DeviceAuthenticationError,
)
from core.gateways.device.legacy_component_mapper import LegacyComponentMapper
from core.gateways.device.legacy_device_gateway import LegacyDeviceGateway
from core.gateways.device_identity import DeviceIdentity
from core.gateways.network.legacy_http_client import LegacyHttpClient
from core.services.authentication_service import AuthenticationService


class TestLegacyDeviceGatewayAuth:

    @pytest.fixture
    def mock_http_client(self):
        return AsyncMock(spec=LegacyHttpClient)

    @pytest.fixture
    def mock_mapper(self):
        return MagicMock(spec=LegacyComponentMapper)

    @pytest.fixture
    def mock_auth_service(self):
        return AsyncMock(spec=AuthenticationService)

    @pytest.fixture
    def gateway(self, mock_http_client, mock_mapper, mock_auth_service):
        return LegacyDeviceGateway(
            http_client=mock_http_client,
            component_mapper=mock_mapper,
            identity=DeviceIdentity(mock_auth_service),
        )

    @pytest.fixture
    def sample_device_info(self):
        return {
            "id": "shelly1-123456",
            "model": "SHSW-1",
            "mac": "AABBCCDDEEFF",
            "fw": "20230913-112003/v1.14.0-gCB16476",
            "type": "SHSW-1",
            "name": "Living Room Light",
            "auth": False,
        }

    @pytest.fixture
    def sample_device_info_auth(self, sample_device_info):
        return {**sample_device_info, "auth": True}

    @pytest.fixture
    def sample_credential(self):
        return Credential(mac="AABBCCDDEEFF", username="admin", password="secret")

    # --- discover_device with auth ---

    async def test_it_detects_auth_and_discovers_with_credentials(
        self,
        gateway,
        mock_http_client,
        mock_auth_service,
        sample_device_info_auth,
        sample_credential,
    ):
        mock_http_client.fetch_json.return_value = sample_device_info_auth
        mock_http_client.fetch_json_optional.side_effect = [
            {"has_update": False},
            {"name": "My Device"},
        ]
        mock_auth_service.resolve_credentials.return_value = sample_credential

        device = await gateway.discover_device("192.168.1.100")

        assert isinstance(device, DiscoveredDevice)
        assert device.auth_required is True
        # status and settings should be called with auth
        for call in mock_http_client.fetch_json_optional.call_args_list:
            assert call[1].get("auth") == ("admin", "secret")

    async def test_it_discovers_without_auth_when_it_is_not_required(
        self,
        gateway,
        mock_http_client,
        sample_device_info,
    ):
        mock_http_client.fetch_json.return_value = sample_device_info
        mock_http_client.fetch_json_optional.side_effect = [
            {"has_update": False},
            {},
        ]

        device = await gateway.discover_device("192.168.1.100")

        assert device.auth_required is False
        # status and settings called without auth
        for call in mock_http_client.fetch_json_optional.call_args_list:
            assert call[1].get("auth") is None

    # --- get_device_status with auth ---

    async def test_it_reads_status_with_proactive_auth(
        self,
        gateway,
        mock_http_client,
        mock_mapper,
        mock_auth_service,
        sample_credential,
    ):
        device_info = {"mac": "AABBCCDDEEFF", "type": "SHSW-1", "auth": True}

        mock_http_client.fetch_json.side_effect = [
            device_info,
            {"relays": []},
        ]
        mock_http_client.fetch_json_optional.return_value = {}
        mock_auth_service.resolve_credentials.return_value = sample_credential
        mock_mapper.map.return_value = []

        status = await gateway.get_device_status("192.168.1.100")

        assert status is not None
        # Second fetch_json call (status) should include auth
        status_call = mock_http_client.fetch_json.call_args_list[1]
        assert status_call[1].get("auth") == ("admin", "secret")

    async def test_it_raises_on_auth_failure_while_reading_status(
        self,
        gateway,
        mock_http_client,
        mock_auth_service,
    ):
        device_info = {"mac": "AABBCCDDEEFF", "type": "SHSW-1", "auth": True}

        mock_http_client.fetch_json.side_effect = [
            device_info,
            DeviceAuthenticationError("192.168.1.100"),
        ]
        mock_auth_service.resolve_credentials.return_value = None

        with pytest.raises(DeviceAuthenticationError):
            await gateway.get_device_status("192.168.1.100")

    # --- execute_action with auth ---

    async def test_it_sends_auth_with_an_action(
        self,
        gateway,
        mock_http_client,
        mock_auth_service,
        sample_credential,
    ):
        mock_http_client.fetch_json.return_value = {
            "mac": "AABBCCDDEEFF",
            "auth": True,
        }
        mock_auth_service.resolve_credentials.return_value = sample_credential
        mock_http_client.get_with_params.return_value = {"ison": True}

        result = await gateway.execute_action(
            "192.168.1.100", "switch:0", "Legacy.TurnOn", {}
        )

        assert result.success is True
        call_kwargs = mock_http_client.get_with_params.call_args[1]
        assert call_kwargs.get("auth") == ("admin", "secret")

    async def test_it_surfaces_a_configuration_error_instead_of_unreachable(
        self,
        gateway,
        mock_http_client,
        mock_auth_service,
        sample_device_info_auth,
    ):
        mock_http_client.fetch_json.return_value = sample_device_info_auth
        mock_auth_service.resolve_credentials.side_effect = ConfigurationError(
            "encryption", "SHELLY_SECRET_KEY is not set."
        )

        with pytest.raises(ConfigurationError):
            await gateway.discover_device("192.168.1.100")
