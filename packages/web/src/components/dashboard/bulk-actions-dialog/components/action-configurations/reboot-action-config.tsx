import { useTranslation } from "react-i18next";

export function RebootActionConfig() {
  const { t } = useTranslation();

  return (
    <div className="text-sm text-muted-foreground">
      {t("bulkActions.descriptions.rebootDevices")}
    </div>
  );
}
