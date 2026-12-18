.PHONY: install install-dev install-hooks security docker-build docker-run docker-smoke sandbox-test sandbox-probe mi imports test-ui lint typecheck check test test-determinism test-perf run demo

# Everything `make test` and `make check` need on a clean machine. The service alone
# needs only requirements.txt (that is what the Docker image installs).
install:
	python3 -m pip install -r requirements-dev.txt

install-dev: install

# Lesson 9/12: git runs scripts/git-hooks/pre-commit before every commit (secret scan).
install-hooks:
	git config core.hooksPath scripts/git-hooks

# Lesson 9/12: code scan (Bandit), known vulnerabilities in dependencies (pip-audit),
# secrets in every tracked file. pip-audit needs network access.
security:
	python3 scripts/check_dependencies.py
	python3 -m bandit -r app demo scripts -q
	python3 -m pip_audit -r requirements.txt -r requirements-dev.txt
	python3 scripts/check_secrets.py --all
	python3 scripts/check_secrets.py --history

lint:
	python3 -m ruff check .
	python3 -m ruff format --check .

typecheck:
	python3 -m mypy

check: lint typecheck imports test mi

test:
	python3 -m pytest -m "not perf and not ui"

# Lesson 11: the dashboard in the installed Google Chrome, through Playwright.
test-ui:
	python3 -m pytest -m ui

# Lesson 9: radon maintainability index, every file must stay at MI >= 50.
mi:
	python3 scripts/check_maintainability.py

# Lesson 7: which module may import which (import-linter, [tool.importlinter] in pyproject.toml).
imports:
	PYTHONPATH=. lint-imports --no-cache

# Lesson 7: the same suite three times - twice in a row and once in reverse order.
test-determinism:
	python3 -m pytest -m "not perf and not ui" -q
	python3 -m pytest -m "not perf and not ui" -q
	python3 -m pytest -m "not perf and not ui" -q --reverse

test-perf:
	python3 -m pytest -m perf -v

run:
	python3 -m uvicorn app.main:app --reload $(if $(wildcard .env),--env-file .env,)

SCENARIO ?= small-business

demo:
	python3 -m demo.simulate --scenario $(SCENARIO)

# Container: the service with its SQLite file on the ab-data volume.
docker-build:
	docker build -t ab-test-platform .

docker-run: docker-build
	docker run --rm -p 8000:8000 -v ab-data:/data ab-test-platform

# Build, start, walk the main scenario over HTTP, stop. Runs in CI.
docker-smoke:
	sh scripts/docker_smoke.sh

# Lessons 10/12: run the suite inside the agent sandbox (no network, read-only repo, non-root),
# and prove the sandbox walls hold.
sandbox-test:
	sh scripts/sandbox.sh python3 -m pytest -q -m "not perf and not ui" -p no:cacheprovider

sandbox-probe:
	sh scripts/sandbox.sh python3 sandbox/probe.py
