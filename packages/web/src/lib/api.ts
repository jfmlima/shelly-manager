import axios from "axios";
import { z } from "zod";
import type {
  Device,
  DeviceStatus,
  ActionResult,
  BulkApplyConfigRequest,
  BulkApplyConfigResult,
  BulkExportConfigRequest,
  BulkOperation,
  BulkOperationRequest,
  BulkOperationResult,
  DetectDeviceRequest,
  DeviceUpdateResult,
  ProvisionDeviceRequest,
  UpdateDeviceRequest,
  VerifyProvisionRequest,
  ScanRequest,
  ComponentActionResult,
  Credential,
  CredentialCreateRequest,
  ProvisioningProfile,
  CreateProvisioningProfileRequest,
  UpdateProvisioningProfileRequest,
  APDeviceInfo,
  ProvisionResult,
  VerifyResult,
  PaginatedBackups,
  BackupDetail,
  CreateBackupRequest,
  RestoreBackupRequest,
  BulkRestoreBackupRequest,
  RestoreResult,
  BackupSchedule,
  CreateBackupScheduleRequest,
  UpdateBackupScheduleRequest,
  ScheduleRunResult,
  UpdateChannel,
  UpdateSource,
  LocalFirmwareReleases,
} from "@/types/api";
import { loadAppSettings } from "./settings";
import { clearToken, getStoredToken } from "./auth";
import { parseResponse } from "./schemas/parse";
import {
  backupDetailSchema,
  paginatedBackupsSchema,
  restoreResultSchema,
} from "./schemas/backups";
import { componentTypeVocabularySchema } from "./schemas/component-types";
import type { ComponentTypeVocabulary } from "./schemas/component-types";

declare global {
  interface Window {
    _env_?: {
      VITE_BASE_API_URL?: string;
    };
  }
}

const API_URL_STORAGE_KEY = "shelly-manager-api-url";

// Only the production container rewrites config.js; the dev server's is fixed.
export const getDefaultApiBaseUrl = (): string =>
  (import.meta.env.DEV && import.meta.env.VITE_BASE_API_URL) ||
  window._env_?.VITE_BASE_API_URL ||
  import.meta.env.VITE_BASE_API_URL ||
  "http://localhost:8000";

export const getStoredApiUrl = (): string | null =>
  localStorage.getItem(API_URL_STORAGE_KEY);

export const storeApiUrl = (url: string): void =>
  localStorage.setItem(API_URL_STORAGE_KEY, url);

export const clearStoredApiUrl = (): void =>
  localStorage.removeItem(API_URL_STORAGE_KEY);

export const getApiBaseUrl = (): string =>
  getStoredApiUrl() || getDefaultApiBaseUrl();

const baseURL = getApiBaseUrl();

export const getBulkOperationTimeout = (deviceCount: number): number => {
  const baseTimeout = 30000;
  const perDeviceTimeout = 5000;
  const maxTimeout = 300000;

  return Math.min(baseTimeout + deviceCount * perDeviceTimeout, maxTimeout);
};

// Local updates run sequentially server-side and the first device of an app
// may wait on the bundle download, so the window starts where the
// single-device local timeout ends.
export const getBulkLocalUpdateTimeout = (deviceCount: number): number => {
  const baseTimeout = 120000;
  const perDeviceTimeout = 15000;
  const maxTimeout = 600000;

  return Math.min(baseTimeout + deviceCount * perDeviceTimeout, maxTimeout);
};

export const getBulkRestoreTimeout = (deviceCount: number): number => {
  const baseTimeout = 120000;
  const perDeviceTimeout = 5000;
  const maxTimeout = 300000;

  return Math.min(baseTimeout + deviceCount * perDeviceTimeout, maxTimeout);
};

export const apiClient = axios.create({
  baseURL: `${baseURL}/api`,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 30000,
  paramsSerializer: (params) => {
    const searchParams = new URLSearchParams();
    for (const key in params) {
      const val = params[key];
      if (Array.isArray(val)) {
        val.forEach((v) => searchParams.append(key, v));
      } else if (val !== undefined && val !== null) {
        searchParams.append(key, val.toString());
      }
    }
    return searchParams.toString();
  },
});

export const validateApiUrl = (
  url: string,
): { valid: boolean; error?: string } => {
  if (!url || typeof url !== "string") {
    return { valid: false, error: "URL is required" };
  }

  const cleanUrl = url.replace(/\/+$/, "");

  try {
    const parsedUrl = new URL(cleanUrl);

    if (!["http:", "https:"].includes(parsedUrl.protocol)) {
      return { valid: false, error: "URL must use HTTP or HTTPS protocol" };
    }

    if (!parsedUrl.hostname) {
      return { valid: false, error: "URL must have a valid hostname" };
    }

    if (parsedUrl.pathname && parsedUrl.pathname !== "/") {
      return {
        valid: false,
        error:
          "API URL should not include a path (e.g., use http://host:8000, not http://host:8000/api)",
      };
    }

    return { valid: true };
  } catch (error) {
    return {
      valid: false,
      error: error instanceof Error ? error.message : "Invalid URL format",
    };
  }
};

apiClient.interceptors.request.use(
  (config) => {
    console.log(`API Request: ${config.method?.toUpperCase()} ${config.url}`);
    const token = getStoredToken();
    if (token && !config.headers.Authorization) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    console.error("API Request Error:", error);
    return Promise.reject(error);
  },
);

apiClient.interceptors.response.use(
  (response) => {
    console.log(`API Response: ${response.status} ${response.config.url}`);
    return response;
  },
  (error) => {
    console.error("API Response Error:", error.response?.data || error.message);
    // Only the manager's auth guard sends WWW-Authenticate: Bearer. A device's
    // own 401 (a password-protected device with missing/wrong stored
    // credentials) does not, and must not clear the session or bounce to login.
    const isManagerAuth = String(
      error.response?.headers?.["www-authenticate"] ?? "",
    )
      .toLowerCase()
      .includes("bearer");
    // The login form's own token check 401s on a wrong token - that's
    // expected and handled inline, not a session being kicked out.
    const isAuthVerify = error.config?.url?.includes("/auth/verify");
    if (error.response?.status === 401 && isManagerAuth && !isAuthVerify) {
      clearToken();
      window.dispatchEvent(new Event("auth:unauthorized"));
    }
    return Promise.reject(error);
  },
);

export const authApi = {
  getConfig: async (): Promise<{ enabled: boolean }> => {
    const response = await apiClient.get("/auth/config");
    return response.data;
  },
  verify: async (token: string): Promise<{ valid: boolean }> => {
    const response = await apiClient.get("/auth/verify", {
      headers: { Authorization: `Bearer ${token}` },
    });
    return response.data;
  },
};

export const deviceApi = {
  scanDevices: async (params: ScanRequest): Promise<Device[]> => {
    const settings = loadAppSettings();
    const response = await apiClient.get("/devices/scan", {
      params,
      // Use configured timeout for the overall request
      timeout: settings.scanRequestTimeout,
    });
    return response.data;
  },

  getDeviceStatus: async (ip: string): Promise<DeviceStatus> => {
    const response = await apiClient.get(`/devices/${ip}/status`);
    return response.data;
  },

  getFirmwareReleases: async (ip: string): Promise<LocalFirmwareReleases> => {
    const response = await apiClient.get(`/devices/${ip}/firmware-releases`);
    return response.data;
  },

  updateDevice: async (
    ip: string,
    channel: UpdateChannel = "stable",
    source: UpdateSource = "internet",
  ): Promise<DeviceUpdateResult> => {
    const response = await apiClient.post(
      `/devices/${ip}/update`,
      { channel, source } satisfies UpdateDeviceRequest,
      source === "local" ? { timeout: 120000 } : undefined,
    );
    return response.data;
  },

  bulkExecuteOperation: async (
    deviceIps: string[],
    operation: BulkOperation,
    parameters: Pick<BulkOperationRequest, "channel" | "source"> = {},
  ): Promise<BulkOperationResult[]> => {
    const timeout =
      operation === "update" && parameters.source === "local"
        ? getBulkLocalUpdateTimeout(deviceIps.length)
        : getBulkOperationTimeout(deviceIps.length);
    const response = await apiClient.post(
      "/devices/bulk",
      {
        device_ips: deviceIps,
        operation,
        ...parameters,
      } satisfies BulkOperationRequest,
      { timeout },
    );
    return response.data;
  },

  rebootDevice: async (ip: string): Promise<ActionResult> => {
    const response = await apiClient.post(`/devices/${ip}/reboot`);
    return response.data;
  },

  factoryResetDevice: async (ip: string): Promise<ActionResult> => {
    const results = await deviceApi.bulkExecuteOperation([ip], "factory_reset");
    return results[0];
  },

  executeComponentAction: async (
    ip: string,
    componentKey: string,
    action: string,
    parameters: Record<string, unknown> = {},
  ): Promise<ComponentActionResult> => {
    const response = await apiClient.post(
      `/devices/${ip}/components/${componentKey}/actions/${action}`,
      parameters,
    );
    return response.data;
  },

  bulkExportConfig: async (
    deviceIps: string[],
    componentTypes: string[],
  ): Promise<Record<string, unknown>> => {
    const timeout = getBulkOperationTimeout(deviceIps.length);
    const response = await apiClient.post(
      "/devices/bulk/config/export",
      {
        device_ips: deviceIps,
        component_types: componentTypes,
      } satisfies BulkExportConfigRequest,
      { timeout },
    );
    return response.data;
  },

  bulkApplyConfig: async (
    deviceIps: string[],
    componentType: string,
    config: Record<string, unknown>,
  ): Promise<BulkApplyConfigResult[]> => {
    const timeout = getBulkOperationTimeout(deviceIps.length);
    const response = await apiClient.post(
      "/devices/bulk/config/apply",
      {
        device_ips: deviceIps,
        component_type: componentType,
        config: config,
      } satisfies BulkApplyConfigRequest,
      { timeout },
    );
    return response.data;
  },
};

export const credentialsApi = {
  listCredentials: async (): Promise<Credential[]> => {
    const response = await apiClient.get("/credentials");
    return response.data;
  },

  setCredential: async (data: CredentialCreateRequest): Promise<Credential> => {
    const response = await apiClient.post("/credentials", data);
    return response.data;
  },

  deleteCredential: async (mac: string): Promise<void> => {
    await apiClient.delete(`/credentials/${mac}`);
  },
};

export const provisioningApi = {
  listProfiles: async (): Promise<ProvisioningProfile[]> => {
    const response = await apiClient.get("/provisioning/profiles");
    return response.data;
  },

  createProfile: async (
    data: CreateProvisioningProfileRequest,
  ): Promise<ProvisioningProfile> => {
    const response = await apiClient.post("/provisioning/profiles", data);
    return response.data;
  },

  updateProfile: async (
    id: number,
    data: UpdateProvisioningProfileRequest,
  ): Promise<ProvisioningProfile> => {
    const response = await apiClient.put(`/provisioning/profiles/${id}`, data);
    return response.data;
  },

  deleteProfile: async (id: number): Promise<void> => {
    await apiClient.delete(`/provisioning/profiles/${id}`);
  },

  setDefaultProfile: async (id: number): Promise<ProvisioningProfile> => {
    const response = await apiClient.post(
      `/provisioning/profiles/${id}/set-default`,
    );
    return response.data;
  },

  detectDevice: async (deviceIp: string): Promise<APDeviceInfo> => {
    const response = await apiClient.post("/provisioning/detect", {
      device_ip: deviceIp,
    } satisfies DetectDeviceRequest);
    return response.data;
  },

  provisionDevice: async (
    deviceIp: string,
    profileId?: number | null,
  ): Promise<ProvisionResult> => {
    const response = await apiClient.post(
      "/provisioning/provision",
      {
        device_ip: deviceIp,
        profile_id: profileId,
      } satisfies ProvisionDeviceRequest,
      { timeout: 60000 },
    );
    return response.data;
  },

  verifyProvision: async (
    deviceMac: string,
    scanTargets: string[],
    timeout: number = 30,
  ): Promise<VerifyResult> => {
    const response = await apiClient.post(
      "/provisioning/verify",
      {
        device_mac: deviceMac,
        scan_targets: scanTargets,
        timeout,
      } satisfies VerifyProvisionRequest,
      { timeout: timeout * 1000 + 10000 },
    );
    return response.data;
  },
};

export const backupApi = {
  listBackups: async (params?: {
    deviceMac?: string;
    deviceType?: string;
    excludeMac?: string;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedBackups> => {
    const response = await apiClient.get("/backups", {
      params: {
        ...(params?.deviceMac ? { device_mac: params.deviceMac } : {}),
        ...(params?.deviceType ? { device_type: params.deviceType } : {}),
        ...(params?.excludeMac ? { exclude_mac: params.excludeMac } : {}),
        ...(params?.limit !== undefined ? { limit: params.limit } : {}),
        ...(params?.offset !== undefined ? { offset: params.offset } : {}),
      },
    });
    return parseResponse(paginatedBackupsSchema, response.data, "GET /backups");
  },

  getBackup: async (backupId: number): Promise<BackupDetail> => {
    const response = await apiClient.get(`/backups/${backupId}`);
    return parseResponse(
      backupDetailSchema,
      response.data,
      `GET /backups/${backupId}`,
    );
  },

  createBackup: async (data: CreateBackupRequest): Promise<BackupDetail> => {
    const response = await apiClient.post("/backups", data, { timeout: 60000 });
    return parseResponse(backupDetailSchema, response.data, "POST /backups");
  },

  restoreBackup: async (
    backupId: number,
    data: RestoreBackupRequest,
  ): Promise<RestoreResult> => {
    const response = await apiClient.post(
      `/backups/${backupId}/restore`,
      data,
      {
        timeout: 60000,
      },
    );
    return parseResponse(
      restoreResultSchema,
      response.data,
      `POST /backups/${backupId}/restore`,
    );
  },

  bulkRestoreBackup: async (
    backupId: number,
    data: BulkRestoreBackupRequest,
  ): Promise<RestoreResult[]> => {
    const response = await apiClient.post(
      `/backups/${backupId}/restore/bulk`,
      data,
      { timeout: getBulkRestoreTimeout(data.device_ips.length) },
    );
    return parseResponse(
      z.array(restoreResultSchema),
      response.data,
      `POST /backups/${backupId}/restore/bulk`,
    );
  },

  deleteBackup: async (backupId: number): Promise<void> => {
    await apiClient.delete(`/backups/${backupId}`);
  },
};

export const backupScheduleApi = {
  listSchedules: async (): Promise<BackupSchedule[]> => {
    const response = await apiClient.get("/backup-schedules");
    return response.data;
  },

  createSchedule: async (
    data: CreateBackupScheduleRequest,
  ): Promise<BackupSchedule> => {
    const response = await apiClient.post("/backup-schedules", data);
    return response.data;
  },

  updateSchedule: async (
    id: number,
    data: UpdateBackupScheduleRequest,
  ): Promise<BackupSchedule> => {
    const response = await apiClient.put(`/backup-schedules/${id}`, data);
    return response.data;
  },

  deleteSchedule: async (id: number): Promise<void> => {
    await apiClient.delete(`/backup-schedules/${id}`);
  },

  setEnabled: async (id: number, enabled: boolean): Promise<BackupSchedule> => {
    const action = enabled ? "enable" : "disable";
    const response = await apiClient.post(`/backup-schedules/${id}/${action}`);
    return response.data;
  },

  runSchedule: async (id: number): Promise<ScheduleRunResult> => {
    const response = await apiClient.post(
      `/backup-schedules/${id}/run`,
      undefined,
      { timeout: 120000 },
    );
    return response.data;
  },
};

export const metadataApi = {
  getComponentTypes: async (): Promise<ComponentTypeVocabulary> => {
    const response = await apiClient.get("/metadata/component-types");
    return parseResponse(
      componentTypeVocabularySchema,
      response.data,
      "GET /metadata/component-types",
    );
  },
};

export const healthApi = {
  check: async (baseUrl: string): Promise<{ status?: string }> => {
    const sanitizedUrl = baseUrl.replace(/\/+$/, "");
    const response = await axios.get(`${sanitizedUrl}/api/health`, {
      headers: { "Content-Type": "application/json" },
      timeout: 5000,
    });
    // Axios leaves an unparseable body as a string rather than throwing, so a
    // server answering 200 with a login page would otherwise read as healthy.
    if (
      typeof response.data !== "object" ||
      response.data === null ||
      Array.isArray(response.data)
    ) {
      throw new Error("the response was not a health payload");
    }
    return response.data;
  },
};

export const describeConnectionFailure = (error: unknown): string => {
  if (axios.isAxiosError(error) && error.response) {
    return `HTTP ${error.response.status}: ${error.response.statusText}`;
  }
  return `Connection failed: ${handleApiError(error)}`;
};

export const handleApiError = (error: unknown): string => {
  if (typeof error === "object" && error !== null) {
    const errorObj = error as Record<string, unknown>;

    if (
      errorObj.response &&
      typeof errorObj.response === "object" &&
      errorObj.response !== null
    ) {
      const response = errorObj.response as Record<string, unknown>;
      if (
        response.data &&
        typeof response.data === "object" &&
        response.data !== null
      ) {
        const data = response.data as Record<string, unknown>;
        if (typeof data.message === "string") {
          const reasons = validationReasons(data.errors);
          return reasons ? `${data.message}: ${reasons}` : data.message;
        }
        if (typeof data.error === "string") {
          return data.error;
        }
      }
    }

    if (typeof errorObj.message === "string") {
      return errorObj.message;
    }
  }

  return "An unexpected error occurred";
};

// A validation reply lists one entry per rejected field: a message and, for
// most of them, the field's key.
const validationReasons = (errors: unknown): string => {
  if (!Array.isArray(errors)) {
    return "";
  }
  return errors
    .map((entry: unknown) => {
      if (typeof entry !== "object" || entry === null) {
        return "";
      }
      const { key, message } = entry as Record<string, unknown>;
      if (typeof message !== "string") {
        return "";
      }
      return typeof key === "string" ? `${key}: ${message}` : message;
    })
    .filter(Boolean)
    .join("; ");
};
