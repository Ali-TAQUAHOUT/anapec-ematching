[English](README.md)

# ANAPEC e-matching : prototype de rapprochement explicable

Prototype d'une solution d'e-matching entre **offres d'emploi** et **chercheurs
d'emploi** (profils structurés), inspiré du CPS de l'appel d'offres n°13/2026 de
l'ANAPEC. Projet du cours « Déploiement des systèmes intelligents » : le cœur
métier est volontairement petit, l'effort porte sur la chaîne qualité et
déploiement (ruff, black, pytest, SonarQube, MLflow, JMeter, GitHub Actions, Azure,
Prometheus, Grafana).

> Ce n'est **pas** la solution du marché (20 mois, 8 phases, SLA 99,5 %). C'est un
> prototype du moteur de rapprochement, de son intégration par API et de son
> cycle de vie. Les données sont **synthétiques**, et les jugements de pertinence
> sont **simulés** : voir `docs/rapport.md`, section Limites.

## Ce que fait le système

- Reçoit des offres et des profils par API (ou par import en masse depuis le SI).
- Classe les profils pour une offre, ou les offres pour un profil, avec un **score
  expliqué** (compétences trouvées, manquantes, écarts de niveau, expérience).
- Garde l'**humain décisionnaire** : seul un conseiller enregistre une décision, avec
  un motif pour écarter. L'administrateur ne peut pas décider.
- Ne contient **aucun attribut sensible** (âge, sexe, nationalité…) : ils ne
  peuvent donc pas entrer dans le score.
- Se supervise : latences par route, dérive de la distribution des scores (PSI),
  journal d'audit sans donnée personnelle, effacement d'un profil.

## Démarrage rapide

```bash
python -m venv .venv && source .venv/bin/activate
make install            # pip install -e ".[dev]"
make ci                 # ruff + black --check + pytest (couverture) + MLflow
make run                # API sur http://localhost:8000 (documentation : /docs)
make seed               # dans un autre terminal : charge le jeu de données
```

Clés d'API de développement (mode `EMATCHING_ENV=dev` uniquement) :
`dev-reader`, `dev-counselor`, `dev-admin`, à passer dans l'en-tête `X-API-Key`.
**En production, les clés sont obligatoires** (`.env.example`).

```bash
curl -H "X-API-Key: dev-reader" "localhost:8000/offers/O001/matches?k=3"
```

## Les outils du cours

| Outil | Fichiers | Commande |
|---|---|---|
| **black** (format) et **ruff** (lint, sécurité) | `pyproject.toml`, `.pre-commit-config.yaml` | `make lint`, `make format` |
| **pytest** + couverture (seuil 85 %) | `tests/`, `pyproject.toml` | `make test` |
| **SonarQube** | `sonar-project.properties`, `docker-compose.yml` | `make sonar` |
| **MLflow** (runs, registre, porte de validation) | `scripts/track_experiments.py` | `make track`, `make mlflow-ui` |
| **JMeter** | `performance/` (TP), `loadtest/` (scénarios complémentaires) | `make jmeter` |
| **CI/CD** (GitHub Actions vers Azure) | `.github/workflows/ci-cd.yml` | automatique au push |
| **Prometheus et Grafana** | `monitoring/` | `make monitoring-up`, `make traffic` |
| **Docker** | `Dockerfile`, `docker-compose.yml` | `make docker` |

## Organisation

```
src/ematching/   scoring.py (score), matching.py, tuning.py, monitoring.py, api.py,
                 routes_*.py, store.py (SQLite), security.py, taxonomy.py
scripts/         gen_dataset.py, track_experiments.py, make_jmx.py, seed_api.py
tests/           115 tests
performance/     plan JMeter du TP et décision automatique
monitoring/      Prometheus, tableau de bord et alertes Grafana
loadtest/        plans JMeter, outil de secours, résultats mesurés
models/          poids du score et scores de référence (produits par MLflow)
docs/            rapport.md (rapport du projet), GUIDE_AR.md (mise en route pas à pas)
```

## Ce qui a été exécuté, et ce qui ne l'a pas été

Exécuté : `ruff`, `black --check`, `pytest` (115 tests, couverture 99 %), la chaîne MLflow
et ses portes, le package de production avec ses smoke tests, le plan JMeter du TP (en
local), toutes les requêtes du tableau de bord sur un vrai serveur Prometheus, et
`actionlint` sur les workflows.

**Non exécuté** (demande vos comptes ou Docker) : SonarQube, GitHub Actions, déploiement
Azure, affichage dans Grafana, image Docker. Voir `docs/GUIDE_AR.md`.
