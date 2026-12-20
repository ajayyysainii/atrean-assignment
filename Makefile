.PHONY: setup dev api web test ground-truth eval

BACKEND := backend
FRONTEND := frontend

## Install Python (uv) and frontend (npm) dependencies
setup:
	cd $(BACKEND) && uv sync
	cd $(FRONTEND) && npm install

## Run API (:8000) and web app (:5173) together
dev:
	$(MAKE) -j2 api web

api:
	cd $(BACKEND) && uv run uvicorn app.api:app --reload --port 8000

web:
	cd $(FRONTEND) && npm run dev

## Unit tests and SQL-vs-pandas cross-checks
test:
	cd $(BACKEND) && uv run pytest -q

## Independent expected answers (pandas only)
ground-truth:
	cd $(BACKEND) && uv run python -m evals.ground_truth

## Ground truth, then both eval configs, then results/report.md
eval: ground-truth
	cd $(BACKEND) && uv run python -m evals.run_eval --configs A,B
