# Harness : accueil et ergonomie d’un nouvel utilisateur

Audit du 28 octobre 2026 — lecture seule de l’application et de sa documentation.

## Conclusion

Le Harness présente déjà un noyau de conversation sobre et cohérent. Le principal obstacle à son adoption n’est pas un manque de boutons : c’est l’effort demandé pour installer le système, comprendre son fonctionnement durable et savoir ce qu’il peut effectivement faire à un instant donné.

Il paraît aujourd’hui adapté à une expérimentation accompagnée avec un utilisateur technique sous Ubuntu. La documentation et l’interface inspectées ne permettent pas de conclure qu’un utilisateur autonome, simplement habitué à un assistant de programmation, réussira seul tout le parcours. Pour un public non technique ou sur d’autres systèmes, la préparation reste à démontrer.

**Direction proposée : conserver le chat comme centre du produit, et rendre compréhensibles sa continuité, ses accès, son travail et sa récupération.** Pas de transformation en IDE.

## Méthode et limites

Ont été examinés : README, instructions du dépôt, script d’installation, documentation de déploiement, exploitation, documents et synthèse vocale ; interface locale rendue, conversation et rubriques Général, Conversation, Capacités, Avancé et Données ; sources des composants et du suivi de session. Aucun réglage n’a été enregistré. L’observation du navigateur a été fermée après inspection.

Ce rapport distingue les **constats** des **risques déduits** et des **propositions**. Il n’y a eu ni installation sur machine vierge, ni test de connexion à un compte neuf, ni étude utilisateur chronométrée, ni audit complet d’accessibilité. Voix, téléphone, alarmes, restauration et portabilité n’ont pas été testés. Aucun taux de réussite ou temps d’installation ne peut être annoncé.

Codex sert ici à caractériser la provenance de l’utilisateur, pas de référence fonctionnelle testée. Comme l’a précisé Baptiste, Codex ancre ses sessions dans un dépôt, contrairement au Harness. Les recommandations ne supposent donc ni session par projet, ni dépôt obligatoire. Les attentes de contrôle et de traçabilité évoquées ci-dessous sont des hypothèses à valider auprès des utilisateurs, pas des affirmations sur l’interface actuelle de Codex.

## 1. Le bon contrat produit

Le Harness propose une conversation durable et généraliste : on peut programmer, organiser un repas, lire un document ou revenir sur un travail sans changer d’assistante ni ouvrir une session propre à chaque sujet. Le README décrit une même conversation pour le texte et la voix, une archive, la compaction du contexte et une mémoire distincte [S1].

C’est une force à expliquer, pas un défaut à corriger. En revanche, elle crée trois besoins spécifiques :

- **Comprendre la continuité.** Fermer la fenêtre n’équivaut pas à arrêter les services. L’historique, le contexte actif, la mémoire et les travaux en cours ne sont pas interchangeables.
- **Situer une action.** Pour une demande concrète : quel fichier ou dossier, quelle machine, quels accès ? Ce contexte peut être temporaire sans devenir l’ancrage obligatoire de toute la conversation.
- **Retrouver sans fragmenter.** Une recherche, des repères et un retour vers un résultat peuvent aider sans créer une collection de sessions concurrentes.

Une formulation d’accueil possible : « Une conversation qui continue. Je peux travailler sur plusieurs sujets et dossiers ; je précise où j’agis et ce qui reste en cours. » Il faut ensuite que les états affichés rendent cette promesse vérifiable.

## 2. Installation : encore un parcours d’opérateur

### Parcours actuellement documenté

1. Disposer d’Ubuntu avec session utilisateur systemd, Python 3.12 ou plus à l’emplacement attendu, uv, Node/npm et bibliothèques GTK de l’icône système.
2. Préparer cinq dépôts frères : Harness, Framework, modict, Pynteract et SDK du backend, sous un chemin sans espaces.
3. Synchroniser l’environnement et authentifier le backend. Le README décrit la réutilisation possible d’identifiants Codex ou une connexion dans le navigateur ; ce parcours n’a pas été exécuté pendant l’audit.
4. Lancer le script d’installation : dépendances Python et npm, Chromium, compilation UI, unités systemd et lanceur, activation et démarrage des services.
5. Ouvrir l’application avec l’outil de contrôle. Préparer séparément certaines capacités optionnelles, notamment Docling et Piper [S2–S4].

Le script automatise une vraie partie du travail : ce n’est pas une installation entièrement manuelle. Mais il s’appuie encore sur une organisation de développement, plusieurs outils et un environnement système précis. Une connaissance de Codex ne garantit pas la maîtrise de ces prérequis.

Les guides d’exploitation apportent des informations utiles, mais la récupération, les racines de données et les différents processus restent présentés dans un vocabulaire d’opérateur [S3]. Le déploiement Docker documenté constitue une autre voie ; il ne démontre pas à lui seul un parcours de première installation simple. Le déploiement personnel déjà opérationnel ne remplace pas ce test.

### Amélioration prioritaire

Viser d’abord **un parcours Ubuntu reproductible**, avant de promettre plusieurs plateformes : prédiagnostic sans mutation, étapes nommées, échec compréhensible, reprise sans réinstallation aveugle, compte connecté, conversation disponible. L’accès au chat doit précéder la préparation des fonctions facultatives. Chaque téléchargement optionnel doit être expliqué avant déclenchement.

## 3. Usage quotidien : forces réelles, lisibilité incomplète

| Zone | Constat | Risque ou opportunité |
|---|---|---|
| Conversation | Interface sombre sobre, texte central lisible, artefacts intégrés, détails de délégation repliables. | Préserver ce calme plutôt que remplir l’écran de panneaux. |
| Saisie | Pièces jointes avec retrait, dictée, voix, envoi et interruption ; gestion clavier tenant compte d’IME et du tactile. | Bon socle ; à éprouver au clavier, sur petits écrans et avec lecteurs d’écran. |
| Activité | Message d’activité, erreurs, reconnexion et états de redémarrage existent [S5–S7]. | La question n’est pas d’ajouter un indicateur, mais d’expliquer durablement ce qui attend, travaille, échoue ou continue. |
| Historique | Chargement des messages précédents ; pas de recherche thématique trouvée dans les vues inspectées [S6]. | Plus la conversation dure, plus la navigation chronologique seule peut coûter cher. |
| Capacités | Liste de plugins avec états et activation d’outils [S8]. | Le nom technique et un service actif ne prouvent pas qu’une fonction est prête, configurée et utilisable. |
| Réglages | Sections distinctes ; langue, instructions personnelles, configuration avancée. | Le modèle est un champ libre ; plusieurs modalités d’enregistrement coexistent. Compréhension à simplifier. |
| Données | Rubrique principalement orientée réinitialisations avec confirmations [S8]. | La récupération rassurante devrait être plus visible que l’effacement. Aucun parcours UI de sauvegarde/restauration n’a été trouvé ici. |

Les jauges de contexte, cache et quota sont utiles à l’opérateur. Leur prééminence actuelle peut toutefois placer des notions techniques avant la compréhension du travail demandé. C’est une hypothèse ergonomique, pas une mesure de confusion : conserver ces informations, mais tester une présentation secondaire pour le cache et les détails du contexte.

Des bases d’accessibilité sont présentes : libellés, annonces d’activité, gestion de focus et clavier. Elles ne justifient ni une déclaration de conformité ni le diagnostic inverse.

## 4. Feuille de route priorisée

Les priorités sont qualitatives. P0 vise l’accueil d’un premier groupe externe ; P1 la qualité d’usage dans la durée ; P2 l’élargissement. Ce ne sont ni des estimations de charge ni des dates de livraison.

### Lot A — P0 : arriver jusqu’à une première réussite

**Résultat utilisateur :** installer le socle et obtenir une réponse sans connaître l’architecture du projet.

- Un chemin d’installation de référence, avec versions cohérentes et prédiagnostic.
- Distinguer « connexion au compte », « serveur prêt » et « fonctions facultatives ».
- Un accueil court, réaffichable, avec deux ou trois exemples sans action sensible ; ne pas exiger l’activation de tous les plugins.
- Une erreur donne l’étape concernée, l’action sûre suivante et un diagnostic partageable expurgé des secrets.

**Validation :** faire exécuter le parcours sur une machine Ubuntu propre par une personne extérieure, sans intervention cachée du développeur. Noter blocages, interventions, première réponse et reprise après un échec contrôlé. Le test doit précéder une promesse de simplicité.

### Lot B — P0 : comprendre le contrat et garder la main

**Résultat utilisateur :** savoir ce qui persiste, ce qui peut agir et comment arrêter.

- Expliquer en quelques phrases conversation durable, mémoire distincte, services en arrière-plan et rôle du compte de modèle. « Local » ne doit pas suggérer une inférence entièrement locale [S1].
- Rendre accessibles les capacités et leur portée réelle. Un simple libellé d’autorisation ne constitue pas un confinement : ne pas promettre un bac à sable absent.
- Pour une action à conséquences, montrer le contexte pertinent — machine, dossier éventuel, opération — et l’accord requis, sans demander une confirmation à chaque lecture bénigne.
- Clarifier la portée du bouton d’interruption : arrêter le travail courant n’équivaut pas nécessairement à annuler une tâche planifiée.

**Validation :** après lecture de l’accueil, la personne explique ce qui survit à la fermeture, où une action proposée aurait lieu et comment l’interrompre. Vérifier sur données jetables que l’affichage correspond à l’exécution.

### Lot C — P1 : voir et retrouver le travail

**Résultat utilisateur :** revenir après une interruption et distinguer terminé, en cours, en attente et planifié.

- Faire évoluer le retour d’activité existant vers un petit résumé consultable : demande, état, dernier résultat, éventuel obstacle. Réutiliser les états backend plutôt qu’inventer un second système de tâches.
- Ajouter recherche et liens vers messages, fichiers et résultats ; commencer simple avant une organisation automatique par sujets.
- Pour une modification, rendre trouvables les fichiers touchés et la vérification effectuée ; diff ou détail seulement lorsqu’utile.
- Une vue discrète « en cours / prévu » doit lire les sources de vérité des objectifs, tâches et rappels, sans confondre notification livrée et travail terminé.

**Validation :** retrouver un ancien résultat parmi plusieurs sujets, reprendre après reconnexion et identifier une attente de réponse sans devoir relire tout le fil. Aucun nouveau dépôt ni nouvelle conversation obligatoire.

### Lot D — P1 : capacités et données compréhensibles

**Résultat utilisateur :** activer une fonction utile et savoir récupérer ses données sans éditer du JSON.

- Présenter les capacités par bénéfice, avec description, prérequis et états explicites : installé, service actif, outils exposés, configuration manquante ou fonction prête.
- Montrer coûts de préparation et effet de la désactivation. Ne pas présenter une case cochée comme un test de fonctionnement réussi.
- Clarifier « appliqué immédiatement » et « à enregistrer » ; aider le choix du modèle à partir des possibilités réelles du backend, en gardant l’option experte.
- Compléter Données par sauvegarde/export et récupération documentée, puis éprouvée. Montrer séparément la zone d’effacement.

**Validation :** une personne active une capacité optionnelle, comprend un prérequis absent, puis restaure une sauvegarde sur données de test. Tester ce que couvre réellement la sauvegarde avant d’en faire une garantie.

### Lot E — P2 : polissage et élargissement

Clavier et lecteur d’écran, contraste, petits écrans, compréhension des icônes, connexion instable et parcours mobile méritent des essais dédiés. La portabilité macOS/Windows est un chantier distinct à chiffrer après validation du parcours de référence, pas une propriété acquise.

**Validation :** matrice explicite des environnements testés et des limites restantes. Voix, permissions micro et alarmes exigent leurs tests et consentements propres.

## 5. Ce que je ne construirais pas maintenant

- Des sessions obligatoires par dépôt ou une arborescence de projets comme entrée principale.
- Un tableau de bord omniprésent, un IDE complet ou une seconde conversation administrative par défaut.
- Un système parallèle de tâches pour contourner l’ergonomie des objets existants.
- Une multiplication des capacités avant que leur disponibilité et leur portée soient lisibles.
- Un onboarding fondé uniquement sur les explications de l’agent : il doit rester possible de comprendre l’état lorsque le modèle est indisponible.

**Ordre recommandé : A et B, puis C, puis D ; E selon le public visé.** Pour un premier essai accompagné, une courte fiche de démarrage et une démonstration peuvent précéder ces développements. Pour une distribution autonome, elles ne remplacent pas la validation sur machine vierge.

## Références locales

État de travail inspecté le 28 octobre 2026, non version immuable : des modifications préexistantes non committées ont été préservées.

- **S1** — `README.md`, sections « A conversation that continues », « Start using it » ; `AGENTS.md`, contrat produit et continuité.
- **S2** — `README.md:116` et suivantes ; `scripts/install-services.sh:9–35` ; `pyproject.toml`, dépendances locales éditables.
- **S3** — `docs/deployment.md` et `docs/operations.md`, installation, exploitation et récupération.
- **S4** — `docs/documents.md` et `docs/tts.md`, préparation séparée des environnements et modèles.
- **S5** — `ui/src/AssistantApp.jsx:35–49`, indicateurs et composition de l’interface.
- **S6** — `ui/src/components/Conversation.jsx:19–39`, historique, artefacts et délégations.
- **S7** — `ui/src/components/Composer.jsx:67–113`, activité, erreurs et commandes ; `ui/src/composer-keyboard.js` ; `ui/src/hooks/useAssistant.js`, reconnexion, erreurs, historique et interruption.
- **S8** — `ui/src/components/Settings.jsx:100–177`, sections, modèle, capacités, JSON et données.

Les propositions de ce rapport sont des choix de conception à valider ; les sources attestent les constats de départ, pas leur efficacité future.
