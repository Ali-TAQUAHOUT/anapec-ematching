import pytest
from pydantic import ValidationError

from conftest import make_offer, make_seeker
from ematching.matching import Matcher
from ematching.schemas import JobOffer, JobSeekerProfile
from ematching.taxonomy import Taxonomy


@pytest.fixture
def matcher() -> Matcher:
    return Matcher(Taxonomy())


def test_synonyms_and_duplicates_use_highest_level(matcher):
    profile = JobSeekerProfile(
        **make_seeker(
            skills=[{"name": "python", "level": 2}, {"name": "Python3", "level": 5}]
        )
    )
    assert matcher.seeker_features(profile).skills == {"Python": 5}


def test_unknown_skills_are_ignored_by_features(matcher):
    profile = JobSeekerProfile(**make_seeker(skills=[{"name": "xyz inconnu"}]))
    assert matcher.seeker_features(profile).skills == {}
    offer = JobOffer(**make_offer(requirements=[{"skill": "xyz inconnu"}]))
    assert matcher.offer_features(offer).requirements == []


def test_result_is_explainable(matcher):
    result = matcher.score(JobSeekerProfile(**make_seeker()), JobOffer(**make_offer()))
    assert result.matched == ["Python", "Docker"]
    assert result.missing == ["Kubernetes"]
    assert "Kubernetes" in result.explanation
    assert "décisionnaire" in result.explanation
    assert result.model_version == "scorer-v1"


def test_explanation_mentions_gaps(matcher):
    weak = JobSeekerProfile(
        **make_seeker(skills=[{"name": "Python", "level": 1}], experience_years=0)
    )
    text = matcher.score(weak, JobOffer(**make_offer())).explanation
    assert "niveau 1 déclaré, niveau 3 demandé" in text
    assert "Expérience" in text


def test_missing_required_is_explained(matcher):
    other = JobSeekerProfile(**make_seeker(skills=[{"name": "Docker"}]))
    result = matcher.score(other, JobOffer(**make_offer()))
    assert result.missing_required == ["Python"]
    assert "obligatoires" in result.explanation


def test_ranking_orders_by_score_then_id(matcher):
    offer = JobOffer(**make_offer())
    seekers = [JobSeekerProfile(**make_seeker(i)) for i in ("S9", "S2")]
    seekers.append(JobSeekerProfile(**make_seeker("S5", skills=[{"name": "Docker"}])))
    ranked = matcher.rank_seekers(offer, seekers, k=3)
    assert [r.seeker_id for r in ranked] == ["S2", "S9", "S5"]
    assert len(matcher.rank_seekers(offer, seekers, k=1)) == 1


def test_rank_offers_for_seeker(matcher):
    seeker = JobSeekerProfile(**make_seeker())
    offers = [
        JobOffer(**make_offer("O2", requirements=[{"skill": "Comptabilité"}])),
        JobOffer(**make_offer("O1")),
    ]
    assert [r.offer_id for r in matcher.rank_offers(seeker, offers)] == ["O1", "O2"]


@pytest.mark.parametrize("field", ["age", "genre", "nationalite", "photo"])
def test_sensitive_attributes_cannot_enter_the_model(field):
    with pytest.raises(ValidationError):
        JobSeekerProfile(**make_seeker(), **{field: "x"})
