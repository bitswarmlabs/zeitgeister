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

## Baseline UI/UX and visual design (the default theme must reproduce this)

Everything a theme may restyle, as built so far. Themes change values (custom properties), not
structure; the markup below is fixed.

### Principles

- Minimal, Bauhaus-inspired: geometric type, generous whitespace, no ornament, content first.
- Prefer CSS over JavaScript. JS is reserved for the floating-bar proximity fade, lightbox, marks
  (rating/flag POSTs), rating reveal, jump bar, and slideshow.
- Everything works offline in the static export: no web fonts, no CDN assets (except the pinned
  slideshow libraries), no vendored icon set. Icons are inline SVG.
- Light and dark follow `prefers-color-scheme` (`color-scheme: light dark`). The color scheme is
  deliberately kept; improve type and layout, not the palette.

### Typography

- Body: `--font-body` (Avenir Next, Helvetica Neue, Segoe UI, system-ui, sans-serif).
- Titles (`h1`, `h2`): `--font-title` (Avenir Next, Helvetica Neue, Segoe UI Light, system-ui),
  weight 200 (thin strokes), shown exactly as configured (`display_name`, never lowercased), tight tracking (-0.02em), line-height 1.05.
- `h1` is the site, gallery and subgallery title (fluid `clamp(2rem, 5vw, 3.25rem)`); `h2` is a root
  page Section (`clamp(1.4rem, 3vw, 2rem)`). Toolbar text is 0.85rem, normal case.

### Page layout

- `body` is a three-column grid: `minmax(0,1fr) minmax(0,var(--page-max)) minmax(0,1fr)` with
  `--page-max: 84rem`. The content lives in `<main>` in the centre column. The outer columns are
  spacers that absorb extra width and shrink to zero as the window narrows.
- Floating bars and dialogs are `position: fixed` and ignore the columns.

### Page structure

- Front page: `h1` site name, `h2` per Section (when several), then an `<ol class="grid">` of gallery
  tiles (cover, title, item count, "…" menu).
- Gallery page: breadcrumb, `h1`, Thumbnails / Originals tabs, a media list, pagination, then a
  Subgalleries section (`ol.grid.subgalleries`). Recursive galleries show all media below first.
- Image page: `h1`, the image or video centred, previous/next, and a metadata block.
- Lists are `<ol><li>`. Each `li` has a unique content-derived `id` (`media-<slug>-<hash6>`,
  `gallery-…`, `subgallery-…`) and classes `first`, `last`, `odd`, `even` (and `video` in originals), so
  themes can style by position in CSS alone.

### Thumbnails and originals

- Thumbnails: fixed-width tiles (`--tile: 14rem`), `repeat(auto-fill, min(var(--tile),100%))`, packed
  from the left with an even 1.25rem gap. Tiles open the lightbox (crossfade); hover shows the "…" menu
  (Make Cover, Random Cover, Remove Cover, crop).
- Originals: one photo per row, left-justified, small horizontal and larger vertical padding
  (`2.5rem 0.5rem`). Video players are centred horizontally (also on the image page).
- Each original has a `.frame` (image link plus a translucent star-rating overlay in the top right,
  revealed only while the pointer is over the top half, always on for touch and focus) and a `.caption`
  below, left-aligned: the filename, where hovering pops up the `.details` block (name, size, etc.).
- Stars are pure CSS (`::before "★"`): selected are gold and stronger, unselected faint white; the
  flag sits with them.

### Floating toolbars

- Top toolbar (`.viewbar`): fixed to the top, inset from the viewport edges, rounded ends
  (`border-radius: 2rem`), shadow, translucent, and the inverse of the page scheme (`--bar-bg`,
  `--bar-fg`: light over dark, dark over light).
- Opacity fades in progressively as the pointer approaches: hot zone is the top 30% of the viewport
  (JS, `viewbar.js`). If the pointer leaves the viewport through the bar's edge it stays fully shown.
- Contents, left to right: **Show** (flag toggle, gap, eye visible/hidden toggle, gap, "All" plus five
  small solid stars as a minimum-rating selector), **Sort by** (Date added, Date modified, Star rating,
  Alphabetically, gap, ascending/descending toggle), **Reset** (only when a filter or non-default sort
  is active), **Slideshow**, "view rendered" link and the lock/unlock toggle flush right.
- Captions "Show" and "Sort by" share the size and font of "Slideshow"; `--caption-shift` (-3px) and
  `--slideshow-shift` (3px) are optical-centring nudges.
- Jump bar (`.jumpbar`): bottom-right, same translucent rounded style, Top and Bottom buttons; hot zone
  is the bottom 30% of the viewport or within 100px of the right edge.
- Icons: custom 24×24 monochrome outline SVGs drawn with `currentColor` from the `icon(name, filled)`
  macro in `partials/icons.html`. Same stroke weight, rounding and greyscale everywhere so they read as
  a set. A new "Look" (palette) icon must follow this design.

### Other components

- Breadcrumb trail, tabs, pagination, Sections, and item-count badges use the same type and spacing
  scale.
- Lightbox: full viewport, crossfade between images, arrow-key navigation; it reads `.grid.media` and
  `.tile > a[data-full]`.
- Slideshow: standalone full-screen page with all other UI hidden, Ken Burns (Vegas), Shoelace controls.
- Covers are per directory and shown identically wherever that directory appears.

### Theming hooks to provide

Promote the values above to custom properties so a theme can override them: page and text colors,
link and accent colors, `--font-body`, `--font-title`, `--tile`, `--page-max`, gaps and paddings,
`--bar-bg`, `--bar-fg`, star colors, radius, and shadow. Keep the inverse-scheme bar logic working when
a theme sets its own colors.

## Tests

- Rendering: the base template exposes the SVG filter and the `data-theme` attribute; presets map to
  the expected custom properties.
- Theme route serves files only from the themes directory and rejects traversal.
- No test may assert on pixel output; assert the CSS variables and attributes.

## Done when

`pytest`, `ruff check .` and `ruff format .` pass, the docs are updated, and the result is deployed
with `skaffold run -p local` and checked in the pod logs.
