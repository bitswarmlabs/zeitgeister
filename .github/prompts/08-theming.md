# 08 - Theming and Viewport Color Filters

Add a theme system and a client-side color-filter feature. Read `docs/REQUIREMENTS.md` ("Theming and
Styling", "User Preferences"), `docs/ARCHITECTURE.md`, `copilot-instructions.md` and prompts `03`-`07`
first. Prompt `09-user-preferences` stores the user's choices; this prompt defines what can be chosen and
must work without it (defaults only).

## Scope

In:

- Named themes (CSS), the shipped default theme, user-defined themes, and runtime switching.
- A **color filter** control that restyles the whole viewport in the browser: grayscale, sepia,
  white-balance (warm/cool) shift, brightness, contrast, saturation, hue rotation, invert, and a color
  overlay tone with adjustable strength.
- Named filter presets built from those controls, plus "None".
- Tests, docs (`docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md`, `docs/USAGE.md`, README Status) and
  `copilot-instructions.md` updates.

Out: any server-side image processing (thumbnails and originals are never altered or re-encoded for a
filter), per-image filters, editing or saving filtered images, filters in the static export's
generated files (the static site may ship the same client-side control, see Decisions).

## Decisions

- **Browser only.** Filters are applied with CSS (`filter`, `backdrop-filter`, `mix-blend-mode`) and
  inline SVG filters (`feColorMatrix`, `feComponentTransfer`) for white balance. The server never sees
  or renders the filtered pixels. Originals and thumbnails are served unchanged and stay cacheable.
- **Prefer CSS over JavaScript.** Express filters as CSS custom properties on `:root`
  (`--filter-grayscale`, `--filter-sepia`, `--filter-temperature`, `--filter-hue`, `--filter-overlay`
  and so on) consumed by one stylesheet rule. JavaScript only reads the controls and sets those
  properties and a `data-theme` / `data-filter` attribute on `<html>`.
- **What is filtered.** Media (thumbnails, originals, image page, lightbox, slideshow) is filtered.
  The floating toolbars keep their own inverse-of-page colors and are not filtered, so controls stay
  legible. Page chrome follows the theme, not the filter.
- **Color overlay** is a fixed, `pointer-events: none` layer above the media with a `mix-blend-mode`
  (multiply, screen, overlay or soft-light) and an opacity; the user picks the tone and the strength.
- **White balance** is a temperature slider (cool to warm) implemented as an SVG
  `feColorMatrix` scaling red and blue channels; the SVG filter is defined once in the base template.
- **Slideshow.** `slideshow.html` is a standalone document; it applies the same variables so the
  filter carries into full-screen playback. Ken Burns (Vegas) and Shoelace controls are unaffected.
- **Themes.** A theme is a CSS file overriding the custom properties (colors, fonts, spacing). The
  default theme follows `prefers-color-scheme`; explicit light and dark themes are also shipped. User
  themes live in `<data_dir>/themes/<name>.css` and are served from one route that only serves files
  in that directory (guard against path traversal). Switching theme swaps a stylesheet link; no reload.
- **Accessibility.** Filters must not make the toolbars or text unreadable; provide a visible "None"
  preset and a keyboard shortcut or reset button that always clears the filter.
- **No vendored or CDN fonts or assets** beyond what the slideshow already pins.

## UI

- A "Look" button with a palette icon (same custom SVG icon set as the toolbar) opens a popover in the
  floating top toolbar with: theme select, preset select, sliders for each filter, overlay color
  picker and strength, and a Reset button.
- Changes apply live as the slider moves.

## Tests

- Rendering: the base template exposes the SVG filter and the `data-theme` attribute; presets map to
  the expected custom properties.
- Theme route serves files only from the themes directory and rejects traversal.
- No test may assert on pixel output; assert the CSS variables and attributes.

## Done when

`pytest`, `ruff check .` and `ruff format .` pass, the docs are updated, and the result is deployed
with `skaffold run -p local` and checked in the pod logs.
