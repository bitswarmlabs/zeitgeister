# Theming

How Zeitgeister looks is controlled by CSS custom properties, a small theme engine in the browser, and
a few template and asset folders. This page describes each piece and how to add your own theme.

## How it works

- **A theme is a CSS file.** It overrides custom properties (colours, fonts, sizes) under `:root[data-theme]`.
  There is no template or JavaScript per theme.
- **The base stylesheet** (`static/css/style.css`) defines every custom property on `:root` with light defaults,
  and a `prefers-color-scheme: dark` block with dark ones. With no theme selected the page follows the system.
- **Choosing a theme** sets `data-theme="<name>"` on `<html>` and adds a `<link id="look-theme">` to the
  theme's stylesheet. `:root[data-theme]` is more specific than `:root`, so the theme wins over both defaults.
- **`look.js`** does this before first paint (it is loaded in `<head>`). It reads the list of available
  themes from a JSON block (`#look-config`) that the server renders into every gallery page, and it applies
  the theme together with the colour filter settings described in [Usage](USAGE.md#themes-and-colour-filters).
- **Server side** (`web/look.py`): `SHIPPED_THEMES` (`light`, `dark`), `user_themes()` (scans the data
  directory), `theme_urls()` (name to stylesheet URL) and `LookSettings` (the validated shape of a saved look).
  `web/__init__.py` serves user themes at `GET /_themes/<name>.css` and saves a gallery's look at
  `POST /_look/<gallery>`.

### Where the choice is kept

| Scope | Where | Lifetime |
|---|---|---|
| This browser session | `sessionStorage`, key `zeitgeister.look.session` | until the browser session ends |
| A gallery (everyone) | `galleries.look` column (JSON) in the database | permanent |

Order of precedence: session choice, then the gallery's saved look, then the defaults (follow the system).
There is no application-wide default theme setting in `config.yaml`; a default is chosen per gallery (below).

## Directory structure

Everything under `src/zeitgeister/web/`:

```
static/
  css/
    style.css            base layout and every custom property (light defaults + system dark)
    look.css             colour-filter variables, the Look panel
    slideshow.css        the slideshow page
    themes/
      light.css          shipped theme
      dark.css           shipped theme
  js/                    look.js (theme engine), size.js, marks.js, ...
  img/placeholder.svg    placeholder shown for videos
templates/
  base.html              page shell: head, <body>, includes the partials below
  index.html             the root gallery list
  gallery.html           thumbnails and originals tabs
  image.html             single image page
  slideshow.html         the full-screen slideshow (Vegas + Shoelace)
  partials/
    icons.html           the icon set (one macro)
    viewbar.html         floating top filter/sort toolbar
    dockbar.html         floating lower-left toolbar (Look, size slider)
    jumpbar.html         floating lower-right Top/Bottom toolbar
    look-head.html       loads look.css, the theme config and look.js
    look-body.html       the SVG white-balance filter and the colour overlay
    look-panel.html      the Look popup
    tile.html, thumbnails.html, originals.html, menu.html, marks.html, ...
```

User themes live outside the source tree, in the data directory (`data_dir` in `config.yaml`, `/data` in
the container):

```
<data_dir>/
  themes/
    <name>.css           your themes
```

### Icons

There is one built-in icon set and no pluggable icon packs. `templates/partials/icons.html` defines an
`icon(name)` macro: outline icons on a 24x24 grid drawn with `currentColor` strokes, so an icon takes the
colour of the text around it and follows the theme. To add or restyle an icon, edit its `elif` branch in
that file. Icon size and stroke width are set by the `.glyph` rules in `style.css`, which a theme can
override. The slideshow page uses Shoelace icons and controls from a pinned CDN URL; those pick up colours from
Shoelace's `sl-theme-dark` class, which is not part of the theme engine.

### Fonts and other assets

Fonts are the `--font-body` and `--font-title` properties (system font stacks by default). Webfonts and
images a theme needs can be referenced by absolute URL from the theme CSS (for example a CDN). Only
`<data_dir>/themes/*.css` is served from the data directory; other files there are not exposed.

## Custom properties

Override any of these in `:root[data-theme]`:

| Property | Controls |
|---|---|
| `--page-bg`, `--page-fg` | page background and text |
| `--link` | link colour |
| `--panel-bg` | dialogs, menus and the Look panel |
| `--bar-bg`, `--bar-fg` | the floating top filter/sort bar (shown over photos, so keep it translucent) |
| `--dock-bg`, `--dock-fg` | the two bottom bars (light theme: white/black; dark theme: black/white) |
| `--star-on` | filled star colour |
| `--font-body`, `--font-title` | font stacks |
| `--tile` | base thumbnail size (the size slider scales it) |
| `--page-max` | width of the centred content column (the floating bars align to it) |
| `color-scheme` | `light` or `dark`, so native controls and scrollbars match |

Colour filters from the Look panel apply to media only; they never touch theme colours.

## How to customise or add a theme

1. **Find the data directory.** It is `data_dir` from your `config.yaml`. Locally that is often `./data`; in
   the container it is `/data`, which Kubernetes mounts from a volume (see [Usage](USAGE.md)).
2. **Create the file** `<data_dir>/themes/<name>.css`. The name may use letters, digits, `_` and `-`, and
   cannot be `light` or `dark`.
3. **Write the overrides.** Start from a shipped theme (`static/css/themes/dark.css`) and change what you need:

   ```css
   /* <data_dir>/themes/sepia.css */
   :root[data-theme] {
     color-scheme: light;
     --page-bg: #f4ecd8;
     --page-fg: #3a2a10;
     --link: #b34700;
     --panel-bg: #fbf5e6;
     --bar-bg: #3a2a10b8;
     --bar-fg: #f4ecd8;
     --dock-bg: #fff;
     --dock-fg: #000;
     --star-on: #d98e04;
     --font-title: Georgia, "Times New Roman", serif;
   }
   ```

   Rules for other elements can go in the same file; scope them under `:root[data-theme="sepia"]` so they apply
   only while your theme is chosen.
4. **Reload the page.** The theme appears in the Look panel's theme list immediately; no restart or rebuild is
   needed. Edits to the file show after a hard refresh.

To modify a shipped theme, copy it under a new name rather than editing it, so upgrades don't overwrite your changes.

## Using a theme

- **Per viewer:** Look button (lower-left toolbar), choose the theme, **Save**. It lasts for the browser
  session.
- **Per gallery, for everyone:** in the Look panel tick "Set permanently for this gallery" before **Save**.
  The gallery and all its pages then use that theme by default, and a visitor's own session choice still
  wins. **Reset** (with the box ticked) clears the gallery's stored look and goes back to following the system.
- **Application-wide:** there is no global theme setting. With no choice made, pages follow the system light/dark
  setting. Set a permanent look on each gallery you want to differ.

Configuration does not name themes, so nothing in `config.yaml` needs to change; the only application setting
that matters is `data_dir`, because that is where the theme files are found.

## Limitations

- User themes work on the live server only. The static export bundles `light` and `dark` but not files from
  `<data_dir>/themes/`, and has no Look panel or stored gallery look, so exported pages follow the system light/dark setting.
- The slideshow page gets the look (theme and filters) but keeps its own dark Shoelace styling for controls.
- Theme files are plain CSS; the templates and scripts are not themeable without editing the source.
