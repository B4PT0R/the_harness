# Stabilisation après Docker — 28 octobre 2026

## Portée et méthode

Audit transversal Framework/Harness avant modifications, puis plan priorisé et lots cohérents. Revue de la composition Application/BuildContext, des consommateurs Harness et starter, du déploiement et de la supervision, des processus local/host, des proxies Python, du RPC navigateur, de la persistance, du packaging et des tests/docs associés. Ce n’est pas une revue exhaustive ligne par ligne de tous les plugins.

Référence : Framework `f2d8784`, Harness `00c84d4`. Les modifications préexistantes de `environment.py` et `test_environment.py` restent indépendantes et inchangées (empreintes comparées). Tous les nouveaux changements restent locaux, non committés.

## Changements intégrés

| Lot | Défaut ou simplification | Contrat obtenu |
| --- | --- | --- |
| Entrées publiques | Des options faussement vides étaient acceptées ; certains types échouaient tardivement | `None` ou mapping à clés chaînes pour les options ; types et valeurs du runtime contrôlés avant lancement moteur ; copies des mappings conservées |
| Chemins Harness | Le superviseur remplaçait silencieusement un stockage explicite ; stockage absent peu lisible | Un chemin cohérent sélectionné, contradictions et omission signalées avant assemblage |
| Persistance | Cinq implémentations locales du remplacement de snapshots | Réutilisation de `atomic_text_writer`, formats JSON conservés, temporaire privé unique, fsync du fichier et du répertoire ; mémoire propriétaire mise à jour après commit pour timing et notifications |
| CLI de déploiement | Le credential d’exécution n’avait pas de point de composition générique | `execution_factory` opt-in ; aucune allocation sans credential, refus sans fabrique ; propriété/nettoyage explicites via `HostServices` |
| Consommateur Harness | Recettes disponibles seulement dans la composition desktop | Même fabrique Bash/Pynteract transmise par le CLI standalone ; imports `HostEndpoint`/`HostServices` depuis la façade publique |
| Proxy Python | Collision entre la cible `name` et un argument métier `name` | Cible positionnelle seulement, `self` compris ; payload RPC et pipeline canonique inchangés |
| RPC navigateur | Traductions et alias produit devenus inutiles | Une opération `open_application_ui` sur Unix et host ; alias ancien rejeté, profil `harness_ui` conservé |
| Documentation | Ancienne version README et contrats partiellement décrits | API 0.3, responsabilités deployment/execution, options, fabriques, ownership, cible positionnelle et limite des versions RPC documentés |

Le Framework ne reçoit aucune recette ni politique produit. Le starter reste autonome et ne gagne aucun droit d’exécution implicite. Pas de gestionnaire supplémentaire ni d’abstraction spéculative.

## Vérification

- Tests ciblés de chaque lot : validations d’entrées, cohérence des chemins, pannes avant/après commit et mémoire propriétaire, ownership et annulation CLI, absence d’allocation sans host/credential, cellule Python réelle vers pipeline canonique, RPC Unix/host.
- Framework : dernière suite globale **1276 réussis, 6 ignorés**, en 150,20 s ; inclut les garanties supplémentaires d’inertie et de drain à l’annulation. **29 tests CLI/wheel/starter réussis** séparément après ajout.
- Harness : **501 réussis, 3 ignorés**, en 305,32 s.
- Le test wheel construit une roue et l’extrait hors checkout, interdit les imports produit, vérifie les ressources, le worker et le bootstrap du starter. Ce n’est pas une publication ni une installation système.
- Les huit échecs navigateur de la référence Framework venaient du chemin de cache hérité ; suite relancée avec le cache Chromium compatible déjà installé sur l’hôte. Aucun téléchargement/installation ni réglage OS.
- Diffs code/tests/docs relus, nouveaux tests non suivis inclus dans la revue, `git diff --check` et empreintes des deux fichiers indépendants vérifiés.

## Limites et activation

Les tests Docker réels restent opt-in : aucune image créée, validée ou sélectionnée dans cette mission. Framework : quatre tests live backend/voix et deux Docker exclus explicitement. Harness : trois tests live Docker, Docling et Piper exclus explicitement. Un avertissement de dépréciation Starlette/AnyIO subsiste côté Framework ; il ne vient pas des modules modifiés. Pas d’UI/JS touchée : pas de build/publication de surface.

Aucun commit, push, publication, redémarrage, changement d’authentification ni test sur les données personnelles. **Les sources vérifiées ne sont pas le backend actif.** L’image déjà sélectionnée avant la ronde n’a pas été remplacée. Les nouveaux modules Python et la suppression d’alias RPC ne sont pas prétendus chargés dans les processus en cours ; l’ancien daemon doit connaître l’opération canonique pour des mises à niveau séparées.

Les hypothèses non reproduites sur les relais de processus, les anciens constats navigateur et les autres pistes historiques ne sont pas présentées comme corrigées. Aucune nouvelle mission n’en découle. Le prompt de la petite ronde quotidienne est restauré sans changer sa récurrence ; l’autorisation transversale de cette nuit ne s’applique pas aux prochaines rondes.


## Vérification CPU complémentaire (03:30–03:36 CET)

Comparaison ciblée : nouveau worker Bash ~0.53s au premier appel contre ~0.06s avant, puis ~0.002s à chaud ; surcoût mesuré ~0.425s CPU par instance recréée dans ce scénario. Trois tests Pynteract passent en4.46s, aucun processus survivant. Aucun correctif spéculatif : la cause du bruit précis reste non établie. Les suites ont été lancées en parallèle, ce qui peut cumuler leurs pics. Preuves et limites : `/home/baptiste/TheHarness/registry_files/cpu_diagnostic_2026-10-28/README.md`.


## Activation autorisée (28 octobre, 03:45–03:48 CET)

Cette étape ultérieure remplace les mentions « non activé » ci-dessus pour le backend uniquement. Image `sha256:69edce3d09520efe818ad5fcee50a16d0e9161cf598a0ac96241e8cbd10da49a` construite, validée isolément puis sélectionnée et activée par redémarrage supervisé. État actif confirmé, aucune erreur ni bascule en attente ; ancienne image conservée comme précédent. Cinq empreintes de modules comparées entre sources et image concordent.

Session `20261010020925918358` et empreinte de configuration conservées. Commandes Bash local/hôte et Pynteract local/hôte exécutées avec succès ; argument `name` vérifié par fonction enregistrée. Accès observation interface principale réussi ; HTTPS privé sans authentification refuse avec 401. Empreintes environment.py/test_environment.py inchangées (contrôle relancé depuis le bon répertoire). Aucun test sonore, mobile, voix ni publication de surface. Les comptes d’historique varient lors des compactages normaux ; ils ne sont pas une preuve d’égalité octet pour octet.

Limite : le redémarrage du backend ne recharge pas le superviseur ni le daemon navigateur hôte déjà en mémoire. Leurs sources figurent dans l’image, mais les changements propres à ces processus ne sont pas déclarés activés. La méthode navigateur canonique est reconnue par le daemon existant. Aucun redémarrage hôte improvisé. Preuves : `/home/baptiste/TheHarness/registry_files/backend_activation_20261028.json`. Aucun commit ni push.
