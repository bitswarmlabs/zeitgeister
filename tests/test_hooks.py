import os
import shutil
import subprocess
from pathlib import Path

import pytest

HOOKS = Path(__file__).parents[1] / ".githooks"
PYPROJECT = '[project]\nname = "x"\nversion = "0.1.0"\n\n[tool.x]\nversion = "9"\n'
CHART = 'apiVersion: v2\nversion: 0.1.0\nappVersion: "1.16.0"\n'


@pytest.fixture
def repo(tmp_path: Path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=tmp_path,
            env=env,
            check=check,
            capture_output=True,
            text=True,
        )

    git("init", "-q")
    git("config", "user.name", "t")
    git("config", "user.email", "t@example.com")
    shutil.copytree(HOOKS, tmp_path / ".githooks")
    git("config", "core.hooksPath", ".githooks")
    (tmp_path / "charts/zeitgeister").mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text(PYPROJECT)
    (tmp_path / "charts/zeitgeister/Chart.yaml").write_text(CHART)
    git("add", "-A")
    git("commit", "-qm", "chore: first")
    return tmp_path, git


@pytest.mark.parametrize(
    "message",
    [
        "feat: add slideshow",
        "fix(web/auth)!: reject cross-site posts",
        "docs: update\n\nBody.\n\nRefs: #1",
        "Merge branch 'main'",
        "fixup! feat: add slideshow",
    ],
)
def test_conventional_commit_messages_are_accepted(repo, message) -> None:
    _, git = repo
    git("commit", "--allow-empty", "-qm", message)


@pytest.mark.parametrize(
    "message",
    [
        "add slideshow",
        "feature: add slideshow",
        "Feat: add slideshow",
        "feat(): add slideshow",
        "feat:add slideshow",
        "feat: ",
        "feat: add slideshow\nbody without a blank line",
    ],
)
def test_other_commit_messages_are_rejected(repo, message) -> None:
    _, git = repo
    result = git("commit", "--allow-empty", "-m", message, check=False)

    assert result.returncode != 0
    assert "commit-msg:" in result.stderr


def test_versions_follow_latest_release_tag_and_parent(repo) -> None:
    _, git = repo
    for tag in ("v1.2.3", "v1.10.0", "v1", "v2.0.0-rc1"):
        git("tag", tag)
    parent = git("rev-parse", "--short=7", "HEAD").stdout.strip()
    git("commit", "-qm", "chore: second", "--allow-empty")

    expected = f"1.10.0+{parent}.dirty"
    assert git("show", "HEAD:pyproject.toml").stdout == PYPROJECT.replace(
        '"0.1.0"', f'"{expected}"'
    )
    assert git("show", "HEAD:charts/zeitgeister/Chart.yaml").stdout == (
        f'apiVersion: v2\nversion: {expected}\nappVersion: "{expected}"\n'
    )
    assert git("status", "--porcelain", "-uno").stdout == ""


def test_untagged_history_falls_back_to_0_1_0(repo) -> None:
    root, git = repo
    parent = git("rev-parse", "--short=7", "HEAD").stdout.strip()
    git("commit", "-qm", "chore: second", "--allow-empty")

    assert f'"0.1.0+{parent}.dirty"' in (root / "pyproject.toml").read_text()


def test_unstaged_edits_are_not_committed(repo) -> None:
    root, git = repo
    with (root / "pyproject.toml").open("a") as file:
        file.write("# unstaged\n")
    git("commit", "-qm", "chore: second", "--allow-empty")

    assert "# unstaged" not in git("show", "HEAD:pyproject.toml").stdout
    assert "# unstaged" in (root / "pyproject.toml").read_text()
    assert ".dirty" in (root / "pyproject.toml").read_text()


@pytest.mark.parametrize("annotate", [(), ("-a", "-m", "release")])
def test_release_tag_without_v_is_blocked(repo, annotate) -> None:
    _, git = repo
    result = git("tag", *annotate, "1.2.3", check=False)

    assert result.returncode != 0
    assert "use 'v1.2.3'" in result.stderr
    assert git("tag").stdout == ""


def test_other_tags_can_be_created_and_bad_ones_deleted(repo) -> None:
    _, git = repo
    for tag in ("v1.2.3", "1.2", "build-1.2.3"):
        git("tag", tag)
    git("-c", "core.hooksPath=/dev/null", "tag", "4.5.6")
    git("tag", "-d", "4.5.6")

    assert git("tag").stdout.split() == ["1.2", "build-1.2.3", "v1.2.3"]
