# ADR-0010 — Comment collecter, structurer et conserver les logs

**Status :** Accepté — implémenté (collecte Loki à brancher)
**Date :** 10/12/2026 (séance 7)

## Contexte

L'API et les workers écrivent aujourd'hui leurs logs sur **stdout** avec le module `logging` de
Python (`logging.basicConfig(level=logging.INFO)`), et Docker/Coolify les capture. C'est
suffisant pour voir une erreur en direct, mais pas pour :

- rechercher un incident par `order_id`, route ou code de statut ;
- corréler une ligne de log avec une trace (ADR-0009) ;
- mesurer un taux d'erreur ou une latence à partir des logs ;
- appliquer une durée de conservation et garantir l'absence de données personnelles.

Les logs actuels sont en texte libre, sans format commun, et toutes les lignes ne contiennent
pas le contexte de la requête (méthode, route, statut, durée). La séance 7 demande une solution
de monitoring des **logs**, distincte des métriques et des traces.

Contraintes :

- pas de service SaaS payant, données dans l'UE ;
- les logs ne doivent contenir ni clé d'API, ni corps de requête, ni donnée personnelle ;
- conservation courte et coût maîtrisé ;
- l'application doit continuer à fonctionner si la collecte centralisée est indisponible.

## Options considérées

| Option | Avantage | Inconvénient |
|---|---|---|
| A. Logs stdout en texte, lus via `docker logs` | Aucune dépendance, existant | Pas de recherche, pas de rétention centralisée, pas de corrélation |
| B. **JSON structuré sur stdout + rotation Docker + Grafana Loki** | Standard, léger, recherche par champs, corrélation avec les traces, compatible Coolify | Un service de collecte (Alloy/Promtail) et Loki à héberger |
| C. Pile ELK (Elasticsearch, Logstash, Kibana) | Recherche et tableaux de bord très puissants | Lourde en RAM/CPU pour un seul VPS, coût et maintenance disproportionnés |
| D. Plateforme SaaS (Datadog, Papertrail, Logtail) | Mise en œuvre rapide | Coût récurrent et envoi des logs à un tiers |

## Décision

**Option B : logs JSON sur stdout, rotation locale par Docker, collecte par Grafana Alloy vers
Loki, consultation dans Grafana.**

### Format

Un **objet JSON par ligne**, avec au minimum :

| Champ | Exemple | Rôle |
|---|---|---|
| `timestamp` | `2026-12-10T14:32:01.123Z` | Horodatage UTC |
| `level` | `INFO` / `WARNING` / `ERROR` | Niveau |
| `service` | `eligibilite-livraison-express` | Service émetteur |
| `version` | `1.3.0` | Version déployée |
| `environment` | `prod` / `test` | Environnement |
| `event` | `http_request` / `order_predicted` / `model_loaded` | Type d'événement |
| `logger` | `app.main` | Logger Python |
| `message` | `Commande CMD-… prédite` | Message lisible |
| `request_id` | UUID | Identifiant de la requête HTTP |
| `trace_id`, `span_id` | hexadécimal | Corrélation avec ADR-0009 |
| `method`, `route`, `status`, `duration_ms` | `POST`, `/v1/predictions`, `200`, `42.7` | Requête HTTP |
| `order_id` | `CMD-3F9A1C02B7` | Identifiant pseudonyme de commande |
| `decision`, `model_version` | `oui`, `1.3.0` | Événement métier |
| `error.type` | `ValidationError` | Type d'erreur, sans traceback en production |

**Interdits :** en-tête `X-API-Key`, corps de requête et de réponse, nom, e-mail, adresse
postale, numéro de téléphone, données de paiement. Les traces Python complètes restent dans les
logs serveur (`logger.exception`) mais ne sont jamais renvoyées au client (ADR-0007).

### Collecte et rétention

- L'application écrit sur **stdout** ; Docker utilise le driver `json-file` avec
  `max-size: 10m` et `max-file: 3` pour éviter de remplir le disque.
- Grafana Alloy lit les logs des conteneurs et les pousse vers **Grafana Loki**.
- Loki conserve **30 jours** les logs applicatifs ; la rotation Docker locale garde les
  3 derniers fichiers en secours.
- Les logs de test et de développement restent en local (pas d'envoi vers Loki).

### Exploitation

Tableau de bord Grafana :

- taux de requêtes par route et par statut ;
- taux d'erreurs 5xx et 4xx ;
- latence p50/p95/p99 ;
- événements métier : commandes prédites, décisions `oui`/`non`, modèle chargé.

Alertes :

- plus de **1 %** de réponses 5xx sur 5 minutes ;
- p95 de latence supérieur à **1 s** sur 5 minutes ;
- aucune ligne `model_loaded` depuis plus de 5 minutes ;
- volume anormal de logs `ERROR` (seuil à ajuster).

### Mise en œuvre

1. Ajouter un formateur JSON (`python-json-logger` ou formateur maison) dans
   `app/logging_config.py`.
2. Ajouter un middleware de journalisation des requêtes (méthode, route gabarit, statut, durée,
   `request_id`) et propager `trace_id`/`span_id`.
3. Configurer `LOG_LEVEL` et `LOG_FORMAT=json` par variable d'environnement.
4. Ajouter `alloy` et `loki` dans le profil `observability` de `docker-compose.prod.yml`.
5. Ajouter un test qui vérifie le format JSON et l'absence de `X-API-Key` dans les logs.

**État d'implémentation :** le format JSON et le middleware de requête sont **implémentés**
(`app/logging_config.py` et `app/main.py`) ; `LOG_LEVEL` et `LOG_FORMAT` sont configurables par
variables d'environnement. La collecte Grafana Alloy/Loki et la rétention de 30 jours restent à
brancher sur l'infrastructure ; la stack `docker-compose.observability.yml` fournit Loki pour
la démonstration locale.

## Conséquences

- Les logs deviennent interrogeables par `order_id`, `route`, `status` ou `trace_id`, ce qui
  complète les métriques (ADR-0008) et les traces (ADR-0009).
- Le volume reste faible (une ligne par requête et par événement métier) et la rétention de
  30 jours limite le coût de stockage.
- Aucune donnée personnelle directement identifiante n'est journalisée ; l'`order_id` est
  pseudonyme et les corps de requête sont exclus.
- Loki/Alloy ajoutent un service à maintenir ; en cas d'arrêt, l'application continue d'écrire
  sur stdout et les logs restent disponibles via Docker/Coolify.
- Cette ADR est cohérente avec l'ADR-0007 (pas de secret dans les logs) et l'ADR-0013 (RGPD).
