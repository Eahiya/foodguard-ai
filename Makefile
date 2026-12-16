# FoodGuard AI — common tasks. Run `make help` for the list.
# Docker path:     make up      (everything in containers)
# Non-Docker path: make install && make dev   (db + redis in Docker, api + frontend local)

SHELL := /bin/bash
VENV  := .venv
PY    := $(VENV)/bin/python
BIN   := $(VENV)/bin
COMPOSE := docker compose

.DEFAULT_GOAL := help
.PHONY: help install hooks dev up down logs build migrate seed init demo pipeline \
        test test-backend test-ml test-frontend lint typecheck format e2e clean probe notebooks docs

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

# ------------------------------------------------------------------ setup
install: ## Create .venv (Python 3.11) with backend + ml, and install frontend deps
	@command -v uv >/dev/null && uv venv -p 3.11 $(VENV) || python3.11 -m venv $(VENV)
	@if command -v uv >/dev/null; then uv pip install -p $(PY) -e "backend[dev]" -e "ml[dev]" pre-commit; \
	 else $(PY) -m pip install -e "backend[dev]" -e "ml[dev]" pre-commit; fi
	cd frontend && npm ci
	@test -f .env || (cp .env.example .env && echo "Created .env from .env.example")

hooks: ## Install the pre-commit git hooks
	$(BIN)/pre-commit install

# ------------------------------------------------------------------ run
dev: ## Local dev: db + redis in Docker, API (reload) and Next.js dev server on the host
	$(COMPOSE) up -d db redis
	@trap 'kill 0' INT TERM EXIT; \
	 (cd backend && ../$(BIN)/uvicorn app.main:app --reload --port 8000) & \
	 (cd frontend && npm run dev) & \
	 wait

up: ## Build and start the whole stack in Docker (detached)
	$(COMPOSE) up -d --build

down: ## Stop the stack (keeps the database volume)
	$(COMPOSE) down

logs: ## Follow logs from all services
	$(COMPOSE) logs -f --tail=100

build: ## Build Docker images
	$(COMPOSE) build

# ------------------------------------------------------------------ data & ML
migrate: ## Apply database migrations
	cd backend && ../$(BIN)/alembic upgrade head

seed: ## Seed countries, commodities, IKS notes and the three users from .env
	cd backend && ../$(PY) -m app.db.seed

init: ## Start db + redis, then migrate + seed + Demo Mode data (what the compose `init` service does)
	$(COMPOSE) up -d --wait db redis
	$(MAKE) migrate seed demo

demo: ## Build the synthetic Demo Mode panel and load it into the database
	$(PY) -m foodguard_ml.pipeline --demo all --load-db

pipeline: ## Real data: ingest → build (features + labels) → load (train/evaluate/publish: Phase 3)
	$(PY) -m foodguard_ml.pipeline --real all --load-db

probe: ## Print what each live source returns now (needs network access to the sources)
	@for s in wfp_hdx pinksheet faostat fx weather acled fpma; do \
	  echo "== $$s"; $(PY) -m foodguard_ml.ingest.$$s --probe || true; done

notebooks: ## Run the EDA notebooks end to end and save their outputs
	cd notebooks && for nb in *.ipynb; do ../$(BIN)/jupyter execute --inplace "$$nb" || exit 1; done

docs: ## Regenerate docs/FEATURES.md from the feature registry
	$(PY) -m foodguard_ml.features.docs

# ------------------------------------------------------------------ quality
test: test-backend test-ml test-frontend ## Run all unit tests

test-backend:
	cd backend && ../$(BIN)/pytest -q

test-ml:
	cd ml && ../$(BIN)/pytest -q

test-frontend:
	cd frontend && npm test

lint: ## ruff + black --check (Python), ESLint + Prettier --check (frontend)
	cd backend && ../$(BIN)/ruff check . && ../$(BIN)/black --check .
	cd ml && ../$(BIN)/ruff check . && ../$(BIN)/black --check .
	cd frontend && npm run lint && npm run format:check

typecheck: ## mypy (Python) and tsc --noEmit (frontend)
	cd backend && ../$(BIN)/mypy .
	cd ml && ../$(BIN)/mypy .
	cd frontend && npm run typecheck

format: ## Auto-format all code
	cd backend && ../$(BIN)/ruff check --fix . && ../$(BIN)/black .
	cd ml && ../$(BIN)/ruff check --fix . && ../$(BIN)/black .
	cd frontend && npm run format

e2e: ## Playwright end-to-end tests against the running stack (Phase 6)
	cd frontend && npx playwright test

clean: ## Remove caches and build output (not data or the DB volume)
	find . -name __pycache__ -type d -prune -exec rm -rf {} + ; \
	rm -rf .pytest_cache .mypy_cache .ruff_cache frontend/.next
