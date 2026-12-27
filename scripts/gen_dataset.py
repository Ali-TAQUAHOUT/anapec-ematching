"""Génère un jeu de données SYNTHÉTIQUE et déterministe (graine fixe).

Aucune personne réelle : les profils sont fabriqués. Les jugements de pertinence
sont SIMULÉS par une règle d'expert différente du score, appliquée aux compétences
réelles (cachées) des profils, puis bruitée. Ils doivent être remplacés par de
vrais jugements de conseillers pour toute conclusion métier.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

REGIONS = [
    "Casablanca-Settat",
    "Rabat-Salé-Kénitra",
    "Marrakech-Safi",
    "Tanger-Tétouan-Al Hoceïma",
    "Fès-Meknès",
    "Souss-Massa",
]
METIERS = {
    "Développeur web": {
        "core": ["JavaScript", "React", "Node.js", "REST API", "Git", "SQL"],
        "extra": ["TypeScript", "Docker", "HTML/CSS", "Python", "PostgreSQL"],
    },
    "Data scientist": {
        "core": ["Python", "SQL", "pandas", "scikit-learn", "Machine Learning"],
        "extra": [
            "NumPy",
            "Deep Learning",
            "Git",
            "Docker",
            "Power BI",
            "Statistiques",
        ],
    },
    "Ingénieur DevOps": {
        "core": ["Docker", "Kubernetes", "CI/CD", "Linux", "Git", "Terraform"],
        "extra": ["Ansible", "AWS", "Python", "Bash", "Nginx"],
    },
    "Chargé de marketing digital": {
        "core": ["Marketing digital", "SEO", "Google Analytics", "Communication"],
        "extra": ["Excel", "Power BI", "Gestion de projet"],
    },
    "Comptable": {
        "core": ["Comptabilité", "Excel", "SAP", "Gestion de la paie"],
        "extra": ["Communication", "Travail en équipe"],
    },
    "Chargé de recrutement": {
        "core": ["Recrutement", "Gestion de la paie", "Communication", "Excel"],
        "extra": ["Leadership", "Travail en équipe", "Gestion de projet"],
    },
}


def load_aliases(taxonomy_path: Path) -> dict[str, list[str]]:
    """Lit les synonymes de la taxonomie (pour varier les libellés déclarés)."""
    aliases: dict[str, list[str]] = {}
    for line in taxonomy_path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            parts = line.split("\t")
            syn = parts[2].split(";") if len(parts) > 2 else []
            aliases[parts[0]] = [s.strip() for s in syn if len(s.strip()) > 3]
    return aliases


def latent_skills(rng: random.Random, metier: str, all_skills: list[str]) -> dict:
    """Compétences réelles d'un profil (niveau 1 à 5)."""
    spec = METIERS[metier]
    skills = {s: rng.randint(2, 5) for s in spec["core"] if rng.random() < 0.85}
    skills.update({s: rng.randint(1, 4) for s in spec["extra"] if rng.random() < 0.4})
    for _ in range(rng.randint(0, 2)):
        skills.setdefault(rng.choice(all_skills), rng.randint(1, 3))
    return skills


def declare(rng: random.Random, truth: dict, aliases: dict) -> list[dict]:
    """Profil déclaré : oublis, niveaux gonflés ou minorés, synonymes."""
    declared = []
    for name, level in truth.items():
        if rng.random() < 0.15:
            continue
        roll = rng.random()
        level = (
            min(5, level + 1)
            if roll < 0.25
            else max(1, level - 1) if roll > 0.85 else level
        )
        label = name
        if aliases.get(name) and rng.random() < 0.3:
            label = rng.choice(aliases[name])
        declared.append({"name": label, "level": level})
    return declared or [{"name": next(iter(truth)), "level": 2}]


def make_seekers(rng: random.Random, count: int, aliases: dict, all_skills: list[str]):
    """Retourne (profils déclarés, vérité cachée par identifiant)."""
    seekers, hidden = [], {}
    metiers = list(METIERS)
    for i in range(1, count + 1):
        metier = metiers[(i - 1) % len(metiers)]
        truth = latent_skills(rng, metier, all_skills)
        profile = {
            "id": f"S{i:04d}",
            "metier": metier,
            "skills": declare(rng, truth, aliases),
            "experience_years": rng.randint(0, 24) / 2,
            "education_level": rng.choice([1, 2, 2, 3, 3, 4, 4, 5]),
            "region": rng.choice(REGIONS),
            "mobile": rng.random() < 0.3,
        }
        seekers.append(profile)
        hidden[profile["id"]] = truth
    return seekers, hidden


def make_offers(rng: random.Random, count: int) -> list[dict]:
    """Offres : exigences pondérées, certaines obligatoires."""
    offers = []
    metiers = list(METIERS)
    for i in range(1, count + 1):
        metier = metiers[(i - 1) % len(metiers)]
        spec = METIERS[metier]
        chosen = rng.sample(spec["core"], k=rng.randint(3, len(spec["core"])))
        chosen += rng.sample(spec["extra"], k=rng.randint(0, 2))
        reqs = []
        for skill in chosen:
            core = skill in spec["core"]
            weight = rng.randint(3, 5) if core else rng.randint(1, 3)
            reqs.append(
                {
                    "skill": skill,
                    "min_level": rng.randint(2, 4),
                    "weight": weight,
                    "required": core and weight >= 4 and rng.random() < 0.6,
                }
            )
        offers.append(
            {
                "id": f"O{i:03d}",
                "title": f"{metier} (poste {i})",
                "metier": metier,
                "requirements": reqs,
                "min_experience_years": rng.choice([0, 1, 2, 3, 5]),
                "min_education_level": rng.choice([0, 2, 3, 4]),
                "region": rng.choice(REGIONS),
                "remote_ok": rng.random() < 0.25,
            }
        )
    return offers


def expert_relevance(rng: random.Random, truth: dict, seeker: dict, offer: dict) -> int:
    """Pertinence 0 à 3 selon une règle d'expert simulée (portes multiplicatives)."""
    total = sum(r["weight"] for r in offer["requirements"])
    fit = 0.0
    required_ok = True
    for req in offer["requirements"]:
        have = truth.get(req["skill"], 0)
        fit += req["weight"] * min(1.0, have / req["min_level"])
        if req["required"] and have < req["min_level"] - 1:
            required_ok = False
    fit = fit / total
    fit *= 1.0 if required_ok else 0.5
    fit *= (
        1.0
        if seeker["experience_years"] >= offer["min_experience_years"] - 0.5
        else 0.8
    )
    fit *= 1.0 if seeker["education_level"] >= offer["min_education_level"] else 0.9
    near = seeker["region"] == offer["region"] or seeker["mobile"] or offer["remote_ok"]
    fit *= 1.0 if near else 0.7
    rel = 3 if fit >= 0.85 else 2 if fit >= 0.65 else 1 if fit >= 0.4 else 0
    if rng.random() < 0.12:
        rel = max(0, min(3, rel + rng.choice([-1, 1])))
    return rel


def build(seed: int, n_seekers: int, n_offers: int, taxonomy: Path) -> dict:
    """Construit tout le jeu de données."""
    rng = random.Random(seed)
    aliases = load_aliases(taxonomy)
    all_skills = sorted(aliases)
    seekers, hidden = make_seekers(rng, n_seekers, aliases, all_skills)
    offers = make_offers(rng, n_offers)
    qrels = {}
    for offer in offers:
        judged = {
            s["id"]: expert_relevance(rng, hidden[s["id"]], s, offer) for s in seekers
        }
        qrels[offer["id"]] = {k: v for k, v in judged.items() if v > 0}
    ids = [o["id"] for o in offers]
    rng.shuffle(ids)
    cut = round(len(ids) * 0.5), round(len(ids) * 0.75)
    splits = {
        "train": ids[: cut[0]],
        "val": ids[cut[0] : cut[1]],
        "test": ids[cut[1] :],
    }
    return {"seekers": seekers, "offers": offers, "qrels": qrels, "splits": splits}


def write(dataset: dict, out: Path, seed: int) -> None:
    """Écrit les fichiers JSON, la fiche du jeu de données et les listes JMeter."""
    out.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    for name in ("seekers", "offers", "qrels", "splits"):
        text = json.dumps(dataset[name], ensure_ascii=False, indent=1, sort_keys=True)
        (out / f"{name}.json").write_text(text + "\n", encoding="utf-8")
        digest.update(text.encode())
    meta = {
        "seed": seed,
        "seekers": len(dataset["seekers"]),
        "offers": len(dataset["offers"]),
        "judged_pairs": sum(len(v) for v in dataset["qrels"].values()),
        "sha256": digest.hexdigest(),
        "synthetic": True,
        "relevance": "simulée (règle d'expert + bruit), pas de jugements humains",
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")


def write_loadtest_ids(dataset: dict, directory: Path) -> None:
    """Listes d'identifiants lues par les plans JMeter (CSV Data Set)."""
    directory.mkdir(parents=True, exist_ok=True)
    offers = "offer_id\n" + "\n".join(o["id"] for o in dataset["offers"]) + "\n"
    seekers = (
        "seeker_id\n" + "\n".join(s["id"] for s in dataset["seekers"][:200]) + "\n"
    )
    (directory / "offer_ids.csv").write_text(offers, encoding="utf-8")
    (directory / "seeker_ids.csv").write_text(seekers, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--seekers", type=int, default=300)
    parser.add_argument("--offers", type=int, default=40)
    parser.add_argument("--out", type=Path, default=Path("data/dataset"))
    parser.add_argument("--loadtest-dir", type=Path, default=Path("loadtest"))
    parser.add_argument(
        "--taxonomy", type=Path, default=Path("src/ematching/data/taxonomy.tsv")
    )
    args = parser.parse_args()
    dataset = build(args.seed, args.seekers, args.offers, args.taxonomy)
    write(dataset, args.out, args.seed)
    write_loadtest_ids(dataset, args.loadtest_dir)
    print(json.loads((args.out / "meta.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
