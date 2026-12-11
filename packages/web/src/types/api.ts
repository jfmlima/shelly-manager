import type { components, operations } from "./api.generated";

// The request and reply types below come from api.generated.ts, which
// `make generate-web-types` writes from the API's OpenAPI document. Types
// declared by hand in this file describe what the document leaves open: the
// status and config of each component type, and the entries of the
// available_updates maps.
type Schemas = components["schemas"];

export type Device = Schemas["DiscoveredDeviceResponse"] & {
  // Set by the web cache, never by the API: the latest scan covered this
  // device's address and did not find it.
  not_seen?: boolean;
  not_seen_reason?: string | null;
};

// The API sends every component with a free-form status and config. The
// interfaces that extend Component narrow both for one component type, and
// the guards at the end of this file select them by the type field.
export type Component = Schemas["ComponentResponse"];

export interface SwitchComponent extends Component {
  type: "switch";
  status: {
    output: boolean;
    apower: number;
    voltage: number;
    current?: number;
    freq: number;
    temperature?: {
      tC: number;
      tF: number;
    };
    aenergy?: {
      total: number;
    };
  };
  config: {
    name?: string | null;
    auto_on: boolean;
    auto_off: boolean;
    power_limit: number;
    current_limit: number;
  };
}

export interface InputComponent extends Component {
  type: "input";
  status: {
    state: boolean;
  };
  config: {
    name?: string | null;
    type: string;
    enable: boolean;
    invert: boolean;
  };
}

export interface CoverComponent extends Component {
  type: "cover";
  status: {
    state: string;
    current_pos?: number;
    apower: number;
    voltage: number;
    temperature?: {
      tC: number;
      tF: number;
    };
    last_direction: string;
  };
  config: {
    name?: string | null;
    maxtime_open: number;
    maxtime_close: number;
    power_limit: number;
  };
}

export interface SystemComponent extends Component {
  type: "sys";
  status: {
    mac: string;
    restart_required: boolean;
    uptime: number;
    ram_size: number;
    ram_free: number;
    available_updates: Record<string, UpdateInfo>;
  };
  config: {
    device: {
      name?: string | null;
      fw_id: string;
    };
    location?: {
      tz: string;
    };
  };
}

export interface CloudComponent extends Component {
  type: "cloud";
  status: {
    connected: boolean;
  };
  config: {
    enable: boolean;
    server?: string;
  };
}

export interface ZigbeeComponent extends Component {
  type: "zigbee";
  status: {
    network_state: string;
  };
  config: Record<string, unknown>;
}

export interface BleComponent extends Component {
  type: "ble";
  status: Record<string, unknown>;
  config: {
    enable: boolean;
    rpc: {
      enable: boolean;
    };
  };
}

export interface EthernetComponent extends Component {
  type: "eth";
  status: {
    ip?: string;
    ip6?: string[];
  };
  config: {
    enable: boolean;
    server_mode: boolean;
    ipv4mode: string;
    netmask?: string;
    gw?: string;
    nameserver?: string;
  };
}

export interface BluetoothHomeComponent extends Component {
  type: "bthome";
  status: {
    errors?: string[];
  };
  config: {
    enable: boolean;
  };
}

export interface KnxComponent extends Component {
  type: "knx";
  status: Record<string, unknown>;
  config: {
    enable: boolean;
    ia?: string;
    routing?: {
      addr: string;
    };
  };
}

export interface MqttComponent extends Component {
  type: "mqtt";
  status: {
    connected: boolean;
  };
  config: {
    enable: boolean;
    server?: string;
    client_id?: string;
    user?: string;
    topic_prefix?: string;
    rpc_ntf: boolean;
    status_ntf: boolean;
    use_client_cert: boolean;
    enable_rpc: boolean;
    enable_control: boolean;
  };
}

export interface WifiComponent extends Component {
  type: "wifi";
  status: {
    sta_ip?: string;
    sta_ip6?: string[];
    status: string;
    ssid?: string;
    bssid?: string;
    rssi: number;
  };
  config: Record<string, unknown>;
}

export interface WebSocketComponent extends Component {
  type: "ws";
  status: {
    connected: boolean;
  };
  config: Record<string, unknown>;
}

export interface EMComponent extends Component {
  type: "em";
  status: {
    a_current?: number;
    a_voltage?: number;
    a_act_power?: number;
    a_aprt_power?: number;
    a_pf?: number;
    a_freq?: number;
    b_current?: number;
    b_voltage?: number;
    b_act_power?: number;
    b_aprt_power?: number;
    b_pf?: number;
    b_freq?: number;
    c_current?: number;
    c_voltage?: number;
    c_act_power?: number;
    c_aprt_power?: number;
    c_pf?: number;
    c_freq?: number;
    n_current?: number;
    total_current?: number;
    total_act_power?: number;
    total_aprt_power?: number;
  };
  config: {
    name?: string | null;
    ct_type?: string;
  };
}

export interface EM1Component extends Component {
  type: "em1";
  status: {
    current?: number;
    voltage?: number;
    act_power?: number;
    aprt_power?: number;
    pf?: number;
    freq?: number;
  };
  config: {
    name?: string | null;
    ct_type?: string;
    reverse?: boolean;
  };
}

export interface EMDataComponent extends Component {
  type: "emdata";
  status: {
    a_total_act_energy?: number;
    a_total_act_ret_energy?: number;
    b_total_act_energy?: number;
    b_total_act_ret_energy?: number;
    c_total_act_energy?: number;
    c_total_act_ret_energy?: number;
    total_act?: number;
    total_act_ret?: number;
  };
  config: Record<string, unknown>;
}

export interface EM1DataComponent extends Component {
  type: "em1data";
  status: {
    total_act_energy?: number;
    total_act_ret_energy?: number;
  };
  config: Record<string, unknown>;
}

export interface UpdateInfo {
  version?: string;
  build_id?: string;
  name?: string;
  desc?: string;
}

/** Summary entries rename desc to description, so this is not interchangeable
 * with UpdateInfo. */
export interface SummaryUpdateInfo {
  version: string;
  build_id: string | null;
  name: string | null;
  description: string | null;
}

export type DeviceSummary = Omit<
  Schemas["DeviceSummaryResponse"],
  "available_updates"
> & {
  available_updates: Record<string, SummaryUpdateInfo>;
};

export type FirmwareInfo = Omit<
  Schemas["FirmwareInfoResponse"],
  "available_updates"
> & {
  available_updates: Record<string, UpdateInfo>;
};

export type DeviceStatus = Omit<
  Schemas["DeviceStatusResponse"],
  "summary" | "firmware"
> & {
  summary: DeviceSummary;
  firmware: FirmwareInfo;
};

export type UpdateChannel = Schemas["UpdateChannel"];
export type UpdateSource = Schemas["DeviceUpdateResponse"]["source"];
export type BulkOperation = Schemas["BulkOperationRequest"]["operation"];

/** What the manager itself can serve for a local update, per channel. */
export type LocalFirmwareReleases =
  operations["ApiDevicesIpFirmwareReleasesGetFirmwareReleases"]["responses"][200]["content"]["application/json"];

export type ActionResult = Schemas["DeviceActionResponse"];
export type DeviceUpdateResult = Schemas["DeviceUpdateResponse"];
export type BulkOperationResult = Schemas["BulkOperationResultResponse"];
export type BulkApplyConfigResult = Schemas["BulkApplyConfigResponse"];
export type ComponentActionResult = Schemas["ComponentActionResultResponse"];

export type ScanRequest = NonNullable<
  operations["ApiDevicesScanScanDevices"]["parameters"]["query"]
>;

export type UpdateDeviceRequest = Schemas["UpdateDeviceRequest"];
export type BulkOperationRequest = Schemas["BulkOperationRequest"];
export type BulkExportConfigRequest = Schemas["BulkExportConfigRequest"];
export type BulkApplyConfigRequest = Schemas["BulkApplyConfigRequest"];

export type Credential = Schemas["CredentialResponse"];
export type CredentialCreateRequest = Schemas["CredentialCreateRequest"];

// --- Provisioning types ---

export type ProvisioningProfile = Schemas["ProvisioningProfileResponse"];
export type CreateProvisioningProfileRequest =
  Schemas["CreateProvisioningProfileRequest"];
export type UpdateProvisioningProfileRequest =
  Schemas["UpdateProvisioningProfileRequest"];
export type APDeviceInfo = Schemas["APDeviceInfoResponse"];
export type ProvisionStep = Schemas["ProvisionStepResponse"];
export type ProvisionResult = Schemas["ProvisionResultResponse"];
export type VerifyResult = Schemas["VerifyResultResponse"];
export type DetectDeviceRequest = Schemas["DetectDeviceAPIRequest"];
export type ProvisionDeviceRequest = Schemas["ProvisionDeviceAPIRequest"];
export type VerifyProvisionRequest = Schemas["VerifyProvisionRequest"];

// Type guards for components
export function isSwitchComponent(
  component: Component,
): component is SwitchComponent {
  return component.type === "switch";
}

export function isInputComponent(
  component: Component,
): component is InputComponent {
  return component.type === "input";
}

export function isCoverComponent(
  component: Component,
): component is CoverComponent {
  return component.type === "cover";
}

export function isSystemComponent(
  component: Component,
): component is SystemComponent {
  return component.type === "sys";
}

export function isCloudComponent(
  component: Component,
): component is CloudComponent {
  return component.type === "cloud";
}

export function isZigbeeComponent(
  component: Component,
): component is ZigbeeComponent {
  return component.type === "zigbee";
}

export function isBleComponent(
  component: Component,
): component is BleComponent {
  return component.type === "ble";
}

export function isEthernetComponent(
  component: Component,
): component is EthernetComponent {
  return component.type === "eth";
}

export function isBluetoothHomeComponent(
  component: Component,
): component is BluetoothHomeComponent {
  return component.type === "bthome";
}

export function isKnxComponent(
  component: Component,
): component is KnxComponent {
  return component.type === "knx";
}

export function isMqttComponent(
  component: Component,
): component is MqttComponent {
  return component.type === "mqtt";
}

export function isWifiComponent(
  component: Component,
): component is WifiComponent {
  return component.type === "wifi";
}

export function isWebSocketComponent(
  component: Component,
): component is WebSocketComponent {
  return component.type === "ws";
}

export function isEMComponent(component: Component): component is EMComponent {
  return component.type === "em";
}

export function isEM1Component(
  component: Component,
): component is EM1Component {
  return component.type === "em1";
}

export function isEMDataComponent(
  component: Component,
): component is EMDataComponent {
  return component.type === "emdata";
}

export function isEM1DataComponent(
  component: Component,
): component is EM1DataComponent {
  return component.type === "em1data";
}

export type {
  BackupSummary,
  BackupDetail,
  ComponentSnapshot,
  DeviceSnapshot,
  PaginatedBackups,
} from "@/lib/schemas/backups";

export type CreateBackupRequest = Schemas["CreateBackupRequest"];
export type RestoreBackupRequest = Schemas["RestoreBackupRequest"];

export type {
  ComponentRestoreResult,
  RestoreResult,
} from "@/lib/schemas/backups";

export type BackupSchedule = Schemas["BackupScheduleResponse"];
export type CreateBackupScheduleRequest =
  Schemas["CreateBackupScheduleRequest"];
export type UpdateBackupScheduleRequest =
  Schemas["UpdateBackupScheduleRequest"];
export type ScheduleRunResult = Schemas["ScheduleRunResultResponse"];
