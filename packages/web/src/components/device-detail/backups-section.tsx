import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Save, RotateCcw, Trash2, Copy } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardDescription,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { handleApiError } from "@/lib/api";
import {
  useBackups,
  useBackupsByModel,
  useCreateBackup,
  useDeleteBackup,
  useRestoreBackup,
} from "@/hooks/useBackups";
import { PAGE_SIZE, useRewindEmptyPage } from "@/hooks/useOffsetPagination";
import { OffsetPager } from "@/components/shared/offset-pager";
import {
  RestoreComponentPicker,
  RestoreComponentResults,
  RestoreConfirmation,
} from "@/components/shared/restore-parts";
import type { BackupSummary, RestoreResult } from "@/types/api";

interface BackupsSectionProps {
  deviceIp: string;
  deviceMac: string | null;
  deviceName: string | null;
  deviceType: string | null;
  firmwareVersion: string | null;
}

export function BackupsSection({
  deviceIp,
  deviceMac,
  deviceName,
  deviceType,
  firmwareVersion,
}: BackupsSectionProps) {
  const [offset, setOffset] = useState(0);
  const {
    data: backups,
    isLoading,
    isSuccess,
    error,
  } = useBackups(deviceMac, {
    limit: PAGE_SIZE,
    offset,
  });
  const createBackup = useCreateBackup();
  const [restoreTarget, setRestoreTarget] = useState<BackupSummary | null>(
    null,
  );
  const [cloneOpen, setCloneOpen] = useState(false);

  const items = backups?.items ?? [];
  const total = backups?.total ?? 0;

  // A device switch should start from the first page, not inherit the old one.
  const [renderedMac, setRenderedMac] = useState(deviceMac);
  if (renderedMac !== deviceMac) {
    setRenderedMac(deviceMac);
    setOffset(0);
  }

  useRewindEmptyPage(isSuccess, items.length, offset, setOffset);

  const formatDate = (ts: number | null) =>
    ts ? new Date(ts * 1000).toLocaleString() : "-";

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <div>
          <CardTitle>Configuration Backups</CardTitle>
          <CardDescription>
            Snapshot this device's configuration and restore it later.
          </CardDescription>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setCloneOpen(true)}>
            <Copy className="h-4 w-4 mr-2" />
            Restore from another device
          </Button>
          <Button
            onClick={() => createBackup.mutate({ deviceIp, name: undefined })}
            disabled={createBackup.isPending}
          >
            <Save className="h-4 w-4 mr-2" />
            {createBackup.isPending ? "Backing up..." : "Create backup"}
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        {!deviceMac ? (
          <p className="text-sm text-muted-foreground">
            Device MAC unavailable; backups cannot be listed.
          </p>
        ) : isLoading ? (
          <p className="text-sm text-muted-foreground">Loading backups...</p>
        ) : (
          <>
            {error && (
              <p className="text-sm text-destructive pb-2">
                Failed to load backups: {handleApiError(error)}
              </p>
            )}
            {!error && total === 0 && (
              <p className="text-sm text-muted-foreground">No backups yet.</p>
            )}
            {items.length > 0 && (
              <>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>ID</TableHead>
                      <TableHead>Created</TableHead>
                      <TableHead>Firmware</TableHead>
                      <TableHead>Source</TableHead>
                      <TableHead className="text-right">Actions</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {items.map((backup) => (
                      <BackupRow
                        key={backup.id}
                        backup={backup}
                        formatDate={formatDate}
                        onRestore={() => setRestoreTarget(backup)}
                      />
                    ))}
                  </TableBody>
                </Table>
                {total > PAGE_SIZE && (
                  <OffsetPager
                    offset={offset}
                    itemCount={items.length}
                    total={total}
                    onOffsetChange={setOffset}
                  />
                )}
              </>
            )}
          </>
        )}
      </CardContent>

      {restoreTarget && (
        <RestoreDialog
          backup={restoreTarget}
          deviceIp={deviceIp}
          deviceName={deviceName}
          onClose={() => setRestoreTarget(null)}
        />
      )}

      {cloneOpen && (
        <RestoreFromDeviceDialog
          deviceIp={deviceIp}
          deviceMac={deviceMac}
          deviceName={deviceName}
          deviceType={deviceType}
          firmwareVersion={firmwareVersion}
          formatDate={formatDate}
          onClose={() => setCloneOpen(false)}
        />
      )}
    </Card>
  );
}

function BackupRow({
  backup,
  formatDate,
  onRestore,
}: {
  backup: BackupSummary;
  formatDate: (ts: number | null) => string;
  onRestore: () => void;
}) {
  const deleteBackup = useDeleteBackup();
  return (
    <TableRow>
      <TableCell>#{backup.id}</TableCell>
      <TableCell>{formatDate(backup.created_at)}</TableCell>
      <TableCell>{backup.firmware_version ?? "-"}</TableCell>
      <TableCell>{backup.source}</TableCell>
      <TableCell className="text-right space-x-2">
        <Button variant="outline" size="sm" onClick={onRestore}>
          <RotateCcw className="h-4 w-4 mr-1" />
          Restore
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={() => deleteBackup.mutate(backup.id)}
          disabled={deleteBackup.isPending}
        >
          <Trash2 className="h-4 w-4" />
        </Button>
      </TableCell>
    </TableRow>
  );
}

function RestoreFromDeviceDialog({
  deviceIp,
  deviceMac,
  deviceName,
  deviceType,
  firmwareVersion,
  formatDate,
  onClose,
}: {
  deviceIp: string;
  deviceMac: string | null;
  deviceName: string | null;
  deviceType: string | null;
  firmwareVersion: string | null;
  formatDate: (ts: number | null) => string;
  onClose: () => void;
}) {
  const [offset, setOffset] = useState(0);
  const { data, isLoading, error } = useBackupsByModel(deviceType, deviceMac, {
    limit: PAGE_SIZE,
    offset,
  });
  const [picked, setPicked] = useState<BackupSummary | null>(null);

  const others = data?.items ?? [];
  const total = data?.total ?? 0;

  if (picked) {
    return (
      <RestoreDialog
        backup={picked}
        deviceIp={deviceIp}
        deviceName={deviceName}
        clone={{ targetFirmware: firmwareVersion }}
        onClose={onClose}
      />
    );
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>Restore from another device</DialogTitle>
          <DialogDescription>
            Pick a backup of another device of the same model to apply to{" "}
            {deviceName || deviceIp}.
          </DialogDescription>
        </DialogHeader>

        {!deviceType ? (
          <p className="text-sm text-muted-foreground">
            This device did not report its model, so backups of the same model
            cannot be listed.
          </p>
        ) : isLoading ? (
          <p className="text-sm text-muted-foreground">Loading backups...</p>
        ) : error ? (
          <p className="text-sm text-destructive">
            Failed to load backups: {handleApiError(error)}
          </p>
        ) : others.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No backups from other devices of this model.
          </p>
        ) : (
          <>
            <div className="max-h-96 overflow-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Device</TableHead>
                    <TableHead>MAC</TableHead>
                    <TableHead>Firmware</TableHead>
                    <TableHead>Created</TableHead>
                    <TableHead>Source</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {others.map((backup) => (
                    <TableRow key={backup.id}>
                      <TableCell>
                        {backup.device_name || backup.device_ip || "-"}
                      </TableCell>
                      <TableCell className="font-mono text-xs">
                        {backup.device_mac}
                      </TableCell>
                      <TableCell>{backup.firmware_version ?? "-"}</TableCell>
                      <TableCell>{formatDate(backup.created_at)}</TableCell>
                      <TableCell>{backup.source}</TableCell>
                      <TableCell className="text-right">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setPicked(backup)}
                        >
                          Select
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            {total > PAGE_SIZE && (
              <OffsetPager
                offset={offset}
                itemCount={others.length}
                total={total}
                onOffsetChange={setOffset}
              />
            )}
          </>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function RestoreDialog({
  backup,
  deviceIp,
  deviceName,
  clone,
  onClose,
}: {
  backup: BackupSummary;
  deviceIp: string;
  deviceName: string | null;
  clone?: { targetFirmware: string | null };
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const restore = useRestoreBackup();
  const [selected, setSelected] = useState<Set<string> | null>(null);
  const [reboot, setReboot] = useState(false);
  const [keepIdentity, setKeepIdentity] = useState(true);
  const [confirmed, setConfirmed] = useState(false);

  const firmwareDiffers =
    !!clone &&
    !!backup.firmware_version &&
    !!clone.targetFirmware &&
    backup.firmware_version !== clone.targetFirmware;

  const handleRestore = () => {
    restore.mutate(
      {
        backupId: backup.id,
        data: {
          device_ip: deviceIp,
          component_keys: Array.from(selected ?? []),
          reboot,
          ...(clone
            ? { allow_mac_mismatch: true, keep_target_identity: keepIdentity }
            : {}),
        },
      },
      {
        onSuccess: (result) => {
          if (result.success) onClose();
        },
      },
    );
  };

  if (restore.data?.success === false) {
    return (
      <Dialog open onOpenChange={(open) => !open && onClose()}>
        <DialogContent className="sm:max-w-2xl">
          <RestoreResultView
            backupId={backup.id}
            result={restore.data}
            rebootRequested={restore.variables?.data.reboot === true}
            onClose={onClose}
          />
        </DialogContent>
      </Dialog>
    );
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Restore backup #{backup.id}</DialogTitle>
          <DialogDescription>
            {clone && (
              <>
                This backup comes from another device,{" "}
                {backup.device_name || backup.device_mac}.{" "}
              </>
            )}
            Select which components to restore onto {deviceName || deviceIp}.
            Network components are unchecked by default to avoid losing
            connectivity.
          </DialogDescription>
        </DialogHeader>

        {firmwareDiffers && (
          <p className="text-sm text-amber-600">
            The backup was taken on firmware {backup.firmware_version} and this
            device runs {clone?.targetFirmware}. Either firmware may reject
            settings the other does not know; the result shows this per
            component.
          </p>
        )}

        <RestoreComponentPicker
          backupId={backup.id}
          selected={selected}
          onSelectedChange={setSelected}
        />

        {clone && (
          <div className="flex items-center gap-2 pt-2">
            <Checkbox
              id="restore-keep-identity"
              checked={keepIdentity}
              onCheckedChange={(v) => setKeepIdentity(v === true)}
            />
            <Label htmlFor="restore-keep-identity" className="font-normal">
              Keep this device's name, MQTT ids and KNX address
            </Label>
          </div>
        )}

        <div className="flex items-center gap-2 pt-2">
          <Checkbox
            id="restore-reboot"
            checked={reboot}
            onCheckedChange={(v) => setReboot(v === true)}
          />
          <Label htmlFor="restore-reboot" className="font-normal">
            Reboot device after restore
          </Label>
        </div>

        <RestoreConfirmation
          id="restore-confirm"
          description={t("restore.overwritesDescription")}
          label={t("restore.confirmOverwrite", {
            device: deviceName || deviceIp,
          })}
          confirmed={confirmed}
          onConfirmedChange={setConfirmed}
        />

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            onClick={handleRestore}
            disabled={restore.isPending || !confirmed || !selected?.size}
          >
            {restore.isPending ? "Restoring..." : "Restore selected"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function RestoreResultView({
  backupId,
  result,
  rebootRequested,
  onClose,
}: {
  backupId: number;
  result: RestoreResult;
  rebootRequested: boolean;
  onClose: () => void;
}) {
  return (
    <>
      <DialogHeader>
        <DialogTitle>Restore backup #{backupId}</DialogTitle>
        <DialogDescription>
          {result.succeeded} ok, {result.failed} failed, {result.skipped}{" "}
          skipped
        </DialogDescription>
      </DialogHeader>

      {result.message && <p className="text-sm">{result.message}</p>}

      {rebootRequested && (
        <p className="text-sm text-amber-600">
          The device was not rebooted. A restore reboots only when no component
          failed and at least one was applied.
        </p>
      )}

      <div className="max-h-72 overflow-y-auto">
        <RestoreComponentResults components={result.components} />
      </div>

      <DialogFooter>
        <Button variant="outline" onClick={onClose}>
          Close
        </Button>
      </DialogFooter>
    </>
  );
}
