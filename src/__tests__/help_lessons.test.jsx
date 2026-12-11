import { describe, it, expect } from 'vitest';
import { HELP_LESSONS, HELP_GROUPS, FINAL_CONFIRM_ANCHORS, resolveText, lessonsForGroup, isLessonAvailable } from '../data/helpLessons';
import { isStepDone } from '../hooks/useHelp';

// Component sources, to prove every anchor a lesson points at really exists
const sources = Object.values(import.meta.glob('../components/**/*.jsx', { query: '?raw', import: 'default', eager: true })).join('\n');
const anchorOf = (selector) => selector?.match(/data-(?:tour|testid)="([^"]+)"/)?.[1];
const targetsOf = (step) => (Array.isArray(step.target) ? step.target : step.target ? [step.target] : []);

describe('help lesson data', () => {
  it('has the ten lessons and the trouble cards', () => {
    expect(HELP_LESSONS.map((l) => l.id)).toEqual([
      'sell-from-tile', 'sell-keypad-amount', 'fix-cart', 'discount', 'take-payment', 'receipt-print-or-skip',
      'receipt-reprint', 'park-cart', 'refund', 'cash-movement', 'end-of-day',
      'trouble-printer', 'trouble-unsent', 'trouble-card-terminal', 'trouble-wrong-sale', 'trouble-locked', 'trouble-text-size'
    ]);
  });

  it('every lesson title and step has Vietnamese text', () => {
    for (const lesson of HELP_LESSONS) {
      expect(lesson.title.vi?.trim(), lesson.id).toBeTruthy();
      expect(lesson.steps.length).toBeGreaterThan(0);
      lesson.steps.forEach((step, i) => {
        expect(step.text.vi?.trim(), `${lesson.id} step ${i}`).toBeTruthy();
      });
    }
  });

  it('every {{label}} resolves to a Vietnamese app label', () => {
    for (const lesson of HELP_LESSONS) {
      for (const step of lesson.steps) {
        expect(resolveText(step.text.vi), lesson.id).not.toMatch(/\{\{/);
      }
    }
    expect(resolveText('Bấm {{payment.cash}}.')).toBe('Bấm “Tiền mặt”.');
  });

  it('every lesson belongs to a known group', () => {
    const ids = HELP_GROUPS.map((g) => g.id);
    for (const l of HELP_LESSONS) expect(ids).toContain(l.group);
  });

  it('a lesson whose requires flag is off is not offered', () => {
    const lesson = { id: 'x', group: 'sell', requires: 'inventoryEnabled', title: { vi: 'x' }, steps: [] };
    expect(isLessonAvailable(lesson, { inventoryEnabled: false })).toBe(false);
    expect(isLessonAvailable(lesson, { inventoryEnabled: true })).toBe(true);
    expect(isLessonAvailable(lesson, null)).toBe(false);
  });

  it('every group has lessons', () => {
    for (const g of HELP_GROUPS) expect(lessonsForGroup(g.id, { lockScreenEnabled: true, registerLayout: 'three_column' }).length, g.id).toBeGreaterThan(0);
  });

  it('flags and the register layout gate lessons', () => {
    const ids = (cfg) => HELP_LESSONS.filter((l) => isLessonAvailable(l, cfg)).map((l) => l.id);
    expect(ids({})).not.toContain('cash-movement'); // two columns is the default and has no cash button
    expect(ids({ registerLayout: 'two_column' })).not.toContain('cash-movement');
    expect(ids({ registerLayout: 'three_column' })).toContain('cash-movement');
    expect(ids({})).not.toContain('trouble-locked');
    expect(ids({ lockScreenEnabled: true })).toContain('trouble-locked');
    expect(isLessonAvailable({ requires: { registerLayout: 'three_column' } }, null)).toBe(false);
  });

  it('every anchor a lesson points at exists in a component', () => {
    for (const lesson of HELP_LESSONS) {
      for (const step of lesson.steps) {
        for (const sel of targetsOf(step)) {
          const name = anchorOf(sel);
          expect(name, `${lesson.id}: ${sel}`).toBeTruthy();
          expect(sources.includes(`"${name}"`) || sources.includes(`'${name}'`), `${lesson.id}: ${name}`).toBe(true);
        }
      }
    }
  });

  it('only waits for events the engine understands', () => {
    const modals = ['payment', 'custom', 'discount', 'refund', 'cash', 'zreport', 'shutdown', 'parked'];
    const tabs = ['register', 'history'];
    for (const lesson of HELP_LESSONS) {
      for (const step of lesson.steps) {
        const on = step.advanceOn;
        const ok = on === 'next' || on === 'cartChanged'
          || (on.startsWith('modalOpen:') && modals.includes(on.slice(10)))
          || (on.startsWith('tabOpen:') && tabs.includes(on.slice(8)));
        expect(ok, `${lesson.id}: ${on}`).toBe(true);
      }
    }
  });

  it('SAFETY: no step points at a button that finishes something real', () => {
    for (const lesson of HELP_LESSONS) {
      lesson.steps.forEach((step, i) => {
        for (const sel of targetsOf(step)) {
          expect(FINAL_CONFIRM_ANCHORS, `${lesson.id} step ${i}`).not.toContain(anchorOf(sel));
        }
      });
    }
    // the guard itself works: those anchors are real buttons in the app
    for (const name of FINAL_CONFIRM_ANCHORS) expect(sources.includes(`data-tour="${name}"`), name).toBe(true);
  });

  it('SAFETY: a lesson that opens a payment, refund, cash, Z report or shutdown window ends by closing it', () => {
    const risky = ['payment', 'refund', 'cash', 'zreport', 'shutdown'];
    const closers = ['payment-close', 'refund-close', 'cash-close', 'zreport-close', 'shutdown-cancel'];
    for (const lesson of HELP_LESSONS) {
      const opens = lesson.steps.some((st) => risky.some((m) => st.advanceOn === `modalOpen:${m}`));
      if (!opens) continue;
      const last = lesson.steps[lesson.steps.length - 1];
      expect(closers, lesson.id).toContain(anchorOf(last.target));
      expect(last.advanceOn, lesson.id).toBe('next');
    }
  });

  it('SAFETY: every "do not press" step names the final button and says so', () => {
    const text = (id, i) => resolveText(HELP_LESSONS.find((l) => l.id === id).steps[i].text.vi);
    expect(text('take-payment', 6)).toMatch(/Đừng bấm.*Hoàn tất & in hóa đơn.*Hoàn tất không in/);
    expect(text('refund', 6)).toMatch(/đừng bấm/);
    expect(text('cash-movement', 4)).toMatch(/đừng bấm/);
    expect(text('end-of-day', 3)).toMatch(/đừng bấm/);
    expect(text('end-of-day', 6)).toMatch(/đừng bấm/);
  });

  it('a step waits for a tab to open', () => {
    expect(isStepDone({ advanceOn: 'tabOpen:history' }, '', { activeTab: 'history' })).toBe(true);
    expect(isStepDone({ advanceOn: 'tabOpen:history' }, '', { activeTab: 'register' })).toBe(false);
  });
});
