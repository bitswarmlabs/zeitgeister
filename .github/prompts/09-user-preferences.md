# 09 - User Preferences

Persist the viewer's choices so they survive reloads and new sessions: theme, viewport color filter,
and the existing sticky filter/sort choices. Read `docs/REQUIREMENTS.md` ("User Preferences", "Theming
and Styling"), `docs/ARCHITECTURE.md`, `copilot-instructions.md` and prompts `05`, `08` first.

## Scope

In:

- A preferences model covering: selected theme, color filter (preset name or the individual values
  from `08-theming`: grayscale, sepia, temperature, brightness, contrast, saturation, hue, invert,
  overlay color, overlay blend mode, overlay strength), and slideshow preferences the user may want to
  remember.
- Storage, an API to read and write them, and applying them on every page including the slideshow.
- Migration, tests, docs and `copilot-instructions.md` updates.

Out: accounts, authentication, multi-user separation (Zeitgeister is a local, single-user app),
syncing between machines, per-gallery preferences (global only, for now).

## Decisions

- **Server is the source of truth, in SQLite**, in a new `preferences` table (key/value, JSON-encoded
  values, `updated_at`) behind the existing storage interface, added by an Alembic migration. The
  existing `view_settings` (sticky rating/flagged/sort) stays as is.
- **Validate with Pydantic.** Unknown keys and out-of-range values are rejected with a clear error.
  Defaults are declared in one place and returned when nothing is stored.
- **Flash-free rendering.** Templates render the stored preferences into `<html data-theme=...>` and
  inline CSS custom properties on the server, so the first paint is already themed and filtered. JS only
  updates them live and saves the change.
- **API.** `GET /_preferences` returns all preferences; `PUT /_preferences` updates a subset and
  returns the result; `DELETE /_preferences` resets to defaults. JSON only; `_preferences` is a reserved
  name, like `_playlist`.
- **Saving.** Debounce slider changes (save on release or after a short pause), never block the UI,
  and fall back to `localStorage` if a save fails so the choice isn't lost.
- **Static export.** The exported site has no server: it embeds the preferences current at build time
  as the defaults, and lets the viewer change and keep them in `localStorage`.
- **Metrics.** No new metrics needed; preference writes are ordinary HTTP requests.
- **Config.** `config.yaml` may set default preferences (`preferences:` block, validated by the same
  model); stored user choices override them.

## Tests

- Defaults, round-trip, partial update, reset, and rejection of invalid values.
- A stored theme/filter appears in the rendered page's `<html>` attributes and CSS variables.
- Migration head and the storage tests' version and journal expectations are updated.

## Done when

`pytest`, `ruff check .` and `ruff format .` pass, docs are updated, and the result is deployed with
`skaffold run -p local` and checked in the pod logs.
