"""Rapprochement offres / chercheurs d'emploi : normalisation, score, classement."""

from __future__ import annotations

from collections.abc import Iterable

from .config import MODEL_VERSION
from .explain import explain
from .schemas import (
    JobOffer,
    JobSeekerProfile,
    LevelGap,
    MatchBreakdown,
    MatchResult,
)
from .scoring import (
    DEFAULT_WEIGHTS,
    OfferFeatures,
    OfferRequirement,
    ScoreDetail,
    SeekerFeatures,
    Weights,
    compute_score,
)
from .taxonomy import Taxonomy


class Matcher:
    """Calcule et classe les rapprochements avec une taxonomie et des poids donnés."""

    def __init__(
        self,
        taxonomy: Taxonomy,
        weights: Weights = DEFAULT_WEIGHTS,
        model_version: str = MODEL_VERSION,
    ) -> None:
        self.taxonomy = taxonomy
        self.weights = weights
        self.model_version = model_version

    def seeker_features(self, profile: JobSeekerProfile) -> SeekerFeatures:
        """Normalise les compétences ; en cas de doublon, le plus haut niveau gagne."""
        skills: dict[str, int] = {}
        for item in profile.skills:
            canonical = self.taxonomy.normalize(item.name)
            if canonical is not None:
                skills[canonical] = max(item.level, skills.get(canonical, 0))
        return SeekerFeatures(
            skills=skills,
            experience_years=profile.experience_years,
            education_level=profile.education_level,
            region=profile.region,
            mobile=profile.mobile,
        )

    def offer_features(self, offer: JobOffer) -> OfferFeatures:
        """Normalise les exigences d'une offre (les libellés inconnus sont ignorés)."""
        requirements = []
        for req in offer.requirements:
            canonical = self.taxonomy.normalize(req.skill)
            if canonical is not None:
                requirements.append(
                    OfferRequirement(canonical, req.min_level, req.weight, req.required)
                )
        return OfferFeatures(
            requirements=requirements,
            min_experience_years=offer.min_experience_years,
            min_education_level=offer.min_education_level,
            region=offer.region,
            remote_ok=offer.remote_ok,
        )

    def detail(self, profile: JobSeekerProfile, offer: JobOffer) -> ScoreDetail:
        """Score détaillé (sans texte d'explication)."""
        return compute_score(
            self.seeker_features(profile), self.offer_features(offer), self.weights
        )

    def score(self, profile: JobSeekerProfile, offer: JobOffer) -> MatchResult:
        """Résultat complet et explicable pour un couple profil / offre."""
        return self._result(profile, offer, self.detail(profile, offer))

    def _result(
        self, profile: JobSeekerProfile, offer: JobOffer, detail: ScoreDetail
    ) -> MatchResult:
        """Habille un score détaillé : composantes, écarts et explication."""
        components = detail.components
        return MatchResult(
            seeker_id=profile.id,
            offer_id=offer.id,
            score=detail.score,
            breakdown=MatchBreakdown(
                required_ratio=detail.required_ratio, **components
            ),
            matched=detail.matched,
            missing=detail.missing,
            missing_required=detail.missing_required,
            below_level=[
                LevelGap(skill=s, have=h, need=n) for s, h, n in detail.below_level
            ],
            explanation=explain(
                detail, offer.min_experience_years, profile.experience_years
            ),
            model_version=self.model_version,
        )

    def rank_seekers(
        self, offer: JobOffer, seekers: Iterable[JobSeekerProfile], k: int = 10
    ) -> list[MatchResult]:
        """Les k meilleurs profils pour une offre (égalités départagées par l'id)."""
        features = self.offer_features(offer)
        scored = [
            (compute_score(self.seeker_features(s), features, self.weights), s)
            for s in seekers
        ]
        scored.sort(key=lambda item: (-item[0].score, item[1].id))
        return [self._result(s, offer, detail) for detail, s in scored[:k]]

    def rank_offers(
        self, seeker: JobSeekerProfile, offers: Iterable[JobOffer], k: int = 10
    ) -> list[MatchResult]:
        """Les k meilleures offres pour un profil (égalités départagées par l'id)."""
        features = self.seeker_features(seeker)
        scored = [
            (compute_score(features, self.offer_features(o), self.weights), o)
            for o in offers
        ]
        scored.sort(key=lambda item: (-item[0].score, item[1].id))
        return [self._result(seeker, o, detail) for detail, o in scored[:k]]
