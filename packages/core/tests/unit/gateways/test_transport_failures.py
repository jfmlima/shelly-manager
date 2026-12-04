"""How the gateways answer when a device's transport fails.

These build the real gateways and HTTP clients and fake only the network, so a
failure takes the same path from ``httpx`` to the caller as it does on a LAN.
"""

import json
from collections.abc import Callable
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from core.domain.entities.exceptions import (
    DeviceCommunicationError,
    DeviceUnreachableError,
)
from core.domain.enums.enums import Status
from core.gateways.device.legacy_component_mapper import LegacyComponentMapper
from core.gateways.device.legacy_device_gateway import LegacyDeviceGateway
from core.gateways.device.shelly_device_gateway import ShellyDeviceGateway
from core.gateways.device_identity import DeviceIdentity
from core.gateways.network.async_shelly_rpc_client import AsyncShellyRPCClient
from core.gateways.network.legacy_http_client import LegacyHttpClient
from core.use_cases.bulk_operations import BulkOperationsUseCase

IP = "192.168.1.50"
Handler = Callable[[httpx.Request], httpx.Response]


class TestDiscovery:

    async def test_it_keeps_a_device_whose_update_check_times_out(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if _rpc_method(request) == "Shelly.CheckForUpdate":
                raise httpx.ReadTimeout("timed out", request=request)
            return _gen2(request)

        device = await _gateway(handler).discover_device(IP)

        assert device is not None
        assert device.status == Status.DETECTED
        assert device.device_id == "shellyplus1-aabbcc000001"

    async def test_it_finds_a_protected_gen1_without_a_stored_credential(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/shelly":
                return _gen1_shelly(auth=True)
            return httpx.Response(401)

        device = await _gateway(handler).discover_device(IP)

        assert device is not None
        assert device.device_type == "SHSW-1"
        assert device.auth_required is True

    async def test_it_reports_a_host_that_answers_text_as_unreachable(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text="<html>router login</html>")

        device = await _gateway(handler).discover_device(IP)

        assert device is not None
        assert device.status == Status.UNREACHABLE

    async def test_it_reports_a_host_that_answers_a_json_list_as_unreachable(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=["not", "a", "device"])

        device = await _gateway(handler).discover_device(IP)

        assert device is not None
        assert device.status == Status.UNREACHABLE

    async def test_it_does_not_read_a_device_info_error_as_device_data(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/rpc":
                frame_id = json.loads(request.content)["id"]
                return httpx.Response(
                    200,
                    json={"id": frame_id, "error": {"code": -103, "message": "no"}},
                )
            return httpx.Response(404)

        device = await _gateway(handler).discover_device(IP)

        assert device is not None
        assert device.status == Status.UNREACHABLE


class TestStatus:

    async def test_it_has_no_status_for_an_address_that_is_not_a_url(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={})

        assert await _gateway(handler).get_device_status("999.1.1.1") is None

    async def test_it_has_no_status_for_a_gen1_whose_status_read_times_out(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/shelly":
                return _gen1_shelly(auth=False)
            if request.url.path == "/status":
                raise httpx.ReadTimeout("timed out", request=request)
            return httpx.Response(404)

        assert await _gateway(handler).get_device_status(IP) is None


class TestActions:

    async def test_it_reports_a_failed_action_when_the_device_times_out(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if _rpc_method(request) == "Switch.Toggle":
                raise httpx.ReadTimeout("timed out", request=request)
            return _gen2(request)

        result = await _gateway(handler).execute_component_action(
            IP, "switch:0", "Toggle"
        )

        assert result.success is False
        assert result.error == f"Communication error with device {IP}: timed out"

    async def test_it_reports_a_failed_legacy_action_when_the_device_times_out(
        self,
    ):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        result = await _gateway(handler).execute_component_action(
            IP, "switch:0", "Legacy.Toggle"
        )

        assert result.success is False

    async def test_it_keeps_a_legacy_action_reply_that_is_not_json(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/shelly":
                return httpx.Response(200, json={"type": "SHSW-1", "auth": False})
            return httpx.Response(200, text="OK")

        result = await _gateway(handler).execute_component_action(
            IP, "switch:0", "Legacy.Toggle"
        )

        assert result.success is True
        assert result.data == {"response": "OK"}


class TestLegacyHttpClient:

    @pytest.mark.parametrize(
        ("failure", "expected"),
        [
            (httpx.ConnectError("refused"), DeviceUnreachableError),
            (httpx.ConnectTimeout("no answer"), DeviceUnreachableError),
            (httpx.ReadTimeout("slow"), DeviceCommunicationError),
            (httpx.PoolTimeout("pool full"), DeviceCommunicationError),
        ],
    )
    async def test_it_raises_the_device_error_for_a_transport_failure(
        self, failure: httpx.RequestError, expected: type[Exception]
    ):
        def handler(request: httpx.Request) -> httpx.Response:
            raise failure

        client = LegacyHttpClient(session=_session(handler))

        with pytest.raises(expected) as raised:
            await client.fetch_json(IP, "status")
        with pytest.raises(expected):
            await client.get_with_params(IP, "relay/0", {"turn": "on"})
        assert type(raised.value) is expected

    @pytest.mark.parametrize(
        "response",
        [
            httpx.Response(500, text="boom"),
            httpx.Response(200, text="<html></html>"),
            httpx.Response(200, json=["not", "an", "object"]),
        ],
    )
    async def test_it_raises_a_communication_error_for_an_unreadable_reply(
        self, response: httpx.Response
    ):
        client = LegacyHttpClient(session=_session(lambda request: response))

        with pytest.raises(DeviceCommunicationError):
            await client.fetch_json(IP, "status")

    async def test_it_raises_a_communication_error_for_a_failed_action(self):
        client = LegacyHttpClient(
            session=_session(lambda request: httpx.Response(500, text="boom"))
        )

        with pytest.raises(DeviceCommunicationError):
            await client.get_with_params(IP, "relay/0", {"turn": "on"})


class TestRpcClient:

    @pytest.mark.parametrize(
        "response",
        [
            httpx.Response(200, text="<html></html>"),
            httpx.Response(200, json=["not", "an", "object"]),
        ],
    )
    async def test_it_raises_a_communication_error_for_an_unreadable_reply(
        self, response: httpx.Response
    ):
        client = AsyncShellyRPCClient(
            _identity(), session=_session(lambda request: response)
        )

        with pytest.raises(DeviceCommunicationError):
            await client.make_rpc_request(IP, "Shelly.GetStatus")

    async def test_it_raises_a_device_error_when_the_digest_retry_fails(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if _rpc_method(request) == "Shelly.GetDeviceInfo":
                return _gen2(request)
            if "Authorization" in request.headers:
                raise httpx.ReadTimeout("slow", request=request)
            return httpx.Response(
                401,
                headers={
                    "WWW-Authenticate": (
                        'Digest qop="auth", realm="shellyplus1-aabbcc000001", '
                        'nonce="1", algorithm=SHA-256'
                    )
                },
            )

        authentication_service = MagicMock()
        authentication_service.resolve_credentials = AsyncMock(
            return_value=MagicMock(username="admin", password="secret")
        )
        client = AsyncShellyRPCClient(
            DeviceIdentity(authentication_service), session=_session(handler)
        )

        with pytest.raises(DeviceCommunicationError):
            await client.make_rpc_request(IP, "Shelly.GetStatus")


class TestBulkConfig:

    @pytest.mark.parametrize(
        "components",
        [None, "switch:0", [None], [{"key": 0}]],
    )
    async def test_it_keeps_every_result_when_one_device_lists_its_components_badly(
        self, components: object
    ):
        written: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            frame = json.loads(request.content)
            method = frame["method"]
            result: dict[str, object]
            if method == "Shelly.GetComponents":
                listed = (
                    components
                    if request.url.host == "10.0.0.1"
                    else [{"key": "switch:0"}]
                )
                result = {"components": listed}
            elif method == "Shelly.ListMethods":
                result = {"methods": ["Switch.SetConfig"]}
            else:
                written.append(request.url.host)
                result = {"restart_required": False}
            return httpx.Response(200, json={"id": frame["id"], "result": result})

        identity = _identity()
        rpc_client = AsyncShellyRPCClient(identity, session=_session(handler))
        bulk = BulkOperationsUseCase(
            ShellyDeviceGateway(rpc_client=rpc_client, identity=identity), MagicMock()
        )

        results = await bulk.apply_bulk_config(
            ["10.0.0.1", "10.0.0.2"], "switch", {"name": "porch"}
        )

        assert [(r.device_ip, r.success) for r in results] == [
            ("10.0.0.1", False),
            ("10.0.0.2", True),
        ]
        assert written == ["10.0.0.2"]


class TestBulkExport:

    async def test_it_leaves_out_a_device_whose_status_it_cannot_read(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path != "/rpc":
                return httpx.Response(404)
            frame = json.loads(request.content)
            unreadable = request.url.host == "10.0.0.1"
            results: dict[str, dict[str, object]] = {
                "Shelly.GetDeviceInfo": {
                    "id": "shellyplus1-aabbcc000001",
                    "mac": "AABBCC000001",
                    "gen": 2,
                    "auth_en": False,
                },
                "Shelly.GetComponents": {
                    "components": (
                        None
                        if unreadable
                        else [{"key": "switch:0", "status": {}, "config": {"id": 0}}]
                    )
                },
                "Shelly.GetStatus": {"switch:0": {"id": 0}},
                "Shelly.ListMethods": {"methods": ["Switch.GetConfig"]},
            }
            return httpx.Response(
                200,
                json={"id": frame["id"], "result": results.get(frame["method"], {})},
            )

        bulk = BulkOperationsUseCase(_gateway(handler), MagicMock())

        export = await bulk.export_bulk_config(["10.0.0.1", "10.0.0.2"], ["switch"])

        assert list(export["devices"]) == ["10.0.0.2"]


class TestProgrammingErrors:

    async def test_it_does_not_hide_a_fault_as_an_empty_component_list(self):
        rpc_client = MagicMock()
        rpc_client.make_rpc_request = AsyncMock(side_effect=KeyError("bug"))
        gateway = ShellyDeviceGateway(rpc_client=rpc_client, identity=_identity())

        with pytest.raises(KeyError):
            await gateway.get_component_keys(IP, "switch")


def _gateway(handler: Handler) -> ShellyDeviceGateway:
    identity = _identity()
    rpc_client = AsyncShellyRPCClient(identity, session=_session(handler))
    legacy = LegacyDeviceGateway(
        http_client=LegacyHttpClient(session=_session(handler)),
        component_mapper=LegacyComponentMapper(),
        identity=identity,
    )
    return ShellyDeviceGateway(
        rpc_client=rpc_client, legacy_gateway=legacy, identity=identity
    )


def _identity() -> DeviceIdentity:
    authentication_service = MagicMock()
    authentication_service.resolve_credentials = AsyncMock(return_value=None)
    return DeviceIdentity(authentication_service)


def _session(handler: Handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _rpc_method(request: httpx.Request) -> str | None:
    if request.url.path != "/rpc":
        return None
    method: str = json.loads(request.content)["method"]
    return method


def _gen2(request: httpx.Request) -> httpx.Response:
    results = {
        "Shelly.GetDeviceInfo": {
            "id": "shellyplus1-aabbcc000001",
            "mac": "AABBCC000001",
            "model": "SNSW-001X16EU",
            "gen": 2,
            "fw_id": "20230913-114010/v1.14.0-gcb84623",
            "app": "Plus1",
            "auth_en": False,
        },
        "Shelly.CheckForUpdate": {},
        "Shelly.ListMethods": {"methods": ["Switch.Toggle"]},
        "Switch.Toggle": {"was_on": False},
    }
    method = _rpc_method(request)
    if method not in results:
        return httpx.Response(404)
    return httpx.Response(200, json={"id": 1, "result": results[method]})


def _gen1_shelly(auth: bool) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "type": "SHSW-1",
            "mac": "AABBCC0000G1",
            "auth": auth,
            "fw": "20230913-112003/v1.14.0-gcb84623",
        },
    )
