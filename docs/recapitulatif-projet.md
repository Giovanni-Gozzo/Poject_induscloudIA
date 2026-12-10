# Récapitulatif du projet — Industrialisation de l'IA dans le cloud

**Sujet :** déterminer si une commande peut être livrée en express dans la journée.
**Objectif global :** transformer un notebook expérimental en application de production.
**Dépôt :** https://github.com/Giovanni-Gozzo/Poject_induscloudIA
**Production :** https://api.giovannigozzo.fr (version 1.3.1)
**Mis à jour le :** 10/12/2026

> **État au 10/12/2026 :** le dernier contrôle de l'URL de production renvoie
> `503 no available server`. Le VPS/Coolify est probablement arrêté ou en maintenance ;
> il doit être relancé avant la soutenance. Les résultats ci-dessous ont été vérifiés en local
> et dans la CI pour la release 1.3.1.

---

## Séance 1 — Transformer le notebook en application

### Ce qui était demandé

- Transformer le notebook (génération, nettoyage, sélection de variables, entraînement de la
  régression logistique, test, évaluation, prédiction) en **application**.
- Respecter les principes de **Clean Code** : SOLID, DRY, YAGNI, design patterns.
- Rédiger des **ADR** et respecter le **contrat OpenAPI** fourni.

### Ce qui a été fait

| Élément | Réalisation |
|---|---|
| Données | `training/data.py` : génération, contrôles qualité, nettoyage (cellules 8, 14, 18 du notebook) |
| Entraînement | `training/train.py` : pipeline scikit-learn, évaluation, suivi MLflow, model card — reproductible (`RANDOM_STATE = 42`, versions figées) |
| API | `app/` (FastAPI) : `/health`, `/health/ready`, `POST /v1/predictions`, `POST /v1/orders`, `GET /v1/orders/{order_id}` |
| Contrat | `app/schemas.py` traduit `openapi.yml` (types stricts, bornes, champs inconnus refusés) ; test automatique de conformité |
| Erreurs | Format d'erreur unique (`app/errors.py`) |
| Stockage | Abstraction `OrderStore` → `InMemoryOrderStore` (dev/tests) et `PostgresOrderStore` (prod) |
| Modèle | Abstraction `ModelRepository` → `FileModelRepository` (exemple du cours) ; garde-fous au chargement |
| ADR | [0001](adr/0001-stockage-commandes-clients.md) stockage des commandes (PostgreSQL), [0002](adr/0002-stockage-artefacts-modele.md) artefacts du modèle (image Docker) |
| Environnement | Devcontainer, dépendances figées (`requirements.lock.txt`) |

Principes appliqués : **SOLID** (abstractions `OrderStore` et `ModelRepository`, injection dans
`ModelService` et `Authenticator`), **DRY** (constantes et listes de features centralisées),
**YAGNI** (pas de Load Balancer, de Kubernetes ni de Model Registry tant qu'ils ne sont pas nécessaires).

---

## Séance 2 — Déploiement et sécurisation

### Ce qui était demandé

1. Finir de développer l'application (en se basant sur le notebook).
2. Rédiger des ADR :
   a. Quelle plateforme de déploiement ?
   b. Cloud, on-premise ou local ? Si Cloud, quels services ?
   c. Quelle stratégie de déploiement ?
   d. Comment sécuriser les entrées et sorties, et l'accès à la donnée ?
3. Pour les plus rapides : créer une image Docker.

### Ce qui a été fait

**Application terminée et sécurisée** (`app/security.py`) :

- une clé d'API par client (`X-API-Key`), seule son **empreinte SHA-256** est stockée ;
- **rôles** `user` (prédire, envoyer des commandes) et `admin` (relire les commandes) ;
- **expiration** des clés (90 jours par défaut), génération par `python -m scripts.new_api_key` ;
- **limitation de débit** par clé (429 avec `Retry-After`) ;
- en-têtes de sécurité, `/docs` désactivé en production ;
- refactorisation : `ModelRepository`, `train.py` découpé en fonctions testables (métriques inchangées).

**ADR rédigées :**

| Question | ADR | Décision |
|---|---|---|
| a. Plateforme | [0003](adr/0003-plateforme-de-deploiement.md) | **Coolify** (PaaS auto-hébergé) sur un VPS |
| b. Cloud / on-premise / local | [0004](adr/0004-cloud-on-premise-ou-local.md) | **Cloud Hetzner** (Allemagne, UE) : Cloud Server, Cloud Firewall, Backups, Object Storage |
| c. Stratégie | [0005](adr/0005-strategie-de-deploiement.md) | **Rolling update** conditionné à `/health/ready` + **Rollback** + **Hotfix** (Shadow retenu pour valider un futur modèle) |
| d.i & d.ii Sécurité | [0007](adr/0007-securiser-entrees-sorties-et-acces-donnee.md) | Défense en profondeur (Hetzner → Traefik → API) + clés hachées, rôles, expiration, secrets hors git |

**Image Docker :** `Dockerfile` multi-étapes (entraînement pendant le build, utilisateur non root, healthcheck).

---

## Séance 3 — CI/CD, GitHub et Docker

### Ce qui était demandé

| # | Tâche | Obligatoire |
|---|---|---|
| 1 | Corriger les séances 1 et 2 si besoin | — |
| 2 | Ajouter le projet sur GitHub | oui |
| 3 | Système de branches GitFlow | facultatif (malus si absent) |
| 4 | README, CONTRIBUTING, LICENSE, SECURITY | oui |
| 4 | CODE_OF_CONDUCT | facultatif (malus si absent) |
| 5 | Dockerfile, docker-compose.yml | oui |
| 5 | Optimisation, compression et sécurisation de l'image | facultatif (malus si absent) |
| 6 | GitHub Actions : finir l'application, image Docker automatique à chaque release | oui |
| 6 | GitHub Actions : tester l'application (pytest + pylint) | facultatif (malus si absent) |

### Ce qui a été fait

| Tâche | Réalisation |
|---|---|
| Corrections | Séances 1 et 2 terminées (voir plus haut) |
| GitHub | Dépôt `Giovanni-Gozzo/Poject_induscloudIA` |
| GitFlow | `main` (production), `develop` (intégration, branche par défaut), `feature/*`, `release/*`, `hotfix/*` ; fusions `--no-ff` ; **`main` et `develop` protégées** (PR obligatoire, CI verte requise) |
| Collaboration | [README](../README.md), [CONTRIBUTING](../CONTRIBUTING.md), [LICENSE](../LICENSE) (MIT), [SECURITY](../SECURITY.md) (signalement privé activé sur GitHub), [CODE_OF_CONDUCT](../CODE_OF_CONDUCT.md), [CHANGELOG](../CHANGELOG.md) (Keep a Changelog), modèles d'Issues et de PR |
| Versions | Semantic Versioning : release **v1.3.1** (10/12/2026), après v1.3.0 et v1.2.0 |
| Dockerfile | 3 étapes (dépendances → entraînement → image finale) ; image finale **sans pip, sans MLflow, sans code d'entraînement** ; non root ; labels OCI ; aucun `.env` dans l'image |
| docker-compose.yml | API + PostgreSQL ; conteneur en **lecture seule**, **sans privilèges Linux** (`cap_drop: ALL`, `no-new-privileges`) ; base sans port publié ; API accessible seulement en local ; secrets via `.env` (non commité, modèle `.env.example`) |
| CI (`ci.yml`) | À chaque push et PR : **pylint** (≥ 9/10), **pytest** avec une vraie base PostgreSQL (couverture ≥ 80 %), construction de l'image |
| CD (`release.yml`) | À chaque tag `vX.Y.Z` : CI, puis **image publiée sur GHCR** (`ghcr.io/giovanni-gozzo/poject_induscloudia`), puis **Release GitHub** |

---

## Séance 4 — Base de données, environnements et orchestration

### Ce qui était demandé

1. Rédiger un ADR pour choisir d'intégrer les données depuis PostgreSQL ou MongoDB.
2. Développer une implémentation de `OrderRepository` pour la base choisie.
3. Intégrer les données à l'application à l'aide de l'image Docker fournie.
4. Tester l'entraînement, la prédiction et l'API sur les nouvelles données.
5. Créer deux `docker-compose.yml` : un environnement de test et un de production.
6. Mettre en place un orchestrateur pour réentraîner le modèle.

### Ce qui a été fait

| Élément | Réalisation |
|---|---|
| ADR | [0006](adr/0006-postgresql-ou-mongodb.md) : **MongoDB analytic** plutôt que la base PostgreSQL de production de l'ERP, pour ne jamais coupler l'entraînement à une base critique |
| `OrderRepository` | `training/repository.py` : `OrderRepository` (ABC), `InMemoryOrderRepository` (tests) et `MongoOrderRepository` (pymongo) |
| Entraînement | `training/train.py` lit `MONGO_URI` via `OrderRepository`, puis `clean_orders_data()` et `validate_dataset()` avant l'entraînement |
| Données de test | `docker-compose.test.yml` fournit PostgreSQL, MongoDB, RabbitMQ et un service `seed-mongo` (`scripts/seed_mongo.py`, 6 000 commandes) ; le service `trainer` réentraîne depuis MongoDB |
| Tests | `tests/test_order_repository.py` (CRUD MongoDB simulé, nettoyage, pipeline de réentraînement), `tests/test_training.py` (données, métriques, artefacts) ; la CI exécute les tests PostgreSQL sur un vrai service |
| Environnements | `docker-compose.test.yml` (API, PostgreSQL, MongoDB, RabbitMQ, interface logisticien, trainer) et `docker-compose.prod.yml` (version durcie, secrets via `.env`, bases non exposées) |
| Orchestrateur | `orchestration/retrain_pipeline.py` (garde-fous volume ≥ 200 commandes et ROC-AUC ≥ 0,70) + DAG Airflow `orchestration/dags/retrain_model_dag.py` (`@daily`) |

**Réserves :**

- le compose utilise par défaut l'image officielle `mongo:7` + `scripts/seed_mongo.py`, et non
  l'image Docker fournie par l'intervenant ; la variable `MONGO_IMAGE` permet de basculer sur
  cette image sans modifier le fichier ;
- le DAG Airflow est fourni, mais Airflow n'est pas installé dans les dépendances ni dans un
  service compose. Le réentraînement s'exécute donc manuellement ou via le service `trainer` ;
  le déploiement d'Airflow reste à faire si une planification réelle est attendue.

---

## Séance 5 — Batch et vérification du barème

### Ce qui était demandé

Vérifier sur le projet les points suivants :

| Point | Réalisation | État |
|---|---|---|
| a. Application Python prête pour la production (Clean Code) | `app/` + pylint 9,97/10 | ✅ |
| b. Entraînement d'un modèle de Machine Learning | `training/train.py` + MLflow | ✅ |
| c. Prédiction | `POST /v1/predictions`, `POST /v1/predictions/batch` | ✅ |
| d. API de service | FastAPI conforme à `openapi.yml` | ✅ |
| e. Dépôt GitHub avec les fichiers de collaboration | README, CONTRIBUTING, LICENSE, SECURITY, CODE_OF_CONDUCT | ✅ |
| f. GitFlow ou alternative | `main`, `develop`, `feature/*`, `release/*`, `hotfix/*` | ✅ |
| g. Image Docker optimisée et minimale | Multi-étapes, sans pip ni MLflow dans l'image finale | ✅ |
| h. CI/CD avec tests et publication de l'image sur GHCR | `ci.yml` + `release.yml` ; tags `1.1.0`, `1.2.0`, `1.3.0` et `1.3.1` publiés | ✅ |
| i. Connexion à MongoDB ou PostgreSQL pour l'entraînement | `MongoOrderRepository` via `MONGO_URI` | ✅ |
| j. Orchestrateur de réentraînement | Pipeline + DAG Airflow (voir réserve séance 4) | ✅ |

Les ADR [0001](adr/0001-stockage-commandes-clients.md) à
[0007](adr/0007-securiser-entrees-sorties-et-acces-donnee.md) sont présentes.

---

## Séance 6 — Streaming

### Ce qui était demandé

Mettre en place un système de streaming pour simuler une interface graphique de logisticien
qui doit préparer les livraisons de la journée.

### Ce qui a été fait

| Élément | Réalisation |
|---|---|
| Publication | `app/streaming.py` : `RabbitMQOrderEventPublisher` publie chaque prédiction au format `OrderEvent` (`openapi.yml`) sur la file **quorum** durable `delivery_orders` |
| Consommation | `streaming/consumer.py` : `consume_forever()`, état thread-safe, accusés de réception, reconnexion automatique |
| Interface logisticien | `streaming/logistician_ui.py` : tableau de bord web (FastAPI + HTML/JS) avec KPI, liste des livraisons, bouton « Préparer », rafraîchissement automatique |
| Démonstration | `streaming/producer_demo.py` : simulateur de flux de commandes |
| Docker | `docker-compose.test.yml` et `docker-compose.prod.yml` : RabbitMQ + interface logisticien, file quorum persistante en prod |
| Tests | `tests/test_streaming.py` : parsing des événements, état de la file, API de l'interface |

L'interface est accessible sur `http://127.0.0.1:8080` en test ; RabbitMQ Management sur
`http://127.0.0.1:15672`.

---

## Séance 7 — Observabilité et monitoring

### Ce qui était demandé

- Poursuivre le projet avec de nouveaux ADR :
  - ADR-0008 : solution de monitoring (métriques) ;
  - ADR-0009 : solution de monitoring (traces) ;
  - ADR-0010 : solution de monitoring (logs) ;
  - ADR-0011 : solution de monitoring (performance du machine learning).
- Au mieux, implémenter les solutions de monitoring (0,5 point / 20).

### Ce qui a été fait

| Élément | Réalisation |
|---|---|
| ADR-0008 | [Métriques Prometheus + logs + sondes](adr/0008-observabilite-monitoring.md) — **implémentée** |
| ADR-0009 | [Traces distribuées OpenTelemetry + Grafana Tempo](adr/0009-traces-distribuees.md) — **implémentée** (`app/telemetry.py`, activation par `OTEL_EXPORTER_OTLP_ENDPOINT`) |
| ADR-0010 | [Logs JSON + Grafana Loki](adr/0010-logs-structures.md) — **implémentée** (`app/logging_config.py`, middleware de requête) |
| ADR-0011 | [Dérive et performance du modèle](adr/0011-performance-modele.md) — **implémentée en batch** (`monitoring/`, DAG Airflow) |
| Endpoint | `GET /metrics` au format Prometheus (`text/plain`), public pour le scrape interne |
| Code | `app/metrics.py` : compteurs, histogrammes et jauges en mémoire, sans brique externe |
| Métriques | requêtes HTTP (méthode, route, statut), latence, prédictions (`oui`/`non`), modèle chargé, version du modèle |
| Logs | JSON sur stdout, `request_id`, méthode, route, statut, durée, `trace_id` ; pas de corps ni de clé d'API |
| Traces | OpenTelemetry (FastAPI, PostgreSQL, MongoDB, RabbitMQ), échantillonnage 10 % en prod, export OTLP optionnel |
| Performance ML | PSI numérique et catégoriel, ROC-AUC, Brier, couverture des labels, rapport CLI et DAG quotidien |
| Tests | métriques Prometheus, logs JSON, désactivation des traces sans collecteur, calculs de dérive et d'évaluation |

Les sondes `/health` et `/health/ready` (séance 1) restent utilisées par Docker et Coolify
pour le rolling update. La collecte Loki/Alloy, l'envoi vers Prometheus Pushgateway et la
vérité terrain `actual_express_eligible` restent à brancher sur l'infrastructure ; le code et
les ADR sont en place.

---

## Séance 8 — Coûts et données personnelles

### Ce qui était demandé

- ADR-0012 : estimation des coûts (+0,5 / 20).
- ADR-0013 : identification des données personnelles et prise en compte dans l'architecture
  (+0,5 / 20).

### Ce qui a été fait

| Élément | Réalisation |
|---|---|
| ADR-0012 | [Estimation des coûts](adr/0012-estimation-couts.md) : VPS Hetzner + Coolify, **15,18 € HT/mois** en minimal (CX23) et **18,78 € HT/mois** en recommandé (CX33), Object Storage et sauvegardes compris ; budget de référence 25 € HT/mois |
| ADR-0013 | [Données personnelles et RGPD](adr/0013-donnees-personnelles-rgpd.md) : inventaire des données, bases légales, durées de conservation, mesures de sécurité, droits des personnes, sous-traitants |
| Constat | Aucune donnée directement identifiante (nom, adresse, e-mail, téléphone, données bancaires) n'est collectée ; `order_id` est pseudonyme |
| Mesures | Clés hachées, rôles, validation stricte, bases non exposées, hébergement UE, logs sans corps de requête, métriques agrégées |
| À mettre en œuvre | Job de purge (90 jours opérationnel / 13 mois analytique / 30 jours logs / 7 jours traces), politique de confidentialité, registre, procédure de droits, DPA Hetzner, chiffrement au repos |

---

## Résultats vérifiés

**Qualité (vérification locale du 10/12/2026) :**

| Indicateur | Résultat |
|---|---|
| Tests | **97 réussis**, 6 ignorés en local (tests PostgreSQL, exécutés en CI) |
| Couverture | **83 %** (minimum demandé : 80 %) |
| Pylint | **9,97 / 10** |
| CI | Dernier run `v1.3.1` **vert** (CI et Release) |
| Image Docker | **1.3.1** et **1.3** publiées sur GHCR (ainsi que 1.3.0, 1.2.0 et 1.1.0) |

**Tests d'intégration Docker (10/12/2026) :**

| Contrôle | Résultat |
|---|---|
| `docker compose -f docker-compose.test.yml config` | Fichiers test, prod, racine et observabilité valides |
| Services `db`, `mongo`, `rabbitmq` | Tous **healthy** |
| `seed-mongo` | **6 000 commandes** enregistrées dans MongoDB |
| `trainer` (réentraînement depuis MongoDB) | **ROC-AUC 0,8490**, modèle promu |
| `python -m monitoring.report` | 6 000 commandes, PSI max 0,0, couverture des labels 100 % |
| API | `/health` 200, `/health/ready` **ready 1.3.1**, `/metrics` Prometheus |
| Prédiction de bout en bout | `"decision":"oui"`, probabilité **0,9377**, ligne dans PostgreSQL, événement RabbitMQ, commande visible dans l'interface logisticien |
| File RabbitMQ | `delivery_orders` **quorum**, durable, consommée |
| Interface logisticien | HTTP 200, 3 commandes reçues (2 express, 1 standard) |
| Observabilité | 5 traces dans Tempo, logs JSON avec `trace_id`, datasources Grafana Loki/Prometheus/Tempo |
| Correctif Docker | `chmod -R a+rX` dans l'image finale : l'utilisateur non-root lit le code même si les fichiers source sont en mode 600 |

**Production (`https://api.giovannigozzo.fr`) :**

| Contrôle | Résultat |
|---|---|
| Relevé du 20/11/2026 (release 1.2.0) | `GET /health/ready` : `ready`, version 1.2.0, modèle chargé, base joignable ; `GET /health` : 200 ; `GET /docs` : 404 ; `POST /v1/predictions` sans clé : 401 |
| Release 1.3.1 (10/12/2026) | CI verte et image `1.3.1` publiée sur GHCR ; déploiement production à effectuer après redémarrage du VPS |
| Contrôle du 10/12/2026 | **503 `no available server`** — VPS/Coolify à relancer et à re-tester avant la soutenance |

---

## Tableau « Éléments à industrialiser » du notebook

| Élément | Séance | Solution technique | État |
|---|---|---|---|
| Collecte de données | 1 | `POST /v1/orders` + `OrderStore` (PostgreSQL) | ✅ |
| Exposition d'une fonction de prédiction | 1 | API FastAPI conforme à `openapi.yml` | ✅ |
| Entraînement du modèle | 1 | `python -m training.train` (reproductible) | ✅ |
| Prédiction à l'aide du modèle | 1 | `POST /v1/predictions`, `ModelService` | ✅ |
| Environnement (dev → test → prod) | 1 & 3 | devcontainer → CI GitHub Actions → Coolify | ✅ |
| Déploiement | 2 | Coolify sur Hetzner, rolling update | ✅ |
| Sécurisation de la chaîne de déploiement | 2 | Défense en profondeur, clés d'API, branches protégées | ✅ |
| Sauvegarde du modèle | 3 | Artefacts intégrés à l'image Docker (ADR-0002) | ✅ |
| CI/CD | 3 | GitHub Actions (`ci.yml`, `release.yml`) | ✅ |
| Nettoyage des données | 4 | `training/data.py` + `OrderRepository` (`MongoOrderRepository`, ADR-0006) | ✅ |
| Validation des données | 4 | `validate_dataset()` systématique avant entraînement | ✅ |
| MLflow | 4 | Suivi des runs dans `training/train.py` et `orchestration/retrain_pipeline.py` | ✅ |
| Pipeline batch | 5 | `POST /v1/predictions/batch` et `GET /v1/predictions/{order_id}` | ✅ |
| Flux temps réel | 6 | `OrderEvent` via RabbitMQ (`app/streaming.py`) + interface logisticien (`streaming/`) | ✅ |
| Supervision | 7 | `GET /metrics` (Prometheus), logs JSON, traces OTel optionnelles et job de dérive (`monitoring/`), ADR-0008 à 0011 | ✅ |
| Coûts d'exploitation | 8 | VPS Hetzner + Coolify, 15 à 19 € HT/mois (ADR-0012) | ✅ |
| Données personnelles / RGPD | 8 | Minimisation, rétention, droits (ADR-0013) | ✅ / actions |
| Mise à l'échelle | 7 | Facultatif, non traité | ⏳ |

---

## Reste à faire

**Avant la soutenance :**

- [ ] Redémarrer le VPS/Coolify et refaire les contrôles de production (`/health`, `/health/ready`, `/docs`, `/metrics`).
- [x] Tester `docker compose` en local : services, seed MongoDB, réentraînement, API, streaming, interface logisticien et traces (voir le tableau ci-dessus).
- [ ] Appliquer les règles du pare-feu Hetzner et les labels Traefik décrits dans l'[ADR-0007](adr/0007-securiser-entrees-sorties-et-acces-donnee.md).
- [ ] Activer l'authentification à deux facteurs sur Coolify et GitHub.
- [ ] Tester la prédiction en production avec une clé `user` (réponse attendue : `"decision":"oui"`, probabilité ≈ 0,93).
- [ ] Planifier un rappel avant l'expiration des clés d'API (90 jours).

**Bonus / améliorations :**

- [ ] Brancher la collecte Loki/Alloy, le Pushgateway Prometheus et la vérité terrain `actual_express_eligible` pour compléter les ADR [0009](adr/0009-traces-distribuees.md), [0010](adr/0010-logs-structures.md) et [0011](adr/0011-performance-modele.md).
- [ ] Mettre en œuvre l'[ADR-0013](adr/0013-donnees-personnelles-rgpd.md) : job de purge, politique de confidentialité, registre, procédure de droits, DPA Hetzner, chiffrement au repos.
- [ ] Renseigner `MONGO_IMAGE` avec l'image Docker fournie par l'intervenant si elle est exigée.
- [ ] Déployer Airflow (ou un planificateur équivalent) si la planification réelle du réentraînement est attendue.
- [ ] Mettre à jour les actions GitHub vers des versions basées sur Node 24 (avertissement de dépréciation de Node 20).
- [ ] Ajouter une analyse de vulnérabilités de l'image Docker dans la CI.
