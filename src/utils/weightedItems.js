/**
 * With the weighted-items switch off the shop sells pieces only, so a preset
 * that was stored as weighted is treated as a piece item (unit 'ks').
 */
export function asPieceUnlessWeighted(preset, weightedItemsEnabled) {
  if (weightedItemsEnabled || !preset) return preset;
  if (!(preset.isWeighted || preset.is_weighted || preset.unit === 'kg' || preset.unit === 'g')) return preset;
  return { ...preset, unit: 'ks', isWeighted: false, is_weighted: false };
}
