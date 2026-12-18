"""The secret scanner (scripts/check_secrets.py) runs as a git pre-commit hook and in CI.

Fake secrets are built by concatenation so that this file itself never contains
a string the scanner (or GitHub push protection) would flag."""

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.check_secrets import find_secrets, is_forbidden_path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_secrets.py"

FAKE_SECRETS = {
    "GitHub classic token": "ghp_" + "a1B2" * 9,
    "GitHub fine-grained token": "github_pat_" + "11ABCDEFG0" + "x" * 72,
    "AWS access key id": "AKIA" + "ABCDEFGHIJKLMNOP",
    "Private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "Anthropic API key": "sk-ant-" + "api03-" + "z" * 40,
    "Slack token": "xoxb-" + "1234567890-" + "abcdefghij",
    "GitLab token": "glpat-" + "a1B2c3D4e5F6g7H8i9J0",
    "OpenAI API key": "sk-" + "proj-" + "a1B2" * 10,
}


@pytest.mark.parametrize(("kind", "secret"), FAKE_SECRETS.items())
def test_known_secret_formats_are_found(kind: str, secret: str) -> None:
    text = f'TOKEN = "{secret}"\n'
    assert find_secrets(text) == [f"line 1: {kind}"]


@pytest.mark.parametrize(
    "text",
    [
        "users = 10000\n",
        'experiment_id = "exp_1"\n',
        "sha = hashlib.sha256(key.encode()).hexdigest()\n",
        "# ghp_ is the prefix of a GitHub token\n",
        'variant = "ghp_short"\n',
    ],
)
def test_ordinary_code_is_not_flagged(text: str) -> None:
    assert find_secrets(text) == []


def test_line_number_points_at_the_secret() -> None:
    text = "a = 1\nb = 2\nkey = '" + FAKE_SECRETS["AWS access key id"] + "'\n"
    assert find_secrets(text) == ["line 3: AWS access key id"]


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        "config/.env",
        ".env.production",
        "deploy/id_rsa",
        "key.pem",
        ".ENV",
        "KEY.PEM",
        "ID_RSA",
        "api.token",
    ],
)
def test_files_that_hold_secrets_are_forbidden(path: str) -> None:
    assert is_forbidden_path(path)


@pytest.mark.parametrize("path", [".env.example", "app/main.py", "docs/environment.md", "README.md"])
def test_ordinary_files_are_allowed(path: str) -> None:
    assert not is_forbidden_path(path)


def test_cli_fails_and_names_file_and_line(tmp_path: Path) -> None:
    leaked = tmp_path / "settings.py"
    leaked.write_text("x = 1\nTOKEN = '" + FAKE_SECRETS["GitHub classic token"] + "'\n")
    clean = tmp_path / "clean.py"
    clean.write_text("x = 1\n")

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(clean), str(leaked)], capture_output=True, text=True
    )

    assert result.returncode == 1
    assert f"{leaked}: line 2: GitHub classic token" in result.stderr
    assert "Commit blocked" in result.stderr


def test_cli_passes_on_clean_files(tmp_path: Path) -> None:
    clean = tmp_path / "clean.py"
    clean.write_text("x = 1\n")
    result = subprocess.run([sys.executable, str(SCRIPT), str(clean)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_repository_has_no_secrets() -> None:
    # The same scan CI runs: every file tracked by git.
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--all"], capture_output=True, text=True, cwd=SCRIPT.parent.parent
    )
    assert result.returncode == 0, result.stderr


def _git_repo_with(tmp_path: Path, name: str, content: str) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / name).write_text(content)
    subprocess.run(["git", "add", name], cwd=repo, check=True)
    return repo


def test_non_ascii_file_names_are_scanned_in_all_and_staged_modes(tmp_path: Path) -> None:
    # git quotes non-ASCII paths by default ("\320\272..."); the scanner must not
    # silently skip such a file (--all) or crash on it (--staged).
    repo = _git_repo_with(tmp_path, "настройки.py", "TOKEN = '" + FAKE_SECRETS["AWS access key id"] + "'\n")
    for mode in ("--all", "--staged"):
        result = subprocess.run([sys.executable, str(SCRIPT), mode], capture_output=True, text=True, cwd=repo)
        assert result.returncode == 1, (mode, result.stderr)
        assert "настройки.py: line 1: AWS access key id" in result.stderr, mode


def test_cli_fails_on_a_missing_file_instead_of_passing(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path / "no_such_file.py")], capture_output=True, text=True
    )
    assert result.returncode == 2
    assert "cannot read" in result.stderr


def test_cli_without_arguments_is_a_usage_error() -> None:
    result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 2
    assert "usage" in result.stderr.lower()


def _scan(repo: Path, mode: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), mode], capture_output=True, text=True, cwd=repo)


def test_one_broken_byte_does_not_hide_a_file_from_the_scan(tmp_path: Path) -> None:
    # A file that is not valid UTF-8 was treated as binary and skipped by --all.
    repo = _git_repo_with(tmp_path, "config.py", "")
    secret = FAKE_SECRETS["AWS access key id"].encode()
    (repo / "config.py").write_bytes(b"# caf\xe9\nKEY = '" + secret + b"'\n")
    subprocess.run(["git", "add", "config.py"], cwd=repo, check=True)
    for mode in ("--all", "--staged"):
        result = _scan(repo, mode)
        assert result.returncode == 1, mode
        assert "config.py: line 2: AWS access key id" in result.stderr, mode


def test_personal_paths_are_not_committed(tmp_path: Path) -> None:
    for home in ("/home/" + "alice/project", "/Users/" + "alice/project"):
        assert find_secrets(f"see {home}\n") == ["line 1: Personal path"]
    assert find_secrets("docker mounts /home/agent and /Users/<name>/x\n") == []


def test_secret_deleted_later_is_still_found_in_history(tmp_path: Path) -> None:
    repo = _git_repo_with(tmp_path, "a.py", "KEY = '" + FAKE_SECRETS["GitHub classic token"] + "'\n")
    commit = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"]
    subprocess.run(commit, cwd=repo, check=True)
    (repo / "a.py").write_text("KEY = None\n")
    subprocess.run(["git", "add", "a.py"], cwd=repo, check=True)
    subprocess.run(commit, cwd=repo, check=True)
    assert _scan(repo, "--all").returncode == 0
    result = _scan(repo, "--history")
    assert result.returncode == 1
    assert "a.py: GitHub classic token" in result.stderr


@pytest.mark.parametrize(("branch", "code"), [("main", 1), ("feature", 0)])
def test_pre_commit_hook_stops_direct_commits_to_main(tmp_path: Path, branch: str, code: int) -> None:
    repo = _git_repo_with(tmp_path, "a.py", "x = 1\n")
    subprocess.run(["git", "symbolic-ref", "HEAD", f"refs/heads/{branch}"], cwd=repo, check=True)
    (repo / "scripts").symlink_to(SCRIPT.parent)
    hook = SCRIPT.parent / "git-hooks" / "pre-commit"
    result = subprocess.run(["sh", str(hook)], cwd=repo, capture_output=True, text=True)
    assert result.returncode == code, result.stderr
    assert ("branch" in result.stderr) == (code == 1)
