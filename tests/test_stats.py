"""Tests des statistiques (onglets Marchands et Agents de la carte), sans réseau."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import sheets  # noqa: E402
import stats  # noqa: E402
from test_app import ENTETE, FausseFeuille, FauxClasseur  # noqa: E402

AUJ = date(2026, 12, 17)   # jeudi


def ligne(d, agent, marchand, resultat, ville="Antananarivo", tel="", bfm="", rappel="", cle=None):
    l = [d, agent, "Descente", marchand, "", ville, tel, "", "", resultat, bfm, rappel,
         "", "", "", "Streamlit"]
    return l + [cle if cle is not None else (sheets.identifiant(marchand, ville) if ville else "")]


def classeur_journal(*lignes, listes=None):
    feuilles = {"Journal": FausseFeuille([ENTETE, *lignes])}
    if listes is not None:
        feuilles["Listes"] = FausseFeuille(listes)
    return FauxClasseur(feuilles)


def contacts(*lignes):
    return stats.lire_contacts(classeur_journal(*lignes))


# ------------------------------------------------------------ lecture et rapprochement

def test_contacts_lignes_illisibles():
    c = contacts(
        ligne("17/12/2026", "Aina", "Soa", "Accepté"),
        ligne("pas une date", "Aina", "Zo", "Refusé"),
        ligne("17/12/2026", "Aina", "", "Refusé"),
        [],
    )
    assert [x.marchand for x in c] == ["Soa"]
    assert c[0].date == AUJ and c[0].ligne == 2 and c[0].cle == "soa | antananarivo"


def test_rapprochement_ville_vide_par_telephone():
    c = stats.rapprocher(contacts(
        ligne("10/12/2026", "Aina", "Epicerie Fara", "À relancer", tel="034 12 345 67"),
        ligne("17/12/2026", "Aina", "Épicerie Fara", "Accepté", ville="", tel="+261341234567"),
    ))
    assert c[0].cle == c[1].cle == "epicerie fara | antananarivo"


def test_rapprochement_ville_vide_par_nom():
    c = stats.rapprocher(contacts(
        ligne("10/12/2026", "Aina", "Chez Rado", "À relancer", ville="Antsirabe"),
        ligne("17/12/2026", "Aina", "chez  rado", "Accepté", ville=""),
        ligne("17/12/2026", "Aina", "Inconnu", "Accepté", ville=""),
    ))
    assert c[1].cle == c[0].cle
    assert c[2].cle == "inconnu | "


def test_derniers_etats():
    c = contacts(
        ligne("17/12/2026", "Aina", "Soa", "Accepté"),
        ligne("10/12/2026", "Aina", "Soa", "À relancer"),
        ligne("17/12/2026", "Rivo", "Zo", "À relancer"),
        ligne("17/12/2026", "Rivo", "Zo", "Refusé"),
    )
    etats = stats.derniers_etats(c)
    assert etats["soa | antananarivo"].resultat == "Accepté"
    assert etats["zo | antananarivo"].resultat == "Refusé"   # même date : la ligne la plus basse


def test_objectifs():
    listes = [["Agents", "Canal", "Catégories", "Villes", "Résultats", " Objectif "],
              ["Aina", "", "", "", "", "10"], ["Rivo", "", "", "", "", "beaucoup"], ["Zo"]]
    assert stats.lire_objectifs(FauxClasseur({"Listes": FausseFeuille(listes)})) == {"Aina": 10}


def test_objectifs_sans_colonne():
    listes = [["Agents", "Canal"], ["Aina", "Appel"]]
    assert stats.lire_objectifs(FauxClasseur({"Listes": FausseFeuille(listes)})) == {}


# ------------------------------------------------------------ relances, BFM, agents

def test_relances_retard_et_sans_date():
    c = contacts(
        ligne("01/12/2026", "Aina", "A", "À relancer", rappel="16/12/2026"),
        ligne("01/12/2026", "Aina", "B", "À relancer", rappel="17/12/2026"),
        ligne("01/12/2026", "Aina", "C", "À relancer"),
    )
    retard, sans_date = stats.relances(c, AUJ)
    assert [x.marchand for x in retard] == ["A"]
    assert [x.marchand for x in sans_date] == ["C"]


def test_relance_remplacee_par_acceptation():
    c = contacts(
        ligne("01/12/2026", "Aina", "Fara", "À relancer", tel="0341234567", rappel="05/12/2026"),
        ligne("16/12/2026", "Aina", "Fara", "Accepté", ville="", tel="0341234567"),
    )
    assert stats.relances(c, AUJ) == ([], [])


def test_attente_bfm():
    c = contacts(
        ligne("10/12/2026", "Aina", "A", "Accepté", bfm="À saisir"),
        ligne("15/12/2026", "Aina", "B", "Accepté", bfm="Déjà saisi"),
        ligne("16/12/2026", "Aina", "C", "Accepté"),
        ligne("16/12/2026", "Aina", "D", "Refusé"),
    )
    assert [(x.marchand, j) for x, j in stats.attente_bfm(c, AUJ)] == [("A", 7), ("C", 1)]
    assert stats.statut_bfm(c) == {"a | antananarivo": "À saisir", "b | antananarivo": "Déjà saisi",
                                   "c | antananarivo": "À saisir"}


def test_jours_ouvres():
    assert stats.jours_ouvres(date(2026, 12, 14), date(2026, 12, 20)) == 6   # lun -> dim
    assert stats.jours_ouvres(date(2026, 12, 20), date(2026, 12, 20)) == 0
    assert stats.jours_ouvres(AUJ, AUJ) == 1


def test_stats_agents_jour():
    c = contacts(
        ligne("17/12/2026", "Aina", "A", "Accepté"),
        ligne("17/12/2026", "Aina", "B", "Refusé"),
        ligne("17/12/2026", "Aina", "C", "À relancer", rappel="20/12/2026"),
        ligne("16/12/2026", "Aina", "D", "Accepté", bfm="À saisir"),
        ligne("11/12/2026", "Aina", "E", "Refusé"),
    )
    acceptations = [("Aina", AUJ), ("Aina", date(2026, 12, 16))]
    (a,) = stats.stats_agents(["Aina"], c, acceptations, AUJ, AUJ, AUJ, {"Aina": 4})
    assert (a.contacts, a.acceptes, a.refuses, a.a_relancer) == (3, 1, 1, 1)
    assert a.taux == 1 / 3 and a.objectif == 4
    assert (a.attente_bfm, a.attente_max_jours) == (2, 1)
    assert a.derniere_saisie == AUJ
    assert a.tendance == [1, 0, 0, 0, 0, 1, 3]
    assert a.bloque is False


def test_signal_bloque():
    c = contacts(
        # Rivo : relance en retard
        ligne("17/12/2026", "Rivo", "A", "Accepté"),
        ligne("01/12/2026", "Rivo", "B", "À relancer", rappel="10/12/2026"),
        # Zo : 5 contacts, 0 accepté alors que l'équipe est à 6/11
        *[ligne("17/12/2026", "Zo", f"Z{i}", "Refusé") for i in range(5)],
        # Aina : 5 acceptés sur 5
        *[ligne("17/12/2026", "Aina", f"N{i}", "Accepté") for i in range(5)],
    )
    acceptations = [("Rivo", AUJ)] + [("Aina", AUJ)] * 5
    lignes = {l.agent: l for l in
              stats.stats_agents(["Aina", "Rivo", "Zo", "Tiana"], c, acceptations, AUJ, AUJ, AUJ, {})}
    assert lignes["Aina"].bloque is False
    assert lignes["Rivo"].bloque is True
    assert lignes["Zo"].bloque is True
    assert lignes["Tiana"].bloque is True          # aucune saisie aujourd'hui
    # Hors de la vue du jour, pas de signal
    assert not any(l.bloque for l in stats.stats_agents(["Tiana"], c, [], date(2026, 12, 1), AUJ, AUJ, {}))


def test_stats_periode_vide():
    (a,) = stats.stats_agents(["Aina"], [], [], AUJ, AUJ, AUJ, {})
    assert a.contacts == 0 and a.taux is None and a.derniere_saisie is None and a.objectif is None


def test_stats_agent_hors_listes():
    c = contacts(ligne("01/12/2026", "Ancien", "A", "À relancer", rappel="02/12/2026"))
    assert [l.agent for l in stats.stats_agents(["Aina"], c, [], AUJ, AUJ, AUJ, {})] == ["Aina"]
    assert len(stats.relances(c, AUJ)[0]) == 1


def test_depuis():
    assert stats.depuis(AUJ, AUJ) == "aujourd'hui"
    assert stats.depuis(date(2026, 12, 16), AUJ) == "hier"
    assert stats.depuis(date(2026, 12, 14), AUJ) == "il y a 3 j"
    assert stats.depuis(None, AUJ) == "jamais"


# ------------------------------------------------------------ recherche et doublons

def test_correspond_recherche():
    champs = ["Épicerie Fara", "Épicerie", "Antsirabe", "Aina"]
    assert stats.correspond("", champs, "")
    assert stats.correspond("epicerie fara", champs, "")
    assert stats.correspond("ANTSIRABÉ", champs, "")
    assert stats.correspond("0341234567", champs, "+261 34 12 345 67")
    assert stats.correspond("345 67", champs, "+261 34 12 345 67")
    assert not stats.correspond("pharmacie", champs, "+261 34 12 345 67")
    assert not stats.correspond("12", champs, "+261 34 12 345 67")   # trop peu de chiffres


def test_groupes_doublons():
    M = sheets.Marchand
    ms = [M("1", "Soa", ville="Tana", telephone="034 12 345 67"),
          M("2", "Boutique Soa", ville="Tana", telephone="+261341234567"),
          M("3", "boutique  SOA", ville="tana"),
          M("4", "Zo", ville="Tana"),
          M("5", "Rado", ville="Tana", telephone="")]
    g = stats.groupes_doublons(ms)
    assert g["1"] == g["2"] == g["3"]
    assert "4" not in g and "5" not in g


# ------------------------------------------------------------ carte.py de bout en bout

def test_carte_trois_onglets(monkeypatch):
    from unittest import mock

    import gspread
    import streamlit as st
    from google.oauth2 import service_account
    from streamlit.testing.v1 import AppTest

    from test_app import LISTES, MARCHANDS, journal_exemple

    st.cache_data.clear()
    st.cache_resource.clear()
    journal = journal_exemple()
    journal.append(ligne("01/10/2026", "Aina", "Boutique Soa", "Accepté", tel="0341111111"))
    c = FauxClasseur({"Journal": FausseFeuille(journal), "Marchands": FausseFeuille(MARCHANDS),
                      "Listes": FausseFeuille(LISTES)})
    monkeypatch.setattr(service_account.Credentials, "from_service_account_info",
                        staticmethod(lambda info, scopes: object()))
    client = mock.Mock()
    client.open_by_key.return_value = c
    monkeypatch.setattr(gspread, "authorize", lambda creds: client)

    at = AppTest.from_file(str(RACINE / "carte.py"), default_timeout=30)
    at.secrets["sheet_id"] = "test"
    at.secrets["gcp_service_account"] = {"type": "service_account"}
    at.run()
    assert not at.exception, at.exception
    assert [t.label for t in at.tabs][:3] == ["🗺️ Carte", "📋 Marchands", "👥 Agents"]

    # Recherche par téléphone écrit autrement
    next(t for t in at.text_input if t.label == "Rechercher").input("0341111111").run()
    assert not at.exception, at.exception
    assert any("1 marchand(s)" in m.value for m in at.markdown)

    # Période « 7 jours » dans l'onglet Agents
    at.segmented_control(key="periode_agents").set_value("7 jours").run()
    assert not at.exception, at.exception
