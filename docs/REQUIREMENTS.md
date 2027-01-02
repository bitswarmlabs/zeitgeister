# Requirements

These describe the target application; see [Status](../README.md#status) for what exists.

## Open Questions

Decide these before building the features that depend on them:

- **Default gallery:** what does `default: true` change?
- **Videos:** how they get a poster frame and duration (Pillow reads neither).
- **Caching:** speeding up the live server (scan results, ETag/304) is a separate, later prompt,
  `10-asset-caching`. Offline use is covered by the static site (`07-static-site`).
- **Themes:** where user themes live and how the chosen theme is remembered (see `08-theming` and
  `09-user-preferences`).


## Roadmap: authentication, authorization and administration

Not started. Zeitgeister needs user accounts and sign-in, a roles-based authorization system, and an
administrative interface. Roles gate the actions that change anything (rating, flagging, hiding, covers, permanent
looks, static-site locking, and "Delete from source", the only one that writes to a gallery root), and could apply per
gallery. The admin interface manages users, roles and galleries. Per-user marks already exist in the data model
(ratings and flags are keyed by user), and `09-user-preferences` is the natural first step. Open design questions:
the login mechanism (local passwords, OIDC/SSO), where the first admin comes from, whether anonymous read-only
browsing stays possible, and how the static export treats access.

## Roadmap: gallery administration

Not started. Galleries are defined today only in `config.yaml` (the `galleries[]` list), so adding or changing one
means editing the file or Helm values and restarting. The goal is an admin UI to create, edit, reorder and
remove galleries, storing them in the database. Open questions: whether `config.yaml` galleries seed the
database once or stay authoritative, how a gallery's path is chosen safely (only under the configured media
mounts, never writing to it), what happens to a removed gallery's marks, covers and looks, and how changes reach
running instances. It depends on the authentication and administration work above.

## Gallery Features

- Supports multiple image roots (galleries) with recursive scanning.
- Galleries are scanned when they are accessed: each request for a gallery's `index.html` scans its source directory and records every media file in the database (see [Media Scanning](ARCHITECTURE.md#media-scanning)). New, changed, moved and removed files therefore appear on the next page load.
- Supports multiple image formats including JPEG, PNG, GIF, and WebP in addition to .mp4 and .webm video formats.
- When viewing a gallery:
    - Each image should be able to be given a 0-5 star rating in addition to a Flag/Unflag option for moderation purposes.  Ratings and flags are stored in the SQLite database.
    - There should be a Filter and Sort control widgets to allow the user to filter and sort the images in the gallery based on rating, flagged status, and filename.
    - Changes made here should be sticky and retained between sessions.


## Slideshow Features

The slideshow (play) icon sits in the gallery toolbar, and "Slideshow" in the image page toolbar.
It opens a full-screen Ken Burns slideshow that hides all other UI.

- Plays the files the page lists (for a `recursive` gallery, the directory and everything beneath it; otherwise only
  the directory's own files), in the order of the current filter and sort. Started from an image page, it begins
  at that image.
- A video slide plays muted and loops until `seconds_per_slide` has passed, then the slideshow advances.
- Arrow keys go back and forth; at the end it loops to the start when `loop` is true.
- A floating toolbar appears when the mouse moves and fades after about two seconds, along with the
  cursor. It has previous, play/pause, next, shuffle, star rating, clear rating, flag, full screen and
  exit. Toolbar changes (shuffle) apply to that session only.
- Keys: Left/Right, Space (play/pause), F (full screen), S (shuffle), Esc (exit), 0-5 (rate).
- The position and shuffle order are kept in the page URL, so reloading resumes where you were.
- The engine is [Vegas](https://vegas.jaysalvat.com/) and the controls are
  [Shoelace](https://shoelace.style/) components, both loaded from the jsDelivr CDN at pinned
  versions, so the slideshow page needs internet access. Nothing is vendored in the repository.

Settings (global `slideshow:` section, overridable per gallery):

| Key | Default | Meaning |
|---|---|---|
| `seconds_per_slide` | 5 | time each slide is shown |
| `pan_speed` | 1.0 | how far the picture drifts; 0.5 is half as fast |
| `max_zoom` | 1.25 | zoom at the start of each image, easing to 1.0. `1.0` turns zoom and pan off, leaving the crossfade |
| `transition_seconds` | 1.0 | crossfade; must be less than `seconds_per_slide` |
| `shuffle` | false | random order |
| `include_videos` | true | include video files |
| `loop` | true | wrap around at the end |

Pan distance is limited to half of the zoom, so no edge of the picture is ever shown.


## Gallery Navigation

Front page should have a gallery selection view with a thumbnail and gallery name for each gallery.  Clicking on a gallery should take the user to the gallery view for that gallery.  The gallery view should have a breadcrumb navigation bar that shows the current gallery and any parent galleries.  Clicking on a parent gallery should take the user to that gallery's view.  The breadcrumb navigation bar should also have a link to the front page.

Each gallery configuration item should include a machine-readable and url friendly `name` field along with a human-readable `display_name` field.  The `name` field should be used for the URL path and the `display_name` field should be used for the gallery name displayed in the UI.  The `name` field should be unique across all galleries and should be validated to ensure it is a valid URL path segment.  The `display_name` field should be unique across all galleries and should be validated to ensure it is a valid display name.  Additionally, there should be a `body` and `teaser` field for each gallery that can be used to provide additional information about the gallery.  The `body` field should be used for the main content of the gallery and the `teaser` field should be used for a short description of the gallery that can be displayed on the front page.  Each of these fields should accept Markdown content and should be rendered as HTML in the gallery view.  The `body` field should be displayed below the gallery name and the `teaser` field should be displayed below the gallery thumbnail on the front page.

Additional Gallery configuration items include a `max_per_page` which defaults to 0 (unlimited).  When there are more media items than `max_per_page`, the gallery view should display pagination controls to allow the user to navigate between pages of media items.  The pagination controls should be displayed below the media items and should include links to the previous and next pages, as well as links to specific pages.  The pagination controls should also display the current page number and the total number of pages.

A gallery view page should have a floating navigation toolbar that allows user to quickly jump to 'top' and 'bottom' of page, as well as a 'slideshow' button to start the slideshow from the current image.  The toolbar should be visible when the user scrolls down the page and should hide when the user scrolls up.  The toolbar should also have a 'filter' button that opens a modal dialog with filter controls for rating, flagged status, and filename.  The filter controls should be applied to the gallery view and should be sticky across sessions.

Each image should be displayed full size with css setting a `max-width: 100%`, with the `default` theme displaying gallery images in a vertically stacked fashion.  Future Gallery options may include using Lightbox or other javascript libraries to display images in a modal dialog with next/previous controls.  The image view should also have a floating navigation toolbar that allows user to quickly jump to 'top' and 'bottom' of page, as well as a 'slideshow' button to start the slideshow from the current image.  The toolbar should be visible when the user scrolls down the page and should hide when the user scrolls up.  The toolbar should also have a 'filter' button that opens a modal dialog with filter controls for rating, flagged status, and filename.  The filter controls should be applied to the image view and should be sticky across sessions.


## Gallery View

- The front page groups galleries into sections (by `weight`, then `name`; a gallery may be in several,
  and one without `sections` is in the default section), each listing its galleries with cover, title, item count (the files the gallery page lists, hidden ones excluded) and `teaser`. The cover is the image chosen
  with "Make cover photo". A directory without a usable cover (none chosen, the chosen image deleted,
  or "Remove cover photo" used) gets a random image from beneath it, stored so it stays put; a gallery
  shows a placeholder only until the first refresh finishes. Loading the front page rescans every gallery
  on a background thread and generates the cover thumbnails; the page reloads itself once if anything
  changed (counts, covers), at most every 30 seconds. Thumbnails fill their
  square tile, cropping wide or tall images around the centre (tall ones favour the top).
- A gallery page shows a breadcrumb, the `body` (root page only), the files, then a Subgalleries
  section. For a `recursive` gallery the files are all media in the directory and below; otherwise only
  the directory's own. The subgalleries are the child directories that contain media (at any depth), in
  either case, and appear after the files, on the last page. Files are sorted by filename ignoring
  case. Directories containing no media are not shown.
- Both tabs and the image page have five stars and a flag button for each file. Clicking the current
  rating clears it. With JavaScript they save in place; without it the page reloads. Flagged files
  are outlined. Files start unrated and unflagged. On the Thumbnails tab these controls are in a
  "…" menu that appears when the pointer is over a thumbnail (always visible on touch screens): stars,
  Flag/Unflag, Hide/Show and, for images, "Make cover photo". "Make cover photo" asks for confirmation when the directory already has a cover "Make cover photo" applies to the directory being viewed: in a recursive gallery's root, choosing an image that lives in a subgallery sets the gallery's cover, not the subgallery's (open that subgallery to set its own). The last item, "Delete from source" (red), confirms with OK/Cancel and then permanently deletes the file from the source directory; it is the only action that writes to a gallery root, and is refused while the gallery is locked. In the lightbox the "..." menu appears only while the pointer is over the top or right quarter of the current image; a deletion keeps it open, moving on to the next item (or the previous one at the end of the queue) and closing it only when nothing is left. The Originals tab has the same menu at the top left of each image. Hovering a thumbnail also shows a centred "View in gallery" button along the bottom of the image, which opens the Originals tab at that file's anchor (for a file in a subgallery of a recursive gallery, the subgallery's own Originals view, on the page holding it). The Originals page stays blank until it has scrolled so the image's vertical centre is mid-window (`arrive.js`), then fades in, so there is no flash of the top of the page.
- Choosing Hide in the "…" menu brightens the item and dims it to 40% opacity with a fully opaque Undo button in its centre. If Undo isn't pressed within 5 seconds, it fades out and the page is redrawn without it.
- Changing the filter or sort, or hiding, deleting or re-covering an item, redraws the page at the same scroll position.
- Ratings and flags follow the file's content hash (per user), wherever it is moved or copied. Hiding is stored per gallery by content hash and is the same for every user: a renamed or moved file stays hidden in its gallery, but a copy in another gallery is visible there. Hidden files are left out of pages,
  slideshows, the static site and the "N of M" count, unless the toolbar's "Show hidden" is on
  (sticky like the other filter settings); they then appear dimmed with a "Show" menu item.
- The Thumbnails and Originals tabs have a floating, rounded toolbar inset from the top of the window. It fades in
  progressively as the pointer moves into the top 30% of the window (fully visible near the top) and fades out
  again as it moves away; if the pointer leaves the window through the top edge it stays fully shown. It is translucent, light over dark pages and dark over light; always shown on touch
  screens; needs JavaScript. Left to right, two labelled sections: **Show** has a flag toggle (only flagged), an
  eye toggle (show hidden files), and the minimum-rating selector (an "All" reset and five small stars, solid
  up to the chosen rating); **Sort by** has icons for Date added, Date modified, Star rating and Alphabetically,
  then an ascending/descending toggle, then a "Reset" button (funnel-with-slash icon) that appears only while a filter, sort or direction has been chosen. At the right are the slideshow (play) button, and the lock/unlock
  icon, which has a "view rendered" link beside it (new window) while the gallery is locked. Each is a plain form
  button, so it works without JavaScript. Ties are in filename order. The default shows everything by filename.
  "Date added" is when the file was first indexed (a move keeps it). A filename search is stored but has no control yet.
- Filter and sort settings are per gallery, stored in the database and apply to all its directories,
  both tabs, pagination and image-page previous/next. Subdirectory tiles are not filtered or
  re-sorted. While files are hidden the page shows "N of M shown" with a "Clear filter" button, which
  keeps the sort. An image page opened directly is shown even if the filter hides it.
- Changing a rating in place doesn't re-filter or re-sort the page until it is reloaded.
- `?page=N` selects a page when `max_per_page` is set. Values out of range show the nearest page.
- Each directory has two tabs with the same files, order and pages. **Thumbnails** (the default) is a
  grid. **Originals** lists one file per row: the full image fitted to the row, or a video player (the same custom control bar as the lightbox, muted and looping, playing while at least half on screen and paused otherwise). The images and players are not links; only the filename opens the viewer page. A translucent star-rating widget (selected stars gold and bold, unselected faint)
  appears at the image's top right while the pointer is over its top half (always shown on touch screens). The filename sits below, left-aligned, and is the link to the viewer page; hovering it (or focusing
  it) pops up the MIME type, size, dimensions and modified date (UTC). Images load lazily. Subdirectory tiles open the Thumbnails tab.
- Subgallery tiles show the number of files beneath them next to their name, like the front page.
- Clicking a thumbnail opens a modal lightbox (translucent backdrop, close box, `Esc` or a click on
  the backdrop closes it) with the full-size image or video (a video starts playing at once, looping; the player has its own control bar instead of the browser's: loop (on by default, left of play/pause), play/pause, a seek slider with times, mute and full screen; a click on the video or `Space` also toggles playback; the Originals view and the viewer page use the same bar; `0`-`5` and `F` rate and flag the shown item, confirmed by a brief rating/flag badge at the top right, with no hiding), fitted within the viewport, and
  Previous/Next buttons or `←`/`→` through the page's files. It repeats the thumbnail's "…" menu, and
  links to the image page. Clicking a thumbnail's file name goes straight to the image page instead. Modified clicks and the static site without JavaScript still follow the link.
- A video's thumbnail is a keyframe still (drawn by the browser from the file, so no server-side stills) with a large grey play arrow over it. Clicking a file name opens its image page.
- The image page shows the image or a video player, the file's type, size and dimensions, its position
  in the directory ("3 of 12"), previous and next links (no wrap-around) and a link back to the
  Thumbnails page containing it, even if you came from Originals.
- On the image page, `←` and `→` go to the previous and next file and `Esc` returns to the gallery.
  The arrow keys seek instead while a video has focus. While the Filter dialog is open these keys
  belong to it, so `Esc` only closes it.
- "Make Cover" (images only) sets the cover of the image's directory. The choice belongs to the
  directory, not the gallery, so the front page tile of a gallery and the subgallery tile of the same
  directory inside another gallery show the same cover. It is stored by content hash, so it survives
  renames and moves. If that image is gone, or none was chosen, the first image is used.
- Both gallery tabs have a floating Top / Bottom icon bar, with a Home icon between the two that goes to the root index (inside a subdirectory it is an upward triangle that goes up one level in the breadcrumb). Bottom scrolls to just short of the "More inside..." section, so going further is up to the reader (with no subgalleries it goes to the very bottom). The bar (white/black or black/white like the lower-left bar, with the custom monochrome icon set) is rounded and inset near the bottom right of the window. It fades in
  progressively as the pointer moves into the bottom 30% of the window (or the last 100px at the right edge) and
  fades out as it moves away; leaving the window through the bottom or right edge keeps it fully shown (always visible on touch screens); it needs JavaScript.
- Image pages have a floating toolbar with "Top", "Bottom", "Filter", the lock icon, "Previous"
  and "Next" (the static site's gallery pages keep "Top" and "Bottom"). It appears when scrolling down and hides when scrolling up, stays
  visible on pages too short to scroll, and needs JavaScript.
- `teaser` and `body` are Markdown (CommonMark); raw HTML is escaped.
- Only indexed files inside a gallery root are served. Originals support range requests and are
  revalidated by the browser.
- Thumbnails are WebP, made on first request in `<data_dir>/thumbnails/` and named by content hash and
  size. They keep the aspect ratio, are never upscaled, follow EXIF orientation and use the first frame
  of animations. Damaged or excessively large images get no thumbnail (a warning is logged).
  Old thumbnail files are not yet cleaned up.


## Thumbnail Generation

Thumbnails should be generated for each image in the gallery to provide a faster and more efficient browsing experience.  The thumbnails should be stored in a separate directory from the original images and should be named using a consistent naming convention that includes a hash of the original image's contents.  This ensures that if the image is renamed or moved, the thumbnail can still be correctly associated with the image.  The thumbnail generation process should maintain the aspect ratio of the original image and should resize the image to fit within a maximum width and height specified in the configuration.  The generated thumbnails should be cached to avoid regenerating them on subsequent requests.

An image should be selectable as a "Make Cover" image for the gallery, which will be used as the thumbnail for the gallery on the front page.  The "Make Cover" option should be available in the image view and should update the gallery's `cover_image` field in the database.  The cover image should be displayed as the gallery thumbnail on the front page and should be used as the default image when viewing the gallery.  If no cover image is selected, the first image in the gallery should be used as the default cover image.

Theme-level settings should be available to specify the minimum and maximum dimensions for the generated thumbnails.  The thumbnail generation process should ensure that the generated thumbnails are within these specified dimensions while maintaining the aspect ratio of the original image.  The generated thumbnails should be stored in a separate directory from the original images and should be named using a consistent naming convention that includes a hash of the original image's contents.  This ensures that if the image is renamed or moved, the thumbnail can still be correctly associated with the image.


## Theming and Styling

Current layout and type (baseline, see `.github/prompts/08-theming.md` for the full design): the page
is three columns, with outer spacer columns that absorb extra width and shrink to zero, and content in
the centre. Titles (`h1` site/gallery/subgallery, `h2` root Sections) use a geometric, lowercase, tight
Bauhaus-style stack with no web fonts. Thumbnails and Originals are `<ol><li>` lists; each `li` has a
unique content-derived `id` and `first`/`last`/`odd`/`even` classes. Thumbnails are fixed-width and
left-justified with even gaps; originals are left-justified with more vertical than horizontal
padding, and video players are centred.

This should support a simple theming system that allows for easy customization of the gallery's appearance.  Theming should be applied to the entire gallery, including the front page, gallery view, subgallery view, and image view.  Theming should be applied via CSS and should support both light and dark modes.  

This should come shipped with a default theme, but should also allow for easy customization by the user.  The user should be able to create their own themes and apply them to the gallery.  The user should also be able to switch between themes at runtime.

### Viewport color filters

The user can apply a color filter to the viewport, entirely in the browser (CSS filters, SVG filters and
blend modes). The server never processes or re-encodes images for a filter. Adjustments: grayscale,
sepia, white balance (warm/cool), brightness, contrast, saturation, hue rotation, invert, and a color
overlay tone with adjustable strength. Named presets combine them, and "None" always clears the filter.
Media is filtered; the floating toolbars are not. The slideshow honors the filter. Specified in
`.github/prompts/08-theming.md`.


## User Preferences

The viewer's choices persist across sessions: the theme, the color filter, and the existing sticky
filter/sort settings. They are stored in SQLite, validated, rendered into the first response so there is
no flash of unfiltered content, and exposed through a small JSON API. The app is single-user, so
preferences are global. Specified in `.github/prompts/09-user-preferences.md`.


## Media cache

Implemented per `.github/prompts/10-asset-caching.md`; see [Media cache](USAGE.md#media-cache). Gallery sources on
slow devices are mirrored into `cache.dir` (Helm `cache.enabled`/`cache.dir`) on every scan and refresh and served
from there first; deleting from source also deletes the cached copy, and disabling the cache empties the directory.
The cache is separate from the static export.

## Static page generation and caching

The static export is implemented; see [Static export](USAGE.md#static-export). The original notes follow.

Each time a gallery or image is requested, the rendered HTML should be saved locally to a cache output directory.  This allows for faster subsequent requests to the same gallery or image, as the cached HTML can be served directly without having to re-render the page.  The cache should be invalidated when the gallery is updated (e.g., when new images are added or existing images are removed).  The cache should also be invalidated when the user changes the theme or styling of the gallery.

The directory structure should mirror the gallery structure, so that each gallery and subgallery has its own cache directory.  The cache should be stored in a separate directory from the gallery root, so that it does not interfere with the user's images.  When generating an index.html, make sure links are relative to the current directory, so that the gallery can be served from any location without breaking links.  Don't forget other static assets from the theme such as css, js, and images should also be copied to the cache directory so that they can be served from the same location as the index.html.

### Roadmap: publishing to Amazon S3

Not started. The static export should be able to upload itself to an S3 bucket and sync it: upload new and changed
files, delete files no longer in the site, and skip unchanged ones (the exporter's manifest already records what
changed). Open questions: the CLI shape (for example `zeitgeister build --static --publish s3`, or a separate
`publish` subcommand), configuration (bucket, prefix, region, credentials from the standard AWS chain or `.env`),
whether media is uploaded or only the pages, cache-control and content-type headers, and running it automatically
after a rebuild.
