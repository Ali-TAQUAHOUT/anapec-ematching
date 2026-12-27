"""Tests du jeu de données synthétique et de la chaîne MLflow (porte de validation)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = ROOT / "src" / "ematching" / "data" / "taxonomy.tsv"


def load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def gen():
    return load_script("gen_dataset")


def test_dataset_is_deterministic(gen):
    first = gen.build(7, 30, 6, TAXONOMY)
    second = gen.build(7, 30, 6, TAXONOMY)
    assert first == second
    assert first != gen.build(8, 30, 6, TAXONOMY)


def test_dataset_is_consistent(gen):
    data = gen.build(42, 60, 12, TAXONOMY)
    ids = {s["id"] for s in data["seekers"]}
    assert len(ids) == 60
    splits = data["splits"]
    assert sorted(sum(splits.values(), [])) == sorted(o["id"] for o in data["offers"])
    for judged in data["qrels"].values():
        assert set(judged) <= ids
        assert set(judged.values()) <= {1, 2, 3}
    assert all("age" not in s and "genre" not in s for s in data["seekers"])


def test_dataset_files_and_loadtest_lists(gen, tmp_path):
    data = gen.build(42, 20, 6, TAXONOMY)
    gen.write(data, tmp_path / "d", 42)
    gen.write_loadtest_ids(data, tmp_path / "lt")
    meta = json.loads((tmp_path / "d" / "meta.json").read_text())
    assert meta["synthetic"] is True
    assert len(meta["sha256"]) == 64
    assert (tmp_path / "lt" / "offer_ids.csv").read_text().startswith("offer_id\nO001")


@pytest.fixture(scope="module")
def small_dataset(gen, tmp_path_factory):
    directory = tmp_path_factory.mktemp("dataset")
    gen.write(gen.build(42, 90, 18, TAXONOMY), directory, 42)
    return directory


def run_tracking(tmp_path, dataset, *extra):
    pytest.importorskip("mlflow")
    track = load_script("track_experiments")
    argv = [
        "track",
        "--data",
        str(dataset),
        "--out-dir",
        str(tmp_path / "models"),
        "--tracking-uri",
        f"sqlite:///{tmp_path / 'mlflow.db'}",
        "--grid-step",
        "0.25",
        *extra,
    ]
    sys.argv = argv
    return track.main()


def test_tracking_exports_weights_and_reference(tmp_path, small_dataset):
    assert run_tracking(tmp_path, small_dataset) == 0
    exported = json.loads((tmp_path / "models" / "scoring_weights.json").read_text())
    assert sum(exported["weights"].values()) == pytest.approx(1.0)
    assert exported["mlflow_run_id"]
    assert exported["ndcg_test"] > 0
    assert 0.2 <= exported["threshold"] <= 0.95
    reference = json.loads((tmp_path / "models" / "reference_scores.json").read_text())
    assert len(reference["scores"]) == 18 * 10


def test_validation_gate_fails_when_threshold_is_too_high(tmp_path, small_dataset):
    assert run_tracking(tmp_path, small_dataset, "--min-ndcg", "0.999") == 1


def test_f1_gate_blocks_an_impossible_threshold(tmp_path, small_dataset, capsys):
    assert run_tracking(tmp_path, small_dataset, "--min-f1", "0.999") == 1
    assert "F1 macro" in capsys.readouterr().err


def test_choice_keeps_the_default_when_the_gain_is_small():
    track = load_script("track_experiments")

    def candidate(name, ndcg):
        result = {"val": track.EvalResult(ndcg, 0.0, {})}
        return track.Candidate(name, {}, 0.5, result, {}, name)

    default, better = candidate("défaut", 0.70), candidate("autre", 0.71)
    assert track.choose([default, better], 0.02).source == "défaut"
    assert track.choose([default, candidate("autre", 0.75)], 0.02).source == "autre"


def test_logistic_weights_need_a_positive_coefficient():
    learned = load_script("learned_models")

    class Fake:
        coef_ = learned.np.array([[-1.0, -1.0, 0.0, -2.0, -1.0]])

    with pytest.raises(ValueError, match="positif"):
        learned.logistic_weights(Fake())
