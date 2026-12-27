#!/usr/bin/env bash
# Vérifie l'application déployée. Usage : smoke_test.sh URL DOSSIER_DU_PACKAGE
# La variable API_KEY doit contenir une clé de rôle reader.
set -euo pipefail

url="${1%/}"
package="$2"
expected=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['mlflow_run_id'])" \
  "$package/models/scoring_weights.json")

echo "1. /health : attente du modèle $expected"
found=""
for _ in $(seq 1 "${ATTEMPTS:-30}"); do
  found=$(curl -fsS --max-time 30 "$url/health" 2>/dev/null |
    python3 -c "import json,sys; print(json.load(sys.stdin)['model_run_id'])" 2>/dev/null || true)
  [ "$found" = "$expected" ] && break
  sleep "${DELAY:-10}"
done
if [ "$found" != "$expected" ]; then
  echo "ÉCHEC : le modèle en service est « ${found:-aucune réponse} »" >&2
  exit 1
fi

echo "2. /metrics"
curl -fsS --max-time 30 "$url/metrics" | grep "^ematching_model_info"

echo "3. /predict"
curl -fsS --max-time 30 -X POST "$url/predict" \
  -H "Content-Type: application/json" -H "X-API-Key: ${API_KEY:?clé manquante}" \
  --data-binary "@$package/payload.json" | grep -o '"prediction":"[a-z_]*"'

echo "Smoke tests réussis."
