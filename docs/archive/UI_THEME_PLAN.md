# UI Theme Implementation Plan

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

## Scope and current architecture

The frontend is a Python/Streamlit application rather than a client-side component framework. `local_app/app.py` is the main application entry point. The chatbot, Twitch assistant, and Virtual Audience studio are rendered by separate Python modules (`local_app/ui.py`, `local_app/twitch_ui.py`, and `local_app/audience_ui.py`). Styling is primarily injected as CSS strings: the main Hacker theme lives in `local_app/assets/theme.css`, while Twitch and Audience have page-specific styles in their respective UI modules. The browser also renders an embedded hero page (`local_app/assets/hero.html`). Existing regression checks combine Streamlit `AppTest`, browser fixtures, UI screenshots, and Vietnamese text assertions.

`docs/UI_THEME_SPEC.md` is the implementation source of truth for the palette, geometry, font requirements, component mapping, and four Verification Gates. The reference image mentioned in the request was not present in the workspace file listing, so this plan follows the textual spec. Before visual tuning in Phase 2, compare against the supplied image if it becomes available.

## Phase 1 — Theme state and toggle, with the existing appearance preserved

Add a theme selector that defaults to `hacker`, stores the selected value under `ui_theme` in `localStorage`, applies `data-theme` to the document root, and restores the value as early as the Streamlit page lifecycle allows to reduce FOUC. The toggle must not reload the document or replace/remount the functional UI. Keep the current CSS output unchanged in this phase; only add the minimum control and state bridge needed to switch the root attribute.

Files:

- **Modify `local_app/app.py`** — initialize and render the theme control at the shared application chrome, and bridge the selection to the browser without changing inference, Twitch, or session-state behavior.
- **Modify `local_app/assets/theme.css`** — add only the minimal theme-control styling needed to make the toggle legible in the existing Hacker theme. Do not restyle existing selectors in this phase.
- **Create `local_app/assets/theme.js`** — read/write `ui_theme`, set the root `data-theme`, and dispatch a same-page theme change. If the Streamlit embedding strategy makes a standalone script asset impractical, keep this small bootstrap adjacent to the theme control in `app.py` and document that choice during implementation.

CSS/state collision risks:

- Streamlit reruns the Python script after widget interaction. A toggle implemented as an ordinary rerun may disturb drafts or focus; its state bridge must avoid clearing `st.session_state` or recreating the app session.
- The theme CSS currently forces dark colors with broad Streamlit selectors and `!important`. Phase 1 must not introduce root colors or selectors that affect these rules.
- Streamlit may render HTML in a component iframe. A root attribute applied inside that iframe will not scope styles in the parent document; implementation must confirm where injected styles execute before choosing the bridge.

## Phase 2 — Pastel OS design tokens, typography, grid canvas, and isolated skin

Define the spec's semantic colors, borders, radii, shadows, interaction states, and scrollbar styling only under `[data-theme="pastel-os"]`. Keep the current Hacker rules as the default/unscoped appearance. Add the 24px grid canvas and a Vietnamese-capable text font stack with safe system fallbacks; limit pixel/monospace display fonts to short ASCII labels. Decorative details must be non-interactive and must not create horizontal overflow. Add `.pastel-only` and `.hacker-only` visibility utilities with explicit theme-scoped behavior.

Files:

- **Modify `local_app/assets/theme.css`** — add tokens and all Pastel OS selectors under `[data-theme="pastel-os"]`; add carefully scoped theme visibility utilities. Do not rename or broadly rewrite existing Hacker selectors.
- **Modify `local_app/app.py`** — ensure the theme stylesheet is available to the main page and define/document the font-loading and offline fallback behavior. Avoid an external font dependency unless the current project already has a reliable asset path; verify Vietnamese glyph coverage in the final rendered UI.
- **Create `local_app/assets/pastel-grid.svg`** only if a CSS grid alone cannot achieve the reference effect; place it as a background layer with `pointer-events: none` and behind interactive content.

CSS collision risks:

- Existing selectors such as `.stApp`, `h1,h2,h3`, `[data-testid="stButton"] button`, inputs, captions, and Streamlit test-id selectors apply globally and often use `!important`. New Pastel declarations must be scoped deeply enough to win only in Pastel mode, including pseudo-states and native Streamlit descendants.
- Theme token names must be namespaced (for example `--pastel-bg-window`) or declared only within the Pastel root so they cannot alter existing Hacker values.
- Font rules inherited from `.stApp` may override Vietnamese text or monospace accents. Keep font selection scoped and test actual rendered diacritics, not only CSS declarations.
- `display` utilities can conflict with Streamlit's generated wrappers; place them on explicit decorative nodes and do not hide functional widgets.

## Phase 3 — OS Window Chrome and functional widget mapping

Wrap existing functional panels with presentation-only OS Window Chrome in Pastel mode. Reuse the same controls, forms, chat history, state, and callbacks in both themes. Add pastel title bars, pill labels, decorative window controls, and the chat heart row as `.pastel-only` elements. Apply the Section 4 mapping to the chatbot, Twitch chat/control areas, Audience studio, status/loading areas, logs/errors, and any existing preview surface. Keep functional controls accessible and ensure decorative chrome cannot intercept pointer input.

Files:

- **Modify `local_app/app.py`** — add shared theme chrome/toggle placement and ensure the theme attribute is restored across Streamlit reruns.
- **Modify `local_app/ui.py`** — wrap the Gemma chat and model/status/control panels without changing message submission or streaming behavior.
- **Modify `local_app/twitch_ui.py`** — wrap Twitch chat, account/mode controls, connection status, and logs while preserving existing callbacks and form keys.
- **Modify `local_app/audience_ui.py`** — apply the same presentation treatment to the studio monitor, control deck, and status/loading panels where applicable, without changing worker lifecycle or safety acknowledgements.
- **Modify `local_app/assets/theme.css`** — add window shell/titlebar/widget rules, all scoped to Pastel mode; retain `.pastel-only` decoration rules and add no global component restyles.
- **Modify `local_app/assets/hero.html`** only if inspection during implementation confirms it is part of the themed application surface; otherwise keep it independent because it is an embedded hero experience rather than a functional control panel.

CSS and component collision risks:

- Streamlit layout wrappers and `st.columns`/`st.container` generate nested nodes that can break window borders, overflow, or create double padding. Add wrappers around stable functional containers and verify responsive layouts.
- Existing Streamlit keys and form submissions must remain unchanged; replacing controls or moving them across forms can reset values or alter callbacks.
- Decorative titlebar buttons, hearts, or grid details must not resemble active controls unless they work; decorative nodes need `pointer-events: none`, while the real theme toggle remains operable.
- Twitch and Audience each inject their own page CSS. Their existing broad selectors may override or be overridden by shared theme rules; inspect selector order and scope those integrations explicitly.
- Avoid adding `overflow-x: hidden` to a container that clips menus, tabs, focus rings, or chat content. Prevent canvas overflow at the narrowest safe outer layer.

## Phase 4 — Regression checks and Verification Gates

Run the existing offline and browser checks, add a theme-specific browser verification if needed, and compare both themes at desktop and mobile sizes. Check persisted switching, layout integrity, Vietnamese glyphs, and core interactions. Exercise Gemma with mocked inference for streaming and history preservation, and Twitch connection/control paths using the existing isolated verification harnesses; do not make live remote calls as part of regression checking. Review browser console output in both themes.

Files:

- **Modify `tests/verify_ui_browser.py`** — cover both theme states, toggle without reload, localStorage persistence after refresh, visibility isolation for `.pastel-only`/`.hacker-only`, and screenshots for visual comparison.
- **Modify `tests/verify_vietnamese_ui.py`** — assert Vietnamese text remains legible/present in both theme states and retain current mojibake checks.
- **Modify `tests/verify_ui.py`** — retain mocked Gemma streaming, history, and no-unintended-remote-call assertions while checking theme changes do not mutate functional state.
- **Modify `tests/verify_twitch_ui.py`** and **`tests/verify_twitch.py`** — exercise Twitch UI rendering and existing isolated control/transport checks with each theme selected where the harness permits.
- **Modify `tests/verify_audience_ui_browser.py`** only if the studio is included in the theme surface; retain the existing Audience functional and safety checks.
- **Create a theme-specific verification script** only if the existing browser verifiers cannot express the toggle/persistence and scoped-visibility gates without duplicating their setup.
- **Update `docs/UI_THEME_SPEC.md`** only if implementation choices require resolving an ambiguity; record any decision, especially around font loading and iframe/root scoping.

Verification Gate checklist from the spec:

1. **Toggle and persistence:** switch both ways without document reload; refresh and confirm `ui_theme` is restored.
2. **Hacker UI integrity:** compare against the pre-change screenshots and existing UI checks; confirm layout, colors, fonts, and effects remain unchanged and no `.pastel-only` decoration leaks into Hacker mode.
3. **Pastel OS fidelity:** verify the grid, pastel palette, cream windows, dark borders, hard shadows, tactile buttons, and Vietnamese glyph rendering at desktop/mobile sizes.
4. **Functional safety:** verify Gemma mocked streaming/history/input state and Twitch UI/control checks work in both themes, with no new console errors and no theme-triggered backend/API calls.

## Review boundary

This file is a plan only. Implementation begins phase by phase after the user reviews and approves the plan.
