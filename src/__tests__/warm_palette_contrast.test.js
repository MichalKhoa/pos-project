import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';

const tokens = readFileSync('src/styles/tokens.css', 'utf8');

// Reads the warm palette blocks from tokens.css and checks WCAG contrast, so an
// edit that breaks readability fails here. Light mode needs 4.5:1 for white
// button text. In dark mode accent fills are used as both text and background,
// so 3:1 (large bold text and UI parts) is the floor there; plain text needs 4.5:1.

const escapeRe = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

function block(selector) {
  const m = tokens.match(new RegExp(`(?:^|\\n)${escapeRe(selector)}\\s*\\{([^}]*)\\}`));
  if (!m) throw new Error(`Missing block: ${selector}`);
  const vars = {};
  for (const [, k, v] of m[1].matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) vars[k] = v.trim();
  return vars;
}

function lum(hex) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(c => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a, b) {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const ACCENT_IDS = ['charcoal', 'emerald', 'blue', 'amber', 'rose', 'purple', 'indigo'];
const FILLS = ['--accent-blue', '--accent-blue-hover', '--accent-emerald', '--accent-emerald-hover',
  '--accent-amber', '--accent-amber-hover', '--accent-rose', '--accent-rose-hover'];
const TEXTS = ['--text-primary', '--text-secondary', '--text-muted'];
const SURFACES = ['--bg-main', '--bg-card', '--bg-input', '--bg-card-hover'];

const MODES = [
  {
    name: 'warm light',
    vars: () => block("[data-palette='warm']"),
    fillMin: 4.5,
    accentSelector: id => `[data-palette='warm'][data-accent='${id}']`
  },
  {
    name: 'warm dark',
    vars: () => ({ ...block("[data-palette='warm']"), ...block("[data-palette='warm'][data-theme='dark']") }),
    fillMin: 3,
    accentSelector: id => `[data-palette='warm'][data-theme='dark'][data-accent='${id}']`
  }
];

describe.each(MODES)('$name palette contrast', mode => {
  const v = mode.vars();

  it('body, secondary and muted text are readable on every surface', () => {
    for (const t of TEXTS) {
      for (const s of SURFACES) {
        expect(contrast(v[t], v[s]), `${t} on ${s}`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  it('success and warning text are readable on cards', () => {
    for (const t of ['--text-success', '--text-warning', '--text-danger', '--text-info']) {
      expect(contrast(v[t], v['--bg-card']), t).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('white text is readable on accent fills, and fills stand out from the card', () => {
    for (const f of FILLS) {
      expect(contrast('#ffffff', v[f]), `white on ${f}`).toBeGreaterThanOrEqual(mode.fillMin);
    }
    for (const f of ['--accent-blue', '--accent-emerald', '--accent-amber', '--accent-rose']) {
      expect(contrast(v[f], v['--bg-card']), `${f} on card`).toBeGreaterThanOrEqual(3);
    }
  });

  it('every accent highlight has readable text', () => {
    const sets = [v, ...ACCENT_IDS.map(id => block(mode.accentSelector(id)))];
    for (const s of sets) {
      expect(
        contrast(s['--accent-highlight-text'], s['--accent-highlight']),
        `${s['--accent-highlight']} / ${s['--accent-highlight-text']}`
      ).toBeGreaterThanOrEqual(mode.fillMin);
    }
  });
});
