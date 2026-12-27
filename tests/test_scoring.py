import pytest

from ematching.scoring import (
    DEFAULT_WEIGHTS,
    OfferFeatures,
    OfferRequirement,
    SeekerFeatures,
    Weights,
    compute_score,
    location_fit,
    ratio,
)


def seeker(**kwargs) -> SeekerFeatures:
    base = {
        "skills": {"Python": 4},
        "experience_years": 3,
        "education_level": 3,
        "region": "Rabat",
        "mobile": False,
    }
    return SeekerFeatures(**{**base, **kwargs})


def offer(requirements=None, **kwargs) -> OfferFeatures:
    reqs = requirements or [OfferRequirement("Python", 3, 5, True)]
    base = {
        "requirements": reqs,
        "min_experience_years": 2,
        "min_education_level": 3,
        "region": "Rabat",
        "remote_ok": False,
    }
    return OfferFeatures(**{**base, **kwargs})


def test_default_weights_sum_to_one():
    assert sum(DEFAULT_WEIGHTS.as_dict().values()) == pytest.approx(1.0)


@pytest.mark.parametrize("bad", [{"coverage": 0.5}, {"coverage": 1.2, "level": -0.2}])
def test_invalid_weights_rejected(bad):
    with pytest.raises(ValueError, match="poids"):
        Weights(
            **{
                **{
                    "coverage": 0,
                    "level": 0,
                    "experience": 0,
                    "education": 0,
                    "location": 0,
                },
                **bad,
            }
        )


def test_from_dict_rejects_unknown_component():
    with pytest.raises(ValueError, match="inconnues"):
        Weights.from_dict({"coverage": 1.0, "bonus": 0.1})


def test_from_dict_missing_components_default_to_zero():
    assert Weights.from_dict({"coverage": 1.0}).level == 0.0


@pytest.mark.parametrize(
    ("value", "target", "expected"),
    [(2, 4, 0.5), (5, 4, 1.0), (1, 0, 1.0), (0, 3, 0.0)],
)
def test_ratio(value, target, expected):
    assert ratio(value, target) == expected


def test_perfect_match_scores_one():
    detail = compute_score(seeker(), offer())
    assert detail.score == pytest.approx(1.0)
    assert detail.matched == ["Python"]
    assert not detail.missing


def test_missing_required_skill_halves_the_score():
    detail = compute_score(seeker(skills={}), offer())
    assert detail.missing_required == ["Python"]
    assert detail.required_ratio == 0
    assert detail.score < 0.5


def test_below_level_gets_partial_credit():
    detail = compute_score(seeker(skills={"Python": 1}), offer())
    assert detail.below_level == [("Python", 1, 3)]
    assert 0 < detail.components["level"] < 1
    assert detail.components["coverage"] == 1


def test_experience_and_education_ratios():
    detail = compute_score(seeker(experience_years=1, education_level=0), offer())
    assert detail.components["experience"] == 0.5
    assert detail.components["education"] == 0.0


def test_non_required_missing_skill_keeps_prudence_at_one():
    reqs = [
        OfferRequirement("Python", 3, 3, False),
        OfferRequirement("Go", 1, 2, False),
    ]
    detail = compute_score(seeker(), offer(reqs))
    assert detail.required_ratio == 1.0
    assert detail.missing == ["Go"]


def test_empty_requirements_do_not_crash():
    detail = compute_score(seeker(), OfferFeatures([], 0, 0, "Rabat", False))
    assert detail.components["coverage"] == 0.0


@pytest.mark.parametrize(
    ("region", "mobile", "remote", "expected"),
    [
        ("rabat ", False, False, 1.0),
        ("Fès", True, False, 1.0),
        ("Fès", False, True, 1.0),
        ("Fès", False, False, 0.0),
    ],
)
def test_location_fit(region, mobile, remote, expected):
    assert (
        location_fit(seeker(region=region, mobile=mobile), offer(remote_ok=remote))
        == expected
    )
