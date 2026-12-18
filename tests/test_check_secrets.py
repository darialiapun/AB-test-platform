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


@pytest.mark.parametrize("path", [".env", "config/.env", ".env.production", "deploy/id_rsa", "key.pem"])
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
