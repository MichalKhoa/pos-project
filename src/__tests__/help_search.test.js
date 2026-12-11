import { describe, it, expect } from 'vitest';
import { HELP_LESSONS } from '../data/helpLessons';
import { HELP_KEYWORDS } from '../data/helpKeywords';
import { normalize, buildIndex, search, makeSearcher } from '../utils/helpSearch';
import evalSet from './fixtures/help_eval.json';

// Shop setup the eval set assumes: lock screen on, 3-column register (parents' layout)
const SHOP = { lockScreenEnabled: true, registerLayout: 'three_column' };

describe('normalize', () => {
  it('drops accents and case, maps đ, collapses spaces', () => {
    expect(normalize('  Khách ĐỔI   hàng! ')).toBe('khach doi hang');
    expect(normalize('Hóa đơn')).toBe('hoa don');
    expect(normalize(null)).toBe('');
  });

  it('gives the same result for accented and unaccented input', () => {
    expect(normalize('Tạm giữ đơn')).toBe(normalize('tam giu don'));
  });

  it('gives the same result for composed and decomposed accents', () => {
    expect(normalize('tạm'.normalize('NFC'))).toBe(normalize('tạm'.normalize('NFD')));
  });
});

describe('keyword data', () => {
  it('has keywords only for real lessons, and every lesson has some', () => {
    const ids = HELP_LESSONS.map((l) => l.id);
    expect(Object.keys(HELP_KEYWORDS).filter((k) => !ids.includes(k))).toEqual([]);
    for (const id of ids) expect(HELP_KEYWORDS[id]?.length, id).toBeGreaterThanOrEqual(8);
  });

  it('has no empty phrase and no phrase shared by two lessons', () => {
    const owner = new Map();
    const clashes = [];
    for (const [id, phrases] of Object.entries(HELP_KEYWORDS)) {
      for (const p of phrases) {
        const n = normalize(p);
        expect(n, `${id}: "${p}"`).toBeTruthy();
        if (owner.has(n) && owner.get(n) !== id) clashes.push(`"${p}" in ${owner.get(n)} and ${id}`);
        owner.set(n, id);
      }
    }
    expect(clashes).toEqual([]);
  });

  it('has no duplicate phrase inside one lesson', () => {
    for (const [id, phrases] of Object.entries(HELP_KEYWORDS)) {
      const norms = phrases.map(normalize);
      expect(new Set(norms).size, id).toBe(norms.length);
    }
  });
});

describe('search', () => {
  const ask = makeSearcher(SHOP);

  it('returns none for an empty or filler-only question', () => {
    expect(ask('').decision).toBe('none');
    expect(ask('   ').decision).toBe('none');
    expect(ask('tôi và cho').decision).toBe('none');
  });

  it('finds a lesson without accents and with a small typo', () => {
    expect(ask('tam giu don').candidates).toContain('park-cart');
    expect(ask('hoan tien').candidates).toContain('refund');
    expect(ask('khach muon hoan tiên').candidates).toContain('refund');
  });

  it('starts at once only for a strong, clear match', () => {
    const r = ask('in lại hóa đơn');
    expect(r.decision).toBe('direct');
    expect(r.top).toBe('receipt-reprint');
    expect(r.candidates).toEqual(['receipt-reprint']);
  });

  it('offers at most three candidates for a vague question', () => {
    const r = ask('hóa đơn');
    expect(r.decision).toBe('choose');
    expect(r.candidates.length).toBeLessThanOrEqual(3);
  });

  it('never offers a lesson the shop cannot show', () => {
    const noLock = makeSearcher({ registerLayout: 'two_column' });
    expect(noLock('màn hình bị khóa').candidates).not.toContain('trouble-locked');
    expect(noLock('bỏ tiền vào két').candidates).not.toContain('cash-movement');
  });

  it('uses shop-added keywords', () => {
    const withExtra = makeSearcher(SHOP, { refund: ['khách đổi ý'] });
    expect(withExtra('khách đổi ý').candidates).toContain('refund');
  });

  it('weighs a rare word above a common one', () => {
    const index = buildIndex([
      { id: 'a', phrases: ['hàng hóa'] },
      { id: 'b', phrases: ['hàng lạ'] },
      { id: 'c', phrases: ['hàng cũ'] }
    ]);
    expect(search('món lạ', index).ranked[0].id).toBe('b');
  });
});

describe('eval set', () => {
  const ask = makeSearcher(SHOP);
  const rows = evalSet.map((row) => ({ ...row, result: ask(row.q) }));
  const asked = rows.filter((r) => r.expect);

  it('never starts the wrong lesson directly', () => {
    const wrong = rows.filter((r) => r.result.decision === 'direct' && r.result.top !== r.expect);
    expect(wrong.map((r) => `${r.q} -> ${r.result.top}`)).toEqual([]);
  });

  // allowChoose: accent-free words collide ("thời" and "thối" are both "thoi"), so a weak "Ý bạn là" is allowed
  it('offers nothing for an off-topic question', () => {
    const off = rows.filter((r) => !r.expect && !r.allowChoose && r.result.decision !== 'none');
    expect(off.map((r) => `${r.q} -> ${r.result.candidates}`)).toEqual([]);
  });

  it('has the expected lesson among the candidates for most questions', () => {
    const missed = asked.filter((r) => !r.result.candidates.includes(r.expect));
    const rate = 1 - missed.length / asked.length;
    expect(missed.map((r) => `${r.q} -> ${r.result.candidates}`), `hit rate ${rate.toFixed(2)}`).toEqual([]);
    expect(rate).toBeGreaterThanOrEqual(0.9);
  });

  it('only uses lesson ids that exist', () => {
    const ids = new Set(HELP_LESSONS.map((l) => l.id));
    for (const r of asked) expect(ids.has(r.expect), r.q).toBe(true);
  });
});
