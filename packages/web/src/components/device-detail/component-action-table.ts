import type { ComponentType } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Clock,
  Download,
  Info,
  Play,
  Power,
  Radio,
  RotateCcw,
  Settings,
  Square,
  Target,
  ToggleLeft,
  Trash2,
  Wifi,
  WifiOff,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import {
  PositionForm,
  SwitchStateForm,
  UpdateChannelForm,
} from "./component-action-forms";
import type { ParameterFormProps } from "./component-action-forms";

interface ComponentActionDefinition {
  label?: string;
  icon?: LucideIcon;
  isDestructive?: boolean;
  isComingSoon?: boolean;
  // Matched as a substring of the whole action name, not as the method.
  readsData?: boolean;
  // For a read that still changes what a cached status would say.
  refreshesStatus?: boolean;
  ParameterForm?: ComponentType<ParameterFormProps>;
}

export const MAX_VISIBLE_ACTIONS = 10;

export function componentAction(action: string): ComponentActionDefinition {
  return COMPONENT_ACTIONS[actionMethod(action)] ?? {};
}

export function actionIcon(action: string): LucideIcon {
  return componentAction(action).icon ?? Play;
}

export function getActionDisplayName(
  action: string,
  componentKey?: string,
): string {
  if (action.startsWith(LEGACY_PREFIX)) {
    return `Legacy ${formatActionName(action.slice(LEGACY_PREFIX.length))}`;
  }

  const parts = action.split(".");
  const method = actionMethod(action);
  const actionPrefix = parts.length > 1 ? parts[0] : "";

  if (componentKey) {
    const key = componentKey.split(":")[0];
    if (!action.toLowerCase().includes(key.toLowerCase())) {
      return `${actionPrefix} ${formatActionName(method)}`;
    }
  }

  return componentAction(action).label || formatActionName(method);
}

export function readsData(action: string): boolean {
  return READ_ACTIONS.some((name) => action.includes(name));
}

export function refreshesStatus(action: string): boolean {
  if (STATUS_REFRESHING_ACTIONS.some((name) => action.includes(name))) {
    return true;
  }
  return !readsData(action);
}

export function opensConfigEditor(action: string): boolean {
  return action.includes("SetConfig");
}

export function readsConfig(action: string): boolean {
  return actionMethod(action) === "GetConfig";
}

export function sortActionsByPriority(actions: string[]): string[] {
  return [...actions].sort((a, b) => {
    const scoreA = priorityScore(a);
    const scoreB = priorityScore(b);

    if (scoreA !== scoreB) {
      return scoreA - scoreB;
    }

    return a.localeCompare(b);
  });
}

const COMPONENT_ACTIONS: Record<string, ComponentActionDefinition> = {
  Reboot: { label: "Reboot Device", icon: Power, isDestructive: true },
  Update: {
    label: "Update Firmware",
    icon: Download,
    ParameterForm: UpdateChannelForm,
  },
  FactoryReset: {
    label: "Factory Reset",
    icon: AlertTriangle,
    isDestructive: true,
  },
  SetTime: { label: "Set Time", icon: Clock, isComingSoon: true },

  Toggle: { label: "Toggle", icon: ToggleLeft },
  Set: { label: "Set State", icon: Settings, ParameterForm: SwitchStateForm },
  ResetCounters: { label: "Reset Counters", icon: RotateCcw },

  Open: { label: "Open", icon: ChevronUp },
  Close: { label: "Close", icon: ChevronDown },
  Stop: { label: "Stop", icon: Square },
  GoToPosition: {
    label: "Go to Position",
    icon: Target,
    ParameterForm: PositionForm,
  },

  StartNetworkSteering: { label: "Start Pairing", icon: Radio },
  ClearNetwork: { label: "Clear Network", icon: Trash2, isDestructive: true },
  ZigbeeClear: { isDestructive: true },

  Connect: { label: "Connect", icon: Wifi },
  Disconnect: { label: "Disconnect", icon: WifiOff },

  GetStatus: { label: "Get Status", icon: Info, readsData: true },
  GetConfig: { label: "Get Config", readsData: true },
  SetConfig: { label: "Set Config", icon: Settings },
  SetAuth: { label: "Set Auth", isComingSoon: true },
  SetProfile: { isComingSoon: true },
  Identify: { isComingSoon: true },
  GetInfo: { readsData: true },
  GetDeviceInfo: { label: "Get Device Info", readsData: true },
  GetComponents: { label: "Get Components", readsData: true },
  GetCustomMethods: { readsData: true },
  ListMethods: { label: "List Methods", readsData: true },
  CheckForUpdate: {
    label: "Check for Update",
    readsData: true,
    refreshesStatus: true,
  },
  ResetWiFiConfig: { label: "Reset WiFi Config", isDestructive: true },
  DetectLocation: { label: "Detect Location", readsData: true },
  ListTimezones: { label: "List Timezones" },
  Scan: { readsData: true },
  ListAPClients: { label: "List AP Clients", readsData: true },
  CheckExpression: { label: "Check Expression" },
  DeleteAll: { label: "Delete All", isDestructive: true },
  DeleteAllData: { isDestructive: true },
  ListSupported: { label: "List Supported" },
  PutCode: { label: "Put Code", isComingSoon: true },
  GetCode: { label: "Get Code" },
  GetMany: { label: "Get Many" },
  PutTLSClientKey: { label: "Put TLS Client Key", isComingSoon: true },
  PutTLSClientCert: { label: "Put TLS Client Cert", isComingSoon: true },
  PutUserCA: { label: "Put User CA", isComingSoon: true },
  InstallAlt: { label: "Install Alternative", isComingSoon: true },
};

const READ_ACTIONS = Object.keys(COMPONENT_ACTIONS).filter(
  (name) => COMPONENT_ACTIONS[name].readsData,
);

const STATUS_REFRESHING_ACTIONS = Object.keys(COMPONENT_ACTIONS).filter(
  (name) => COMPONENT_ACTIONS[name].refreshesStatus,
);

const LEGACY_PREFIX = "Legacy.";

const PRIORITY_ACTION_PATTERNS = [
  /^(.*\.)?Get/,
  /^(.*\.)?Set/,
  /^(.*\.)?Reboot$/,
  /^(.*\.)?FactoryReset$/,
  /^(.*\.)?Toggle$/,
  /^(.*\.)?Connect$/,
  /^(.*\.)?Disconnect$/,
  /^(.*\.)?Update$/,
  /^(.*\.)?Open$/,
  /^(.*\.)?Close$/,
];

const SPELLED_WORDS: Record<string, string> = {
  WiFi: "WiFi",
  AP: "AP",
  API: "API",
  HTTP: "HTTP",
  HTTPS: "HTTPS",
  URL: "URL",
  ID: "ID",
  UI: "UI",
  TLS: "TLS",
  CA: "CA",
  OTA: "OTA",
  KVS: "KVS",
  KNX: "KNX",
  WS: "WS",
  BLE: "BLE",
  MQTT: "MQTT",
};

function actionMethod(action: string): string {
  return action.includes(".") ? action.split(".").pop() || action : action;
}

function priorityScore(action: string): number {
  for (let i = 0; i < PRIORITY_ACTION_PATTERNS.length; i++) {
    if (PRIORITY_ACTION_PATTERNS[i].test(action)) {
      return i;
    }
  }
  return PRIORITY_ACTION_PATTERNS.length;
}

function formatActionName(action: string): string {
  return (
    action
      // Insert space before capital letters following lowercase letters
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      // Handle consecutive capitals followed by lowercase (e.g., "HTTPRequest" → "HTTP Request")
      .replace(/([A-Z])([A-Z][a-z])/g, "$1 $2")
      .split(" ")
      .map((word) => SPELLED_WORDS[word] || word)
      .join(" ")
      .replace(/^./, (str) => str.toUpperCase())
  );
}
