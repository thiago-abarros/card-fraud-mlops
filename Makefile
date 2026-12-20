SHELL := /bin/sh
.DEFAULT_GOAL := help
SOURCE ?= kaggle
ifeq ($(IN_DEV_CONTAINER),1)
RUN := uv run --locked python scripts/operate.py
DEV := uv run --locked
else
RUN := docker compose exec -T worker python scripts/operate.py
DEV := docker compose run --rm --no-deps dev uv run --locked
endif

.PHONY: help up down logs status data mlops run run-local demo challenge verify verify-demo report smoke-failures smoke-rollback replay test lint format ci
help:
	@echo "Host: up | down | logs"
	@echo "Host + Dev Container: status | data | mlops | run | run-local | replay | report | verify"
	@echo "Demo: demo | verify-demo | challenge | smoke-failures | smoke-rollback"
	@echo "Development: test | lint | format | ci"
	@echo "SOURCE=kaggle (default), local or demo"
ifeq ($(IN_DEV_CONTAINER),1)
up down logs:
	@echo "Use the host terminal to manage Docker Compose: make $@" >&2; exit 2
else
up:
	docker compose --profile dev build dev
	docker compose up --build -d --wait worker
down:
	docker compose --profile dev down
logs:
	docker compose logs --tail 100 -f worker api
endif
status data mlops run report verify:
	$(RUN) $@ --source $(SOURCE)
demo:
	$(RUN) run --source demo
verify-demo:
	$(RUN) verify --source demo
challenge:
	$(RUN) challenge
run-local:
	$(RUN) run --source local
replay:
	$(RUN) run --source $(SOURCE) --refresh
smoke-rollback:
ifeq ($(IN_DEV_CONTAINER),1)
	CHECK_ROLLBACK=1 uv run --locked pytest -q tests/integration
else
	docker compose run --rm --no-deps -e CHECK_ROLLBACK=1 dev uv run --locked pytest -q tests/integration
endif
smoke-failures:
	$(RUN) failures
test:
	$(DEV) pytest -q
lint:
	$(DEV) ruff check src tests scripts
	$(DEV) ruff format --check src tests scripts
format:
	$(DEV) ruff format src tests scripts
ci: lint test
