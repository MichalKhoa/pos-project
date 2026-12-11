import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';

describe('cart line flash', () => {
  it('keeps the slide-in animation while flashing, so it does not replay when the flash ends', () => {
    const css = readFileSync('src/styles/register.css', 'utf8');
    const rule = css.match(/\.cart-item-card\.is-flash\s*\{([^}]*)\}/)[1];
    expect(rule).toMatch(/animation:\s*cartItemSlideIn[^,;]*,\s*cartItemFlash/);
  });
});
