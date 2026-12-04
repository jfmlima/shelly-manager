"""Which requests a device receives, and with whose credentials.

These build the real container, so the gateways, clients, credential store and
their wiring are the production ones. Only the network is fake: each test puts
fake devices at addresses and reads back the requests they received, because
every one of those is traffic to a real device.
"""

import base64
import hashlib
import json
from collections.abc import AsyncIterator

import httpx
import pytest
from core.dependencies import container_base
from core.dependencies.container_base import BaseContainer
from core.domain.entities.exceptions import DeviceAuthenticationError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

IP = "192.168.1.60"
STATUS_READS = [
    "Shelly.GetComponents",
    "Shelly.GetDeviceInfo",
    "Shelly.GetStatus",
    "Shelly.ListMethods",
]


class TestUnprotectedGen2:

    async def test_it_reads_a_status_with_no_extra_request(self, network, container):
        device = network.put(IP, Gen2("AABBCC000001"))

        status = await container.get_device_gateway().get_device_status(IP)

        assert status is not None
        assert sorted(device.requests) == [f"{m} none 200" for m in STATUS_READS]


class TestProtectedGen2:

    async def test_it_answers_the_challenge_once_then_signs_each_request(
        self, network, container
    ):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000A2", "pass-a")
        client = container.get_rpc_client()

        first, _ = await client.make_rpc_request(IP, "Switch.Toggle")
        first_requests = device.take_requests()
        second, _ = await client.make_rpc_request(IP, "Switch.Toggle")

        assert first["result"] == {"was_on": False}
        assert second["result"] == {"was_on": False}
        assert first_requests == [
            "Switch.Toggle none 401",
            "Shelly.GetDeviceInfo none 200",
            "Switch.Toggle none 401",
            "Switch.Toggle digest 200",
        ]
        assert device.requests == ["Switch.Toggle digest 200"]

    async def test_it_reports_a_wrong_stored_credential_and_asks_who_is_there_again(
        self, network, container
    ):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000A2", "wrong")
        client = container.get_rpc_client()

        with pytest.raises(DeviceAuthenticationError) as first:
            await client.make_rpc_request(IP, "Switch.Toggle")
        with pytest.raises(DeviceAuthenticationError) as second:
            await client.make_rpc_request(IP, "Switch.Toggle")
        device.take_requests()
        with pytest.raises(DeviceAuthenticationError):
            await client.make_rpc_request(IP, "Switch.Toggle")

        assert "Invalid credentials for device" in str(first.value)
        assert "Authentication failed with stored credentials" in str(second.value)
        assert "Shelly.GetDeviceInfo none 200" in device.requests

    async def test_it_has_no_credential_to_send(self, network, container):
        network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))

        with pytest.raises(DeviceAuthenticationError) as raised:
            await container.get_rpc_client().make_rpc_request(IP, "Switch.Toggle")

        assert "No credentials stored for this device" in str(raised.value)

    async def test_it_shows_a_protected_device_in_a_scan(self, network, container):
        network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))

        device = await container.get_device_gateway().discover_device(IP)

        assert device is not None
        assert device.auth_required is True
        assert device.device_id == "shellyplus1-aabbcc0000a2"


class TestProtectedGen1:

    async def test_it_reads_a_status_with_basic_credentials(self, network, container):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()

        first = await gateway.get_device_status(IP)
        first_requests = device.take_requests()
        second = await gateway.get_device_status(IP)

        assert first is not None
        assert second is not None
        assert first_requests[-3:] == [
            "GET /shelly none 200",
            "GET /status basic 200",
            "GET /settings basic 200",
        ]
        assert device.requests[-3:] == first_requests[-3:]
        assert not [r for r in first_requests + device.requests if " digest " in r]

    async def test_it_runs_an_action_with_basic_credentials(self, network, container):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")

        result = await container.get_device_gateway().execute_component_action(
            IP, "switch:0", "Legacy.Toggle"
        )

        assert result.success is True
        assert device.requests == ["GET /shelly none 200", "GET /relay/0 basic 200"]

    async def test_it_shows_a_protected_device_in_a_scan(self, network, container):
        network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")

        device = await container.get_device_gateway().discover_device(IP)

        assert device is not None
        assert device.auth_required is True
        assert device.device_type == "SHSW-1"


class TestCredentialChanges:

    @pytest.mark.parametrize("mac", ["AABBCC0000A2"])
    async def test_it_sends_a_gen2_the_changed_credential_on_the_next_call(
        self, network, container, mac
    ):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, mac, "pass-a")
        client = container.get_rpc_client()
        await client.make_rpc_request(IP, "Switch.Toggle")

        device.password = "pass-new"
        await _store(container, mac, "pass-new")
        reply, _ = await client.make_rpc_request(IP, "Switch.Toggle")

        assert reply["result"] == {"was_on": False}

    @pytest.mark.parametrize("mac", ["AABBCC0000B1"])
    async def test_it_sends_a_gen1_the_changed_credential_on_the_next_call(
        self, network, container, mac
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, mac, "pass-b")
        gateway = container.get_device_gateway()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        device.password = "pass-new"
        await _store(container, mac, "pass-new")
        result = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert result.success is True

    async def test_it_stops_sending_a_deleted_credential(self, network, container):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        device.take_requests()

        await container.get_credentials_use_case().delete_credential("AABBCC0000B1")
        result = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert result.success is False
        assert device.requests == ["GET /relay/0 none 401"]


class Fake:
    """A device that answers requests and remembers each one."""

    def __init__(self, mac: str, password: str | None = None) -> None:
        self.mac = mac
        self.password = password
        self.requests: list[str] = []

    def take_requests(self) -> list[str]:
        taken, self.requests = self.requests, []
        return taken

    def handle(self, request: httpx.Request) -> httpx.Response:
        name, sent, response = self.answer(request)
        self.requests.append(f"{name} {sent} {response.status_code}")
        return response

    def answer(self, request: httpx.Request) -> tuple[str, str, httpx.Response]:
        raise NotImplementedError


class Gen2(Fake):

    def answer(self, request: httpx.Request) -> tuple[str, str, httpx.Response]:
        device_id = f"shellyplus1-{self.mac.lower()}"
        sent = _sent(request)
        if request.url.path == "/shelly":
            return "GET /shelly", sent, httpx.Response(200, json={"gen": 2})
        frame = json.loads(request.content)
        method = frame["method"]
        results = {
            "Shelly.GetDeviceInfo": {
                "id": device_id,
                "mac": self.mac,
                "model": "SNSW-001X16EU",
                "gen": 2,
                "app": "Plus1",
                "auth_en": self.password is not None,
            },
            "Shelly.GetComponents": {
                "components": [{"key": "switch:0", "status": {}, "config": {"id": 0}}]
            },
            "Shelly.GetStatus": {"switch:0": {"id": 0}},
            "Shelly.ListMethods": {"methods": ["Switch.Toggle"]},
            "Shelly.CheckForUpdate": {},
            "Switch.Toggle": {"was_on": False},
        }
        open_to_all = method == "Shelly.GetDeviceInfo" or self.password is None
        if not open_to_all and not self._signed(request, device_id):
            challenge = (
                f'Digest qop="auth", realm="{device_id}", nonce="1700000000", '
                "algorithm=SHA-256"
            )
            return (
                method,
                sent,
                httpx.Response(401, headers={"WWW-Authenticate": challenge}),
            )
        return (
            method,
            sent,
            httpx.Response(200, json={"id": frame["id"], "result": results[method]}),
        )

    def _signed(self, request: httpx.Request, realm: str) -> bool:
        header = request.headers.get("Authorization", "")
        if not header.startswith("Digest "):
            return False
        fields = {}
        for part in header[7:].split(","):
            key, _, value = part.strip().partition("=")
            fields[key] = value.strip('"')

        def sha(text: str) -> str:
            return hashlib.sha256(text.encode()).hexdigest()

        ha1 = sha(f"{fields.get('username')}:{realm}:{self.password}")
        ha2 = sha("POST:/rpc")
        expected = sha(
            f"{ha1}:{fields.get('nonce')}:{fields.get('nc')}:"
            f"{fields.get('cnonce')}:{fields.get('qop')}:{ha2}"
        )
        return fields.get("response") == expected


class Gen1(Fake):

    def answer(self, request: httpx.Request) -> tuple[str, str, httpx.Response]:
        sent = _sent(request)
        path = request.url.path
        if request.method == "POST":
            name = json.loads(request.content)["method"]
            code = 401 if self.password is not None else 404
            return name, sent, httpx.Response(code)
        name = f"GET {path}"
        if path == "/shelly":
            body = {
                "type": "SHSW-1",
                "mac": self.mac,
                "auth": self.password is not None,
                "fw": "20230913-112003/v1.14.0-gcb84623",
            }
            return name, sent, httpx.Response(200, json=body)
        if self.password is not None:
            expected = base64.b64encode(f"admin:{self.password}".encode()).decode()
            if request.headers.get("Authorization") != f"Basic {expected}":
                return name, sent, httpx.Response(401)
        bodies: dict[str, dict[str, object]] = {
            "/status": {"relays": [{"ison": False}]},
            "/settings": {"name": "porch", "relays": [{"name": "r0"}]},
            "/relay/0": {"ison": True},
        }
        if path not in bodies:
            return name, sent, httpx.Response(404)
        return name, sent, httpx.Response(200, json=bodies[path])


class Network:

    def __init__(self) -> None:
        self._devices: dict[str, Fake] = {}

    def put(self, ip: str, device: Fake) -> Fake:
        self._devices[ip] = device
        return device

    def handle(self, request: httpx.Request) -> httpx.Response:
        device = self._devices.get(request.url.host)
        if device is None:
            raise httpx.ConnectError("no route", request=request)
        return device.handle(request)


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch) -> Network:
    fake = Network()
    real_client = httpx.AsyncClient

    def client(**options: object) -> httpx.AsyncClient:
        return real_client(transport=httpx.MockTransport(fake.handle))

    monkeypatch.setattr(httpx, "AsyncClient", client)
    return fake


@pytest.fixture
async def container(
    network: Network, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[BaseContainer]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    monkeypatch.setattr(container_base, "engine", engine)
    monkeypatch.setattr(
        container_base,
        "async_session_factory",
        async_sessionmaker(engine, expire_on_commit=False),
    )
    yield BaseContainer()
    await engine.dispose()


async def _store(container: BaseContainer, mac: str, password: str) -> None:
    await container.get_credentials_use_case().set_credential(mac, "admin", password)


def _sent(request: httpx.Request) -> str:
    scheme = request.headers.get("Authorization", "none").split(" ")[0]
    return scheme.lower()
