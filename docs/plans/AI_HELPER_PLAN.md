# Help bot for the shop owners: rule-based first, Gemini as helper, log that improves it

Goal: a parent types or says a question in Vietnamese ("khách muốn trả lại hàng") and
the app starts the matching guided lesson on the real screen. Builds on the manual
(`docs/plans/USER_MANUAL_PLAN.md`, Phases 0 to 3 merged). This is its Phase 6.

Status (2026-12-11): 6a and 6b built (keywords, matcher, drawer search box, log tables and endpoints; branch `feat/help-bot`).
Not built yet: Gemini (6c), review screen and shop keywords endpoint writes (6d).
The keywords and the eval set are machine-written drafts and need a native Vietnamese read.

**Scope decision (2026-12-11): typed text only for now.** Voice (Part E) and a local
embedding model (see "Later") are deferred. Phases 6a to 6d are the work.

## Decisions so far

- **Rule-based bot first.** It is free, offline, instant and cannot invent answers.
- **Gemini is a helper, not the base.** The owner has a free Gemini API allowance of
  about 500 to 1000 calls a month, depending on the model. The design stays under it.
- **The AI only routes.** It returns a lesson id from a fixed list, or "none". It never
  writes advice and never acts. The app shows the lesson's own title, so the parent
  only ever reads text the owner wrote.
- **Every question is logged** (text only). The log is how the bot gets better.
- **Improvement loop:** once in a while the owner reviews the log, approves new
  keywords, and the bot learns them without a new release.
- Vietnamese only, same as the manual.

## How a question flows

1. Parent types in the help drawer search box (or, later, speaks).
2. Local matcher scores every lesson and trouble card.
3. Decision by score:
   - **Clear winner** (high score and a clear gap to the second): start that lesson at
     once. No AI call.
   - **A few candidates**: show the top 3 as big buttons, plus "Không đúng? Hỏi trợ lý"
     when the AI is allowed (see "When the AI is called").
   - **No match**: show "Không tìm thấy" with the AI button (or an automatic AI call
     when the rules below allow it) and the full lesson list. Always show "Gọi chủ" text
     as last resort.
4. The parent taps a lesson. The existing lesson engine runs.
5. The outcome is logged.

### When the AI is called ("based on some factors")

The AI is called only when all of these hold:

- the AI is switched on in settings and a key is set;
- local result is "no match", or the parent tapped "Hỏi trợ lý" / "none of these";
- the question has at least 2 words (no AI call for a stray tap or one letter);
- the normalised question is not already in the answer cache (same question, no new call);
- the monthly counter is under the cap (default 80% of the configured limit; the
  rest is kept for the review in the improvement loop);
- last AI call was more than 5 seconds ago (stops double taps);
- the PC is online. On any error or a timeout of 8 seconds: no retry, show the local
  list, log `ai_error`.

### AI call shape

- Backend only: `POST /help/ask` with `{question, screen}`. The key never reaches the
  browser.
- Prompt: lesson and card ids, titles and keywords only. About 2 to 3 thousand tokens,
  identical each time. No lesson step text, no sale data, no customer data.
- Output forced to a JSON schema with an enum of valid ids plus `"none"`; backend
  checks it again and falls back to `none` on anything else.
- Verify at build time (not checked yet): current model names and which are free,
  structured output support, audio input format and size, free tier terms on prompt
  use, quota per model. Model name lives in a setting so it can be switched.

## Parts

### A. Keywords and matcher (frontend, no API)

- `src/data/helpKeywords.js`: `{ lessonId: ['trả hàng', 'hoàn tiền', 'khách đổi', ...] }`.
  A separate file, not inside `helpLessons.js`, so reviewing and editing keywords never
  touches lesson text. Same rule as the manual: stays out of `translations.js`.
- `src/utils/helpSearch.js`: `normalize()` lowercases, strips accents with NFD and
  maps đ to d (so "tra hang" works); split into words; score by keyword overlap with a
  small typo tolerance (edit distance 1 on words of 4+ letters); returns ranked
  `[{id, score}]` plus the gap between first and second.
- `HelpDrawer.jsx`: search box at the top, results as big buttons, "Không tìm thấy"
  state. Existing lesson list stays below.
- Shop-added keywords (Part D) merge in at runtime from `GET /help/keywords`.
- Tests: normalize; scoring; threshold and gap decisions; every lesson and card has at
  least 3 keywords; the eval set (below) reaches the target rate.
- Risk to check first: `src/utils/keyboardOwner.js` and the barcode scanner auto-focus
  may steal keystrokes from the search box. The box must own the keyboard while the
  drawer is open. Also check the Windows touch keyboard appears on tap.

### B. Question log (backend)

- Tables, columns, outcomes and queries are in "Database design" below.
- Models in `backend/models.py`; tables are created by the existing startup code
  (`run_schema_migrations` runs `Base.metadata.create_all`), so no migration is written.
- `backend/routers/help.py`, registered in `backend/main.py`:
  - `POST /help/log` (no PIN; the drawer writes it; returns the row id),
  - `PUT /help/log/{id}` (PUT, not PATCH: the backend CORS list has no PATCH; no PIN; only `outcome` and `lesson_id`, only for a row
    younger than 10 minutes, only to the values in the transition table below),
  - `GET /help/log` and `GET /help/log/export` (admin PIN, JSON or CSV),
  - `GET /help/keywords` (no PIN; active shop keywords for the matcher),
  - `GET /help/usage` (admin PIN; calls this month, cap).
- Retention and privacy: see "Database design".
- "Confirmed" signal: an AI suggestion counts as confirmed only when the parent taps it
  and starts the lesson (`outcome` moves from `ai_suggested` to `ai_matched`).
- Tests: write and read; truncation to 200; retention purge; PIN required on reads;
  PUT refuses old rows and bad transitions; no log row ever holds sale or customer
  fields.

### C. Gemini fallback (backend + small frontend change)

- Settings (Settings > a new "Trợ lý" block, under the admin PIN, owner-only, Czech or
  Vietnamese labels via `translations.js`): switch on/off, API key, model name,
  monthly limit. Store in `store_config`; encrypt the key with
  `security_utils.encrypt_secret` like the EET certificate password; the config
  GET returns only `hasHelpAiKey`, never the key.
- Counter: count `help_questions` rows with `ai_called` in the current month. No
  separate counter table. Show "Đã dùng 312 / 800" in settings.
- Answer cache: map of normalised question to lesson id, kept in memory and filled from
  confirmed rows at startup, so a repeated question never costs a call.
- `POST /help/ask` applies the factors above, makes the call, validates, logs, returns
  `{lessonId | null, reason}`.
- Frontend: "Hỏi trợ lý" button and the automatic fallback; a plain "đang tìm..." state
  with a spinner, then lesson buttons.
- Tests: factors (quota, throttle, short text, cache hit, offline, disabled); the
  schema guard turns a bad id into `none`; key never in any GET; mock the HTTP call,
  never hit the real API in tests.

### D. Improvement loop (the log teaches the bot)

Goal: unmatched and AI-matched questions turn into keywords, without a release.

- Table `help_keywords` (see "Database design"): shop-added keywords.
  `GET /help/keywords` (no PIN) feeds the matcher; a built-in keyword wins ties.
- Owner screen "Xem lại câu hỏi" (admin PIN), shown in Czech or Vietnamese:
  1. Groups the log: questions with no match, AI-matched and confirmed, picked from the
     list after a poor first score.
  2. A "Gợi ý" button makes ONE Gemini call with the unmatched questions (up to about
     100, deduplicated), the lesson list and the current keywords, and asks for
     `{question, lessonId | none, keyword}` suggestions in the same enum-guarded
     format. This call is counted against the monthly cap, which is why 20% of the cap
     stays reserved.
  3. Each suggestion shows the question and the lesson title; owner taps Approve (adds
     the phrase to `help_keywords`) or Skip. Nothing is added unattended.
  4. Confirmed AI matches are offered as suggestions without a new call.
- Cadence: owner reviews every few weeks. No scheduler; the screen shows "N câu hỏi
  mới chưa xem" as a hint only.
- Promotion: once in a while, phrases the owner approved are copied into
  `helpKeywords.js` (by a coding session using the export) so they ship in the next
  release and the eval set grows. Optional; the DB layer works without it.
- A question the review shows as a genuine gap (no lesson fits) goes on a list "new
  lessons wanted". That is the other output of the loop: it tells the owner which
  lesson to write next.
- Tests: approving adds a phrase and the matcher uses it; skipped suggestions are not
  added; a suggestion with an unknown lesson id is dropped; the review call respects
  the cap; nothing is added without an approve.

### E. Voice (deferred, not part of the current work)

Kept here for later. Not built unless the owner asks.

- Spike: record from the Tauri window (WebView2) with `MediaRecorder`; check the
  microphone permission in the Tauri config; clip limit about 10 seconds; check
  format and size accepted by Gemini audio input. If the window cannot record, drop
  voice, nothing else depends on it.
- If it works: a microphone button in the drawer, press and hold or tap to start and
  stop; the clip goes to `POST /help/ask` and is discarded after the reply. One call
  per clip. Only the transcript the model returns is logged.
- Measure: run the eval set spoken by the parents (real voices, shop noise) against
  the typed result before turning it on. If accuracy is poor, keep typing only.

## Database design

SQLite, same file as the shop data, so Litestream and the backup zips cover it. Two new
tables, created automatically at startup; both follow the existing conventions
(`Integer` autoincrement ids like `print_log` and `eet_audit_logs`, naive
`datetime.utcnow` timestamps). Phase 6c adds a few columns to `store_config`.

### Table `help_questions` (the log; one row per question)

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK, autoincrement | |
| `ts` | DateTime, not null, index | `datetime.utcnow` |
| `text` | String, not null | What the parent typed, cut to 200 characters in the API |
| `norm_text` | String, not null, index | Text after `normalize()` from `helpSearch.js` (lowercase, no accents, đ to d, spaces collapsed). The frontend computes it and sends it, so only one implementation exists. Used for the answer cache and for grouping in the review |
| `source` | String, not null, default `typed` | `voice` reserved for later (transcript only, never audio) |
| `screen` | String, nullable | Tab or open modal when asked, e.g. `register`, `history`, `modal:payment`. From `currentContext` |
| `outcome` | String, not null | See outcomes below |
| `lesson_id` | String, nullable | Lesson or card id the parent ended on, or the AI suggestion |
| `local_score` | Float, nullable | Best local score |
| `local_gap` | Float, nullable | Gap between first and second local score. With `local_score` it lets us tune the "clear winner" thresholds from real data |
| `ai_called` | Boolean, not null, default false | Counts toward the monthly cap |
| `ai_model` | String, nullable | Which model answered; matters once the model setting changes |
| `note` | String, nullable | Short reason, e.g. `offline`, `quota`, `short`, `disabled`, `throttled`, `timeout` |
| `review_status` | String, nullable | `NULL` (not reviewed), `approved`, `skipped`, `gap` (no lesson fits: wanted lesson) |
| `reviewed_at` | DateTime, nullable | |

Outcomes and how a row moves:

| Outcome | Meaning | Set by | Can move to |
|---|---|---|---|
| `local_direct` | Clear winner, lesson started at once | POST | none |
| `local_shown` | Top 3 buttons shown, nothing tapped yet | POST | `local_picked`, `ai_*` |
| `local_picked` | Parent tapped one of the 3 | PUT | none |
| `no_match` | Nothing matched and no AI call made (`note` says why) | POST | `ai_*` |
| `ai_suggested` | AI returned a lesson, not tapped yet | `/help/ask` | `ai_matched` |
| `ai_matched` | Parent tapped the AI suggestion (confirmed pair) | PUT | none |
| `ai_none` | AI returned `none` | `/help/ask` | none |
| `ai_error` | AI call failed or timed out | `/help/ask` | none |

One row per question: the drawer creates it with POST, `/help/ask` and the parent's tap
update it. The 10-minute rule on PUT stops later edits to history.

Indexes: `ts`, `norm_text`. Nothing else; the table stays small (about 10 questions a
day for 90 days is under 1,000 rows, well under 1 MB).

### Table `help_keywords` (shop-added keywords, from the review)

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK, autoincrement | |
| `lesson_id` | String, not null, index | A lesson or card id from `helpLessons.js` |
| `phrase` | String, not null | As approved, with accents, so the owner can read it. The matcher normalises it on load |
| `source` | String, not null | `review` (owner approved a suggestion), `ai_confirmed` (promoted from a confirmed AI pair), `manual` |
| `source_question_id` | Integer, nullable | Which log row it came from. Plain number, **no foreign key**: log rows are purged after 90 days and `PRAGMA foreign_keys=ON` would make the purge fail |
| `added_at` | DateTime, not null | |
| `active` | Boolean, not null, default true | Owner can switch a bad keyword off without deleting history |

Unique on (`lesson_id`, `phrase`). The matcher ignores a keyword whose `lesson_id` no
longer exists in `helpLessons.js` (a lesson renamed in code), so a stale row is harmless.

### `store_config` columns (added in 6c, listed here to keep the design in one place)

`help_ai_enabled` Boolean default false; `help_ai_api_key` String default `""`
(encrypted with `security_utils.encrypt_secret`, read with a decrypt method like the
certificate password); `help_ai_model` String default `""`; `help_ai_monthly_limit`
Integer default 800; `help_ai_reserve_percent` Integer default 20. The new columns are
added by the existing dynamic `ALTER TABLE` migration. `routers/config.py` builds its
response field by field, so the key is never returned unless someone adds it: add
`hasHelpAiKey` only.

### Queries the design must support

- **Month count:** `ai_called = 1 AND ts >= start of this month (UTC)`. No separate
  counter table; the log is the counter. Cost: restoring an old backup rewinds the
  count; acceptable for a soft cap on a free quota.
- **Answer cache:** `SELECT norm_text, lesson_id FROM help_questions WHERE outcome =
  'ai_matched'`, newest per `norm_text`, loaded at startup and updated in memory.
- **Review list:** `review_status IS NULL` and outcome in (`no_match`, `ai_none`,
  `ai_error`, `local_shown`), grouped by `norm_text` with a count and the newest `text`,
  most frequent first. Confirmed AI pairs (`ai_matched`) are listed separately.
- **New lessons wanted:** `review_status = 'gap'`, grouped by `norm_text`.

### Retention, backup and privacy

- Startup purge: delete `help_questions` older than 90 days, except rows with
  `review_status = 'gap'` (few, and they are the owner's to-do list). Approved keywords
  live in `help_keywords` and are never purged. Run it next to the existing startup
  housekeeping in `main.py`.
- **The log is not kept only on the shop PC.** It sits in the shop database, so it goes
  wherever the database goes: the backup zips, Litestream and the cloud backup if the
  owner has switched them on. It holds typed question text and nothing else (no sale,
  price, customer or receipt data, no audio), capped at 200 characters. Say this in the
  owner-facing settings text.
- Sales purge (`/sales/purge-all`) deletes only sale tables, so the help tables survive
  it. Restoring a backup restores the log and keywords as they were then.
- **Decision (2026-12-11): no delete-log button or endpoint.** The 90-day purge is the
  only removal.
- The eval set is a JSON file in the repo, not in the database.

## Eval set

- `src/__tests__/fixtures/help_eval.json`: about 30 Vietnamese questions with the
  expected lesson id (and some with `none`), written by the owner or a native speaker,
  mixed formal and casual, with and without accents, with typos.
- Test gate (Part A): the local bot reaches an agreed rate (start with 70% top-3 hit;
  raise as keywords grow). Part D adds every approved question to the set.
- Manual script, not in CI because it uses the free quota: runs the same set through
  `/help/ask` and prints accuracy. Run it before changing the prompt or model.

## Safety rules

- The model never receives sale, price, customer or receipt data. Only the question or
  audio, the screen name, and lesson ids, titles and keywords.
- The model never writes text the parent reads. Output is an id.
- The AI never starts or confirms a sale, payment, refund, print or shift close. It can
  only start a lesson, and lessons already pass the safety scan.
- Key: backend only, encrypted at rest, never returned by an API, never in git or logs.
- No audio is stored. Log text is capped, kept 90 days, local.
- The free tier may let the provider use prompts to improve its products. Read the
  current terms before switching it on, and decide about voice clips specifically.

## Phases

Each phase ends with the quality gates (`npm run test`, `npm run lint`, `npm run build`;
backend `python -m unittest discover -s backend/tests -p "test_*.py"` where touched),
`/code-review` at medium, then the phase handoff note.

| Phase | Work | Verify | Model, effort |
|---|---|---|---|
| 6a | Part A: keywords, matcher, drawer search; eval set drafted | tests and eval rate; checked in the browser in Vietnamese, including keyboard focus | Sonnet, medium |
| 6b | Part B: log table, endpoints, drawer writes the log, export, retention | backend and frontend tests; PIN checks | Sonnet, medium |
| 6c | Part C: Gemini fallback, settings, quota, cache | mocked-call tests; one live check with the owner's key | Sonnet, high (secrets and an external call) |
| 6d | Part D: review screen, suggestions, shop keywords | tests above; run on a month of real log | Sonnet, medium |
| 6e | Deferred: Part E, voice spike, then voice if it works | spike result; spoken eval | Sonnet, medium |

Order: 6a and 6b together are enough to ship and start collecting the log. Use them for
two to four weeks before 6c, so 6c and 6d are tuned on what the parents really ask.
6e is deferred; it only depends on 6c.

## Later (not planned now)

- **Local embedding model** instead of most Gemini calls: a small multilingual model
  (for example a quantized multilingual-e5-small, or the Vietnamese-trimmed e5-small)
  matches a question to the nearest lesson phrase, offline, with no training. Gate: a
  one-day spike on the eval set, started only when the log shows the keyword rules
  missing often. Not checked yet: Vietnamese quality on short casual questions,
  installer size, runtime.
- **Own trained classifier** (TF-IDF character n-grams plus logistic regression) on
  confirmed log rows. Gate: at least about 300 confirmed rows. Gemini can label the
  unmatched rows first, the owner approves them.
- **Voice**: Part E above.

## Files touched

New: `src/data/helpKeywords.js`, `src/utils/helpSearch.js`,
`backend/routers/help.py`, `backend/services/help_ai.py` (the one function that calls
Gemini), tests under `src/__tests__/help_*.test.*` and `backend/tests/test_help_*.py`,
`src/__tests__/fixtures/help_eval.json`.
Edited: `src/components/help/HelpDrawer.jsx`, `src/components/help/helpLabels.js`,
`src/hooks/useHelp.js` (log calls), `backend/models.py`, `backend/main.py`,
`backend/routers/config.py` (AI settings, key hidden), a Settings block, `translations.js`
(owner-facing settings text, all three languages), `docs/ARCHITECTURE.md`,
`CLAUDE.md` test counts.
New dependency: none expected; use the HTTP library already in `backend/requirements.txt`.
The Gemini call stays in one backend function so changing provider touches one file.

## Open questions

1. Is a cloud call acceptable at all for the parents' typed questions, given the free
   tier's data terms? Paid tier at this volume costs pennies if not.
2. Who writes and checks the Vietnamese keywords and the 30 eval questions? A native
   speaker is needed.
3. Which phrase for "ask the owner" in the not-found state: a phone number, or plain
   text "Gọi chủ"?
4. Reserve 20% of the quota for the review call, or a different share?
5. Should approved keywords be promoted into `helpKeywords.js` regularly, or stay in the
   shop database only?
