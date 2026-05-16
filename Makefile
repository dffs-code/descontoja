.PHONY: help up down logs shell migrate seed test lint

help:
	@echo "Comandos disponíveis:"
	@echo "  make up         - Sobe todos os serviços (Docker)"
	@echo "  make down       - Derruba os serviços"
	@echo "  make logs       - Exibe logs em tempo real"
	@echo "  make shell      - Shell dentro do container api"
	@echo "  make migrate    - Roda migrações Alembic"
	@echo "  make seed       - Seed inicial do banco"
	@echo "  make test       - Roda testes"
	@echo "  make lint       - Checa estilo"
	@echo "  make dev        - Sobe infra + roda api local (sem Docker)"

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f

shell:
	docker compose exec api bash

migrate:
	docker compose exec api alembic upgrade head

seed:
	docker compose exec api python -m scripts.seed

test:
	pytest tests/ -v

lint:
	ruff check app/ main.py

# Dev local (requer postgres e redis rodando)
dev:
	docker compose up -d postgres redis
	uvicorn main:app --reload --host 0.0.0.0 --port 8000

worker-local:
	celery -A app.workers.tasks worker --loglevel=info

# Alembic helpers
migration:
	@read -p "Nome da migration: " name; \
	alembic revision --autogenerate -m "$$name"
