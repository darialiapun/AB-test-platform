.PHONY: install test test-perf run demo

install:
	python3 -m pip install -r requirements.txt

test:
	python3 -m pytest -m "not perf"

test-perf:
	python3 -m pytest -m perf -v

run:
	python3 -m uvicorn app.main:app --reload $(if $(wildcard .env),--env-file .env,)

SCENARIO ?= small-business

demo:
	python3 -m demo.simulate --scenario $(SCENARIO)
