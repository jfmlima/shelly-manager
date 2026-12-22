import { useTranslation } from "react-i18next";
import { Settings } from "lucide-react";

import { BaseComponentCard } from "./base-component-card";
import { Badge } from "@/components/ui/badge";
import type { SystemComponent as SystemComponentType } from "@/types/api";

interface SystemComponentProps {
  component: SystemComponentType;
  deviceIp: string;
}

export function SystemComponent({ component, deviceIp }: SystemComponentProps) {
  const { t } = useTranslation();

  return (
    <BaseComponentCard
      component={component}
      deviceIp={deviceIp}
      borderColor="border-l-gray-500"
      icon={<Settings className="h-4 w-4" />}
      title="System"
      description={t("deviceDetail.components.system.description")}
    >
      <div className="grid grid-cols-2 gap-4 text-sm">
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span>{t("deviceDetail.components.system.ramFree")}</span>
            <span className="font-medium">
              {formatKilobytes(component.status.ram_free) ??
                t("deviceDetail.deviceInfo.unknown")}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span>{t("deviceDetail.components.system.ramTotal")}</span>
            <span className="font-medium">
              {formatKilobytes(component.status.ram_size) ??
                t("deviceDetail.deviceInfo.unknown")}
            </span>
          </div>
        </div>
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span>{t("deviceDetail.components.system.restartRequired")}</span>
            <Badge
              variant={
                component.status.restart_required ? "destructive" : "outline"
              }
            >
              {component.status.restart_required
                ? t("deviceDetail.components.input.yes")
                : t("deviceDetail.components.input.no")}
            </Badge>
          </div>
          <div className="flex items-center justify-between">
            <span>{t("deviceDetail.components.system.timezone")}</span>
            <span className="font-medium text-xs">
              {component.config.location?.tz ||
                t("deviceDetail.deviceInfo.unknown")}
            </span>
          </div>
        </div>
      </div>
    </BaseComponentCard>
  );
}

function formatKilobytes(value: number | null | undefined): string | null {
  return typeof value === "number" ? `${Math.round(value / 1024)}KB` : null;
}
