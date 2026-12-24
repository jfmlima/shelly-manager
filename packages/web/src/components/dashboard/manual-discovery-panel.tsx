import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import {
  AlertCircle,
  CheckCircle2,
  ChevronRight,
  List,
  Network,
} from "lucide-react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Textarea } from "@/components/ui/textarea";
import {
  cidrToScannedRange,
  getCommonCIDR,
  invalidManualIPs,
  isValidRangeOrCIDR,
  MAX_TARGET_ADDRESSES,
  parseManualIPs,
  parseTarget,
} from "@/lib/ip-utils";

export type ManualMode = "ips" | "range_cidr";

interface ManualDiscoveryPanelProps {
  manualMode: ManualMode;
  manualIPs: string;
  rangeCIDR: string;
  onManualModeChange: (mode: ManualMode) => void;
  onManualIPsChange: (value: string) => void;
  onRangeCIDRChange: (value: string) => void;
}

export function ManualDiscoveryPanel({
  manualMode,
  manualIPs,
  rangeCIDR,
  onManualModeChange,
  onManualIPsChange,
  onRangeCIDRChange,
}: ManualDiscoveryPanelProps) {
  const { t } = useTranslation();

  const ipCount = useMemo(
    () => countTargets(manualMode, manualIPs, rangeCIDR),
    [manualMode, manualIPs, rangeCIDR],
  );

  // Quick fill handlers
  const handleQuickFill = (size: "24" | "16") => {
    const baseIP = "192.168.1.0";
    const cidrNotation = getCommonCIDR(baseIP, size);
    onRangeCIDRChange(cidrNotation);
    onManualModeChange("range_cidr");
  };

  // Validation states
  const manualIPsValid = manualIPs
    ? parseManualIPs(manualIPs).length > 0 &&
      invalidManualIPs(manualIPs).length === 0
    : null;
  const rangeCIDRValid = rangeCIDR
    ? isValidRangeOrCIDR(rangeCIDR) &&
      (parseTarget(rangeCIDR) ?? 0) <= MAX_TARGET_ADDRESSES
    : null;

  return (
    <div className="space-y-4">
      <Tabs
        value={manualMode}
        onValueChange={(v) => onManualModeChange(v as ManualMode)}
        className="w-full"
      >
        <TabsList className="grid w-full grid-cols-2">
          <TabsTrigger value="ips" className="flex items-center gap-2">
            <List className="h-4 w-4" />
            <span>{t("dashboard.scanForm.custom.manualIps")}</span>
          </TabsTrigger>
          <TabsTrigger value="range_cidr" className="flex items-center gap-2">
            <Network className="h-4 w-4" />
            <span>{t("dashboard.scanForm.custom.rangeCidr")}</span>
          </TabsTrigger>
        </TabsList>

        <TabsContent value="ips" className="pt-4 space-y-4">
          <div className="space-y-2">
            <Label htmlFor="manual-ips" className="text-sm font-semibold">
              {t("dashboard.scanForm.custom.ipsInputLabel")}
            </Label>
            <div className="relative">
              <Textarea
                id="manual-ips"
                placeholder={"192.168.1.100\n192.168.1.101, 192.168.1.102"}
                value={manualIPs}
                onChange={(e) => onManualIPsChange(e.target.value)}
                className={`min-h-[100px] font-mono text-sm ${
                  manualIPsValid === false
                    ? "border-red-500 focus-visible:ring-red-500"
                    : manualIPsValid === true
                      ? "border-green-500 focus-visible:ring-green-500"
                      : ""
                }`}
              />
              {manualIPsValid !== null && (
                <div className="absolute right-3 top-3">
                  {manualIPsValid ? (
                    <CheckCircle2 className="h-4 w-4 text-green-500" />
                  ) : (
                    <AlertCircle className="h-4 w-4 text-red-500" />
                  )}
                </div>
              )}
            </div>
            <p className="text-[10px] text-muted-foreground italic">
              {t("dashboard.scanForm.custom.ipsInputHint")}
            </p>
          </div>
        </TabsContent>

        <TabsContent value="range_cidr" className="pt-4 space-y-4">
          <div className="space-y-2">
            <Label htmlFor="range-cidr" className="text-sm font-semibold">
              {t("dashboard.scanForm.custom.rangeCidrLabel")}
            </Label>
            <div className="relative">
              <Input
                id="range-cidr"
                placeholder="192.168.1.1-50 or 192.168.1.0/24"
                value={rangeCIDR}
                onChange={(e) => onRangeCIDRChange(e.target.value)}
                className={
                  rangeCIDRValid === false
                    ? "border-red-500 focus-visible:ring-red-500"
                    : rangeCIDRValid === true
                      ? "border-green-500 focus-visible:ring-green-500"
                      : ""
                }
              />
              {rangeCIDRValid !== null && (
                <div className="absolute right-3 top-1/2 -translate-y-1/2">
                  {rangeCIDRValid ? (
                    <CheckCircle2 className="h-4 w-4 text-green-500" />
                  ) : (
                    <AlertCircle className="h-4 w-4 text-red-500" />
                  )}
                </div>
              )}
            </div>

            {rangeCIDRValid && rangeCIDR.includes("/") && (
              <div className="flex items-center gap-1.5 text-xs text-muted-foreground mt-1.5 px-1">
                <ChevronRight className="h-3 w-3" />
                {(() => {
                  const range = cidrToScannedRange(rangeCIDR);
                  return range
                    ? t("dashboard.scanForm.custom.cidrPreview", {
                        start: range.start,
                        end: range.end,
                      })
                    : null;
                })()}
              </div>
            )}
          </div>

          <div className="space-y-2.5">
            <Label className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
              {t("dashboard.scanForm.custom.quickFill")}
            </Label>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => handleQuickFill("24")}
                className="h-8 text-xs bg-muted/50"
              >
                192.168.1.0/24
                <Badge
                  variant="secondary"
                  className="ml-2 px-1.5 h-4.5 text-[10px]"
                >
                  254 IPs
                </Badge>
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => handleQuickFill("16")}
                className="h-8 text-xs bg-muted/50"
              >
                192.168.0.0/16
                <Badge
                  variant="secondary"
                  className="ml-2 px-1.5 h-4.5 text-[10px]"
                >
                  65,534 IPs
                </Badge>
              </Button>
            </div>
          </div>
        </TabsContent>
      </Tabs>

      {ipCount !== null && (
        <div className="flex items-center gap-2 pt-2 border-t mt-4">
          <div className="text-sm text-muted-foreground font-medium">
            {t("dashboard.scanForm.custom.willScan")}
          </div>
          <Badge
            variant={ipCount > 512 ? "destructive" : "secondary"}
            className="px-2"
          >
            {ipCount.toLocaleString()} {t("dashboard.scanForm.custom.ips")}
          </Badge>
          {ipCount > 512 && ipCount <= MAX_TARGET_ADDRESSES && (
            <span className="text-xs font-semibold text-destructive animate-pulse">
              {t("dashboard.scanForm.custom.largeRangeWarning")}
            </span>
          )}
        </div>
      )}
    </div>
  );
}

function countTargets(
  manualMode: ManualMode,
  manualIPs: string,
  rangeCIDR: string,
): number | null {
  if (manualMode === "ips") {
    if (invalidManualIPs(manualIPs).length > 0) return null;
    const ips = parseManualIPs(manualIPs);
    return ips.length > 0 ? ips.length : null;
  }

  return parseTarget(rangeCIDR);
}
