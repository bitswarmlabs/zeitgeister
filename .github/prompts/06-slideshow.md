# 06 - Slideshow

Add a full-screen Ken Burns slideshow. Read `README.md` (Slideshow Features), `copilot-instructions.md`
and prompts `03`-`05` first. Run `03b` and `05` before this prompt.

## Scope

In:

- A "Start slideshow" button at the top of gallery pages (`index.html`, `thumbnails.html`,
  `originals.html`, subgalleries) and in the image page toolbar.
- A full-screen slideshow page with Ken Burns motion, crossfades, and a floating toolbar.
- Config defaults under `slideshow:` with per-gallery overrides.
- A JSON playlist endpoint that applies the user's sticky filter and sort from `05`.

Out: audio, music, themes, transitions other than crossfade, server-side rendering of video,
persisting runtime changes made in the toolbar, caching.

## Decisions

- Playlist covers the gallery **and all its subgalleries** (recursive), in display order.
- The playlist follows the sticky filter and sort (`view_settings` for user 1 and the gallery).
  Shuffle is a separate override: a config default plus a toolbar toggle. Toolbar changes last only
  for that slideshow session.
- Start position: the current image when launched from the image page, otherwise the first item.
  If the current image is not in the filtered playlist, start at the first item.
- Images use the original file from `/_media`. Thumbnails are too small for full screen.
- A video slide plays muted and looping until `seconds_per_slide` has passed, then advances.
  Videos are skipped when `include_videos` is false.
- Arrow keys move back and forth. At the end the slideshow loops to the start if `loop` is true,
  otherwise it stops on the last slide and shows the toolbar.
- The acting user for ratings and flags is user 1 (`ADMIN_USER_ID`), as in `05`.
- Vanilla JS and CSS only. No libraries. Ideas borrowed from Ken Burns slideshow projects
  (for example changbowen/Ken-Burns-Slideshow): random start and end crop, slow zoom, crossfade
  between two stacked layers, preloading the next slide.

## 1. Config

Extend `SlideshowConfig` in `src/zeitgeister/config.py` (keep frozen and extra=forbid):

| Key | Type | Default | Meaning |
|---|---|---|---|
| `seconds_per_slide` | int > 0 | 5 | existing |
| `pan_speed` | float > 0 | 1.0 | existing. Multiplies pan distance per second; 0.5 is half as fast |
| `max_zoom` | float >= 1.0 | 1.25 | largest zoom reached by the motion. 1.0 means pan only |
| `transition_seconds` | float >= 0, less than `seconds_per_slide` | 1.0 | crossfade length |
| `shuffle` | bool | false | randomize order |
| `include_videos` | bool | true | include video files |
| `loop` | bool | true | wrap around at the end |

Per-gallery override: add an optional `slideshow` key to each gallery in `config.yaml` holding any
subset of the keys above. Build a separate all-optional model for it (frozen, extra=forbid) and
resolve the effective settings with a function `effective_slideshow(config, gallery) -> SlideshowConfig`
(gallery values win, global values fill the rest). Validate the merged result, so an invalid override
fails at startup with a clear message naming the gallery. Subgalleries use their parent's settings.

Update `config.example.yaml` and `run/config.yaml` with the new global keys and one commented
per-gallery override example.

## 2. Playlist

Add `src/zeitgeister/web/slideshow.py`:

- `build_playlist(storage, gallery, user_id, settings, *, shuffle=None) -> list[Slide]`
- `Slide`: `sha256`, `type` (`image` or `video`), `name`, `url` (the `/_media` URL), `page_url`
  (the image page), `width`, `height`, `rating`, `flagged`.
- Reuse `ordered_files` and the marks lookup from `05`; do not reimplement filtering or sorting.
  Walk subgalleries recursively, and keep each subgallery's items in the same order the parent's
  sort produces (parent items first, then subgalleries in display order).
- Scan the gallery on access, as the other gallery routes do, so the playlist is current.
- Drop videos when `include_videos` is false. An empty playlist is valid.
- A `shuffle` argument overrides the config value. Shuffle with a seed passed by the client so that
  reloading the playlist (for example after a rating change) keeps the same order.

## 3. Routes

All follow the existing conventions (`_` prefix for non-gallery routes, 404 for unknown galleries,
same-origin check on any POST).

- `GET /<gallery>/slideshow.html`: the full-screen page. Query: `start=<sha256>` (optional),
  `shuffle=0|1` (optional), `seed=<int>` (optional). Renders a template with the effective settings
  embedded as `data-` attributes and no other site chrome. Add `slideshow.html` to the reserved
  file names so it cannot collide with a media file. Subgalleries work the same way.
- `GET /_playlist/<gallery>`: JSON `{settings: {...}, slides: [...], start_index: n}`. Accepts the
  same query parameters. Sends `Cache-Control: no-store`.
- Ratings and flags from the slideshow reuse the existing `/_rate` and `/_flag` endpoints from `05`.

## 4. Templates and buttons

- New `templates/slideshow.html` (standalone, not extending the normal layout): two stacked slide
  layers, a hidden toolbar, an empty-state message ("No media to show") with a back link.
- "Start slideshow" button in the top area of `gallery.html` (all tabs), linking to
  `slideshow.html`. Hide it when the gallery has no media.
- A "Slideshow" button in `partials/toolbar.html` on the image page, linking with `start=<sha256>`.

## 5. JavaScript and CSS

New `static/js/slideshow.js` and `static/css/slideshow.css`.

Engine:

- Two layers, A and B. The visible layer shows the current slide; the other preloads the next one
  (and the previous one on demand). Crossfade by swapping opacity over `transition_seconds`.
- Ken Burns motion per image slide, using CSS transforms (`transform: translate() scale()`) and
  a `transition` or Web Animations API animation lasting `seconds_per_slide + transition_seconds`,
  with linear or ease-in-out easing. Images are displayed with `object-fit: cover`.
  - Pick a random start and end scale between 1.0 and `max_zoom` (alternate zoom-in and zoom-out),
    and a random pan direction.
  - Limit pan so the image never exposes empty edges: the maximum translation at scale `s` is
    `(s - 1) / 2` of the viewport on each axis. Multiply the distance by `pan_speed`, then clamp.
- Video slides: `<video muted loop autoplay playsinline>` filling the layer, no Ken Burns motion,
  removed when the slide ends. Advance after `seconds_per_slide`, same as images.
- A timer drives advancement. Pause stops the timer and the motion (`animation.pause()`), and resume
  continues from where it stopped. Use `requestAnimationFrame` or the animation's `finished` promise
  rather than drifting `setTimeout` chains.
- If an image fails to load, skip it and continue; if every slide fails, show the empty state.
- Respect `prefers-reduced-motion`: disable zoom and pan, keep the crossfade.
- Request a screen wake lock (`navigator.wakeLock`) when available; ignore failures.

Toolbar (floating, bottom center, reusing the look of the existing toolbar CSS where practical):

- Buttons: Previous, Play/Pause, Next, Shuffle toggle, Rate (stars) and Flag for the current slide,
  Fullscreen toggle, Exit.
- Appears on `mousemove`, `touchstart` or any key press. Fades out after 2 seconds without
  activity, unless the pointer is over the toolbar. The mouse cursor hides at the same time.
- Rating and flag use `fetch` POST to `/_rate` and `/_flag`, update the current slide's state in
  memory, and show the new value. Failures show a brief message and leave the state alone.
- Shuffle toggle reloads the playlist with `shuffle` and a fresh `seed`, keeps the current slide
  first, and continues. It does not persist.

Keyboard:

| Key | Action |
|---|---|
| Left, Right | previous, next (wrap if `loop`) |
| Space | play or pause |
| F | toggle full screen |
| S | toggle shuffle |
| Esc | exit (leave fullscreen first, then navigate back on a second press) |
| 1-5, 0 | rate, clear rating |

Enter fullscreen on load through the Fullscreen API (this needs the click on "Start slideshow", so
request it from the page if allowed and otherwise show a "Click for full screen" hint).
Exit returns to the page the user came from (`document.referrer` if it is same-origin, otherwise
the gallery's `thumbnails.html`).

Remember the current slide in `location.hash` (`#<sha256>`) with `history.replaceState` so a reload
resumes there.

## 6. Tests

Add a few focused tests in the existing test layout:

- Config: defaults; per-gallery override merges over the global values; invalid override
  (`transition_seconds >= seconds_per_slide`, `max_zoom < 1`) fails with the gallery name in the message.
- Playlist: recursive order; respects sticky filter and sort from `05`; drops videos when
  `include_videos` is false; `start_index` for a known, unknown and missing `start`; seeded shuffle
  is deterministic and keeps the start item first.
- Routes: `slideshow.html` returns 200 for a gallery and subgallery, 404 for unknown galleries;
  `/_playlist/<gallery>` returns JSON with `no-store`; the button appears on gallery pages only when
  media exists; a media file named `slideshow.html` cannot be requested as an image page.

JS is not unit-tested; cover it in the manual check below.

## 7. Verify

Run the project's lint, type check and tests. Then run the app and check by hand:

1. Click "Start slideshow" on `index.html`; it goes full screen, slides zoom and pan without showing
   empty edges, and crossfade.
2. Move the mouse: the toolbar and cursor appear, then fade about 2 seconds after the mouse stops.
3. Arrow keys, space, F, S, Esc and the number keys behave as in the table.
4. Start from an image page; the slideshow starts at that image.
5. Set a rating filter on the gallery; only matching media play. Toggle shuffle and the order changes.
6. A video slide loops and moves on after `seconds_per_slide`.
7. A gallery override in `config.yaml` changes that gallery's timing and not the others.
8. Rate and flag a slide from the toolbar; the change shows on the gallery page afterwards.

## 8. Document

- README: Slideshow Features (new options, controls, keys, shuffle override), Configuration
  (`slideshow` keys and per-gallery overrides), the endpoints list, and the Status table row
  "Slideshow" to done.
- `copilot-instructions.md`: note `slideshow.html` as a reserved name and the `/_playlist` route.

## Next prompt

After this, the best next stage is either `07-video-posters` (poster frames and durations, which
also improve slide timing) or `07-caching` (static HTML, invalidated by scans and rating changes).
Theming and Prometheus follow those.
