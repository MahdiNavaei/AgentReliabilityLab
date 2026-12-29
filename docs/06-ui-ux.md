# Developer workbench and UI/UX specification

Status: the functional local developer workbench passed its automated Chromium journey and responsive checks in CI. Independent assistive-technology review remains pending. Target remains a polished, compact, professional developer console. English-first for international adoption; architecture supports RTL/locale expansion. Keyboard and screen-reader access are mandatory.

## Implemented slice
- **Cases**: local searchable list with stored-order and ID sorting, explicit synthetic/recorded-mock provenance, sample creation, and validated case import.
- **Trace inspector**: ordered event timeline, keyboard-operable step selection, formatted request and recorded response, and integrity identifiers/digests.
- **Recorded replay**: full ordered request stream against local recorded values only; shows normalization/completeness limitations and never calls tools or a provider.
- **Compare**: choose baseline/candidate and display deterministic first divergence and observed-field changes.
- **Policy**: evaluate a starter declarative policy against observed trace data and export JSON evidence.
- **Shell and visual system**: slate surfaces with teal accent, local assets, dark/light theme, responsive layouts, semantic landmarks, visible keyboard focus, empty/loading/error states, and no remote fonts or telemetry.

The workbench is deliberately local-only. It does not implement live/sandbox replay, a provider adapter, policy authoring, evidence completeness measurement, or external sharing. “PASS” is scoped to the configured contract and observed events.

## Interaction scenarios
1. Open a sample: explicitly synthetic; inspect a step, compare baseline and candidate, replay offline, and see the observed policy gate.
2. Import invalid trace: actionable validation error, no partial success, no hidden live operation.
3. Missing recorded step: visible blocked replay state; no automatic network fallback.
4. Keyboard-first workflow: case list -> event -> evidence -> comparison -> back; preserve focus and deep linking as later work.

## Design system
Neutral slate surfaces, one teal action accent, semantic severity paired with icon/text, mono code snippets, legible typography, central timeline hierarchy, responsive split panels. Dark/light themes, high contrast, no reliance on color alone, no fabricated charts, no dead buttons. Set clear empty, loading, warning, error, partial and permission states. Avoid noisy full-width gradients, repeated cards and purely decorative telemetry metrics.

## UI acceptance
- Real Chromium screenshots and Playwright journeys on desktop 1440px, 1024px, mobile 390px.
- Accessible labels, semantic landmarks, focus visibility, no horizontal overflow in intended responsive views.
- UI reads real imported/fixture state and verifies mutations persisted. Every button has tested behavior or an explicit reason.
- Screenshots use synthetic fixtures only. Browser E2E does not replace independent assistive-technology review.
