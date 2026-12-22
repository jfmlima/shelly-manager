import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle,
  ChevronDown,
  ChevronRight,
  XCircle,
} from "lucide-react";

import { BULK_ACTION_STYLES } from "@/components/dashboard/bulk-actions-dialog/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Label } from "@/components/ui/label";
import { useBackup } from "@/hooks/useBackups";
import { useComponentTypes } from "@/hooks/useComponentTypes";
import { handleApiError } from "@/lib/api";
import type { ComponentRestoreResult } from "@/types/api";

interface RestoreComponentPickerProps {
  backupId: number;
  // null until the backup has loaded and the default selection is known.
  selected: Set<string> | null;
  onSelectedChange: (selected: Set<string>) => void;
  hiddenTypes?: string[];
}

export function RestoreComponentPicker({
  backupId,
  selected,
  onSelectedChange,
  hiddenTypes,
}: RestoreComponentPickerProps) {
  const { t } = useTranslation();
  const { data: detail, isLoading, error } = useBackup(backupId);
  const {
    componentTypes: vocabulary,
    isLoading: vocabularyLoading,
    usingFallback,
  } = useComponentTypes();

  const components = useMemo(() => {
    const networkTypes = new Set(vocabulary.network);
    const hidden = new Set(hiddenTypes);
    return Object.entries(detail?.snapshot.components ?? {})
      .filter(([key, value]) => !isComponentOfType(key, value.type, hidden))
      .map(([key, value]) => ({
        key,
        network: isComponentOfType(key, value.type, networkTypes),
      }));
  }, [detail, vocabulary.network, hiddenTypes]);

  const needsDefault = selected === null && !!detail && !vocabularyLoading;
  useEffect(() => {
    if (needsDefault) {
      onSelectedChange(
        new Set(components.filter((c) => !c.network).map((c) => c.key)),
      );
    }
  }, [needsDefault, components, onSelectedChange]);

  const toggle = (key: string) => {
    const next = new Set(selected);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    onSelectedChange(next);
  };

  if (isLoading || vocabularyLoading) {
    return (
      <p className="text-sm text-muted-foreground">
        {t("restore.loadingComponents")}
      </p>
    );
  }

  return (
    <>
      {error && (
        <p className="text-sm text-destructive">
          {t("restore.loadFailed", { reason: handleApiError(error) })}
          {detail ? ` ${t("restore.showingLastLoaded")}` : ""}
        </p>
      )}
      {usingFallback && (
        <p className="text-sm text-amber-600">
          {t("restore.networkListUnavailable")}
        </p>
      )}
      <div className="max-h-72 overflow-y-auto space-y-2">
        {components.map((c) => (
          <div key={c.key} className="flex items-center gap-2">
            <Checkbox
              id={`restore-${c.key}`}
              checked={selected?.has(c.key) ?? false}
              onCheckedChange={() => toggle(c.key)}
            />
            <Label
              htmlFor={`restore-${c.key}`}
              className="flex items-center gap-2 font-normal"
            >
              {c.key}
              {c.network && (
                <span className="inline-flex items-center gap-1 text-xs text-amber-600">
                  <AlertTriangle className="h-3 w-3" />
                  {t("restore.network")}
                </span>
              )}
            </Label>
          </div>
        ))}
      </div>
    </>
  );
}

export function RestoreConfirmation({
  id,
  description,
  label,
  confirmed,
  onConfirmedChange,
}: {
  id: string;
  description: string;
  label: string;
  confirmed: boolean;
  onConfirmedChange: (confirmed: boolean) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className={`space-y-4 ${BULK_ACTION_STYLES.warningBox}`}>
      <div className="flex items-center space-x-2">
        <AlertCircle className="h-5 w-5 text-destructive" />
        <span className="font-medium text-destructive">
          {t("restore.overwrites")}
        </span>
      </div>
      <p className="text-sm text-muted-foreground">{description}</p>
      <div className="flex items-center space-x-2">
        <Checkbox
          id={id}
          checked={confirmed}
          onCheckedChange={(checked) => onConfirmedChange(checked === true)}
        />
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
      </div>
    </div>
  );
}

export function RestoreComponentResults({
  components,
}: {
  components: ComponentRestoreResult[];
}) {
  const { t } = useTranslation();
  const [showRestored, setShowRestored] = useState(false);
  const failed = components.filter((c) => !c.success && !c.skipped);
  const skipped = components.filter((c) => c.skipped);
  const restored = components.filter((c) => c.success && !c.skipped);

  return (
    <div className="space-y-2">
      {[...failed, ...skipped].map((c) => (
        <div
          key={c.key}
          className="flex items-center justify-between gap-3 p-3 border rounded-lg"
        >
          <div className="flex items-center space-x-3">
            {c.skipped ? (
              <Badge variant="outline">{t("restore.skipped")}</Badge>
            ) : (
              <XCircle className="h-4 w-4 text-red-600" />
            )}
            <span className="font-mono text-sm">{c.key}</span>
          </div>
          <span className="text-xs text-muted-foreground text-right wrap-anywhere">
            {c.skipped ? c.skipped_reason : c.error}
          </span>
        </div>
      ))}
      {restored.length > 0 && (
        <Collapsible open={showRestored} onOpenChange={setShowRestored}>
          <CollapsibleTrigger asChild>
            <Button variant="outline" className="w-full">
              <CheckCircle className="h-4 w-4 text-green-600" />
              <span>{t("restore.restored", { count: restored.length })}</span>
              {showRestored ? (
                <ChevronDown className="ml-2 h-4 w-4" />
              ) : (
                <ChevronRight className="ml-2 h-4 w-4" />
              )}
            </Button>
          </CollapsibleTrigger>
          <CollapsibleContent className="space-y-2 mt-2">
            {restored.map((c) => (
              <div
                key={c.key}
                className="flex items-center space-x-3 p-3 border rounded-lg"
              >
                <CheckCircle className="h-4 w-4 text-green-600" />
                <span className="font-mono text-sm">{c.key}</span>
              </div>
            ))}
          </CollapsibleContent>
        </Collapsible>
      )}
    </div>
  );
}

// Either signal is enough to treat a component as one of the types: an entry
// can reach the store untyped, and a type the device spells differently would
// otherwise win over the key and leave wifi selected for restore.
function isComponentOfType(
  key: string,
  type: string | null | undefined,
  types: Set<string>,
) {
  const keyType = key.split(":")[0].toLowerCase();
  return types.has((type ?? "").toLowerCase()) || types.has(keyType);
}
