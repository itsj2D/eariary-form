"""Statistiques de la carte : contacts du Journal, relances, attente BFM, KPI par agent,
recherche et doublons. Sans Streamlit : testable avec un faux classeur.

Un même marchand peut avoir plusieurs lignes dans le Journal (refus puis acceptation...) :
son dernier état est sa ligne la plus récente (date, puis position dans le Journal).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date, timedelta

import sheets

ACCEPTE, A_RELANCER, REFUSE = "Accepté", "À relancer", "Refusé"


@dataclass
class Contact:
    ligne: int                 # numéro de ligne dans le Journal
    date: date
    agent: str
    canal: str
    marchand: str
    ville: str
    telephone: str
    resultat: str
    saisie_bfm: str
    date_rappel: date | None
    cle: str                   # ID marchand (« nom | ville »)


@dataclass
class LigneAgent:
    agent: str
    contacts: int
    acceptes: int
    refuses: int
    a_relancer: int
    taux: float | None
    objectif: int | None
    relances_retard: int
    attente_bfm: int
    attente_max_jours: int
    derniere_saisie: date | None
    tendance: list[int]        # contacts par jour, des 7 derniers jours jusqu'à aujourd'hui
    bloque: bool


# ------------------------------------------------------------ texte

def normaliser(texte: str) -> str:
    """Minuscules, sans accents ni ponctuation, espaces compactés."""
    t = unicodedata.normalize("NFKD", str(texte or "")).lower()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^0-9a-z]+", " ", t).split())


# ------------------------------------------------------------ lecture

def lire_contacts(classeur) -> list[Contact]:
    """Lignes du Journal ayant un marchand et une date lisible."""
    out = []
    lignes = sheets._par_entete(classeur.worksheet(sheets.JOURNAL).get_all_values())
    for n, l in enumerate(lignes, start=2):
        marchand, d = l.get("Marchand", ""), sheets._date(l.get("Date", ""))
        if not marchand or d is None:
            continue
        ville = l.get("Ville", "")
        out.append(Contact(
            ligne=n, date=d, agent=l.get("Agent", ""), canal=l.get("Canal", ""), marchand=marchand,
            ville=ville, telephone=l.get("Téléphone", ""), resultat=l.get("Résultat", ""),
            saisie_bfm=l.get("Saisie BFM", ""), date_rappel=sheets._date(l.get("Date de rappel", "")),
            cle=l.get("ID marchand") or sheets.identifiant(marchand, ville),
        ))
    return out


def lire_objectifs(classeur) -> dict[str, int]:
    """Colonne « Objectif » de l'onglet Listes, en face de chaque agent (colonne A)."""
    valeurs = classeur.worksheet(sheets.LISTES).get_all_values()
    if not valeurs:
        return {}
    entete = [str(h).strip().lower() for h in valeurs[0]]
    if "objectif" not in entete:
        return {}
    i = entete.index("objectif")
    out = {}
    for l in valeurs[1:]:
        if len(l) > i and str(l[0]).strip():
            try:
                out[str(l[0]).strip()] = int(str(l[i]).strip())
            except ValueError:
                pass
    return out


# ------------------------------------------------------------ rapprochement et états

def rapprocher(contacts: list[Contact]) -> list[Contact]:
    """Une ligne sans ville (saisie Streamlit) reprend la clé d'une ligne avec ville
    du même téléphone, sinon du même nom."""
    par_tel, par_nom = {}, {}
    for c in contacts:
        if c.ville.strip():
            if sheets.chiffres(c.telephone):
                par_tel.setdefault(sheets.chiffres(c.telephone), c.cle)
            par_nom.setdefault(normaliser(c.marchand), c.cle)
    out = []
    for c in contacts:
        if not c.ville.strip():
            cle = par_tel.get(sheets.chiffres(c.telephone)) if sheets.chiffres(c.telephone) else None
            cle = cle or par_nom.get(normaliser(c.marchand))
            if cle:
                c = replace(c, cle=cle)
        out.append(c)
    return out


def derniers_etats(contacts: list[Contact]) -> dict[str, Contact]:
    etats: dict[str, Contact] = {}
    for c in contacts:
        e = etats.get(c.cle)
        if e is None or (c.date, c.ligne) > (e.date, e.ligne):
            etats[c.cle] = c
    return etats


def _etats(contacts: list[Contact]) -> list[Contact]:
    return sorted(derniers_etats(rapprocher(contacts)).values(), key=lambda c: c.ligne)


def relances(contacts: list[Contact], aujourd_hui: date) -> tuple[list[Contact], list[Contact]]:
    """(relances en retard, relances sans date de rappel), d'après le dernier état."""
    a_relancer = [c for c in _etats(contacts) if c.resultat == A_RELANCER]
    retard = [c for c in a_relancer if c.date_rappel and c.date_rappel < aujourd_hui]
    sans_date = [c for c in a_relancer if not c.date_rappel]
    return retard, sans_date


def statut_bfm(contacts: list[Contact]) -> dict[str, str]:
    """Par marchand, Saisie BFM de sa dernière ligne « Accepté » (vide -> « À saisir »)."""
    out = {}
    for c in sorted(rapprocher(contacts), key=lambda c: (c.date, c.ligne)):
        if c.resultat == ACCEPTE:
            out[c.cle] = c.saisie_bfm or sheets.BFM_A_SAISIR
    return out


def attente_bfm(contacts: list[Contact], aujourd_hui: date) -> list[tuple[Contact, int]]:
    """Marchands acceptés pas encore saisis chez BFM, avec le nombre de jours d'attente."""
    bfm = statut_bfm(contacts)
    return [(c, (aujourd_hui - c.date).days) for c in _etats(contacts)
            if c.resultat == ACCEPTE and bfm.get(c.cle) != sheets.BFM_DEJA_SAISI]


# ------------------------------------------------------------ agents

def jours_ouvres(debut: date, fin: date) -> int:
    """Jours du lundi au samedi entre deux dates incluses."""
    return sum((debut + timedelta(i)).weekday() < 6 for i in range((fin - debut).days + 1))


def depuis(d: date | None, aujourd_hui: date) -> str:
    if d is None:
        return "jamais"
    n = (aujourd_hui - d).days
    return "aujourd'hui" if n <= 0 else "hier" if n == 1 else f"il y a {n} j"


def stats_agents(agents: list[str], contacts: list[Contact],
                 acceptations: list[tuple[str, date | None]], debut: date, fin: date,
                 aujourd_hui: date, objectifs: dict[str, int]) -> list[LigneAgent]:
    """KPI de chaque agent sur la période. « acceptations » : (agent crédité, date
    d'acceptation) de l'onglet Marchands. Le signal « bloque » ne vaut que pour la vue du jour."""
    periode = [c for c in contacts if debut <= c.date <= fin]
    retard, _ = relances(contacts, aujourd_hui)
    attente = attente_bfm(contacts, aujourd_hui)
    jours = [aujourd_hui - timedelta(i) for i in range(6, -1, -1)]

    lignes = []
    for a in agents:
        siens = [c for c in periode if c.agent == a]
        acceptes = sum(1 for ag, d in acceptations if ag == a and d and debut <= d <= fin)
        attente_a = [j for c, j in attente if c.agent == a]
        dates = [c.date for c in contacts if c.agent == a and c.date <= aujourd_hui]
        lignes.append(LigneAgent(
            agent=a, contacts=len(siens), acceptes=acceptes,
            refuses=sum(c.resultat == REFUSE for c in siens),
            a_relancer=sum(c.resultat == A_RELANCER for c in siens),
            taux=min(1.0, acceptes / len(siens)) if siens else None,
            objectif=objectifs[a] * jours_ouvres(debut, fin) if a in objectifs else None,
            relances_retard=sum(c.agent == a for c in retard),
            attente_bfm=len(attente_a), attente_max_jours=max(attente_a, default=0),
            derniere_saisie=max(dates, default=None),
            tendance=[sum(c.agent == a and c.date == j for c in contacts) for j in jours],
            bloque=False,
        ))

    if debut == fin == aujourd_hui:
        total = sum(l.contacts for l in lignes)
        taux_equipe = sum(l.acceptes for l in lignes) / total if total else None
        for l in lignes:
            faible = (l.contacts >= 5 and taux_equipe is not None and l.taux is not None
                      and l.taux < taux_equipe / 2)
            l.bloque = l.contacts == 0 or l.relances_retard > 0 or faible
    return lignes


# ------------------------------------------------------------ recherche et doublons

def correspond(texte: str, champs: list[str], telephone: str) -> bool:
    """Le texte cherché est-il dans un des champs (sans accents) ou dans le téléphone ?"""
    t = normaliser(texte)
    if not t:
        return True
    if any(t in normaliser(ch) for ch in champs):
        return True
    num = re.sub(r"\D", "", texte)
    if len(num) < 4:
        return False
    tel = sheets.chiffres(telephone) or re.sub(r"\D", "", telephone or "")
    return bool(tel) and (num in tel or (sheets.chiffres(num) or "#") in tel)


def groupes_doublons(marchands: list[sheets.Marchand]) -> dict[str, int]:
    """ID marchand -> n° de groupe, pour les marchands partageant un téléphone
    ou un même nom dans la même ville."""
    parent = {m.id: m.id for m in marchands}

    def racine(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    vus: dict[tuple, str] = {}
    for m in marchands:
        cles = [("nom", normaliser(m.nom), normaliser(m.ville))]
        if sheets.chiffres(m.telephone):
            cles.append(("tel", sheets.chiffres(m.telephone)))
        for k in cles:
            if k in vus:
                parent[racine(m.id)] = racine(vus[k])
            else:
                vus[k] = m.id

    membres: dict[str, list[str]] = {}
    for m in marchands:
        membres.setdefault(racine(m.id), []).append(m.id)
    out, n = {}, 0
    for ids in membres.values():
        if len(ids) > 1:
            n += 1
            out.update({i: n for i in ids})
    return out
