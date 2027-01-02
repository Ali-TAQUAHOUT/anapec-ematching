# ANAPEC e-matching

[Version française](README.fr.md)

**Matches job seekers with job offers, explains every score, and refuses to ship a model that is worse or too slow.**

![Removing skills from a profile: the score and its explanation change at once](docs/images/simulateur.gif)

*The simulator: remove a skill and the score is explained again. Synthetic data, interface in French.*

A prototype inspired by a tender from ANAPEC, the Moroccan employment agency. It is not the agency's solution, and it has no link with it.

## An explained score

| Part | Weight |
|---|---:|
| Skills asked and found | 35% |
| Level of these skills | 25% |
| Experience | 15% |
| Location | 15% |
| Education | 10% |

A missing mandatory skill lowers the total. **Age, sex and nationality are not in the data**, so they cannot enter the score. Only an employment counsellor can record a decision, with a reason when a profile is rejected.

## Results

Six configurations were compared with MLflow:

| Method | nDCG, quality of the ranking | F1 |
|---|---:|---:|
| Baseline (Jaccard) | 0.473 | |
| Skills only | 0.573 | |
| **Expert weights, kept** | **0.758** | **0.757** |
| Best of 1,001 weightings | 0.762 | 0.778 |
| Logistic regression | 0.748 | 0.793 |
| Random forest | 0.715 | 0.833 |

The expert weights were kept: the best weighting gains almost nothing, and the random forest ranks worse and cannot explain its scores part by part.

With 100 users at once, one bottleneck was found and fixed:

| | Before | After |
|---|---:|---:|
| 95% of requests answered within | 1,056 ms | **562 ms** |
| Requests per second | 136 | **227** |

**These figures come from synthetic data:** 300 profiles, 40 offers, and relevance simulated by a rule close to the score. They show that the chain works, not how it would do with real job seekers.

## A delivery that can say no

```mermaid
flowchart LR
  A[Push] --> B[Ruff, Black]
  A --> C[115 tests<br>85% coverage at least]
  B --> D[SonarQube]
  C --> D
  D --> E{Model better than<br>the baseline?}
  E -- yes --> F{Fast enough<br>with JMeter?}
  F -- yes --> G[Azure, then<br>smoke tests]
  E -- no --> X[Stopped]
  F -- no --> X
```

The pipeline is in [`ci-cd.yml`](.github/workflows/ci-cd.yml). The package tested by JMeter is the one sent to Azure. The history of the repository keeps eight experiments that break a rule on purpose, such as an unused import, a wrong assertion or a limit set too strictly.

Once running, the service exposes its response times and the drift of its scores to Prometheus and Grafana.

## Start

Python 3.11 or later:

```bash
python -m venv .venv && source .venv/bin/activate
make install
make run        # http://localhost:8000/ui
make seed       # in another terminal: loads the synthetic data
```

Enter the key `dev-counselor` in the page. This key only works in development. The API is documented on http://localhost:8000/docs:

```bash
curl -H "X-API-Key: dev-reader" "localhost:8000/offers/O001/matches?k=3"
```

![Best profiles for an offer, with the skills found and missing](docs/images/classement.png)

## Built with

FastAPI, SQLite, MLflow, JMeter, SonarQube, GitHub Actions, Azure, Prometheus, Grafana and Docker.

| Folder | Content |
|---|---|
| `src/ematching/` | Score, matching, API, security and monitoring |
| `scripts/` | Data, MLflow comparison and release package |
| `performance/`, `loadtest/` | JMeter plans and measured results |
| `monitoring/` | Prometheus, Grafana dashboard and alerts |
| `tests/` | 115 tests, 99% of the code covered |
| `docs/` | Project report, in French |

## Limits

- Real judgments from counsellors are needed to know its true quality.
- The skills dictionary is small, and is not the European ESCO reference.
- SQLite suits a prototype. A real service would need PostgreSQL.
- Load was measured on a shared machine with 2 cores, not on Azure.

## Tests

```bash
make ci     # style, tests, coverage and model comparison
```

## Context

Group project for the course "Deployment of intelligent systems", EMSI Marrakech, 2026/2027.
