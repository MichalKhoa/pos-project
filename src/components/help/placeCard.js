// Where the coach card goes so it never covers the target. Pure, so it is easy to test.
// rect: target box. card: {width,height}. vp: {width,height}. Returns {top,left,side}.
// side = where the card sits relative to the target; 'center' = no target to point at.
export function placeCard(rect, card, vp, gap = 16, margin = 8) {
  const clampX = (x) => Math.max(margin, Math.min(x, vp.width - card.width - margin));
  const clampY = (y) => Math.max(margin, Math.min(y, vp.height - card.height - margin));
  const centered = { top: clampY((vp.height - card.height) / 2), left: clampX((vp.width - card.width) / 2), side: 'center' };
  if (!rect) return centered;

  const midX = rect.left + rect.width / 2 - card.width / 2;
  const midY = rect.top + rect.height / 2 - card.height / 2;
  const tries = [
    ['below', rect.bottom + gap + card.height + margin <= vp.height, { top: rect.bottom + gap, left: clampX(midX) }],
    ['above', rect.top - gap - card.height >= margin, { top: rect.top - gap - card.height, left: clampX(midX) }],
    ['right', rect.right + gap + card.width + margin <= vp.width, { top: clampY(midY), left: rect.right + gap }],
    ['left', rect.left - gap - card.width >= margin, { top: clampY(midY), left: rect.left - gap - card.width }]
  ];
  const hit = tries.find(([, fits]) => fits);
  if (hit) return { ...hit[2], side: hit[0] };
  // Target fills the screen: sit at the bottom edge, no arrow
  return { top: clampY(vp.height - card.height - margin), left: clampX(midX), side: 'center' };
}
