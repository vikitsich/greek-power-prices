VENV ?= .venv
PY := $(VENV)/bin/python

.PHONY: setup up down ingest test sql clean

setup: ## Create the virtualenv and install the package
	python3 -m venv $(VENV)
	$(PY) -m pip install -q -e '.[dev]'

up: ## Start ClickHouse
	docker compose up -d --wait

down: ## Stop all services (data is kept in a Docker volume)
	docker compose down

ingest: ## Load every day currently published by HEnEx
	$(VENV)/bin/greekpower ingest

test:
	$(VENV)/bin/pytest -q

sql: ## Open a ClickHouse SQL shell
	docker exec -it greekpower-clickhouse clickhouse-client -d power

clean: ## Stop services and delete the stored data
	docker compose down -v
