# Developer workbench and UI/UX specification

Status: design, no UI shipped. Target: a polished, compact, professional developer console. English-first for international adoption; architecture supports RTL/locale expansion. Keyboard and screen-reader access are mandatory.

## Information architecture
- **Home / Cases**: searchable list, run source, model/agent labels, status, capture completeness, date, and last outcome; demo filter and explicit synthetic badge.
- **Trace inspector**: left collapsible step tree; center timeline (model/tool/retrieval/approval/error); right details tabs for observed inputs, recorded outputs, evidence, policy findings and provenance. Sensitive fields masked.
- **Replay Lab**: choose recorded-only or sandbox mode, show risk and required capabilities before clicking. Setup validation and progress, cancellation, result and explicit unavailable provider state.
- **Compare**: baseline/candidate side-by-side, aligned steps, first divergence, inserted/deleted events, per-metric deltas, show only material changes with focusable navigation.
- **Policy & Tests**: versioned contracts, failing requirements, fixture creation workflow and CI result. Never interpret “no finding” as safe without capture coverage.
- **Reports**: shareable offline report, precise mode, source manifest, redaction status and validation result.
- **Settings**: local storage, retention, adapter config, export redaction and opt-in telemetry; hide secrets.

## Interaction scenarios
1. Open a sample: explicitly synthetic; user sees an incorrect tool output and earliest divergence. Choose compare, replay offline, create fixture, see the gate fail as expected.
2. Import invalid trace: actionable validation error with path and event ID, no partial success, no hidden live operation.
3. Missing recorded step: visible blocked replay state; user must fix source or explicitly choose authorized live sandbox.
4. Keyboard-first workflow: list -> event -> evidence -> comparison -> back; preserve focus and deep linking.

## Design system
Neutral slate surfaces, one teal action accent, semantic severity paired with icon/text, mono code snippets, legible typography, central timeline hierarchy, responsive split panels. Dark/light themes, high contrast, no reliance on color alone, no fabricated charts, no dead buttons. Set clear empty, loading, warning, error, partial and permission states. Avoid noisy full-width gradients, repeated cards and purely decorative telemetry metrics.

## UI acceptance
- Actual browser screenshots and Playwright journeys on desktop 1440px, 1024px, mobile 390px.
- Accessible labels, semantic landmarks, focus visibility, no horizontal overflow in intended responsive views.
- UI reads real imported/fixture state and verifies mutations persisted. Every button connected to tested behavior or explicitly disabled with reason.
- Remove credentials and customer traces from screenshots. Demonstration assets are synthetic. Publish a concise recording only after the actual build passes; no marketing mockups represented as product evidence.
