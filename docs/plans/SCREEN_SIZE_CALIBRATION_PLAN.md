# Screen size calibration (text size + screen zoom)

## Problem
The only size control is the navbar S/M/L/XL button: root font 14/16/18/20 px
(13/14.5 px on 1600x900 screens). That range is too small for the shop screen.

Text and spacing in the app both use `rem` (~1,150 font sizes, ~1,900 paddings/gaps),
so one root size drives both. Fully separate text and spacing sliders would need every
value rewritten; the owner chose two sliders that fit the current CSS instead.

## Decisions
- **Text size** slider, 70–160 %, step 5 %. Multiplies the root font size that S/M/L/XL
  picks, so text and rem spacing grow together. CSS: `html { font-size: calc(var(--base-font) * var(--text-scale, 1)) }`;
  S/M/L/XL and the small-screen media query set `--base-font`.
- **Screen zoom** slider, 70–150 %, step 5 %. Scales everything, px borders and icons too.
  In Tauri: native `getCurrentWebview().setZoom()` (main window only, so the customer
  display is not affected; media queries follow the zoomed size). In a browser: CSS `zoom` on `html`.
  Needs capability `core:webview:allow-set-webview-zoom`.
- Both are per-screen display choices: stored in localStorage (`voltflow_text_scale`,
  `voltflow_screen_zoom`) like `voltflow_font_size`, not in the backend.
- Customer display keeps its fixed size: the provider skips both when the hash is `#/customer-display`.
- Sliders live in Settings > Layout under the S/M/L/XL choice, each with a Default button.
  The navbar S/M/L/XL button keeps working.

## Phase 1 (one commit)
1. `src/styles/tokens.css`: `--base-font` per data-font-size and media query, scaled root size.
2. `src/context/StoreConfigContext.jsx`: `textScale`, `screenZoom`, setters with clamping, apply on load and change.
3. `src-tauri/capabilities/default.json`: add zoom permission.
4. `src/components/settings/LayoutSection.jsx`: two range inputs with % readout and Default button.
5. `src/i18n/translations.js`: CS, VI, EN labels.
6. Test: `src/__tests__/screen_size_calibration.test.jsx` (clamping, persistence, CSS var applied).

Verify: `npm run test`, `npm run lint`, `npm run build`, check in the browser preview, `/code-review medium`.
