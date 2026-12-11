.PHONY: up down logs test lint demo seed

up:
	docker compose up --build -d

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=200

test:
	cd backend && pytest -q
	cd sdk && pytest -q

lint:
	cd backend && ruff check app tests

seed:
	cd backend && python -m scripts.seed

demo:
	docker compose up --build -d
	@echo \"Waiting for API...\"
	@sleep 10
	docker compose exec -T api python -m scripts.seed
	docker compose exec -T api python -m simulator run --scenario sudden_drift --base-url http://localhost:8000
	@echo \"Demo ready: http://localhost:3000 (demo@driftguard.dev / demo12345)\"
