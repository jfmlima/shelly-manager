import type { UpdateInfo } from "@/types/api";

export const UPDATE_CHANNELS = ["stable", "beta"] as const;

export type UpdateChannel = (typeof UPDATE_CHANNELS)[number];

export type FirmwareRelease = UpdateInfo & { version: string };

type AvailableUpdates = Record<string, UpdateInfo | undefined>;

export function getChannelRelease(
  availableUpdates: AvailableUpdates | undefined,
  channel: string,
): FirmwareRelease | null {
  const release = availableUpdates?.[channel];
  return isRelease(release) ? release : null;
}

export function getChannelReleases(
  availableUpdates: AvailableUpdates | undefined,
  showBetaUpdates: boolean,
): { channel: string; release: FirmwareRelease }[] {
  return Object.entries(availableUpdates ?? {}).flatMap(([channel, release]) =>
    isRelease(release) && isUpdateChannelShown(channel, showBetaUpdates)
      ? [{ channel, release }]
      : [],
  );
}

export function hasAnyRelease(
  availableUpdates: AvailableUpdates | undefined,
  showBetaUpdates: boolean,
): boolean {
  return Object.entries(availableUpdates ?? {}).some(
    ([channel, release]) =>
      isRelease(release) && isUpdateChannelShown(channel, showBetaUpdates),
  );
}

export function isUpdateChannelShown(
  channel: string | null | undefined,
  showBetaUpdates: boolean,
): boolean {
  return showBetaUpdates || channel == null || channel === "stable";
}

function isRelease(
  release: UpdateInfo | undefined,
): release is FirmwareRelease {
  return typeof release?.version === "string" && release.version.length > 0;
}
