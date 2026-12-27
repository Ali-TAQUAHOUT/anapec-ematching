"""Contexte partagé par les routes : stockage, taxonomie, matcher, cache de lecture."""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import Settings
from .errors import ApiError
from .matching import Matcher
from .monitoring import MetricsRegistry
from .schemas import JobOffer, JobSeekerProfile
from .store import Store
from .taxonomy import Taxonomy

_ALL = 100_000


@dataclass
class AppContext:
    """Objets partagés ; le cache évite de relire les profils à chaque requête."""

    settings: Settings
    store: Store
    taxonomy: Taxonomy
    matcher: Matcher
    metrics: MetricsRegistry
    _seekers: list[JobSeekerProfile] | None = field(default=None, repr=False)
    _offers: list[JobOffer] | None = field(default=None, repr=False)

    def invalidate(self) -> None:
        """À appeler après toute écriture."""
        self._seekers = None
        self._offers = None

    def all_seekers(self) -> list[JobSeekerProfile]:
        """Tous les profils (validés, mis en cache)."""
        if self._seekers is None:
            rows = self.store.page("seekers", _ALL, 0)
            self._seekers = [JobSeekerProfile.model_validate(r) for r in rows]
        return self._seekers

    def all_offers(self) -> list[JobOffer]:
        """Toutes les offres (validées, mises en cache)."""
        if self._offers is None:
            rows = self.store.page("offers", _ALL, 0)
            self._offers = [JobOffer.model_validate(r) for r in rows]
        return self._offers

    def prepare_skills(self, labels: list[str]) -> dict[str, str]:
        """Associe chaque libellé à sa compétence canonique ou lève UNKNOWN_SKILL."""
        mapping: dict[str, str] = {}
        for label in labels:
            canonical = self.taxonomy.normalize(label)
            if canonical is None:
                raise ApiError(
                    "UNKNOWN_SKILL",
                    f"Compétence inconnue : {label}",
                    422,
                    {"suggestions": self.taxonomy.suggest(label)},
                )
            mapping[label] = canonical
        return mapping

    def clean_seeker(self, profile: JobSeekerProfile) -> JobSeekerProfile:
        """Remplace les libellés par les compétences canoniques (niveau max)."""
        mapping = self.prepare_skills([s.name for s in profile.skills])
        levels: dict[str, int] = {}
        for item in profile.skills:
            name = mapping[item.name]
            levels[name] = max(item.level, levels.get(name, 0))
        skills = [{"name": n, "level": lv} for n, lv in levels.items()]
        return JobSeekerProfile.model_validate(
            {**profile.model_dump(), "skills": skills}
        )

    def clean_offer(self, offer: JobOffer) -> JobOffer:
        """Remplace les libellés des exigences par les compétences canoniques."""
        mapping = self.prepare_skills([r.skill for r in offer.requirements])
        reqs = [
            {**r.model_dump(), "skill": mapping[r.skill]} for r in offer.requirements
        ]
        return JobOffer.model_validate({**offer.model_dump(), "requirements": reqs})
