from unittest.mock import AsyncMock, MagicMock

import pytest
from core.domain.credentials import Credential
from core.gateways import device_identity
from core.gateways.device_identity import DeviceIdentity

IP = "192.168.1.70"
MAC = "AABBCC000070"


class TestDeviceIdentity:

    @pytest.fixture
    def authentication_service(self):
        service = MagicMock()
        service.resolve_credentials = AsyncMock(
            side_effect=lambda mac: Credential(
                mac=mac, username="admin", password="secret"
            )
        )
        return service

    @pytest.fixture
    def identity(self, authentication_service):
        return DeviceIdentity(authentication_service)

    def test_it_knows_no_mac_for_an_address_it_has_not_seen(self, identity):
        assert identity.mac(IP) is None

    def test_it_returns_the_mac_it_learned_in_one_format(self, identity):
        learned = identity.learn(IP, "aa:bb:cc:00:00:70")

        assert learned == MAC
        assert identity.mac(IP) == MAC

    @pytest.mark.parametrize(
        "reported",
        [
            None,
            "",
            5,
            ["AABBCC000070"],
            {},
            "kitchen",
            "*",
            ":*",
            "AABBCC0000G1",
            "AABBCC000070\n",
        ],
    )
    def test_it_ignores_a_reported_mac_that_is_not_one(self, identity, reported):
        assert identity.learn(IP, reported) is None
        assert identity.mac(IP) is None

    def test_it_drops_the_mac_of_an_address_whose_reply_holds_none(self, identity):
        identity.learn(IP, MAC)

        assert identity.learn(IP, None) is None
        assert identity.mac(IP) is None

    @pytest.mark.parametrize(
        ("device_info", "found"),
        [
            ({"mac": "AABBCC000070", "id": "shellyplus1-000000000000"}, MAC),
            ({"id": "shellyplus1-aabbcc000070"}, "aabbcc000070"),
            ({"mac": "", "id": "shellyplus1-aabbcc000070"}, "aabbcc000070"),
            ({"mac": 5, "id": "shellyplus1-aabbcc000070"}, 5),
            ({"id": "kitchen"}, None),
            ({"id": 7}, None),
            ({}, None),
        ],
    )
    def test_it_finds_the_mac_in_a_gen2_device_info_reply(self, device_info, found):
        assert device_identity.device_info_mac(device_info) == found

    def test_it_marks_an_address_protected_for_an_hour(self, identity, monkeypatch):
        now = 1_000_000.0
        monkeypatch.setattr(device_identity, "time", lambda: now)
        identity.mark_protected(IP)
        assert identity.is_protected(IP) is True

        now += 3601

        assert identity.is_protected(IP) is False

    def test_it_does_not_protect_an_address_it_was_not_told_about(self, identity):
        assert identity.is_protected(IP) is False

    async def test_it_reads_a_credential_once(self, identity, authentication_service):
        first = await identity.credential(MAC)
        second = await identity.credential(MAC)

        assert first is second
        assert first.password == "secret"
        assert authentication_service.resolve_credentials.await_count == 1

    async def test_it_asks_again_for_a_credential_that_was_not_there(
        self, identity, authentication_service
    ):
        authentication_service.resolve_credentials.side_effect = [None, None]

        assert await identity.credential(MAC) is None
        assert await identity.credential(MAC) is None
        assert authentication_service.resolve_credentials.await_count == 2

    async def test_it_reads_again_a_credential_that_changed_while_it_was_read(
        self, identity, authentication_service
    ):
        async def changed_during_the_read(mac):
            identity.forget_credential(mac)
            return Credential(mac=mac, username="admin", password="old")

        authentication_service.resolve_credentials.side_effect = changed_during_the_read

        await identity.credential(MAC)
        await identity.credential(MAC)

        assert authentication_service.resolve_credentials.await_count == 2

    async def test_it_keeps_a_credential_when_another_one_changed_while_it_was_read(
        self, identity, authentication_service
    ):
        async def another_changed_during_the_read(mac):
            identity.forget_credential("AABBCC000071")
            return Credential(mac=mac, username="admin", password="secret")

        authentication_service.resolve_credentials.side_effect = (
            another_changed_during_the_read
        )

        await identity.credential(MAC)
        await identity.credential(MAC)

        assert authentication_service.resolve_credentials.await_count == 1

    async def test_it_reads_again_when_the_global_credential_changed_during_the_read(
        self, identity, authentication_service
    ):
        async def global_changed_during_the_read(mac):
            identity.forget_credential("*")
            return Credential(mac="*", username="admin", password="old")

        authentication_service.resolve_credentials.side_effect = (
            global_changed_during_the_read
        )

        await identity.credential(MAC)
        await identity.credential(MAC)

        assert authentication_service.resolve_credentials.await_count == 2

    def test_it_forgets_the_mac_when_the_protected_mark_expires(
        self, identity, monkeypatch
    ):
        now = 1_000_000.0
        monkeypatch.setattr(device_identity, "time", lambda: now)
        identity.learn(IP, MAC)
        identity.mark_protected(IP)

        now += 3601

        assert identity.is_protected(IP) is False
        assert identity.mac(IP) is None

    async def test_it_forgets_everything_about_an_address(self, identity):
        identity.learn(IP, MAC)
        identity.mark_protected(IP)
        before = await identity.credential(MAC)

        identity.forget(IP)

        assert identity.mac(IP) is None
        assert identity.is_protected(IP) is False
        assert await identity.credential(MAC) is not before

    async def test_it_forgets_one_changed_credential(self, identity):
        changed = await identity.credential(MAC)
        other = await identity.credential("AABBCC000071")

        identity.forget_credential("aa:bb:cc:00:00:70")

        assert await identity.credential(MAC) is not changed
        assert await identity.credential("AABBCC000071") is other

    async def test_it_forgets_every_credential_when_the_global_one_changes(
        self, identity
    ):
        first = await identity.credential(MAC)
        second = await identity.credential("AABBCC000071")

        identity.forget_credential("*")

        assert await identity.credential(MAC) is not first
        assert await identity.credential("AABBCC000071") is not second
