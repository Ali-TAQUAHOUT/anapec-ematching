"""Test de charge de secours en Python (httpx + threads), sans JMeter.

Même scénario que les plans JMeter : /health, classement d'une offre, offres d'un
profil. Sert à obtenir des mesures quand JMeter n'est pas installé. Ce n'est PAS
un remplaçant de JMeter pour le rapport du cours.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import threading
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent


def read_ids(name: str) -> list[str]:
    with (HERE / name).open(encoding="utf-8") as handle:
        return [row[0] for row in list(csv.reader(handle))[1:]]


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, int(round(q / 100 * len(ordered))) - 1)] if ordered else 0.0


def user(args, offers, seekers, stop_at, results, lock, start_delay):
    """Un utilisateur virtuel : boucle de requêtes jusqu'à la fin du test."""
    rng = random.Random()
    time.sleep(start_delay)
    headers = {"X-API-Key": args.apikey}
    with httpx.Client(base_url=args.url, headers=headers, timeout=30) as client:
        while time.time() < stop_at:
            path = rng.choice(
                [
                    "/health",
                    f"/offers/{rng.choice(offers)}/matches?k=10",
                    f"/seekers/{rng.choice(seekers)}/matches?k=5",
                ]
            )
            began = time.perf_counter()
            try:
                status = client.get(path).status_code
            except httpx.HTTPError:
                status = 0
            elapsed = time.perf_counter() - began
            with lock:
                results.append((elapsed, status))
            time.sleep(args.think * rng.uniform(0.5, 1.5))


def run(args) -> dict:
    offers, seekers = read_ids("offer_ids.csv"), read_ids("seeker_ids.csv")
    results: list[tuple[float, int]] = []
    lock = threading.Lock()
    started = time.time()
    stop_at = started + args.duration
    threads = [
        threading.Thread(
            target=user,
            args=(
                args,
                offers,
                seekers,
                stop_at,
                results,
                lock,
                i * args.ramp / args.users,
            ),
        )
        for i in range(args.users)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    latencies = [r[0] * 1000 for r in results]
    errors = sum(1 for r in results if r[1] != 200)
    wall = time.time() - started
    return {
        "users": args.users,
        "duration_s": round(wall, 1),
        "requests": len(results),
        "throughput_rps": round(len(results) / wall, 1),
        "avg_ms": round(sum(latencies) / max(len(latencies), 1), 1),
        "p50_ms": round(percentile(latencies, 50), 1),
        "p95_ms": round(percentile(latencies, 95), 1),
        "p99_ms": round(percentile(latencies, 99), 1),
        "error_rate_pct": round(100 * errors / max(len(results), 1), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--apikey", default="dev-reader")
    parser.add_argument("--users", type=int, default=20)
    parser.add_argument("--ramp", type=float, default=5)
    parser.add_argument("--duration", type=float, default=30)
    parser.add_argument("--think", type=float, default=0.1)
    parser.add_argument("--label", default="run")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    summary = {"label": args.label, **run(args)}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{args.label}.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
