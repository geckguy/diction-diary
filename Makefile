# Diction Diary developer tasks. Run from the repo root.

# Extra arguments for `diction-diary serve` under `make dev`,
# e.g. make dev SERVE_ARGS="--dev-fakes --config /tmp/dd/config.toml"
SERVE_ARGS ?=

.PHONY: setup dev build test lint e2e

setup:
	uv sync
	pnpm --dir web install
	@if [ -f config.toml ]; then \
		echo "config.toml exists; leaving it alone"; \
	else \
		cp config.example.toml config.toml && echo "created config.toml from config.example.toml"; \
	fi

dev:
	@scripts/dev.sh $(SERVE_ARGS)

build:
	pnpm --dir web build

test:
	uv run pytest
	pnpm --dir web exec vitest run

lint:
	uv run ruff check
	uv run ruff format --check
	pnpm --dir web run check
	pnpm --dir web run lint

# The Playwright end-to-end test: builds the app, serves it with --dev-fakes from a
# temp data_dir, and drives the installed Google Chrome. Not part of `make test`.
e2e:
	pnpm --dir web exec playwright test
