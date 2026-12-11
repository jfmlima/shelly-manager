import { useTranslation } from "react-i18next";
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { BULK_ACTIONS, BULK_ACTION_TYPES } from "../bulk-actions";
import type { ActionSelectionProps } from "../types";
import { BULK_ACTION_STYLES } from "../types";

export function ActionSelection({ onActionSelect }: ActionSelectionProps) {
  const { t } = useTranslation();

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {BULK_ACTION_TYPES.map((id) => {
        const {
          titleKey,
          descriptionKey,
          icon: Icon,
          isDangerous,
        } = BULK_ACTIONS[id];

        return (
          <Card
            key={id}
            className={`${BULK_ACTION_STYLES.actionCard} ${
              isDangerous ? BULK_ACTION_STYLES.dangerCard : ""
            }`}
            onClick={() => onActionSelect(id)}
          >
            <CardHeader>
              <CardTitle className="flex items-center space-x-3">
                <Icon className="h-6 w-6" />
                <span>{t(titleKey)}</span>
              </CardTitle>
              <CardDescription>{t(descriptionKey)}</CardDescription>
            </CardHeader>
          </Card>
        );
      })}
    </div>
  );
}
