"""Pantalla Streamlit per al diagnòstic de backtesting de pagaments.

La lectura a DATA i l'execució del càlcul són accions explícites i separades.
"""

from __future__ import annotations

from datetime import date
import hashlib
import json

import pandas as pd
import streamlit as st

from auth import load_data
from backtesting_pagaments import (
    CONFIGURACIO_MODELS_RESERVATS,
    HORITZONS_PER_DEFECTE,
    MESOS_VALIDACIO_RESERVADA,
    ORIGEN_PLANIFICACIO_FIX,
    ORIGENS_VALIDACIO_MENSUAL,
    RETARDS_VALIDACIO_RESERVADA,
    VERSIO_ESQUEMA_BACKTEST,
    VERSIO_VALIDACIO_RESERVADA,
    backtest_pagaments,
    construir_comparacio_compacta,
    filtrar_detall_backtesting,
    generar_origenes_potencials,
    validar_mostra_reservada,
)
from historic_pagaments import construir_historic_pagaments
from incertesa_pagaments import (
    VERSIO_CALCUL_INCERTESA,
    avaluar_acumulats_reservats,
    avaluar_marges_reservats,
    avaluar_prequential,
    construir_mostra_residus,
    construir_prediccio_actual,
    construir_residus_acumulats,
    resumir_residus,
    resumir_residus_acumulats,
)
from normalitzacio_moviments import SERVEIS_CANONICS


st.set_page_config(page_title="Backtesting de pagaments", layout="wide")
st.title("Diagnòstic de backtesting de pagaments")
st.caption(
    "S'avaluen sortides econòmiques registrades a DATA; no són pagaments bancaris verificats. "
    "La lectura externa només es fa amb el botó explícit."
)


def _llegir_font_sheets():
    """Construeix les credencials només quan l'usuari activa la lectura."""
    credentials = {
        "type": st.secrets["type"],
        "project_id": st.secrets["project_id"],
        "private_key_id": st.secrets["private_key_id"],
        "private_key": st.secrets["private_key"].replace("\\\\n", "\\n"),
        "client_email": st.secrets["client_email"],
        "client_id": st.secrets["client_id"],
        "auth_uri": st.secrets["auth_uri"],
        "token_uri": st.secrets["token_uri"],
        "auth_provider_x509_cert_url": st.secrets["auth_provider_x509_cert_url"],
        "client_x509_cert_url": st.secrets["client_x509_cert_url"],
    }
    return credentials, st.secrets["INPUT_SPREADSHEET_ID"]


def _fingerprint(frame: pd.DataFrame) -> str:
    values = pd.util.hash_pandas_object(frame, index=True).values.tobytes()
    schema = repr((tuple(frame.columns), tuple(map(str, frame.dtypes)))).encode("utf-8")
    return hashlib.sha256(schema + values).hexdigest()


def _config_key(data_key: str, reference: date, development_end: date, delay: int) -> str:
    config = {
        "data": data_key,
        "data_referencia": reference.isoformat(),
        "data_final_desenvolupament": development_end.isoformat(),
        "retard_mesos_complets": delay,
        "horitzons_puntuals": HORITZONS_PER_DEFECTE,
        "horitzons_acumulats": (3, 6, 12),
        "entrenaments_transicio": (False, True),
        "finestres_ocurrencia": (6, 12),
        "minim_mesos_entrenament": 8,
        "minim_casos_metriques": 6,
        "versio_esquema_backtest": VERSIO_ESQUEMA_BACKTEST,
    }
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode("utf-8")).hexdigest()


def _reserved_config_key(data_key: str, reference: date) -> str:
    config = {
        "data": data_key,
        "data_referencia": reference.isoformat(),
        "models": CONFIGURACIO_MODELS_RESERVATS,
        "retards": RETARDS_VALIDACIO_RESERVADA,
        "origen_mensual": [value.isoformat() for value in ORIGENS_VALIDACIO_MENSUAL],
        "origen_fix": ORIGEN_PLANIFICACIO_FIX.isoformat(),
        "objectius": [value.isoformat() for value in MESOS_VALIDACIO_RESERVADA],
        "finestra_ocurrencia_meses": 12,
        "incloure_transicio": False,
        "versio": VERSIO_VALIDACIO_RESERVADA,
    }
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode("utf-8")).hexdigest()


if st.button("Llegir moviments de DATA", type="primary"):
    try:
        credentials, spreadsheet_id = _llegir_font_sheets()
        loaded = load_data(credentials, spreadsheet_id, sheet_name="DATA")
        if not isinstance(loaded, pd.DataFrame):
            loaded = pd.DataFrame(loaded)
        st.session_state["backtest_pagaments_moviments_originals"] = loaded.copy(deep=True)
        st.session_state["backtest_pagaments_fingerprint"] = _fingerprint(loaded)
        st.session_state.pop("backtest_pagaments_historic_cache", None)
        st.session_state.pop("backtest_pagaments_resultat", None)
        st.session_state.pop("backtest_pagaments_resultat_key", None)
        st.session_state.pop("incertesa_pagaments_resultat", None)
        st.session_state.pop("incertesa_pagaments_resultat_key", None)
    except Exception:
        st.error("No s'han pogut llegir els moviments. Revisa l'accés i torna-ho a provar; no s'ha escrit cap dada.")
    else:
        st.success(f"Lectura completada: {len(loaded)} files guardades a la sessió local.")


originals = st.session_state.get("backtest_pagaments_moviments_originals")
if not isinstance(originals, pd.DataFrame):
    st.info("Prem «Llegir moviments de DATA» per carregar una còpia local abans de calcular el backtest.")
    st.stop()

try:
    current_fingerprint = _fingerprint(originals)
except Exception:
    st.error("No s'ha pogut verificar la còpia de dades de la sessió. Torna a llegir DATA explícitament.")
    st.stop()
if current_fingerprint != st.session_state.get("backtest_pagaments_fingerprint"):
    st.session_state.pop("backtest_pagaments_historic_cache", None)
    st.session_state.pop("backtest_pagaments_resultat", None)
    st.session_state.pop("backtest_pagaments_resultat_key", None)
    st.session_state.pop("incertesa_pagaments_resultat", None)
    st.session_state.pop("incertesa_pagaments_resultat_key", None)
    st.session_state["backtest_pagaments_fingerprint"] = current_fingerprint

config_columns = st.columns(3)
reference_date = config_columns[0].date_input(
    "Data de referència de l'històric", value=date(2026, 12, 4), key="backtest_data_referencia"
)
development_end = config_columns[1].date_input(
    "Últim mes objectiu de desenvolupament", value=date(2026, 2, 28),
    min_value=date(2022, 1, 1), max_value=date(2026, 2, 28), key="backtest_data_final_desenvolupament",
)
delay = config_columns[2].selectbox(
    "Retard de completesa (mesos)", options=(0, 1, 2), index=1,
    key="backtest_retard_completesa",
)

st.caption(
    "Mostra de desenvolupament: objectius fins al mes seleccionat (per defecte febrer de 2026). "
    "Març–abril de 2026 són separació i maig–octubre de 2026 és reserva final; aquests mesos "
    "no participen en mètriques, comparació ni selecció d'aquesta pantalla. La reserva no és "
    "completament cega: el propietari ja ha inspeccionat l'històric general."
)

current_config_key = _config_key(current_fingerprint, reference_date, development_end, delay)
previous_result_key = st.session_state.get("backtest_pagaments_resultat_key")
if previous_result_key is not None and previous_result_key != current_config_key:
    st.session_state.pop("backtest_pagaments_resultat", None)
    st.session_state.pop("backtest_pagaments_resultat_key", None)
run_backtest = st.button("Executar backtesting localment", type="primary")
if run_backtest:
    cache_key = (current_fingerprint, reference_date.isoformat(), int(delay))
    cached = st.session_state.get("backtest_pagaments_historic_cache")
    if not isinstance(cached, dict) or cached.get("key") != cache_key:
        with st.spinner("Construint l'històric mensual..."):
            historic = construir_historic_pagaments(
                originals, data_referencia=reference_date, retard_mesos_complets=int(delay)
            )
        st.session_state["backtest_pagaments_historic_cache"] = {"key": cache_key, "value": historic}
    else:
        historic = cached["value"]

    origin_config = generar_origenes_potencials(
        historic,
        data_objectiu_final=development_end,
        horitzons=HORITZONS_PER_DEFECTE,
        minim_mesos_entrenament=8,
    )
    if not origin_config["origenes"]:
        st.error("No hi ha prou mesos prioritaris complets per generar cap origen potencial.")
        st.stop()
    with st.spinner("Reentrenant els models per origen i calculant les mètriques de desenvolupament..."):
        result = backtest_pagaments(
            historic,
            dates_origen=origin_config["origenes"],
            horitzons=HORITZONS_PER_DEFECTE,
            incloure_transicio=(False, True),
            finestres_ocurrencia_meses=(6, 12),
            data_avaluacio=development_end,
            minim_casos_metriques=6,
            minim_mesos_entrenament=8,
            opcions_model={"minim_observacions_mensual": 8, "minim_observacions_freq": 6},
        )
    result["configuracio_origenes"] = origin_config
    st.session_state["backtest_pagaments_resultat"] = result
    st.session_state["backtest_pagaments_resultat_key"] = current_config_key


st.header("Validació temporal reservada")
st.write("Configuració fixada abans de l'avaluació:")
st.write("; ".join(
    f"{service}: {values['model_ocurrencia']} + {values['model_import']}"
    for service, values in CONFIGURACIO_MODELS_RESERVATS.items()
))
st.caption(
    "Entrenament prioritari des de juliol de 2023; finestra d'ocurrència de 12 mesos; "
    "mínims actuals dels models; retards 0 i 1 per separat. Reentrenament mensual: "
    "orígens abril–setembre de 2026. Planificació: origen únic abril de 2026, objectius "
    "maig–octubre de 2026. La reserva ja havia estat inspeccionada en l'històric general; "
    "la mostra no permet una validació anual independent. Les dates de DATA no acrediten "
    "càrrecs bancaris i els retards simulats no reconstrueixen snapshots històrics de DATA."
)
reserved_key = _reserved_config_key(current_fingerprint, reference_date)
if st.session_state.get("validacio_reservada_resultat_key") not in (None, reserved_key):
    st.session_state.pop("validacio_reservada_resultat", None)
    st.session_state.pop("validacio_reservada_resultat_key", None)

if st.button("Executar validació reservada", type="primary", key="executar_validacio_reservada"):
    historic_by_delay = {}
    try:
        historic_cache = st.session_state.get("validacio_reservada_historics_cache")
        if not isinstance(historic_cache, dict) or historic_cache.get("key") != (current_fingerprint, reference_date.isoformat()):
            for fixed_delay in RETARDS_VALIDACIO_RESERVADA:
                historic_by_delay[fixed_delay] = construir_historic_pagaments(
                    originals, data_referencia=reference_date,
                    retard_mesos_complets=fixed_delay,
                )
            st.session_state["validacio_reservada_historics_cache"] = {
                "key": (current_fingerprint, reference_date.isoformat()),
                "value": historic_by_delay,
            }
        else:
            historic_by_delay = historic_cache["value"]
        reserved_result = validar_mostra_reservada(historic_by_delay)
    except Exception:
        st.error("No s'ha pogut calcular la validació reservada a partir de la còpia local carregada.")
    else:
        st.session_state["validacio_reservada_resultat"] = reserved_result
        st.session_state["validacio_reservada_resultat_key"] = reserved_key

reserved_result = st.session_state.get("validacio_reservada_resultat")
if isinstance(reserved_result, dict) and st.session_state.get("validacio_reservada_resultat_key") == reserved_key:
    st.subheader("A. Resum mensual per servei i retard")
    st.write(reserved_result["resum_validacio_mensual"])
    st.subheader("B. Prediccions mensuals i resultats reals")
    detail_columns = [
        "tipus_validacio", "retard_mesos_complets", "data_origen", "ultim_mes_complet_entrenament",
        "mes_objectiu", "servei", "model_ocurrencia", "model_import",
        "ocurrencia_real", "ocurrencia_prevista", "import_condicional_previst_eur",
        "import_real_sortides_eur", "import_ponderat_previst_eur",
        "import_calendari_probable_previst_eur", "estat_model_ocurrencia",
    ]
    st.write(reserved_result["detall_mensual"][detail_columns])
    st.subheader("C. Acumulats de l'origen fix d'abril: 3 i 6 mesos")
    st.write(reserved_result["resum_acumulat_planificacio"])
    st.subheader("D. Despesa conjunta i comparació aparellada dels retards")
    st.write(reserved_result["despesa_conjunta_i_retards"])

st.header("Incertesa predictiva empírica")
st.caption(
    "Caracterització dels errors fora de mostra dels quatre models baseline, amb objectius de desenvolupament "
    "fins a febrer de 2026. Els marges no són intervals de confiança ni garanteixen cobertura; "
    "les dates de DATA no acrediten càrrecs bancaris. La reserva maig–octubre de 2026 ja havia estat inspeccionada."
)
uncertainty_delay = st.selectbox(
    "Retard per a la previsió actual", options=(1, 0), index=0,
    format_func=lambda value: f"{value} mes(os)" + (" (conservador, predeterminat)" if value == 1 else " (mes anterior confirmat complet)"),
    key="incertesa_retard_previsio_actual",
)
uncertainty_key = hashlib.sha256(json.dumps({
    "dades": current_fingerprint,
    "referencia": reference_date.isoformat(),
    "final_desenvolupament": development_end.isoformat(),
    "versio": VERSIO_CALCUL_INCERTESA,
}, sort_keys=True).encode("utf-8")).hexdigest()
if st.session_state.get("incertesa_pagaments_resultat_key") != uncertainty_key:
    st.session_state.pop("incertesa_pagaments_resultat", None)

if st.button("Calcular caracterització de la incertesa", key="calcular_incertesa_pagaments"):
    try:
        history_key = (current_fingerprint, reference_date.isoformat())
        cached_histories = st.session_state.get("incertesa_pagaments_historics_cache")
        if not isinstance(cached_histories, dict) or cached_histories.get("key") != history_key:
            histories = {
                delay_value: construir_historic_pagaments(
                    originals, data_referencia=reference_date, retard_mesos_complets=delay_value
                )
                for delay_value in (0, 1)
            }
            st.session_state["incertesa_pagaments_historics_cache"] = {"key": history_key, "value": histories}
        else:
            histories = cached_histories["value"]

        backtests_by_delay = {}
        existing_result = st.session_state.get("backtest_pagaments_result")
        existing_key = st.session_state.get("backtest_pagaments_resultat_key")
        existing_origin_config = existing_result.get("configuracio_origenes", {}) if isinstance(existing_result, dict) else {}
        for delay_value in (0, 1):
            if existing_key == current_config_key and existing_origin_config.get("retard_mesos_complets") == delay_value:
                backtests_by_delay[delay_value] = existing_result
                continue
            origin_config = generar_origenes_potencials(
                histories[delay_value], data_objectiu_final=development_end,
                horitzons=HORITZONS_PER_DEFECTE, minim_mesos_entrenament=8,
            )
            backtests_by_delay[delay_value] = backtest_pagaments(
                histories[delay_value], dates_origen=origin_config["origenes"],
                horitzons=HORITZONS_PER_DEFECTE, incloure_transicio=(False,),
                finestres_ocurrencia_meses=(12,), data_avaluacio=development_end,
                minim_casos_metriques=6, minim_mesos_entrenament=8,
                opcions_model={"minim_observacions_mensual": 8, "minim_observacions_freq": 6},
            )
        residuals = construir_mostra_residus(backtests_by_delay, ultim_mes_desenvolupament="2026-02-01")
        monthly_stats = resumir_residus(residuals)
        cumulative_residuals = construir_residus_acumulats(residuals)
        cumulative_stats = resumir_residus_acumulats(cumulative_residuals)
        reserve = st.session_state.get("validacio_reservada_resultat")
        if not isinstance(reserve, dict) or st.session_state.get("validacio_reservada_resultat_key") != reserved_key:
            reserve = validar_mostra_reservada(histories)
        reserve_margins = avaluar_marges_reservats(reserve["detall_mensual"], monthly_stats)
        reserve_accumulated_margins = avaluar_acumulats_reservats(
            reserve["resum_acumulat_planificacio"], cumulative_stats
        )
        prequential = avaluar_prequential(residuals)
        current_forecasts = {
            delay_value: construir_prediccio_actual(
                histories, data_referencia=reference_date, retard=delay_value,
                resum_mensual=monthly_stats, resum_acumulat=cumulative_stats,
            )
            for delay_value in (0, 1)
        }
        st.session_state["incertesa_pagaments_resultat"] = {
            "mostra_residus": residuals,
            "resum_mensual": monthly_stats,
            "residus_acumulats": cumulative_residuals,
            "resum_acumulat": cumulative_stats,
            "avaluacio_reservada": reserve_margins,
            "avaluacio_acumulada_reservada": reserve_accumulated_margins,
            "avaluacio_prequential": prequential,
            "previsio_actual_per_retard": current_forecasts,
            "data_referencia": reference_date,
            "ultim_mes_desenvolupament": development_end,
        }
        st.session_state["incertesa_pagaments_resultat_key"] = uncertainty_key
    except Exception as exc:
        st.error(f"No s'ha pogut calcular la caracterització de la incertesa: {exc}")

uncertainty_result = st.session_state.get("incertesa_pagaments_resultat")
if isinstance(uncertainty_result, dict) and st.session_state.get("incertesa_pagaments_resultat_key") == uncertainty_key:
    stats = uncertainty_result["resum_mensual"]
    st.subheader("A. Cobertura i caracterització dels residus")
    st.write("Residus = real − predicció. Percentils empírics amb interpolació lineal. La mostra recent són els darrers 12 mesos objectiu disponibles.")
    display_stats = stats.loc[stats["cohort"].eq("global")].copy() if not stats.empty else stats
    st.write(display_stats)
    if not stats.empty:
        st.write("Cobertura de calibratge recent (12 mesos objectiu):")
        st.write(stats.loc[stats["cohort"].eq("recent_12_mesos")])

    st.subheader("B. Incertesa mensual i acumulada per servei")
    per_service = display_stats.loc[display_stats["servei"].isin(SERVEIS_CANONICS)] if not display_stats.empty else display_stats
    st.write(per_service)
    st.write("Residus acumulats sobre finestres completes 3/6/12 des d'un mateix origen (no són sumes de marges mensuals):")
    st.write(uncertainty_result["resum_acumulat"])

    st.subheader("C. Incertesa conjunta dels quatre serveis")
    if not display_stats.empty:
        st.write(display_stats.loc[display_stats["servei"].eq("Total conjunt")])
    if not uncertainty_result["resum_acumulat"].empty:
        st.write(uncertainty_result["resum_acumulat"].loc[
            uncertainty_result["resum_acumulat"]["servei"].eq("Total conjunt")
        ])

    st.subheader("D. Avaluació temporal dels marges")
    st.write("Marges congelats amb desenvolupament fins a febrer de 2026, aplicats a maig–octubre de 2026. Aquesta reserva ja s'havia inspeccionat a la fase 5.2 i no és validació independent de totes les decisions d'incertesa.")
    st.write(uncertainty_result["avaluacio_reservada"])
    st.write("Avaluació dels acumulats des de l'origen fix d'abril; els percentatges 1/n són descriptius i no una cobertura robusta:")
    st.write(uncertainty_result["avaluacio_acumulada_reservada"])
    st.write("Comprovació preqüencial de desenvolupament: cada cas només utilitza residus amb mes objectiu ja complet en aquell origen segons el retard seleccionat.")
    st.write(uncertainty_result["avaluacio_prequential"])

    st.subheader("E. Previsió actual amb marges")
    st.write("Els marges empírics completament per sota de la predicció central es conserven com a descripció del biaix històric; no s'han d'usar com a pressupost prudent. La referència prudent, quan hi ha mostra suficient, no baixa de la predicció central. Canvis recents de nivell poden reduir la representativitat dels residus passats.")
    first_forecast_month = pd.Timestamp(reference_date).to_period("M").to_timestamp() + pd.DateOffset(months=1)
    last_forecast_month = first_forecast_month + pd.DateOffset(months=11)
    st.write(f"Objectius naturals posteriors a la referència: {first_forecast_month:%m/%Y}–{last_forecast_month:%m/%Y}. Retard de completesa seleccionat: {uncertainty_delay}.")
    current_forecast = uncertainty_result["previsio_actual_per_retard"][int(uncertainty_delay)]
    forecast = current_forecast["prediccions_mensuals"]
    st.write(forecast)
    if not forecast.empty:
        chart_service = st.selectbox(
            "Servei o total per al gràfic", [*SERVEIS_CANONICS, "Total conjunt"],
            index=len(SERVEIS_CANONICS), key="incertesa_servei_grafic",
        )
        chart_representation = st.selectbox(
            "Representació central", ["import_ponderat", "calendari_probable"],
            format_func=lambda value: "Import ponderat" if value == "import_ponderat" else "Calendari probable",
            key="incertesa_representacio_grafic",
        )
        chart = forecast.loc[
            forecast["servei"].eq(chart_service) & forecast["tipus_prediccio"].eq(chart_representation),
            ["mes_objectiu", "inferior_ampli_eur", "inferior_central_eur", "prediccio_central_eur", "superior_central_eur", "superior_ampli_eur"],
        ].set_index("mes_objectiu")
        if not chart.empty:
            st.line_chart(chart)
    st.write("Acumulats des del mateix origen, amb calibratge acumulat independent (no suma de bandes mensuals):")
    st.write(current_forecast["prediccions_acumulades"])

result = st.session_state.get("backtest_pagaments_resultat")
if not isinstance(result, dict) or st.session_state.get("backtest_pagaments_resultat_key") != current_config_key:
    st.info("La configuració o les dades han canviat. Prem «Executar backtesting localment» per recalcular; els filtres de visualització no recalculen models.")
    st.stop()

display_columns = st.columns(3)
selected_services = display_columns[0].multiselect(
    "Serveis", SERVEIS_CANONICS, default=list(SERVEIS_CANONICS), key="backtest_filtre_serveis"
)
selected_horizons = display_columns[1].multiselect(
    "Horitzons puntuals (mesos)", HORITZONS_PER_DEFECTE,
    default=list(HORITZONS_PER_DEFECTE), key="backtest_filtre_horitzo",
)
selected_windows = display_columns[2].multiselect(
    "Finestres d'ocurrència (mesos)", (6, 12), default=[6, 12], key="backtest_filtre_finestra"
)


def _filter_metrics(frame: pd.DataFrame, *, accumulated: bool = False) -> pd.DataFrame:
    view = frame.copy(deep=True)
    if "servei" in view:
        view = view.loc[view["servei"].isin(selected_services)]
    horizon_column = "horitzo_acumulat_meses" if accumulated else "horitzo_puntual_meses"
    if horizon_column in view:
        view = view.loc[view[horizon_column].isin(selected_horizons)]
    if "finestra_ocurrencia_meses" in view:
        view = view.loc[view["finestra_ocurrencia_meses"].isin(selected_windows)]
    return view.copy(deep=True)


coverage = _filter_metrics(
    result["metriques_combinacio"].loc[
        result["metriques_combinacio"]["metrica"].eq("ponderat_per_probabilitat")
    ]
)
st.subheader("A. Cobertura i configuració")
origin_config = result["configuracio_origenes"]
origin_rows = [
    {
        "Horitzó puntual (mesos)": horizon,
        "Orígens potencials": origin_config["n_origenes_per_horitzo"][horizon],
        "Primer origen": dates[0] if dates else None,
        "Darrer origen": dates[-1] if dates else None,
        "Mes objectiu final": origin_config["data_objectiu_final"],
        "Mínim mesos prioritaris d'entrenament": origin_config["minim_mesos_entrenament"],
        "Retard aplicat": origin_config["retard_mesos_complets"],
    }
    for horizon, dates in origin_config["origenes_per_horitzo"].items()
]
st.write(pd.DataFrame(origin_rows))
training_audit = result.get("auditoria_entrenament", pd.DataFrame()).copy(deep=True)
if not training_audit.empty:
    first_origins = sorted(training_audit["data_origen"].dropna().unique())[:2]
    training_audit = training_audit.loc[
        training_audit["data_origen"].isin(first_origins)
        & training_audit["periode_entrenament"].eq("prioritari_des_de_2023_07")
        & training_audit["servei"].eq("Aigua")
        & training_audit["model_ocurrencia"].eq("periodicitat_mensual")
    ]
    st.write("Auditoria temporal dels primers orígens (Aigua, model mensual): mesos disponibles, mesos base utilitzats i aplicabilitat.")
    st.write(training_audit)
st.write(coverage)

occurrence = _filter_metrics(result["metriques_ocurrencia"])
st.subheader("B. Models d'ocurrència")
st.write(occurrence)

amount = _filter_metrics(result["metriques_import_condicional"])
paired = result["metriques_aparellades"].copy(deep=True)
if not paired.empty:
    paired = paired.loc[
        paired.get("servei", pd.Series(index=paired.index, dtype="object")).isin(selected_services)
        & paired.get("horitzo_puntual_meses", pd.Series(index=paired.index, dtype="object")).isin(selected_horizons)
        & paired.get("finestra_ocurrencia_meses", pd.Series(index=paired.index, dtype="object")).isin(selected_windows)
    ].copy()
st.subheader("C. Models d'import condicional")
st.write("Mètriques individuals, només en mesos amb sortida real positiva.")
st.write(amount)
st.write("Mètriques aparellades sobre les mateixes dates d'origen i objectius.")
st.write(paired.loc[paired["metrica"].eq("import_condicional_positiu")] if not paired.empty else paired)

combination = _filter_metrics(result["metriques_combinacio"])
st.subheader("D. Combinacions completes")
st.write(combination)
st.subheader("D1. Comparació compacta de candidats")
compact = construir_comparacio_compacta(result)
if not compact.empty:
    compact = compact.loc[
        compact["servei"].isin(selected_services)
        & compact["horitzo_puntual_meses"].isin(selected_horizons)
        & compact["finestra_ocurrencia_meses"].isin(selected_windows)
    ].copy()
    st.write("Taula descriptiva, sense selecció automàtica de guanyadors. Les comparacions aparellades usen només els mateixos casos origen-objectiu.")
    st.write(compact)
else:
    st.info("No hi ha mètriques completes per construir la comparació compacta.")
st.write(paired.loc[paired["metrica"].isin(["ponderat_per_probabilitat", "calendari_modal"])] if not paired.empty else paired)

cumulative = _filter_metrics(result["errors_acumulats"], accumulated=True)
st.subheader("E. Errors acumulats de 3, 6 i 12 mesos consecutius")
st.write(cumulative)

st.subheader("F. Entrenament prioritari i entrenament amb transició")
st.write(combination)
st.subheader("G. Rendiment global i recent dins de desenvolupament")
st.write(combination.loc[combination["cohort_avaluacio"].isin(["global", "recent_12_mesos"])])

st.subheader("H. Comparació cronològica")
detail = result["prediccions_detallades"]
filtered_detail = filtrar_detall_backtesting(
    detail,
    serveis=selected_services,
    horitzo_puntual=selected_horizons,
    finestra_ocurrencia=selected_windows,
)
filtered_detail = filtered_detail.loc[
    filtered_detail["estat_actual_complet"]
    & filtered_detail["mes_objectiu"].le(pd.Timestamp(development_end).to_period("M").to_timestamp())
].copy()
if filtered_detail.empty:
    st.info("No hi ha prediccions avaluables per als filtres seleccionats.")
else:
    chart_columns = st.columns(5)
    chart_service = chart_columns[0].selectbox("Servei del gràfic", sorted(filtered_detail["servei"].unique()))
    chart_horizon = chart_columns[1].selectbox("Horitzó del gràfic", sorted(filtered_detail["horitzo_referencia_meses"].unique()))
    chart_window = chart_columns[2].selectbox("Finestra del gràfic", sorted(filtered_detail["finestra_ocurrencia_meses"].unique()))
    chart_metric = chart_columns[3].selectbox("Sèrie prevista", ["Import ponderat", "Calendari probable"])
    chart_value = "import_ponderat_prediccio_eur" if chart_metric == "Import ponderat" else "import_calendari_modal_prediccio_eur"
    chart_rows = filtered_detail.loc[
        filtered_detail["servei"].eq(chart_service)
        & filtered_detail["horitzo_referencia_meses"].eq(chart_horizon)
        & filtered_detail["finestra_ocurrencia_meses"].eq(chart_window)
    ]
    chart_period = chart_columns[4].selectbox("Període d'entrenament", sorted(chart_rows["periode_entrenament"].unique()))
    occurrence_models = sorted(chart_rows.loc[chart_rows["periode_entrenament"].eq(chart_period), "model_ocurrencia"].unique())
    amount_models = sorted(chart_rows.loc[chart_rows["periode_entrenament"].eq(chart_period), "model_import"].unique())
    model_columns = st.columns(2)
    chart_occurrence = model_columns[0].selectbox("Model d'ocurrència", occurrence_models)
    chart_amount = model_columns[1].selectbox("Model d'import", amount_models)
    chart_rows = chart_rows.loc[
        chart_rows["periode_entrenament"].eq(chart_period)
        & chart_rows["model_ocurrencia"].eq(chart_occurrence)
        & chart_rows["model_import"].eq(chart_amount)
    ].sort_values("mes_objectiu")
    chart_data = chart_rows.set_index("mes_objectiu")[["import_real_sortides_eur", chart_value]].rename(
        columns={"import_real_sortides_eur": "Sortida real registrada", chart_value: chart_metric}
    )
    st.line_chart(chart_data)
    st.write(chart_rows)

st.caption("Les mètriques globals i recents reutilitzen orígens mòbils superposats. No són observacions independents ni una selecció final de models.")
st.write(result["notes_metodologiques"])
