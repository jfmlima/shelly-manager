export function formatValue(
  value: number | undefined,
  decimals: number,
  unit: string,
) {
  if (value == null) return `--${unit}`;
  return `${value.toFixed(decimals)}${unit}`;
}
