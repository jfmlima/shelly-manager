from unittest.mock import AsyncMock, MagicMock

import pytest
from core.domain.entities.device_status import DeviceStatus
from core.domain.entities.discovered_device import DiscoveredDevice
from core.domain.entities.exceptions import DeviceCommunicationError
from core.domain.enums.enums import Status
from core.domain.value_objects.generation import Generation
from core.gateways.device.legacy_component_mapper import LegacyComponentMapper
from core.gateways.device.legacy_device_gateway import LegacyDeviceGateway
from core.gateways.device_identity import DeviceIdentity
from core.gateways.network.legacy_http_client import LegacyHttpClient


class TestLegacyDeviceGateway:

    @pytest.fixture
    def mock_http_client(self):
        client = AsyncMock(spec=LegacyHttpClient)
        client.fetch_json.return_value = {}
        return client

    @pytest.fixture
    def mock_mapper(self):
        return MagicMock(spec=LegacyComponentMapper)

    @pytest.fixture
    def gateway(self, mock_http_client, mock_mapper):
        return LegacyDeviceGateway(
            http_client=mock_http_client,
            component_mapper=mock_mapper,
            identity=_identity(),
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
        }

    @pytest.fixture
    def sample_status_data(self):
        return {
            "wifi_sta": {"connected": True, "ip": "192.168.1.100"},
            "has_update": False,
            "relays": [{"ison": False}],
        }

    @pytest.fixture
    def sample_settings_data(self):
        return {
            "device": {"name": "Custom Name"},
            "cfg_rev": 10,
        }

    async def test_it_discovers_device_successfully(
        self,
        gateway,
        mock_http_client,
        sample_device_info,
        sample_status_data,
        sample_settings_data,
    ):
        mock_http_client.fetch_json.return_value = sample_device_info
        mock_http_client.fetch_json_optional.side_effect = [
            sample_status_data,
            sample_settings_data,
        ]

        device = await gateway.discover_device("192.168.1.100")

        assert isinstance(device, DiscoveredDevice)
        assert device.ip == "192.168.1.100"
        assert device.device_id == "shelly1-123456"
        assert device.device_name == "Custom Name"
        assert device.status == Status.NO_UPDATE_NEEDED
        assert device.has_update is False
        assert device.available_firmware_version is None
        assert device.available_firmware_channel is None

    async def test_it_identifies_a_gen1_from_shelly(
        self, gateway, mock_http_client, sample_device_info
    ):
        mock_http_client.fetch_json.return_value = sample_device_info

        assert await gateway.identify_generation("192.168.1.100") is Generation.GEN1
        mock_http_client.fetch_json.assert_awaited_once_with(
            "192.168.1.100", "shelly", timeout=None
        )

    async def test_it_identifies_a_gen2_from_shelly(self, gateway, mock_http_client):
        mock_http_client.fetch_json.return_value = {
            "id": "shellyplus1-aabbccddeeff",
            "mac": "AABBCCDDEEFF",
            "gen": 2,
            "auth_en": True,
        }

        assert await gateway.identify_generation("192.168.1.100") is Generation.GEN2

    async def test_it_identifies_nothing_when_shelly_does_not_answer(
        self, gateway, mock_http_client
    ):
        mock_http_client.fetch_json.side_effect = DeviceCommunicationError(
            "192.168.1.100", "Connection refused"
        )

        assert await gateway.identify_generation("192.168.1.100") is None

    async def test_it_handles_discovery_failure(self, gateway, mock_http_client):
        mock_http_client.fetch_json.side_effect = DeviceCommunicationError(
            "192.168.1.100", "Connection error"
        )

        device = await gateway.discover_device("192.168.1.100")

        assert device is None

    async def test_it_detects_update_available(
        self, gateway, mock_http_client, sample_device_info
    ):
        mock_http_client.fetch_json.return_value = sample_device_info
        mock_http_client.fetch_json_optional.side_effect = [
            {"has_update": True},
            {},
        ]

        device = await gateway.discover_device("192.168.1.100")

        assert device.status == Status.UPDATE_AVAILABLE
        assert device.has_update is True
        assert device.available_firmware_version is None
        assert device.available_firmware_channel is None

    async def test_it_captures_the_stable_version_from_the_update_block(
        self, gateway, mock_http_client, sample_device_info
    ):
        mock_http_client.fetch_json.return_value = sample_device_info
        mock_http_client.fetch_json_optional.side_effect = [
            {
                "update": {
                    "has_update": True,
                    "new_version": "20240101-000000/v1.14.1-g1234567",
                    "old_version": "20230913-112003/v1.14.0-gCB16476",
                }
            },
            {},
        ]

        device = await gateway.discover_device("192.168.1.100")

        assert device.status == Status.UPDATE_AVAILABLE
        assert device.has_update is True
        assert device.available_firmware_version == "20240101-000000/v1.14.1-g1234567"
        assert device.available_firmware_channel == "stable"

    async def test_it_captures_a_beta_only_update_from_the_update_block(
        self, gateway, mock_http_client, sample_device_info
    ):
        mock_http_client.fetch_json.return_value = sample_device_info
        mock_http_client.fetch_json_optional.side_effect = [
            {
                "update": {
                    "has_update": False,
                    "beta_version": "20231107-162940/v1.14.1-rc1-g0617c15",
                }
            },
            {},
        ]

        device = await gateway.discover_device("192.168.1.100")

        assert device.status == Status.UPDATE_AVAILABLE
        assert device.has_update is True
        assert (
            device.available_firmware_version == "20231107-162940/v1.14.1-rc1-g0617c15"
        )
        assert device.available_firmware_channel == "beta"

    async def test_it_prefers_stable_over_beta_when_both_are_reported(
        self, gateway, mock_http_client, sample_device_info
    ):
        mock_http_client.fetch_json.return_value = sample_device_info
        mock_http_client.fetch_json_optional.side_effect = [
            {
                "update": {
                    "has_update": True,
                    "new_version": "20240101-000000/v1.14.1-g1234567",
                    "old_version": "20230913-112003/v1.14.0-gCB16476",
                    "beta_version": "20231107-162940/v1.14.1-rc1-g0617c15",
                }
            },
            {},
        ]

        device = await gateway.discover_device("192.168.1.100")

        assert device.status == Status.UPDATE_AVAILABLE
        assert device.available_firmware_version == "20240101-000000/v1.14.1-g1234567"
        assert device.available_firmware_channel == "stable"

    async def test_it_trusts_an_explicit_has_update_false_over_differing_versions(
        self, gateway, mock_http_client, sample_device_info
    ):
        mock_http_client.fetch_json.return_value = sample_device_info
        mock_http_client.fetch_json_optional.side_effect = [
            {
                "update": {
                    "has_update": False,
                    "new_version": "20240101-000000/v1.14.1-g1234567",
                    "old_version": "20230913-112003/v1.14.0-gCB16476",
                }
            },
            {},
        ]

        device = await gateway.discover_device("192.168.1.100")

        assert device.status == Status.NO_UPDATE_NEEDED
        assert device.has_update is False
        assert device.available_firmware_version is None
        assert device.available_firmware_channel is None

    async def test_it_gets_device_status_successfully(
        self,
        gateway,
        mock_http_client,
        mock_mapper,
        sample_device_info,
        sample_status_data,
        sample_settings_data,
    ):
        mock_http_client.fetch_json.side_effect = [
            sample_device_info,
            sample_status_data,
        ]
        mock_http_client.fetch_json_optional.return_value = sample_settings_data

        mock_mapper.map.return_value = [{"key": "switch:0", "type": "switch"}]

        status = await gateway.get_device_status("192.168.1.100")

        assert isinstance(status, DeviceStatus)
        assert status.device_ip == "192.168.1.100"
        assert len(status.components) == 1
        # Legacy HTTP path is Gen1 by definition.
        assert status.gen == 1
        mock_mapper.map.assert_called_once_with(
            sample_device_info, sample_status_data, sample_settings_data
        )

    async def test_it_handles_status_retrieval_failure(self, gateway, mock_http_client):
        mock_http_client.fetch_json.side_effect = DeviceCommunicationError(
            "192.168.1.100", "Network error"
        )

        status = await gateway.get_device_status("192.168.1.100")

        assert status is None

    async def test_it_executes_legacy_action_successfully(
        self, gateway, mock_http_client
    ):
        mock_http_client.get_with_params.return_value = {"ison": True}

        result = await gateway.execute_action(
            "192.168.1.100", "switch:0", "Legacy.TurnOn", {}
        )

        assert result.success is True
        assert result.data == {"ison": True}
        mock_http_client.get_with_params.assert_called_once_with(
            "192.168.1.100", "relay/0", {"turn": "on"}, auth=None
        )

    async def test_it_handles_unsupported_legacy_action(self, gateway):
        result = await gateway.execute_action(
            "192.168.1.100", "switch:0", "Legacy.InvalidAction", {}
        )

        assert result.success is False
        assert result.error == "Unsupported legacy action"

    async def test_it_handles_action_execution_failure(self, gateway, mock_http_client):
        mock_http_client.get_with_params.side_effect = DeviceCommunicationError(
            "192.168.1.100", "Action failed"
        )

        result = await gateway.execute_action(
            "192.168.1.100", "switch:0", "Legacy.TurnOn", {}
        )

        assert result.success is False
        assert "Action failed" in result.error

    @pytest.mark.parametrize(
        "component_key,expected_endpoint",
        [
            ("switch:0", "settings/relay/0"),
            ("switch:2", "settings/relay/2"),
            ("cover:1", "settings/roller/1"),
            # Only i3/Button1 expose this endpoint; the restore path never
            # targets it for other models.
            ("input:0", "settings/input/0"),
            ("sys", "settings"),
            # Gen1 exposes MQTT as mqtt_* params on the device-level /settings.
            ("mqtt", "settings"),
            ("cloud", "settings/cloud"),
            ("wifi", "settings/sta"),
            ("wifi_sta1", "settings/sta1"),
            ("wifi_ap", "settings/ap"),
        ],
    )
    async def test_it_maps_set_config_to_its_settings_endpoint(
        self, gateway, mock_http_client, component_key, expected_endpoint
    ):
        mock_http_client.get_with_params.return_value = {}

        result = await gateway.execute_action(
            "192.168.1.100", component_key, "Legacy.SetConfig", {"name": "Kitchen"}
        )

        assert result.success is True
        mock_http_client.get_with_params.assert_called_once_with(
            "192.168.1.100", expected_endpoint, {"name": "Kitchen"}, auth=None
        )

    async def test_it_serializes_set_config_params_for_gen1(
        self, gateway, mock_http_client
    ):
        mock_http_client.get_with_params.return_value = {}

        await gateway.execute_action(
            "192.168.1.100",
            "switch:0",
            "Legacy.SetConfig",
            {
                "schedule": True,
                "btn_reverse": False,
                "schedule_rules": ["0700-012345-on", "2200-012345-off"],
                "auto_off": 30.5,
                "max_power": 0,
                "name": None,
            },
        )

        params = mock_http_client.get_with_params.call_args.args[2]
        assert params == {
            "schedule": "true",
            "btn_reverse": "false",
            "schedule_rules": "0700-012345-on,2200-012345-off",
            "auto_off": 30.5,
            "max_power": 0,
        }
        # None is dropped, not sent as an empty value that would clear the field.
        assert "name" not in params

    async def test_it_serializes_an_empty_list_as_a_clearing_value(
        self, gateway, mock_http_client
    ):
        mock_http_client.get_with_params.return_value = {}

        await gateway.execute_action(
            "192.168.1.100", "switch:0", "Legacy.SetConfig", {"schedule_rules": []}
        )

        params = mock_http_client.get_with_params.call_args.args[2]
        assert params == {"schedule_rules": ""}

    async def test_it_reboots_a_gen1_device(self, gateway, mock_http_client):
        mock_http_client.get_with_params.return_value = {}

        result = await gateway.execute_action(
            "192.168.1.100", "sys", "Legacy.Reboot", {}
        )

        assert result.success is True
        mock_http_client.get_with_params.assert_called_once_with(
            "192.168.1.100", "reboot", {}, auth=None
        )

    @pytest.mark.parametrize(
        ("parameters", "query"),
        [
            ({}, {"update": "true"}),
            ({"stage": "beta"}, {"beta": "true"}),
            ({"url": "http://manager/fw.zip"}, {"url": "http://manager/fw.zip"}),
        ],
    )
    async def test_it_updates_a_gen1_device(
        self, gateway, mock_http_client, parameters, query
    ):
        mock_http_client.get_with_params.return_value = {"status": "updating"}

        result = await gateway.execute_action(
            "192.168.1.100", "sys", "Legacy.Update", parameters
        )

        assert result.success is True
        mock_http_client.get_with_params.assert_called_once_with(
            "192.168.1.100", "ota", query, auth=None
        )

    async def test_it_factory_resets_a_gen1_device(self, gateway, mock_http_client):
        mock_http_client.get_with_params.return_value = {}

        result = await gateway.execute_action(
            "192.168.1.100", "sys", "Legacy.FactoryReset", {}
        )

        assert result.success is True
        mock_http_client.get_with_params.assert_called_once_with(
            "192.168.1.100", "settings", {"reset": "true"}, auth=None
        )

    @pytest.mark.parametrize("component_key", ["schedule", "switch", "input"])
    async def test_it_refuses_set_config_without_a_settings_endpoint(
        self, gateway, mock_http_client, component_key
    ):
        result = await gateway.execute_action(
            "192.168.1.100", component_key, "Legacy.SetConfig", {"name": "x"}
        )

        assert result.success is False
        assert result.error == "Unsupported legacy action"
        mock_http_client.get_with_params.assert_not_called()

    async def test_it_derives_device_name_priority(
        self, gateway, mock_http_client, sample_device_info
    ):
        # 1. Settings name (highest priority)
        mock_http_client.fetch_json.return_value = sample_device_info
        mock_http_client.fetch_json_optional.side_effect = [
            {},
            {"name": "Settings Name", "device": {"name": "Device Name"}},
        ]
        device = await gateway.discover_device("192.168.1.100")
        assert device.device_name == "Settings Name"

        # 2. Device settings name
        mock_http_client.fetch_json_optional.side_effect = [
            {},
            {"device": {"name": "Device Name"}},
        ]
        device = await gateway.discover_device("192.168.1.100")
        assert device.device_name == "Device Name"

        # 3. Info name
        mock_http_client.fetch_json_optional.side_effect = [{}, {}]
        device = await gateway.discover_device("192.168.1.100")
        assert device.device_name == "Living Room Light"

        # 4. Device ID (fallback)
        sample_device_info["name"] = None
        mock_http_client.fetch_json.return_value = sample_device_info
        mock_http_client.fetch_json_optional.side_effect = [{}, {}]
        device = await gateway.discover_device("192.168.1.100")
        assert device.device_name == "shelly1-123456"


def _identity() -> DeviceIdentity:
    authentication_service = MagicMock()
    authentication_service.resolve_credentials = AsyncMock(return_value=None)
    return DeviceIdentity(authentication_service)
