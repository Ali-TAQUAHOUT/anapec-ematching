# Rapport de projet : prototype d'e-matching ANAPEC

**Cours :** Déploiement des systèmes intelligents · **Filière :** 5ème année IA & DATA, EMSI
**Binôme :** *(à compléter)* · **Date :** *(à compléter)*

---

## 1. Contexte et objectif

L'ANAPEC a lancé l'appel d'offres n°13/2026 pour une solution d'e-matching entre
offres d'emploi et chercheurs d'emploi. Le CPS décrit un marché de 20 mois en
8 phases. Nous ne le reproduisons pas. Nous construisons un **prototype du moteur
de rapprochement**, et surtout la **chaîne qualité et déploiement** autour de lui,
car c'est l'objet du cours : formatage (black), lint (ruff), tests (pytest),
analyse statique (SonarQube), suivi d'expériences (MLflow), tests de charge
(JMeter), intégration et déploiement continus (GitHub Actions), hébergement cloud
(Azure App Service) et surveillance (Prometheus, Grafana).

Le **TP intégrateur** du cours applique cette chaîne à un classifieur de fleurs Iris.
Nous l'appliquons ici, étape par étape, à notre projet (section 4.0).

**Périmètre retenu :** profils et offres structurés, score explicable, décision
humaine, supervision, API sécurisée. **Hors périmètre :** extraction de CV,
interface utilisateur, intégration réelle aux systèmes de l'ANAPEC, haute
disponibilité.

## 2. Principes de conception

| Principe | Application |
|---|---|
| Explicabilité | Chaque score est décomposé en 5 composantes, avec compétences trouvées, manquantes et écarts de niveau, en phrases françaises |
| Humain décisionnaire | Seul un conseiller peut enregistrer une décision ; motif obligatoire pour écarter ; l'administrateur ne peut pas décider |
| Équité par construction | Le schéma n'accepte aucun attribut sensible (`extra="forbid"`) : âge, sexe, nationalité ne peuvent pas entrer dans le score |
| Minimisation des données | Journal d'audit sans donnée personnelle ; effacement d'un profil (`DELETE /seekers/{id}`) |
| Pas de secret dans le dépôt | Clés d'API par variable d'environnement ; clés de démo acceptées seulement en mode `dev` |

## 3. Architecture

```
Client / SI ANAPEC ──HTTP──> FastAPI (api.py)
                              ├─ routes_catalog.py   offres, profils, import en masse
                              ├─ routes_matching.py  classements, décisions, métriques
                              ├─ security.py         clé d'API + rôles reader/counselor/admin
                              ├─ matching.py         classement + explications (explain.py)
                              ├─ scoring.py          score pondéré, poids chargés depuis models/
                              ├─ taxonomy.py         normalisation des compétences (92)
                              ├─ monitoring.py       latences p50/p95, dérive PSI
                              ├─ prom.py, drift.py   /metrics (Prometheus), dérive
                              └─ store.py            SQLite (mode WAL)
Chaîne MLOps : gen_dataset.py -> learned_models.py/tuning.py -> track_experiments.py (MLflow)
               -> models/scoring_weights.json + reference_scores.json -> chargés par l'API
Déploiement  : git push -> GitHub Actions (6 jobs) -> Azure App Service
               -> Prometheus (/metrics) -> Grafana (tableau de bord, 3 alertes)
```

**Score.** `score = (Σ wᵢ · composanteᵢ) × (0,5 + 0,5 · ratio_requis)` avec
couverture 0,35 ; niveau 0,25 ; expérience 0,15 ; formation 0,10 ; localisation
0,15. Le facteur final pénalise les profils qui n'ont pas les compétences
obligatoires sans les éliminer automatiquement.

**Compétences.** Le dictionnaire (92 compétences, version 2026.11.1) est
*inspiré* d'ESCO mais **n'est pas ESCO**. Une compétence inconnue renvoie une
erreur 422 avec des suggestions, au lieu d'être ignorée en silence.

## 4. Outils du cours

### 4.0 Correspondance avec le TP intégrateur

| TP (Iris) | Projet ANAPEC | Raison de l'adaptation |
|---|---|---|
| `app/main.py` | `src/ematching/` | Projet déjà structuré en paquet |
| `POST /predict` : 4 mesures -> classe 0, 1 ou 2 | `POST /predict` : une offre + un profil -> `adequation_forte` ou `adequation_faible`, avec score et explication | Le métier est un rapprochement |
| `/`, `/health`, `/metrics`, `/docs` | Identiques ; `/health` indique aussi le run MLflow en service | Traçabilité du modèle |
| `app/train.py`, `model.joblib` | `scripts/track_experiments.py`, `models/scoring_weights.json` | Le modèle est un score pondéré, lisible et explicable |
| LogisticRegression, RandomForest | Les deux, plus poids par défaut, grille et deux références | Comparaison dans MLflow |
| F1 macro >= 0,90 | nDCG@5 >= 0,65, F1 macro >= 0,70 et meilleur que Jaccard | 0,90 convient à Iris, pas à un problème de rapprochement bruité |
| `performance/test.jmx`, `check_results.py` | Mêmes fichiers, mêmes paramètres et mêmes seuils | |
| `ci-cd.yml`, 6 jobs | Mêmes 6 jobs, même ordre | |
| `iris_predictions_total` | `ematching_predictions_total` | |
| `monitoring/` | Même dossier ; tableau de bord et alertes Grafana fournis en fichiers | Reproductible |

**Ajouts par rapport au TP.** (1) `/predict` exige une clé d'API. (2) Les smoke tests
vérifient que le modèle en service est **exactement** celui validé par le pipeline, en
comparant l'identifiant du run MLflow. (3) En production, l'API refuse de démarrer si le
fichier du modèle est absent. (4) La dérive des scores est publiée dans Prometheus.

### 4.1 black et ruff
Configuration dans `pyproject.toml` : black (ligne 88) ; ruff avec les familles
E, W, F (erreurs), I (imports), B (bugs probables), UP (modernisation), N (noms),
**S (sécurité, bandit)**, C4, SIM, PT (pytest). Un `pre-commit` applique les deux
avant chaque commit, et la CI les revérifie.
Résultat : `ruff check` et `black --check` sans aucune erreur.
*[Capture 1 : sortie de `make lint`]*

Pendant le développement, ruff a relevé des lignes trop longues, 15 assertions
composées (PT018) et une lambda assignée (E731). Tout a été corrigé.

### 4.2 pytest
**113 tests**, couverture de **99 %** en mesurant les branches, avec échec sous 85 %.
Ils couvrent : taxonomie, score (bornes, monotonie), métriques de classement,
dérive, store, configuration, réglage des poids, `/predict`, les métriques Prometheus,
le plan JMeter et ses seuils, toutes les routes (droits,
erreurs, import idempotent, effacement) et la reproductibilité du jeu de données
et de la chaîne MLflow.
*[Capture 2 : sortie de `make test`]*

Un seuil de couverture élevé ne prouve pas que les tests sont bons. Il prouve
seulement que le code a été exécuté.

### 4.3 MLflow
Le script `scripts/track_experiments.py` journalise dans l'expérience
`ematching-scorer` (store SQLite) six configurations comparables :

| Run | nDCG val. | nDCG test | Précision@5 test | Accuracy test | F1 macro test |
|---|---|---|---|---|---|
| Baseline Jaccard | 0,444 | 0,473 | 0,50 | | |
| Couverture seule | 0,474 | 0,573 | 0,68 | | |
| **Poids par défaut (retenu)** | **0,696** | **0,758** | **0,90** | **0,797** | **0,757** |
| Meilleurs poids par grille (1001 combinaisons) | 0,707 | 0,762 | 0,92 | 0,799 | 0,778 |
| Régression logistique | 0,681 | 0,748 | 0,92 | 0,807 | 0,793 |
| Forêt aléatoire (non déployable) | 0,674 | 0,715 | 0,86 | 0,841 | 0,833 |

**Lecture.** nDCG mesure la qualité du *classement*, F1 celle de la *classe* « pertinent »
ou non. Les modèles appris classent mieux un couple isolé, mais ordonnent moins bien les
profils d'une offre. Le besoin de l'ANAPEC étant un classement, nDCG décide.

**Explicabilité.** Les coefficients de la régression logistique, normalisés, deviennent
directement des poids du score : elle est donc déployable. La forêt aléatoire ne l'est
pas, car elle ne permet pas d'expliquer un score composante par composante.

**Choix.** La grille gagne 0,011 en validation. Une règle de parcimonie
(`--min-gain 0.02`) garde les poids par défaut quand le gain est plus faible : il relève
sans doute du bruit. Les poids, le seuil de classe (réglé sur l'entraînement seulement) et
l'identifiant du run sont exportés vers `models/scoring_weights.json`.

**Porte de validation :** `--must-beat-baseline --min-ndcg 0.65 --min-f1 0.70` sort avec le
code 1 si une condition échoue, ce qui bloque le déploiement. Vérifié : avec
`--min-f1 0.99`, le script s'arrête en erreur.
*[Capture 3 : interface MLflow, comparaison des runs]*

Séparation par **offre** (20 train / 10 validation / 10 test), pour qu'aucune offre
du test n'ait servi au réglage.

### 4.4 JMeter

**Plan du TP** (`performance/test.jmx`) : 20 utilisateurs, montée en 5 s, 10 boucles,
`POST /predict`, assertion HTTP 200. `performance/check_results.py` transforme les
résultats en décision (erreurs <= 1 %, P95 <= 500 ms).

| Essai local (JMeter 2.13, package de production) | Requêtes | Erreurs | P95 | Décision |
|---|---|---|---|---|
| Clé valide | 200 | 0 % | 5 ms | Accepté |
| Clé invalide | 200 | 100 % | 4 ms | **Bloqué** |

Le pipeline utilise JMeter 5.6.3. Le serveur et JMeter étaient sur la même machine : ces
temps excluent le réseau et ne prédisent pas ceux d'Azure.
*[Capture 4 : rapport HTML JMeter 5.6.3]*

**Plans complémentaires** dans `loadtest/` : `smoke.jmx`, `charge.jmx`, `pic.jmx`
(classements complets sur 300 profils, plus coûteux que `/predict`). Non exécutés avec JMeter.
*[Capture 5 : rapport HTML JMeter, pic]*

**Mesures antérieures** avec `loadtest/python_loadtest.py`, qui rejoue
le même scénario avec des threads et `httpx`. Machine à 2 cœurs, partagée entre le
serveur et le générateur de charge, donc des valeurs pessimistes et **non
comparables à celles de JMeter**. 300 profils, 40 offres, pause de 0,1 s.

| Configuration | Utilisateurs | Débit (req/s) | p50 (ms) | p95 (ms) | Erreurs |
|---|---|---|---|---|---|
| Avant optimisation, 1 worker | 20 | 128,8 | 31 | 118,5 | 0 % |
| Avant optimisation, 1 worker | 100 | 135,6 | 447 | 1055,7 | 0 % |
| Après optimisation, 1 worker | 20 | 155,1 | n/d | 49,1 | 0 % |
| Après optimisation, 1 worker | 100 | 226,6 | 216 | 562,4 | 0 % |
| Après optimisation, 2 workers | 20 | 166,3 | n/d | 30,6 | 0 % |
| Après optimisation, 2 workers | 100 | 325,1 | 129,8 | 336,7 | 0 % |

(n/d : valeur non relevée dans ce tableau ; les JSON de `loadtest/results/` la contiennent.)

**Ce que le test a révélé.** Le temps croissait fortement avec la charge parce que
l'API construisait l'explication complète de **tous** les profils avant de
trier. Après correction (score de tous, explication des seuls k premiers), le
p95 à 100 utilisateurs passe de 1056 ms à 562 ms, et à 337 ms avec 2 workers.
La base SQLite en mode WAL supporte ces 2 workers sans erreur.

### 4.5 SonarQube
`sonar-project.properties` référence `src` et `tests` et importe `coverage.xml`.
Le serveur se lance avec `docker compose --profile quality up -d` (sous Linux,
`vm.max_map_count=262144` est requis). Dans le pipeline,
`sonar.qualitygate.wait=true` fait échouer le job si le Quality Gate échoue. Un serveur
`localhost:9000` n'étant pas joignable depuis GitHub, nous utilisons SonarQube Cloud.

> **SonarQube n'a pas été exécuté.** Aucun résultat n'est annoncé ici.
> *[Capture 6 : tableau de bord SonarQube (bugs, vulnérabilités, hotspots, couverture, dette)]*

Points que SonarQube risque de signaler et que nous anticipons : complexité
cognitive de `compute_score`, chaînes dupliquées dans les routes, hotspots liés
à la comparaison de clés d'API (déjà traitée en temps constant).

### 4.6 CI/CD avec GitHub Actions et Azure

Un seul workflow, `.github/workflows/ci-cd.yml`, remplace les anciens `ci.yml` et `cd.yml` :

```
quality (Ruff, Black) ─┐
                       ├─> sonarqube ─> training ─> performance ─> deploy ─> smoke tests
tests (Pytest) ────────┘   Quality Gate   MLflow      JMeter        Azure
```

| Job | Bloque le déploiement si |
|---|---|
| quality | Ruff ou Black signale un problème |
| tests | un test échoue, ou la couverture est inférieure à 85 % |
| sonarqube | le Quality Gate est rouge |
| training | nDCG < 0,65, ou F1 < 0,70, ou modèle inférieur à la baseline |
| performance | erreurs > 1 %, ou P95 > 500 ms |
| deploy | la connexion Azure ou les smoke tests échouent (signalé après publication) |

`quality` et `tests` s'exécutent en parallèle. Les jobs étant isolés, les fichiers passent
de l'un à l'autre par des artefacts : `test-reports`, `trained-model`, `application`. Le
package testé par JMeter est celui qui est envoyé sur Azure.

**Azure.** App Service Linux, Python 3.11, plan F1. L'authentification utilise OpenID
Connect : aucun mot de passe Azure n'est stocké dans GitHub.
**Limite :** il n'y a pas de retour arrière automatique si les smoke tests échouent.

> Le workflow est validé avec `actionlint`. L'exécution sur GitHub et le déploiement
> Azure restent à faire avec nos comptes.
> *[Capture 7 : les 6 jobs au vert]* *[Capture 8 : `/docs` et `/health` sur Azure]*

### 4.7 Expérimentations de validation (partie 11 du TP)

| Modification | Résultat attendu | Observé |
|---|---|---|
| Import inutilisé | Échec de Ruff | *[Capture 9]* |
| Formatage modifié | Échec de Black | *[Capture 10]* |
| Assertion incorrecte | Échec de Pytest | *[Capture 11]* |
| Code nouveau non testé | Échec du Quality Gate | *[Capture 12]* |
| `MIN_F1` à 0,99 | Échec de `training` | *[Capture 13]* |
| `MAX_P95_MS` à 1 | Échec de `performance` | *[Capture 14]* |
| Corrections | Déploiement réussi | *[Capture 15]* |
| `--min-gain 0.01` | Nouveau modèle (grille), nouveau déploiement | *[Capture 16]* |
| App Service arrêté | Alerte d'indisponibilité | *[Capture 17]* |
| Envoi de prédictions | Évolution des graphiques | *[Capture 18]* |

## 5. Supervision en production

- **Prometheus** interroge `/metrics` toutes les 15 s : requêtes, latences, erreurs,
  prédictions par classe, mémoire, taille du catalogue, dérive et modèle en service.
  Cette route est publique, comme dans le TP, mais ne contient aucune donnée personnelle.
- **Grafana** : tableau de bord « ANAPEC e-matching – Production Monitoring » (11 panneaux)
  et 3 alertes : cible indisponible (1 min), P95 > 500 ms (2 min), erreurs 5xx > 5 % (2 min).
  *[Capture 19 : cible UP dans Prometheus]* *[Capture 20 : tableau de bord Grafana]*
- **JMeter ou Prometheus ?** JMeter génère une charge de test avant le déploiement ;
  Prometheus observe le trafic réel après.
- **Résumé JSON** par route sur `/monitoring/summary` (administrateur).
- **Dérive** : indice PSI entre la distribution des scores de référence
  (`reference_scores.json`) et celle des scores réellement servis dans le top 10.
  Seuils : stable < 0,10 ; vigilance 0,10 à 0,25 ; alerte ≥ 0,25.
  Un premier essai donnait une fausse alerte (PSI 0,399) parce qu'on mélangeait
  deux types de classement. Nous n'enregistrons plus que le top 10 des profils
  d'une offre, comme la référence. L'état est ensuite « vigilance » (0,144) sur une
  petite fenêtre, ce qui est du bruit d'échantillonnage.
- **Audit** : événements (qui, quoi, quand) sans donnée personnelle.

## 6. Lien avec le cycle de vie IA du rapport d'analyse

Notre rapport d'analyse du CPS n°13/2026 a évalué ses 10 étapes. Le tableau montre ce que le
prototype, avec la chaîne du TP, apporte à chacune.

| N° | Étape | CPS | Ce que le prototype ajoute |
|---|---|---|---|
| 1 | Besoin et objectifs | Largement couvert | Seuils mesurables : nDCG, F1, P95, taux d'erreur |
| 2 | Conception | Largement couvert | Architecture cloud précisée (Azure App Service) |
| 3 | Données | **Faible** | Jeu de référence documenté, empreinte sha256, séparation train/val/test. Données synthétiques |
| 4 | Composants intelligents | Partiel | Six configurations comparées dans MLflow, modèle explicable |
| 5 | Développement et intégration | Couvert | API sécurisée, import depuis le SI, contrôles Ruff, Black et SonarQube |
| 6 | Tests et validation | Largement couvert | Critères d'acceptation **du modèle**, absents du CPS, plus Pytest et JMeter |
| 7 | Déploiement | Couvert | Déploiement automatique, conditionné à toutes les validations |
| 8 | Exploitation et monitoring | **Partiel** | Prometheus, Grafana, alertes et **dérive du modèle** |
| 9 | Amélioration continue | **Partiel** | Entraînement à chaque modification : la boucle est refermée |
| 10 | Retrait | Partiel | Versions tracées (run MLflow, commit). Archivage et arrêt non traités |

**Lien avec nos recommandations.** Le rapport demandait un suivi de la performance du modèle
avec réentraînement (priorité 2) et des critères d'acceptation de l'IA (priorité 4). La chaîne
du TP répond techniquement aux deux. Elle ne répond pas à la priorité 1, la qualité des
données réelles. La disponibilité de 99,5 % exigée par le CPS n'est pas visée : le plan
gratuit d'Azure n'offre aucun SLA.

## 7. Limites (à dire à l'oral)

1. **Les données sont synthétiques** et les jugements de pertinence sont
   **simulés** par une règle d'expert avec 12 % de bruit. Le score et la règle
   se ressemblent : les nDCG mesurent donc une cohérence interne, pas une
   performance réelle. Avec de vrais jugements de conseillers, les valeurs seraient plus basses.
2. Le dictionnaire de compétences n'est pas ESCO.
3. La grille de poids n'a apporté qu'un gain marginal, donc les poids restent les poids métier par défaut.
4. Mesures de charge sur une machine à 2 cœurs partagée, avec un outil de substitution.
5. **Non exécutés à ce stade :** SonarQube, GitHub Actions, déploiement Azure, Grafana,
   construction Docker. JMeter a été exécuté en local seulement.
6. Les clés de démonstration (`dev-*`) ne doivent jamais servir hors développement.
7. SQLite convient à un prototype ; un déploiement réel demanderait PostgreSQL. Sur Azure, la
   base est sur le disque temporaire : les décisions enregistrées sont **perdues au
   redémarrage**, et les données de démonstration sont rechargées.
8. Le réentraînement se déclenche sur une modification du dépôt, pas sur une dérive détectée.
9. Le jeu de test sert à la porte de validation à chaque exécution : à force de réglages, il
   perdrait son indépendance.

## 8. Ce qui reste à faire avant le rendu

Suivre `docs/GUIDE_AR.md`, qui détaille chaque étape.

- [ ] Lancer JMeter 5.6.3 en local, captures 4 et 5.
- [ ] Créer le projet SonarQube Cloud, capture 6.
- [ ] Créer l'App Service, les secrets, puis pousser sur GitHub, captures 7 et 8.
- [ ] Réaliser les 10 expérimentations, captures 9 à 18.
- [ ] Lancer Prometheus et Grafana, captures 19 et 20.
- [ ] Compléter les noms et la date.

## 9. Reproduire

```bash
make install && make ci      # lint, tests, MLflow
make run && make seed        # API et données
make mlflow-ui               # interface MLflow
make jmeter                  # test de performance du TP
make monitoring-up           # Prometheus et Grafana
```
