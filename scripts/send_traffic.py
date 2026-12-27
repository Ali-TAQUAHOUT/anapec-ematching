"""Envoie des prédictions variées, pour voir vivre Prometheus et Grafana."""

from __future__ import annotations

import argparse
import itertools
import json
import time
from collections import Counter
from pathlib import Path

import httpx


def main() -> None:
    """Associe offres et profils du jeu de démonstration, à débit constant."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--key", default="dev-reader")
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--delay", type=float, default=0.3, help="pause en secondes")
    parser.add_argument("--data", type=Path, default=Path("data/dataset"))
    args = parser.parse_args()
    offers = json.loads((args.data / "offers.json").read_text(encoding="utf-8"))
    seekers = json.loads((args.data / "seekers.json").read_text(encoding="utf-8"))
    pairs = [(o, s) for o in offers for s in seekers if o["metier"] == s["metier"]]
    seen: Counter[str] = Counter()
    headers = {"X-API-Key": args.key}
    with httpx.Client(base_url=args.url, headers=headers, timeout=30) as client:
        # Un classement par offre : même composition que la référence de dérive
        for offer in offers:
            client.get(f"/offers/{offer['id']}/matches")
        for offer, seeker in itertools.islice(itertools.cycle(pairs), args.count):
            response = client.post("/predict", json={"offer": offer, "seeker": seeker})
            ok = response.status_code == 200
            seen[
                response.json()["prediction"] if ok else str(response.status_code)
            ] += 1
            time.sleep(args.delay)
    print(dict(seen))


if __name__ == "__main__":
    main()
