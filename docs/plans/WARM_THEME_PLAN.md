# Warm theme: softer colors and a less generic look

Goal: add a warm palette (light and dark) that is easier on the eyes than the
current white and slate look, plus a few UI changes that make the register look
less like a stock SaaS template. The old look stays selectable, so nothing is
lost if the owner does not like the new one.

Status: phases 1 to 5 done (2026-12-10); phase 4 item 4 skipped. Phase 6 not started.

## Current state (checked 2026-12-10)

- `src/styles/tokens.css` holds all theme tokens. Two themes today:
  `:root, [data-theme='light']` and `[data-theme='dark']`.
- Theme switch: `Settings > Layout` toggles `data-theme` on `<html>` and stores
  `pos_theme` in localStorage (`LayoutSection.jsx:17-23`). `Navbar.jsx:63`
  re-applies it on start.
- Accent highlight (nav tabs, selected categories): 7 choices through
  `data-accent`, default `charcoal`. Swatch list is `ACCENT_COLORS` in
  `LayoutSection.jsx:33`.
- Token usage in `src/`: `--accent-blue` 312, `--accent-emerald` 206,
  `--accent-rose` 171, `--accent-amber` 121, `--accent-highlight` 20.
  So changing token values re-colors most of the app in one edit.
- Not covered by tokens: about 180 hard-coded hex values in the style files
  (`customer-display.css` 57, `register.css` 42, `modals.css` 28,
  `notifications.css` 24, `settings.css` 15, `layout.css` 9, `history.css` 5),
  and slate-based shadows (`rgba(15,23,42,...)`) in about 60 places.
- Why it looks bright: cards are pure `#ffffff` on `#f5f3ef`; borders and text
  are cool Tailwind slate; accents are the stock Tailwind blue, emerald, amber,
  rose and indigo.
- Font: Inter, loaded from the Google Fonts CDN in `index.html:8-10`. The
  desktop app runs offline, so it can silently fall back to the system font.
  `tauri.conf.json` has `csp: null`, so the CDN is not blocked, but there is no
  network on many shop PCs.

## Decisions

1. New palette is an extra attribute, `data-palette="warm"`, next to the
   existing `data-theme`. This gives warm light and warm dark without a
   three-way theme switch. No `data-palette` attribute means the current look.
2. Palette choice is per PC in localStorage (`pos_palette`), like `pos_theme`.
3. Token names stay as they are (`--accent-blue` etc.). Names no longer match
   the colors in the warm palette; renaming 800+ usages is not worth it. Add a
   comment at the top of the warm block.
4. Receipt preview, receipt HTML and barcode label files are black and white
   paper output. They are not touched.
5. Preset category colors (`COLOR_OPTIONS`, `DEFAULT_PRESETS` in
   `initialData.js`) are data stored with presets. Not touched.

## Palette

Light (`[data-palette='warm']`):

| Token | Warm value |
|---|---|
| `--bg-main` | `#efe9df` |
| `--bg-card` | `#fbf8f3` |
| `--bg-card-hover`, `--bg-input` | `#f4efe6` |
| `--bg-elevated` | `#fffdf9` |
| `--border-color` | `#ddd4c5` |
| `--border-subtle` | `#c9bda9` |
| `--text-primary` | `#2a2420` |
| `--text-secondary` | `#5a4f45` |
| `--text-muted` | `#6e6256` |
| `--accent-blue`, `--border-focus` | `#b4532a` (hover `#98431f`) |
| `--accent-emerald` | `#3f7a4f` (hover `#2f6a40`) |
| `--accent-amber` | `#a06512` (hover `#8a550f`); `#b7791f` fails 4.5:1 with white text |
| `--accent-rose` | `#b0233f` (hover `#8f1c33`) |
| `--accent-purple` | `#6b5f53` |
| `--accent-indigo` | `#7a5c8a` |
| `--text-success`, `--text-warning` | `#2f6a40`, `#8f5a0f` |
| `--accent-highlight` (default) | `#2a2420`, text `#fbf8f3` |

Dark (`[data-palette='warm'][data-theme='dark']`):

| Token | Warm value |
|---|---|
| `--bg-main` | `#1a1613` |
| `--bg-card` | `#231e1a` |
| `--bg-card-hover` | `#2d2722` |
| `--bg-input` | `#1f1a16` |
| `--bg-elevated` | `#2d2722` |
| `--border-color` | `#3a322b` |
| `--border-subtle` | `#4a4036` |
| `--text-primary` | `#f3ece2` |
| `--text-secondary` | `#cdbfae` |
| `--text-muted` | `#a39583` |
| `--accent-blue` | `#d4693f` (hover `#bf5a33`) |
| `--border-focus` | `#e07b4f` |
| `--accent-emerald` | `#4a9463` (hover `#3b7a50`) |
| `--accent-amber` | `#bd7f14` (hover `#a86d0e`) |
| `--text-success`, `--text-warning` | `#6fb585`, `#e0a43c` |
| `--accent-rose` | `#d4574d` |
| `--accent-highlight` (default) | `#f3ece2`, text `#1a1613` |

Dark fills are darker than the first draft because the CSS puts hard-coded
white text on them (3:1 floor in dark, checked by the contrast test).
Accent options `purple` and `indigo` are plum `#7a5c8a` and dusty blue
`#4a6078` (not two plums).

No pure black or white in the warm blocks. Values are a starting point; they
are tuned in phase 1 against screenshots and the contrast test.

Known risk: terracotta (primary) and brick or crimson (danger, refund) are
neighbors on the color wheel. If they are hard to tell apart in the pay,
refund and delete screens, switch the primary token to the forest alternative
(`#3d6b4f` light, `#7fb28f` dark). It is a single-token change, so phase 1
checks it before anything else is built on top.

Accent choices in the warm palette: keep the same 7 ids. Re-tint their
`data-accent` overrides to the warm shades above so every swatch matches the
palette. Swatch hex values in `ACCENT_COLORS` follow.

## Phase 1: warm tokens and contrast test

Files: `src/styles/tokens.css`, new `src/__tests__/warm_palette_contrast.test.js`.

- Add the warm light block, the warm dark block, and warm `data-accent`
  overrides for both.
- Add `--shadow-rgb` (current slate `15,23,42`; warm `60,40,20`) and use it in
  the token shadows of the warm blocks. Other CSS files move to it in phase 3.
- Test: read `tokens.css`, parse the warm blocks, assert WCAG AA (4.5:1) for
  text-primary, text-secondary, text-muted and the text-success and
  text-warning shades on bg-card and bg-main, and white or highlight text on
  primary, success, danger and warning buttons. Fails if a color is edited into
  a bad pair.
- Verify: `npm run test`, then view the register in the dev server with
  `document.documentElement.dataset.palette = 'warm'` set by hand, both
  modes. Screenshot register, payment modal, refund modal, settings.
- Gate: owner confirms the terracotta vs danger check above.

## Phase 2: palette switch

Files: `src/components/settings/LayoutSection.jsx`, `src/components/Navbar.jsx`,
`src/i18n/translations.js`, `index.html`.

- `Navbar.jsx`: apply `data-palette` from `pos_palette` next to `data-theme`.
- `LayoutSection.jsx`: new row "Color scheme: Classic / Warm" beside the dark
  mode switch. Sets the attribute and localStorage, same pattern as `toggleDark`.
- Translations: label and description in CZ, VI, EN.
- Avoid a flash of the old colors on start: set both attributes from an inline
  script in `index.html` before React mounts (3 lines), and leave the Navbar
  effect as the fallback.
- `index.html` `theme-color` meta follows the warm `bg-main` only when warm.
- Test: component test that the switch sets the attribute and storage value.

## Phase 3: hard-coded colors and shadows

Files: `src/styles/register.css`, `modals.css`, `notifications.css`,
`settings.css`, `layout.css`, `history.css`, plus the JSX files below.

- Replace hard-coded hex with tokens where a token already exists
  (`#ef4444`, `#dc2626` to `--accent-rose`, `#047857` to `--text-success`,
  `#ffffff` on cards to `--bg-card`, slate greys to `--border-color` or
  `--text-*`). Where no token fits, add one instead of keeping the hex.
- Replace `rgba(15,23,42,x)` shadows with `rgb(var(--shadow-rgb) / x)`.
  Classic palette renders the same as before (same RGB values).
- JSX with colors that are UI, not paper or data: `UnknownBarcodeModal.jsx`,
  `RefundModal.jsx`, `ErrorBoundary.jsx`, `SalesAnalyticsCharts.jsx`,
  `TechnicianTab.jsx`, `TouchDateRangeModal.jsx`, `LanguageSelector.jsx`.
  `PriceCheckModal.jsx` is switched off but gets the same pass.
- Out of scope here: receipt files, `BarcodeLabelModal.jsx`,
  `initialData.js`, `PresetColorPicker.jsx`.
- Rule for the sweep: classic palette must look unchanged. Compare screenshots
  of classic before and after this phase.
- Verify: `npm run test`, `npm run lint`, `npm run build`; screenshots of every
  screen in classic light, warm light and warm dark.

## Phase 4: look and feel (optional, one item at a time)

Each item is small and can be dropped on its own. Applies to both palettes
unless noted.

1. Flatter surfaces: fewer shadows on cards, separation by tone and hairline
   border; one radius (8px) for cards and tiles. Modals keep their shadow.
2. Total as the hero: bigger amount in the cart footer; pay is the only solid
   button there, other actions outline.
3. Product tiles: category color as a left stripe or light tint with dark
   text, instead of full saturated blocks. Check `presetTileStyle.test.js` and
   `PresetTileCard.test.jsx` first; they assert tile colors.
4. Fewer decorations: remove icon-in-circle and extra pill badges where plain
   text says the same.
5. Customer display (`customer-display.css`, 57 hex values): follow the
   palette tokens and show the shop name. Its font size is already exempt from
   scaling and stays so.

Files to read first: `src/styles/register.css`, `QuickPresetGrid.jsx`,
the cart footer component, `PaymentModal.jsx`.

## Phase 5: font

- Replace Inter with Source Sans 3 (or IBM Plex Sans if Source Sans 3 lacks
  something). Check first that the chosen package ships `latin`, `latin-ext`
  and `vietnamese` subsets; the app is CZ, VI and EN. If a candidate misses
  Vietnamese, drop it.
- Self-host so it works offline: `@fontsource-variable/source-sans-3`
  imported in `main.jsx`, Vite bundles the files. Remove the Google Fonts
  `<link>` tags from `index.html`. This also fixes the offline fallback.
- Keep `font-variant-numeric: tabular-nums` (already on `body`) so prices align.
- Receipt font sizes are exempt from root scaling and not affected.
- Verify: build, check bundle size change, check Czech and Vietnamese sample
  text in the browser.
- The font change is independent of the palette and can ship first or last.

## Phase 6: default and cleanup (only after the owner has used it)

- Make warm the default for new installs (`pos_palette` missing means warm).
  Keep classic selectable. Decision for later; not part of this plan's first
  delivery.

## Quality gates and review

- `npm run test`, `npm run lint`, `npm run build` after each phase.
- `/code-review` at `medium` after each phase passes the gates (no EET, VAT,
  refund logic or migrations are touched; only styles and one settings row).
- No backend change, no database change, no new setting stored on the server.
- Update `docs/ARCHITECTURE.md` only if it describes theming (check in phase 2).

## Order and stopping points

Phase 1 then 2 give a usable warm theme. Phase 3 makes it complete. Phases 4
and 5 are independent extras. Stop after any phase; classic keeps working.
