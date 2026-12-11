"""
Response models for API serialization.
"""

from typing import Any, Literal

from core.domain.enums.enums import Status, UpdateChannel
from pydantic import BaseModel, Field


class CredentialResponse(BaseModel):
    """Response model for device credentials."""

    mac: str
    username: str
    last_seen_ip: str | None


class BulkExportConfigResponse(BaseModel):
    export_metadata: dict[str, Any] = Field(
        ..., description="Export metadata including timestamp and device count"
    )
    devices: dict[str, Any] = Field(
        ..., description="Configuration data organized by device IP"
    )


class BulkApplyConfigResponse(BaseModel):
    ip: str
    component_key: str
    success: bool
    message: str
    error: str | None


class ProvisioningProfileResponse(BaseModel):
    """Response model for a provisioning profile."""

    id: int
    name: str
    wifi_ssid: str | None
    mqtt_enabled: bool
    mqtt_server: str | None
    mqtt_user: str | None
    mqtt_topic_prefix_template: str | None
    device_name_template: str | None
    timezone: str | None
    cloud_enabled: bool
    is_default: bool
    has_wifi_password: bool
    has_mqtt_password: bool
    has_auth_password: bool
    created_at: int | None
    updated_at: int | None


class APDeviceInfoResponse(BaseModel):
    """Response model for detected device info."""

    device_id: str
    mac: str
    model: str
    generation: int
    firmware_version: str
    auth_enabled: bool
    auth_domain: str | None
    app: str | None


class ProvisionStepResponse(BaseModel):
    """Response model for a provisioning step."""

    name: str
    success: bool
    message: str | None
    restart_required: bool


class ProvisionResultResponse(BaseModel):
    """Response model for provisioning result."""

    success: bool
    device_id: str | None
    device_model: str | None
    device_mac: str | None
    generation: int | None
    steps_completed: list[ProvisionStepResponse]
    steps_failed: list[ProvisionStepResponse]
    final_ip: str | None
    error: str | None
    needs_verification: bool


class VerifyResultResponse(BaseModel):
    """Response model for verification result."""

    found: bool
    device_ip: str | None
    device_mac: str


class BackupSummaryResponse(BaseModel):
    """Response model for a backup without its snapshot blob."""

    id: int
    device_mac: str
    device_ip: str | None
    device_name: str | None
    device_type: str | None
    firmware_version: str | None
    generation: str
    name: str | None
    source: str
    sha256: str | None
    size_bytes: int
    created_at: int | None


class BackupDetailResponse(BackupSummaryResponse):
    """Response model for a backup including its full snapshot."""

    snapshot: dict[str, Any]


class PaginatedBackupsResponse(BaseModel):
    """A page of backup summaries with the total count for pagination."""

    items: list[BackupSummaryResponse]
    total: int
    limit: int
    offset: int


class ComponentRestoreResultResponse(BaseModel):
    """Per-component outcome of a restore."""

    key: str
    action: str
    success: bool
    skipped: bool
    skipped_reason: str | None
    error: str | None


class RestoreResultResponse(BaseModel):
    """Aggregated outcome of a restore."""

    success: bool
    device_ip: str
    backup_id: int
    total: int
    succeeded: int
    failed: int
    skipped: int
    message: str | None
    components: list[ComponentRestoreResultResponse]


class BackupScheduleResponse(BaseModel):
    """Response model for a backup schedule."""

    id: int
    name: str
    target_ips: list[str]
    target_macs: list[str]
    all_credentialed: bool
    interval_seconds: int
    enabled: bool
    retention_keep_last: int | None
    retention_max_age_days: int | None
    last_run_at: int | None
    next_run_at: int | None
    last_status: str | None
    created_at: int | None
    updated_at: int | None


class ScheduleRunResultResponse(BaseModel):
    """Response model for a single schedule run (run-now)."""

    schedule_id: int
    schedule_name: str
    status: str
    targets: int
    ok: int
    failed: int
    skipped: int
    message: str


class DiscoveredDeviceResponse(BaseModel):
    """One address of a scan: a device, or an address that did not answer."""

    ip: str
    status: Status
    device_type: str | None
    model_name: str | None
    device_name: str | None
    firmware_version: str | None
    available_firmware_version: str | None
    available_firmware_channel: UpdateChannel | None
    response_time: float | None
    error_message: str | None
    last_seen: str | None


class ComponentActionsResponse(BaseModel):
    ip: str
    component_actions: dict[str, list[str]]


class ComponentActionResultResponse(BaseModel):
    ip: str
    component_key: str
    action: str
    success: bool
    message: str
    error: str | None
    data: dict[str, Any] | None
    action_type: str


class ComponentResponse(BaseModel):
    key: str
    type: str
    id: int | None
    status: dict[str, Any]
    config: dict[str, Any]
    available_actions: list[str]


class DeviceSummaryResponse(BaseModel):
    device_name: str | None
    device_type: str | None
    model_name: str | None
    mac_address: str | None
    firmware_version: str | None
    uptime: int
    cloud_connected: bool
    zigbee_connected: bool
    zigbee_network_state: str | None
    wifi_connected: bool
    wifi_ssid: str | None
    wifi_ip: str | None
    wifi_rssi: int | None
    websocket_connected: bool
    switch_count: int
    input_count: int
    cover_count: int
    total_power: int | float
    any_switch_on: bool
    has_updates: bool
    available_updates: dict[str, Any]
    restart_required: bool
    last_updated: str


class FirmwareInfoResponse(BaseModel):
    current_version: str | None
    available_updates: dict[str, Any]
    restart_required: bool


class DeviceStatusResponse(BaseModel):
    ip: str
    components: list[ComponentResponse]
    available_methods: list[str]
    summary: DeviceSummaryResponse
    firmware: FirmwareInfoResponse
    last_updated: str
    total_components: int


class DeviceActionResponse(BaseModel):
    ip: str
    success: bool
    message: str
    error: str | None
    action_type: str


class DeviceUpdateResponse(DeviceActionResponse):
    channel: UpdateChannel
    source: Literal["internet", "local"]


class BulkOperationResultResponse(DeviceActionResponse):
    """One device's result. channel and source are null unless it was an update."""

    operation: Literal["update", "reboot", "factory_reset"]
    channel: UpdateChannel | None
    source: Literal["internet", "local"] | None


class FirmwareReleaseResponse(BaseModel):
    version: str
    build_id: str


class FirmwareBundleResponse(BaseModel):
    id: int
    app_name: str
    version: str
    build_id: str
    file_name: str
    size_bytes: int
    sha256: str | None
    downloaded_at: int | None


class AuthConfigResponse(BaseModel):
    enabled: bool


class TokenVerificationResponse(BaseModel):
    valid: bool


class HealthResponse(BaseModel):
    status: str
    timestamp: str
    version: str
    service: str


class ComponentTypesResponse(BaseModel):
    exportable: list[str]
    configurable: list[str]
    network: list[str]
