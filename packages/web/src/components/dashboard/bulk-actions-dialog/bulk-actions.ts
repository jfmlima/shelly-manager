import type { ComponentType } from "react";
import { AlertCircle, Download, Power, RotateCcw, Upload } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { validateConfiguration } from "@/components/shared/configuration/use-configuration";
import { backupApi, deviceApi } from "@/lib/api";
import type { RestoreResult } from "@/types/api";

import {
  ApplyConfigConfig,
  ExportConfigConfig,
  FactoryResetConfig,
  RebootActionConfig,
  RestoreBackupConfig,
  UpdateActionConfig,
} from "./components/action-configurations";
import type {
  ActionFieldsProps,
  BulkActionOutcome,
  BulkActionParams,
  BulkActionResults,
  BulkActionType,
  BulkRestoreResult,
} from "./types";

interface BulkActionDefinition<P> {
  titleKey: string;
  descriptionKey: string;
  icon: LucideIcon;
  isDangerous: boolean;
  initialParams: P;
  Fields: ComponentType<ActionFieldsProps<P>>;
  isReady: (params: P) => boolean;
  msPerDevice: (params: P) => number;
  run: (deviceIps: string[], params: P) => Promise<BulkActionOutcome>;
  successKey: string;
  // Without it, the success message is shown even when devices failed.
  partialKey?: string;
}

const DEFAULT_MS_PER_DEVICE = 3000;

// Local updates run sequentially on the server and may wait on a firmware
// download, so the default estimate would fill the bar in seconds.
const LOCAL_UPDATE_MS_PER_DEVICE = 20000;

// Devices are restored concurrently, so this only scales the bar: a few
// seconds for two devices, and under half a minute for ten.
const RESTORE_MS_PER_DEVICE = 1500;

export const BULK_ACTIONS: {
  [K in BulkActionType]: BulkActionDefinition<BulkActionParams[K]>;
} = {
  update: {
    titleKey: "bulkActions.updateFirmware",
    descriptionKey: "bulkActions.descriptions.updateFirmware",
    icon: Download,
    isDangerous: false,
    initialParams: { channel: "stable", source: "internet" },
    Fields: UpdateActionConfig,
    isReady: () => true,
    msPerDevice: ({ source }) =>
      source === "local" ? LOCAL_UPDATE_MS_PER_DEVICE : DEFAULT_MS_PER_DEVICE,
    run: async (deviceIps, { channel, source }) =>
      countResults(
        await deviceApi.bulkExecuteOperation(deviceIps, "update", {
          channel,
          source,
        }),
      ),
    successKey: "bulkActions.messages.updateSuccess",
    partialKey: "bulkActions.messages.updatePartial",
  },
  reboot: {
    titleKey: "bulkActions.rebootDevices",
    descriptionKey: "bulkActions.descriptions.rebootDevices",
    icon: Power,
    isDangerous: false,
    initialParams: {},
    Fields: RebootActionConfig,
    isReady: () => true,
    msPerDevice: () => DEFAULT_MS_PER_DEVICE,
    run: async (deviceIps) =>
      countResults(await deviceApi.bulkExecuteOperation(deviceIps, "reboot")),
    successKey: "bulkActions.messages.rebootSuccess",
    partialKey: "bulkActions.messages.rebootPartial",
  },
  factory_reset: {
    titleKey: "bulkActions.factoryReset",
    descriptionKey: "bulkActions.descriptions.factoryReset",
    icon: AlertCircle,
    isDangerous: true,
    initialParams: { confirmed: false },
    Fields: FactoryResetConfig,
    isReady: ({ confirmed }) => confirmed,
    msPerDevice: () => DEFAULT_MS_PER_DEVICE,
    run: async (deviceIps) =>
      countResults(
        await deviceApi.bulkExecuteOperation(deviceIps, "factory_reset"),
      ),
    successKey: "bulkActions.messages.factoryResetSuccess",
    partialKey: "bulkActions.messages.factoryResetPartial",
  },
  export_config: {
    titleKey: "bulkActions.exportConfigurations",
    descriptionKey: "bulkActions.descriptions.exportConfigurations",
    icon: Upload,
    isDangerous: false,
    initialParams: { componentTypes: [] },
    Fields: ExportConfigConfig,
    isReady: ({ componentTypes }) => componentTypes.length > 0,
    msPerDevice: () => DEFAULT_MS_PER_DEVICE,
    run: async (deviceIps, { componentTypes }) => {
      const result = await deviceApi.bulkExportConfig(
        deviceIps,
        componentTypes,
      );
      downloadJson(
        result,
        `shelly-config-export-${new Date().toISOString().split("T")[0]}.json`,
      );
      const exported = Object.keys(result.devices || {}).length;
      return {
        total: deviceIps.length,
        completed: exported,
        failed: deviceIps.length - exported,
        results: [],
      };
    },
    successKey: "bulkActions.messages.exportSuccess",
    partialKey: "bulkActions.messages.exportPartial",
  },
  apply_config: {
    titleKey: "bulkActions.applyConfiguration",
    descriptionKey: "bulkActions.descriptions.applyConfiguration",
    icon: Download,
    isDangerous: false,
    initialParams: { componentType: "", configurationJson: "" },
    Fields: ApplyConfigConfig,
    isReady: ({ componentType, configurationJson }) =>
      componentType !== "" &&
      configurationJson.trim() !== "" &&
      validateConfiguration(configurationJson, componentType).validationResult
        .isValid,
    msPerDevice: () => DEFAULT_MS_PER_DEVICE,
    run: async (deviceIps, { componentType, configurationJson }) =>
      countResults(
        await deviceApi.bulkApplyConfig(
          deviceIps,
          componentType,
          JSON.parse(configurationJson),
        ),
      ),
    successKey: "bulkActions.messages.applySuccess",
    partialKey: "bulkActions.messages.applyPartial",
  },
  restore_backup: {
    titleKey: "bulkActions.restoreBackup",
    descriptionKey: "bulkActions.descriptions.restoreBackup",
    icon: RotateCcw,
    isDangerous: true,
    initialParams: {
      backupId: null,
      componentKeys: null,
      reboot: false,
      confirmed: false,
    },
    Fields: RestoreBackupConfig,
    isReady: ({ backupId, componentKeys, confirmed }) =>
      confirmed && backupId !== null && !!componentKeys?.length,
    msPerDevice: () => RESTORE_MS_PER_DEVICE,
    run: async (deviceIps, { backupId, componentKeys, reboot }) => {
      if (backupId === null || componentKeys === null) {
        throw new Error("No backup selected");
      }
      const results = await backupApi.bulkRestoreBackup(backupId, {
        device_ips: deviceIps,
        component_keys: componentKeys,
        reboot,
      });
      return countResults(
        results.map((result) => toBulkRestoreResult(result, reboot)),
      );
    },
    successKey: "bulkActions.messages.restoreSuccess",
    partialKey: "bulkActions.messages.restorePartial",
  },
};

export const BULK_ACTION_TYPES = Object.keys(BULK_ACTIONS) as BulkActionType[];

export const INITIAL_BULK_ACTION_PARAMS: BulkActionParams = {
  update: BULK_ACTIONS.update.initialParams,
  reboot: BULK_ACTIONS.reboot.initialParams,
  factory_reset: BULK_ACTIONS.factory_reset.initialParams,
  export_config: BULK_ACTIONS.export_config.initialParams,
  apply_config: BULK_ACTIONS.apply_config.initialParams,
  restore_backup: BULK_ACTIONS.restore_backup.initialParams,
};

function countResults(results: BulkActionResults): BulkActionOutcome {
  const completed = results.filter((result) => result.success).length;
  return {
    total: results.length,
    completed,
    failed: results.length - completed,
    results,
  };
}

function toBulkRestoreResult(
  result: RestoreResult,
  reboot: boolean,
): BulkRestoreResult {
  return {
    ip: result.device_ip,
    success: result.success,
    message:
      result.total > 0
        ? `${result.succeeded} ok, ${result.failed} failed, ${result.skipped} skipped`
        : undefined,
    error: result.success ? undefined : (result.message ?? undefined),
    rebootSkipped: reboot && !result.success,
    components: result.components,
  };
}

function downloadJson(data: unknown, filename: string) {
  const blob = new Blob([JSON.stringify(data, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
