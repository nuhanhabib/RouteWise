.PHONY: help up down logs demo-org migrate test test-backend test-frontend lint

help:
	@echo "up             Build and start the local stack"
	@echo "down           Stop the stack (data volumes are kept)"
	@echo "logs           Follow logs from all services"
	@echo "migrate        Apply database migrations"
	@echo "demo-org       Create a demo organization with one user per role"
	@echo "test           Run backend and frontend test suites"
	@echo "lint           Run all linters and type checks"

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f

migrate:
	docker compose exec backend python manage.py migrate

demo-org:
	docker compose exec backend python manage.py create_demo_org

test: test-backend test-frontend

test-backend:
	docker compose exec -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest

test-frontend:
	docker compose exec frontend npm test

lint:
	docker compose exec backend sh -c "ruff check . && ruff format --check . && mypy ."
	docker compose exec frontend sh -c "npm run lint && npm run typecheck"
