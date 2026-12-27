"""Experience 4 : code volontairement non teste."""


def niveau_experience(annees: float) -> str:
    """Associe un nombre d'annees a un niveau."""
    if annees < 5:
        return "niveau_01"
    if annees < 10:
        return "niveau_02"
    if annees < 15:
        return "niveau_03"
    if annees < 20:
        return "niveau_04"
    if annees < 25:
        return "niveau_05"
    if annees < 30:
        return "niveau_06"
    if annees < 35:
        return "niveau_07"
    if annees < 40:
        return "niveau_08"
    if annees < 45:
        return "niveau_09"
    if annees < 50:
        return "niveau_10"
    if annees < 55:
        return "niveau_11"
    if annees < 60:
        return "niveau_12"
    if annees < 65:
        return "niveau_13"
    if annees < 70:
        return "niveau_14"
    if annees < 75:
        return "niveau_15"
    return "niveau_max"
