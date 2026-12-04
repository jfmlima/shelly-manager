import asyncio
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from core.domain.entities.exceptions import (
    DeviceAuthenticationError,
    DeviceCommunicationError,
    DeviceUnreachableError,
)
from core.gateways.device_identity import DeviceIdentity
from core.gateways.network.async_shelly_rpc_client import AsyncShellyRPCClient


class TestAsyncShellyRPCClient:

    @pytest.fixture
    def mock_session(self):
        return AsyncMock(spec=httpx.AsyncClient)

    @pytest.fixture
    def client(self, mock_session):
        return AsyncShellyRPCClient(_identity(), session=mock_session, timeout=3)

    @pytest.fixture
    def client_with_default_session(self):
        return AsyncShellyRPCClient(_identity())

    async def test_it_creates_client_with_custom_session(self, mock_session):
        client = AsyncShellyRPCClient(_identity(), session=mock_session, timeout=2)

        assert client._session is mock_session
        assert client.timeout == 2

    async def test_it_creates_client_with_default_session(self):
        client = AsyncShellyRPCClient(_identity(), timeout=3)

        assert isinstance(client._session, httpx.AsyncClient)
        assert client.timeout == 3

    async def test_it_makes_successful_rpc_request(self, client, mock_session):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"result": "success", "id": 1}
        mock_session.post.return_value = mock_response

        result, response_time = await client.make_rpc_request(
            "192.168.1.100", "Shelly.GetDeviceInfo"
        )

        assert result == {"result": "success", "id": 1}
        assert isinstance(response_time, float)
        assert response_time >= 0
        mock_session.post.assert_called_once()

    async def test_it_makes_rpc_request_with_auth(self, client, mock_session):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"result": "success"}
        mock_session.post.return_value = mock_response

        auth = ("admin", "password123")

        await client.make_rpc_request(
            "192.168.1.100", "Shelly.GetDeviceInfo", auth=auth
        )

        call_args = mock_session.post.call_args
        assert isinstance(call_args[1].get("auth"), httpx.DigestAuth)

    async def test_it_makes_rpc_request_with_custom_timeout(self, client, mock_session):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"result": "success"}
        mock_session.post.return_value = mock_response

        await client.make_rpc_request(
            "192.168.1.100", "Shelly.GetDeviceInfo", timeout=5
        )

        call_args = mock_session.post.call_args
        expected_url = "http://192.168.1.100/rpc"
        assert call_args[0][0] == expected_url

    async def test_it_handles_http_error_responses(self, client, mock_session):
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.text = "Not Found"
        mock_session.post.return_value = mock_response

        with pytest.raises(DeviceCommunicationError, match="HTTP 404: Not Found"):
            await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")

    async def test_it_handles_network_errors(self, client, mock_session):
        mock_session.post.side_effect = httpx.ConnectError("Connection failed")

        with pytest.raises(DeviceCommunicationError, match="Connection failed"):
            await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")

    async def test_it_handles_timeout_errors(self, client, mock_session):
        mock_session.post.side_effect = httpx.TimeoutException("Request timeout")

        with pytest.raises(DeviceCommunicationError, match="Request timeout"):
            await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")

    async def test_it_uses_correct_url_format(self, client, mock_session):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}
        mock_session.post.return_value = mock_response

        await client.make_rpc_request("10.0.0.1", "Test.Method")

        call_args = mock_session.post.call_args
        expected_url = "http://10.0.0.1/rpc"
        assert call_args[0][0] == expected_url

    async def test_it_uses_correct_headers(self, client, mock_session):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}
        mock_session.post.return_value = mock_response

        await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")

        call_args = mock_session.post.call_args
        expected_headers = {"Content-Type": "application/json"}
        assert call_args[1]["headers"] == expected_headers

    async def test_it_measures_response_time_accurately(self, client, mock_session):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}

        async def slow_post(*args, **kwargs):
            await asyncio.sleep(0.1)
            return mock_response

        mock_session.post.side_effect = slow_post

        result, response_time = await client.make_rpc_request(
            "192.168.1.100", "Shelly.GetDeviceInfo"
        )

        assert response_time >= 0.1

    async def test_it_measures_response_time_on_error(self, client, mock_session):
        async def slow_error(*args, **kwargs):
            await asyncio.sleep(0.1)
            raise httpx.ConnectError("Slow error")

        mock_session.post.side_effect = slow_error

        with pytest.raises(DeviceCommunicationError, match="Slow error"):
            await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")

    async def test_it_closes_session_successfully(self, client, mock_session):
        await client.close()

        mock_session.aclose.assert_called_once()

    async def test_it_handles_various_http_status_codes(self, client, mock_session):
        # 401 is handled specially as DeviceAuthenticationError
        status_codes = [400, 403, 500, 503]

        for status_code in status_codes:
            mock_response = MagicMock()
            mock_response.status_code = status_code
            mock_response.text = f"Error {status_code}"
            mock_session.post.return_value = mock_response

            with pytest.raises(DeviceCommunicationError, match=f"HTTP {status_code}"):
                await client.make_rpc_request("192.168.1.100", "Test.Method")

    async def test_it_cannot_authenticate_to_a_device_that_hides_its_mac(
        self, client, mock_session
    ):
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        mock_session.post.return_value = mock_response

        with pytest.raises(
            DeviceAuthenticationError, match="Could not resolve device MAC address"
        ):
            await client.make_rpc_request("192.168.1.100", "Test.Method")

    async def test_it_handles_read_timeout(self, client, mock_session):
        mock_session.post.side_effect = httpx.ReadTimeout("Read timeout")

        with pytest.raises(DeviceCommunicationError, match="Read timeout"):
            await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")

    async def test_it_handles_request_error(self, client, mock_session):
        mock_session.post.side_effect = httpx.RequestError("Request error")

        with pytest.raises(DeviceCommunicationError, match="Request error"):
            await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")

    async def test_it_handles_pool_timeout(self, client, mock_session):
        mock_session.post.side_effect = httpx.PoolTimeout("Pool timeout")

        # Pool exhaustion is a local condition, not an unreachable host: it must
        # NOT be classified as DeviceUnreachableError (which would skip fallback).
        with pytest.raises(DeviceCommunicationError, match="Pool timeout") as exc_info:
            await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")
        assert not isinstance(exc_info.value, DeviceUnreachableError)

    async def test_it_flags_connect_errors_as_unreachable(self, client, mock_session):
        mock_session.post.side_effect = httpx.ConnectTimeout("Connect timeout")

        with pytest.raises(DeviceUnreachableError):
            await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")

    async def test_it_names_the_exception_when_it_has_no_text(
        self, client, mock_session
    ):
        mock_session.post.side_effect = httpx.ConnectTimeout("")

        with pytest.raises(DeviceUnreachableError) as exc_info:
            await client.make_rpc_request("192.168.1.100", "Shelly.GetDeviceInfo")

        assert str(exc_info.value).endswith("ConnectTimeout")

    async def test_it_creates_timeout_correctly(self, client, mock_session):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}
        mock_session.post.return_value = mock_response

        await client.make_rpc_request("192.168.1.100", "Test.Method", timeout=10)

        call_args = mock_session.post.call_args
        timeout_arg = call_args[1]["timeout"]
        # Per-request read timeout is honored; connect is capped for fast dead-IP reject.
        assert isinstance(timeout_arg, httpx.Timeout)
        assert timeout_arg.read == 10
        assert timeout_arg.connect == 2.0

    async def test_it_uses_default_timeout_when_none_provided(
        self, client, mock_session
    ):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}
        mock_session.post.return_value = mock_response

        await client.make_rpc_request("192.168.1.100", "Test.Method")

        call_args = mock_session.post.call_args
        timeout_arg = call_args[1]["timeout"]
        assert isinstance(timeout_arg, httpx.Timeout)
        assert timeout_arg.read == 3.0
        assert timeout_arg.connect == 2.0


class TestDeviceReplacedAtTheSameIp:
    """DHCP can hand a device's address to another device with other credentials."""

    async def test_it_uses_the_new_devices_credentials_after_one_failed_call(self):
        device = {"mac": "AABBCC0000A1", "password": "pass-a"}
        passwords = {"AABBCC0000A1": "pass-a", "AABBCC0000B1": "pass-b"}

        async def post(url, json, headers=None, auth=None, timeout=None):
            response = MagicMock()
            if json["method"] == "Shelly.GetDeviceInfo":
                response.status_code = 200
                response.json.return_value = {"result": {"mac": device["mac"]}}
            elif (
                isinstance(auth, httpx.DigestAuth)
                and auth._password == device["password"].encode()
            ):
                response.status_code = 200
                response.json.return_value = {"result": {"ok": True}}
            else:
                response.status_code = 401
                response.text = "Unauthorized"
            return response

        async def resolve_credentials(mac):
            return MagicMock(username="admin", password=passwords[mac])

        session = AsyncMock(spec=httpx.AsyncClient)
        session.post.side_effect = post
        authentication_service = MagicMock()
        authentication_service.resolve_credentials = AsyncMock(
            side_effect=resolve_credentials
        )
        client = AsyncShellyRPCClient(
            DeviceIdentity(authentication_service), session=session
        )

        first, _ = await client.make_rpc_request("192.168.1.100", "Switch.Toggle")
        assert first == {"result": {"ok": True}}

        device.update(mac="AABBCC0000B1", password="pass-b")
        with pytest.raises(DeviceAuthenticationError):
            await client.make_rpc_request("192.168.1.100", "Switch.Toggle")
        after_swap, _ = await client.make_rpc_request("192.168.1.100", "Switch.Toggle")

        assert after_swap == {"result": {"ok": True}}


def _identity() -> DeviceIdentity:
    authentication_service = MagicMock()
    authentication_service.resolve_credentials = AsyncMock(return_value=None)
    return DeviceIdentity(authentication_service)
