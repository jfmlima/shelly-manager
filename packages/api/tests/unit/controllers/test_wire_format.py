"""The exact JSON the device, firmware, auth, health and metadata handlers send."""

import json
from datetime import datetime
from typing import Any

import core.settings
import pytest
from api.controllers.auth import auth_router
from api.controllers.devices import devices_router
from api.controllers.firmware import firmware_router
from api.controllers.metadata import metadata_router
from api.controllers.monitoring import health_check
from api.presentation.handlers import EXCEPTION_HANDLERS
from core.domain.entities.device_status import DeviceStatus
from core.domain.entities.discovered_device import DiscoveredDevice
from core.domain.entities.firmware_bundle import FirmwareBundle
from core.domain.enums.enums import Status, UpdateChannel
from core.domain.value_objects.action_result import ActionResult
from core.domain.value_objects.firmware_release import FirmwareRelease
from core.use_cases.bulk_operations import BulkOperationsUseCase
from core.use_cases.check_device_status import CheckDeviceStatusUseCase
from core.use_cases.execute_component_action import ExecuteComponentActionUseCase
from core.use_cases.get_component_actions import GetComponentActionsUseCase
from core.use_cases.get_local_firmware_releases import GetLocalFirmwareReleases
from core.use_cases.manage_firmware import ManageFirmware
from core.use_cases.scan_devices import ScanDevicesUseCase
from core.use_cases.update_device_from_local import UpdateDeviceFromLocal
from litestar.di import Provide
from litestar.testing import create_test_client

SEEN_AT = datetime(2026, 1, 2, 3, 4, 5, 678900)
IP = "192.168.1.100"


class TestScan:
    def test_a_found_device_and_an_unreachable_address(self):
        status, text = _send("GET", "/devices/scan?targets=192.168.1.0/30")

        assert status == 200
        assert text == (
            '[{"ip":"192.168.1.100","status":"update_available",'
            '"device_type":"SNSW-001P16EU","model_name":"Shelly Plus 1PM",'
            '"device_name":"Kitchen","firmware_version":"1.4.4",'
            '"available_firmware_version":"1.7.5",'
            '"available_firmware_channel":"stable","response_time":0.25,'
            '"error_message":null,"last_seen":"2026-01-02T03:04:05.678900"},'
            '{"ip":"192.168.1.101","status":"unreachable","device_type":null,'
            '"model_name":null,"device_name":null,"firmware_version":null,'
            '"available_firmware_version":null,"available_firmware_channel":null,'
            '"response_time":null,"error_message":"ConnectTimeout",'
            '"last_seen":null}]'
        )

    def test_no_targets_is_a_400(self):
        status, body = _send_error("GET", "/devices/scan")

        assert status == 400
        assert list(body) == ["error", "message"]
        assert body["error"] == "Validation Error"
        assert "Either 'targets' must be provided" in body["message"]

    @pytest.mark.parametrize("timeout", [60, 300])
    def test_a_long_timeout_is_accepted(self, timeout):
        status, _ = _send("GET", f"/devices/scan?targets={IP}&timeout={timeout}")

        assert status == 200

    def test_a_timeout_above_the_limit_is_a_400(self):
        status, body = _send_error("GET", f"/devices/scan?targets={IP}&timeout=301")

        assert status == 400
        assert body["error"] == "Validation Error"
        assert "less than or equal to 300" in body["message"]

    def test_targets_over_the_address_limit_are_a_400(self):
        status, body = _send_error("GET", "/devices/scan?targets=10.0.0.0/8")

        assert status == 400
        assert body["error"] == "Validation Error"
        assert (
            "Targets cover 16,777,214 addresses; the limit is 65,536" in body["message"]
        )


class TestComponentActions:
    def test_the_action_list(self):
        status, text = _send("GET", f"/devices/{IP}/components/actions")

        assert status == 200
        assert text == (
            '{"ip":"192.168.1.100","component_actions":'
            '{"sys":["Reboot"],"switch:0":["Toggle","Set"],"input:0":[]}}'
        )

    def test_an_action_that_returns_data(self):
        status, text = _send(
            "POST",
            f"/devices/{IP}/components/switch:0/actions/Toggle",
            {"toggle_after": 5},
        )

        assert status == 200
        assert text == (
            '{"ip":"192.168.1.100","component_key":"switch:0","action":"Toggle",'
            '"success":true,"message":"Toggle done","error":null,'
            '"data":{"was_on":false,"parameters":{"toggle_after":5}},'
            '"action_type":"switch:0.Toggle"}'
        )

    def test_an_action_that_fails(self):
        status, text = _send(
            "POST", f"/devices/{IP}/components/switch:0/actions/Fail", {}
        )

        assert status == 200
        assert text == (
            '{"ip":"192.168.1.100","component_key":"switch:0","action":"Fail",'
            '"success":false,"message":"Fail failed","error":"Device refused",'
            '"data":null,"action_type":"switch:0.Fail"}'
        )


class TestStatus:
    def test_a_device_with_components(self):
        status, text = _send("GET", f"/devices/{IP}/status")

        assert status == 200
        assert text == (
            '{"ip":"192.168.1.100","components":[{"key":"sys","type":"sys",'
            '"id":null,"status":{"mac":"A8032ABE54DC","uptime":3600,'
            '"restart_required":false,'
            '"available_updates":{"stable":{"version":"1.7.5",'
            '"build_id":"b175"}}},"config":{"device":{"name":"Kitchen",'
            '"fw_id":"fw144"}},"available_actions":["Shelly.Reboot"]},'
            '{"key":"switch:0","type":"switch","id":0,"status":{"output":true,'
            '"apower":12.5},"config":{"name":"Lamp"},'
            '"available_actions":["Switch.Toggle"]},{"key":"wifi",'
            '"type":"wifi","id":null,"status":{"sta_ip":"192.168.1.100",'
            '"status":"got ip","ssid":"home","rssi":-61},"config":{},'
            '"available_actions":[]}],"available_methods":["Shelly.Reboot",'
            '"Switch.Toggle"],"summary":{"device_name":"Kitchen",'
            '"device_type":"SNSW-001P16EU","model_name":"Shelly Plus 1PM",'
            '"mac_address":"A8032ABE54DC","firmware_version":"fw144",'
            '"uptime":3600,"cloud_connected":false,"zigbee_connected":false,'
            '"zigbee_network_state":null,"wifi_connected":true,'
            '"wifi_ssid":"home","wifi_ip":"192.168.1.100","wifi_rssi":-61,'
            '"websocket_connected":false,"switch_count":1,"input_count":0,'
            '"cover_count":0,"total_power":12.5,"any_switch_on":true,'
            '"has_updates":true,'
            '"available_updates":{"stable":{"version":"1.7.5",'
            '"build_id":"b175","name":null,"description":null}},'
            '"restart_required":false,'
            '"last_updated":"2026-01-02T03:04:05.678900"},'
            '"firmware":{"current_version":"fw144",'
            '"available_updates":{"stable":{"version":"1.7.5",'
            '"build_id":"b175"}},"restart_required":false},'
            '"last_updated":"2026-01-02T03:04:05.678900","total_components":3}'
        )

    def test_a_device_with_no_components_still_has_every_firmware_field(self):
        status, text = _send("GET", "/devices/192.168.1.102/status")

        assert status == 200
        assert text == (
            '{"ip":"192.168.1.102","components":[],"available_methods":[],'
            '"summary":{"device_name":null,"device_type":null,'
            '"model_name":null,"mac_address":null,"firmware_version":null,'
            '"uptime":0,"cloud_connected":false,"zigbee_connected":false,'
            '"zigbee_network_state":null,"wifi_connected":false,'
            '"wifi_ssid":null,"wifi_ip":null,"wifi_rssi":null,'
            '"websocket_connected":false,"switch_count":0,"input_count":0,'
            '"cover_count":0,"total_power":0,"any_switch_on":false,'
            '"has_updates":false,"available_updates":{},'
            '"restart_required":false,'
            '"last_updated":"2026-01-02T03:04:05.678900"},'
            '"firmware":{"current_version":null,"available_updates":{},'
            '"restart_required":false},'
            '"last_updated":"2026-01-02T03:04:05.678900","total_components":0}'
        )

    def test_no_status_is_a_404(self):
        status, body = _send_error("GET", "/devices/192.168.1.103/status")

        assert status == 404
        assert body == {
            "error": "Device Not Found",
            "message": "Device not found or unreachable: " "192.168.1.103",
            "ip": "192.168.1.103",
        }


class TestUpdate:
    def test_an_empty_body_updates_from_the_internet_on_stable(self):
        status, text = _send("POST", f"/devices/{IP}/update", {})

        assert status == 200
        assert text == (
            '{"ip":"192.168.1.100","success":true,"message":"Update done",'
            '"error":null,"action_type":"shelly.Update","channel":"stable",'
            '"source":"internet"}'
        )

    def test_beta(self):
        status, text = _send("POST", f"/devices/{IP}/update", {"channel": "beta"})

        assert status == 200
        assert text == (
            '{"ip":"192.168.1.100","success":true,"message":"Update done",'
            '"error":null,"action_type":"shelly.Update","channel":"beta",'
            '"source":"internet"}'
        )

    def test_the_local_source(self):
        status, text = _send(
            "POST", f"/devices/{IP}/update", {"source": "local", "channel": "beta"}
        )

        assert status == 200
        assert text == (
            '{"ip":"192.168.1.100","success":true,'
            '"message":"Local beta update","error":null,'
            '"action_type":"local_update","channel":"beta","source":"local"}'
        )

    def test_no_body_is_a_400(self):
        errors = _validation_errors("POST", f"/devices/{IP}/update")

        assert errors == [{"message": "'data'", "key": "data", "source": "body"}]

    def test_an_unknown_source_is_a_400(self):
        errors = _validation_errors("POST", f"/devices/{IP}/update", {"source": "usb"})

        assert errors == [
            {"message": "Input should be 'internet' or 'local'", "key": "source"}
        ]

    def test_an_unknown_channel_is_a_400(self):
        errors = _validation_errors(
            "POST", f"/devices/{IP}/update", {"channel": "nightly"}
        )

        assert errors == [
            {"message": "Input should be 'stable' or 'beta'", "key": "channel"}
        ]


class TestFirmwareReleases:
    def test_one_release_per_channel(self):
        status, text = _send("GET", f"/devices/{IP}/firmware-releases")

        assert status == 200
        assert text == '{"stable":{"version":"1.7.5","build_id":"b175"},"beta":null}'


class TestReboot:
    def test_reboot(self):
        status, text = _send("POST", f"/devices/{IP}/reboot")

        assert status == 200
        assert text == (
            '{"ip":"192.168.1.100","success":true,"message":"Reboot done",'
            '"error":null,"action_type":"shelly.Reboot"}'
        )


class TestBulk:
    def test_an_update_with_no_channel_and_no_source(self):
        status, text = _send(
            "POST", "/devices/bulk", {"device_ips": [IP], "operation": "update"}
        )

        assert status == 200
        assert text == (
            '[{"ip":"192.168.1.100","success":true,"message":"stable update",'
            '"error":null,"action_type":"bulk_update","operation":"update",'
            '"channel":"stable","source":"internet"}]'
        )

    def test_an_update_with_a_channel_and_a_source(self):
        status, text = _send(
            "POST",
            "/devices/bulk",
            {
                "device_ips": [IP, "192.168.1.101"],
                "operation": "update",
                "channel": "beta",
                "source": "local",
            },
        )

        assert status == 200
        assert text == (
            '[{"ip":"192.168.1.100","success":true,'
            '"message":"Local beta update","error":null,'
            '"action_type":"bulk_local_update","operation":"update",'
            '"channel":"beta","source":"local"},{"ip":"192.168.1.101",'
            '"success":true,"message":"Local beta update","error":null,'
            '"action_type":"bulk_local_update","operation":"update",'
            '"channel":"beta","source":"local"}]'
        )

    def test_a_reboot(self):
        status, text = _send(
            "POST", "/devices/bulk", {"device_ips": [IP], "operation": "reboot"}
        )

        assert status == 200
        assert text == (
            '[{"ip":"192.168.1.100","success":true,"message":"Reboot",'
            '"error":null,"action_type":"bulk_reboot","operation":"reboot",'
            '"channel":null,"source":null}]'
        )

    def test_a_factory_reset(self):
        status, text = _send(
            "POST",
            "/devices/bulk",
            {"device_ips": [IP], "operation": "factory_reset"},
        )

        assert status == 200
        assert text == (
            '[{"ip":"192.168.1.100","success":true,"message":"Reset",'
            '"error":null,"action_type":"bulk_factory_reset",'
            '"operation":"factory_reset",'
            '"channel":null,"source":null}]'
        )

    def test_unknown_body_keys_are_not_copied_into_the_rows(self):
        status, text = _send(
            "POST",
            "/devices/bulk",
            {"device_ips": [IP], "operation": "reboot", "note": "x", "success": "no"},
        )

        assert status == 200
        assert text == (
            '[{"ip":"192.168.1.100","success":true,"message":"Reboot",'
            '"error":null,"action_type":"bulk_reboot","operation":"reboot",'
            '"channel":null,"source":null}]'
        )

    def test_no_body_is_a_400(self):
        errors = _validation_errors("POST", "/devices/bulk")

        assert errors == [{"message": "'data'", "key": "data", "source": "body"}]

    def test_missing_device_ips_is_a_400(self):
        errors = _validation_errors("POST", "/devices/bulk", {"operation": "update"})

        assert errors == [{"message": "Field required", "key": "device_ips"}]

    def test_empty_device_ips_is_a_400(self):
        errors = _validation_errors(
            "POST", "/devices/bulk", {"device_ips": [], "operation": "update"}
        )

        assert errors == [
            {
                "message": "List should have at least 1 item after validation, not 0",
                "key": "device_ips",
            }
        ]

    def test_a_missing_operation_is_a_400(self):
        errors = _validation_errors("POST", "/devices/bulk", {"device_ips": [IP]})

        assert errors == [{"message": "Field required", "key": "operation"}]

    def test_an_unknown_operation_is_a_400(self):
        errors = _validation_errors(
            "POST", "/devices/bulk", {"device_ips": [IP], "operation": "erase"}
        )

        assert errors == [
            {
                "message": "Input should be 'update', 'reboot' or 'factory_reset'",
                "key": "operation",
            }
        ]

    def test_an_unknown_source_is_a_400(self):
        errors = _validation_errors(
            "POST",
            "/devices/bulk",
            {"device_ips": [IP], "operation": "update", "source": "usb"},
        )

        assert errors == [
            {"message": "Input should be 'internet' or 'local'", "key": "source"}
        ]

    def test_an_unknown_channel_is_a_400_for_every_operation(self):
        for operation in ("update", "reboot"):
            errors = _validation_errors(
                "POST",
                "/devices/bulk",
                {"device_ips": [IP], "operation": operation, "channel": "nightly"},
            )

            assert errors == [
                {"message": "Input should be 'stable' or 'beta'", "key": "channel"}
            ]


class TestFirmwareStore:
    def test_the_bundle_list(self):
        status, text = _send("GET", "/firmware/")

        assert status == 200
        assert text == (
            '[{"id":7,"app_name":"Plus2PM","version":"1.7.5","build_id":"b175",'
            '"file_name":"Plus2PM-1.7.5.zip","size_bytes":2048,'
            '"sha256":"abababababababababababababababababababababababababababababababab",'
            '"downloaded_at":1753833600},{"id":3,"app_name":"Plus1PM",'
            '"version":"1.4.4","build_id":"b144","file_name":"a.zip",'
            '"size_bytes":0,"sha256":null,"downloaded_at":null}]'
        )


class TestAuth:
    def test_config(self, monkeypatch):
        monkeypatch.setattr(core.settings.settings, "auth_token", None)

        assert _send("GET", "/auth/config") == (200, '{"enabled":false}')

    def test_verify(self, monkeypatch):
        monkeypatch.setattr(core.settings.settings, "auth_token", None)

        assert _send("GET", "/auth/verify") == (200, '{"valid":true}')


class TestHealth:
    def test_health(self):
        status, text = _send("GET", "/health")
        body = json.loads(text)

        assert status == 200
        assert list(body) == ["status", "timestamp", "version", "service"]
        assert datetime.fromisoformat(body.pop("timestamp")).tzinfo is None
        assert body == {
            "status": "healthy",
            "version": "dev",
            "service": "shelly-manager-api",
        }


class TestMetadata:
    def test_component_types(self):
        status, text = _send("GET", "/metadata/component-types")
        body = json.loads(text)

        assert status == 200
        assert list(body) == ["exportable", "configurable", "network"]
        assert all(isinstance(name, str) for names in body.values() for name in names)


def _send(method: str, path: str, body: Any = None) -> tuple[int, str]:
    with create_test_client(
        route_handlers=[
            devices_router,
            firmware_router,
            auth_router,
            metadata_router,
            health_check,
        ],
        dependencies={
            name: Provide(fake, sync_to_thread=False) for name, fake in _FAKES.items()
        },
        exception_handlers=EXCEPTION_HANDLERS,
    ) as client:
        response = client.request(method, path, json=body)
        return response.status_code, response.text


def _send_error(method: str, path: str, body: Any = None) -> tuple[int, dict[str, Any]]:
    status, text = _send(method, path, body)
    parsed = json.loads(text)
    datetime.fromisoformat(parsed.pop("timestamp"))
    return status, parsed


def _validation_errors(method: str, path: str, body: Any = None) -> Any:
    status, parsed = _send_error(method, path, body)

    assert status == 400
    assert list(parsed) == ["error", "message", "errors"]
    assert parsed["error"] == "Bad Request"
    assert parsed["message"] == f"Validation failed for {method} {path}"
    return parsed["errors"]


def _result(ip: str, action_type: str, message: str) -> ActionResult:
    return ActionResult(
        device_ip=ip, success=True, action_type=action_type, message=message
    )


class _Scan(ScanDevicesUseCase):
    def __init__(self) -> None:
        pass

    async def execute(self, request):
        return [
            DiscoveredDevice(
                ip=IP,
                status=Status.UPDATE_AVAILABLE,
                device_type="SNSW-001P16EU",
                device_name="Kitchen",
                firmware_version="1.4.4",
                available_firmware_version="1.7.5",
                available_firmware_channel=UpdateChannel.STABLE,
                response_time=0.25,
                last_seen=SEEN_AT,
            ),
            DiscoveredDevice(
                ip="192.168.1.101",
                status=Status.UNREACHABLE,
                error_message="ConnectTimeout",
            ),
        ]


class _ComponentActions(GetComponentActionsUseCase):
    def __init__(self) -> None:
        pass

    async def execute(self, request):
        return {"sys": ["Reboot"], "switch:0": ["Toggle", "Set"], "input:0": []}


class _ExecuteAction(ExecuteComponentActionUseCase):
    def __init__(self) -> None:
        pass

    async def execute(self, request):
        action_type = f"{request.component_key}.{request.action}"
        if request.action == "Fail":
            return ActionResult(
                device_ip=request.device_ip,
                success=False,
                action_type=action_type,
                message="Fail failed",
                error="Device refused",
            )
        return ActionResult(
            device_ip=request.device_ip,
            success=True,
            action_type=action_type,
            message=f"{request.action} done",
            data={"was_on": False, "parameters": request.parameters},
        )


class _Status(CheckDeviceStatusUseCase):
    def __init__(self) -> None:
        pass

    async def execute(self, request):
        if request.device_ip == "192.168.1.103":
            return None
        if request.device_ip == "192.168.1.102":
            return DeviceStatus(device_ip=request.device_ip, last_updated=SEEN_AT)
        status = DeviceStatus.from_raw_response(
            request.device_ip,
            {
                "components": [
                    {
                        "key": "sys",
                        "status": {
                            "mac": "A8032ABE54DC",
                            "uptime": 3600,
                            "restart_required": False,
                            "available_updates": {
                                "stable": {"version": "1.7.5", "build_id": "b175"}
                            },
                        },
                        "config": {"device": {"name": "Kitchen", "fw_id": "fw144"}},
                    },
                    {
                        "key": "switch:0",
                        "status": {"output": True, "apower": 12.5},
                        "config": {"name": "Lamp"},
                    },
                    {
                        "key": "wifi",
                        "status": {
                            "sta_ip": "192.168.1.100",
                            "status": "got ip",
                            "ssid": "home",
                            "rssi": -61,
                        },
                        "config": {},
                    },
                ],
                "cfg_rev": 7,
                "total": 3,
            },
            available_methods=["Shelly.Reboot", "Switch.Toggle"],
            device_info_data={
                "name": "Kitchen",
                "model": "SNSW-001P16EU",
                "fw_id": "fw144",
                "mac": "A8032ABE54DC",
                "app": "Plus1PM",
                "gen": 2,
            },
        )
        return status.model_copy(update={"last_updated": SEEN_AT})


class _UpdateFromLocal(UpdateDeviceFromLocal):
    def __init__(self) -> None:
        pass

    async def execute(self, request, channel="stable"):
        return _result(request.device_ip, "local_update", f"Local {channel} update")


class _FirmwareReleases(GetLocalFirmwareReleases):
    def __init__(self) -> None:
        pass

    async def execute(self, request):
        return {
            "stable": FirmwareRelease(
                app_name="Plus1PM",
                version="1.7.5",
                build_id="b175",
                download_url="http://example.invalid/fw.zip",
            ),
            "beta": None,
        }


class _Bulk(BulkOperationsUseCase):
    def __init__(self) -> None:
        pass

    async def execute_bulk_update(self, device_ips, channel="stable"):
        UpdateChannel(channel)
        return [_result(ip, "bulk_update", f"{channel} update") for ip in device_ips]

    async def execute_bulk_local_update(self, device_ips, channel="stable"):
        UpdateChannel(channel)
        return [
            _result(ip, "bulk_local_update", f"Local {channel} update")
            for ip in device_ips
        ]

    async def execute_bulk_reboot(self, device_ips):
        return [_result(ip, "bulk_reboot", "Reboot") for ip in device_ips]

    async def execute_bulk_factory_reset(self, device_ips):
        return [_result(ip, "bulk_factory_reset", "Reset") for ip in device_ips]


class _Firmware(ManageFirmware):
    def __init__(self) -> None:
        pass

    async def list_bundles(self):
        return [
            FirmwareBundle(
                id=7,
                app_name="Plus2PM",
                version="1.7.5",
                build_id="b175",
                file_name="Plus2PM-1.7.5.zip",
                size_bytes=2048,
                sha256="ab" * 32,
                downloaded_at=1753833600,
            ),
            FirmwareBundle(
                id=3,
                app_name="Plus1PM",
                version="1.4.4",
                build_id="b144",
                file_name="a.zip",
            ),
        ]


_FAKES: dict[str, type] = {
    "scan_interactor": _Scan,
    "component_actions_interactor": _ComponentActions,
    "execute_component_action_interactor": _ExecuteAction,
    "status_interactor": _Status,
    "update_device_from_local_interactor": _UpdateFromLocal,
    "local_firmware_releases_interactor": _FirmwareReleases,
    "bulk_operations_use_case": _Bulk,
    "manage_firmware_use_case": _Firmware,
}
