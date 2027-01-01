export const RESULT_CHART_WIDTH = 1100;
export const RESULT_CHART_PADDING = {
  left: 58,
  right: 28,
  top: 26,
  bottom: 34,
} as const;

export function steppedIntervalPath(
  values: readonly number[],
  x: (index: number) => number,
  y: (value: number) => number,
): string {
  if (values.length < 2) return "";
  let path = `M${x(0).toFixed(2)},${y(values[1]).toFixed(2)}`;
  for (let index = 1; index < values.length; index += 1) {
    if (index > 1 && values[index] !== values[index - 1]) {
      path += `V${y(values[index]).toFixed(2)}`;
    }
    path += `H${x(index).toFixed(2)}`;
  }
  return path;
}
