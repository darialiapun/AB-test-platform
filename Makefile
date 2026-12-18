.PHONY: install install-dev lint typecheck check test test-determinism test-perf run demo

install:
	python3 -m pip install -r requirements.txt

install-dev:
	python3 -m pip install -r requirements-dev.txt

lint:
	python3 -m ruff check .
	python3 -m ruff format --check .

typecheck:
	python3 -m mypy

check: lint typecheck test

test:
	python3 -m pytest -m "not perf"

# Lesson 7: the same suite three times - twice in a row and once in reverse order.
test-determinism:
	python3 -m pytest -m "not perf" -q
	python3 -m pytest -m "not perf" -q
	python3 -m pytest -m "not perf" -q --reverse

test-perf:
	python3 -m pytest -m perf -v

run:
	python3 -m uvicorn app.main:app --reload $(if $(wildcard .env),--env-file .env,)

SCENARIO ?= small-business

demo:
	python3 -m demo.simulate --scenario $(SCENARIO)
