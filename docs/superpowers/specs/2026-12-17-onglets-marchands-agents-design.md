# Carte eAriary : onglets « Marchands » et « Agents »

Date : 2026-12-17 · Application concernée : `carte.py` (https://eariary-marchand.streamlit.app)

## Pourquoi

Le responsable veut voir **chaque jour quel agent avance et lequel bloque**, et disposer d'une
**liste des marchands acceptés** où chercher et extraire des données (pour BFM, pour compléter
les fiches). Aujourd'hui la carte n'a qu'une liste sous la carte, recherche par nom seulement,
sans export, et aucune vue par agent.

## Objectifs

- Trois onglets dans `carte.py` : **Carte · Marchands · Agents**.
- **Marchands** : liste des marchands acceptés, recherche « partout », filtres, choix des colonnes,
  export Excel/CSV de ce qui est affiché, filtre Saisie BFM, fiches incomplètes, doublons probables.
- **Agents** : vue du jour par défaut, KPI par agent, relances en retard, marchands en attente
  chez BFM, objectif du jour avec barre de progression, signalement des agents qui bloquent.

## Non-objectifs

- Pas de recherche en langage naturel par IA (écartée : payante, moins fiable ; possible plus tard).
- Pas de nouvelle application Streamlit ni de nouvelle URL.
- Pas d'heure de saisie (le Journal n'a que la date ; on n'ajoute pas de colonne).
- Pas de modification du formulaire `app.py`.
- Pas d'écriture dans le Sheet depuis la carte (lecture seule, comme aujourd'hui).

## Anti-objectifs (échec même si ça marche)

- Refaire en double le tableau de bord du Google Sheet sans apport : l'onglet Agents doit
  servir à **réagir dans la journée** (qui bloque, quoi relancer), pas reproduire des totaux.
- Rendre la carte nettement plus lente : une seule lecture du Journal, mise en cache
  (même TTL de 120 s que les marchands).
- Casser la carte existante (fiche, photos, clic carte/tableau).

## Contraintes

- Données : onglet **Journal** (une ligne par contact, colonnes A–S, voir `sheets.COLONNES` ;
  `Date` au format `JJ/MM/AAAA`, sans heure ; `Résultat` ∈ Accepté / À relancer / Refusé ;
  `Saisie BFM` colonne K ∈ « À saisir » / « Déjà saisi » ; `Date de rappel` colonne L ;
  colonne Q calculée, contenant l'« ID marchand ») et onglet **Marchands** (statut final par
  marchand, déjà lu par `sheets.lire_carte`). Onglet **Listes** pour les agents.
- **Sources des comptes** (*choix du concepteur*, pour coller au tableau de bord du Sheet) :
  **acceptés** = onglet Marchands (`Agent crédité`, `Date d'acceptation`, statut final
  « Accepté »), un marchand compté une seule fois ; **contacts, refusés, à relancer** = lignes du
  Journal (colonnes B Agent, A Date, J Résultat) de la période.
- **Rapprochement des lignes d'un marchand** (*choix du concepteur*) : par ID marchand
  (colonne Q) ; si la ville d'une ligne est vide (saisies Streamlit), rapprochement par
  téléphone normalisé, sinon par nom normalisé seul. Cas de faux rapprochement à tester.
- Un même marchand peut avoir plusieurs lignes dans le Journal (historique : refus puis
  acceptation, relance puis acceptation — voir `apps_script/Modifications.gs`). Le **dernier
  état** d'un marchand est celui de sa ligne la plus récente (date, puis ordre des lignes).
- Fuseau : `Indian/Antananarivo` (comme `app.py`) pour « aujourd'hui ».
- Accès : la carte est déjà restreinte (*Settings > Sharing*) ; les nouveaux onglets en héritent.
- Logique de calcul dans `sheets.py` (ou un module dédié), **testée sans Google** comme le reste
  (`tests/test_app.py`, données factices).
- Style : réutiliser les couleurs et classes de `carte.py` (`.kpi`, BLEU, OLIVE, ROUGE…).

## Approches envisagées

| | Approche | Pour | Contre |
|---|---|---|---|
| **A (choisie)** | Onglets dans `carte.py` | Une seule adresse, accès déjà restreint, rien à déployer en plus | La carte lit aussi le Journal (≈ 1 s de plus, mis en cache) |
| B | Troisième app `stats.py` | Séparée, partageable autrement | URL, secrets et accès de plus ; code dupliqué |
| C | Tableau de bord du Sheet | Rien côté Streamlit | Peu interactif ; pas l'onglet demandé |

Choix de l'utilisateur : **A**, avec la liste dans un **onglet dédié** (pas sous la carte).

## Ce qui a été décidé

### Structure

`st.tabs(["Carte", "Marchands", "Agents"])`. La barre latérale de filtres actuelle s'applique
aux onglets Carte et Marchands. L'onglet Carte garde KPI + carte + fiche ; **la liste sous la
carte est retirée** (elle part dans l'onglet Marchands). Le clic sur un point continue
d'ouvrir la fiche.

### Onglet Marchands (marchands acceptés)

- **Recherche unique** : un texte cherché dans nom, téléphone, ville, agent, catégorie.
  Insensible à la casse et aux accents. Pour le téléphone, comparaison sur les chiffres
  normalisés (`sheets.chiffres` / `normaliser_telephone`) : `0341234567`, `+261 34 12 345 67`
  et `34 12 345 67` trouvent le même marchand.
- **Filtres** : ceux de la barre latérale + **Saisie BFM** (À saisir / Déjà saisi / tous) +
  **Fiches incomplètes** (sans GPS, sans photo, sans téléphone ; cases cumulables) +
  **Doublons probables uniquement**.
- **Choix des colonnes** affichées (multiselect), parmi : Marchand, Catégorie, Ville,
  Téléphone, Agent, Canal, Accepté le, Saisie BFM, Photos, Latitude, Longitude, Lien Maps.
- **Export** : boutons « Excel » et « CSV » qui exportent **exactement les lignes filtrées et
  les colonnes choisies**. Nom de fichier daté (`marchands-eariary-2026-12-17.xlsx`).
- **Saisie BFM d'un marchand** : valeur de la colonne K de sa dernière ligne « Accepté » dans
  le Journal ; vide → « À saisir ».
- **Doublons probables** : deux marchands acceptés ou plus avec **le même téléphone normalisé**,
  ou **le même nom normalisé dans la même ville**. Une colonne « Doublon » indique le groupe ;
  le filtre ne garde que ces lignes, triées par groupe.
- Sélectionner une ligne ouvre la fiche (photos comprises), comme aujourd'hui.

### Onglet Agents (vue du jour)

- **Période** : Aujourd'hui (défaut), Hier, 7 jours, Ce mois.
- **Bandeau** équipe : contacts, acceptés, taux d'acceptation, relances en retard, en attente
  BFM, agents sans saisie aujourd'hui.
- **Tableau par agent** (tous les agents de l'onglet Listes, hors « Équipe… », même à zéro) :
  contacts, acceptés, refusés, à relancer, taux, **objectif** (barre « 6 / 10 »), relances en
  retard, en attente BFM (+ ancienneté max en jours), dernière saisie (« aujourd'hui »,
  « hier », « il y a N j », « jamais »), tendance 7 jours (contacts par jour).
- **Relances en retard** : marchands dont le **dernier état** est « À relancer » et la date de
  rappel est **strictement avant aujourd'hui**. Indépendant de la période choisie.
  *Choix du concepteur :* une relance **sans date de rappel** n'est pas « en retard » ; elle
  est comptée à part (« relances sans date ») et ne déclenche pas ⚠.
- **En attente BFM** : marchands dont le dernier état est « Accepté » et Saisie BFM ≠
  « Déjà saisi ». Ancienneté = jours depuis la date d'acceptation. Indépendant de la période.
- **Objectif du jour** : nouvelle colonne d'en-tête **« Objectif »** dans l'onglet Listes, en
  face de chaque agent (même ligne que l'agent). *Choix du concepteur :* lue **par son en-tête**,
  pas par sa position ; ajoutée à la main dans le Sheet (le README l'explique). Nombre de contacts par jour. Vide → pas de barre.
  Sur une période de plusieurs jours, objectif × nombre de jours ouvrés (lun–sam).
- **Signal ⚠ « bloque »** (période Aujourd'hui) : aucune saisie aujourd'hui, **ou** au moins
  une relance en retard, **ou** taux d'acceptation inférieur à la moitié de celui de l'équipe
  avec au moins 5 contacts. *Décision de l'utilisateur :* « aucune saisie aujourd'hui » est
  signalé tel quel, sans exception (dimanche, matin, congés) : le responsable interprète.
- **Détail** : sélectionner un agent affiche ses contacts de la période et ses listes de
  relances en retard et d'attente BFM, exportables en CSV.

## Laissé au constructeur

- Découpage en fonctions/modules, noms, mise en page exacte, graphiques (sparkline via
  `st.column_config.LineChartColumn` ou équivalent).
- Ajout d'`openpyxl` (ou `xlsxwriter`) dans `requirements.txt` pour l'export Excel.
- Normalisation des noms pour les doublons (casse, accents, espaces, ponctuation).
- Mise à jour du README (onglets, colonne Objectif dans Listes) et des tests.
