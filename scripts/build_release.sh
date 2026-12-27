#!/usr/bin/env bash
# Prépare le package déployé sur Azure : code, modèle validé, données de démo.
# Usage : bash scripts/build_release.sh [dossier]
set -euo pipefail

out="${1:-release}"
if [ -e "$out" ]; then
  echo "Le dossier $out existe déjà : supprimez-le d'abord." >&2
  exit 1
fi
mkdir -p "$out/src" "$out/data/dataset"
cp -r src/ematching "$out/src/"
find "$out" -name __pycache__ -type d -prune -exec rm -r {} +
cp -r models "$out/"
cp data/dataset/offers.json data/dataset/seekers.json "$out/data/dataset/"
cp requirements.txt performance/payload.json scripts/smoke_test.sh "$out/"
echo "Package prêt : $out"
