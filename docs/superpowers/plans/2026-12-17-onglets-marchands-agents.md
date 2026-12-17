# Onglets Marchands et Agents — plan de réalisation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ajouter à `carte.py` les onglets Marchands (recherche, filtres, doublons, export) et Agents (vue du jour, KPI, signal ⚠).

**Architecture:** Toute la logique de calcul va dans un nouveau module `stats.py`, sans Streamlit, testé avec le faux classeur de `tests/test_app.py`. `carte.py` ne fait que lire (avec cache), appeler `stats` et afficher dans `st.tabs`.

**Tech Stack:** Python 3, Streamlit 1.65, pandas 3, gspread, openpyxl (nouveau, export Excel).

**Spec:** `docs/superpowers/specs/2026-12-17-onglets-marchands-agents-design.md`

## Global Constraints

- Lecture seule : aucune écriture dans le Sheet depuis la carte.
- « Aujourd'hui » = `datetime.now(ZoneInfo("Indian/Antananarivo")).date()`.
- Cache des lectures : `ttl=120` comme `marchands()`.
- Résultats : « Accepté », « À relancer », « Refusé » ; Saisie BFM : « À saisir » / « Déjà saisi » (`sheets.BFM_*`).
- Agents = `sheets.lire_listes(c).agents` (déjà sans « Équipe… »).
- Jours ouvrés = lundi–samedi.
- Signal ⚠ (période Aujourd'hui) : 0 contact aujourd'hui, OU ≥ 1 relance en retard, OU (contacts ≥ 5 ET taux < taux équipe / 2). Pas d'exception dimanche/congé (décision utilisateur).
- Relance en retard : dernier état « À relancer » et date de rappel < aujourd'hui ; sans date → « sans date », pas en retard.
- Acceptés par agent = onglet Marchands (`Agent crédité`, `Date d'acceptation`) ; contacts/refusés/à relancer = lignes du Journal de la période.

## Review Focus

1. Journal avec lignes incomplètes (dates illisibles, agent vide) : ignorées sans planter → `test_contacts_lignes_illisibles`.
2. Agent présent dans le Journal mais plus dans Listes : non affiché, mais ses relances restent dans le total équipe → `test_stats_agent_hors_listes`.
3. Pas de colonne « Objectif » dans Listes : objectifs vides, pas d'erreur → `test_objectifs_sans_colonne`.
4. Période sans aucun contact : taux affiché « – », pas de division par zéro → `test_stats_periode_vide`.
5. Recherche avec accents / téléphone saisi autrement → `test_correspond_recherche`.

---

### Task 1: `stats.py` — lecture du Journal, rapprochement, derniers états

**Files:** Create `stats.py`; Test `tests/test_stats.py` (réutilise `FausseFeuille`, `FauxClasseur` importés de `tests/test_app.py`).

**Interfaces — Produces:**
- `@dataclass Contact(ligne: int, date: date, agent: str, canal: str, marchand: str, ville: str, telephone: str, resultat: str, saisie_bfm: str, date_rappel: date | None, cle: str)`
- `lire_contacts(classeur) -> list[Contact]` (par en-têtes via `sheets._par_entete` ; ignore les lignes sans marchand ou sans date lisible ; `cle` = colonne « ID marchand » sinon `sheets.identifiant`)
- `rapprocher(contacts) -> list[Contact]` : renvoie des copies dont `cle` est unifiée — une ligne sans ville prend la clé d'une autre ligne ayant le même `sheets.chiffres(telephone)` non vide, sinon le même nom normalisé (`normaliser`) avec une ville.
- `normaliser(texte: str) -> str` : minuscules, sans accents, ponctuation → espace, espaces compactés.
- `derniers_etats(contacts) -> dict[str, Contact]` : par clé, la ligne de plus grande `(date, ligne)`.
- `lire_objectifs(classeur) -> dict[str, int]` : colonne d'en-tête « Objectif » de Listes, en face de la colonne 0 (Agents) ; valeur non entière ignorée.

- [ ] Tests : `test_contacts_lignes_illisibles`, `test_rapprochement_ville_vide_par_telephone`, `test_rapprochement_ville_vide_par_nom`, `test_derniers_etats`, `test_objectifs`, `test_objectifs_sans_colonne`. Les lancer : FAIL.
- [ ] Implémenter ; `python -m pytest -q tests` : PASS. Commit.

### Task 2: `stats.py` — relances, attente BFM, KPI par agent

**Interfaces — Consumes:** Task 1. **Produces:**
- `relances(contacts, aujourd_hui) -> tuple[list[Contact], list[Contact]]` = (en retard, sans date), sur `derniers_etats(rapprocher(contacts))`.
- `attente_bfm(contacts, aujourd_hui) -> list[tuple[Contact, int]]` : dernier état « Accepté », `saisie_bfm != "Déjà saisi"`, jours depuis la date.
- `statut_bfm(contacts) -> dict[str, str]` : par clé, Saisie BFM de la dernière ligne « Accepté » (vide → « À saisir »).
- `jours_ouvres(debut, fin) -> int`.
- `@dataclass LigneAgent(agent, contacts, acceptes, refuses, a_relancer, taux: float | None, objectif: int | None, relances_retard, attente_bfm, attente_max_jours, derniere_saisie: date | None, tendance: list[int], bloque: bool)`
- `stats_agents(agents, contacts, acceptations: list[tuple[str, date | None]], debut, fin, aujourd_hui, objectifs) -> list[LigneAgent]` (`acceptations` = (agent crédité, date d'acceptation) de l'onglet Marchands ; `tendance` = contacts par jour des 7 jours finissant aujourd'hui ; `objectif` = objectif × jours ouvrés ; `bloque` calculé seulement si `debut == fin == aujourd_hui`, sinon False).
- `depuis(d: date | None, aujourd_hui) -> str` : « aujourd'hui », « hier », « il y a N j », « jamais ».

- [ ] Tests : `test_relances_retard_et_sans_date`, `test_relance_remplacee_par_acceptation`, `test_attente_bfm`, `test_jours_ouvres`, `test_stats_agents_jour`, `test_signal_bloque` (trois causes + cas non bloqué), `test_stats_periode_vide`, `test_stats_agent_hors_listes`, `test_depuis`. FAIL.
- [ ] Implémenter ; PASS. Commit.

### Task 3: `stats.py` — recherche et doublons

**Produces:**
- `correspond(texte: str, champs: list[str], telephone: str) -> bool` : texte vide → True ; sinon `normaliser(texte)` contenu dans un des champs normalisés, ou chiffres du texte (≥ 4) contenus dans `sheets.chiffres(telephone)` / chiffres du téléphone.
- `groupes_doublons(marchands: list[sheets.Marchand]) -> dict[str, int]` : id → n° de groupe (1, 2…), groupes formés par union du même téléphone normalisé non vide et du même `(normaliser(nom), normaliser(ville))`.

- [ ] Tests : `test_correspond_recherche` (accents « epicerie » ↔ « Épicerie », `0341234567` ↔ `+261 34 12 345 67`, texte vide), `test_groupes_doublons` (téléphone, nom+ville, transitivité, unique non groupé). FAIL → implémenter → PASS. Commit.

### Task 4: `carte.py` — onglets, onglet Marchands, onglet Agents, README

**Files:** Modify `carte.py`, `requirements.txt` (+ `openpyxl`), `README.md`.

- [ ] Lecture en cache : `contacts()` (`stats.lire_contacts`), `listes()` (agents + objectifs).
- [ ] `st.tabs(["Carte", "Marchands", "Agents"])` ; onglet Carte = KPI + carte + fiche (liste retirée). La fiche reste affichée à droite dans les onglets Carte et Marchands.
- [ ] Onglet Marchands : recherche, filtre Saisie BFM, fiches incomplètes (sans GPS / sans photo / sans téléphone), doublons seulement, choix des colonnes, tableau sélectionnable (ouvre la fiche), boutons Excel et CSV (`st.download_button`, `marchands-eariary-AAAA-MM-JJ.xlsx|csv`).
- [ ] Onglet Agents : période (Aujourd'hui / Hier / 7 jours / Ce mois), bandeau équipe (6 KPI), tableau par agent (barre objectif via `ProgressColumn`, tendance via `LineChartColumn`, ⚠), sélection d'un agent → ses contacts de la période, relances en retard, attente BFM, export CSV.
- [ ] README : onglets, colonne « Objectif » à ajouter dans Listes. Tests existants verts ; lancer `streamlit run carte.py` brièvement pour vérifier l'absence d'erreur au démarrage. Commit.
