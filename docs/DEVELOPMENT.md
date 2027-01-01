# Development

Requires Python 3.15 or newer.

`flask`, `click`, `pillow` and `pyyaml` are pinned with `~=` in `pyproject.toml`, which allows newer
minor releases but not a new major version.

```sh
pyenv install -s 3.15.3
PYENV_VERSION=3.15.3 pyenv exec python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
zeitgeister run   # needs a config.yaml to set database_url and data_dir
```

See [Configuration](USAGE.md#configuration) for `config.yaml`.

## Git hooks

Enable the hooks in `.githooks/` once per clone:

```sh
git config core.hooksPath .githooks
```

- `pre-commit` sets `version` in `pyproject.toml` and `version` and `appVersion` in the chart's
  `Chart.yaml` to `<latest>+<hash>.dirty`, and stages the change. `<latest>` is the highest `vX.Y.Z`
  tag reachable from `HEAD`, without the `v` (`0.1.0` if there is none). `<hash>` is the parent
  commit's, because the new commit has no hash yet. So a commit tagged `v1.2.3` still contains the
  previous release's number.
- `commit-msg` requires [Conventional Commits](https://www.conventionalcommits.org/) messages:

  ```
  <type>(<optional scope>): <description>

  [optional body]

  [optional footer(s)]
  ```

  `<type>` is `feat`, `fix`, `docs`, `style`, `refactor`, `test` or `chore`. Add `!` before the
  colon for a breaking change. Git's own merge, revert, fixup and squash messages are accepted.
- `reference-transaction` refuses to create tags such as `1.2.3`, including ones fetched from a
  remote. Use `v1.2.3`. It can't stop tags created on GitHub or in clones without the hooks.

The chart turns `+` into `_` for its default image tag and version label. No published image has
that tag, so set `image.tag` when installing the chart without Skaffold.

## Automatic activation (optional)

Install [direnv](https://direnv.net/), hook it into your shell, and add these lines to `.env`:

```sh
PYENV_VERSION=3.15.3
VIRTUAL_ENV="${PWD}/.venv"
PATH="${PWD}/.venv/bin:${PATH}"
```

Then create the loader and approve it:

```sh
echo dotenv > .envrc
direnv allow
```

`.env` and `.envrc` are git-ignored. Never commit credentials.

## CI

`Jenkinsfile` builds a multi-architecture image and publishes it to Docker Hub as
`bitswarm/zeitgeister`. The tag comes from the `IMAGE_TAG` parameter, then the Git tag,
then `latest`. It relies on the `cloudbees-shared-lib` Jenkins library.

GitHub Actions runs on pushed `vX.Y.Z` tags: `release.yaml` creates a GitHub release, and
`semver.yaml` points `vX.Y` and `vX` at the highest release in each series. Those two tags move, so
run `git fetch --tags --force` to update local copies.
