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

> Already built as part of `08-theming`: the Look panel's **Save** keeps the theme and colour filter for the
> session (`sessionStorage`) or, with "Set permanently", per gallery in `galleries.look` via
> `POST /_look/<gallery>` (migration `0011`). This prompt generalises that to global preferences.

## Preference inventory

Global, single-user. Each has a default, a type and a validation rule in the Pydantic model.

| Key | Type | Default | Notes |
| --- | --- | --- | --- |
| `theme` | string | `default` | A shipped theme or a file in `<data_dir>/themes/`; unknown names fall back to default |
| `filter.preset` | string or null | null | Named preset from `08-theming`; null means custom or none |
| `filter.grayscale`, `.sepia`, `.invert` | 0-1 | 0 | |
| `filter.temperature` | -1 to 1 | 0 | Cool to warm white balance |
| `filter.brightness`, `.contrast`, `.saturation` | 0-2 | 1 | |
| `filter.hue` | -180 to 180 | 0 | Degrees |
| `filter.overlay.color` | `#rrggbb` | `#000000` | |
| `filter.overlay.blend` | enum | `multiply` | multiply, screen, overlay, soft-light |
| `filter.overlay.strength` | 0-1 | 0 | 0 disables the overlay |
| `slideshow.*` | as in config | config values | Overrides of the configured slideshow settings |

Existing sticky rating/flagged/sort choices stay in `view_settings` (per gallery) and are not duplicated
here.

## UI

- A "Look" button in the floating top toolbar (after Slideshow) opens a popover: theme, preset, filter
  sliders, overlay color and strength, and Reset. It uses the toolbar's translucent inverse style and
  the custom icon set (see the baseline in `08-theming`).
- Changing a control applies it live and saves after a short pause. A small inline "saved" / "not
  saved" indicator appears in the popover; failures fall back to `localStorage`.
- Reset appears only when something differs from the defaults, like the filter/sort Reset.
- The static export shows the same popover but saves only to `localStorage`.

## Tests

- Defaults, round-trip, partial update, reset, and rejection of invalid values.
- A stored theme/filter appears in the rendered page's `<html>` attributes and CSS variables, with no
  JavaScript needed.
- The preferences API rejects unknown keys and bad JSON.
- Migration head and the storage tests' version and journal expectations are updated (head is
  currently `0010`; the next migration is `0011`).
- The static export embeds build-time defaults and contains no `<form>` or server calls.

## Done when

`pytest`, `ruff check .` and `ruff format .` pass, docs are updated, and the result is deployed with
`skaffold run -p local` and checked in the pod logs.
