"""Référentiel de compétences (taxonomie versionnée avec synonymes).

Le référentiel du prototype est un extrait inspiré de la logique d'ESCO : une
compétence canonique, une catégorie et des synonymes. Ce n'est PAS ESCO : le CPS
de l'ANAPEC cite ESCO, et l'alignement réel reste à faire avec le référentiel
officiel.
"""

from __future__ import annotations

import difflib
import unicodedata
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "taxonomy.tsv"


def fold(text: str) -> str:
    """Normalise un texte : minuscules, sans accents, espaces simples."""
    decomposed = unicodedata.normalize("NFKD", text.strip().lower())
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.split())


class Taxonomy:
    """Charge la taxonomie et transforme un libellé libre en compétence canonique."""

    def __init__(self, path: Path = DEFAULT_PATH) -> None:
        self.version = "unknown"
        self._categories: dict[str, str] = {}
        self._index: dict[str, str] = {}
        self._load(path)

    def _load(self, path: Path) -> None:
        for raw in path.read_text(encoding="utf-8").splitlines():
            if raw.startswith("# taxonomy_version:"):
                self.version = raw.split(":", 1)[1].strip()
            elif raw.strip() and not raw.startswith("#"):
                self._add_entry(raw.split("\t"))

    def _add_entry(self, parts: list[str]) -> None:
        canonical, category = parts[0].strip(), parts[1].strip()
        synonyms = parts[2].split(";") if len(parts) > 2 else []
        self._categories[canonical] = category
        for label in [canonical, *synonyms]:
            if label.strip():
                self._index[fold(label)] = canonical

    @property
    def skills(self) -> list[str]:
        """Liste triée des compétences canoniques."""
        return sorted(self._categories)

    def category(self, canonical: str) -> str | None:
        """Catégorie d'une compétence canonique (ou None si inconnue)."""
        return self._categories.get(canonical)

    def normalize(self, label: str) -> str | None:
        """Retourne la compétence canonique d'un libellé, ou None s'il est inconnu."""
        return self._index.get(fold(label))

    def suggest(self, label: str, limit: int = 3) -> list[str]:
        """Propose des compétences proches d'un libellé inconnu."""
        close = difflib.get_close_matches(fold(label), list(self._index), n=limit * 2)
        suggestions: list[str] = []
        for key in close:
            canonical = self._index[key]
            if canonical not in suggestions:
                suggestions.append(canonical)
        return suggestions[:limit]

    def __contains__(self, label: str) -> bool:
        return self.normalize(label) is not None

    def __len__(self) -> int:
        return len(self._categories)
