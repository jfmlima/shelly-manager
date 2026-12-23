import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { deviceApi } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import {
  readsData,
  refreshesStatus,
} from "@/components/device-detail/component-action-table";
import type { ComponentActionResult } from "@/types/api";

interface ExecuteComponentActionParams {
  deviceIp: string;
  componentKey: string;
  action: string;
  parameters?: Record<string, unknown>;
}

interface UseActionResponseModalResult {
  responseModalState: {
    isOpen: boolean;
    response: ComponentActionResult | null;
  };
  openResponseModal: (response: ComponentActionResult) => void;
  closeResponseModal: () => void;
}

export function useActionResponseModal(): UseActionResponseModalResult {
  const [responseModalState, setResponseModalState] = useState<{
    isOpen: boolean;
    response: ComponentActionResult | null;
  }>({
    isOpen: false,
    response: null,
  });

  const openResponseModal = (response: ComponentActionResult) => {
    setResponseModalState({ isOpen: true, response });
  };

  const closeResponseModal = () => {
    setResponseModalState({ isOpen: false, response: null });
  };

  return {
    responseModalState,
    openResponseModal,
    closeResponseModal,
  };
}

interface UseExecuteComponentActionOptions {
  onResponseReceived?: (response: ComponentActionResult) => void;
}

export function useExecuteComponentAction(
  options?: UseExecuteComponentActionOptions,
) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      deviceIp,
      componentKey,
      action,
      parameters,
    }: ExecuteComponentActionParams): Promise<ComponentActionResult> =>
      deviceApi.executeComponentAction(
        deviceIp,
        componentKey,
        action,
        parameters,
      ),
    onSuccess: (result, variables) => {
      if (result.success && refreshesStatus(variables.action)) {
        queryClient.invalidateQueries({
          queryKey: queryKeys.devices.status(variables.deviceIp),
        });
      }

      options?.onResponseReceived?.(result);

      const shouldShowModal =
        readsData(variables.action) && hasResponseData(result);

      if (result.success) {
        if (!shouldShowModal) {
          toast.success(
            result.message ||
              `Action ${variables.action} executed successfully`,
          );
        }
      } else {
        toast.error(result.error || `Action ${variables.action} failed`);
      }
    },
    onError: (error, variables) => {
      toast.error(`Failed to execute ${variables.action}: ${error}`);
    },
  });
}

/**
 * Checks if a response contains meaningful data to display
 */
export function hasResponseData(response: ComponentActionResult): boolean {
  return !!(
    response.data &&
    typeof response.data === "object" &&
    Object.keys(response.data).length > 0
  );
}
