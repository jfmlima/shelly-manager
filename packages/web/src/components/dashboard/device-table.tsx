import { useState } from "react";
import { useNavigate } from "react-router-dom";
import type {
  ColumnDef,
  ColumnVisibilityState,
  RowSelectionState,
  SortingState,
} from "@tanstack/react-table";
import {
  columnFilteringFeature,
  columnVisibilityFeature,
  createFilteredRowModel,
  createPaginatedRowModel,
  createSortedRowModel,
  filterFn_includesString,
  flexRender,
  globalFilteringFeature,
  rowPaginationFeature,
  rowSelectionFeature,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_basic,
  sortFn_datetime,
  sortFn_text,
  tableFeatures,
  useTable,
} from "@tanstack/react-table";
import { ArrowUpDown, ChevronDown, ExternalLink } from "lucide-react";
import { useTranslation } from "react-i18next";
import { formatDistanceToNow } from "date-fns";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ScanTimestamp } from "@/components/dashboard/scan-timestamp";
import { isUpdateChannelShown } from "@/lib/firmware-updates";
import { loadAppSettings, saveAppSettings } from "@/lib/settings";
import type { Device } from "@/types/api";

interface DeviceTableProps {
  devices: Device[];
  onBulkAction: (selectedDevices: Device[]) => void;
  onClear?: () => void;
}

const PAGE_SIZE_OPTIONS = [5, 10, 20, 50, 100, 250, 500] as const;
const DENSITY_OPTIONS = ["compact", "normal", "comfortable"] as const;
type TableDensity = (typeof DENSITY_OPTIONS)[number];

const densityClasses: Record<TableDensity, string> = {
  compact: "py-1",
  normal: "py-2",
  comfortable: "py-4",
};

const features = tableFeatures({
  columnFilteringFeature,
  columnVisibilityFeature,
  globalFilteringFeature,
  rowPaginationFeature,
  rowSelectionFeature,
  rowSortingFeature,
  filteredRowModel: createFilteredRowModel(),
  paginatedRowModel: createPaginatedRowModel(),
  sortedRowModel: createSortedRowModel(),
  filterFns: { includesString: filterFn_includesString },
  sortFns: {
    alphanumeric: sortFn_alphanumeric,
    basic: sortFn_basic,
    datetime: sortFn_datetime,
    text: sortFn_text,
  },
});

type DeviceTableFeatures = typeof features;

export function DeviceTable({
  devices,
  onBulkAction,
  onClear,
}: DeviceTableProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [sorting, setSorting] = useState<SortingState>([]);
  const [globalFilter, setGlobalFilter] = useState<string>("");
  const [columnVisibility, setColumnVisibility] =
    useState<ColumnVisibilityState>({});
  const [rowSelection, setRowSelection] = useState<RowSelectionState>({});

  const initialSettings = loadAppSettings();
  const [pageSize, setPageSize] = useState(initialSettings.tablePageSize);
  const [density, setDensity] = useState<TableDensity>(
    initialSettings.tableDensity,
  );

  const getEffectiveStatus = (device: Device): string => {
    if (
      device.status === "update_available" &&
      !isUpdateChannelShown(
        device.available_firmware_channel,
        initialSettings.showBetaUpdates,
      )
    ) {
      return "no_update_needed";
    }
    return device.status;
  };

  const getStatusBadge = (device: Device) => {
    const statusLower = getEffectiveStatus(device).toLowerCase();
    let variant: "default" | "secondary" | "destructive" | "outline";

    if (
      statusLower.includes("detected") ||
      statusLower.includes("online") ||
      statusLower === "update_available"
    ) {
      variant = "default";
    } else if (statusLower.includes("updating")) {
      variant = "secondary";
    } else if (
      statusLower.includes("error") ||
      statusLower.includes("offline")
    ) {
      variant = "destructive";
    } else {
      variant = "outline";
    }

    return (
      <div className="flex items-center gap-1.5">
        {device.not_seen && (
          <Badge
            variant="outline"
            className="text-muted-foreground"
            title={
              device.not_seen_reason
                ? `${t("dashboard.deviceTable.notSeenTitle")}: ${device.not_seen_reason}`
                : t("dashboard.deviceTable.notSeenTitle")
            }
          >
            {t("dashboard.deviceTable.notSeen")}
          </Badge>
        )}
        <Badge variant={variant}>{getStatusLabel(device)}</Badge>
        {initialSettings.showBetaUpdates &&
          device.available_firmware_channel === "beta" && (
            <Badge className="text-xs px-1.5 py-0 bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-300">
              {t("bulkActions.beta")}
            </Badge>
          )}
      </div>
    );
  };

  const getStatusLabel = (device: Device) => {
    const effectiveStatus = getEffectiveStatus(device).toLowerCase();
    const label = t(`status.${effectiveStatus}`, device.status);
    return effectiveStatus === "update_available" &&
      device.available_firmware_version
      ? `${label} (${device.available_firmware_version})`
      : label;
  };

  const columnLabels: Record<string, string> = {
    ip: t("dashboard.deviceTable.ip"),
    status: t("dashboard.deviceTable.status"),
    device_type: t("dashboard.deviceTable.model"),
    device_name: t("dashboard.deviceTable.deviceName"),
    firmware_version: t("dashboard.deviceTable.firmwareVersion"),
    response_time: t("dashboard.deviceTable.responseTime"),
    last_seen: t("dashboard.deviceTable.lastSeen"),
  };

  const columns: ColumnDef<DeviceTableFeatures, Device>[] = [
    {
      id: "select",
      header: ({ table }) => (
        <Checkbox
          checked={table.getIsAllPageRowsSelected()}
          onCheckedChange={(value) => table.toggleAllPageRowsSelected(!!value)}
          aria-label={t("ui.selectAll")}
        />
      ),
      cell: ({ row }) => (
        <Checkbox
          checked={row.getIsSelected()}
          onCheckedChange={(value) => row.toggleSelected(!!value)}
          aria-label={t("ui.selectRow")}
        />
      ),
      enableSorting: false,
      enableHiding: false,
    },
    {
      accessorKey: "ip",
      header: ({ column }) => (
        <Button
          variant="ghost"
          onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
          className="h-8 px-2"
        >
          {t("dashboard.deviceTable.ip")}
          <ArrowUpDown className="ml-2 h-4 w-4" />
        </Button>
      ),
      cell: ({ row }) => (
        <a
          href={`http://${row.getValue("ip")}`}
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          aria-label={t("dashboard.deviceTable.openDeviceUi", {
            ip: row.getValue("ip"),
          })}
          className="font-mono text-sm hover:underline inline-flex items-center gap-1"
        >
          {row.getValue("ip")}
          <ExternalLink className="h-3 w-3 text-muted-foreground" />
        </a>
      ),
    },
    {
      id: "status",
      accessorFn: (device) => getStatusLabel(device),
      header: ({ column }) => (
        <Button
          variant="ghost"
          onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
          className="h-8 px-2"
        >
          {t("dashboard.deviceTable.status")}
          <ArrowUpDown className="ml-2 h-4 w-4" />
        </Button>
      ),
      cell: ({ row }) => getStatusBadge(row.original),
    },
    {
      id: "device_type",
      accessorFn: (device) =>
        [device.model_name, device.device_type].filter(Boolean).join(" "),
      header: ({ column }) => (
        <Button
          variant="ghost"
          onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
          className="h-8 px-2"
        >
          {t("dashboard.deviceTable.model")}
          <ArrowUpDown className="ml-2 h-4 w-4" />
        </Button>
      ),
      cell: ({ row }) => {
        const modelName = row.original.model_name;
        const deviceType = row.original.device_type;
        return (
          <div className="font-medium">
            {modelName || deviceType}
            {modelName && (
              <div className="font-mono text-xs text-muted-foreground break-all">
                {deviceType}
              </div>
            )}
          </div>
        );
      },
    },
    {
      accessorKey: "device_name",
      header: ({ column }) => (
        <Button
          variant="ghost"
          onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
          className="h-8 px-2"
        >
          {t("dashboard.deviceTable.deviceName")}
          <ArrowUpDown className="ml-2 h-4 w-4" />
        </Button>
      ),
      cell: ({ row }) => <div>{row.getValue("device_name") || "-"}</div>,
    },
    {
      accessorKey: "firmware_version",
      header: ({ column }) => (
        <Button
          variant="ghost"
          onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
          className="h-8 px-2"
        >
          {t("dashboard.deviceTable.firmwareVersion")}
          <ArrowUpDown className="ml-2 h-4 w-4" />
        </Button>
      ),
      cell: ({ row }) => (
        <div className="font-mono text-xs">
          {row.getValue("firmware_version")}
        </div>
      ),
    },
    {
      accessorKey: "response_time",
      header: ({ column }) => (
        <Button
          variant="ghost"
          onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
          className="h-8 px-2"
        >
          {t("dashboard.deviceTable.responseTime")}
          <ArrowUpDown className="ml-2 h-4 w-4" />
        </Button>
      ),
      cell: ({ row }) => {
        const responseTime = row.getValue("response_time") as number | null;
        return (
          <div className="text-sm">
            {responseTime ? `${responseTime.toFixed(3)}s` : "-"}
          </div>
        );
      },
    },
    {
      accessorKey: "last_seen",
      header: ({ column }) => (
        <Button
          variant="ghost"
          onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
          className="h-8 px-2"
        >
          {t("dashboard.deviceTable.lastSeen")}
          <ArrowUpDown className="ml-2 h-4 w-4" />
        </Button>
      ),
      cell: ({ row }) => {
        const lastSeen = row.getValue("last_seen") as string | null;
        return (
          <div className="text-sm">
            {lastSeen
              ? formatDistanceToNow(new Date(lastSeen), { addSuffix: true })
              : "-"}
          </div>
        );
      },
    },
  ];

  const table = useTable({
    features,
    data: devices,
    columns,
    onSortingChange: setSorting,
    onColumnVisibilityChange: setColumnVisibility,
    onRowSelectionChange: setRowSelection,
    globalFilterFn: "includesString",
    onGlobalFilterChange: setGlobalFilter,
    initialState: {
      pagination: {
        pageIndex: 0,
        pageSize,
      },
    },
    state: {
      sorting,
      globalFilter,
      columnVisibility,
      rowSelection,
    },
  });

  const selectedDevices = table
    .getFilteredSelectedRowModel()
    .rows.map((row) => row.original);

  const handleRowClick = (device: Device) => {
    navigate(`/devices/${device.ip}`);
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between space-y-2 sm:space-y-0">
          <div>
            <CardTitle>{t("dashboard.deviceTable.title")}</CardTitle>
            <CardDescription>
              {t("dashboard.deviceTable.description", {
                count: devices.filter((device) => !device.not_seen).length,
              })}
            </CardDescription>
          </div>
          <ScanTimestamp />
        </div>
      </CardHeader>
      <CardContent>
        <div className="space-y-4">
          {/* Filters and Actions */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between space-y-2 sm:space-y-0 sm:space-x-4">
            <Input
              placeholder={t("dashboard.deviceTable.filterDevices")}
              value={globalFilter}
              onChange={(e) => table.setGlobalFilter(String(e.target.value))}
              className="w-full sm:max-w-sm"
            />
            <div className="flex items-center space-x-2 flex-shrink-0">
              {selectedDevices.length > 0 && (
                <Button
                  onClick={() => onBulkAction(selectedDevices)}
                  variant="outline"
                  size="sm"
                >
                  {t("dashboard.deviceTable.bulkActions")} (
                  {selectedDevices.length})
                </Button>
              )}
              {onClear && (
                <Button onClick={onClear} variant="ghost" size="sm">
                  {t("dashboard.deviceTable.clearList")}
                </Button>
              )}
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="outline" size="sm">
                    {t("dashboard.deviceTable.columns")}{" "}
                    <ChevronDown className="ml-2 h-4 w-4" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  {table
                    .getAllColumns()
                    .filter((column) => column.getCanHide())
                    .map((column) => {
                      return (
                        <DropdownMenuCheckboxItem
                          key={column.id}
                          checked={column.getIsVisible()}
                          onCheckedChange={(value) =>
                            column.toggleVisibility(!!value)
                          }
                        >
                          {columnLabels[column.id] ?? column.id}
                        </DropdownMenuCheckboxItem>
                      );
                    })}
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </div>

          {/* Table */}
          <div className="rounded-md border">
            <Table>
              <TableHeader>
                {table.getHeaderGroups().map((headerGroup) => (
                  <TableRow key={headerGroup.id}>
                    {headerGroup.headers.map((header) => {
                      return (
                        <TableHead key={header.id}>
                          {header.isPlaceholder
                            ? null
                            : flexRender(
                                header.column.columnDef.header,
                                header.getContext(),
                              )}
                        </TableHead>
                      );
                    })}
                  </TableRow>
                ))}
              </TableHeader>
              <TableBody>
                {table.getRowModel().rows?.length ? (
                  table.getRowModel().rows.map((row) => (
                    <TableRow
                      key={row.id}
                      data-state={row.getIsSelected() && "selected"}
                      className={`cursor-pointer hover:bg-muted/50 ${
                        row.original.not_seen ? "opacity-60" : ""
                      }`}
                      onClick={() => handleRowClick(row.original)}
                    >
                      {row.getVisibleCells().map((cell) => (
                        <TableCell
                          key={cell.id}
                          className={densityClasses[density]}
                          onClick={(e) => {
                            // Prevent row click when interacting with checkbox
                            if (cell.column.id === "select") {
                              e.stopPropagation();
                            }
                          }}
                        >
                          {flexRender(
                            cell.column.columnDef.cell,
                            cell.getContext(),
                          )}
                        </TableCell>
                      ))}
                    </TableRow>
                  ))
                ) : (
                  <TableRow>
                    <TableCell
                      colSpan={columns.length}
                      className="h-24 text-center"
                    >
                      {t("dashboard.deviceTable.noDevices")}
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>

          {/* Pagination & Table Settings */}
          <div className="flex items-center justify-between py-4">
            <div className="flex items-center space-x-4">
              <div className="text-sm text-muted-foreground">
                {t("dashboard.deviceTable.rowsSelected", {
                  selected: table.getFilteredSelectedRowModel().rows.length,
                  total: table.getFilteredRowModel().rows.length,
                })}
              </div>
              <div className="flex items-center space-x-2">
                <span className="text-sm text-muted-foreground">Rows</span>
                <Select
                  value={pageSize.toString()}
                  onValueChange={(value) => {
                    const size = parseInt(value);
                    setPageSize(size);
                    table.setPageSize(size);
                    const current = loadAppSettings();
                    saveAppSettings({ ...current, tablePageSize: size });
                  }}
                >
                  <SelectTrigger className="h-8 w-[80px]">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {PAGE_SIZE_OPTIONS.map((size) => (
                      <SelectItem key={size} value={size.toString()}>
                        {size}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="flex items-center space-x-2">
                <span className="text-sm text-muted-foreground">Density</span>
                <Select
                  value={density}
                  onValueChange={(value: TableDensity) => {
                    setDensity(value);
                    const current = loadAppSettings();
                    saveAppSettings({ ...current, tableDensity: value });
                  }}
                >
                  <SelectTrigger className="h-8 w-[120px]">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {DENSITY_OPTIONS.map((opt) => (
                      <SelectItem key={opt} value={opt}>
                        {opt.charAt(0).toUpperCase() + opt.slice(1)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="space-x-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => table.previousPage()}
                disabled={!table.getCanPreviousPage()}
              >
                {t("dashboard.deviceTable.previous")}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => table.nextPage()}
                disabled={!table.getCanNextPage()}
              >
                {t("dashboard.deviceTable.next")}
              </Button>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
