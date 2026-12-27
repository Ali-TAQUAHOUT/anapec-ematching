"""Modèles de données de l'API (validés par Pydantic).

Minimisation par conception : aucun attribut sensible (âge, sexe, nationalité,
situation familiale, photo) n'existe dans ces modèles, donc aucun ne peut entrer
dans le calcul du score.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
Level = Annotated[int, Field(ge=1, le=5, description="Niveau de maîtrise, 1 à 5")]
EducationLevel = Annotated[int, Field(ge=0, le=5, description="Niveau de formation")]


class SkillLevel(BaseModel):
    """Compétence déclarée par un chercheur d'emploi."""

    name: Annotated[str, Field(min_length=1, max_length=80)]
    level: Level = 3


class Requirement(BaseModel):
    """Compétence demandée par une offre."""

    skill: Annotated[str, Field(min_length=1, max_length=80)]
    min_level: Level = 1
    weight: Annotated[int, Field(ge=1, le=5)] = 3
    required: bool = False


class JobSeekerProfile(BaseModel):
    """Profil structuré d'un chercheur d'emploi (identifiant pseudonyme)."""

    model_config = ConfigDict(extra="forbid")

    id: Identifier
    metier: Annotated[str, Field(min_length=2, max_length=80)]
    skills: Annotated[list[SkillLevel], Field(min_length=1, max_length=60)]
    experience_years: Annotated[float, Field(ge=0, le=60)] = 0
    education_level: EducationLevel = 0
    region: Annotated[str, Field(min_length=2, max_length=60)]
    mobile: bool = False


class JobOffer(BaseModel):
    """Offre d'emploi avec ses exigences pondérées."""

    model_config = ConfigDict(extra="forbid")

    id: Identifier
    title: Annotated[str, Field(min_length=2, max_length=120)]
    metier: Annotated[str, Field(min_length=2, max_length=80)]
    requirements: Annotated[list[Requirement], Field(min_length=1, max_length=40)]
    min_experience_years: Annotated[float, Field(ge=0, le=60)] = 0
    min_education_level: EducationLevel = 0
    region: Annotated[str, Field(min_length=2, max_length=60)]
    remote_ok: bool = False


class MatchBreakdown(BaseModel):
    """Composantes du score, chacune comprise entre 0 et 1."""

    coverage: float
    level: float
    experience: float
    education: float
    location: float
    required_ratio: float


class LevelGap(BaseModel):
    """Compétence présente mais en dessous du niveau demandé."""

    skill: str
    have: int
    need: int


class MatchResult(BaseModel):
    """Résultat explicable du rapprochement d'un profil et d'une offre."""

    seeker_id: str
    offer_id: str
    score: float
    breakdown: MatchBreakdown
    matched: list[str]
    missing: list[str]
    missing_required: list[str]
    below_level: list[LevelGap]
    explanation: str
    model_version: str


class PredictIn(BaseModel):
    """Couple offre / profil à évaluer, sans rien enregistrer en base."""

    model_config = ConfigDict(extra="forbid")

    offer: JobOffer
    seeker: JobSeekerProfile


Decision = Literal["retenu", "ecarte", "a_revoir"]


class DecisionIn(BaseModel):
    """Décision humaine d'un conseiller sur un rapprochement."""

    seeker_id: Identifier
    offer_id: Identifier
    decision: Decision
    reason: Annotated[str, Field(max_length=500)] = ""


class ImportPayload(BaseModel):
    """Import en masse depuis le système d'information (objets bruts)."""

    seekers: list[dict] = Field(default_factory=list, max_length=1000)
    offers: list[dict] = Field(default_factory=list, max_length=1000)
