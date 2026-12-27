from ematching.taxonomy import Taxonomy, fold


def test_fold_removes_accents_and_case():
    assert fold("  Gestion DE Paie ") == "gestion de paie"
    assert fold("Comptabilité") == "comptabilite"


def test_normalize_synonyms_and_accents():
    taxonomy = Taxonomy()
    assert taxonomy.normalize("python") == "Python"
    assert taxonomy.normalize("comptabilite") == "Comptabilité"
    assert taxonomy.normalize("ml") == "Machine Learning"


def test_unknown_skill_returns_none():
    taxonomy = Taxonomy()
    assert taxonomy.normalize("cuisine moléculaire") is None
    assert "cuisine moléculaire" not in taxonomy


def test_suggest_close_labels_without_duplicates():
    suggestions = Taxonomy().suggest("Pyhton")
    assert suggestions[0] == "Python"
    assert len(suggestions) == len(set(suggestions))


def test_metadata():
    taxonomy = Taxonomy()
    assert taxonomy.version == "2026.11.1"
    assert len(taxonomy) == len(taxonomy.skills) > 80
    assert taxonomy.category("Python") == "langage"
    assert taxonomy.category("inconnu") is None
