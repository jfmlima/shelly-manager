/**
 * IP and CIDR validation utilities.
 *
 * Provides validation and calculation functions for IPv4 addresses and CIDR notation
 * without requiring external npm packages.
 */

// Same value as in packages/core/src/core/utils/target_parser.py
export const MAX_TARGET_ADDRESSES = 65536;

/**
 * Validate IPv4 address format.
 *
 * @param ip - IP address string to validate
 * @returns true if valid IPv4, false otherwise
 */
export function isValidIPv4(ip: string): boolean {
  const ipv4Regex =
    /^(?:(?:25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])\.){3}(?:25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])$/;
  return ipv4Regex.test(ip.trim());
}

/**
 * Validate CIDR notation format.
 *
 * @param cidr - CIDR string to validate (e.g., "192.168.1.0/24")
 * @returns true if valid CIDR notation, false otherwise
 */
export function isValidCIDR(cidr: string): boolean {
  const parts = cidr.trim().split("/");
  if (parts.length !== 2) return false;

  const [ip, prefixStr] = parts;

  // Validate IP part
  if (ip !== ip.trim() || !isValidIPv4(ip)) return false;

  // Validate prefix length (0-32)
  return /^\d{1,2}$/.test(prefixStr) && Number(prefixStr) <= 32;
}

/**
 * Convert IPv4 address string to 32-bit integer.
 *
 * @param ip - IPv4 address string
 * @returns 32-bit integer representation
 */
export function ipToInt(ip: string): number {
  const parts = ip.split(".").map(Number);
  return (
    ((parts[0] << 24) | (parts[1] << 16) | (parts[2] << 8) | parts[3]) >>> 0
  ); // Unsigned right shift to ensure positive
}

/**
 * Convert 32-bit integer to IPv4 address string.
 *
 * @param int - 32-bit integer representation of IP
 * @returns IPv4 address string
 */
export function intToIP(int: number): string {
  return [
    (int >>> 24) & 0xff,
    (int >>> 16) & 0xff,
    (int >>> 8) & 0xff,
    int & 0xff,
  ].join(".");
}

/**
 * Parse CIDR notation and return start IP and end IP.
 *
 * @param cidr - CIDR notation string (e.g., "192.168.1.0/24")
 * @returns Object with start and end, or null if invalid
 */
export function cidrToRange(cidr: string): {
  start: string;
  end: string;
} | null {
  if (!isValidCIDR(cidr)) return null;

  const [ip, prefixStr] = cidr.split("/");
  const prefix = parseInt(prefixStr, 10);

  // Calculate network address (start IP)
  const ipInt = ipToInt(ip);
  const mask = (0xffffffff << (32 - prefix)) >>> 0;
  const networkInt = (ipInt & mask) >>> 0;

  // Calculate broadcast address (end IP)
  const hostMask = ~mask >>> 0;
  const broadcastInt = (networkInt | hostMask) >>> 0;

  return {
    start: intToIP(networkInt),
    end: intToIP(broadcastInt),
  };
}

/**
 * Get the first and last address that a scan of a CIDR covers.
 *
 * @param cidr - CIDR notation string (e.g., "192.168.1.0/24")
 * @returns Object with start and end, or null if invalid
 */
export function cidrToScannedRange(cidr: string): {
  start: string;
  end: string;
} | null {
  if (!isValidCIDR(cidr)) return null;

  const [ip, prefixStr] = cidr.trim().split("/");
  const size = 2 ** (32 - Number(prefixStr));
  const networkInt = Math.floor(ipToInt(ip) / size) * size;
  // Networks larger than a /31 lose their network and broadcast addresses
  const excluded = size > 2 ? 1 : 0;

  return {
    start: intToIP(networkInt + excluded),
    end: intToIP(networkInt + size - 1 - excluded),
  };
}

/**
 * Validate that start IP is less than or equal to end IP.
 *
 * @param startIP - Start IPv4 address
 * @param endIP - End IPv4 address
 * @returns true if valid range order, false otherwise
 */
export function isValidIPRange(startIP: string, endIP: string): boolean {
  if (!isValidIPv4(startIP) || !isValidIPv4(endIP)) return false;
  return ipToInt(startIP) <= ipToInt(endIP);
}

/**
 * Get CIDR notation for common network sizes.
 *
 * @param baseIP - Base IP address (e.g., "192.168.1.0")
 * @param size - Network size ("24", "16", "8")
 * @returns CIDR notation string
 */
export function getCommonCIDR(baseIP: string, size: "24" | "16" | "8"): string {
  // Normalize base IP to network address
  const cidr = `${baseIP}/${size}`;
  const range = cidrToRange(cidr);
  return range ? `${range.start}/${size}` : cidr;
}

/**
 * Parse and clean a list of manual IPs.
 * Splits by comma, space, or newline and removes invalid entries.
 *
 * @param input - Raw input string
 * @returns Array of valid IP strings
 */
export function parseManualIPs(input: string): string[] {
  if (!input) return [];

  return input
    .split(/[,\s\n]+/)
    .map((ip) => ip.trim())
    .filter((ip) => !!ip && isValidIPv4(ip));
}

/**
 * Get the entries of a manual IP list that are not valid IPv4 addresses.
 *
 * @param input - Raw input string
 * @returns Array of invalid entries
 */
export function invalidManualIPs(input: string): string[] {
  return input.split(/[,\s\n]+/).filter((ip) => !!ip && !isValidIPv4(ip));
}

/**
 * Count the addresses of a single address, range or CIDR string.
 *
 * @param input - Target (e.g., "192.168.1.1", "192.168.1.1-50", "192.168.1.0/24")
 * @returns Address count, or null if invalid
 */
export function parseTarget(input: string): number | null {
  const trimmed = input.trim();

  if (trimmed.includes("/")) {
    const range = cidrToScannedRange(trimmed);
    return range ? ipToInt(range.end) - ipToInt(range.start) + 1 : null;
  }

  if (trimmed.includes("-")) {
    const parts = trimmed.split("-").map((part) => part.trim());
    if (parts.length !== 2) return null;
    const [start, end] = parts;
    // A range may end with a bare last octet, as in 192.168.1.10-20.
    const fullEnd = end.includes(".")
      ? end
      : [...start.split(".").slice(0, 3), end].join(".");
    if (!isValidIPRange(start, fullEnd)) return null;
    return ipToInt(fullEnd) - ipToInt(start) + 1;
  }

  return isValidIPv4(trimmed) ? 1 : null;
}

/**
 * Validate a range or CIDR string.
 */
export function isValidRangeOrCIDR(input: string): boolean {
  return /[-/]/.test(input) && parseTarget(input) !== null;
}
