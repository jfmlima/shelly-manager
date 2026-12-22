import type {
  BulkApplyConfigResult,
  BulkOperationResult,
  ComponentRestoreResult,
  Device,
  UpdateChannel,
  UpdateSource,
} from "@/types/api";

export interface BulkActionParams {
  update: { channel: UpdateChannel; source: UpdateSource };
  reboot: Record<string, never>;
  factory_reset: { confirmed: boolean };
  export_config: { componentTypes: string[] };
  apply_config: { componentType: string; configurationJson: string };
  restore_backup: {
    backupId: number | null;
    // null until the components of the picked backup have loaded.
    componentKeys: string[] | null;
    reboot: boolean;
    confirmed: boolean;
  };
}

export type BulkActionType = keyof BulkActionParams;

export interface BulkRestoreResult {
  ip: string;
  success: boolean;
  message?: string;
  error?: string;
  // The run asked for a reboot, which a failed restore never does.
  rebootSkipped: boolean;
  components: ComponentRestoreResult[];
}

export type BulkActionResults = (
  BulkOperationResult | BulkApplyConfigResult | BulkRestoreResult
)[];

export interface BulkActionOutcome {
  total: number;
  completed: number;
  failed: number;
  results: BulkActionResults;
}

export interface BulkProgress extends BulkActionOutcome {
  isRunning: boolean;
  // Timing fields for dynamic progress
  startTime?: number;
  estimatedDurationMs?: number;
  currentProgress?: number;
  timeElapsedMs?: number;
  estimatedTimeRemainingMs?: number;
}

export interface BulkActionsDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  selectedDevices: Device[];
}

export interface ActionSelectionProps {
  onActionSelect: (action: BulkActionType) => void;
}

export interface ActionFieldsProps<P> {
  devices: Device[];
  params: P;
  onParamsChange: (params: P) => void;
}

export interface ProgressDisplayProps {
  progress: BulkProgress;
  showDetails: boolean;
  onShowDetailsChange: (show: boolean) => void;
  onClose: () => void;
  onReset: () => void;
}

export interface DevicePreviewProps {
  selectedDevices: Device[];
}

export const BULK_ACTION_STYLES = {
  actionCard: "transition-shadow cursor-pointer hover:shadow-md",
  dangerCard: "border-destructive/20 hover:border-destructive/40",
  componentGrid: "grid grid-cols-2 md:grid-cols-3 gap-2",
  warningBox: "p-4 bg-destructive/5 border border-destructive/20 rounded-lg",
  infoBox: "p-4 bg-blue-50 border border-blue-200 rounded-lg",
  safetyBox: "p-4 bg-orange-50 border border-orange-200 rounded-lg",
} as const;
