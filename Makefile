# Port de l'API ; ex. : make run PORT=8001 puis make seed PORT=8001
PORT ?= 8000
JMETER ?= jmeter
URL ?= http://localhost:$(PORT)
KEY ?= dev-reader

.PHONY: predict jmeter release monitoring-up monitoring-down traffic install format lint test dataset track mlflow-ui run seed jmx loadtest ci docker sonar clean

install:   ## dépendances de développement
	pip install -e ".[dev]"

format:    ## black puis ruff --fix
	black .
	ruff check --fix .

lint:      ## vérifie sans modifier (utilisé par la CI)
	ruff check .
	black --check .

test:      ## pytest avec couverture (seuil 85 %)
	pytest

dataset:   ## régénère le jeu de données synthétique (graine 42)
	python scripts/gen_dataset.py

track:     ## expériences MLflow + porte de validation + export des poids
	python scripts/track_experiments.py --register --must-beat-baseline --min-ndcg 0.65 --min-f1 0.70

mlflow-ui: ## interface MLflow sur http://localhost:5000
	mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000

run:       ## API locale sur http://localhost:8000 (documentation sur /docs)
	EMATCHING_WEIGHTS_FILE=models/scoring_weights.json \
	EMATCHING_REFERENCE_SCORES=models/reference_scores.json \
	uvicorn --factory ematching.api:app_factory --app-dir src --reload --port $(PORT)

seed:      ## charge le jeu de données dans l'API qui tourne
	python scripts/seed_api.py --url http://localhost:$(PORT)

jmx:       ## régénère les plans JMeter
	python scripts/make_jmx.py

loadtest:  ## test de charge de secours (sans JMeter), API déjà lancée et chargée
	python loadtest/python_loadtest.py --users 50 --duration 60 --label manuel

jmeter:    ## test du TP (20 utilisateurs x 10) ; ex. : make jmeter JMETER=~/Downloads/apache-jmeter-5.6.3/bin/jmeter
	rm -rf results.jtl jmeter-report
	$(JMETER) -n -t performance/test.jmx -Jport=$(PORT) -l results.jtl -e -o jmeter-report
	python performance/check_results.py results.jtl

predict:   ## une prédiction sur l'API locale
	curl -s -X POST http://localhost:$(PORT)/predict -H "Content-Type: application/json" \
	  -H "X-API-Key: dev-reader" --data-binary @performance/payload.json | python -m json.tool

release:   ## package déployé sur Azure
	rm -rf release && bash scripts/build_release.sh release

monitoring-up:   ## Prometheus (:9090) et Grafana (:3000)
	cd monitoring && docker compose up -d

monitoring-down:
	cd monitoring && docker compose down

traffic:   ## prédictions variées pour animer Grafana ; ex. : make traffic URL=https://... KEY=...
	python scripts/send_traffic.py --url $(URL) --key $(KEY)

ci: lint test track   ## ce que fait la CI avant le build

docker:    ## image de production
	docker build -t anapec-ematching:local .

sonar:     ## analyse SonarQube (serveur : docker compose --profile quality up -d)
	pytest && docker run --rm --network host -v "$(CURDIR):/usr/src" \
	  -e SONAR_HOST_URL=http://localhost:9000 -e SONAR_TOKEN=$(SONAR_TOKEN) \
	  sonarsource/sonar-scanner-cli

clean:
	rm -rf .pytest_cache .ruff_cache htmlcov coverage.xml .coverage var mlruns mlflow.db results.jtl jmeter-report release
