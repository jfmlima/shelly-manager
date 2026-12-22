import { useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertCircle } from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

import { useBulkAction } from "./hooks/use-bulk-actions";
import { useBulkProgress } from "./hooks/use-bulk-progress";
import { DevicePreview } from "./components/device-preview";
import { ActionSelection } from "./components/action-selection";
import { ActionConfiguration } from "./components/action-configuration";
import { ProgressDisplay } from "./components/progress-display";
import { BULK_ACTIONS, INITIAL_BULK_ACTION_PARAMS } from "./bulk-actions";

import type {
  BulkActionParams,
  BulkActionsDialogProps,
  BulkActionType,
} from "./types";

export function BulkActionsDialog({
  open,
  onOpenChange,
  selectedDevices,
}: BulkActionsDialogProps) {
  const { t } = useTranslation();

  const [selectedAction, setSelectedAction] = useState<BulkActionType | null>(
    null,
  );
  const [params, setParams] = useState(INITIAL_BULK_ACTION_PARAMS);

  const {
    progress,
    setProgress,
    showDetails,
    setShowDetails,
    initializeProgress,
    resetProgress,
  } = useBulkProgress();

  const bulkActionMutation = useBulkAction({ setProgress, resetProgress });

  const resetDialog = () => {
    setSelectedAction(null);
    resetProgress();
    setParams(INITIAL_BULK_ACTION_PARAMS);
  };

  const resetDangerousParams = (action: BulkActionType) => {
    const { isDangerous, initialParams } = BULK_ACTIONS[action];
    if (isDangerous) {
      setParams((prev) => ({ ...prev, [action]: initialParams }));
    }
  };

  const handleCancel = (action: BulkActionType) => {
    resetDangerousParams(action);
    setSelectedAction(null);
  };

  const handleClose = () => {
    if (!progress?.isRunning) {
      resetDialog();
      onOpenChange(false);
    }
  };

  const executeAction = <K extends BulkActionType>(
    action: K,
    actionParams: BulkActionParams[K],
  ) => {
    const { msPerDevice, run } = BULK_ACTIONS[action];
    const deviceIps = selectedDevices.map((device) => device.ip);

    initializeProgress(selectedDevices.length, msPerDevice(actionParams));
    bulkActionMutation.mutate({
      action,
      run: () => run(deviceIps, actionParams),
    });
    resetDangerousParams(action);
  };

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-4xl max-h-[90vh] min-w-[40vw] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center space-x-2">
            <AlertCircle className="h-5 w-5" />
            <span>{t("bulkActions.title")}</span>
          </DialogTitle>
          <DialogDescription>
            {t("bulkActions.description", { count: selectedDevices.length })}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-6">
          {/* Selected Devices Preview */}
          <DevicePreview selectedDevices={selectedDevices} />

          {/* Action Selection */}
          {!selectedAction && !progress && (
            <ActionSelection onActionSelect={setSelectedAction} />
          )}

          {/* Action Configuration */}
          {selectedAction && !progress && (
            <ActionConfiguration
              action={selectedAction}
              devices={selectedDevices}
              params={params[selectedAction]}
              onParamsChange={(next) =>
                setParams((prev) => ({ ...prev, [selectedAction]: next }))
              }
              onExecute={() =>
                executeAction(selectedAction, params[selectedAction])
              }
              onCancel={() => handleCancel(selectedAction)}
            />
          )}

          {/* Progress Section */}
          {progress && (
            <ProgressDisplay
              progress={progress}
              showDetails={showDetails}
              onShowDetailsChange={setShowDetails}
              onClose={handleClose}
              onReset={resetDialog}
            />
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
