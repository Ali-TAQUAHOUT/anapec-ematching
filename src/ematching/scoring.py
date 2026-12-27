"""Calcul du score de rapprochement : fonctions pures, sans base ni réseau.

Score = somme pondérée de cinq composantes (0 à 1), multipliée par un facteur de
prudence qui pénalise l'absence de compétences obligatoires.
"""

from __future__ import annotations

from dataclasses import dataclass, field

COMPONENTS = ("coverage", "level", "experience", "education", "location")
REQUIRED_FLOOR = 0.5  # un profil sans aucune compétence obligatoire garde 50 %


@dataclass(frozen=True)
class Weights:
    """Poids des composantes du score. La somme doit valoir 1."""

    coverage: float = 0.35
    level: float = 0.25
    experience: float = 0.15
    education: float = 0.10
    location: float = 0.15

    def __post_init__(self) -> None:
        values = self.as_dict().values()
        if any(v < 0 for v in values) or abs(sum(values) - 1.0) > 1e-6:
            raise ValueError("Les poids doivent être positifs et sommer à 1")

    def as_dict(self) -> dict[str, float]:
        """Poids sous forme de dictionnaire."""
        return {name: getattr(self, name) for name in COMPONENTS}

    @classmethod
    def from_dict(cls, data: dict[str, float]) -> Weights:
        """Construit des poids depuis un dictionnaire (clés inconnues refusées)."""
        unknown = set(data) - set(COMPONENTS)
        if unknown:
            raise ValueError(f"Composantes inconnues : {sorted(unknown)}")
        return cls(**{name: float(data.get(name, 0.0)) for name in COMPONENTS})


DEFAULT_WEIGHTS = Weights()


@dataclass(frozen=True)
class SeekerFeatures:
    """Caractéristiques normalisées d'un chercheur d'emploi."""

    skills: dict[str, int]
    experience_years: float
    education_level: int
    region: str
    mobile: bool


@dataclass(frozen=True)
class OfferRequirement:
    """Exigence normalisée d'une offre."""

    skill: str
    min_level: int
    weight: int
    required: bool


@dataclass(frozen=True)
class OfferFeatures:
    """Caractéristiques normalisées d'une offre."""

    requirements: list[OfferRequirement]
    min_experience_years: float
    min_education_level: int
    region: str
    remote_ok: bool


@dataclass
class ScoreDetail:
    """Score et éléments d'explication."""

    score: float
    components: dict[str, float]
    required_ratio: float
    matched: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)
    below_level: list[tuple[str, int, int]] = field(default_factory=list)


def ratio(value: float, target: float) -> float:
    """Part de l'objectif atteinte, plafonnée à 1 (1 si aucun objectif)."""
    return 1.0 if target <= 0 else min(1.0, value / target)


def location_fit(seeker: SeekerFeatures, offer: OfferFeatures) -> float:
    """1 si même région, télétravail accepté ou chercheur mobile ; sinon 0."""
    same = seeker.region.strip().lower() == offer.region.strip().lower()
    return 1.0 if same or offer.remote_ok or seeker.mobile else 0.0


def _skill_components(
    seeker: SeekerFeatures, offer: OfferFeatures
) -> tuple[float, float, float, ScoreDetail]:
    """Couverture, adéquation de niveau et part des obligatoires satisfaites."""
    detail = ScoreDetail(score=0.0, components={}, required_ratio=1.0)
    total = found = credit = req_total = req_found = 0.0
    for req in offer.requirements:
        have = seeker.skills.get(req.skill)
        total += req.weight
        req_total += req.weight if req.required else 0
        if have is None:
            detail.missing.append(req.skill)
            if req.required:
                detail.missing_required.append(req.skill)
            continue
        found += req.weight
        req_found += req.weight if req.required else 0
        credit += req.weight * ratio(have, req.min_level)
        detail.matched.append(req.skill)
        if have < req.min_level:
            detail.below_level.append((req.skill, have, req.min_level))
    coverage = found / total if total else 0.0
    level = credit / total if total else 0.0
    required_ratio = req_found / req_total if req_total else 1.0
    return coverage, level, required_ratio, detail


def compute_score(
    seeker: SeekerFeatures, offer: OfferFeatures, weights: Weights = DEFAULT_WEIGHTS
) -> ScoreDetail:
    """Calcule le score détaillé d'un chercheur d'emploi pour une offre."""
    coverage, level, required_ratio, detail = _skill_components(seeker, offer)
    components = {
        "coverage": coverage,
        "level": level,
        "experience": ratio(seeker.experience_years, offer.min_experience_years),
        "education": ratio(seeker.education_level, offer.min_education_level),
        "location": location_fit(seeker, offer),
    }
    base = sum(getattr(weights, name) * value for name, value in components.items())
    prudence = REQUIRED_FLOOR + (1 - REQUIRED_FLOOR) * required_ratio
    detail.components = components
    detail.required_ratio = required_ratio
    detail.score = round(base * prudence, 6)
    return detail
