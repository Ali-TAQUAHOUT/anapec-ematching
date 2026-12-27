"""Entraînement, suivi MLflow et porte de validation du modèle.

Six configurations sont comparées, chacune dans un « run » MLflow : référence
(Jaccard), couverture seule, poids par défaut, meilleurs poids par grille,
régression logistique et forêt aléatoire. Le modèle retenu est le meilleur nDCG@k
de validation parmi ceux qui restent explicables. Il est exporté vers
models/scoring_weights.json, que l'API charge.

Le code de sortie vaut 1 si la porte de validation échoue (utilisé par la CI).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import mlflow
import numpy as np

from ematching.config import MODEL_VERSION
from ematching.evaluation import EvalResult, evaluate_ranker
from ematching.matching import Matcher
from ematching.schemas import JobOffer, JobSeekerProfile
from ematching.scoring import DEFAULT_WEIGHTS, Weights
from ematching.taxonomy import Taxonomy
from ematching.tuning import (
    PairData,
    build_pairs,
    evaluate_weights,
    grid_search,
    jaccard_ranker,
    score_matrix,
)
from learned_models import (
    best_threshold,
    classification_metrics,
    features,
    judged,
    logistic_weights,
    rank_by_probability,
    train_forest,
    train_logistic,
)

SPLITS = ("train", "val", "test")


def load_dataset(directory: Path) -> dict:
    """Lit le jeu de données JSON produit par gen_dataset.py."""

    def read(name: str):
        return json.loads((directory / f"{name}.json").read_text("utf-8"))

    meta = json.loads((directory / "meta.json").read_text("utf-8"))
    return {
        "seekers": [JobSeekerProfile.model_validate(s) for s in read("seekers")],
        "offers": [JobOffer.model_validate(o) for o in read("offers")],
        "qrels": read("qrels"),
        "splits": read("splits"),
        "sha256": meta["sha256"],
    }


def per_offer_csv(results: dict[str, EvalResult]) -> str:
    """Tableau CSV nDCG par offre et par ensemble."""
    lines = ["split,offer_id,ndcg"]
    for split, result in results.items():
        lines += [f"{split},{o},{v:.4f}" for o, v in sorted(result.per_offer.items())]
    return "\n".join(lines) + "\n"


def log_run(
    name: str,
    method: str,
    weights: dict[str, float] | None,
    results: dict[str, EvalResult],
    common: dict[str, str | int | float],
    quality: dict[str, dict[str, float]] | None = None,
) -> str:
    """Enregistre un run MLflow et retourne son identifiant."""
    with mlflow.start_run(run_name=name) as run:
        mlflow.set_tags({"method": method, "model_version": MODEL_VERSION})
        mlflow.log_params({**common, "method": method})
        if weights:
            mlflow.log_params({f"w_{k}": round(v, 4) for k, v in weights.items()})
            mlflow.log_dict(weights, "weights.json")
        for split, result in results.items():
            mlflow.log_metric(f"ndcg_{split}", result.ndcg)
            mlflow.log_metric(f"precision_{split}", result.precision)
        for split, values in (quality or {}).items():
            mlflow.log_metrics({f"{k}_{split}": v for k, v in values.items()})
        mlflow.log_text(per_offer_csv(results), "per_offer_ndcg.csv")
        return run.info.run_id


def weights_results(
    pairs: PairData, weights: dict[str, float], data: dict, k: int
) -> dict[str, EvalResult]:
    """Évalue un jeu de poids sur les trois ensembles d'offres."""
    return {
        s: evaluate_weights(pairs, weights, data["splits"][s], data["qrels"], k)
        for s in SPLITS
    }


def threshold_quality(
    pairs: PairData, weights: dict[str, float], data: dict
) -> tuple[float, dict[str, dict[str, float]]]:
    """Seuil de classe réglé sur l'entraînement, puis accuracy et F1 par ensemble."""
    scores = score_matrix(pairs, weights)
    sets = {s: judged(pairs, scores, data["splits"][s], data["qrels"]) for s in SPLITS}
    threshold = best_threshold(*sets["train"])
    return threshold, {
        s: classification_metrics(x >= threshold, y) for s, (x, y) in sets.items()
    }


@dataclass
class Candidate:
    """Configuration déployable : des poids, un seuil et ses mesures."""

    source: str
    weights: dict[str, float]
    threshold: float
    results: dict[str, EvalResult]
    quality: dict[str, dict[str, float]]
    run_id: str


def track_candidate(
    name: str,
    source: str,
    weights: dict[str, float],
    pairs: PairData,
    data: dict,
    params: dict,
) -> Candidate:
    """Évalue des poids, les journalise et retourne le candidat."""
    results = weights_results(pairs, weights, data, params["k"])
    threshold, quality = threshold_quality(pairs, weights, data)
    run_id = log_run(
        name, source, weights, results, {**params, "threshold": threshold}, quality
    )
    return Candidate(source, weights, threshold, results, quality, run_id)


def choose(candidates: list[Candidate], min_gain: float) -> Candidate:
    """Meilleur nDCG de validation ; le premier candidat gagne si le gain est faible."""
    default = candidates[0]
    best = max(candidates, key=lambda c: c.results["val"].ndcg)
    gain = best.results["val"].ndcg - default.results["val"].ndcg
    return best if gain >= min_gain else default


def track_forest(pairs: PairData, data: dict, trees: int, common: dict) -> None:
    """Forêt aléatoire : journalisée pour comparaison, jamais déployée."""
    x = features(pairs)
    sets = {s: judged(pairs, x, data["splits"][s], data["qrels"]) for s in SPLITS}
    model = train_forest(*sets["train"], trees)
    results = {
        s: rank_by_probability(
            model, pairs, data["splits"][s], data["qrels"], common["k"]
        )
        for s in SPLITS
    }
    quality = {
        s: classification_metrics(model.predict(x_), y) for s, (x_, y) in sets.items()
    }
    params = {**common, "n_estimators": trees, "deployable": "non"}
    log_run("foret-aleatoire", "random-forest", None, results, params, quality)


def reference_scores(pairs: PairData, weights: dict[str, float], top: int = 10):
    """Scores des `top` meilleurs profils de chaque offre (référence pour la dérive)."""
    matrix = score_matrix(pairs, weights)
    return [round(float(v), 6) for row in matrix for v in np.sort(row)[::-1][:top]]


def export_weights(path: Path, payload: dict) -> None:
    """Écrit les poids retenus et leurs métadonnées de traçabilité."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", "utf-8")


def register_model(weights_file: Path, model_name: str) -> None:
    """Enregistre le modèle pyfunc dans le registre MLflow."""
    import pandas as pd

    example = pd.DataFrame(
        [
            {
                "coverage": 0.8,
                "level": 0.7,
                "experience": 1.0,
                "education": 1.0,
                "location": 1.0,
                "required_ratio": 1.0,
            }
        ]
    )
    with mlflow.start_run(run_name="register-scorer"):
        mlflow.pyfunc.log_model(
            name="scorer",
            python_model=str(Path(__file__).with_name("scorer_model.py")),
            artifacts={"weights": str(weights_file)},
            input_example=example,
            registered_model_name=model_name,
        )


def parse_args() -> argparse.Namespace:
    """Arguments de la ligne de commande."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/dataset"))
    parser.add_argument("--tracking-uri", default="sqlite:///mlflow.db")
    parser.add_argument("--experiment", default="ematching-scorer")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--grid-step", type=float, default=0.1)
    parser.add_argument("--out-dir", type=Path, default=Path("models"))
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--model-name", default="ematching-scorer")
    parser.add_argument(
        "--min-gain",
        type=float,
        default=0.02,
        help="gain de nDCG en validation exigé pour quitter les poids par défaut",
    )
    parser.add_argument("--min-ndcg", type=float, default=0.0)
    parser.add_argument("--min-f1", type=float, default=0.0)
    parser.add_argument(
        "--logistic-c",
        type=float,
        default=1.0,
        help="hyperparamètre C de la régression logistique",
    )
    parser.add_argument("--trees", type=int, default=200)
    parser.add_argument("--must-beat-baseline", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    mlflow.set_tracking_uri(args.tracking_uri)
    mlflow.set_experiment(args.experiment)
    data = load_dataset(args.data)
    matcher = Matcher(Taxonomy())
    offers_by_id = {o.id: o for o in data["offers"]}
    pairs = build_pairs(matcher, data["offers"], data["seekers"])
    common = {
        "k": args.k,
        "taxonomy_version": matcher.taxonomy.version,
        "dataset_sha256": data["sha256"][:16],
        "code_version": os.environ.get("GITHUB_SHA", "local")[:8],
    }

    baseline_fn = jaccard_ranker(matcher, offers_by_id, data["seekers"], args.k)
    baseline = {
        s: evaluate_ranker(baseline_fn, data["splits"][s], data["qrels"], args.k)
        for s in SPLITS
    }
    log_run("baseline-jaccard", "jaccard", None, baseline, common)
    coverage_w = {"coverage": 1.0}
    log_run(
        "coverage-seule",
        "coverage",
        coverage_w,
        weights_results(pairs, coverage_w, data, args.k),
        common,
    )

    default = track_candidate(
        "poids-par-defaut", "défaut", DEFAULT_WEIGHTS.as_dict(), pairs, data, common
    )
    ranked = grid_search(
        pairs, data["splits"]["train"], data["qrels"], args.grid_step, args.k
    )
    grid = track_candidate(
        "meilleurs-poids-grille",
        "grille",
        ranked[0][0].as_dict(),
        pairs,
        data,
        {**common, "grid_step": args.grid_step, "grid_size": len(ranked)},
    )
    x, y = judged(pairs, features(pairs), data["splits"]["train"], data["qrels"])
    logistic = track_candidate(
        "regression-logistique",
        "régression logistique",
        logistic_weights(train_logistic(x, y, args.logistic_c)),
        pairs,
        data,
        {**common, "logistic_c": args.logistic_c},
    )
    track_forest(pairs, data, args.trees, common)

    chosen = choose([default, grid, logistic], args.min_gain)
    test, f1_test = chosen.results["test"].ndcg, chosen.quality["test"]["f1_macro"]
    out = args.out_dir
    export_weights(
        out / "scoring_weights.json",
        {
            "weights": Weights.from_dict(chosen.weights).as_dict(),
            "threshold": chosen.threshold,
            "model_version": MODEL_VERSION,
            "source": chosen.source,
            "mlflow_run_id": chosen.run_id,
            "ndcg_val": round(chosen.results["val"].ndcg, 4),
            "ndcg_test": round(test, 4),
            "f1_macro_test": round(f1_test, 4),
            "taxonomy_version": matcher.taxonomy.version,
            "dataset_sha256": data["sha256"],
        },
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "reference_scores.json").write_text(
        json.dumps({"scores": reference_scores(pairs, chosen.weights)}) + "\n", "utf-8"
    )
    if args.register:
        register_model(out / "scoring_weights.json", args.model_name)

    base_test = baseline["test"].ndcg
    print(f"Modèle retenu : {chosen.source} (run {chosen.run_id})")
    print(
        f"nDCG@{args.k} test : retenu {test:.3f} | défaut "
        f"{default.results['test'].ndcg:.3f} | référence Jaccard {base_test:.3f}"
    )
    print(f"F1 macro test : {f1_test:.3f} (seuil de classe {chosen.threshold:.2f})")
    failures = []
    if test < args.min_ndcg:
        failures.append(f"nDCG test {test:.3f} < seuil {args.min_ndcg}")
    if f1_test < args.min_f1:
        failures.append(f"F1 macro test {f1_test:.3f} < seuil {args.min_f1}")
    if args.must_beat_baseline and test <= base_test:
        failures.append("le modèle ne bat pas la référence Jaccard")
    for message in failures:
        print(f"PORTE DE VALIDATION ÉCHOUÉE : {message}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
