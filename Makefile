.PHONY: help api-dev web-dev test lint format docker-up docker-down migrate-up migrate-down

help:
	@echo "SignalIntel Development Commands:"
	@echo "  make api-dev      - Start FastAPI backend locally"
	@echo "  make web-dev      - Start Next.js frontend locally"
	@echo "  make test         - Run backend Pytest suite"
	@echo "  make lint         - Run Ruff linter"
	@echo "  make format       - Format backend code with Black"
	@echo "  make docker-up    - Start all services with Docker Compose"
	@echo "  make docker-down  - Stop Docker Compose services"
	@echo "  make migrate-up   - Run Alembic upgrade head"
	@echo "  make migrate-down - Run Alembic downgrade -1"

api-dev:
	cd apps/api && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

web-dev:
	cd apps/web && npm run dev

test:
	cd apps/api && pytest

lint:
	cd apps/api && ruff check app tests

format:
	cd apps/api && black app tests

docker-up:
	docker compose up --build

docker-down:
	docker compose down

migrate-up:
	cd apps/api && alembic upgrade head

migrate-down:
	cd apps/api && alembic downgrade -1
