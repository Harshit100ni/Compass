.DEFAULT_GOAL := help

UV ?= uv
COMPOSE ?= docker compose

.PHONY: help install lock sync format lint check test hooks pre-commit up down restart build rebuild logs ps clean

help: ## Show this help
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install runtime + dev dependencies into .venv
	$(UV) sync --all-extras

lock: ## Refresh uv.lock
	$(UV) lock

sync: ## Sync .venv to lockfile
	$(UV) sync --all-extras

format: ## Format with ruff
	$(UV) run ruff format .

lint: ## Lint with ruff (autofix)
	$(UV) run ruff check --fix .

check: format lint ## Run format + lint

test: ## Run pytest
	$(UV) run pytest -q

hooks: ## Install pre-commit git hooks
	$(UV) run pre-commit install

pre-commit: ## Run pre-commit on all files
	$(UV) run pre-commit run --all-files

up: ## Start the docker-compose stack (detached)
	$(COMPOSE) up -d

down: ## Stop the docker-compose stack
	$(COMPOSE) down

restart: down up ## Restart the docker-compose stack

build: ## Build docker images without cache
	$(COMPOSE) build --no-cache

rebuild: ## Rebuild images and restart the stack
	$(COMPOSE) up --build -d

logs: ## Tail docker-compose logs
	$(COMPOSE) logs -f

ps: ## Show docker-compose service status
	$(COMPOSE) ps

clean: ## Remove caches and build artifacts
	rm -rf .pytest_cache .ruff_cache build dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
