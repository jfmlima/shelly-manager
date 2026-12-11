import { useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, ChevronUp, ChevronDown, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Collapsible, CollapsibleContent } from "@/components/ui/collapsible";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Alert, AlertDescription } from "@/components/ui/alert";

import {
  useExecuteComponentAction,
  useActionResponseModal,
  hasResponseData,
} from "@/hooks/useComponentActions";
import {
  MAX_VISIBLE_ACTIONS,
  actionIcon,
  componentAction,
  getActionDisplayName,
  opensConfigEditor,
  readsData,
  sortActionsByPriority,
} from "./component-action-table";
import { ActionResponseModal } from "./action-response-modal";
import { SetConfigModal } from "./set-config-modal";
import type { Component } from "@/types/api";

interface ComponentActionsProps {
  component: Component;
  deviceIp: string;
}

export function ComponentActions({
  component,
  deviceIp,
}: ComponentActionsProps) {
  const { t } = useTranslation();
  const [selectedAction, setSelectedAction] = useState<string | null>(null);
  const [actionParameters, setActionParameters] = useState<
    Record<string, unknown>
  >({});
  const [showConfirmation, setShowConfirmation] = useState(false);
  const [showAllActions, setShowAllActions] = useState(false);
  const [showSetConfigModal, setShowSetConfigModal] = useState(false);

  const { responseModalState, openResponseModal, closeResponseModal } =
    useActionResponseModal();

  const executeAction = useExecuteComponentAction({
    onResponseReceived: (response) => {
      if (readsData(selectedAction || "") && hasResponseData(response)) {
        openResponseModal(response);
      }
    },
  });

  if (
    !component.available_actions ||
    component.available_actions.length === 0
  ) {
    return (
      <div className="text-sm text-muted-foreground">
        {t("componentActions.noActionsAvailable")}
      </div>
    );
  }

  const sortedActions = sortActionsByPriority(component.available_actions);
  const priorityActions = sortedActions.slice(0, MAX_VISIBLE_ACTIONS);
  const additionalActions = sortedActions.slice(MAX_VISIBLE_ACTIONS);
  const hasAdditionalActions = additionalActions.length > 0;

  const handleActionClick = (action: string) => {
    setSelectedAction(action);
    setActionParameters({});

    if (opensConfigEditor(action)) {
      setShowSetConfigModal(true);
      return;
    }

    const { isDestructive, ParameterForm } = componentAction(action);
    if (isDestructive || ParameterForm) {
      setShowConfirmation(true);
    } else {
      executeActionWithParameters(action, {});
    }
  };

  const executeActionWithParameters = (
    action: string,
    parameters: Record<string, unknown>,
  ) => {
    executeAction.mutate(
      {
        deviceIp,
        componentKey: component.key,
        action,
        parameters,
      },
      {
        onSuccess: () => {
          setSelectedAction(null);
          setShowConfirmation(false);
        },
      },
    );
  };

  const renderActionButton = (action: string) => {
    const IconComponent = actionIcon(action);
    const isLoading = executeAction.isPending && selectedAction === action;
    const { isDestructive, isComingSoon } = componentAction(action);

    if (isComingSoon) {
      return (
        <div key={action} className="relative group">
          <Button
            variant={isDestructive ? "destructive" : "outline"}
            size="sm"
            onClick={() => {}}
            disabled={true}
            className="flex items-center space-x-2 opacity-60 cursor-not-allowed"
          >
            <IconComponent className="h-3 w-3" />
            <span>{getActionDisplayName(action, component.key)}</span>
          </Button>
          <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 mb-2 px-2 py-1 bg-black text-white text-xs rounded opacity-0 group-hover:opacity-100 transition-opacity duration-200 pointer-events-none whitespace-nowrap z-50">
            {t("common.comingSoon")}
          </div>
        </div>
      );
    }

    return (
      <Button
        key={action}
        variant={isDestructive ? "destructive" : "outline"}
        size="sm"
        onClick={() => handleActionClick(action)}
        disabled={executeAction.isPending}
        className="flex items-center space-x-2"
      >
        {isLoading ? (
          <Loader2 className="h-3 w-3 animate-spin" />
        ) : (
          <IconComponent className="h-3 w-3" />
        )}
        <span>{getActionDisplayName(action, component.key)}</span>
      </Button>
    );
  };

  const selected = selectedAction ? componentAction(selectedAction) : null;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-medium">{t("componentActions.title")}</h4>
        <Badge variant="outline" className="text-xs">
          {component.available_actions.length} {t("componentActions.available")}
        </Badge>
      </div>

      <div className="space-y-3">
        {/* Always visible priority actions */}
        <div className="flex flex-wrap gap-2">
          {priorityActions.map((action) => renderActionButton(action))}
        </div>

        {/* Collapsible additional actions */}
        {hasAdditionalActions && (
          <Collapsible open={showAllActions} onOpenChange={setShowAllActions}>
            <CollapsibleContent>
              <div className="flex flex-wrap gap-2 pt-2">
                {additionalActions.map((action) => renderActionButton(action))}
              </div>
            </CollapsibleContent>

            <div className="flex justify-center pt-2">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setShowAllActions(!showAllActions)}
                className="text-xs text-muted-foreground hover:text-foreground"
              >
                {showAllActions ? (
                  <>
                    <ChevronUp className="mr-1 h-3 w-3" />
                    {t("componentActions.showFewerActions")}
                  </>
                ) : (
                  <>
                    <ChevronDown className="mr-1 h-3 w-3" />
                    {t("componentActions.showMoreActions", {
                      count: additionalActions.length,
                    })}
                  </>
                )}
              </Button>
            </div>
          </Collapsible>
        )}
      </div>

      {/* Confirmation Dialog for Destructive Actions */}
      <Dialog open={showConfirmation} onOpenChange={setShowConfirmation}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Confirm Action</DialogTitle>
            <DialogDescription>
              {selectedAction && (
                <>
                  Are you sure you want to execute "
                  {getActionDisplayName(selectedAction)}" on this component?
                  {selected?.isDestructive && (
                    <Alert className="mt-4">
                      <AlertTriangle className="h-4 w-4" />
                      <AlertDescription>
                        This is a destructive action and cannot be undone.
                      </AlertDescription>
                    </Alert>
                  )}
                </>
              )}
            </DialogDescription>
          </DialogHeader>

          {selected?.ParameterForm && (
            <selected.ParameterForm
              parameters={actionParameters}
              onParametersChange={setActionParameters}
            />
          )}

          <div className="flex space-x-2 mt-4">
            <Button
              onClick={() => {
                if (selectedAction) {
                  executeActionWithParameters(selectedAction, actionParameters);
                }
              }}
              disabled={executeAction.isPending}
            >
              {executeAction.isPending ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Executing...
                </>
              ) : (
                "Confirm"
              )}
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                setShowConfirmation(false);
                setSelectedAction(null);
              }}
              disabled={executeAction.isPending}
            >
              Cancel
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Action Response Modal */}
      <ActionResponseModal
        isOpen={responseModalState.isOpen}
        onClose={closeResponseModal}
        response={responseModalState.response}
        componentType={component.type}
      />

      {/* SetConfig Modal */}
      <SetConfigModal
        isOpen={showSetConfigModal}
        onClose={() => setShowSetConfigModal(false)}
        component={component}
        deviceIp={deviceIp}
      />
    </div>
  );
}
