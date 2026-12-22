import { useTranslation } from "react-i18next";
import { ActionConfigWrapper } from "./action-configurations";
import { BULK_ACTIONS } from "../bulk-actions";
import type { Device } from "@/types/api";
import type { BulkActionParams, BulkActionType } from "../types";

interface ActionConfigurationProps<K extends BulkActionType> {
  action: K;
  devices: Device[];
  params: BulkActionParams[K];
  onParamsChange: (params: BulkActionParams[K]) => void;
  onExecute: () => void;
  onCancel: () => void;
}

export function ActionConfiguration<K extends BulkActionType>({
  action,
  devices,
  params,
  onParamsChange,
  onExecute,
  onCancel,
}: ActionConfigurationProps<K>) {
  const { t } = useTranslation();
  const { titleKey, icon: Icon, Fields, isReady } = BULK_ACTIONS[action];

  return (
    <ActionConfigWrapper
      title={t(titleKey)}
      icon={<Icon className="h-4 w-4" />}
      onExecute={onExecute}
      onCancel={onCancel}
      isExecuteDisabled={!isReady(params)}
    >
      <Fields
        devices={devices}
        params={params}
        onParamsChange={onParamsChange}
      />
    </ActionConfigWrapper>
  );
}
