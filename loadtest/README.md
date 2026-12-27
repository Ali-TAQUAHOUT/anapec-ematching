# Tests de charge (Apache JMeter)

Trois plans sont fournis (générés par `scripts/make_jmx.py`) :

| Plan | Rôle | Paramètres (`-Jnom=valeur`) |
|---|---|---|
| `smoke.jmx` | 1 utilisateur, vérifie que toutes les routes répondent 200 | `duration` (30 s) |
| `charge.jmx` | montée progressive ; sert aux scénarios **charge** et **stress** | `users`, `ramp`, `duration`, `think` |
| `pic.jmx` | palier stable puis **pic** brutal | `base`, `peak`, `peak_delay`, `peak_duration`, `duration` |

Communs : `host` (localhost), `port` (8000), `apikey` (`dev-reader`).
Le scénario d'un utilisateur : `GET /health`, `GET /offers/{id}/matches?k=10`,
`GET /seekers/{id}/matches?k=5`, avec un temps de réflexion aléatoire.
Chaque requête a une assertion « code 200 ».

> **Statut :** ces plans ont été écrits et leur structure XML vérifiée, mais
> **JMeter n'a pas pu être exécuté** dans l'environnement de construction. À lancer
> chez vous. Les mesures du rapport viennent de `python_loadtest.py` (outil de
> secours, même scénario), pas de JMeter.

## Préparer l'API

```bash
make dataset                 # génère aussi offer_ids.csv et seeker_ids.csv
make run                     # terminal 1
make seed                    # terminal 2 : charge 300 profils et 40 offres
```

## Lancer les scénarios (mode console, sans interface)

```bash
cd loadtest && mkdir -p results

# 1) Fumée
jmeter -n -t smoke.jmx -l results/smoke.jtl

# 2) Charge : 50 utilisateurs, montée en 30 s, 2 minutes
jmeter -n -t charge.jmx -Jusers=50 -Jramp=30 -Jduration=120 \
       -l results/charge.jtl -e -o report/charge

# 3) Stress : on augmente jusqu'à voir les erreurs ou la latence exploser
for u in 100 200 400 800; do
  jmeter -n -t charge.jmx -Jusers=$u -Jramp=60 -Jduration=120 \
         -l results/stress_$u.jtl -e -o report/stress_$u
done

# 4) Pic : 20 utilisateurs de base, +200 après 40 s pendant 30 s
jmeter -n -t pic.jmx -Jbase=20 -Jpeak=200 -Jpeak_delay=40 \
       -l results/pic.jtl -e -o report/pic
```

Ouvrir `report/<scénario>/index.html` : tableau APDEX, temps de réponse au fil du
temps, débit, percentiles. Le dossier `report/` doit être vide avant chaque lancement.

## Comparer 1 et 4 workers (comme dans le TP)

```bash
uvicorn --factory ematching.api:app_factory --app-dir src --workers 1 --port 8000
uvicorn --factory ematching.api:app_factory --app-dir src --workers 4 --port 8000
```

La base SQLite est en mode WAL pour que plusieurs workers écrivent sans erreur.

## Avec Docker

```bash
docker compose --profile loadtest run --rm jmeter
```

## Outil de secours sans JMeter

```bash
python loadtest/python_loadtest.py --users 100 --ramp 10 --duration 25 --label stress100
```

Les résultats sont écrits dans `loadtest/results/*.json` (ceux du rapport y sont déjà).
