import { z } from "zod";
import {
  invalidManualIPs,
  isValidRangeOrCIDR,
  MAX_TARGET_ADDRESSES,
  parseManualIPs,
  parseTarget,
} from "@/lib/ip-utils";

const TOO_MANY_ADDRESSES = `Please enter ${MAX_TARGET_ADDRESSES.toLocaleString()} addresses or fewer`;
const MAX_LISTED_INVALID_IPS = 3;

export const scanFormSchema = z
  .object({
    scan_mode: z.enum(["mdns", "manual"]),
    manual_mode: z.enum(["ips", "range_cidr"]),
    manual_ips: z.string().optional(),
    range_cidr: z.string().optional(),
    timeout: z.number().min(1).max(300),
    max_workers: z.number().min(1).max(200),
    use_auth: z.boolean(),
  })
  .refine(
    (data) => {
      if (data.scan_mode === "manual" && data.manual_mode === "range_cidr") {
        return !!data.range_cidr && isValidRangeOrCIDR(data.range_cidr);
      }
      return true;
    },
    {
      message: "Please enter a valid IP range or CIDR notation",
      path: ["range_cidr"],
    },
  )
  .refine(
    (data) => {
      if (data.scan_mode === "manual" && data.manual_mode === "range_cidr") {
        return (
          (parseTarget(data.range_cidr ?? "") ?? 0) <= MAX_TARGET_ADDRESSES
        );
      }
      return true;
    },
    {
      message: TOO_MANY_ADDRESSES,
      path: ["range_cidr"],
    },
  )
  .superRefine((data, ctx) => {
    if (data.scan_mode !== "manual" || data.manual_mode !== "ips") return;

    const manualIPs = data.manual_ips ?? "";
    const validCount = parseManualIPs(manualIPs).length;
    const invalid = invalidManualIPs(manualIPs);
    if (invalid.length > 0) {
      ctx.addIssue({
        code: "custom",
        message: invalidIPsMessage(invalid),
        path: ["manual_ips"],
      });
    } else if (validCount === 0) {
      ctx.addIssue({
        code: "custom",
        message: "Please enter at least one valid IP address",
        path: ["manual_ips"],
      });
    } else if (validCount > MAX_TARGET_ADDRESSES) {
      ctx.addIssue({
        code: "custom",
        message: TOO_MANY_ADDRESSES,
        path: ["manual_ips"],
      });
    }
  });

export type ScanFormData = z.infer<typeof scanFormSchema>;

function invalidIPsMessage(invalid: string[]): string {
  const listed = invalid.slice(0, MAX_LISTED_INVALID_IPS).join(", ");
  const rest = invalid.length - MAX_LISTED_INVALID_IPS;
  return `Invalid IP address: ${listed}${rest > 0 ? ` and ${rest} more` : ""}`;
}
