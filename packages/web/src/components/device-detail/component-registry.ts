import type { ComponentType } from "react";

import {
  BleComponent,
  BluetoothHomeComponent,
  CloudComponent,
  CoverComponent,
  EM1Component,
  EM1DataComponent,
  EMComponent,
  EMDataComponent,
  EthernetComponent,
  GenericComponent,
  InputComponent,
  KnxComponent,
  MqttComponent,
  SwitchComponent,
  SystemComponent,
  WebSocketComponent,
  WifiComponent,
  ZigbeeComponent,
} from "./components";
import type {
  BleComponent as BleComponentType,
  BluetoothHomeComponent as BluetoothHomeComponentType,
  CloudComponent as CloudComponentType,
  Component,
  CoverComponent as CoverComponentType,
  EM1Component as EM1ComponentType,
  EM1DataComponent as EM1DataComponentType,
  EMComponent as EMComponentType,
  EMDataComponent as EMDataComponentType,
  EthernetComponent as EthernetComponentType,
  InputComponent as InputComponentType,
  KnxComponent as KnxComponentType,
  MqttComponent as MqttComponentType,
  SwitchComponent as SwitchComponentType,
  SystemComponent as SystemComponentType,
  WebSocketComponent as WebSocketComponentType,
  WifiComponent as WifiComponentType,
  ZigbeeComponent as ZigbeeComponentType,
} from "@/types/api";

interface ComponentCardProps<C> {
  component: C;
  deviceIp: string;
}

interface ComponentTypeDefinition<C> {
  // Without a card, the type gets the generic card.
  Card?: ComponentType<ComponentCardProps<C>>;
  // Ranked types come first, in rank order. The others follow by type name.
  rank?: number;
  // Without a test, the component counts as active.
  isActive?: (component: Component) => boolean;
}

interface ComponentByType {
  switch: SwitchComponentType;
  cover: CoverComponentType;
  em: EMComponentType;
  em1: EM1ComponentType;
  emdata: EMDataComponentType;
  em1data: EM1DataComponentType;
  zigbee: ZigbeeComponentType;
  wifi: WifiComponentType;
  eth: EthernetComponentType;
  cloud: CloudComponentType;
  sys: SystemComponentType;
  mqtt: MqttComponentType;
  ws: WebSocketComponentType;
  ble: BleComponentType;
  bthome: BluetoothHomeComponentType;
  knx: KnxComponentType;
  input: InputComponentType;
  modbus: Component;
}

export function componentCard(
  component: Component,
): ComponentType<ComponentCardProps<Component>> {
  return definitionOf(component).Card ?? GenericComponent;
}

export function isComponentActive(component: Component): boolean {
  return definitionOf(component).isActive?.(component) ?? true;
}

export function sortComponentsByType(components: Component[]): Component[] {
  return [...components].sort((a, b) => {
    const aRank = definitionOf(a).rank;
    const bRank = definitionOf(b).rank;

    if (aRank !== undefined && bRank !== undefined) return aRank - bRank;
    if (aRank !== undefined) return -1;
    if (bRank !== undefined) return 1;

    return a.type.localeCompare(b.type);
  });
}

const COMPONENT_TYPES: {
  [K in keyof ComponentByType]: ComponentTypeDefinition<ComponentByType[K]>;
} = {
  switch: { Card: SwitchComponent, rank: 0 },
  cover: { Card: CoverComponent, rank: 1 },
  em: { Card: EMComponent, rank: 2 },
  em1: { Card: EM1Component, rank: 3 },
  emdata: { Card: EMDataComponent, rank: 4 },
  em1data: { Card: EM1DataComponent, rank: 5 },
  zigbee: {
    Card: ZigbeeComponent,
    rank: 6,
    isActive: (component) => component.status.network_state === "joined",
  },
  wifi: {
    Card: WifiComponent,
    rank: 7,
    isActive: (component) => component.status.status === "got ip",
  },
  eth: {
    Card: EthernetComponent,
    rank: 8,
    isActive: (component) => component.status.ip != null,
  },
  cloud: { Card: CloudComponent, rank: 9, isActive: isConnected },
  sys: { Card: SystemComponent, rank: 10 },
  mqtt: { Card: MqttComponent, rank: 11, isActive: isConnected },
  ws: { Card: WebSocketComponent, rank: 12, isActive: isConnected },
  ble: { Card: BleComponent, rank: 13, isActive: isEnabled },
  bthome: {
    Card: BluetoothHomeComponent,
    rank: 14,
    isActive: (component) => {
      const errors = component.status.errors;
      return !Array.isArray(errors) || errors.length === 0;
    },
  },
  knx: { Card: KnxComponent, rank: 15, isActive: isEnabled },
  input: { Card: InputComponent },
  modbus: { isActive: isEnabled },
};

// The device sends the type as an open string, so the lookup can miss.
const DEFINITIONS = COMPONENT_TYPES as unknown as Record<
  string,
  ComponentTypeDefinition<Component> | undefined
>;

function definitionOf(
  component: Component,
): ComponentTypeDefinition<Component> {
  return DEFINITIONS[component.type] ?? {};
}

function isConnected(component: Component): boolean {
  return component.status.connected === true;
}

function isEnabled(component: Component): boolean {
  return component.config.enable === true;
}
