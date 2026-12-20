.PHONY: up down test lint

up:
	docker compose up --build

down:
	docker compose down

test:
	python -m pytest

lint:
	ruff check apps services libs
