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
from core.gateways import device_identity
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

IP = "192.168.1.60"
NO_RESULT = "a frame with no result member"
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
        device.take_requests()
        with pytest.raises(DeviceAuthenticationError):
            await client.make_rpc_request(IP, "Switch.Toggle")

        assert "Invalid credentials for device" in str(first.value)
        assert "Shelly.GetDeviceInfo none 200" in device.requests

    async def test_it_reports_a_signed_request_that_is_refused_later(
        self, network, container
    ):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000A2", "pass-a")
        client = container.get_rpc_client()
        await client.make_rpc_request(IP, "Switch.Toggle")

        device.password = "changed-on-the-device"
        with pytest.raises(DeviceAuthenticationError) as raised:
            await client.make_rpc_request(IP, "Switch.Toggle")

        assert "Authentication failed with stored credentials" in str(raised.value)

    @pytest.mark.parametrize(
        "device_info",
        [
            {"mac": 5, "id": 7},
            {"id": ["shellyplus1", "aabbcc0000a2"]},
            ["AABBCC0000A2"],
            "AABBCC0000A2",
        ],
    )
    async def test_it_cannot_sign_for_a_device_that_reports_no_usable_mac(
        self, network, container, device_info
    ):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        device.device_info = device_info
        await _store(container, "AABBCC0000A2", "pass-a")

        with pytest.raises(DeviceAuthenticationError) as raised:
            await container.get_rpc_client().make_rpc_request(IP, "Switch.Toggle")

        assert "Could not resolve device MAC address" in str(raised.value)

    async def test_it_does_not_take_the_request_id_for_a_mac(self, network, container):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        device.device_info = NO_RESULT

        with pytest.raises(DeviceAuthenticationError) as raised:
            await container.get_rpc_client().make_rpc_request(IP, "Switch.Toggle")

        assert "Could not resolve device MAC address" in str(raised.value)

    async def test_it_keeps_what_it_knows_when_supplied_credentials_are_refused(
        self, network, container
    ):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000A2", "pass-a")
        client = container.get_rpc_client()
        await client.make_rpc_request(IP, "Switch.Toggle")
        device.take_requests()

        with pytest.raises(DeviceAuthenticationError) as raised:
            await client.make_rpc_request(IP, "Switch.Toggle", auth=("admin", "typo"))
        device.take_requests()
        await client.make_rpc_request(IP, "Switch.Toggle")

        assert "supplied credentials" in str(raised.value)
        assert device.requests == ["Switch.Toggle digest 200"]

    async def test_it_signs_with_supplied_credentials(self, network, container):
        network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))

        reply, _ = await container.get_rpc_client().make_rpc_request(
            IP, "Switch.Toggle", auth=("admin", "pass-a")
        )

        assert reply["result"] == {"was_on": False}

    async def test_it_reads_the_mac_from_the_device_id_when_none_is_reported(
        self, network, container
    ):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        device.device_info = {"id": "shellyplus1-aabbcc0000a2"}
        await _store(container, "AABBCC0000A2", "pass-a")

        reply, _ = await container.get_rpc_client().make_rpc_request(
            IP, "Switch.Toggle"
        )

        assert reply["result"] == {"was_on": False}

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

    async def test_it_shows_a_challenged_device_as_protected_when_the_reply_does_not_say(
        self, network, container
    ):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000A2", "pass-a")
        await container.get_rpc_client().make_rpc_request(IP, "Switch.Toggle")

        device.device_info = {"id": "shellyplus1-aabbcc0000a2", "mac": "AABBCC0000A2"}
        found = await container.get_device_gateway().discover_device(IP)

        assert found is not None
        assert found.auth_required is True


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
        assert len(device.requests) == len(first_requests)
        assert not [r for r in first_requests + device.requests if " digest " in r]

    async def test_it_reads_a_status_without_logging_an_error(
        self, network, container, caplog
    ):
        network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")

        with caplog.at_level("ERROR"):
            status = await container.get_device_gateway().get_device_status(IP)

        assert status is not None
        assert not caplog.records

    async def test_it_runs_an_action_with_basic_credentials(self, network, container):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")

        gateway = container.get_device_gateway()

        result = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        first_requests = device.take_requests()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert result.success is True
        assert first_requests == ["GET /shelly none 200", "GET /relay/0 basic 200"]
        assert device.requests == first_requests

    async def test_it_sends_no_credential_to_a_device_that_reports_no_usable_mac(
        self, network, container
    ):
        network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        newcomer = network.put(IP, Gen1("kitchen", password="pass-b"))
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert newcomer.requests == ["GET /shelly none 200", "GET /relay/0 none 401"]

    async def test_it_fails_an_action_when_the_device_does_not_say_who_it_is(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        device.shelly_down = True

        result = await container.get_device_gateway().execute_component_action(
            IP, "switch:0", "Legacy.Toggle"
        )

        assert result.success is False
        assert "Authentication" not in (result.error or "")
        assert device.requests == ["GET /shelly none 503"]

    async def test_it_reads_again_a_credential_the_device_refused(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        device.password = "pass-new"
        await _store_behind_the_cache(container, "AABBCC0000B1", "pass-new")
        refused = await gateway.execute_component_action(
            IP, "switch:0", "Legacy.Toggle"
        )
        after = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert refused.success is False
        assert after.success is True

    async def test_it_asks_who_is_there_once_for_a_run_of_writes(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()

        await gateway.hold_identity(IP)
        for _ in range(3):
            await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.release_identity(IP)
        during = device.take_requests()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert during == ["GET /shelly none 200"] + ["GET /relay/0 basic 200"] * 3
        assert device.requests == ["GET /shelly none 200", "GET /relay/0 basic 200"]

    async def test_it_asks_again_inside_a_run_after_a_request_fails(
        self, network, container
    ):
        network.put(IP, Gen1("AABBCC0000B1"))
        await _store(container, "AABBCC0000C1", "pass-c")
        gateway = container.get_device_gateway()

        await gateway.hold_identity(IP)
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        network.put(IP, Gen1("AABBCC0000C1", password="pass-c"))
        refused = await gateway.execute_component_action(
            IP, "switch:0", "Legacy.Toggle"
        )
        after = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.release_identity(IP)

        assert refused.success is False
        assert after.success is True

    async def test_it_sends_a_credential_changed_inside_a_run_of_writes(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()

        await gateway.hold_identity(IP)
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        device.password = "pass-new"
        await _store(container, "AABBCC0000B1", "pass-new")
        result = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.release_identity(IP)

        assert result.success is True

    async def test_it_asks_again_inside_a_run_after_a_settings_read_fails(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        gateway = container.get_device_gateway()

        await gateway.hold_identity(IP)
        refused = await gateway.get_legacy_settings(IP)
        device.take_requests()
        await gateway.get_legacy_settings(IP)
        await gateway.release_identity(IP)

        assert refused is None
        assert device.requests[0] == "GET /shelly none 200"

    @pytest.mark.parametrize("read", ["get_device_status", "discover_device"])
    async def test_it_takes_the_answer_of_a_read_inside_a_run_of_writes(
        self, network, container, read
    ):
        network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()

        await gateway.hold_identity(IP)
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        newcomer = network.put(IP, Gen1("AABBCC0000D1"))
        await getattr(gateway, read)(IP)
        newcomer.take_requests()
        result = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.release_identity(IP)

        assert result.success is True
        assert newcomer.requests == ["GET /relay/0 none 200"]

    @pytest.mark.parametrize("read", ["get_device_status", "discover_device"])
    async def test_it_drops_the_answer_when_a_gen2_answers_inside_a_run_of_writes(
        self, network, container, read
    ):
        network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()

        await gateway.hold_identity(IP)
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        newcomer = network.put(IP, Gen2("AABBCC0000C2"))
        await getattr(gateway, read)(IP)
        newcomer.take_requests()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.release_identity(IP)

        assert newcomer.requests == ["GET /shelly none 200", "GET /relay/0 none 404"]

    async def test_it_asks_again_inside_a_run_after_a_status_read_fails(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()

        await gateway.hold_identity(IP)
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        device.shelly_down = True
        with pytest.raises(DeviceAuthenticationError):
            await gateway.get_device_status(IP)
        newcomer = network.put(IP, Gen1("AABBCC0000D1"))
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.release_identity(IP)

        assert newcomer.requests == ["GET /shelly none 200", "GET /relay/0 none 200"]

    async def test_it_keeps_the_answer_until_the_last_run_on_an_address_ends(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()

        await gateway.hold_identity(IP)
        await gateway.hold_identity(IP)
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.release_identity(IP)
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.release_identity(IP)
        during = device.take_requests()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert during == ["GET /shelly none 200"] + ["GET /relay/0 basic 200"] * 2
        assert device.requests == ["GET /shelly none 200", "GET /relay/0 basic 200"]

    async def test_it_holds_an_address_after_a_release_with_no_run(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()

        await gateway.release_identity(IP)
        await gateway.hold_identity(IP)
        for _ in range(2):
            await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.release_identity(IP)

        assert (
            device.requests == ["GET /shelly none 200"] + ["GET /relay/0 basic 200"] * 2
        )

    async def test_it_shows_a_protected_device_in_a_scan(self, network, container):
        network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")

        device = await container.get_device_gateway().discover_device(IP)

        assert device is not None
        assert device.auth_required is True
        assert device.device_type == "SHSW-1"


class TestCredentialChanges:

    @pytest.mark.parametrize("mac", ["AABBCC0000A2", "*"])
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

    @pytest.mark.parametrize("mac", ["AABBCC0000B1", "*"])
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

    async def test_it_keeps_the_other_devices_credentials_when_one_refuses_the_global(
        self, network, container
    ):
        other = network.put(IP, Gen2("AABBCC0000A2", password="pass-all"))
        network.put("192.168.1.61", Gen1("AABBCC0000B1", password="its-own"))
        await _store(container, "*", "pass-all")
        client = container.get_rpc_client()
        await client.make_rpc_request(IP, "Switch.Toggle")
        other.take_requests()

        await container.get_device_gateway().execute_component_action(
            "192.168.1.61", "switch:0", "Legacy.Toggle"
        )
        await client.make_rpc_request(IP, "Switch.Toggle")

        assert other.requests == ["Switch.Toggle digest 200"]

    async def test_it_reads_again_a_credential_a_gen1_refused_in_a_scan(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()
        await gateway.discover_device(IP)

        device.password = "pass-new"
        await _store_behind_the_cache(container, "AABBCC0000B1", "pass-new")
        await gateway.discover_device(IP)
        device.take_requests()
        await gateway.discover_device(IP)

        assert "GET /status basic 200" in device.requests

    async def test_it_uses_the_password_provisioning_stored(self, network, container):
        network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000A2", "pass-a")
        client = container.get_rpc_client()
        await client.make_rpc_request(IP, "Switch.Toggle")

        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-new"))
        provisioning = container.get_provision_device_interactor()
        await provisioning._store_credentials("AABBCC0000A2", "admin", "pass-new", IP)
        reply, _ = await client.make_rpc_request(IP, "Switch.Toggle")

        assert reply["result"] == {"was_on": False}
        assert "Switch.Toggle digest 200" in device.requests

    async def test_it_stops_sending_a_deleted_credential(self, network, container):
        device = network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        device.take_requests()

        await container.get_credentials_use_case().delete_credential("AABBCC0000B1")
        result = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        device.take_requests()
        again = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert result.success is False
        assert again.success is False
        assert device.requests == ["GET /shelly none 200", "GET /relay/0 none 401"]


class TestDeviceReplacedAtTheSameIp:

    async def test_it_sends_a_new_gen1_its_own_credential(self, network, container):
        network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        await _store(container, "AABBCC0000C1", "pass-c")
        gateway = container.get_device_gateway()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        network.put(IP, Gen1("AABBCC0000C1", password="pass-c"))
        result = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert result.success is True

    async def test_it_sends_a_protected_gen1_its_credential_after_an_open_one(
        self, network, container
    ):
        network.put(IP, Gen1("AABBCC0000B1"))
        await _store(container, "AABBCC0000C1", "pass-c")
        gateway = container.get_device_gateway()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        network.put(IP, Gen1("AABBCC0000C1", password="pass-c"))
        result = await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert result.success is True

    async def test_it_reads_the_settings_of_a_new_gen1_with_its_own_credential(
        self, network, container
    ):
        network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        await _store(container, "AABBCC0000C1", "pass-c")
        gateway = container.get_device_gateway()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        network.put(IP, Gen1("AABBCC0000C1", password="pass-c"))
        settings = await gateway.get_legacy_settings(IP)

        assert settings == {"name": "porch", "relays": [{"name": "r0"}]}

    async def test_it_stops_sending_a_credential_to_an_open_gen1_that_took_the_ip(
        self, network, container
    ):
        network.put(IP, Gen1("AABBCC0000B1", password="pass-b"))
        await _store(container, "AABBCC0000B1", "pass-b")
        gateway = container.get_device_gateway()
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        newcomer = network.put(IP, Gen1("AABBCC0000C1"))
        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")

        assert newcomer.requests == ["GET /shelly none 200", "GET /relay/0 none 200"]

    async def test_it_does_not_send_the_global_credential_to_an_open_gen1(
        self, network, container
    ):
        device = network.put(IP, Gen1("AABBCC0000B1"))
        await _store(container, "*", "pass-all")
        gateway = container.get_device_gateway()

        await gateway.execute_component_action(IP, "switch:0", "Legacy.Toggle")
        await gateway.get_legacy_settings(IP)

        assert not [r for r in device.requests if " basic " in r]

    async def test_it_signs_for_a_new_gen2_after_one_that_had_no_credential(
        self, network, container
    ):
        network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000C2", "pass-c")
        gateway = container.get_device_gateway()
        with pytest.raises(DeviceAuthenticationError):
            await gateway.get_device_status(IP)

        network.put(IP, Gen2("AABBCC0000C2", password="pass-c"))
        with pytest.raises(DeviceAuthenticationError):
            await gateway.get_device_status(IP)
        status = await gateway.get_device_status(IP)

        assert status is not None

    async def test_it_signs_for_a_protected_gen2_that_took_the_ip_of_an_open_one(
        self, network, container
    ):
        network.put(IP, Gen2("AABBCC0000A2"))
        await _store(container, "AABBCC0000C2", "pass-c")
        await container.get_device_gateway().get_device_status(IP)

        network.put(IP, Gen2("AABBCC0000C2", password="pass-c"))
        reply, _ = await container.get_rpc_client().make_rpc_request(
            IP, "Switch.Toggle"
        )

        assert reply["result"] == {"was_on": False}

    async def test_it_asks_who_is_there_after_an_hour_without_a_status_read(
        self, network, container, monkeypatch
    ):
        now = 1_000_000.0
        monkeypatch.setattr(device_identity, "time", lambda: now)
        network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000A2", "pass-a")
        await _store(container, "AABBCC0000C2", "pass-c")
        client = container.get_rpc_client()
        await client.make_rpc_request(IP, "Switch.Toggle")

        now += 3601
        network.put(IP, Gen2("AABBCC0000C2", password="pass-c"))
        reply, _ = await client.make_rpc_request(IP, "Switch.Toggle")

        assert reply["result"] == {"was_on": False}

    async def test_it_stops_signing_for_an_open_gen2_that_took_the_ip(
        self, network, container
    ):
        network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000A2", "pass-a")
        gateway = container.get_device_gateway()
        await gateway.get_device_status(IP)

        newcomer = network.put(IP, Gen2("AABBCC0000C2"))
        await gateway.get_device_status(IP)
        newcomer.take_requests()
        await container.get_rpc_client().make_rpc_request(IP, "Switch.Toggle")

        assert newcomer.requests == ["Switch.Toggle none 200"]

    @pytest.mark.parametrize(
        "device_info",
        [
            {"auth_en": True},
            {"auth_en": True, "mac": 5},
            {"auth_en": True, "id": "kitchen-plug"},
        ],
    )
    async def test_it_stops_signing_for_a_gen2_that_took_the_ip_and_reports_no_mac(
        self, network, container, device_info
    ):
        network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        await _store(container, "AABBCC0000A2", "pass-a")
        gateway = container.get_device_gateway()
        await gateway.get_device_status(IP)

        newcomer = network.put(IP, Gen2("AABBCC0000C2", password="pass-c"))
        newcomer.device_info = device_info
        await gateway.discover_device(IP)
        with pytest.raises(DeviceAuthenticationError) as raised:
            await container.get_rpc_client().make_rpc_request(IP, "Switch.Toggle")

        # The scan cannot know who answers before its first reply is read.
        signed = [r for r in newcomer.requests if " digest " in r]
        assert "Could not resolve device MAC address" in str(raised.value)
        assert signed in ([], ["Shelly.GetDeviceInfo digest 200"])

    async def test_it_signs_after_a_scan_for_a_device_that_names_its_mac_in_its_id(
        self, network, container
    ):
        device = network.put(IP, Gen2("AABBCC0000A2", password="pass-a"))
        device.device_info = {"id": "shellyplus1-aabbcc0000a2", "auth_en": True}
        await _store(container, "AABBCC0000A2", "pass-a")
        await container.get_device_gateway().discover_device(IP)

        reply, _ = await container.get_rpc_client().make_rpc_request(
            IP, "Switch.Toggle"
        )

        assert reply["result"] == {"was_on": False}
        assert device.requests.count("Shelly.GetDeviceInfo none 200") == 1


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
    device_info: object = None

    def answer(self, request: httpx.Request) -> tuple[str, str, httpx.Response]:
        device_id = f"shellyplus1-{self.mac.lower()}"
        sent = _sent(request)
        if request.url.path == "/shelly":
            return "GET /shelly", sent, httpx.Response(200, json={"gen": 2})
        if request.method == "GET":
            return f"GET {request.url.path}", sent, httpx.Response(404)
        frame = json.loads(request.content)
        method = frame["method"]
        results: dict[str, object] = {
            "Shelly.GetDeviceInfo": self.device_info
            or {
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
        if method == "Shelly.GetDeviceInfo" and self.device_info is NO_RESULT:
            return method, sent, httpx.Response(200, json={"id": frame["id"]})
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
    shelly_down = False

    def answer(self, request: httpx.Request) -> tuple[str, str, httpx.Response]:
        sent = _sent(request)
        path = request.url.path
        if path == "/shelly" and self.shelly_down:
            return "GET /shelly", sent, httpx.Response(503)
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
    built = BaseContainer()
    yield built
    await built.close()
    await engine.dispose()


async def _store(container: BaseContainer, mac: str, password: str) -> None:
    await container.get_credentials_use_case().set_credential(mac, "admin", password)


async def _store_behind_the_cache(
    container: BaseContainer, mac: str, password: str
) -> None:
    """Store a credential as another process would, with no notice to this one."""
    async with container.create_credentials_repository() as repository:
        await repository.set(mac, "admin", password)


def _sent(request: httpx.Request) -> str:
    scheme = request.headers.get("Authorization", "none").split(" ")[0]
    return scheme.lower()
