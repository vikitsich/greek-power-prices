VENV ?= .venv
PY := $(VENV)/bin/python
# Run from source: macOS may hide the editable-install .pth file, which
# Python 3.14+ then skips.
export PYTHONPATH := src
# Local secrets such as ENTSOE_API_TOKEN
-include .env
export
GP := $(PY) -m greekpower.cli

.PHONY: setup up down fetch henex load test sql clean

setup: ## Create the virtualenv and install dependencies
	python3 -m venv $(VENV)
	$(PY) -m pip install -q -e '.[dev]'

up: ## Start ClickHouse
	docker compose up -d --wait

down: ## Stop all services (data is kept in a Docker volume)
	docker compose down

fetch: ## Update the archive from sources that work anywhere (also run in CI)
	$(GP) entsoe
	$(GP) weather-history
	$(GP) weather-forecast

henex: ## Update the archive with HEnEx day-ahead results (local machines only)
	$(GP) henex

load: ## Load the whole archive into ClickHouse
	$(GP) load

test:
	$(VENV)/bin/pytest -q

sql: ## Open a ClickHouse SQL shell
	docker exec -it greekpower-clickhouse clickhouse-client -d power

clean: ## Stop services and delete the warehouse data (the archive stays)
	docker compose down -v
