# ADR-0009 — Comment tracer les requêtes de bout en bout

**Status :** Accepté — implémenté (instrumentation optionnelle)
**Date :** 10/12/2026 (séance 7)

## Contexte

L'API d'éligibilité à la livraison express est une chaîne de plusieurs composants :

1. le client appelle l'API FastAPI via Traefik/Coolify ;
2. l'API lit et écrit les commandes et les prédictions dans PostgreSQL (ADR-0001) ;
3. l'API publie un `OrderEvent` dans RabbitMQ (séance 6) ;
4. l'interface logisticien consomme cet événement ;
5. le pipeline d'orchestration lit MongoDB (ADR-0006), réentraîne le modèle et produit de
   nouveaux artefacts.

Les métriques Prometheus (ADR-0008) indiquent **combien** de requêtes arrivent et **combien de
temps** elles prennent, et les logs (ADR-0010) racontent **ce qui s'est passé** sur un composant.
En revanche, aucun identifiant ne permet aujourd'hui de relier une requête HTTP à ses accès
PostgreSQL, à sa publication RabbitMQ et au traitement qui a suivi. En cas de lenteur ou
d'erreur, il faut recoller les lignes de logs à la main, ce qui devient impossible dès que
plusieurs instances tournent.

Contraintes :

- pas de service SaaS payant et pas de données personnelles envoyées à un tiers ;
- surcoût CPU/mémoire inférieur à 5 % ;
- l'API doit continuer à fonctionner si le collecteur de traces est indisponible ;
- aucune clé d'API, aucun corps de requête et aucune donnée directement identifiante dans les
  traces.

## Options considérées

| Option | Avantage | Inconvénient |
|---|---|---|
| A. Pas de tracing, uniquement métriques + logs | Aucune dépendance, déjà en place | Aucune corrélation entre les composants ; diagnostic manuel |
| B. **OpenTelemetry + export OTLP vers Grafana Tempo** | Standard ouvert, indépendant du fournisseur, instrumentation FastAPI/PostgreSQL/MongoDB, stockage objet Hetzner | Un service de plus (Tempo/Alloy) et un peu de configuration |
| C. Jaeger « all-in-one » | Interface simple, déploiement rapide | Pensé pour le développement ; stockage et rétention limités en production |
| D. APM SaaS (Datadog, New Relic, Dynatrace) | Tableaux de bord et traces clés en main | Coût récurrent, données envoyées à un tiers, dépendance forte |

## Décision

**Option B : OpenTelemetry comme standard d'instrumentation, export OTLP vers Grafana Tempo,
avec Alloy comme collecteur dans le réseau Docker.**

### Périmètre des traces

Une trace doit couvrir au minimum :

- le span serveur HTTP créé par FastAPI (`http.route`, méthode, statut, durée) ;
- les spans PostgreSQL (`psycopg`) pour `save_order`, `get_order`, `save_prediction` et
  `get_prediction` ;
- les spans RabbitMQ pour la publication d'un `OrderEvent` et sa consommation par l'interface
  logisticien ;
- les spans MongoDB du pipeline d'entraînement (`find`, `replace_one`) ;
- un span racine pour chaque exécution du DAG de réentraînement.

### Collecte et stockage

- L'API et les workers exportent en **OTLP/HTTP** vers Grafana Alloy, sur le réseau Docker
  interne (`http://alloy:4318`), jamais exposé sur Internet.
- Alloy transfère vers **Grafana Tempo** ; Tempo stocke les blocs dans **Hetzner Object Storage**
  (compatible S3), déjà utilisé pour les sauvegardes (ADR-0004).
- Rétention : **7 jours** de traces. Les métriques et les logs gardent leurs rétentions propres
  (ADR-0008 et ADR-0010).

### Règles de nommage et attributs

Attributs communs à tous les spans :

| Attribut | Exemple | Rôle |
|---|---|---|
| `service.name` | `eligibilite-livraison-express` | Service émetteur |
| `service.version` | `1.2.0` | Version déployée |
| `deployment.environment` | `prod` / `test` | Environnement |
| `trace_id`, `span_id` | générés par OpenTelemetry | Corrélation avec les logs |

Attributs spécifiques :

- HTTP : `http.request.method`, `http.route` (gabarit `/v1/predictions/{order_id}`, pas l'URL
  brute), `http.response.status_code` ;
- PostgreSQL : `db.system=postgresql`, `db.operation.name`, sans paramètres SQL ;
- MongoDB : `db.system=mongodb`, `db.collection.name` ;
- RabbitMQ : `messaging.system=rabbitmq`, `messaging.destination.name=delivery_orders` ;
- modèle : `model.version`, `model.decision` (`oui`/`non`).

**Interdits dans les traces :** en-tête `X-API-Key`, corps de requête/réponse, adresse e-mail,
nom, adresse postale, ainsi que l'`order_id` en clair lorsque le client fournit son propre
identifiant. On utilise au besoin un identifiant pseudonymisé ou un hash tronqué.

### Échantillonnage et résilience

- Développement et test : **100 %** des traces.
- Production : échantillonnage parent-based à **10 %**, plus **100 %** des requêtes en erreur
  (`http.response.status_code >= 500`) pour ne pas rater les incidents.
- L'exporteur est configuré en mode batch avec une file bornée : si Alloy/Tempo est
  indisponible, les spans sont perdus après la file, **sans bloquer la requête**.
- Le `trace_id` est injecté dans chaque ligne de log JSON (ADR-0010), ce qui permet de passer
  d'un log à la trace complète.

### Mise en œuvre

1. Ajouter les dépendances `opentelemetry-distro`, `opentelemetry-exporter-otlp` et les
   instrumentations FastAPI, psycopg, pymongo et pika.
2. Créer `app/telemetry.py` : configuration du `TracerProvider`, de l'exporteur OTLP, du
   sampler et des resource attributes.
3. Instrumenter `app/main.py`, `streaming/consumer.py`, `streaming/logistician_ui.py` et
   `orchestration/retrain_pipeline.py`.
4. Ajouter les services `alloy` et `tempo` dans un profil `observability` de
   `docker-compose.prod.yml` (pour ne pas alourdir le démarrage par défaut).
5. Ajouter un test qui vérifie qu'une requête produit un `traceparent` et qu'aucune clé d'API
   n'apparaît dans les spans.

**État d'implémentation :** instrumentation **implémentée** dans `app/telemetry.py` et activée
par `OTEL_EXPORTER_OTLP_ENDPOINT` (désactivée par défaut, aucun export réseau sans collecteur).
FastAPI, PostgreSQL, MongoDB et RabbitMQ sont instrumentés. La stack
`docker-compose.observability.yml` fournit Grafana LGTM pour la démonstration locale. Le
déploiement Tempo/Object Storage en production reste une opération d'infrastructure.

## Conséquences

- Un service supplémentaire (Tempo/Alloy) à surveiller, mais il reste dans le réseau Docker et
  n'ajoute pas de coût de licence (ADR-0012).
- Le stockage des traces est faible (7 jours, échantillonné à 10 %) et mutualisé avec l'Object
  Storage existant.
- Le diagnostic d'un incident devient direct : une requête lente se décompose en temps HTTP,
  temps PostgreSQL, temps RabbitMQ et temps de traitement du consommateur.
- Les traces ne contiennent aucune donnée personnelle directement identifiante ; la
  pseudonymisation de `order_id` est obligatoire si le client fournit son propre identifiant.
- Si Tempo est arrêté, l'API continue de servir : seule la collecte des traces est perdue.
