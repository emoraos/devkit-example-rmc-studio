// File version: 0.2.0
export function metricNumber(value, digits, unit = '') {
  return Number.isFinite(value) ? value.toFixed(digits) + unit : '—';
}

export function confidencePercent(value) {
  return Number.isFinite(value) && value >= 0 && value <= 1
    ? Math.round(value * 100) + '%'
    : '—';
}

export function hasRateSamples(rows) {
  return rows.some((row) => row.slice(1).some((value) => value !== null));
}
