# ADR-0011 — Comment surveiller la performance du modèle en production

**Status :** Accepté — implémenté (job batch ; vérité terrain à brancher)
**Date :** 10/12/2026 (séance 7)

## Contexte

Le modèle de régression logistique est entraîné hors ligne (`training/train.py`) et ses
métriques sont figées dans la **model card** (`artifacts/model_card.json`) et dans **MLflow**
(ROC-AUC, accuracy, precision, recall, F1). Le pipeline de réentraînement
(`orchestration/retrain_pipeline.py`) refuse de promouvoir un modèle dont le ROC-AUC est
inférieur à 0,70 (ADR-0006).

En production, les métriques Prometheus actuelles (ADR-0008) décrivent le **trafic** et la
**latence**, pas la **qualité des prédictions**. Or cette qualité peut se dégrader sans que les
requêtes échouent :

- dérive des données (nouvelles zones de livraison, paniers plus lourds, hausse du carburant,
  saisonnalité) ;
- dérive du concept (les règles de livraison express changent) ;
- changement de comportement des clients (plus de commandes premium, moins de stock) ;
- modèle qui vieillit entre deux réentraînements.

La vérité terrain (la commande a-t-elle réellement été livrée dans la journée ?) n'est pas
disponible immédiatement : il faut attendre la fin de la journée, voire la consolidation par
l'ERP. Une surveillance uniquement temps réel est donc insuffisante ; il faut une évaluation
différée.

Contraintes :

- pas de plateforme MLOps SaaS payante ;
- pas de données personnelles dans les métriques ;
- un seul VPS, donc un traitement par lot léger ;
- le réentraînement est déjà orchestré par Airflow (ADR-0006).

## Options considérées

| Option | Avantage | Inconvénient |
|---|---|---|
| A. Ne rien faire de plus | Aucun coût | Dérive invisible ; le modèle peut se dégrader silencieusement |
| B. **Dérive des données + évaluation différée + métriques Prometheus/Grafana** | Standard, léger, réutilise PostgreSQL et Airflow, alerte avant la panne | Demande de collecter la vérité terrain et d'écrire un job de monitoring |
| C. Plateforme MLOps complète (Arize, WhyLabs, Datadog ML, Vertex) | Fonctions avancées, tableaux de bord prêts | Coût, données envoyées à un tiers, complexité pour un seul modèle |
| D. Réentraîner tous les jours sans mesurer | Simple | Réentraînement inutile, risque de régresser, aucun diagnostic |

## Décision

**Option B : un job quotidien de monitoring de la dérive et de la performance, avec des
métriques exposées à Prometheus et des alertes Grafana.**

### Données utilisées

- **Entrées** : les features stockées dans PostgreSQL (`orders.features`) et les prédictions
  (`predictions`), déjà collectées par l'API.
- **Vérité terrain** : un champ `actual_express_eligible` (ou `delivered_in_day`) à ajouter à
  la table `predictions` ou à importer depuis l'ERP/logisticien. Tant qu'il est absent, seules
  les métriques de dérive et de volume sont calculées ; l'évaluation de performance est
  marquée `label_coverage = 0`.
- **Référence** : les statistiques du jeu d'entraînement et les métriques de la model card
  (`model_card.json`) servent de baseline.

### Traitement quotidien

Un DAG Airflow `monitor_model_performance`, séparé du DAG de réentraînement, exécute :

1. **Extraction** des 30 derniers jours de commandes et prédictions.
2. **Contrôle qualité** : taux de valeurs manquantes, bornes, volumes, doublons.
3. **Dérive des données** :
   - PSI (*Population Stability Index*) pour les variables numériques ;
   - khi-deux et variation de proportions pour les variables catégorielles ;
   - comparaison à la distribution de référence.
4. **Performance supervisée** (si la vérité terrain est disponible) :
   - ROC-AUC, PR-AUC, precision, recall, F1, matrice de confusion ;
   - calibration (score de Brier) ;
   - comparaison à la model card et au run MLflow de référence.
5. **Indicateurs métier** : taux de `oui`, taux de correction par le logisticien, latence
   moyenne, couverture des labels.

### Métriques exposées

| Métrique | Type | Contenu |
|---|---|---|
| `delivery_model_roc_auc` | jauge | ROC-AUC sur la fenêtre évaluée |
| `delivery_model_drift_psi_max` | jauge | PSI maximal observé |
| `delivery_model_drift_features` | jauge | Nombre de features au-dessus du seuil |
| `delivery_model_label_coverage` | jauge | Part de prédictions avec vérité terrain |
| `delivery_model_express_rate` | jauge | Part de décisions `oui` |
| `delivery_model_override_rate` | jauge | Part de décisions corrigées par le logisticien |
| `delivery_model_last_evaluation_timestamp` | jauge | Date du dernier calcul réussi |

Les métriques sont poussées vers Prometheus via un **Pushgateway** (ou un petit exporter
dédié), puis affichées dans Grafana. Les rapports détaillés (PSI par feature, matrice de
confusion) sont stockés dans Hetzner Object Storage, avec une rétention de 13 mois.

### Seuils d'alerte

| Alerte | Seuil | Action |
|---|---|---|
| Dérive modérée | PSI max > 0,10 | Surveillance renforcée |
| Dérive critique | PSI max > 0,25 | Revoir les données et envisager un réentraînement |
| Baisse de performance | ROC-AUC < baseline − 0,05 | Réentraîner et comparer |
| Couverture des labels faible | < 70 % | Corriger la collecte de vérité terrain |
| Dérive du taux de `oui` | écart > 10 % sur 7 jours | Vérifier les règles métier et le modèle |
| Modèle absent | `delivery_model_loaded == 0` > 2 min | Alerte infrastructure (ADR-0008) |

### Réaction et réentraînement

- Si une alerte critique persiste **et** que le volume de commandes labellisées est suffisant
  (≥ 200, seuil du pipeline), le DAG `retrain_express_delivery_model` est déclenché.
- Le pipeline applique déjà le garde-fou **ROC-AUC ≥ 0,70** avant de publier les artefacts.
- Le nouveau modèle est validé en **shadow** (ADR-0005) avant de remplacer le modèle en
  production ; aucune bascule automatique sans revue humaine.
- Le modèle promu est versionné dans l'image Docker (ADR-0002) et `delivery_model_info` expose
  sa version.

### Mise en œuvre

1. Ajouter `monitoring/` avec le calcul PSI/khi-deux et l'évaluation (bibliothèque `evidently`
   ou implémentation légère).
2. Ajouter `actual_express_eligible` au schéma `predictions` (ou une table `outcomes`).
3. Créer le DAG `orchestration/dags/monitor_model_performance.py`.
4. Ajouter `pushgateway` au profil `observability` et les tableaux de bord Grafana.
5. Ajouter des tests sur le calcul des métriques et sur l'absence de PII.

**État d'implémentation :** le calcul de dérive et d'évaluation est **implémenté** dans
`monitoring/` (PSI numérique et catégoriel, ROC-AUC, Brier, couverture des labels) avec une
CLI `python -m monitoring.report` et le DAG
`orchestration/dags/monitor_model_performance.py`. La collecte de la vérité terrain
(`actual_express_eligible`) et l'envoi vers un Pushgateway restent à brancher sur
l'infrastructure.

## Conséquences

- Le modèle n'est plus une boîte noire : on sait s'il dérive, et on peut décider de réentraîner
  sur des faits plutôt que par calendrier.
- La collecte de la vérité terrain devient un prérequis : sans elle, on surveille la dérive des
  entrées, pas la qualité réelle des décisions.
- Le job quotidien est léger (30 jours de données, quelques milliers de lignes) et s'exécute
  sur le VPS existant.
- Les métriques sont agrégées et ne contiennent aucune donnée personnelle (ADR-0013).
- Les alertes peuvent générer du bruit au démarrage ; les seuils seront ajustés après quelques
  semaines d'observation.
- Cette ADR complète l'ADR-0008 (métriques applicatives) sans la remplacer.
