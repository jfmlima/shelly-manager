import { useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertCircle } from "lucide-react";

import { OffsetPager } from "@/components/shared/offset-pager";
import { RestoreComponentPicker } from "@/components/shared/restore-parts";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { useBackup, useBackupsByModel } from "@/hooks/useBackups";
import { PAGE_SIZE } from "@/hooks/useOffsetPagination";
import { handleApiError } from "@/lib/api";
import type { Device } from "@/types/api";
import type { ActionFieldsProps, BulkActionParams } from "../../types";
import { BULK_ACTION_STYLES } from "../../types";

type RestoreFieldsProps = ActionFieldsProps<BulkActionParams["restore_backup"]>;

// A static address in one of these would be copied to every device.
const HIDDEN_TYPES = ["wifi", "eth"];

export function RestoreBackupConfig(props: RestoreFieldsProps) {
  const { t } = useTranslation();
  const { devices, params } = props;
  const model = commonModel(devices);

  if (!model) {
    return (
      <p className="text-sm text-destructive">
        {t("bulkActions.restore.oneModel")}
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <BackupList model={model} {...props} />
      {params.backupId !== null && (
        <RestoreOptions
          key={params.backupId}
          backupId={params.backupId}
          {...props}
        />
      )}
    </div>
  );
}

function BackupList({
  model,
  params,
  onParamsChange,
}: RestoreFieldsProps & { model: string }) {
  const { t } = useTranslation();
  const [offset, setOffset] = useState(0);
  const { data, isLoading, error } = useBackupsByModel(model, null, {
    limit: PAGE_SIZE,
    offset,
  });
  const backups = data?.items ?? [];
  const total = data?.total ?? 0;

  if (isLoading) {
    return (
      <p className="text-sm text-muted-foreground">
        {t("bulkActions.restore.loadingBackups")}
      </p>
    );
  }
  if (error) {
    return (
      <p className="text-sm text-destructive">
        {t("bulkActions.restore.loadBackupsFailed", {
          reason: handleApiError(error),
        })}
      </p>
    );
  }
  if (total === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        {t("bulkActions.restore.noBackups", { model })}
      </p>
    );
  }

  return (
    <div className="space-y-2">
      <label className="text-sm font-medium">
        {t("bulkActions.restore.backup")}
      </label>
      <p className="text-sm text-muted-foreground">
        {t("bulkActions.restore.pickBackup", { model })}
      </p>
      <div className="max-h-72 overflow-y-auto space-y-2">
        {backups.map((backup) => {
          const isPicked = backup.id === params.backupId;
          return (
            <div
              key={backup.id}
              className="flex items-center justify-between gap-3 p-3 border rounded-lg"
            >
              <div>
                <div className="text-sm font-medium">
                  {backup.device_name || backup.device_ip || "-"}
                </div>
                <div className="text-xs text-muted-foreground font-mono">
                  {backup.device_mac}
                </div>
                <div className="text-xs text-muted-foreground font-mono">
                  {backup.firmware_version ?? "-"}
                </div>
                <div className="text-xs text-muted-foreground">
                  {formatDate(backup.created_at)}, {backup.source}
                </div>
              </div>
              <Button
                variant="outline"
                size="sm"
                disabled={isPicked}
                onClick={() =>
                  onParamsChange({
                    ...params,
                    backupId: backup.id,
                    componentKeys: null,
                  })
                }
              >
                {isPicked
                  ? t("bulkActions.restore.selected")
                  : t("bulkActions.restore.select")}
              </Button>
            </div>
          );
        })}
      </div>
      {total > PAGE_SIZE && (
        <OffsetPager
          offset={offset}
          itemCount={backups.length}
          total={total}
          onOffsetChange={setOffset}
        />
      )}
    </div>
  );
}

function RestoreOptions({
  backupId,
  devices,
  params,
  onParamsChange,
}: RestoreFieldsProps & { backupId: number }) {
  const { t } = useTranslation();
  const { data: backup } = useBackup(backupId);
  const otherFirmware = devices.filter(
    (device) =>
      !!backup?.firmware_version &&
      !!device.firmware_version &&
      device.firmware_version !== backup.firmware_version,
  );

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <label className="text-sm font-medium">
          {t("bulkActions.componentSelection")}
        </label>
        <p className="text-sm text-muted-foreground">
          {t("bulkActions.restore.components", { id: backupId })}
        </p>
      </div>
      {otherFirmware.length > 0 && (
        <p className="text-sm text-amber-600">
          {t("bulkActions.restore.firmwareDiffers", {
            firmware: backup?.firmware_version,
            devices: otherFirmware
              .map((device) => device.device_name || device.ip)
              .join(", "),
          })}
        </p>
      )}
      <RestoreComponentPicker
        backupId={backupId}
        selected={params.componentKeys && new Set(params.componentKeys)}
        onSelectedChange={(selected) =>
          onParamsChange({ ...params, componentKeys: Array.from(selected) })
        }
        hiddenTypes={HIDDEN_TYPES}
      />
      <div className="flex items-center space-x-2">
        <Checkbox
          id="bulk-restore-reboot"
          checked={params.reboot}
          onCheckedChange={(checked) =>
            onParamsChange({ ...params, reboot: checked === true })
          }
        />
        <label htmlFor="bulk-restore-reboot" className="text-sm font-medium">
          {t("bulkActions.restore.reboot")}
        </label>
      </div>
      <div className={`space-y-4 ${BULK_ACTION_STYLES.warningBox}`}>
        <div className="flex items-center space-x-2">
          <AlertCircle className="h-5 w-5 text-destructive" />
          <span className="font-medium text-destructive">
            {t("bulkActions.warnings.restoreBackup")}
          </span>
        </div>
        <p className="text-sm text-muted-foreground">
          {t("bulkActions.warnings.restoreBackupDescription")}
        </p>
        <div className="flex items-center space-x-2">
          <Checkbox
            id="confirm-bulk-restore"
            checked={params.confirmed}
            onCheckedChange={(checked) =>
              onParamsChange({ ...params, confirmed: checked === true })
            }
          />
          <label htmlFor="confirm-bulk-restore" className="text-sm font-medium">
            {t("bulkActions.confirmRestoreBackup", { count: devices.length })}
          </label>
        </div>
      </div>
    </div>
  );
}

function commonModel(devices: Device[]): string | null {
  const [model, ...others] = new Set(devices.map((d) => d.device_type));
  return others.length === 0 && model ? model : null;
}

function formatDate(ts: number | null): string {
  return ts ? new Date(ts * 1000).toLocaleString() : "-";
}
