// Printed-receipt calibration in printer dots (ESC 3 n line pitch, ESC J n after separators).
// Ranges and defaults must match RECEIPT_CALIBRATION_RANGES and LINE_DOTS_FONT_* in
// backend/services/escpos_service.py.
export const RECEIPT_CALIBRATION = {
  lineDotsA: { min: 20, max: 60, default: 28 },
  lineDotsB: { min: 16, max: 50, default: 21 },
  separatorDots: { min: 0, max: 40 },
  feedLines: { min: 0, max: 10 }
};

export const SEPARATOR_PRESET_DOTS = { compact: 0, standard: 6, spacious: 16 };

const clamp = (value, { min, max }, fallback) => {
  const n = parseInt(value, 10);
  return Number.isFinite(n) ? Math.min(max, Math.max(min, n)) : fallback;
};

// Font B for the compact receipt font, Font A otherwise (same rule as _do_print_receipt).
export function receiptLineDots(config) {
  const compact = String(config?.receiptFontSize || 'compact').toLowerCase() !== 'standard';
  const range = compact ? RECEIPT_CALIBRATION.lineDotsB : RECEIPT_CALIBRATION.lineDotsA;
  const saved = compact ? config?.receiptLineDotsB : config?.receiptLineDotsA;
  return { key: compact ? 'receiptLineDotsB' : 'receiptLineDotsA', range, dots: clamp(saved, range, range.default) };
}

// The calibrated dots, or the preset's dots while no number is saved.
export function receiptSeparatorDots(config) {
  const preset = SEPARATOR_PRESET_DOTS[config?.receiptSeparatorSpacing] ?? SEPARATOR_PRESET_DOTS.standard;
  if (config?.receiptSeparatorDots === null || config?.receiptSeparatorDots === undefined) return preset;
  return clamp(config.receiptSeparatorDots, RECEIPT_CALIBRATION.separatorDots, preset);
}
