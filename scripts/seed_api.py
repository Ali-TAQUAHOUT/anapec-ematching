"""Charge le jeu de données synthétique dans une API en marche (démo, charge)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

BATCH = 100


def post_batches(client: httpx.Client, key: str, items: list[dict], field: str) -> int:
    """Envoie les éléments par lots via /integration/import ; retourne le total."""
    accepted = 0
    for start in range(0, len(items), BATCH):
        response = client.post(
            "/integration/import",
            json={field: items[start : start + BATCH]},
            headers={"X-API-Key": key},
        )
        response.raise_for_status()
        summary = response.json()[field]
        accepted += summary["created"] + summary["updated"]
        for rejected in summary["rejected"]:
            print("rejeté :", rejected)
    return accepted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--key", default="dev-counselor")
    parser.add_argument("--data", type=Path, default=Path("data/dataset"))
    args = parser.parse_args()
    seekers = json.loads((args.data / "seekers.json").read_text(encoding="utf-8"))
    offers = json.loads((args.data / "offers.json").read_text(encoding="utf-8"))
    with httpx.Client(base_url=args.url, timeout=30) as client:
        try:
            print(
                "profils importés :", post_batches(client, args.key, seekers, "seekers")
            )
            print(
                "offres importées :", post_batches(client, args.key, offers, "offers")
            )
        except httpx.ConnectError:
            sys.exit(
                f"Aucune API ne répond sur {args.url}. Lancez d'abord `make run` "
                "dans un autre terminal (même PORT)."
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                sys.exit(
                    f"Le serveur sur {args.url} n'est pas l'API e-matching "
                    "(route /integration/import absente) : un autre service occupe "
                    "probablement ce port. Utilisez un autre port : "
                    "`make run PORT=8001` puis `make seed PORT=8001`."
                )
            raise


if __name__ == "__main__":
    main()
