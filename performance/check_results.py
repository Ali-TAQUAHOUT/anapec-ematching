"""Transforme les résultats JMeter en décision automatique.

Le code de sortie vaut 1 si un seuil est dépassé, ce qui arrête le pipeline.
Seuils du TP : taux d'erreur <= 1 %, P95 <= 500 ms.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path


def summarize(rows: list[dict[str, str]]) -> dict[str, float]:
    """Nombre de requêtes, taux d'erreur et P95 (ms)."""
    if not rows:
        raise ValueError("Aucun résultat JMeter")
    errors = sum(row["success"].lower() != "true" for row in rows)
    times = sorted(int(row["elapsed"]) for row in rows)
    return {
        "requests": len(rows),
        "error_rate": errors / len(rows),
        "p95_ms": times[math.ceil(0.95 * len(times)) - 1],
    }


def violations(summary: dict[str, float], max_error: float, max_p95: int) -> list[str]:
    """Seuils dépassés (liste vide si tout est conforme)."""
    problems = []
    if summary["error_rate"] > max_error:
        problems.append(f"taux d'erreur {summary['error_rate']:.2%} > {max_error:.2%}")
    if summary["p95_ms"] > max_p95:
        problems.append(f"P95 {summary['p95_ms']} ms > {max_p95} ms")
    return problems


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée du job performance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=Path("results.jtl"))
    parser.add_argument("--max-error-rate", type=float, default=0.01)
    parser.add_argument("--max-p95", type=int, default=500)
    args = parser.parse_args(argv)
    with args.file.open(encoding="utf-8") as handle:
        summary = summarize(list(csv.DictReader(handle)))
    print(f"Requêtes : {summary['requests']}")
    print(f"Taux d'erreur : {summary['error_rate']:.2%}")
    print(f"P95 : {summary['p95_ms']} ms")
    problems = violations(summary, args.max_error_rate, args.max_p95)
    for problem in problems:
        print(f"PERFORMANCE INSUFFISANTE : {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
