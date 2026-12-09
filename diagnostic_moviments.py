"""Pantalla de només lectura per inspeccionar moviments econòmics."""

from datetime import date

import pandas as pd
import streamlit as st

from auth import load_data
from normalitzacio_moviments import (
    SERVEIS_CANONICS,
    VERSIO_ESQUEMA_DIAGNOSTIC,
    diagnosticar_moviments_economics,
)
from historic_pagaments import construir_historic_pagaments
from prediccio_pagaments import (
    MODELS_IMPORT,
    MODELS_OCURRENCIA,
    agregar_totals_prediccio_per_servei,
    predecir_pagaments,
)


st.set_page_config(page_title="Diagnòstic de moviments", layout="wide")
st.title("Diagnòstic de moviments econòmics")
st.caption(
    "La data mostrada és la data registrada a Sheets. No s'interpreta com a "
    "pagament confirmat ni es mou cap càrrec entre mesos."
)


def _llegir_font_sheets():
    """Construeix credencials només quan l'usuari demana explícitament la lectura."""
    credentials = {
        "type": st.secrets["type"],
        "project_id": st.secrets["project_id"],
        "private_key_id": st.secrets["private_key_id"],
        "private_key": st.secrets["private_key"].replace("\\\\n", "\\n"),
        "client_email": st.secrets["client_email"],
        "client_id": st.secrets["client_id"],
        "auth_uri": st.secrets["auth_uri"],
        "token_uri": st.secrets["token_uri"],
        "auth_provider_x509_cert_url": st.secrets[
            "auth_provider_x509_cert_url"
        ],
        "client_x509_cert_url": st.secrets["client_x509_cert_url"],
    }
    spreadsheet_id = st.secrets["INPUT_SPREADSHEET_ID"]
    return credentials, spreadsheet_id


if st.button("Llegir moviments de DATA", type="primary"):
    try:
        credentials, spreadsheet_id = _llegir_font_sheets()
        originals = load_data(credentials, spreadsheet_id, sheet_name="DATA")
        diagnostic = diagnosticar_moviments_economics(originals)
    except Exception:
        st.error(
            "No s'han pogut llegir els moviments. Revisa l'accés configurat "
            "i torna-ho a provar. No s'ha escrit cap dada."
        )
    else:
        st.session_state["diagnostic_moviments_originals"] = originals.copy(deep=True)
        st.session_state["diagnostic_moviments_resultat"] = diagnostic
        st.session_state["diagnostic_moviments_esquema_version"] = VERSIO_ESQUEMA_DIAGNOSTIC


if "diagnostic_moviments_resultat" not in st.session_state:
    st.info("Prem el botó per llegir una vegada la pestanya DATA.")
    st.stop()

diagnostic = st.session_state["diagnostic_moviments_resultat"]
originals_export = st.session_state.get("diagnostic_moviments_originals")
if isinstance(originals_export, pd.DataFrame):
    st.download_button(
        "Descarregar moviments originals per al diagnòstic local",
        originals_export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
        "moviments_data.csv", "text/csv",
        help="Export local de només lectura; no modifica DATA. Les observacions no es mostren en aquesta pantalla.",
    )
if st.session_state.get("diagnostic_moviments_esquema_version") != VERSIO_ESQUEMA_DIAGNOSTIC:
    originals_en_cache = st.session_state.get("diagnostic_moviments_originals")
    if not isinstance(originals_en_cache, pd.DataFrame):
        st.error(
            "El diagnòstic de la sessió té un esquema antic i no hi ha una còpia "
            "local de les dades per actualitzar-lo. Prem el botó de lectura per "
            "tornar a carregar DATA."
        )
        st.stop()
    diagnostic = diagnosticar_moviments_economics(originals_en_cache)
    st.session_state["diagnostic_moviments_resultat"] = diagnostic
    st.session_state["diagnostic_moviments_esquema_version"] = VERSIO_ESQUEMA_DIAGNOSTIC

resum = diagnostic["resum_general"].iloc[0]
preparats = diagnostic["moviments_preparats"]
camps = diagnostic["columnes_derivades"]

st.subheader("A. Resum general")
st.write({
    "Moviments originals": int(resum["moviments_originals"]),
    "Interval de dates registrades": (
        resum["data_minima"], resum["data_maxima"]
    ),
    "Dates vàlides / absents / invàlides / esquema incomplet": (
        int(resum["dates_valides"]), int(resum["dates_absents"]),
        int(resum["dates_invalides"]), int(resum["dates_esquema_incomplet"]),
    ),
    "Imports vàlids / absents / invàlids / esquema incomplet": (
        int(resum["imports_valids"]), int(resum["imports_absents"]),
        int(resum["imports_invalids"]), int(resum["imports_esquema_incomplet"]),
    ),
    "Suma dels imports vàlids (EUR; pot ser parcial)": resum["import_total_valid"],
    "Columnes esperades absents": diagnostic["columnes_esquema_absents"],
    "Registres amb Obs / sense Obs": (
        int(resum["obs_amb_valor"]), int(resum["obs_sense_valor"]),
    ),
})
st.write("Distribució dels valors de Tipus")
st.write(diagnostic["distribucio_tipus"])

st.subheader("B. Inventari de categories i conceptes")
st.write(diagnostic["inventari_tipus_categoria_concepte"])

st.subheader("C. Moviments candidats a serveis")
st.caption(
    "Els candidats prioritaris són Fixe / Serveis i els conceptes canònics. "
    "Les variants són pistes per revisar; no assignen companyia."
)
st.write("Variants o conceptes relacionats en altres combinacions de camps")
st.write(diagnostic["variants_serveis"])

st.subheader("D. Històric dels serveis candidats")
st.write(diagnostic["historics_serveis"])

st.subheader("E. Diagnòstic temporal")
st.write("Distribució per dia del mes i servei")
st.write(diagnostic["distribucio_dia_mes_servei"])
st.write("Moviments candidats registrats el dia 1, per any i servei")
st.write(diagnostic["resum_dia_1_per_any_servei"])
st.write("Detall dels moviments candidats registrats el dia 1")
st.write(diagnostic["moviments_serveis_dia_1"])

st.subheader("F. Qualitat i ambigüitats")
st.write("Dates o imports absents, invàlids o amb esquema incomplet")
st.write(diagnostic["qualitat_dates_imports"])
st.write("Possibles signatures repetides; es conserven tots els registres")
st.write(diagnostic["repeticions_potencials"])

st.subheader("G. Històric mensual de pagaments")
st.caption(
    "Agregació de moviments registrats a DATA. La data no és una confirmació "
    "bancària. La completesa és la política declarada pel propietari; la "
    "representativitat i l'aptitud predictiva es valoren separadament."
)
historic_pagaments = construir_historic_pagaments(
    st.session_state["diagnostic_moviments_originals"],
    data_referencia=date.today(),
)
st.write({
    "Data de referència": historic_pagaments["data_referencia"],
    "Últim mes complet segons la política vigent": historic_pagaments["mes_complet_mes_recent"],
    "Retard configurat (mesos tancats)": historic_pagaments["retard_mesos_complets"],
    "Completesa declarada": "transició (01/2022–06/2023) i prioritari (des de 07/2023)",
})
st.write(
    "Resum per servei: imports totals observats cobreixen tots els mesos amb registre; "
    "els camps amb «mesos_complets» només sumen mesos complets. Els provisionals/parcials "
    "es mostren a part."
)
st.write(historic_pagaments["resum_per_servei"])
st.write(
    "Cobertura i imports per servei/període: els camps «observades» poden incloure "
    "mesos incomplets; els camps «només_mesos_complets» els exclouen."
)
st.write(historic_pagaments["resum_per_servei_i_periode"])
historic_detail = historic_pagaments["historic_mensual"]
historical_filters = st.columns(2)
historical_services = historical_filters[0].multiselect(
    "Serveis de l'històric", SERVEIS_CANONICS,
    default=SERVEIS_CANONICS, key="historic_pagaments_serveis",
)
historical_period = historical_filters[1].selectbox(
    "Període de l'històric", ["Tots", "transicio_2022_2023_06", "prioritari_des_de_2023_07"],
    key="historic_pagaments_periode",
)
historic_detail = historic_detail.loc[historic_detail["servei"].isin(historical_services)]
if historical_period != "Tots":
    historic_detail = historic_detail.loc[historic_detail["periode_historic"].eq(historical_period)]
st.write("Sèrie mensual cronològica: sortides, entrades, despesa neta i ocurrència.")
st.write(historic_detail)
st.write("Ingressos registrats per servei/mes — no classificats automàticament com a devolucions confirmades.")
st.write(historic_detail.loc[historic_detail["moviments_entrada"].fillna(0).gt(0)])
st.write("Incidències de data/import o sentit econòmic no determinat.")
st.write(historic_pagaments["incidencies_qualitat"])
st.write("Correccions manuals i traçabilitat conservades de la fase 2.4.")
st.write(historic_pagaments["correccions_aplicades_i_auditoria"])
st.write("Reconciliació entre imports individuals classificables i totals agregables (tolerància absoluta 0,005 EUR).")
st.write(historic_pagaments["reconciliacio_imports"])
st.caption(
    "La declaració de completesa no és una comprovació independent amb extractes. "
    "Els mesos complets sense moviments s'interpreten com a zero registres per servei; "
    "les sèries poden no ser representatives ni aptes per predir."
)

st.subheader("H. Prediccions inicials de sortides econòmiques")
st.caption(
    "Models de referència sobre mesos complets. P(ocurrència) × mediana "
    "condicional és un import ponderat, no necessàriament l'esperança "
    "matemàtica ni la moda monetària. Cap resultat acredita un càrrec bancari futur."
)
prediccions_pagaments = predecir_pagaments(historic_pagaments)
st.write({
    "Mesos d'entrenament": prediccions_pagaments["periode_entrenament"],
    "Inclou transició": prediccions_pagaments["incloure_transicio"],
    "Horitzó": f"{prediccions_pagaments['horitzo_meses']} mesos naturals després del mes de referència",
    "Data de referència": prediccions_pagaments["data_referencia"],
    "Últim mes complet": prediccions_pagaments["ultim_mes_complet"],
})
st.write("Models d'ocurrència: suficiencia, observacions recents i fase inferida.")
st.write(prediccions_pagaments["models_ocurrencia"])
st.write("Models d'import condicionat a sortida: recompte, finestra i suficiència.")
st.write(prediccions_pagaments["models_import"])
prediction_filters = st.columns(len(SERVEIS_CANONICS))
selection_by_service = {}
for index, service in enumerate(SERVEIS_CANONICS):
    with prediction_filters[index]:
        st.write(service)
        selected_occurrence_model = st.selectbox(
            f"Ocurrència — {service}", MODELS_OCURRENCIA, index=2,
            key=f"prediccio_pagaments_model_ocurrencia_{service}",
        )
        selected_amount_model = st.selectbox(
            f"Import — {service}", MODELS_IMPORT, index=0,
            key=f"prediccio_pagaments_model_import_{service}",
        )
    selection_by_service[service] = {
        "model_ocurrencia": selected_occurrence_model,
        "model_import": selected_amount_model,
    }
forecast_table = prediccions_pagaments["prediccions_mensuals"]
selected_frames = []
for service, models in selection_by_service.items():
    selected_frames.append(forecast_table.loc[
        forecast_table["servei"].eq(service)
        & forecast_table["model_ocurrencia"].eq(models["model_ocurrencia"])
        & forecast_table["model_import"].eq(models["model_import"])
    ])
forecast_table = pd.concat(selected_frames, ignore_index=True)
forecast_columns = [
    "servei", "mes_objectiu", "probabilitat_ocurrencia_sortida",
    "ocurrencia_prevista", "import_condicional_pagament_eur",
    "import_ponderat_per_probabilitat_eur", "import_calendari_mes_probable_eur",
    "n_observacions_entrenament_ocurrencia", "n_observacions_entrenament_import",
    "estat_suficiencia", "estat_suficiencia_import", "limitacions",
]
st.write("Probabilitat, import condicional, import ponderat i calendari més probable són camps diferents.")
st.write(forecast_table[forecast_columns])
selected_totals = agregar_totals_prediccio_per_servei(
    prediccions_pagaments["prediccions_mensuals"], selection_by_service
)
st.write("Totals mensuals amb la selecció independent de models de cada servei; es mostren només si tots quatre totals són vàlids.")
st.write(selected_totals["totals_mensuals"])
st.write("Totals anuals disponibles només per anys naturals complets coberts per l'horitzó.")
st.write(selected_totals["totals_anuals"])
st.write("Mesos provisionals/parcials observats, conservats fora de l'entrenament.")
st.write(prediccions_pagaments["observacions_provisionals_parcials_no_entrenament"])
st.write(prediccions_pagaments["notes_metodologiques"])

st.subheader("I. Detall cronològic dels moviments candidats")
detail = preparats.loc[
    preparats[camps["prioritat_servei"]].isin(
        ["prioritari", "possible_relacionat", "ambigui", "ingres_associat"]
    )
].copy()
detail["_servei_filtre"] = detail[camps["servei"]].astype("string")
ambigui = detail[camps["servei"]].isna()
detail.loc[ambigui, "_servei_filtre"] = (
    "ambigües: " + detail.loc[ambigui, camps["serveis"]].astype("string").fillna("")
)

servei_options = sorted(detail["_servei_filtre"].dropna().unique().tolist())
filtres = st.columns(4)
serveis_sel = filtres[0].multiselect(
    "Servei o candidat", servei_options, default=servei_options,
    key="diagnostic_moviments_servei",
)
detail = detail.loc[detail["_servei_filtre"].isin(serveis_sel)].copy()

valid_dates = detail[camps["data"]].dropna()
if valid_dates.empty:
    filtres[1].write("Període: sense dates vàlides")
else:
    start_default = valid_dates.min().date()
    end_default = valid_dates.max().date()
    period = filtres[1].date_input(
        "Període de data registrada",
        value=(start_default, end_default),
        key="diagnostic_moviments_periode",
    )
    if isinstance(period, (tuple, list)) and len(period) == 2:
        start, end = pd.Timestamp(period[0]), pd.Timestamp(period[1])
        detail = detail.loc[
            detail[camps["data"]].isna()
            | detail[camps["data"]].between(start, end, inclusive="both")
        ].copy()

sign_options = ["positive", "negative", "zero", "absent", "invalid"]
signs_sel = filtres[2].multiselect(
    "Signe / estat de l'import", sign_options, default=sign_options,
    key="diagnostic_moviments_signes",
)
detail = detail.loc[detail[camps["signe"]].isin(signs_sel)].copy()
day1_filter = filtres[3].selectbox(
    "Dia 1", ["Tots", "Només dia 1", "Exclou dia 1"],
    key="diagnostic_moviments_dia_1",
)
if day1_filter == "Només dia 1":
    detail = detail.loc[detail[camps["dia_1"]]].copy()
elif day1_filter == "Exclou dia 1":
    detail = detail.loc[~detail[camps["dia_1"]]].copy()

detail = detail.sort_values(camps["data"], na_position="last")
detail_columns = [
    camps["referencia"], camps["data"], "Import", "Tipus", "Categoria",
    "Concepte", "Obs", camps["estat_import"], camps["signe"],
    camps["serveis"], camps["servei"], camps["prioritat_servei"],
    camps["sentit"], camps["import_signe"],
]
detail_columns = [column for column in detail_columns if column in detail.columns]
st.write(detail[detail_columns].rename(columns={
    camps["referencia"]: "referencia_fila_lectura",
    camps["data"]: "data_registre_economic",
    camps["estat_import"]: "estat_import",
    camps["signe"]: "signe_import",
    camps["serveis"]: "serveis_candidats",
    camps["servei"]: "servei_candidat",
    camps["prioritat_servei"]: "tipus_candidat_servei",
    camps["sentit"]: "sentit_economic",
    camps["import_signe"]: "import_amb_signe_economic",
}))
