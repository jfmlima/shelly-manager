import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { handleApiError } from "@/lib/api";
import { BULK_ACTIONS } from "../bulk-actions";
import type { BulkActionOutcome, BulkActionType, BulkProgress } from "../types";

interface UseBulkActionProps {
  setProgress: (
    value:
      | BulkProgress
      | null
      | ((prev: BulkProgress | null) => BulkProgress | null),
  ) => void;
}

interface BulkActionRun {
  action: BulkActionType;
  run: () => Promise<BulkActionOutcome>;
}

export function useBulkAction({ setProgress }: UseBulkActionProps) {
  const { t } = useTranslation();

  return useMutation({
    mutationFn: ({ run }: BulkActionRun) => run(),
    onSuccess: (outcome, { action }) => {
      const { successKey, partialKey } = BULK_ACTIONS[action];

      setProgress({ ...outcome, isRunning: false });

      if (outcome.failed === 0 || !partialKey) {
        toast.success(t(successKey, { count: outcome.completed }));
      } else {
        toast.warning(
          t(partialKey, {
            successful: outcome.completed,
            failed: outcome.failed,
          }),
        );
      }
    },
    onError: (error) => {
      toast.error(handleApiError(error));
      setProgress((prev) => (prev ? { ...prev, isRunning: false } : null));
    },
  });
}
