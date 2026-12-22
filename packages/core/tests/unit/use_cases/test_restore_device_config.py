from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from core.domain.entities.device_backup import DeviceBackup
from core.domain.entities.exceptions import DeviceNotFoundError
from core.domain.value_objects.action_result import ActionResult
from core.use_cases.backup_device_config import BackupNotFoundError
from core.use_cases.restore_device_config import (
    DeviceMismatchError,
    RestoreDeviceConfig,
)

IP = "192.168.1.100"
OTHER_IP = "192.168.1.101"


def _snapshot(device_type=None, profile=None):
    device = {"mac": "AABBCCDDEEFF", "name": "X"}
    if profile is not None:
        device["profile"] = profile
    return {
        "device_info": {"mac_address": "AABBCCDDEEFF", "device_type": device_type},
        "components": {
            "switch:0": {
                "type": "switch",
                "success": True,
                "config": {"id": 0, "cfg_rev": 5, "name": "Kitchen"},
            },
            "sys": {
                "type": "sys",
                "success": True,
                "config": {"device": device},
            },
            "mqtt": {
                "type": "mqtt",
                "success": True,
                "config": {
                    "enable": True,
                    "client_id": "master",
                    "topic_prefix": "master",
                },
            },
            "wifi": {
                "type": "wifi",
                "success": True,
                "config": {"ap": {"is_open": False, "enable": True}},
            },
        },
    }


def _backup(generation="gen2", device_type=None, profile=None):
    return DeviceBackup(
        device_mac="AABBCCDDEEFF",
        snapshot=_snapshot(device_type=device_type, profile=profile),
        generation=generation,
        id=1,
    )


def _gen1_settings():
    """A raw Gen1 /settings payload, shaped as the device echoes it.

    Field names follow https://shelly-api-docs.shelly.cloud/gen1/; note the
    read-only echoes (relay ison/has_timer, roller state/power) and the fields
    GET names differently from their setter (wifi gw/mask, roller button_type,
    nested sntp.server/coiot/ap_roaming). Deliberately cross-model: relay power
    (Shelly 1), rollers/favorites (2.5), inputs (i3), led_power_disable (PlugS).
    """
    return {
        "device": {"type": "SHSW-1", "mac": "AABBCCDDEEFF"},
        "fw": "20230913-112003/v1.14.0",
        "name": "Hallway",
        "mode": "relay",
        "timezone": "Europe/Lisbon",
        "tzautodetect": False,
        "tz_utc_offset": 3600,
        "tz_dst": False,
        "tz_dst_auto": True,
        "lat": 38.7223,
        "lng": -9.1393,
        "discoverable": True,
        "led_status_disable": False,
        "led_power_disable": False,
        "max_power": 3500,
        "longpush_time": 1000,
        "factory_reset_from_switch": True,
        "wifirecovery_reboot_enabled": True,
        "debug_enable": False,
        "allow_cross_origin": False,
        "supply_voltage": 0,
        "power_correction": 1,
        "favorites_enabled": True,
        "coiot": {"enabled": True, "update_period": 15, "peer": "10.0.0.2:5683"},
        "ap_roaming": {"enabled": True, "threshold": -70},
        "longpush_duration_ms": {"min": 800, "max": 3000},
        "multipush_time_between_pushes_ms": {"max": 500},
        "sntp": {"server": "pool.ntp.org", "enabled": True},
        "login": {"enabled": True, "username": "admin"},
        "inputs": [{"name": "Left button", "btn_type": "momentary", "btn_reverse": 0}],
        "relays": [
            {
                "name": "Hallway light",
                "appliance_type": "General",
                "ison": True,
                "has_timer": False,
                "power": 12.5,
                "default_state": "last",
                "btn_type": "momentary",
                "btn_reverse": 0,
                "auto_on": 0,
                "auto_off": 30.5,
                "schedule": True,
                "schedule_rules": ["0700-012345-on", "2200-012345-off"],
                "max_power": 0,
            }
        ],
        "rollers": [
            {
                "maxtime": 20,
                "maxtime_open": 25,
                "maxtime_close": 24,
                "default_state": "stop",
                "swap": False,
                "input_mode": "openclose",
                "button_type": "toggle",
                "btn_reverse": 0,
                "state": "stop",
                "power": 0,
                "is_valid": True,
                "safety_switch": False,
                "positioning": True,
                "schedule_rules": [],
            }
        ],
        "wifi_sta": {
            "enabled": True,
            "ssid": "Castle",
            "ipv4_method": "static",
            "ip": "192.168.1.100",
            "gw": "192.168.1.1",
            "mask": "255.255.255.0",
            "dns": "8.8.8.8",
        },
        "wifi_sta1": {
            "enabled": False,
            "ssid": "CastleFallback",
            "ipv4_method": "dhcp",
            "ip": None,
            "gw": None,
            "mask": None,
            "dns": None,
        },
        "wifi_ap": {"enabled": False, "ssid": "shelly1-DDEEFF", "key": "appass"},
        "mqtt": {
            "enable": True,
            "server": "10.0.0.1:1883",
            "user": "shelly",
            "id": "shelly1-DDEEFF",
            "clean_session": True,
            "retain": False,
            "keep_alive": 60,
            "max_qos": 0,
            "update_period": 30,
            "reconnect_timeout_min": 2.0,
            "reconnect_timeout_max": 60.0,
        },
        "cloud": {"enabled": True, "connected": True},
    }


GEN1_KEYS = ("sys", "wifi", "cloud", "mqtt", "switch:0", "cover:0", "input:0")


def _gen1_backup(settings=None, with_settings_entry=True, device_type=None):
    """A Gen1 backup: Gen2-shaped mapped configs plus the raw /settings entry."""
    components = {
        key: {"type": key.split(":")[0], "success": True, "config": {"name": "mapped"}}
        for key in GEN1_KEYS
    }
    if with_settings_entry:
        components["legacy_settings"] = {
            "type": "legacy_settings",
            "success": True,
            "config": _gen1_settings() if settings is None else settings,
        }
    return DeviceBackup(
        device_mac="AABBCCDDEEFF",
        snapshot={
            "device_info": {
                "mac_address": "AABBCCDDEEFF",
                "device_type": device_type,
            },
            "components": components,
        },
        generation="gen1",
        id=1,
    )


def _status(
    mac="AA:BB:CC:DD:EE:FF",
    keys=("switch:0", "sys", "wifi"),
    app_name="Plus1PM",
    gen=2,
    device_type=None,
    profile=None,
):
    system = SimpleNamespace(profile=profile) if "sys" in keys else None
    return SimpleNamespace(
        mac_address=mac,
        app_name=app_name,
        gen=gen,
        device_type=device_type,
        components=[SimpleNamespace(key=k) for k in keys],
        get_system_info=lambda: system,
    )


def _ok(key):
    return ActionResult(
        success=True, action_type=f"{key}.SetConfig", device_ip=IP, message="ok"
    )


def _calls(mock_device_gateway, ip, action):
    return [
        call
        for call in mock_device_gateway.execute_component_action.call_args_list
        if (call.args[0], call.args[2]) == (ip, action)
    ]


class TestRestoreDeviceConfig:
    @pytest.fixture
    def mock_repository(self):
        repo = AsyncMock()
        repo.get = AsyncMock(return_value=_backup())
        return repo

    @pytest.fixture
    def use_case(self, mock_device_gateway, mock_repository):
        @asynccontextmanager
        async def repository_factory():
            yield mock_repository

        mock_device_gateway.get_device_status = AsyncMock(return_value=_status())
        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=lambda ip, key, action, params: _ok(key)
        )
        return RestoreDeviceConfig(
            device_gateway=mock_device_gateway,
            repository_factory=repository_factory,
        )

    async def test_it_excludes_network_components_by_default(
        self, use_case, mock_device_gateway
    ):
        result = await use_case.restore(1, IP)

        restored = {
            call.args[1]
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "SetConfig"
        }
        assert restored == {"switch:0", "sys"}
        assert result.success is True
        # wifi is a network component, excluded by default (not selected at all)
        assert "wifi" not in {c.key for c in result.components}

    async def test_it_strips_readonly_fields(self, use_case, mock_device_gateway):
        await use_case.restore(1, IP, component_keys=["switch:0", "sys", "wifi"])

        by_key = {
            call.args[1]: call.args[3]["config"]
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "SetConfig"
        }
        assert "id" not in by_key["switch:0"]
        assert "cfg_rev" not in by_key["switch:0"]
        assert "mac" not in by_key["sys"]["device"]
        assert "is_open" not in by_key["wifi"]["ap"]

    async def test_it_orders_network_components_last(
        self, use_case, mock_device_gateway
    ):
        await use_case.restore(1, IP, component_keys=["wifi", "switch:0", "sys"])

        order = [
            call.args[1]
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "SetConfig"
        ]
        assert order[-1] == "wifi"

    async def test_it_raises_on_mac_mismatch(self, use_case, mock_device_gateway):
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(mac="FFFFFFFFFFFF")
        )

        with pytest.raises(DeviceMismatchError):
            await use_case.restore(1, IP)

    async def test_it_allows_mac_mismatch_when_overridden(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(mac="FFFFFFFFFFFF")
        )

        result = await use_case.restore(1, IP, allow_mac_mismatch=True)

        assert result.total > 0

    async def test_it_records_per_component_failure(
        self, use_case, mock_device_gateway
    ):
        def side_effect(ip, key, action, params):
            if key == "switch:0":
                return ActionResult(
                    success=False,
                    action_type="switch:0.SetConfig",
                    device_ip=IP,
                    message="bad",
                    error="rejected",
                )
            return _ok(key)

        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=side_effect
        )

        result = await use_case.restore(1, IP, component_keys=["switch:0", "sys"])

        assert result.failed == 1
        assert result.succeeded == 1
        assert result.success is False

    async def test_it_skips_components_absent_on_target(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(keys=("sys",))
        )

        result = await use_case.restore(1, IP, component_keys=["switch:0", "sys"])

        skipped = {c.key for c in result.components if c.skipped}
        assert "switch:0" in skipped

    async def test_it_reboots_after_successful_restore(
        self, use_case, mock_device_gateway
    ):
        await use_case.restore(1, IP, component_keys=["sys"], reboot=True)

        reboot_calls = [
            call
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "Reboot"
        ]
        assert len(reboot_calls) == 1

    async def test_it_skips_all_for_gen1(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup(generation="gen1"))

        result = await use_case.restore(1, IP)

        assert result.skipped == len(result.components)
        assert result.success is False
        # Mirrors the default selection: network components are not reported.
        assert "wifi" not in {c.key for c in result.components}
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_reports_a_missing_legacy_settings_request_as_not_in_backup(
        self, use_case
    ):
        result = await use_case.restore(1, IP, component_keys=["legacy_settings"])

        entry = next(c for c in result.components if c.key == "legacy_settings")
        assert entry.skipped is True
        assert entry.skipped_reason == "not present in backup"

    async def test_it_raises_when_backup_missing(self, use_case, mock_repository):
        mock_repository.get = AsyncMock(return_value=None)

        with pytest.raises(BackupNotFoundError):
            await use_case.restore(99, IP)

    async def test_it_raises_when_device_unreachable(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(return_value=None)

        with pytest.raises(DeviceNotFoundError):
            await use_case.restore(1, IP)

    async def test_it_holds_the_device_identity_for_the_restore_only(
        self, use_case, mock_device_gateway
    ):
        await use_case.restore(1, IP)

        mock_device_gateway.hold_identity.assert_awaited_once_with(IP)
        mock_device_gateway.release_identity.assert_awaited_once_with(IP)

    async def test_it_releases_the_device_identity_when_the_restore_fails(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(return_value=None)

        with pytest.raises(DeviceNotFoundError):
            await use_case.restore(1, IP)

        mock_device_gateway.release_identity.assert_awaited_once_with(IP)

    async def test_it_is_not_successful_and_does_not_reboot_for_noop_restore(
        self, use_case, mock_device_gateway
    ):
        # Every requested key is unknown -> nothing applied.
        result = await use_case.restore(1, IP, component_keys=["bogus:9"], reboot=True)

        assert result.success is False
        assert result.succeeded == 0
        assert result.message == "No components were applied"
        reboot_calls = [
            call
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "Reboot"
        ]
        assert reboot_calls == []

    async def test_it_restores_an_empty_script_body(
        self, use_case, mock_device_gateway, mock_repository
    ):
        backup = _backup()
        backup.snapshot["components"]["script:1"] = {
            "type": "script",
            "success": True,
            "config": {"id": 1, "enable": True},
            "code": {"data": ""},
        }
        mock_repository.get = AsyncMock(return_value=backup)
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(keys=("sys", "script:1"))
        )

        result = await use_case.restore(1, IP, component_keys=["script:1"])

        put_calls = [
            call
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "PutCode"
        ]
        assert len(put_calls) == 1
        assert put_calls[0].args[3]["code"] == ""
        assert any(c.key == "script:1" and c.success for c in result.components)

    async def test_it_reports_unknown_requested_keys_as_skipped(self, use_case):
        result = await use_case.restore(1, IP, component_keys=["switch:0", "bogus:9"])

        bogus = next(c for c in result.components if c.key == "bogus:9")
        assert bogus.skipped is True
        assert bogus.skipped_reason == "not present in backup"
        # the real key still restored
        assert any(c.key == "switch:0" and c.success for c in result.components)

    async def test_it_reports_a_corrupt_entry_rather_than_calling_it_absent(
        self, use_case, mock_repository
    ):
        backup = _backup()
        backup.snapshot["components"]["switch:0"] = "corrupt"
        mock_repository.get = AsyncMock(return_value=backup)

        result = await use_case.restore(1, IP, component_keys=["switch:0"])

        entry = next(c for c in result.components if c.key == "switch:0")
        assert entry.skipped is True
        assert entry.skipped_reason != "not present in backup"

    async def test_it_short_circuits_when_target_is_gen1(
        self, use_case, mock_device_gateway
    ):
        # Gen2 backup, but the live target reports as Gen1 (gen == 1).
        mock_device_gateway.get_device_status = AsyncMock(return_value=_status(gen=1))

        result = await use_case.restore(1, IP, allow_mac_mismatch=True)

        assert result.success is False
        assert result.skipped == len(result.components)
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_uses_snapshot_mac_for_identity_check(
        self, use_case, mock_repository
    ):
        # Snapshot says a different device than the (matching) target MAC.
        backup = _backup()
        backup.snapshot["device_info"]["mac_address"] = "FFFFFFFFFFFF"
        mock_repository.get = AsyncMock(return_value=backup)

        with pytest.raises(DeviceMismatchError) as exc:
            await use_case.restore(1, IP)
        assert "backup is for FFFFFFFFFFFF" in str(exc.value)

    async def test_it_replaces_schedules_before_creating(
        self, use_case, mock_device_gateway, mock_repository
    ):
        backup = _backup()
        backup.snapshot["components"]["schedules"] = {
            "type": "schedule",
            "success": True,
            "config": {"jobs": [{"id": 1, "enable": True, "timespec": "0 0 * * *"}]},
        }
        mock_repository.get = AsyncMock(return_value=backup)

        await use_case.restore(1, IP, component_keys=["schedules"])

        actions = [
            call.args[2]
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[1] == "schedule"
        ]
        assert actions == ["DeleteAll", "Create"]

    async def test_it_clears_schedules_when_backup_has_none(
        self, use_case, mock_device_gateway, mock_repository
    ):
        # Device with zero schedules is captured as {"jobs": []}; restoring it
        # must still clear the target (replace semantics), issuing DeleteAll.
        backup = _backup()
        backup.snapshot["components"]["schedules"] = {
            "type": "schedule",
            "success": True,
            "config": {"jobs": [], "rev": 0},
        }
        mock_repository.get = AsyncMock(return_value=backup)

        await use_case.restore(1, IP, component_keys=["schedules"])

        actions = [
            call.args[2]
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[1] == "schedule"
        ]
        assert actions == ["DeleteAll"]

    async def test_it_aborts_schedule_restore_when_clear_fails(
        self, use_case, mock_device_gateway, mock_repository
    ):
        backup = _backup()
        backup.snapshot["components"]["schedules"] = {
            "type": "schedule",
            "success": True,
            "config": {"jobs": [{"id": 1, "enable": True, "timespec": "0 0 * * *"}]},
        }
        mock_repository.get = AsyncMock(return_value=backup)

        def side_effect(ip, key, action, params):
            if action == "DeleteAll":
                return ActionResult(
                    success=False,
                    action_type="schedule.DeleteAll",
                    device_ip=IP,
                    message="bad",
                    error="busy",
                )
            return _ok(key)

        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=side_effect
        )

        result = await use_case.restore(1, IP, component_keys=["schedules"])

        actions = [
            call.args[2]
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[1] == "schedule"
        ]
        # Aborted after the failed clear; no Create attempted.
        assert actions == ["DeleteAll"]
        assert result.success is False
        sched = next(c for c in result.components if c.key == "schedules")
        assert sched.success is False

    async def test_it_reports_unknown_keys_on_generation_mismatch(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup(generation="gen1"))

        result = await use_case.restore(1, IP, component_keys=["sys", "bogus:9"])

        reasons = {c.key: c.skipped_reason for c in result.components}
        assert set(reasons) == {"sys", "bogus:9"}
        assert reasons["bogus:9"] == "not present in backup"
        assert "generation does not match" in reasons["sys"]
        mock_device_gateway.execute_component_action.assert_not_called()

    def _set_configs(self, mock_device_gateway):
        return {
            call.args[1]: call.args[3]["config"]
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "SetConfig"
        }

    async def test_it_keeps_the_target_name_and_mqtt_ids_when_asked(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(keys=("switch:0", "sys", "mqtt"))
        )

        await use_case.restore(
            1, IP, component_keys=["sys", "mqtt"], keep_target_identity=True
        )

        sent = self._set_configs(mock_device_gateway)
        assert "name" not in sent["sys"]["device"]
        assert sent["mqtt"] == {"enable": True}

    async def test_it_sends_the_backup_name_by_default(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(keys=("switch:0", "sys", "mqtt"))
        )

        await use_case.restore(1, IP, component_keys=["sys", "mqtt"])

        sent = self._set_configs(mock_device_gateway)
        assert sent["sys"]["device"]["name"] == "X"
        assert sent["mqtt"]["client_id"] == "master"

    async def test_it_never_sends_the_device_profile(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup(profile="cover"))
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(profile="cover")
        )

        await use_case.restore(1, IP, component_keys=["sys"])

        assert "profile" not in self._set_configs(mock_device_gateway)["sys"]["device"]

    async def test_it_skips_a_component_that_only_the_cloud_can_configure(
        self, use_case, mock_device_gateway, mock_repository
    ):
        backup = _backup()
        backup.snapshot["components"]["infino:0"] = {
            "type": "infino",
            "success": True,
            "config": {"id": 0, "enable": False},
        }
        mock_repository.get = AsyncMock(return_value=backup)
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(keys=("switch:0", "infino:0"))
        )

        result = await use_case.restore(1, IP, component_keys=["switch:0", "infino:0"])

        assert set(self._set_configs(mock_device_gateway)) == {"switch:0"}
        row = next(c for c in result.components if c.key == "infino:0")
        assert row.skipped is True
        assert row.skipped_reason == (
            "the device accepts this config only through the Shelly cloud"
        )
        assert result.failed == 0
        assert result.success is True

    @pytest.mark.parametrize(
        ("address", "sent_address"),
        [("15.15.255", {}), ("1.1.5", {"ia": "1.1.5"})],
        ids=["unset", "real"],
    )
    async def test_it_sends_the_knx_address_only_when_it_is_set(
        self, use_case, mock_device_gateway, mock_repository, address, sent_address
    ):
        others = {"enable": False, "routing": {"addr": "224.0.23.12:3671"}}
        backup = _backup()
        backup.snapshot["components"]["knx"] = {
            "type": "knx",
            "success": True,
            "config": {**others, "ia": address},
        }
        mock_repository.get = AsyncMock(return_value=backup)
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(keys=("knx",))
        )

        await use_case.restore(1, IP, component_keys=["knx"])

        sent = self._set_configs(mock_device_gateway)
        assert sent["knx"] == {**others, **sent_address}

    async def test_it_raises_on_model_mismatch(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup(device_type="SNDM-0013US"))
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(device_type="SNSW-001P16EU")
        )

        with pytest.raises(DeviceMismatchError) as error:
            await use_case.restore(1, IP)

        assert "SNDM-0013US" in str(error.value)
        assert "SNSW-001P16EU" in str(error.value)
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_allows_model_mismatch_when_overridden(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup(device_type="SNDM-0013US"))
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(device_type="SNSW-001P16EU")
        )

        result = await use_case.restore(1, IP, allow_model_mismatch=True)

        assert result.success is True

    async def test_it_raises_on_profile_mismatch(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup(profile="cover"))
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(profile="switch")
        )

        with pytest.raises(DeviceMismatchError) as error:
            await use_case.restore(1, IP)

        assert "cover" in str(error.value)
        assert "switch" in str(error.value)
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_allows_profile_mismatch_when_overridden(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup(profile="cover"))
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(profile="switch")
        )

        result = await use_case.restore(1, IP, allow_model_mismatch=True)

        assert result.success is True

    async def test_it_raises_when_the_target_profile_is_unknown(
        self, use_case, mock_device_gateway, mock_repository
    ):
        # GetComponents failed: sys is rebuilt from GetStatus without config.
        mock_repository.get = AsyncMock(return_value=_backup(profile="cover"))
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(profile=None)
        )

        with pytest.raises(DeviceMismatchError) as error:
            await use_case.restore(1, IP)

        assert "cover" in str(error.value)
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_allows_an_unknown_target_profile_when_overridden(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup(profile="cover"))
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(profile=None)
        )

        result = await use_case.restore(1, IP, allow_model_mismatch=True)

        assert result.success is True

    async def test_it_does_not_raise_when_the_backup_model_is_unknown(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(device_type="SNSW-001P16EU")
        )

        result = await use_case.restore(1, IP)

        assert result.success is True

    async def test_it_raises_when_the_target_model_is_unknown(
        self, use_case, mock_device_gateway, mock_repository
    ):
        # GetDeviceInfo failed: the status has no model, MAC or generation.
        mock_repository.get = AsyncMock(return_value=_backup(device_type="SNDM-0013US"))
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(mac=None, gen=None, device_type=None)
        )

        with pytest.raises(DeviceMismatchError) as error:
            await use_case.restore(1, IP, allow_mac_mismatch=True)

        assert "SNDM-0013US" in str(error.value)
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_allows_an_unknown_target_model_when_overridden(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup(device_type="SNDM-0013US"))
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(mac=None, gen=None, device_type=None)
        )

        result = await use_case.restore(
            1, IP, allow_mac_mismatch=True, allow_model_mismatch=True
        )

        assert result.success is True


class TestRestoreOntoMany:
    @pytest.fixture
    def mock_repository(self):
        repo = AsyncMock()
        repo.get = AsyncMock(return_value=_backup(device_type="SNSW-001P16EU"))
        return repo

    @pytest.fixture
    def statuses(self):
        return {
            ip: _status(
                mac=mac, keys=("switch:0", "sys", "mqtt"), device_type="SNSW-001P16EU"
            )
            for ip, mac in ((IP, "AABBCCDDEE01"), (OTHER_IP, "AABBCCDDEE02"))
        }

    @pytest.fixture
    def use_case(self, mock_device_gateway, mock_repository, statuses):
        @asynccontextmanager
        async def repository_factory():
            yield mock_repository

        mock_device_gateway.get_device_status = AsyncMock(side_effect=statuses.get)
        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=lambda ip, key, action, params: _ok(key)
        )
        return RestoreDeviceConfig(
            device_gateway=mock_device_gateway,
            repository_factory=repository_factory,
        )

    async def test_it_restores_every_target_in_request_order(self, use_case):
        results = await use_case.restore_onto_many(1, [OTHER_IP, IP])

        assert [r.device_ip for r in results] == [OTHER_IP, IP]
        assert all(r.success for r in results)
        assert all(r.backup_id == 1 for r in results)

    async def test_it_reports_an_unreachable_target_and_restores_the_rest(
        self, use_case, mock_device_gateway, statuses
    ):
        del statuses[IP]

        failed, restored = await use_case.restore_onto_many(1, [IP, OTHER_IP])

        assert failed.success is False
        assert failed.message == str(DeviceNotFoundError(IP))
        assert failed.components == []
        assert restored.success is True
        assert _calls(mock_device_gateway, OTHER_IP, "SetConfig")

    async def test_it_reports_a_target_of_another_model_and_restores_the_rest(
        self, use_case, mock_device_gateway, statuses
    ):
        statuses[IP].device_type = "SNSN-0013A"

        failed, restored = await use_case.restore_onto_many(1, [IP, OTHER_IP])

        assert failed.success is False
        assert "Device model mismatch" in failed.message
        assert _calls(mock_device_gateway, IP, "SetConfig") == []
        assert restored.success is True

    async def test_it_reports_an_unexpected_error_and_restores_the_rest(
        self, use_case, mock_device_gateway
    ):
        def side_effect(ip, key, action, params):
            if ip == IP:
                raise RuntimeError("socket closed")
            return _ok(key)

        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=side_effect
        )

        failed, restored = await use_case.restore_onto_many(1, [IP, OTHER_IP])

        assert failed.success is False
        assert failed.message == "Restore failed (RuntimeError)"
        assert restored.success is True

    async def test_it_never_reports_a_failed_target_without_a_reason(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(
            side_effect=DeviceMismatchError()
        )

        [failed] = await use_case.restore_onto_many(1, [IP])

        assert failed.message == "Restore failed (DeviceMismatchError)"

    async def test_it_restores_a_repeated_target_once(
        self, use_case, mock_device_gateway
    ):
        results = await use_case.restore_onto_many(
            1, [IP, OTHER_IP, IP], component_keys=["sys"]
        )

        assert [r.device_ip for r in results] == [IP, OTHER_IP]
        assert len(_calls(mock_device_gateway, IP, "SetConfig")) == 1

    async def test_it_raises_for_an_unknown_backup_without_contacting_a_device(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=None)

        with pytest.raises(BackupNotFoundError):
            await use_case.restore_onto_many(99, [IP, OTHER_IP])

        mock_device_gateway.hold_identity.assert_not_called()
        mock_device_gateway.get_device_status.assert_not_called()
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_keeps_the_name_and_mqtt_ids_of_every_target(
        self, use_case, mock_device_gateway
    ):
        await use_case.restore_onto_many(
            1, [IP, OTHER_IP], component_keys=["sys", "mqtt"]
        )

        for ip in (IP, OTHER_IP):
            sent = {
                call.args[1]: call.args[3]["config"]
                for call in _calls(mock_device_gateway, ip, "SetConfig")
            }
            assert "name" not in sent["sys"]["device"]
            assert sent["mqtt"] == {"enable": True}

    async def test_it_keeps_the_knx_address_of_every_target(
        self, use_case, mock_device_gateway, mock_repository, statuses
    ):
        mock_repository.get.return_value.snapshot["components"]["knx"] = {
            "type": "knx",
            "success": True,
            "config": {"enable": True, "ia": "1.1.5"},
        }
        for status in statuses.values():
            status.components.append(SimpleNamespace(key="knx"))

        await use_case.restore_onto_many(1, [IP, OTHER_IP])

        for ip in (IP, OTHER_IP):
            sent = {
                call.args[1]: call.args[3]["config"]
                for call in _calls(mock_device_gateway, ip, "SetConfig")
            }
            assert sent["knx"] == {"enable": True}

    @pytest.mark.parametrize(
        ("key", "component_type"),
        [("wifi", None), ("wifi", "Wifi"), ("eth", None), ("Eth:0", "other")],
    )
    @pytest.mark.parametrize("explicit", [False, True], ids=["default", "explicit"])
    async def test_it_never_writes_a_component_that_can_hold_an_address(
        self,
        use_case,
        mock_device_gateway,
        mock_repository,
        statuses,
        key,
        component_type,
        explicit,
    ):
        components = mock_repository.get.return_value.snapshot["components"]
        components[key] = {
            "type": component_type,
            "success": True,
            "config": {"ipv4mode": "static", "ip": "192.168.1.50"},
        }
        statuses[IP].components.append(SimpleNamespace(key=key))

        [result] = await use_case.restore_onto_many(
            1, [IP], component_keys=["switch:0", key] if explicit else None
        )

        written = {
            call.args[1] for call in _calls(mock_device_gateway, IP, "SetConfig")
        }
        assert written == ({"switch:0"} if explicit else {"switch:0", "sys"})
        assert result.success is True

    async def test_it_leaves_an_untyped_mqtt_entry_out_of_the_default(
        self, use_case, mock_device_gateway, mock_repository
    ):
        components = mock_repository.get.return_value.snapshot["components"]
        components["mqtt"]["type"] = None

        await use_case.restore_onto_many(1, [IP])

        written = {
            call.args[1] for call in _calls(mock_device_gateway, IP, "SetConfig")
        }
        assert written == {"switch:0", "sys"}

    async def test_it_reports_a_requested_key_that_is_not_in_the_backup(self, use_case):
        [result] = await use_case.restore_onto_many(
            1, [IP], component_keys=["switch:0", "switch:9"]
        )

        entry = next(c for c in result.components if c.key == "switch:9")
        assert entry.skipped_reason == "not present in backup"

    async def test_it_refuses_a_backup_without_a_model_before_any_device(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(return_value=_backup())

        with pytest.raises(DeviceMismatchError, match="no device model"):
            await use_case.restore_onto_many(1, [IP, OTHER_IP])

        mock_device_gateway.hold_identity.assert_not_called()
        mock_device_gateway.get_device_status.assert_not_called()
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_skips_a_gen1_target_in_another_mode(
        self, use_case, mock_device_gateway, mock_repository, statuses
    ):
        mock_repository.get = AsyncMock(
            return_value=_gen1_backup(device_type="SHSW-25")
        )
        for ip in statuses:
            statuses[ip] = _status(keys=GEN1_KEYS, gen=1, device_type="SHSW-25")
        modes = {IP: "roller", OTHER_IP: "relay"}
        mock_device_gateway.get_legacy_settings = AsyncMock(
            side_effect=lambda ip: {"mode": modes[ip]}
        )

        skipped, restored = await use_case.restore_onto_many(
            1, [IP, OTHER_IP], component_keys=["switch:0"], reboot=True
        )

        assert skipped.success is False
        assert skipped.message == (
            "the backup is in relay mode and the target is in roller mode"
        )
        assert [(c.key, c.skipped, c.skipped_reason) for c in skipped.components] == [
            ("switch:0", True, skipped.message)
        ]
        written_ips = {
            call.args[0]
            for call in mock_device_gateway.execute_component_action.call_args_list
        }
        assert written_ips == {OTHER_IP}
        assert restored.success is True
        assert [
            call.args[1]
            for call in _calls(mock_device_gateway, OTHER_IP, "Legacy.SetConfig")
        ] == ["switch:0"]

    async def test_it_does_not_reboot_a_target_with_a_failed_component(
        self, use_case, mock_device_gateway
    ):
        def side_effect(ip, key, action, params):
            if (ip, key) == (IP, "switch:0"):
                return ActionResult(
                    success=False,
                    action_type="switch:0.SetConfig",
                    device_ip=IP,
                    message="bad",
                    error="rejected",
                )
            return _ok(key)

        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=side_effect
        )

        failed, restored = await use_case.restore_onto_many(
            1, [IP, OTHER_IP], reboot=True
        )

        assert (failed.success, restored.success) == (False, True)
        assert _calls(mock_device_gateway, IP, "Reboot") == []
        assert len(_calls(mock_device_gateway, OTHER_IP, "Reboot")) == 1

    async def test_it_skips_a_gen1_target_whose_mode_cannot_be_read(
        self, use_case, mock_device_gateway, mock_repository, statuses
    ):
        mock_repository.get = AsyncMock(
            return_value=_gen1_backup(device_type="SHSW-25")
        )
        statuses[IP] = _status(keys=GEN1_KEYS, gen=1, device_type="SHSW-25")
        mock_device_gateway.get_legacy_settings = AsyncMock(return_value=None)

        [skipped] = await use_case.restore_onto_many(1, [IP])

        assert skipped.message == "could not read the target device mode"
        mock_device_gateway.execute_component_action.assert_not_called()


class TestRestoreGen1DeviceConfig:
    """Gen1 restore replays the raw /settings snapshot over Gen1 HTTP endpoints."""

    @pytest.fixture
    def mock_repository(self):
        repo = AsyncMock()
        repo.get = AsyncMock(return_value=_gen1_backup())
        return repo

    @pytest.fixture
    def use_case(self, mock_device_gateway, mock_repository):
        @asynccontextmanager
        async def repository_factory():
            yield mock_repository

        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(keys=GEN1_KEYS, app_name="SHSW-1", gen=1)
        )
        # Target mode matches the backup, so no mode pre-phase by default.
        mock_device_gateway.get_legacy_settings = AsyncMock(
            return_value={"mode": "relay"}
        )
        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=lambda ip, key, action, params: _ok(key)
        )
        return RestoreDeviceConfig(
            device_gateway=mock_device_gateway,
            repository_factory=repository_factory,
        )

    def _sent(self, mock_device_gateway):
        return {
            call.args[1]: call.args[3]
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "Legacy.SetConfig"
        }

    async def test_it_restores_the_fallback_sta_and_ap_with_the_primary(
        self, use_case, mock_device_gateway
    ):
        result = await use_case.restore(1, IP, component_keys=["wifi"])

        sent = self._sent(mock_device_gateway)
        assert list(sent) == ["wifi", "wifi_sta1", "wifi_ap"]
        assert [c.key for c in result.components] == ["wifi"]
        assert result.success is True

    async def test_it_only_replays_captured_wifi_resources(
        self, use_case, mock_device_gateway, mock_repository
    ):
        settings = _gen1_settings()
        settings.pop("wifi_sta1")
        settings.pop("wifi_ap")
        mock_repository.get = AsyncMock(return_value=_gen1_backup(settings=settings))

        result = await use_case.restore(1, IP, component_keys=["wifi"])

        assert set(self._sent(mock_device_gateway)) == {"wifi"}
        assert result.success is True

    async def test_it_reports_a_failing_wifi_subresource(
        self, use_case, mock_device_gateway
    ):
        def side_effect(ip, key, action, params):
            if key == "wifi_ap":
                return ActionResult(
                    success=False,
                    action_type="wifi_ap.Legacy.SetConfig",
                    device_ip=IP,
                    message="bad",
                    error="Bad Request",
                )
            return _ok(key)

        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=side_effect
        )

        result = await use_case.restore(1, IP, component_keys=["wifi"])

        assert result.success is False
        entry = next(c for c in result.components if c.key == "wifi")
        assert entry.success is False
        assert entry.error == "wifi_ap: Bad Request"

    async def test_it_excludes_network_components_by_default(
        self, use_case, mock_device_gateway
    ):
        result = await use_case.restore(1, IP)

        assert set(self._sent(mock_device_gateway)) == {
            "sys",
            "switch:0",
            "cover:0",
            "input:0",
        }
        assert result.success is True

    async def test_it_orders_network_components_last(
        self, use_case, mock_device_gateway
    ):
        await use_case.restore(
            1, IP, component_keys=["wifi", "mqtt", "switch:0", "sys", "cloud"]
        )

        order = list(self._sent(mock_device_gateway))
        assert order[:2] == ["switch:0", "sys"]
        assert set(order[2:]) == {"wifi", "wifi_sta1", "wifi_ap", "mqtt", "cloud"}

    async def test_it_skips_everything_when_the_snapshot_lacks_raw_settings(
        self, use_case, mock_device_gateway, mock_repository
    ):
        mock_repository.get = AsyncMock(
            return_value=_gen1_backup(with_settings_entry=False)
        )

        result = await use_case.restore(1, IP)

        assert result.success is False
        assert result.skipped == len(result.components)
        assert result.message == "snapshot lacks raw Gen1 settings"
        # The default selection never restores network components, so they are
        # not reported as skipped either.
        assert {"wifi", "mqtt", "cloud"}.isdisjoint({c.key for c in result.components})
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_never_restores_the_legacy_settings_entry(
        self, use_case, mock_device_gateway
    ):
        result = await use_case.restore(1, IP, component_keys=["legacy_settings"])

        # It is the data source, not a component that exists on the device.
        assert self._sent(mock_device_gateway) == {}
        entry = next(c for c in result.components if c.key == "legacy_settings")
        assert entry.skipped is True
        assert entry.skipped_reason == "not a restorable component"

    async def test_it_skips_inputs_when_the_snapshot_has_no_input_settings(
        self, use_case, mock_device_gateway, mock_repository
    ):
        # Relay-bearing models never echo an "inputs" settings section: their
        # input config lives on, and restores with, the owning relay.
        settings = _gen1_settings()
        settings.pop("inputs")
        mock_repository.get = AsyncMock(return_value=_gen1_backup(settings=settings))

        result = await use_case.restore(1, IP, component_keys=["input:0"])

        assert self._sent(mock_device_gateway) == {}
        entry = next(c for c in result.components if c.key == "input:0")
        assert entry.skipped is True
        assert entry.skipped_reason == "no restorable settings captured in backup"

    async def test_it_skips_a_component_missing_from_the_captured_settings(
        self, use_case, mock_device_gateway, mock_repository
    ):
        settings = _gen1_settings()
        settings["relays"] = []
        mock_repository.get = AsyncMock(return_value=_gen1_backup(settings=settings))

        result = await use_case.restore(1, IP, component_keys=["switch:0"])

        assert self._sent(mock_device_gateway) == {}
        entry = next(c for c in result.components if c.key == "switch:0")
        assert entry.skipped_reason == "no restorable settings captured in backup"

    async def test_it_skips_components_absent_on_the_target(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(keys=("sys",), gen=1)
        )

        result = await use_case.restore(1, IP, component_keys=["switch:0", "sys"])

        entry = next(c for c in result.components if c.key == "switch:0")
        assert entry.skipped_reason == "component not present on target device"

    async def test_it_reboots_via_the_legacy_endpoint(
        self, use_case, mock_device_gateway
    ):
        await use_case.restore(1, IP, component_keys=["sys"], reboot=True)

        reboots = [
            call.args[1:3]
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "Legacy.Reboot"
        ]
        assert reboots == [("sys", "Legacy.Reboot")]

    async def test_it_does_not_reboot_when_nothing_was_applied(
        self, use_case, mock_device_gateway, mock_repository
    ):
        settings = _gen1_settings()
        settings.pop("inputs")
        mock_repository.get = AsyncMock(return_value=_gen1_backup(settings=settings))

        result = await use_case.restore(1, IP, component_keys=["input:0"], reboot=True)

        assert result.success is False
        assert mock_device_gateway.execute_component_action.call_args_list == []

    async def test_it_records_per_component_failure(
        self, use_case, mock_device_gateway
    ):
        def side_effect(ip, key, action, params):
            if key == "switch:0":
                return ActionResult(
                    success=False,
                    action_type="switch:0.Legacy.SetConfig",
                    device_ip=IP,
                    message="bad",
                    error="Bad Request",
                )
            return _ok(key)

        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=side_effect
        )

        result = await use_case.restore(1, IP, component_keys=["switch:0", "sys"])

        assert (result.succeeded, result.failed) == (1, 1)
        assert result.success is False
        failed = next(c for c in result.components if c.key == "switch:0")
        assert failed.action == "Legacy.SetConfig"
        assert failed.error == "Bad Request"

    async def test_it_refuses_a_gen1_backup_on_a_gen2_target(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_device_status = AsyncMock(
            return_value=_status(keys=GEN1_KEYS, gen=2)
        )

        result = await use_case.restore(1, IP)

        assert result.success is False
        assert result.message == "Backup and device generations differ"
        mock_device_gateway.execute_component_action.assert_not_called()

    async def test_it_switches_mode_before_restoring(
        self, use_case, mock_device_gateway, mock_repository
    ):
        # Backup taken in roller mode; the target boots in relay mode and only
        # enumerates its cover component after the mode change reboots it.
        settings = _gen1_settings()
        settings["mode"] = "roller"
        mock_repository.get = AsyncMock(return_value=_gen1_backup(settings=settings))
        mock_device_gateway.get_device_status = AsyncMock(
            side_effect=[
                _status(keys=("sys", "switch:0", "switch:1"), gen=1),
                _status(keys=("sys", "cover:0"), gen=1),
            ]
        )
        mock_device_gateway.get_legacy_settings = AsyncMock(
            return_value={"mode": "relay"}
        )

        result = await use_case.restore(1, IP, component_keys=["cover:0"])

        calls = [
            (call.args[1], call.args[3])
            for call in mock_device_gateway.execute_component_action.call_args_list
            if call.args[2] == "Legacy.SetConfig"
        ]
        assert calls[0] == ("sys", {"mode": "roller"})
        assert calls[1][0] == "cover:0"
        mode_entry = next(c for c in result.components if c.key == "mode")
        assert mode_entry.success is True
        assert result.success is True

    async def test_it_skips_the_mode_phase_when_modes_match(
        self, use_case, mock_device_gateway
    ):
        result = await use_case.restore(1, IP, component_keys=["sys"])

        assert "mode" not in {c.key for c in result.components}
        assert mock_device_gateway.get_device_status.await_count == 1

    async def test_it_skips_the_mode_phase_when_the_backup_lacks_a_mode(
        self, use_case, mock_device_gateway, mock_repository
    ):
        settings = _gen1_settings()
        settings.pop("mode")
        mock_repository.get = AsyncMock(return_value=_gen1_backup(settings=settings))

        result = await use_case.restore(1, IP, component_keys=["sys"])

        mock_device_gateway.get_legacy_settings.assert_not_called()
        assert "mode" not in {c.key for c in result.components}

    async def test_it_reports_when_the_target_mode_cannot_be_read(
        self, use_case, mock_device_gateway
    ):
        mock_device_gateway.get_legacy_settings = AsyncMock(return_value=None)

        result = await use_case.restore(1, IP, component_keys=["switch:0"])

        # Surfaced as a skip rather than silently proceeding blind, and the
        # rest of the restore still runs.
        entry = next(c for c in result.components if c.key == "mode")
        assert entry.skipped is True
        assert entry.skipped_reason == "could not read the target device mode"
        assert "switch:0" in self._sent(mock_device_gateway)
        assert result.success is True

    async def test_it_fails_the_restore_when_the_mode_change_fails(
        self, use_case, mock_device_gateway, mock_repository
    ):
        settings = _gen1_settings()
        settings["mode"] = "roller"
        mock_repository.get = AsyncMock(return_value=_gen1_backup(settings=settings))
        mock_device_gateway.get_legacy_settings = AsyncMock(
            return_value={"mode": "relay"}
        )

        def side_effect(ip, key, action, params):
            if params == {"mode": "roller"}:
                return ActionResult(
                    success=False,
                    action_type="sys.Legacy.SetConfig",
                    device_ip=IP,
                    message="bad",
                    error="Bad Request",
                )
            return _ok(key)

        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=side_effect
        )

        result = await use_case.restore(1, IP)

        assert result.success is False
        assert (result.total, result.failed) == (1, 1)
        assert result.message == "Bad Request"
        assert len(mock_device_gateway.execute_component_action.call_args_list) == 1

    async def test_it_fails_when_the_device_never_returns_after_the_mode_change(
        self, mock_device_gateway, mock_repository
    ):
        @asynccontextmanager
        async def repository_factory():
            yield mock_repository

        settings = _gen1_settings()
        settings["mode"] = "roller"
        mock_repository.get = AsyncMock(return_value=_gen1_backup(settings=settings))
        mock_device_gateway.get_device_status = AsyncMock(
            side_effect=[_status(keys=GEN1_KEYS, gen=1)] + [None] * 50
        )
        mock_device_gateway.get_legacy_settings = AsyncMock(
            return_value={"mode": "relay"}
        )
        mock_device_gateway.execute_component_action = AsyncMock(
            side_effect=lambda ip, key, action, params: _ok(key)
        )
        use_case = RestoreDeviceConfig(
            device_gateway=mock_device_gateway,
            repository_factory=repository_factory,
            mode_change_timeout=0.05,
            mode_change_poll_interval=0.01,
        )

        result = await use_case.restore(1, IP)

        assert result.success is False
        assert result.message == "device did not come back after the mode change"
        assert (result.total, result.failed) == (1, 1)

    async def test_it_keeps_the_target_name_and_mqtt_id_when_asked(
        self, use_case, mock_device_gateway
    ):
        await use_case.restore(
            1, IP, component_keys=["sys", "mqtt"], keep_target_identity=True
        )

        sent = self._sent(mock_device_gateway)
        assert "name" not in sent["sys"]
        assert "mqtt_id" not in sent["mqtt"]
        assert sent["sys"]["timezone"] == "Europe/Lisbon"
        assert sent["mqtt"]["mqtt_server"] == "10.0.0.1:1883"
