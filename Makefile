.PHONY: dev up down logs build rebuild clean test test-backend test-frontend lint

dev:
	docker compose up

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

build:
	docker compose build

rebuild:
	docker compose build --no-cache

clean:
	docker compose down -v

test: test-backend test-frontend

test-backend:
	docker compose run --rm backend pytest

test-frontend:
	docker compose run --rm frontend pnpm test

lint:
	docker compose run --rm backend ruff check .
	docker compose run --rm backend mypy app
	docker compose run --rm frontend pnpm lint
