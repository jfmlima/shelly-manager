import { useTranslation } from "react-i18next";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { ActionFieldsProps, BulkActionParams } from "../../types";
import type { UpdateChannel, UpdateSource } from "@/types/api";

export function UpdateActionConfig({
  params,
  onParamsChange,
}: ActionFieldsProps<BulkActionParams["update"]>) {
  const { t } = useTranslation();

  return (
    <>
      <div className="space-y-2">
        <label className="text-sm font-medium">
          {t("deviceDetail.dialogs.updateFirmware.updateSource")}
        </label>
        <Select
          value={params.source}
          onValueChange={(source: UpdateSource) =>
            onParamsChange({ ...params, source })
          }
        >
          <SelectTrigger className="w-48">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="internet">
              {t("deviceDetail.dialogs.updateFirmware.sourceInternet")}
            </SelectItem>
            <SelectItem value="local">
              {t("deviceDetail.dialogs.updateFirmware.sourceLocal")}
            </SelectItem>
          </SelectContent>
        </Select>
      </div>
      <div className="space-y-2">
        <label className="text-sm font-medium">
          {t("bulkActions.channel")}
        </label>
        <Select
          value={params.channel}
          onValueChange={(channel: UpdateChannel) =>
            onParamsChange({ ...params, channel })
          }
        >
          <SelectTrigger className="w-48">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="stable">{t("bulkActions.stable")}</SelectItem>
            <SelectItem value="beta">{t("bulkActions.beta")}</SelectItem>
          </SelectContent>
        </Select>
      </div>
    </>
  );
}
