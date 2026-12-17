"""Carte des marchands onboardés eAriary.

Trois onglets : Carte, Marchands (liste, recherche, export) et Agents (suivi du jour).
Lit l'onglet « Marchands » du Google Sheet « Onboarding marchand » (statut final « Accepté »),
le Journal (photos, contacts, relances, Saisie BFM) et l'onglet Listes (agents, objectifs). Les photos restent privées dans le Drive : elles sont lues
par le script Google (action « photo », voir apps_script/Code.gs).
Lancement local : streamlit run carte.py
"""
from __future__ import annotations

import base64
import io
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import folium
from folium.plugins import MarkerCluster
import gspread
import pandas as pd
import streamlit as st
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials
from streamlit_folium import st_folium

import photos
import sheets
import stats

SCOPES = ["https://www.googleapis.com/auth/spreadsheets",
          "https://www.googleapis.com/auth/drive.readonly"]   # lecture des photos
LOGO = Path(__file__).parent / "assets" / "logo-eariary.png"
TZ = ZoneInfo("Indian/Antananarivo")

# Couleurs du logo
BLEU = "#147C90"
BLEU_FONCE = "#0D5664"
OLIVE = "#989B37"
ROUGE = "#CC3127"
FOND = "#F3F7F8"

st.set_page_config(page_title="Carte des marchands eAriary", layout="wide",
                   page_icon=str(LOGO) if LOGO.exists() else None)

st.markdown(f"""
<style>
  .stApp {{ background: {FOND}; }}
  .block-container {{ padding-top: 3.5rem; max-width: 1400px; }}
  iframe[title="streamlit_folium.st_folium"] {{ border-radius: 14px; box-shadow: 0 1px 3px rgba(13,86,100,.15); }}
  .leaflet-tooltip.infobulle {{ background: {BLEU_FONCE}; color: #fff; border: 0; border-radius: 8px;
                                padding: 7px 10px; font-size: 13px; }}
  h1, h2, h3 {{ color: {BLEU_FONCE}; }}
  [data-testid="stSidebar"] {{ background: #fff; border-right: 3px solid {BLEU}; }}
  [data-baseweb="tag"] {{ background: {BLEU} !important; }}

  .entete {{ display: flex; align-items: center; gap: 1.2rem; background: #fff;
             border-radius: 14px; padding: .9rem 1.4rem; margin-bottom: 1rem;
             border-bottom: 4px solid {BLEU}; box-shadow: 0 1px 3px rgba(13,86,100,.08); }}
  .entete img {{ height: 52px; }}
  .entete .titre {{ font-size: 1.45rem; font-weight: 700; color: {BLEU_FONCE}; line-height: 1.2; }}
  .entete .sous-titre {{ color: #5b6b70; font-size: .92rem; }}

  .kpi {{ background: #fff; border-radius: 12px; padding: .8rem 1rem;
          border-left: 5px solid var(--c); box-shadow: 0 1px 3px rgba(13,86,100,.08); }}
  .kpi .v {{ font-size: 1.8rem; font-weight: 700; color: var(--c); line-height: 1.1; }}
  .kpi .l {{ color: #5b6b70; font-size: .85rem; }}

  .fiche {{ background: #fff; border-radius: 14px; padding: 1.1rem 1.2rem;
            border-top: 5px solid {ROUGE}; box-shadow: 0 1px 3px rgba(13,86,100,.08); }}
  .fiche h3 {{ margin: 0 0 .4rem 0; font-size: 1.25rem; }}
  .fiche .badge {{ display: inline-block; background: {OLIVE}; color: #fff; border-radius: 999px;
                   padding: .1rem .7rem; font-size: .8rem; margin-bottom: .7rem; }}
  .fiche table {{ width: 100%; font-size: .9rem; border-collapse: collapse; }}
  .fiche td {{ padding: .28rem 0; border-bottom: 1px solid #edf1f2; vertical-align: top; }}
  .fiche td:first-child {{ color: #5b6b70; width: 38%; }}
  .fiche a {{ color: {BLEU}; font-weight: 600; text-decoration: none; }}
  .photos {{ display: grid; grid-template-columns: 1fr 1fr; gap: .5rem; margin: -.2rem 0 .9rem; }}
  .photos.n1 {{ grid-template-columns: 1fr; }}
  .photos figure {{ margin: 0; position: relative; }}
  .photos img {{ width: 100%; height: 210px; object-fit: cover; border-radius: 10px; display: block; }}
  .photos.n1 img {{ height: 260px; }}
  .photos figcaption {{ position: absolute; left: .4rem; bottom: .4rem; background: rgba(13,86,100,.85);
                        color: #fff; font-size: .75rem; padding: .1rem .5rem; border-radius: 999px; }}
  .photos figure.sans {{ display: flex; align-items: center; justify-content: center; height: 210px;
                         background: {FOND}; border-radius: 10px; font-size: .85rem; text-align: center; }}
  .photos-vide {{ height: 90px; display: flex; align-items: center; justify-content: center;
                  background: {FOND}; border-radius: 10px; color: #5b6b70; font-size: .85rem;
                  margin-bottom: .9rem; }}
  .vide {{ background: #fff; border-radius: 14px; padding: 2rem 1.2rem; text-align: center;
           color: #5b6b70; border: 2px dashed #c9dadd; }}
  .legende {{ font-size: .85rem; color: #5b6b70; margin-top: .3rem; }}
  .legende span {{ display: inline-block; width: .8rem; height: .8rem; border-radius: 50%;
                   margin: 0 .3rem -.08rem .8rem; }}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------ données

@st.cache_resource
def identifiants() -> Credentials:
    return Credentials.from_service_account_info(dict(st.secrets["gcp_service_account"]), scopes=SCOPES)


@st.cache_resource
def classeur():
    return gspread.authorize(identifiants()).open_by_key(st.secrets["sheet_id"])


@st.cache_data(ttl=120, show_spinner="Lecture du Google Sheet…")
def marchands() -> pd.DataFrame:
    df = pd.DataFrame([vars(m) for m in sheets.lire_carte(classeur())])
    df["date_acceptation"] = pd.to_datetime(df["date_acceptation"])
    df["photos"] = (df["photo_devanture"] != "").astype(int) + (df["photo_produits"] != "").astype(int)
    return df


@st.cache_data(ttl=120, show_spinner="Lecture du Journal…")
def contacts() -> list[stats.Contact]:
    return stats.lire_contacts(classeur())


@st.cache_data(ttl=120, show_spinner=False)
def listes() -> tuple[list[str], dict[str, int]]:
    c = classeur()
    return sheets.lire_listes(c).agents, stats.lire_objectifs(c)


def excel(table: pd.DataFrame) -> bytes:
    tampon = io.BytesIO()
    table.to_excel(tampon, index=False, sheet_name="Marchands")
    return tampon.getvalue()


@st.cache_data(ttl=24 * 3600, show_spinner="Chargement de la photo…")
def photo(id_fichier: str) -> bytes:
    """Par l'API Drive (dossier partagé avec le compte de service), sinon par le script Google."""
    try:
        return photos.lire_drive(AuthorizedSession(identifiants()), id_fichier)
    except Exception:
        if "photos_url" not in st.secrets:
            raise
        return photos.telecharger(st.secrets["photos_url"], st.secrets["photos_secret"], id_fichier)


def logo_html() -> str:
    if not LOGO.exists():
        return ""
    return f'<img src="data:image/png;base64,{base64.b64encode(LOGO.read_bytes()).decode()}" alt="eAriary">'


def kpi(valeur, libelle: str, couleur: str) -> str:
    return f'<div class="kpi" style="--c:{couleur}"><div class="v">{valeur}</div><div class="l">{libelle}</div></div>'


def carte(places: pd.DataFrame, choisi: str | None) -> folium.Map:
    """Carte Leaflet (sans WebGL) : un cercle par marchand, le marchand choisi en rouge."""
    # Tuiles OpenStreetMap (sans clé API, contrairement à CARTO), désaturées pour faire ressortir les points
    m = folium.Map(location=[-18.9, 47.0], zoom_start=6, tiles="OpenStreetMap",
                   prefer_canvas=True, control_scale=True)
    m.get_root().header.add_child(folium.Element(
        "<style>.leaflet-tile-pane{filter:saturate(.3) brightness(1.05)}"
        f".groupe{{background:{BLEU};color:#fff;border:3px solid rgba(255,255,255,.85);border-radius:50%;"
        "display:flex;align-items:center;justify-content:center;font:700 13px sans-serif;"
        "box-shadow:0 1px 4px rgba(0,0,0,.3)}</style>"))
    # Points regroupés (avec leur nombre) tant qu'on n'a pas zoomé jusqu'au quartier
    groupes = MarkerCluster(
        options={"disableClusteringAtZoom": 16, "showCoverageOnHover": False, "maxClusterRadius": 45},
        icon_create_function="""function(g){var n=g.getChildCount(),t=n<10?30:n<100?38:46;
          return L.divIcon({html:'<div class="groupe" style="width:'+t+'px;height:'+t+'px">'+n+'</div>',
                            className:'',iconSize:[t,t]});}""",
    ).add_to(m)
    for r in places.itertuples():
        info = (f"<b>{escape(r.nom)}</b><br>{escape(r.categorie)} · {escape(r.ville)}"
                f"<br><span style='opacity:.8'>{escape(r.agent)} · {r.date_txt}</span>")
        est_choisi = r.id == choisi
        folium.CircleMarker(
            [r.latitude, r.longitude], radius=10 if est_choisi else 7, weight=2, color="#fff",
            fill=True, fill_opacity=1 if est_choisi else .85,
            fill_color=ROUGE if est_choisi else (OLIVE if r.photos else BLEU),
            tooltip=folium.Tooltip(info, class_name="infobulle"),
        ).add_to(m if est_choisi else groupes)
    if not places.empty:
        m.fit_bounds([[places["latitude"].min(), places["longitude"].min()],
                      [places["latitude"].max(), places["longitude"].max()]], padding=(30, 30))
    return m


# ------------------------------------------------------------ sélection

ss = st.session_state
ss.setdefault("choisi", None)       # ID marchand affiché dans la fiche


def choix_tableau():
    lignes = ss.tableau.selection.get("rows", [])
    ss.choisi = ss.tableau_ids[lignes[0]] if lignes else None


# ------------------------------------------------------------ interface

st.markdown(f"""
<div class="entete">{logo_html()}
  <div><div class="titre">Carte des marchands onboardés</div>
  <div class="sous-titre">Marchands au statut « Accepté » et suivi des agents — Google Sheet Onboarding marchand</div></div>
</div>""", unsafe_allow_html=True)

try:
    tous = marchands()
    journal = contacts()
    agents_listes, objectifs = listes()
except Exception as e:  # secrets absents, Sheet non partagé, réseau...
    st.error("Connexion au Google Sheet impossible. Vérifiez les secrets et le partage du Sheet "
             f"avec le compte de service.\n\nDétail : {e}")
    st.stop()

aujourd_hui = datetime.now(TZ).date()

# Colonnes calculées pour l'onglet Marchands
bfm = stats.statut_bfm(journal)
tous["saisie_bfm"] = tous["id"].map(lambda i: bfm.get(i, sheets.BFM_A_SAISIR))
doublons = stats.groupes_doublons([sheets.Marchand(id=r.id, nom=r.nom, ville=r.ville, telephone=r.telephone)
                                   for r in tous.itertuples()])
tous["doublon"] = tous["id"].map(doublons).astype("Int64")

with st.sidebar:
    if LOGO.exists():
        st.image(str(LOGO))
    st.markdown("### Filtres des marchands")
    villes = st.multiselect("Ville", sorted(v for v in tous["ville"].unique() if v))
    categories = st.multiselect("Catégorie", sorted(c for c in tous["categorie"].unique() if c))
    agents = st.multiselect("Agent", sorted(a for a in tous["agent"].unique() if a))
    canaux = st.multiselect("Canal", sorted(c for c in tous["canal"].unique() if c))
    dates = tous["date_acceptation"].dropna()
    periode = None
    if not dates.empty:
        debut, fin = dates.min().date(), dates.max().date()
        periode = st.date_input("Période d'acceptation", value=(debut, fin),
                                min_value=debut, max_value=fin, format="DD/MM/YYYY")
    avec_photos = st.toggle("Avec photos uniquement")
    if st.button("Actualiser les données", width="stretch"):
        marchands.clear()
        contacts.clear()
        listes.clear()
        st.rerun()

df = tous
for col, valeurs in (("ville", villes), ("categorie", categories), ("agent", agents), ("canal", canaux)):
    if valeurs:
        df = df[df[col].isin(valeurs)]
if periode and len(periode) == 2:
    d = df["date_acceptation"]
    df = df[d.isna() | ((d >= pd.Timestamp(periode[0])) & (d <= pd.Timestamp(periode[1])))]
if avec_photos:
    df = df[df["photos"] > 0]


def afficher_fiche():
    fiche = tous[tous["id"] == ss.choisi]
    if fiche.empty:
        st.markdown('<div class="vide"><b>Aucun marchand sélectionné</b><br/>'
                    'Cliquez sur un point de la carte ou sur une ligne de la liste.</div>',
                    unsafe_allow_html=True)
        return
    m = fiche.iloc[0]
    lignes = [("Ville", m["ville"]), ("Téléphone", m["telephone"]), ("Agent", m["agent"]),
              ("Canal", m["canal"]),
              ("Accepté le", m["date_acceptation"].strftime("%d/%m/%Y") if pd.notna(m["date_acceptation"]) else ""),
              ("Saisie BFM", m["saisie_bfm"])]
    if pd.notna(m["latitude"]):
        lien = f"https://www.google.com/maps?q={m['latitude']},{m['longitude']}"
        lignes.append(("Position", f'<a href="{lien}" target="_blank">Ouvrir dans Google Maps</a>'))
    corps = "".join(f"<tr><td>{k}</td><td>{v if k == 'Position' else escape(str(v)) or '–'}</td></tr>"
                    for k, v in lignes)
    badge = f'<div class="badge">{escape(m["categorie"])}</div>' if m["categorie"] else ""

    # Photos en tête de fiche, côte à côte et de même hauteur
    vignettes = []
    for titre, lien in (("Devanture", m["photo_devanture"]), ("Produits", m["photo_produits"])):
        if not lien:
            continue
        try:
            img = base64.b64encode(photo(photos.id_drive(lien))).decode()
            vignettes.append(f'<figure><img src="data:image/jpeg;base64,{img}" alt="{titre}">'
                             f'<figcaption>{titre}</figcaption></figure>')
        except Exception:
            vignettes.append(f'<figure class="sans"><a href="{escape(lien)}" target="_blank">'
                             f'{titre} : voir dans Google Drive</a></figure>')
    galerie = (f'<div class="photos n{len(vignettes)}">{"".join(vignettes)}</div>' if vignettes
               else '<div class="photos-vide">Pas de photo pour ce marchand</div>')
    st.markdown(f'<div class="fiche">{galerie}<h3>{escape(m["nom"])}</h3>{badge}<table>{corps}</table></div>',
                unsafe_allow_html=True)


onglet_carte, onglet_marchands, onglet_agents = st.tabs(["🗺️ Carte", "📋 Marchands", "👥 Agents"])

# ------------------------------------------------------------ onglet Carte

with onglet_carte:
    places = df.dropna(subset=["latitude", "longitude"]).copy()
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(kpi(len(df), "marchands onboardés", BLEU), unsafe_allow_html=True)
    c2.markdown(kpi(len(places), "placés sur la carte", BLEU_FONCE), unsafe_allow_html=True)
    c3.markdown(kpi(int((df["photos"] > 0).sum()), "avec photos", OLIVE), unsafe_allow_html=True)
    c4.markdown(kpi(df["ville"].replace("", pd.NA).nunique(), "villes", ROUGE), unsafe_allow_html=True)
    st.write("")

    col_carte, col_fiche = st.columns([2.2, 1], gap="medium")
    with col_carte:
        places["date_txt"] = places["date_acceptation"].dt.strftime("%d/%m/%Y").fillna("")
        choisi = places[places["id"] == ss.choisi]
        centre = [choisi.iloc[0]["latitude"], choisi.iloc[0]["longitude"]] if not choisi.empty else None
        clic = st_folium(carte(places, ss.choisi), height=560, use_container_width=True, key="carte",
                         center=centre, zoom=16 if centre else None, returned_objects=["last_object_clicked"])
        # st_folium renvoie le dernier clic à chaque rendu : on ne traite que les nouveaux
        point = (clic or {}).get("last_object_clicked")
        if point and point != ss.get("dernier_clic"):
            ss.dernier_clic = point
            proches = places[((places["latitude"] - point["lat"]).abs() < 1e-6)
                             & ((places["longitude"] - point["lng"]).abs() < 1e-6)]
            if not proches.empty and proches.iloc[0]["id"] != ss.choisi:
                ss.choisi = proches.iloc[0]["id"]
                st.rerun()
        st.markdown(f'<div class="legende"><span style="background:{BLEU}"></span>Marchand'
                    f'<span style="background:{OLIVE}"></span>Avec photos'
                    f'<span style="background:{ROUGE}"></span>Sélectionné</div>', unsafe_allow_html=True)
        sans_position = len(df) - len(places)
        if sans_position:
            st.caption(f"{sans_position} marchand(s) sans position GPS : visibles dans l'onglet Marchands, "
                       "pas sur la carte.")
    with col_fiche:
        afficher_fiche()

# ------------------------------------------------------------ onglet Marchands

COLONNES_LISTE = {
    "nom": "Marchand", "categorie": "Catégorie", "ville": "Ville", "telephone": "Téléphone",
    "agent": "Agent", "canal": "Canal", "date_acceptation": "Accepté le", "saisie_bfm": "Saisie BFM",
    "photos": "Photos", "doublon": "Doublon", "latitude": "Latitude", "longitude": "Longitude",
    "maps": "Lien Maps",
}
PAR_DEFAUT = ["nom", "categorie", "ville", "telephone", "agent", "date_acceptation", "saisie_bfm", "photos"]

with onglet_marchands:
    r1, r2, r3 = st.columns([2.2, 1, 1])
    recherche = r1.text_input("Rechercher", placeholder="Nom, téléphone, ville, agent, catégorie…")
    filtre_bfm = r2.selectbox("Saisie BFM", ["Tous", sheets.BFM_A_SAISIR, sheets.BFM_DEJA_SAISI])
    incompletes = r3.multiselect("Fiches incomplètes", ["Sans GPS", "Sans photo", "Sans téléphone"])
    r4, r5 = st.columns([3.2, 1])
    colonnes = r4.multiselect("Colonnes", list(COLONNES_LISTE), default=PAR_DEFAUT,
                              format_func=COLONNES_LISTE.get)
    seulement_doublons = r5.toggle(f"Doublons probables ({len(doublons)})")

    liste = df.copy()
    if recherche:
        liste = liste[[stats.correspond(recherche, [r.nom, r.ville, r.agent, r.categorie], r.telephone)
                       for r in liste.itertuples()]]
    if filtre_bfm != "Tous":
        liste = liste[liste["saisie_bfm"] == filtre_bfm]
    if "Sans GPS" in incompletes:
        liste = liste[liste["latitude"].isna()]
    if "Sans photo" in incompletes:
        liste = liste[liste["photos"] == 0]
    if "Sans téléphone" in incompletes:
        liste = liste[liste["telephone"].str.strip() == ""]
    if seulement_doublons:
        liste = liste[liste["doublon"].notna()].sort_values(["doublon", "nom"])
    else:
        liste = liste.sort_values("date_acceptation", ascending=False, na_position="last")
    liste = liste.reset_index(drop=True)
    liste["maps"] = [f"https://www.google.com/maps?q={la},{lo}" if pd.notna(la) else None
                     for la, lo in zip(liste["latitude"], liste["longitude"])]
    colonnes = colonnes or ["nom"]

    col_liste, col_fiche2 = st.columns([2.2, 1], gap="medium")
    with col_liste:
        e1, e2, e3 = st.columns([2, 1, 1])
        e1.markdown(f"**{len(liste)} marchand(s)**")
        export = liste[colonnes].rename(columns=COLONNES_LISTE)
        if "Accepté le" in export:
            export["Accepté le"] = export["Accepté le"].dt.strftime("%d/%m/%Y")
        jour = aujourd_hui.isoformat()
        e2.download_button("⬇ Excel", excel(export), f"marchands-eariary-{jour}.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           width="stretch")
        e3.download_button("⬇ CSV", export.to_csv(index=False).encode("utf-8-sig"),
                           f"marchands-eariary-{jour}.csv", "text/csv", width="stretch")
        ss.tableau_ids = list(liste["id"])
        st.dataframe(
            liste[colonnes], hide_index=True, width="stretch", height=560, key="tableau",
            on_select=choix_tableau, selection_mode="single-row",
            column_config={
                **COLONNES_LISTE,
                "date_acceptation": st.column_config.DateColumn("Accepté le", format="DD/MM/YYYY"),
                "photos": st.column_config.NumberColumn("Photos", format="%d"),
                "doublon": st.column_config.NumberColumn("Doublon", format="%d",
                                                         help="Même n° = même téléphone ou même nom dans la ville"),
                "maps": st.column_config.LinkColumn("Lien Maps", display_text="Ouvrir"),
            },
        )
    with col_fiche2:
        afficher_fiche()

# ------------------------------------------------------------ onglet Agents

PERIODES = ["Aujourd'hui", "Hier", "7 jours", "Ce mois"]

with onglet_agents:
    choix = st.segmented_control("Période", PERIODES, default="Aujourd'hui", key="periode_agents") or "Aujourd'hui"
    debut_p, fin_p = {
        "Aujourd'hui": (aujourd_hui, aujourd_hui),
        "Hier": (aujourd_hui - timedelta(1), aujourd_hui - timedelta(1)),
        "7 jours": (aujourd_hui - timedelta(6), aujourd_hui),
        "Ce mois": (aujourd_hui.replace(day=1), aujourd_hui),
    }[choix]

    acceptations = [(r.agent, r.date_acceptation.date() if pd.notna(r.date_acceptation) else None)
                    for r in tous.itertuples()]
    lignes = stats.stats_agents(agents_listes, journal, acceptations, debut_p, fin_p, aujourd_hui, objectifs)
    retard, sans_date = stats.relances(journal, aujourd_hui)
    attente = stats.attente_bfm(journal, aujourd_hui)

    total_contacts = sum(l.contacts for l in lignes)
    total_acceptes = sum(l.acceptes for l in lignes)
    k = st.columns(6)
    k[0].markdown(kpi(total_contacts, "contacts", BLEU), unsafe_allow_html=True)
    k[1].markdown(kpi(total_acceptes, "acceptés", OLIVE), unsafe_allow_html=True)
    k[2].markdown(kpi(f"{total_acceptes / total_contacts:.0%}" if total_contacts else "–",
                      "taux d'acceptation", BLEU_FONCE), unsafe_allow_html=True)
    k[3].markdown(kpi(len(retard), "relances en retard", ROUGE), unsafe_allow_html=True)
    k[4].markdown(kpi(len(attente), "en attente BFM", OLIVE), unsafe_allow_html=True)
    if choix == "Aujourd'hui":
        k[5].markdown(kpi(sum(l.contacts == 0 for l in lignes), "agents sans saisie", ROUGE),
                      unsafe_allow_html=True)
    else:
        k[5].markdown(kpi(len(sans_date), "relances sans date", BLEU_FONCE), unsafe_allow_html=True)
    st.write("")

    tab = pd.DataFrame([{
        "Alerte": "⚠" if l.bloque else "", "Agent": l.agent, "Contacts": l.contacts,
        "Objectif": (min(1.0, l.contacts / l.objectif) if l.objectif else None),
        "Objectif (nb)": f"{l.contacts} / {l.objectif}" if l.objectif else "–",
        "Acceptés": l.acceptes, "Refusés": l.refuses, "À relancer": l.a_relancer,
        "Taux": l.taux * 100 if l.taux is not None else None,
        "Relances en retard": l.relances_retard,
        "Attente BFM": l.attente_bfm, "Attente max (j)": l.attente_max_jours or None,
        "Dernière saisie": stats.depuis(l.derniere_saisie, aujourd_hui),
        "7 jours": l.tendance,
    } for l in lignes])
    if tab.empty:
        st.info("Aucun agent dans l'onglet Listes du Google Sheet.")
    else:
        tab = tab.sort_values(["Alerte", "Contacts"], ascending=[False, False]).reset_index(drop=True)
        st.caption("⚠ : aucune saisie aujourd'hui, une relance en retard, ou un taux inférieur à la "
                   "moitié de celui de l'équipe (à partir de 5 contacts). Cliquez sur une ligne pour le détail.")
        sel = st.dataframe(
            tab, hide_index=True, width="stretch", key="tableau_agents",
            on_select="rerun", selection_mode="single-row",
            column_config={
                "Objectif": st.column_config.ProgressColumn("Objectif", min_value=0, max_value=1, format="percent"),
                "Taux": st.column_config.NumberColumn("Taux", format="%.0f %%"),
                "7 jours": st.column_config.LineChartColumn("7 jours", y_min=0),
            },
        )
        if not objectifs:
            st.caption("Pour afficher les objectifs : ajouter une colonne « Objectif » dans l'onglet Listes "
                       "(contacts par jour, sur la ligne de chaque agent).")

        rangs = sel.selection.get("rows", []) if sel else []
        if rangs:
            agent = tab.iloc[rangs[0]]["Agent"]
            st.markdown(f"### {agent}")
            siens = [c for c in journal if c.agent == agent and debut_p <= c.date <= fin_p]
            d1, d2, d3 = st.tabs([f"Contacts ({len(siens)})",
                                  f"Relances en retard ({sum(c.agent == agent for c in retard)})",
                                  f"Attente BFM ({sum(c.agent == agent for c, _ in attente)})"])

            def table_contacts(lst, nom, extra=None):
                t = pd.DataFrame([{
                    "Date": c.date.strftime("%d/%m/%Y"), "Marchand": c.marchand, "Ville": c.ville,
                    "Téléphone": c.telephone, "Canal": c.canal, "Résultat": c.resultat,
                    "Rappel": c.date_rappel.strftime("%d/%m/%Y") if c.date_rappel else "",
                    **(extra(c) if extra else {}),
                } for c in lst])
                if t.empty:
                    st.caption("Rien à afficher.")
                    return
                st.dataframe(t, hide_index=True, width="stretch")
                st.download_button("⬇ CSV", t.to_csv(index=False).encode("utf-8-sig"),
                                   f"{nom}-{agent}-{aujourd_hui.isoformat()}.csv", "text/csv", key=f"dl-{nom}")

            with d1:
                table_contacts(sorted(siens, key=lambda c: (c.date, c.ligne), reverse=True), "contacts")
            with d2:
                table_contacts([c for c in retard if c.agent == agent], "relances",
                               lambda c: {"Retard (j)": (aujourd_hui - c.date_rappel).days})
            with d3:
                jours_attente = {c.ligne: j for c, j in attente}
                table_contacts([c for c, _ in attente if c.agent == agent], "attente-bfm",
                               lambda c: {"Attente (j)": jours_attente[c.ligne]})
