"""Controller for device configuration backups."""

from core.domain.entities.device_backup import DeviceBackup, DeviceBackupSummary
from core.domain.value_objects.restore_result import RestoreResult
from core.use_cases.backup_device_config import BackupDeviceConfig
from core.use_cases.restore_device_config import RestoreDeviceConfig
from litestar import Controller, Router, delete, get, post

from api.presentation.dto.requests import (
    BulkRestoreBackupRequest,
    CreateBackupRequest,
    RestoreBackupRequest,
)
from api.presentation.dto.responses import (
    BackupDetailResponse,
    BackupSummaryResponse,
    ComponentRestoreResultResponse,
    PaginatedBackupsResponse,
    RestoreResultResponse,
)

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


class BackupsController(Controller):
    path = ""
    tags = ["Backups"]

    @get()
    async def list_backups(
        self,
        backup_use_case: BackupDeviceConfig,
        device_mac: str | None = None,
        device_type: str | None = None,
        exclude_mac: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        offset: int = 0,
    ) -> PaginatedBackupsResponse:
        """List stored backups, newest first.

        Optionally filtered by MAC and model, or without one device's backups
        (``exclude_mac``).

        Paginated: ``limit`` is clamped to 1..200 and ``offset`` floored at 0.
        """
        limit = max(1, min(limit, MAX_PAGE_SIZE))
        offset = max(0, offset)
        page = await backup_use_case.list_backups_page(
            device_mac,
            limit,
            offset,
            device_type=device_type,
            exclude_mac=exclude_mac,
        )
        return PaginatedBackupsResponse(
            items=[_to_summary(s) for s in page.items],
            total=page.total,
            limit=page.limit,
            offset=page.offset,
        )

    @post()
    async def create_backup(
        self,
        data: CreateBackupRequest,
        backup_use_case: BackupDeviceConfig,
    ) -> BackupDetailResponse:
        """Capture a full configuration backup of a device."""
        backup = await backup_use_case.create_backup(
            device_ip=data.device_ip, name=data.name
        )
        return _to_detail(backup)

    @get("/{backup_id:int}")
    async def get_backup(
        self,
        backup_id: int,
        backup_use_case: BackupDeviceConfig,
    ) -> BackupDetailResponse:
        """Get a backup including its full snapshot."""
        backup = await backup_use_case.get_backup(backup_id)
        return _to_detail(backup)

    @post("/{backup_id:int}/restore")
    async def restore_backup(
        self,
        backup_id: int,
        data: RestoreBackupRequest,
        restore_use_case: RestoreDeviceConfig,
    ) -> RestoreResultResponse:
        """Restore selected components from a backup onto a device."""
        result = await restore_use_case.restore(
            backup_id,
            data.device_ip,
            component_keys=data.component_keys,
            allow_mac_mismatch=data.allow_mac_mismatch,
            allow_model_mismatch=data.allow_model_mismatch,
            keep_target_identity=data.keep_target_identity,
            reboot=data.reboot,
        )
        return _to_restore_result(result)

    @post("/{backup_id:int}/restore/bulk")
    async def bulk_restore_backup(
        self,
        backup_id: int,
        data: BulkRestoreBackupRequest,
        restore_use_case: RestoreDeviceConfig,
    ) -> list[RestoreResultResponse]:
        """Restore a backup onto several devices of the same model.

        Every device keeps its own name, MQTT ids and KNX address. A device that
        cannot be restored gets a failed result while the rest proceed.
        """
        results = await restore_use_case.restore_onto_many(
            backup_id,
            data.device_ips,
            component_keys=data.component_keys,
            reboot=data.reboot,
        )
        return [_to_restore_result(result) for result in results]

    @delete("/{backup_id:int}")
    async def delete_backup(
        self,
        backup_id: int,
        backup_use_case: BackupDeviceConfig,
    ) -> None:
        """Delete a backup."""
        await backup_use_case.delete_backup(backup_id)


backups_router = Router(
    path="/backups",
    route_handlers=[BackupsController],
)


def _to_summary(summary: DeviceBackupSummary) -> BackupSummaryResponse:
    return BackupSummaryResponse(
        id=summary.id or 0,
        device_mac=summary.device_mac,
        device_ip=summary.device_ip,
        device_name=summary.device_name,
        device_type=summary.device_type,
        firmware_version=summary.firmware_version,
        generation=summary.generation,
        name=summary.name,
        source=summary.source,
        sha256=summary.sha256,
        size_bytes=summary.size_bytes,
        created_at=summary.created_at,
    )


def _to_detail(backup: DeviceBackup) -> BackupDetailResponse:
    return BackupDetailResponse(
        id=backup.id or 0,
        device_mac=backup.device_mac,
        device_ip=backup.device_ip,
        device_name=backup.device_name,
        device_type=backup.device_type,
        firmware_version=backup.firmware_version,
        generation=backup.generation,
        name=backup.name,
        source=backup.source,
        sha256=backup.sha256,
        size_bytes=backup.size_bytes,
        created_at=backup.created_at,
        snapshot=backup.snapshot,
    )


def _to_restore_result(result: RestoreResult) -> RestoreResultResponse:
    return RestoreResultResponse(
        success=result.success,
        device_ip=result.device_ip,
        backup_id=result.backup_id,
        total=result.total,
        succeeded=result.succeeded,
        failed=result.failed,
        skipped=result.skipped,
        message=result.message,
        components=[
            ComponentRestoreResultResponse(
                key=c.key,
                action=c.action,
                success=c.success,
                skipped=c.skipped,
                skipped_reason=c.skipped_reason,
                error=c.error,
            )
            for c in result.components
        ],
    )
