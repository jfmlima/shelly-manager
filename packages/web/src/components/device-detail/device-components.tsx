import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ChevronDown, ChevronUp } from "lucide-react";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent } from "@/components/ui/collapsible";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import {
  componentCard,
  isComponentActive,
  sortComponentsByType,
} from "./component-registry";
import type { DeviceStatus, Component } from "@/types/api";

type ComponentFilter = "all" | "active" | "inactive";

interface DeviceComponentsProps {
  deviceStatus: DeviceStatus | null;
  isLoading?: boolean;
  onRefresh?: () => void;
}

const VISIBLE_COUNT = 6;

function filterComponents(
  components: Component[],
  filter: ComponentFilter,
): Component[] {
  if (filter === "all") return components;
  if (filter === "active") return components.filter(isComponentActive);
  return components.filter((c) => !isComponentActive(c));
}

export function DeviceComponents({
  deviceStatus,
  isLoading,
}: DeviceComponentsProps) {
  const { t } = useTranslation();
  const [showAllComponents, setShowAllComponents] = useState(false);
  const [componentFilter, setComponentFilter] =
    useState<ComponentFilter>("all");

  if (isLoading) {
    return (
      <Card>
        <CardHeader>
          <div className="animate-pulse space-y-2">
            <div className="h-5 bg-muted rounded w-1/4"></div>
            <div className="h-4 bg-muted rounded w-1/2"></div>
          </div>
        </CardHeader>
        <CardContent>
          <div className="animate-pulse space-y-4">
            <div className="h-20 bg-muted rounded"></div>
            <div className="h-20 bg-muted rounded"></div>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (!deviceStatus?.components) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{t("deviceDetail.status.components")}</CardTitle>
          <CardDescription>
            {t("deviceDetail.components.noComponentData")}
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const sorted = sortComponentsByType(
    filterComponents(deviceStatus.components, componentFilter),
  );
  const visibleComponents = sorted.slice(0, VISIBLE_COUNT);
  const collapsedComponents = sorted.slice(VISIBLE_COUNT);
  const hasCollapsed = collapsedComponents.length > 0;

  const renderComponentCard = (component: Component) => {
    const ComponentCard = componentCard(component);

    return (
      <div
        key={component.key}
        className={`h-full${
          isComponentActive(component)
            ? ""
            : " opacity-50 transition-opacity hover:opacity-100"
        }`}
      >
        <ComponentCard
          component={component}
          deviceIp={deviceStatus?.ip || ""}
        />
      </div>
    );
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>{t("deviceDetail.status.components")}</CardTitle>
            <CardDescription>
              {t("deviceDetail.components.componentsDescription", {
                count: deviceStatus.total_components,
              })}
            </CardDescription>
          </div>
          <ToggleGroup
            type="single"
            value={componentFilter}
            onValueChange={(value) => {
              if (value) setComponentFilter(value as ComponentFilter);
            }}
            variant="outline"
            size="sm"
          >
            <ToggleGroupItem value="all">
              {t("deviceDetail.components.filterAll")}
            </ToggleGroupItem>
            <ToggleGroupItem value="active">
              {t("deviceDetail.components.filterActive")}
            </ToggleGroupItem>
            <ToggleGroupItem value="inactive">
              {t("deviceDetail.components.filterInactive")}
            </ToggleGroupItem>
          </ToggleGroup>
        </div>
      </CardHeader>
      <CardContent>
        <div className="space-y-4">
          {visibleComponents.length > 0 ? (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {visibleComponents.map(renderComponentCard)}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground text-center py-4">
              {t("deviceDetail.components.noMatchingComponents")}
            </p>
          )}

          {hasCollapsed && (
            <Collapsible
              open={showAllComponents}
              onOpenChange={setShowAllComponents}
            >
              <CollapsibleContent>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 pt-4">
                  {collapsedComponents.map(renderComponentCard)}
                </div>
              </CollapsibleContent>

              <div className="flex justify-center pt-4">
                <Button
                  variant="outline"
                  onClick={() => setShowAllComponents(!showAllComponents)}
                  className="text-sm"
                >
                  {showAllComponents ? (
                    <>
                      <ChevronUp className="mr-2 h-4 w-4" />
                      {t("deviceDetail.components.showLess")}
                    </>
                  ) : (
                    <>
                      <ChevronDown className="mr-2 h-4 w-4" />
                      {t("deviceDetail.components.showMore", {
                        count: collapsedComponents.length,
                      })}
                    </>
                  )}
                </Button>
              </div>
            </Collapsible>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
