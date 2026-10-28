# Framework / Harness — revue de maturité produit

Date : 28 octobre 2026. Revue locale des sources et contrats, avec corrections
ciblées et validations séquentielles. Ce rapport complète
`post-docker-stabilisation-2026-10-28.md`, sans transformer ses preuves historiques
en nouvelles validations du runtime.

## Conclusion et positionnement

Le Framework est un socle réutilisable avec de vrais contrats de cycle de vie,
sessions, extensions, persistance et déploiement contrôlé. Le Harness en est le
consommateur canonique : une application expérimentale qui permet déjà de travailler
réellement, pas seulement une démonstration statique. La maturité n'est cependant
pas uniforme. Un grand nombre de tests ne démontre ni une installation sans aide
sur une autre machine, ni une restauration complète, ni l'isolation d'utilisateurs
ayant des privilèges différents.

Positionnement professionnel défendable : **socle et application expérimentaux,
local-first, conçus pour la continuité et la modification contrôlée, avec une
intégration Linux démontrée et des frontières de confiance explicites**. Éviter
« prêt pour toute entreprise », « sandbox sécurisé », « compatible toutes plateformes »
ou « multi-utilisateur isolé » tant que les preuves correspondantes n'existent pas.

Local-first signifie serveur sur du matériel maîtrisé par son propriétaire,
pas interface limitée à ce poste. Le matériel pourrait être un serveur d'entreprise
avec plusieurs terminaux. Cela ne spécifie pas encore les droits, la propriété des
données ou le partage des fonctionnalités ; aucun chantier de comptes/SaaS n'est
engagé par cette revue.

## Carte transversale

| Domaine | Faits observés / points d'appui | Limites à conserver visibles |
| --- | --- | --- |
| Architecture | `Application` propriétaire du serveur ; runtimes de sessions explicites ; services applicatifs et services de session distincts. Contrats décrits dans les deux `AGENTS.md` et `docs/framework.md` du Framework. | Le Harness garde une conversation par défaut. Sessions concurrentes du Framework ne prouvent pas une séparation de sécurité entre utilisateurs. |
| Extensibilité | Déclarations de plugins/services/routes et bindings agent séparés ; fonctionnalités produit hors du Framework. | Un plugin chargé ou un exécuteur généraliste appartient au périmètre de confiance. Binding désactivé ne signifie pas service arrêté ou autorisation retirée à toute voie d'accès. |
| Persistance | Sessions canoniques, mutation atomique et écriture privée via `the_framework/utils/persistence.py` ; tests de points de commit et récupération. | Atomicité d'un fichier ≠ sauvegarde cohérente de tous les stores ; aucune garantie contre perte matérielle. |
| Cycle de vie | Contrats construction/import inertes, ownership, arrêt/reprise et échanges worker/serveur explicites ; tests dédiés. | Une panne de plugin n'a pas partout la même gravité : les dépendances critiques peuvent empêcher le démarrage. Ne pas promettre une conversation toujours disponible. |
| Déploiement | Image immutable identifiée par sha256 ; test isolé, sélection et activation séparés ; restauration image/options après échec d'une promotion. | Test sans réseau et sans génération ≠ acceptation des outils ou des services distants. Premier démarrage sans image saine de secours ; rollback de code ≠ rollback de données. |
| Sécurité | Authentification et contrôles Host/Origin ; accès remote explicite ; credentials séparés pour RPC hôte ; loopback par défaut du backend Docker. | Exécution Bash/Python avec droits réels du compte, pas sandbox hostile. RPC privé sans TLS, Docker/administrateur/image de confiance. La granularité des droits futurs reste à définir. |
| Distribution | Packaging Python et vérification wheel-only existants ; gate d'intégration Harness avec dépendances locales et SDK publié. | Un environnement local préparé ne représente pas un poste neuf. API Docker courante non disponible dans l'ancienne distribution publique citée dans les docs. |
| Exploitation | Diagnostics, contrôle des services, données et procédure de mise à jour documentés dans `docs/operations.md` ; limites Docker explicites. | Restauration complète depuis sauvegarde à démontrer. Dépendances de fonctionnalités et ressources externes doivent être inventoriées séparément. |
| Tests / livraison | Suites de contrats et tests d'implémentation séparés ; tests UI ; gate wheels réutilisable. | Aucune configuration CI suivie trouvée dans les deux dépôts lors de cette revue. Tests opt-in et ressources navigateur rendent le contexte d'exécution important. |
| Portabilité | Chemins et cibles hôte/backend distingués ; Docker Linux et desktop Ubuntu documentés. | macOS/Windows non validés ; services desktop, signaux/processus, dépendances natives et routage restent spécifiques. |
| Présentation | README, starter éditable, documentation d'architecture et preuves locales existantes. | Pour un tiers : privilégier un parcours court, reproductible et une démonstration de panne/reprise plutôt qu'une longue liste de capacités. |

## Corrections de cette ronde

### 1. Autorités HTTP ambiguës dans le starter

`starter/security.py` refusait une valeur Host/Origin incorrecte mais ne rejetait
pas explicitement les en-têtes répétés. Il refuse désormais Host absent/dupliqué
et Origin dupliqué avant la vérification des credentials, sur HTTP et handshake.
Les nouveaux cas testent les valeurs contradictoires **et** les duplications
identiques. C'est un durcissement cohérent avec le consommateur Harness, pas la
preuve d'une exploitation observée ni un audit exhaustif de la pile HTTP.

### 2. Validation précoce de l'origin de déploiement

`BackendRuntime` consultait le nom d'hôte mais pas `urlsplit(...).port`, qui est
l'opération déclenchant le rejet de ports malformés/hors plage. Il rejetait aussi
insuffisamment credentials vides et caractères d'espacement/contrôle. Ces valeurs
sont maintenant refusées à la construction ; HTTP(s) et IPv6 normaux restent
couverts par les tests. La validation échoue avant le lancement du backend.

### 3. Gate wheel plus léger

Le gate installait `pytest-asyncio` alors qu'aucun test sélectionné ni fixture
copiée ne l'utilise. Cette dépendance superflue a été retirée plutôt que d'ajouter
une configuration uniquement pour masquer son avertissement de scope implicite.
Le gate complet repasse sans ce plugin dans un nouveau virtualenv.

### 4. Documentation honnête et récupération

- README Harness : état expérimental, sens de local-first et absence de contrat
  actuel d'isolation entre utilisateurs explicités dès l'introduction.
- `docs/operations.md` : checklist de sauvegarde/restauration, writers arrêtés,
  roots réels, secrets, ressources externes, compatibilité de schéma et risque
  d'effets dupliqués si un clone restauré démarre en parallèle.
- La checklist ne prétend pas qu'un exercice complet de restauration a eu lieu.
- `tests/README.md` : suppression de la mention périmée « Pynteract 1.2.0 reste
  candidat » ; distinction entre version publiée et octets du checkout actuel,
  avec renvoi au bilan de release du 27 octobre.

Ces modifications sont **dans les worktrees**, pas activées dans le serveur.
Les changements préexistants de la ronde de stabilisation restent distincts ;
les fichiers de maintenance indépendants `the_harness/environment.py` et
`tests/general/test_environment.py` sont préservés par contrôle d'empreintes.
Aucun commit, push, publication, déploiement, redémarrage ni changement OS dans
cette ronde.

## Utiliser le système n'est pas l'administrer

Précision de Baptiste pendant la revue : une entreprise pourrait réserver à des
sessions administratives la modification du backend, des outils et des interfaces
exposés selon les besoins et profils. Des sessions d'usage permettraient aux
utilisateurs non spécialistes d'employer les fonctions prévues sans disposer d'un
agent libre de modifier l'architecture commune. C'est une direction à clarifier,
pas une spécification de rôles déjà acceptée.

Questions à résoudre avant ce chantier :

- Quelle identité porte quels droits, et comment une session obtient-elle un
  contexte d'administration ? Un administrateur doit-il pouvoir utiliser une
  session ordinaire sans lui déléguer tous ses pouvoirs ?
- Quelles modifications touchent seulement la session, un profil, une interface
  ou l'installation partagée ? Qui valide/active les changements communs ?
- Qui peut lire/modifier conversations, mémoire, fichiers, tâches et secrets ?
  Quels services sont partagés, et quelles données sont privées ?
- Quels droits sont disponibles pour chaque outil, service, exécuteur et agent
  délégué ? Quels accès directs aux routes ou fichiers subsistent ?
- Quels contrôles et preuves faut-il pour changements sensibles, délégation,
  révocation, audit et retour à une version saine ?

Conséquence technique proposée, **à concevoir et vérifier** : un prompt restrictif
ou un binding masqué ne suffit pas si un terminal généraliste dispose des droits
d'écriture sur le backend ou de ses credentials. La limite devra être imposée par
les contrôles serveur et les ressources réellement accessibles à l'exécution,
pas seulement par la coopération de l'agent. Cela ne commande pas aujourd'hui
une matrice RBAC, des comptes ou une nouvelle abstraction Framework. Ne pas
présenter le modèle actuel de confiance opérateur comme cette isolation future.

Piste explicitement proposée ensuite par Baptiste : conserver Bash/Python dans
un conteneur d'exécution propre à une session utilisateur. Docker fournit une
part importante des mécanismes d'isolation et de quotas ; le choix conteneur par
session ou par utilisateur reste ouvert. Cette piste ne demande pas nécessairement
un backend complet par session. Les montages, réseaux, ressources et credentials
accessibles doivent préserver la frontière ; ni le socket Docker ni les secrets
d'administration ne doivent la contourner. L'autorisation des API communes reste
un sujet distinct de l'isolation de l'exécuteur. Aucun provisionnement de tels
conteneurs n'est implémenté par cette ronde.

## Vérifications de cette ronde

Contrôles lourds exécutés séquentiellement sur l'hôte, sans activation runtime :

| Contrôle | Résultat |
| --- | --- |
| Framework ciblé : starter sécurité, superviseur, starter, CLI deployment | **89 passed**, avertissement Starlette/AnyIO préexistant |
| Framework complet : `uv run pytest -q tests/general tests/agentic` | **1292 passed, 6 skipped, 1 warning**, 151,44 s |
| Harness complet : `uv run pytest -q` | **501 passed, 3 skipped**, 292,59 s |
| Gate `python3 scripts/check-wheel-integration.py`, après retrait du plugin inutile | **45 + 50 passed**, 55 packages compatibles, imports dans le nouveau virtualenv |
| `npm test` Harness | **103 passed**, aucun échec/skip |
| `npm run build` Harness | Réussi, sans publication ; avertissement de taille de chunk Vite |
| Ruff `--select F`, quatre fichiers Framework du lot et script gate Harness | OK |
| `git diff --check`, deux dépôts ; empreintes des deux fichiers indépendants | OK |

La première tentative Framework avait donné **1284 passed, 8 failed, 6 skipped** :
les huit échecs signalaient tous le binaire Chromium headless 1243 absent du chemin
imposé par `PLAYWRIGHT_BROWSERS_PATH`. La révision était déjà dans le cache standard
hôte. La suite complète repasse avec
`PLAYWRIGHT_BROWSERS_PATH=/home/baptiste/.cache/ms-playwright`, limité à la commande ;
aucune installation ni configuration permanente modifiée. Le même override est
utilisé pour Harness ; les deux dépôts peuvent demander des révisions différentes.
Les tests opt-in non exécutés restent hors de la preuve.

Le gate a créé `/tmp/hw-qcj5v9yu` : quatre wheels candidats locaux (Modict,
Pynteract, Framework, Harness), SDK publié 0.5.9, bootstrap du starter et tests hors
checkouts. L'exécution initiale passait aussi (45 + 50 tests) mais chargeait le
plugin asyncio inutile. Ce n'est pas un nouveau test de la pile PyPI seule ni
une installation OS neuve. Les wheels, données temporaires et rapports JUnit sont
retenus dans ces espaces de test selon le contrat du gate.

Le build UI signale un chunk JS de 786,03 kB minifié (243,74 kB gzip), au-dessus
du seuil indicatif Vite de 500 kB. Aucun défaut de latence n'en est déduit : un
éventuel découpage doit suivre une mesure sur les clients cibles, pas un simple
relèvement du seuil pour faire disparaître l'avertissement.

Les logs de tests sont locaux sous `/tmp/product-audit-*` ; ils ne sont ni des
preuves de publication ni des tests du déploiement actif.

## Priorités proportionnées

1. **Avant de confier une autre installation à un tiers** : gate reproductible
   depuis wheels installés, prérequis explicites, environnement navigateur connu,
   puis exercice d'installation et de restauration sur un environnement distinct.
   Réutiliser `scripts/check-wheel-integration.py` plutôt que créer un second gate.
   Automatiser ensuite les contrôles utiles en CI ; ne pas inventer un provider
   ou publier des credentials pour satisfaire une case « CI ».
2. **Avant une nouvelle évolution de schéma/déploiement** : sauvegarde privée
   cohérente, compatibilité explicitée et exercice de restauration autorisé.
   Les migrations restent un choix applicatif explicite, pas un mécanisme implicite
   ajouté au démarrage pour ce rapport.
3. **Pour une présentation professionnelle** : exemple minimal installé hors
   checkout + démo courte du Harness, d'un outil ajouté, puis d'une panne/reprise.
   Expliquer responsabilités Framework/Harness et limites avec les résultats de
   tests, sans transformer leur nombre en garantie de sécurité.
4. **Avant des utilisateurs de confiance différente** : cadrer usage vs
   administration, données et délégation, puis définir les invariants vérifiables
   et seulement ensuite l'implémentation. Aucun besoin d'engager ce chantier pour
   consolider l'installation personnelle actuelle.
5. **Selon besoin réel de distribution** : matrice OS et fonctionnalités supportées,
   validation dans chaque environnement cible ; ne pas annoncer une compatibilité
   par déduction de la seule présence de Python/Docker.

Cette revue est transversale mais non exhaustive : pas de pentest externe,
profilage prolongé, test de charge multi-utilisateurs, perte physique de stockage,
exercice de restauration complet, ni nouveau test téléphone/voix/veille. L'accès
distant confirmé par Baptiste est une preuve d'usage de son installation, pas
une preuve de séparation entre utilisateurs.

## Activation autorisée ultérieure — 28 octobre, 08:41–08:47 CET

À la demande de Baptiste, image candidate
`sha256:4a0e6c5ef704d09237378793d2a3d2c76b698a78dc9cc4b942d5d50d22d9d78d`
construite par la recette hôte enregistrée, validée sur données jetables puis
sélectionnée et activée par redémarrage supervisé. `backend_status` confirme cette
image courante, l'ancienne `69edce3d…` comme précédent, et aucune erreur,
sélection ou promotion en attente. Cette étape remplace la mention « non activé »
plus haut **pour le backend uniquement**, sans changer les preuves historiques.

Session canonique et empreinte de configuration identiques avant/après. Bash et
Pynteract local/hôte fonctionnent, y compris un argument métier `name`. Les
empreintes du starter packagé, de `deployment/supervisor.py` et de `app.py`
concordent avec les sources ; les deux fichiers de maintenance indépendants
restent inchangés. HTTPS privé refuse les requêtes non authentifiées avec 401
lors du contrôle depuis l'hôte. Le nom Tailscale n'est pas résolu depuis le
conteneur : ce contrôle ne constitue pas un nouvel essai mobile.

Limite importante : le superviseur et le daemon navigateur **hôte** ne sont pas
redémarrés. Leur code déjà en mémoire n'est pas déclaré rechargé ; notamment le
nouveau contrôle d'origin de `BackendRuntime` est présent dans le package backend,
mais pas activé dans le superviseur hôte existant. Le starter est un modèle
packagé, pas la sécurité des routes propres au Harness. Aucun changement UI,
push, publication externe, redémarrage machine, test sonore ou téléphone.
Preuves : `registry_files/product_activation_20261028.json` dans le stockage privé.
