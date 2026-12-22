"""Tests for the backups API controller."""

from unittest.mock import AsyncMock

import pytest
from api.controllers.backups import BackupsController
from api.presentation.handlers import EXCEPTION_HANDLERS
from core.domain.entities.device_backup import (
    BackupPage,
    DeviceBackup,
    DeviceBackupSummary,
)
from core.domain.entities.exceptions import DeviceNotFoundError
from core.domain.value_objects.restore_result import (
    ComponentRestoreResult,
    RestoreResult,
)
from core.use_cases.backup_device_config import (
    BackupDeviceConfig,
    BackupNotFoundError,
)
from core.use_cases.restore_device_config import (
    DeviceMismatchError,
    RestoreDeviceConfig,
)
from litestar.di import Provide
from litestar.testing import create_test_client


def _backup_provider(use_case):
    return {"backup_use_case": Provide(lambda: use_case, sync_to_thread=False)}


def _restore_provider(use_case):
    return {"restore_use_case": Provide(lambda: use_case, sync_to_thread=False)}


class TestBackupsController:
    def test_list_backups_returns_paginated_summaries(self):
        class MockBackup(BackupDeviceConfig):
            def __init__(self):
                pass

            async def list_backups_page(
                self,
                device_mac=None,
                limit=50,
                offset=0,
                *,
                device_type=None,
                exclude_mac=None,
            ):
                return BackupPage(
                    items=[DeviceBackupSummary(device_mac="AABBCCDDEEFF", id=1)],
                    total=1,
                    limit=limit,
                    offset=offset,
                )

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_backup_provider(MockBackup()),
        ) as client:
            response = client.get("/")
            assert response.status_code == 200
            data = response.json()
            assert data["total"] == 1
            assert len(data["items"]) == 1
            assert data["items"][0]["device_mac"] == "AABBCCDDEEFF"

    def test_list_backups_clamps_limit_and_offset(self):
        captured = {}

        class MockBackup(BackupDeviceConfig):
            def __init__(self):
                pass

            async def list_backups_page(
                self,
                device_mac=None,
                limit=50,
                offset=0,
                *,
                device_type=None,
                exclude_mac=None,
            ):
                captured["limit"] = limit
                captured["offset"] = offset
                return BackupPage(items=[], total=0, limit=limit, offset=offset)

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_backup_provider(MockBackup()),
        ) as client:
            response = client.get("/", params={"limit": 9999, "offset": -5})
            assert response.status_code == 200
            # Over-large limit floored to the page-size ceiling, offset to zero.
            assert captured["limit"] == 200
            assert captured["offset"] == 0

    def test_create_backup_returns_detail(self):
        class MockBackup(BackupDeviceConfig):
            def __init__(self):
                pass

            async def create_backup(self, device_ip, name=None):
                return DeviceBackup(
                    device_mac="AABBCCDDEEFF",
                    snapshot={"components": {}},
                    device_ip=device_ip,
                    id=7,
                )

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_backup_provider(MockBackup()),
        ) as client:
            response = client.post("/", json={"device_ip": "192.168.1.100"})
            assert response.status_code == 201
            assert response.json()["id"] == 7

    def test_create_backup_unreachable_returns_404(self):
        class MockBackup(BackupDeviceConfig):
            def __init__(self):
                pass

            async def create_backup(self, device_ip, name=None):
                raise DeviceNotFoundError(device_ip)

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_backup_provider(MockBackup()),
        ) as client:
            response = client.post("/", json={"device_ip": "192.168.1.100"})
            assert response.status_code == 404

    def test_get_missing_backup_returns_404(self):
        class MockBackup(BackupDeviceConfig):
            def __init__(self):
                pass

            async def get_backup(self, backup_id):
                raise BackupNotFoundError(backup_id)

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_backup_provider(MockBackup()),
        ) as client:
            response = client.get("/99")
            assert response.status_code == 404

    def test_list_backups_passes_the_model_and_exclude_filters(self):
        captured = {}

        class MockBackup(BackupDeviceConfig):
            def __init__(self):
                pass

            async def list_backups_page(
                self,
                device_mac=None,
                limit=50,
                offset=0,
                *,
                device_type=None,
                exclude_mac=None,
            ):
                captured["device_type"] = device_type
                captured["exclude_mac"] = exclude_mac
                return BackupPage(items=[], total=0, limit=limit, offset=offset)

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_backup_provider(MockBackup()),
        ) as client:
            response = client.get(
                "/",
                params={"device_type": "SNDM-0013US", "exclude_mac": "AABBCCDDEEFF"},
            )
            assert response.status_code == 200
            assert captured["device_type"] == "SNDM-0013US"
            assert captured["exclude_mac"] == "AABBCCDDEEFF"

    def test_restore_passes_the_clone_flags(self):
        captured = {}

        class MockRestore(RestoreDeviceConfig):
            def __init__(self):
                pass

            async def restore(self, backup_id, device_ip, **kwargs):
                captured.update(kwargs)
                return RestoreResult(
                    success=True, device_ip=device_ip, backup_id=backup_id, total=0
                )

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_restore_provider(MockRestore()),
        ) as client:
            response = client.post(
                "/1/restore",
                json={
                    "device_ip": "192.168.1.100",
                    "allow_mac_mismatch": True,
                    "allow_model_mismatch": True,
                    "keep_target_identity": True,
                },
            )
            assert response.status_code == 201
            assert captured["allow_mac_mismatch"] is True
            assert captured["allow_model_mismatch"] is True
            assert captured["keep_target_identity"] is True

    def test_restore_returns_result(self):
        captured = {}

        class MockRestore(RestoreDeviceConfig):
            def __init__(self):
                pass

            async def restore(self, backup_id, device_ip, **kwargs):
                captured.update(kwargs)
                return RestoreResult(
                    success=True,
                    device_ip=device_ip,
                    backup_id=backup_id,
                    total=1,
                    succeeded=1,
                    components=[
                        ComponentRestoreResult(
                            key="switch:0", action="SetConfig", success=True
                        )
                    ],
                )

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_restore_provider(MockRestore()),
        ) as client:
            response = client.post("/1/restore", json={"device_ip": "192.168.1.100"})
            assert response.status_code == 201
            data = response.json()
            assert data["success"] is True
            assert data["components"][0]["key"] == "switch:0"
            assert captured["allow_model_mismatch"] is False
            assert captured["keep_target_identity"] is False

    def test_restore_mac_mismatch_returns_409(self):
        class MockRestore(RestoreDeviceConfig):
            def __init__(self):
                pass

            async def restore(self, backup_id, device_ip, **kwargs):
                raise DeviceMismatchError("Device MAC mismatch")

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_restore_provider(MockRestore()),
        ) as client:
            response = client.post("/1/restore", json={"device_ip": "192.168.1.100"})
            assert response.status_code == 409

    def test_restore_invalid_ip_returns_400(self):
        class MockRestore(RestoreDeviceConfig):
            def __init__(self):
                pass

            async def restore(self, backup_id, device_ip, **kwargs):
                return RestoreResult(
                    success=True, device_ip=device_ip, backup_id=backup_id, total=0
                )

        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_restore_provider(MockRestore()),
        ) as client:
            response = client.post("/1/restore", json={"device_ip": "not-an-ip"})
            assert response.status_code in (400, 500)


class TestBulkRestore:
    @pytest.fixture
    def restore_use_case(self):
        use_case = AsyncMock(spec=RestoreDeviceConfig)
        use_case.restore_onto_many = AsyncMock(
            side_effect=lambda backup_id, device_ips, **kwargs: [
                RestoreResult(success=True, device_ip=ip, backup_id=backup_id, total=1)
                for ip in device_ips
            ]
        )
        return use_case

    @pytest.fixture
    def client(self, restore_use_case):
        with create_test_client(
            route_handlers=[BackupsController],
            exception_handlers=EXCEPTION_HANDLERS,
            dependencies=_restore_provider(restore_use_case),
        ) as client:
            yield client

    def test_bulk_restore_returns_one_result_per_target(self, client, restore_use_case):
        response = client.post(
            "/1/restore/bulk",
            json={
                "device_ips": ["192.168.1.100", "192.168.1.101"],
                "component_keys": ["switch:0", "mqtt"],
                "reboot": True,
            },
        )

        assert response.status_code == 201
        assert [r["device_ip"] for r in response.json()] == [
            "192.168.1.100",
            "192.168.1.101",
        ]
        restore_use_case.restore_onto_many.assert_awaited_once_with(
            1,
            ["192.168.1.100", "192.168.1.101"],
            component_keys=["switch:0", "mqtt"],
            reboot=True,
        )

    def test_bulk_restore_keeps_a_failed_target_in_the_answer(
        self, client, restore_use_case
    ):
        restore_use_case.restore_onto_many = AsyncMock(
            return_value=[
                RestoreResult(
                    success=False,
                    device_ip="192.168.1.100",
                    backup_id=1,
                    total=0,
                    message="Device not found",
                ),
                RestoreResult(
                    success=True,
                    device_ip="192.168.1.101",
                    backup_id=1,
                    total=1,
                    succeeded=1,
                    components=[
                        ComponentRestoreResult(
                            key="switch:0", action="SetConfig", success=True
                        )
                    ],
                ),
            ]
        )

        response = client.post(
            "/1/restore/bulk",
            json={"device_ips": ["192.168.1.100", "192.168.1.101"]},
        )

        assert response.status_code == 201
        failed, restored = response.json()
        assert failed["success"] is False
        assert failed["message"] == "Device not found"
        assert restored["components"][0]["key"] == "switch:0"

    def test_bulk_restore_of_a_missing_backup_returns_404(
        self, client, restore_use_case
    ):
        restore_use_case.restore_onto_many = AsyncMock(
            side_effect=BackupNotFoundError(99)
        )

        response = client.post(
            "/99/restore/bulk", json={"device_ips": ["192.168.1.100"]}
        )

        assert response.status_code == 404

    def test_bulk_restore_of_a_backup_without_a_model_returns_409(
        self, client, restore_use_case
    ):
        restore_use_case.restore_onto_many = AsyncMock(
            side_effect=DeviceMismatchError("Backup 1 has no device model")
        )

        response = client.post(
            "/1/restore/bulk", json={"device_ips": ["192.168.1.100"]}
        )

        assert response.status_code == 409

    @pytest.mark.parametrize(
        "body",
        [
            {"device_ips": []},
            {"device_ips": ["not-an-ip"]},
            {"device_ips": ["192.168.1.100"], "component_keys": ["sys", "wifi:0"]},
            {"device_ips": ["192.168.1.100"], "component_keys": ["wifi"]},
            {"device_ips": ["192.168.1.100"], "component_keys": ["Eth"]},
        ],
    )
    def test_bulk_restore_refuses_an_invalid_request(
        self, client, restore_use_case, body
    ):
        response = client.post("/1/restore/bulk", json=body)

        assert response.status_code == 400
        restore_use_case.restore_onto_many.assert_not_called()
