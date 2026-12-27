import pytest

from conftest import make_offer, make_seeker
from ematching.matching import Matcher
from ematching.schemas import JobOffer, JobSeekerProfile
from ematching.scoring import COMPONENTS, DEFAULT_WEIGHTS
from ematching.taxonomy import Taxonomy
from ematching.tuning import (
    build_pairs,
    evaluate_weights,
    grid_search,
    jaccard_ranker,
    score_matrix,
    simplex_grid,
)


@pytest.fixture
def world():
    matcher = Matcher(Taxonomy())
    offers = [
        JobOffer(**make_offer("O1")),
        JobOffer(**make_offer("O2", requirements=[{"skill": "Comptabilité"}])),
    ]
    seekers = [
        JobSeekerProfile(**make_seeker("S1")),
        JobSeekerProfile(
            **make_seeker("S2", skills=[{"name": "Comptabilité", "level": 4}])
        ),
        JobSeekerProfile(**make_seeker("S3", skills=[{"name": "Docker"}])),
    ]
    qrels = {"O1": {"S1": 3, "S3": 1}, "O2": {"S2": 3}}
    return matcher, offers, seekers, qrels


def test_simplex_grid_covers_all_combinations():
    grid = simplex_grid(0.25)
    assert len(grid) == 70
    assert all(abs(sum(v) - 1) < 1e-9 and len(v) == len(COMPONENTS) for v in grid)


def test_pairs_match_the_matcher(world):
    matcher, offers, seekers, _ = world
    pairs = build_pairs(matcher, offers, seekers)
    scores = score_matrix(pairs, DEFAULT_WEIGHTS.as_dict())
    expected = matcher.score(seekers[0], offers[0]).score
    assert scores[0][0] == pytest.approx(expected, abs=1e-5)


def test_evaluate_weights_and_grid_search(world):
    matcher, offers, seekers, qrels = world
    pairs = build_pairs(matcher, offers, seekers)
    result = evaluate_weights(pairs, DEFAULT_WEIGHTS.as_dict(), ["O1", "O2"], qrels, 3)
    assert result.ndcg > 0.9
    ranked = grid_search(pairs, ["O1", "O2"], qrels, step=0.5, k=3)
    assert ranked[0][1] >= ranked[-1][1]
    assert sum(ranked[0][0].as_dict().values()) == pytest.approx(1.0)


def test_jaccard_baseline_ranks_by_overlap(world):
    matcher, offers, seekers, _ = world
    rank = jaccard_ranker(matcher, {o.id: o for o in offers}, seekers, k=2)
    assert rank("O2")[0] == "S2"
    assert len(rank("O1")) == 2
