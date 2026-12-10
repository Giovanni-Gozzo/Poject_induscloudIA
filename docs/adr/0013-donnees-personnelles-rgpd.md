# ADR-0013 — Quelles données personnelles et comment les protéger (RGPD)

**Status :** Accepté
**Date :** 10/12/2026 (séance 8)

## Contexte

L'API prédit si une commande peut être livrée en express dans la journée. Même si le modèle
n'utilise **aucun nom, aucune adresse et aucun moyen de contact**, le système manipule des
identifiants de commande et des données opérationnelles qui peuvent être reliés à une personne
(le client qui a passé la commande). Le RGPD s'applique donc dès que ces données concernent une
personne physique.

Le système actuel comporte :

- `POST /v1/orders` et `POST /v1/predictions` : collecte des features et calcul de la décision ;
- PostgreSQL : commandes (`orders`) et prédictions (`predictions`) ;
- RabbitMQ : événements `OrderEvent` consommés par l'interface logisticien ;
- MongoDB : base analytique utilisée pour le réentraînement (ADR-0006) ;
- logs stdout et métriques Prometheus (ADR-0008, ADR-0010) ;
- sauvegardes Hetzner et Object Storage (ADR-0004, ADR-0012).

Il faut identifier les données personnelles, fixer une base légale, une durée de conservation,
les mesures de sécurité et les droits des personnes. Le présent document tient lieu de
**registre simplifié** pour le projet.

## Données personnelles identifiées

| Donnée | Où | Nature | Finalité | Base légale | Durée proposée |
|---|---|---|---|---|---|
| `order_id` | PostgreSQL, MongoDB, RabbitMQ, logs | Identifiant pseudonyme ; peut être l'identifiant de commande du client | Relier une commande à sa prédiction et à sa livraison | Exécution du contrat (art. 6.1.b) | 90 jours en base opérationnelle, puis anonymisation |
| Features de la commande (`hour`, `day_of_week`, `weekend`, `distance_km`, `order_value_eur`, `weight_kg`, `stock_available`, `preparation_time_min`, `carrier_capacity`, `weather`, `delivery_zone`, `customer_type`) | PostgreSQL, MongoDB, RabbitMQ | Données opérationnelles ; indirectement identifiantes si reliées à une commande | Calculer l'éligibilité express et entraîner le modèle | Exécution du contrat / intérêt légitime (art. 6.1.b et 6.1.f) | 90 jours en base opérationnelle ; 13 mois en base analytique |
| `Prediction` (`express_eligible`, `decision`, `probability`, `model_version`, `predicted_at`, `latency_ms`) | PostgreSQL, RabbitMQ | Résultat de la prédiction, rattaché à `order_id` | Servir la décision, auditer le modèle, mesurer la performance | Exécution du contrat / intérêt légitime | 90 jours, puis agrégats anonymes 13 mois |
| Nom du client dans la clé d'API (`ApiKey.name`) | Variable d'environnement `API_KEYS` | Donnée professionnelle (nom du client ou du service) | Authentifier et tracer l'appelant | Intérêt légitime (sécurité) | Durée de vie de la clé + 90 jours |
| `sha256` de la clé, rôle, date d'expiration | Variable d'environnement | Empreinte non réversible, rôle | Authentification et contrôle d'accès | Intérêt légitime (sécurité) | Durée de vie de la clé + 90 jours |
| Logs applicatifs (`order_id`, route, statut, `decision`) | stdout, Docker, Loki (cible) | Données pseudonymes, pas de nom/adresse | Diagnostiquer les incidents, sécurité | Intérêt légitime (sécurité et exploitation) | 30 jours dans Loki, 7 jours en local |
| Traces (`trace_id`, route, `model.version`) | Tempo (cible) | Données techniques, pas d'identifiant direct | Diagnostiquer les performances | Intérêt légitime | 7 jours |
| Sauvegardes PostgreSQL/MongoDB | Hetzner Backups, Object Storage | Copie des données ci-dessus | Reprise après incident | Exécution du contrat / intérêt légitime | 30 jours (rotation) |

### Données absentes du système

Le système ne collecte **pas** : nom, prénom, adresse postale, e-mail, téléphone, date de
naissance, données bancaires, données de santé, opinions politiques, religion, orientation
sexuelle, données biométriques, ni aucune donnée sensible au sens de l'article 9 du RGPD.
Les champs sont validés par un contrat strict (`extra="forbid"`) : un champ inconnu est refusé.

## Base légale et principes

- **Exécution du contrat** pour calculer l'éligibilité et organiser la livraison.
- **Intérêt légitime** pour la sécurité (clés d'API, logs, prévention des abus) et
  l'amélioration du service (réentraînement), avec minimisation et durée limitée.
- **Pas de consentement** nécessaire : aucune prospection, aucun cookie publicitaire, aucun
  profilage marketing.
- **Pas de décision entièrement automatisée** produisant des effets juridiques : la prédiction
  est une aide à la décision ; le logisticien peut la corriger et préparer la livraison
  manuellement. Le système ne refuse pas une livraison de façon définitive.
- **Minimisation** : uniquement les features nécessaires au modèle, pas d'identité directe.
- **Limitation des finalités** : les données de production ne servent pas à la prospection.
- **Exactitude** : les features sont validées à l'entrée (bornes, énumérations) ; les
  corrections métier peuvent être réinjectées.
- **Limitation de conservation** : durées fixées ci-dessus, à mettre en œuvre par un job de
  purge (voir ci-dessous).
- **Intégrité et confidentialité** : mesures techniques et organisationnelles ci-dessous.
- **Responsabilité** : le responsable de traitement documente les choix dans cette ADR et le
  README.

## Mesures de sécurité déjà en place

- **Cloisonnement réseau** : PostgreSQL, MongoDB et RabbitMQ ne sont pas exposés sur Internet ;
  seul Traefik publie l'API (ADR-0007).
- **Authentification** : clé d'API par client, empreinte SHA-256 uniquement, rôle `user` ou
  `admin`, expiration, limitation de débit (ADR-0007).
- **Moindre privilège** : la lecture des commandes (`GET /v1/orders/{order_id}`) est réservée
  au rôle `admin` ; les autres routes exigent une clé `user`.
- **Validation des entrées** : schémas Pydantic stricts, champs inconnus refusés, pas de texte
  libre.
- **Protection des sorties** : format d'erreur unique, pas de trace Python renvoyée au client,
  `/docs` désactivé en production.
- **Conteneurs** : utilisateur non root, système de fichiers en lecture seule, `cap_drop: ALL`,
  `no-new-privileges` (ADR-0007).
- **Secrets** : variables d'environnement, jamais dans git ; `.env.example` sans valeur réelle ;
  clés d'API uniquement hachées.
- **Hébergement** : Hetzner en Allemagne (UE), sauvegardes et Object Storage dans l'UE
  (ADR-0004).
- **Métriques** : uniquement des compteurs, durées et versions de modèle ; aucune donnée
  personnelle (ADR-0008).
- **Logs** : pas de corps de requête, pas d'en-tête `X-API-Key`, pas de nom/adresse (ADR-0010).
- **Sauvegardes** : sauvegardes quotidiennes Hetzner et export PostgreSQL vers Object Storage
  (ADR-0012).

## Mesures à mettre en œuvre

1. **Job de purge** (Airflow ou cron) :
   - supprimer ou anonymiser les commandes et prédictions de plus de 90 jours en base
     opérationnelle ;
   - supprimer les données brutes MongoDB de plus de 13 mois et ne conserver que des agrégats ;
   - purger les logs au-delà de 30 jours (rétention Loki) et les traces au-delà de 7 jours.
2. **Colonne de vérité terrain** `actual_express_eligible` : la stocker sans identité directe,
   avec la même durée que la prédiction.
3. **Politique de confidentialité** publique : finalités, base légale, durées, destinataires,
   droits, contact.
4. **Procédure de demande de droits** : accès, rectification, effacement, opposition,
   portabilité ; vérifier l'identité ; répondre sous un mois ; documenter la demande.
5. **Registre des activités de traitement** : compléter le tableau ci-dessus avec les
   destinataires et les mesures de sécurité ; le conserver dans `docs/rgpd/`.
6. **Contrat de sous-traitance** avec Hetzner (DPA) et vérification des engagements UE ;
   GitHub/GHCR ne reçoit que du code et des images, pas de données personnelles.
7. **Chiffrement au repos** : activer le chiffrement des volumes/sauvegardes lorsque
   l'infrastructure le permet (LUKS ou chiffrement Object Storage) ; à défaut, documenter le
   risque et restreindre les accès.
8. **Revue des accès** : SSH par clé, 2FA sur Coolify et GitHub, comptes nominatifs, revue
   trimestrielle ; aucun compte partagé.
9. **Sensibilisation** : rappeler aux développeurs de ne jamais logger de données personnelles
   ni de secrets ; revue de code sur les nouveaux champs.
10. **Analyse d'impact (AIPD)** : à réévaluer si le système ajoute un profilage individuel, des
    données sensibles ou une décision automatisée à effet juridique. En l'état, une AIPD n'est
    pas requise, mais la décision doit être documentée.

## Destinataires et transferts

| Destinataire | Rôle | Données | Localisation |
|---|---|---|---|
| Hetzner | Hébergement du VPS, sauvegardes, Object Storage | Données de production et sauvegardes | Allemagne / UE |
| GitHub / GHCR | Code source et images Docker | Aucune donnée personnelle | UE / États-Unis (code uniquement) |
| Registrar du domaine | DNS | Aucune donnée client | UE |
| Équipe projet | Exploitation, support | Accès restreint aux données nécessaires | UE |

Aucun transfert de données personnelles hors UE n'est prévu. Si un outil SaaS (APM, e-mail,
support) était ajouté, il devrait être documenté ici et encadré par des clauses contractuelles
types.

## Droits des personnes

Les personnes concernées peuvent demander :

- l'accès à leurs données et une copie ;
- la rectification d'une donnée inexacte ;
- l'effacement (droit à l'oubli) lorsque la conservation n'est plus nécessaire ;
- la limitation ou l'opposition au traitement fondé sur l'intérêt légitime ;
- la portabilité des données fournies.

La demande passe par l'adresse de contact publiée dans la politique de confidentialité. Une
réponse est apportée sous un mois. En cas de désaccord, la personne peut saisir la CNIL.

## Conséquences

- Le système reste **pseudonyme par conception** : aucune identité directe n'est collectée,
  ce qui réduit fortement le risque.
- La durée de conservation doit être **automatisée** : sans job de purge, les durées de cette
  ADR ne sont que théoriques.
- La politique de confidentialité, le registre et la procédure de droits sont des livrables
  documentaires à produire avant une mise en production réelle.
- Le chiffrement au repos et la revue des accès sont des actions d'infrastructure, à vérifier
  lors de la revue trimestrielle.
- Toute nouvelle feature (adresse, e-mail, identifiant client direct) doit déclencher une mise
  à jour de cette ADR et, si nécessaire, une AIPD.
- Cette ADR est cohérente avec l'ADR-0007 (sécurité), l'ADR-0010 (logs sans données
  personnelles) et l'ADR-0012 (hébergement UE maîtrisé).
