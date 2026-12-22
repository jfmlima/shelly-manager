import { useTranslation } from "react-i18next";
import { Checkbox } from "@/components/ui/checkbox";
import type { ActionFieldsProps, BulkActionParams } from "../../types";
import { BULK_ACTION_STYLES } from "../../types";
import { useComponentTypes } from "@/hooks/useComponentTypes";

export function ExportConfigConfig({
  params,
  onParamsChange,
}: ActionFieldsProps<BulkActionParams["export_config"]>) {
  const { t } = useTranslation();
  const { componentTypes, usingFallback, isLoading } = useComponentTypes();
  const selected = params.componentTypes;
  const allSelected = componentTypes.exportable.every((componentType) =>
    selected.includes(componentType),
  );

  const handleComponentTypeToggle = (
    componentType: string,
    checked: boolean,
  ) => {
    onParamsChange({
      componentTypes: checked
        ? [...selected, componentType]
        : selected.filter((t) => t !== componentType),
    });
  };

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <label className="text-sm font-medium">
          {t("bulkActions.componentSelection")}
        </label>
        <p className="text-sm text-muted-foreground">
          {t("bulkActions.selectComponentTypes")}
        </p>
        {usingFallback && (
          <p className="text-sm text-amber-600">
            {t("bulkActions.componentTypesUnavailable")}
          </p>
        )}
        <div className="flex items-center space-x-2">
          <Checkbox
            id="select-all-component-types"
            checked={allSelected}
            disabled={isLoading}
            onCheckedChange={(checked) =>
              onParamsChange({
                componentTypes:
                  checked === true ? componentTypes.exportable : [],
              })
            }
          />
          <label
            htmlFor="select-all-component-types"
            className="text-sm font-medium"
          >
            {t("ui.selectAll")}
          </label>
        </div>
        <div className={BULK_ACTION_STYLES.componentGrid}>
          {componentTypes.exportable.map((componentType) => (
            <div key={componentType} className="flex items-center space-x-2">
              <Checkbox
                id={`component-${componentType}`}
                checked={selected.includes(componentType)}
                onCheckedChange={(checked) =>
                  handleComponentTypeToggle(componentType, checked === true)
                }
              />
              <label
                htmlFor={`component-${componentType}`}
                className="text-sm font-medium capitalize"
              >
                {componentType}
              </label>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
