import { useTranslation } from "react-i18next";
import { AlertCircle } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  JsonConfigEditor,
  getComponentConfigExamples,
} from "@/components/shared/configuration";
import type { ActionFieldsProps, BulkActionParams } from "../../types";
import { BULK_ACTION_STYLES } from "../../types";
import { useComponentTypes } from "@/hooks/useComponentTypes";

export function ApplyConfigConfig({
  params,
  onParamsChange,
}: ActionFieldsProps<BulkActionParams["apply_config"]>) {
  const { t } = useTranslation();
  const { componentTypes, usingFallback } = useComponentTypes();
  const { componentType, configurationJson } = params;

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <label className="text-sm font-medium">
          {t("bulkActions.componentSelection")}
        </label>
        <p className="text-sm text-muted-foreground">
          {t("bulkActions.selectSingleComponentType")}
        </p>
        {usingFallback && (
          <p className="text-sm text-amber-600">
            {t("bulkActions.componentTypesUnavailable")}
          </p>
        )}
        <Select
          value={componentType}
          onValueChange={(value) =>
            onParamsChange({ ...params, componentType: value })
          }
        >
          <SelectTrigger className="w-full">
            <SelectValue placeholder="Select component type" />
          </SelectTrigger>
          <SelectContent>
            {componentTypes.configurable.map((type) => (
              <SelectItem key={type} value={type}>
                <span className="capitalize">{type}</span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="space-y-2">
        <JsonConfigEditor
          value={configurationJson}
          onChange={(value) =>
            onParamsChange({ ...params, configurationJson: value })
          }
          label={t("bulkActions.configurationEditor")}
          description={t("bulkActions.pasteJsonConfig")}
          examples={
            componentType ? getComponentConfigExamples(componentType) : []
          }
          placeholder={`{
  "in_mode": "flip",
  "initial_state": "restore_last"
}`}
        />
      </div>

      {componentType && (
        <div className={BULK_ACTION_STYLES.infoBox}>
          <div className="flex items-center space-x-2">
            <AlertCircle className="h-5 w-5 text-blue-600" />
            <span className="font-medium text-blue-800">
              {t("bulkActions.configurationDiff")}
            </span>
          </div>
          <p className="text-sm text-blue-700 mt-2">
            {t("bulkActions.applyToComponents", { componentType })}
          </p>
        </div>
      )}

      <div className={BULK_ACTION_STYLES.safetyBox}>
        <div className="flex items-center space-x-2">
          <AlertCircle className="h-5 w-5 text-orange-600" />
          <span className="font-medium text-orange-800">
            {t("bulkActions.safetyWarning")}
          </span>
        </div>
        <p className="text-sm text-orange-700 mt-2">
          {t("bulkActions.backupResponsibility")}
        </p>
      </div>
    </div>
  );
}
