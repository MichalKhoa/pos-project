// Rule-based matcher for the help bot (docs/plans/AI_HELPER_PLAN.md, Part A). No network, no AI.
// A question is scored against every lesson's keyword phrases. Accents and case are ignored.
import { HELP_LESSONS, isLessonAvailable } from '../data/helpLessons.js';
import { HELP_KEYWORDS } from '../data/helpKeywords.js';

// Decision thresholds, tuned on src/__tests__/fixtures/help_eval.json. Change them with that set.
export const MIN_SCORE = 1.2; // below this a lesson is not offered at all
export const DIRECT_SCORE = 3; // top lesson this strong and clearly ahead starts at once
export const DIRECT_GAP = 0.35; // (top - second) / top needed for a direct start
export const CANDIDATE_RATIO = 0.5; // a candidate scores at least this share of the top
export const MAX_CANDIDATES = 3;
const FUZZY_MIN_LEN = 5; // typo tolerance only for longer words; accent-free Vietnamese words are short

// Lowercase, no accents, đ as d, only a-z0-9 and single spaces. The log stores this as norm_text.
export const normalize = (s) =>
  String(s ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/g, 'd')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();

// Filler words. Never add "the" (thẻ, card), "la" (lạ, odd), "khong" or "in" (print): they carry
// meaning once accents are gone.
const STOP = new Set([
  'toi', 'minh', 'va', 'cua', 'de', 'thi', 'ma', 'nao', 'sao', 'lam', 'muon', 'can', 'nhu',
  'oi', 'vay', 'nhe', 'a', 'cho', 'duoc'
]);

const wordsOf = (norm) => [...new Set(norm.split(' ').filter((w) => w && !STOP.has(w)))];

// Edit distance of at most 1 (one insert, delete or replace)
function withinOne(a, b) {
  if (a === b) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  let j = 0;
  let edits = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { i++; j++; continue; }
    if (++edits > 1) return false;
    if (a.length > b.length) i++;
    else if (b.length > a.length) j++;
    else { i++; j++; }
  }
  return edits + (a.length - i) + (b.length - j) <= 1;
}

const wordMatch = (q, k) => {
  if (q === k) return 1;
  return q.length >= FUZZY_MIN_LEN && k.length >= FUZZY_MIN_LEN && withinOne(q, k) ? 0.7 : 0;
};

/**
 * @param {{id: string, phrases: string[]}[]} entries one per lesson that can be offered
 */
export function buildIndex(entries) {
  const items = entries.map(({ id, phrases }) => {
    const keywords = phrases
      .map((p) => { const norm = normalize(p); return { norm, words: wordsOf(norm) }; })
      .filter((k) => k.words.length > 0);
    return { id, keywords, vocab: [...new Set(keywords.flatMap((k) => k.words))] };
  });
  // A word that appears in few lessons is worth more than one that appears in many
  const df = new Map();
  for (const item of items) {
    for (const w of item.vocab) df.set(w, (df.get(w) || 0) + 1);
  }
  const weight = (w) => Math.log(1 + items.length / (df.get(w) || 1));
  return { items, weight };
}

function keywordScore(keyword, qWords, qNorm, weight) {
  let total = 0;
  let matched = 0;
  for (const w of keyword.words) {
    const wt = weight(w);
    total += wt;
    matched += wt * Math.max(0, ...qWords.map((q) => wordMatch(q, w)));
  }
  if (matched === 0) return 0;
  const score = (matched * matched) / total; // matched weight, scaled by how much of the phrase was matched
  const contiguous = keyword.words.length > 1 && ` ${qNorm} `.includes(` ${keyword.norm} `);
  return contiguous ? score * 1.25 : score;
}

/**
 * @returns {{decision: 'direct'|'choose'|'none', top: string|null, score: number, gap: number,
 *            candidates: string[], ranked: {id: string, score: number}[]}}
 */
export function search(query, index) {
  const none = { decision: 'none', top: null, score: 0, gap: 0, candidates: [], ranked: [] };
  const qNorm = normalize(query);
  const qWords = wordsOf(qNorm);
  if (qWords.length === 0) return none;

  const ranked = index.items
    .map((item) => {
      const best = Math.max(0, ...item.keywords.map((k) => keywordScore(k, qWords, qNorm, index.weight)));
      // The less of the question a lesson explains, the less sure we are
      const understood = qWords.filter((q) => item.vocab.some((v) => wordMatch(q, v) > 0)).length / qWords.length;
      return { id: item.id, score: best * (0.6 + 0.4 * understood) };
    })
    .filter((r) => r.score > 0)
    .sort((a, b) => b.score - a.score);
  const [first, second] = ranked;
  if (!first || first.score < MIN_SCORE) return { ...none, ranked };

  const gap = second ? (first.score - second.score) / first.score : 1;
  const base = { top: first.id, score: first.score, gap, ranked };
  if (first.score >= DIRECT_SCORE && gap >= DIRECT_GAP) return { ...base, decision: 'direct', candidates: [first.id] };
  const candidates = ranked
    .filter((r) => r.score >= MIN_SCORE && r.score >= first.score * CANDIDATE_RATIO)
    .slice(0, MAX_CANDIDATES)
    .map((r) => r.id);
  return { ...base, decision: 'choose', candidates };
}

/**
 * Searcher for the lessons this shop can show (store config gates, as in the drawer).
 * `extra` is shop-added keywords by lesson id, e.g. { refund: ['khách đổi ý'] } (from the review).
 */
export function makeSearcher(storeConfig, extra = {}) {
  const entries = HELP_LESSONS
    .filter((l) => isLessonAvailable(l, storeConfig))
    .map((l) => ({ id: l.id, phrases: [l.title.vi, ...(HELP_KEYWORDS[l.id] || []), ...(extra[l.id] || [])] }));
  const index = buildIndex(entries);
  return (query) => search(query, index);
}
