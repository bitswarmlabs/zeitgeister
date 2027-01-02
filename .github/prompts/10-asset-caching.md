# 10 - Asset Caching

A gallery's source `path` may be on a slow device (network share, USB disk, spun-down drive). Keep a
local, long-lived copy of the media files and serve from it, falling back to the source. Read
`docs/REQUIREMENTS.md` ("Static page generation and caching"), `docs/ARCHITECTURE.md` (media scanning,
serving files, the refresh flow), `copilot-instructions.md` and prompts `02-media-scanning`,
`07-static-site` first.

## Scope

In:

- A media cache that mirrors each gallery's source directory, enabled and located from the Helm values.
- Mirroring on every scan of the source directories and on the "refresh" button.
- Serving media (and reading files for thumbnails, hashing and the static export's `copy` mode) from
  the cache first, with the gallery `path` as the fallback.
- "Delete from source" removing the file from the cache too.
- Config, Helm chart, tests, docs and `copilot-instructions.md` updates.

Out: caching rendered HTML (see the older notes in `docs/REQUIREMENTS.md`), the static site output
directory (`static.output_dir`, a separate thing), thumbnails (already cached under `data_dir`),
TTLs, size limits and eviction, multi-replica cache sharing, cache warming of thumbnails.

## Configuration

Helm `values.yaml`, rendered into `config.yaml` like the rest of `config`:

```yaml
cache:
  enabled: false   # when true, media is mirrored into `dir` and served from there
  dir: /cache      # must be a directory the app can write to, outside every gallery path and `data_dir/site`
```

- Validate on load with Pydantic and clear messages: `dir` is required when `enabled` is true; it must
  not be, contain or sit inside a gallery `path` (never write to the user's image roots) or the static
  output directory.
- The chart mounts a volume at `cache.dir` (a PVC or `emptyDir`, keep it an option; a PVC is the point
  of a long-lived cache). Add it to `charts/zeitgeister`, and to `run/values-local.yaml`-style values
  as a commented example. Local (non-Kubernetes) runs set `cache:` in `config.yaml`.
- Disabled by default; with it off, behaviour is exactly as before, except that anything left in `cache.dir`
  (a cache that was switched off) is deleted at startup, so the directory must be dedicated to the cache.
  The overlap validation applies whenever `dir` is set, before anything is deleted. A chart `cache.volume`
  stays mounted while disabled so that a persistent volume can be emptied.

## Behaviour

Layout: `<cache_dir>/<gallery name>/<path relative to the gallery root>`, so a file's cache path is
derived from the gallery name and its relative media path. Gallery roots that overlap (a gallery that
is a subdirectory of another) are cached separately per gallery; de-duplicating them is not required.

**What a sync does** is what `rsync -av --delete <source path>/ <cache_dir>/<gallery>/` would do,
implemented in code (no `rsync` binary, no shelling out):

- Walk the source, restricted to the supported media types (JPEG, PNG, GIF, WebP, `.mp4`, `.webm`,
  case-insensitive), honouring the same exclusions as the scanner (hidden files, symlinks leaving the
  root, and so on). Copy what isn't in the cache yet, preserving modification times (`shutil.copy2`).
- **Only copy files that aren't already present.** "Present" means the same relative path exists in the
  cache. Files are static assets, so an existing file is not re-copied and not compared by content on
  every refresh. (Open question below: changed files.)
- **Delete** cache files whose source no longer exists (the `--delete`), and remove directories left
  empty. Never delete anything outside `<cache_dir>/<gallery>/`.
- Write each copy to a temporary name in the same directory and `os.replace` it into place, so a
  request never sees a half-copied file and an interrupted sync leaves no partial files.
- Never write to or modify the source.
- A source that is unreadable or missing (device unplugged) must not wipe the cache: if the source
  root can't be listed, skip the delete phase and report the error. Per-file copy errors are logged
  and counted, and the sync carries on.
- Serialise syncs per gallery (reuse the scan lock); a sync never runs concurrently with itself.

**When it runs:**

- As part of every scan that reads the source directories: the startup and on-demand scans, the
  "refresh" button (`/_reindex/<gallery>` and the refresh flow in `web/refresh.py`), the scan a
  slideshow request may start, and `zeitgeister build`. The sync runs before the scan, and the scan
  reads the cache when it holds the file (it still lists the source to discover changes).
- A subdirectory scan (`scans.scan(gallery, subdir)`) syncs only that subtree.
- The refresh report gains counts: copied, already cached, removed, errors; show them where the scan
  report is shown today. The UI stays responsive on a slow source: run the sync in the existing
  background refresh mechanism, not in the request that renders a page.

**Serving and reading:**

- A single resolver, for example `MediaSource.open_path(gallery, relative) -> Path`, returns the cache
  path when the file exists there and the gallery source path otherwise. `/_media/<gallery>/<file>`,
  thumbnail generation, hashing in the scanner, and the static exporter's copy mode all use it, so no
  caller builds source paths itself.
- Keep the path-traversal guard: the resolved path must stay inside the cache gallery directory or the
  gallery root, whichever it came from. Only files the database knows about are served.
- Caching headers are unchanged. Responses for cached files do not need TTL logic.
- The sha256 in the database still identifies a file; a move or rename in the source is a new cache
  path (the old one is deleted by the next sync) but the same media item.

**Delete from source:**

- `POST /_delete/<gallery>/<file>` deletes the source file as today (it stays the only action that
  writes to a gallery root, and is still refused when the gallery is locked), **then** removes the
  cached copy. If the source deletion fails, the cache is left alone. If the cache removal fails, the
  request still succeeds and the error is logged (the next sync removes the leftover). Remove
  directories the deletion leaves empty in the cache.

## Architecture

- New module, for example `src/zeitgeister/cache/` (`mirror.py` with the sync and `MediaSource`), with no
  Flask imports, behind a small interface so another backend (object storage) could be added, in the
  style of the storage layer. Register it through the existing service wiring, not with conditionals
  scattered through the code: when disabled, the resolver is a pass-through to the source.
- `ScanService` calls the mirror; the web layer only calls `ScanService` and the resolver.
- Log sync summaries at INFO. Optionally export Prometheus counters/gauges next to the existing metrics
  (files copied, bytes copied, sync duration, errors).

## Tests

Use pytest with `tmp_path` for source, cache and data directories; no network and no real slow device.

- First sync copies all supported media and nothing else, preserving mtimes and the directory layout.
- A second sync copies nothing (files already present are left alone, even if the source file changed).
- A file removed from the source is removed from the cache, and emptied directories go too.
- A missing or unreadable source root leaves the cache intact.
- `/_media/...` serves from the cache when present (prove it by changing the source bytes or making the
  source unreadable) and falls back to the source when not; traversal attempts still 404.
- "Delete from source" removes both copies; a failed source delete leaves the cache; a locked gallery
  changes nothing.
- Config validation: missing `dir`, a `dir` inside a gallery path, and a gallery path inside `dir`.
- With `cache.enabled: false`, nothing is created in any cache directory.

## Docs and housekeeping

- `docs/REQUIREMENTS.md`: replace the old rendered-HTML caching notes' "caching" framing with this
  feature (keep the static-export section), list it under implemented features and remove it from the
  README Roadmap.
- `docs/ARCHITECTURE.md` (cache module, serving order, sync flow), `docs/USAGE.md` (the `cache` config,
  Helm values, refresh behaviour, delete behaviour), `docs/DEVELOPMENT.md` if setup changes, and
  `README.md` Status/Roadmap.
- Add `cache` to the example config and the Helm chart values and deployment volume.

## Open questions

- **Changed files:** the rule above never refreshes a file that already exists. Should a sync also
  re-copy when the source size or mtime differs (cheap to check, still no hashing)? Default: no.
- **Cache-only start:** if the source is unavailable at startup, should the gallery be served entirely
  from the cache? The resolver already allows it for file serving; scanning would need a cache-rooted
  mode.
- **Initial sync size:** a first sync of a very large library can take long; show progress in the
  refresh UI?
