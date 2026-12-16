# DrillX: one-command start with Docker Compose.
# Requires Docker with the Compose plugin and make (GNU Make 3.81 on macOS is enough).
# Every target uses only this project's containers, image and volume.

PORT ?= 8000
PROJECT ?= drillx
WAIT_SECONDS ?= 90
COMPOSE := docker compose
# Host Python 3 for the health check (scripts/check_health.py, standard library only).
PYTHON ?= python3
URL = http://localhost:$(PORT)
# Variables passed to every Compose command.
ENVVARS = DRILLX_PORT=$(PORT) DRILLX_PROJECT=$(PROJECT)

.DEFAULT_GOAL := help
.PHONY: help up down restart logs status test check config wait health require-docker

help: ## List commands and the default URL
	@echo "DrillX - spectral gamma workspace"
	@echo ""
	@echo "Usage: make <command> [PORT=8000]"
	@echo ""
	@awk 'BEGIN {FS = ":.*## "} /^[a-z][a-z-]*:.*## / {printf "  %-9s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "URL after 'make up': $(URL)  (this computer only)"
	@echo "Another port:        make up PORT=8001"

require-docker:
	@command -v docker >/dev/null 2>&1 || { echo "Docker is not installed. Install Docker Desktop (macOS) or Docker Engine (Linux)." >&2; exit 1; }
	@$(COMPOSE) version >/dev/null 2>&1 || { echo "The Docker Compose plugin is missing ('docker compose')." >&2; exit 1; }
	@docker info >/dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop or the Docker service, then retry." >&2; exit 1; }

config: require-docker ## Validate the Compose configuration
	@$(ENVVARS) $(COMPOSE) config --quiet && echo "Compose configuration is valid."

up: require-docker ## Build, start in the background, wait until healthy, print the URL
	@$(ENVVARS) $(COMPOSE) up --detach --build --remove-orphans app \
		|| { echo "" >&2; echo "DrillX could not start. If port $(PORT) is already in use, run 'make up PORT=8001'." >&2; \
		     $(ENVVARS) $(COMPOSE) logs --no-color --tail 40 app >&2 2>/dev/null; exit 1; }
	@$(MAKE) --no-print-directory wait PORT=$(PORT) PROJECT=$(PROJECT)
	@echo ""
	@echo "DrillX is running at $(URL)"

wait:
	@echo "Waiting up to $(WAIT_SECONDS)s for DrillX to become healthy..."
	@elapsed=0; \
	while [ $$elapsed -lt $(WAIT_SECONDS) ]; do \
		state=$$($(ENVVARS) $(COMPOSE) ps --format '{{.Health}}' app 2>/dev/null); \
		if [ "$$state" = "healthy" ] && $(PYTHON) scripts/check_health.py $(URL) --timeout 3 --quiet 2>/dev/null; then exit 0; fi; \
		if [ -z "$$($(ENVVARS) $(COMPOSE) ps --status running --quiet app 2>/dev/null)" ]; then \
			echo "DrillX stopped during startup. Recent logs:" >&2; \
			$(ENVVARS) $(COMPOSE) logs --no-color --tail 60 app >&2; exit 1; \
		fi; \
		sleep 2; elapsed=$$((elapsed + 2)); \
	done; \
	echo "DrillX did not become healthy within $(WAIT_SECONDS)s (state: $${state:-unknown}). Recent logs:" >&2; \
	$(ENVVARS) $(COMPOSE) logs --no-color --tail 60 app >&2; \
	exit 1

health: ## Check the running app's /api/health on the published port
	@$(PYTHON) scripts/check_health.py $(URL) \
		|| { echo "Is DrillX running? Try 'make status', 'make logs' or 'make up PORT=$(PORT)'." >&2; exit 1; }

down: require-docker ## Stop and remove the app container (data volume is kept)
	@$(ENVVARS) $(COMPOSE) down --remove-orphans
	@echo "DrillX stopped. Saved datasets remain in the '$(PROJECT)_drillx-data' volume."

restart: require-docker ## Restart the app and wait until it is healthy
	@$(ENVVARS) $(COMPOSE) restart app
	@$(MAKE) --no-print-directory wait PORT=$(PORT) PROJECT=$(PROJECT)
	@echo "DrillX is running at $(URL)"

logs: require-docker ## Follow recent app logs (Ctrl+C to stop following)
	@$(ENVVARS) $(COMPOSE) logs --follow --tail 100 app

status: require-docker ## Show service state and health
	@$(ENVVARS) $(COMPOSE) ps --all app
	@state=$$($(ENVVARS) $(COMPOSE) ps --format '{{.Health}}' app 2>/dev/null); \
	if [ -n "$$state" ]; then echo "Health: $$state  URL: $(URL)"; else echo "DrillX is not running. Start it with 'make up'."; fi

test: require-docker ## Run the full pytest suite in a disposable test container
	@$(ENVVARS) $(COMPOSE) --profile test build test
	@$(ENVVARS) $(COMPOSE) --profile test run --rm --no-deps test

check: ## Validate Compose, run tests, then check the running app (does not start it)
	@$(MAKE) --no-print-directory config PORT=$(PORT) PROJECT=$(PROJECT)
	@$(MAKE) --no-print-directory test PORT=$(PORT) PROJECT=$(PROJECT)
	@$(MAKE) --no-print-directory health PORT=$(PORT)
