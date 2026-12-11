import { describe, it, expect } from 'vitest';
import { HELP_LESSONS, HELP_GROUPS, resolveText, lessonsForGroup, isLessonAvailable } from '../data/helpLessons';

describe('help lesson data', () => {
  it('has at least the first three lessons', () => {
    expect(HELP_LESSONS.map((l) => l.id)).toEqual(['sell-from-tile', 'sell-keypad-amount', 'fix-cart']);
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

  it('groups without lessons have no entries', () => {
    expect(lessonsForGroup('closing', {})).toEqual([]);
  });
});
