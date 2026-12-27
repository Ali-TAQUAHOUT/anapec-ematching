import pytest

from ematching.evaluation import dcg, evaluate_ranker, ndcg_at_k, precision_at_k

QRELS = {"O1": {"a": 3, "b": 2, "c": 1}}


def test_dcg_discounts_lower_ranks():
    assert dcg([3, 0]) > dcg([0, 3])


def test_ideal_ranking_has_ndcg_one():
    assert ndcg_at_k(["a", "b", "c"], QRELS["O1"], 3) == pytest.approx(1.0)


def test_bad_ranking_scores_lower():
    assert ndcg_at_k(["x", "c", "b"], QRELS["O1"], 3) < 0.5


def test_no_relevant_item_gives_zero():
    assert ndcg_at_k(["a"], {}, 5) == 0.0


def test_precision_uses_threshold():
    assert precision_at_k(["a", "b", "c", "x"], QRELS["O1"], 4) == 0.5
    assert precision_at_k([], QRELS["O1"], 4) == 0.0


def test_evaluate_ranker_averages_offers():
    result = evaluate_ranker(lambda _: ["a", "b", "c"], ["O1", "O2"], QRELS, k=3)
    assert result.per_offer["O1"] == pytest.approx(1.0)
    assert result.per_offer["O2"] == 0.0
    assert result.ndcg == pytest.approx(0.5)
