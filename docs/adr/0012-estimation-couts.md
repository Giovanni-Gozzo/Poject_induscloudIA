# ADR-0012 — Combien coûte l'exploitation et comment maîtriser le budget

**Status :** Accepté
**Date :** 10/12/2026 (séance 8)

## Contexte

L'application est déployée sur un **VPS Hetzner** piloté par **Coolify** (ADR-0003 et
ADR-0004). Le serveur héberge :

- le reverse proxy Traefik et Coolify ;
- l'API FastAPI (deux conteneurs : API et interface logisticien) ;
- PostgreSQL (commandes et prédictions, ADR-0001) ;
- MongoDB (base analytique d'entraînement, ADR-0006) ;
- RabbitMQ (streaming, séance 6) ;
- les sauvegardes et, à terme, les services d'observabilité (Tempo, Loki, Grafana).

Le projet doit rester **économiquement crédible** : le budget est celui d'un projet de cours,
sans engagement long, tout en restant capable de servir une vraie API en production. Il faut
donc distinguer les coûts fixes (serveur, stockage, nom de domaine) des coûts variables
(trafic, stockage supplémentaire) et le coût humain d'exploitation.

Les prix ci-dessous sont les **prix publics Hetzner constatés le 10/12/2026**, hors TVA, et
peuvent évoluer. Ils sont donnés à titre d'estimation ; la facture réelle fait foi. Certaines
tailles peuvent être momentanément indisponibles dans une région : le prix et la disponibilité
sont à vérifier dans la console Hetzner au moment de la commande.

## Options considérées

| Option | Avantage | Inconvénient | Ordre de grandeur mensuel |
|---|---|---|---|
| A. Tout managé (PaaS + PostgreSQL managé + MongoDB Atlas + RabbitMQ cloud) | Peu d'exploitation, haute disponibilité | Coût élevé, dépendance à plusieurs fournisseurs, données dispersées | 50 à 150 € HT |
| B. **Tout auto-hébergé sur un VPS Hetzner + Coolify** | Coût minimal, maîtrise des données, un seul fournisseur | C'est nous qui maintenons le serveur, les bases et les sauvegardes | **15 à 19 € HT** |
| C. Hyperscaler (ECS/Fargate + RDS + DocumentDB + Amazon MQ) | Services managés, scalabilité | Facturation complexe, coût et egress élevés | > 200 € HT |
| D. Hybride : VPS pour l'API + base managée | Moins de sauvegardes à gérer | Deux fournisseurs, coût intermédiaire | 30 à 60 € HT |

## Décision

**Option B : conserver l'auto-hébergement sur un VPS Hetzner avec Coolify.**

C'est l'option qui offre le meilleur rapport coût/maîtrise pour un projet à faible trafic. Elle
supprime les coûts de licence (Coolify, PostgreSQL, MongoDB, RabbitMQ et Let's Encrypt sont
gratuits ou open source) et garde les données dans l'UE.

### Scénario de référence

Hypothèses :

- un seul serveur, sauvegardes quotidiennes Hetzner (7 slots) ;
- une adresse IPv4 publique, IPv6 gratuite ;
- 1 To d'Object Storage pour les sauvegardes PostgreSQL et les rapports de monitoring ;
- un nom de domaine à environ **12 € HT/an**, soit 1,00 €/mois ;
- GitHub Actions, GHCR, Coolify et Let's Encrypt dans les offres gratuites ;
- pas de GPU, pas de load balancer, pas de base managée.

| Poste | Scénario minimal (CX23) | Scénario recommandé (CX33) |
|---|---|---|
| Serveur (2 vCPU / 4 Go / 40 Go NVMe) | 5,99 € | — |
| Serveur (4 vCPU / 8 Go / 80 Go NVMe) | — | 8,99 € |
| Adresse IPv4 publique | 0,50 € | 0,50 € |
| Sauvegardes Hetzner (20 % du serveur) | 1,20 € | 1,80 € |
| Object Storage 1 To (stockage + 1 To d'egress) | 6,49 € | 6,49 € |
| Nom de domaine (lissé au mois) | 1,00 € | 1,00 € |
| **Total hors TVA** | **15,18 €/mois** | **18,78 €/mois** |
| **Total TTC (TVA 20 %)** | **18,22 €/mois** | **22,54 €/mois** |
| **Total annuel hors TVA** | **182,16 €** | **225,36 €** |

Le scénario **CX33** est retenu comme référence : 8 Go de RAM laissent de la marge pour
Coolify, PostgreSQL, MongoDB, RabbitMQ et les services d'observabilité. Le CX23 reste le
minimum viable si la charge est très faible.

À titre de comparaison, le même besoin en PaaS managé (deux services + base PostgreSQL +
MongoDB + broker) coûte généralement **50 à 150 € HT/mois**, et un montage hyperscaler
équivalent dépasse facilement **200 € HT/mois**.

### Coûts variables et cas de croissance

| Élément | Prix indicatif | Quand il s'applique |
|---|---|---|
| Trafic supplémentaire | au-delà de 20 To/mois inclus | pics ou téléchargements massifs |
| Stockage Object Storage supplémentaire | facturé au To-heure au-delà de 1 To | historisation longue des rapports |
| Snapshots | 0,0143 €/Go/mois | sauvegardes ponctuelles avant migration |
| Serveur de croissance (CPX42, 8 vCPU / 16 Go) | 59,49 € HT/mois + options | si CPU/RAM saturés ou trafic > 1 M req/mois |

Un scénario de croissance avec CPX42, IPv4, sauvegardes (20 %), Object Storage et domaine
revient à environ **79,38 € HT/mois** (95,26 € TTC). Il ne se justifie qu'après mesure : le
passage à ce niveau doit être déclenché par les métriques (ADR-0008), pas par anticipation.

### Règles de gestion

- **Budget de référence : 25 € HT/mois** (marge au-dessus des 18,78 € du scénario CX33).
- Activer les **alertes de facturation Hetzner** à 25 € et 40 €.
- Vérifier la facture chaque mois et rapprocher les lignes des services réellement utilisés.
- Revoir le dimensionnement **chaque trimestre** et après chaque pic de trafic.
- Ne pas activer de load balancer ni d'auto-scaling tant que le trafic reste sous
  1 M requêtes/mois : le coût ne serait pas justifié (YAGNI).
- Les services d'observabilité (Tempo, Loki, Grafana) restent dans le même VPS et stockent
  leurs données dans l'Object Storage existant ; ils n'ajoutent pas de licence.
- Le coût humain (mises à jour, sauvegardes, incidents) n'est pas monétisé ici : prévoir
  environ **2 à 4 heures par mois** d'exploitation.

### Seuils de passage à l'échelle

Passer à un serveur supérieur ou séparer les bases si :

- CPU ou RAM > 70 % de façon durable (15 minutes) ;
- plus de 1 M requêtes/mois ou plus de 50 req/s en pointe ;
- base PostgreSQL > 80 Go ou temps de requête p95 > 500 ms ;
- Object Storage > 1 To ou coût mensuel > 25 € HT.

## Conséquences

- Le coût d'infrastructure reste **inférieur à 20 € HT/mois** dans le scénario de référence,
  soit moins de 0,00002 € par prédiction à 1 M prédictions/mois.
- La maîtrise du coût vient de la simplicité : un seul serveur, pas de service managé, pas de
  licence. En contrepartie, l'équipe assure les sauvegardes, les mises à jour et la supervision.
- Les prix Hetzner peuvent augmenter ; la revue trimestrielle et les alertes de facturation
  permettent de réagir.
- Les données restent dans l'UE, ce qui facilite aussi la conformité RGPD (ADR-0013).
- Ce budget n'inclut pas un éventuel nom de domaine premium, un certificat payant, un service
  d'e-mail transactionnel ou une astreinte 24/7.
