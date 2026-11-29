"""
test_forecast_consum.py

Entorn independent per validar els models mensuals de consum.
No modifica ni substitueix la pantalla d'auditoria de factures.
"""
from datetime import date
import pandas as pd
import streamlit as st

from invoice_reader import process_invoice_files
from normalitzacio import construir_taules_normalitzades
from prediccio_consum import (
    construir_base_prediccio_consum,
    executar_backtesting_consum,
    preveure_consum_mensual,
)

st.set_page_config(page_title="Predicció de consums", layout="wide")
st.title("Predicció mensual de consums")
st.caption(
    "Models inicials i backtesting temporal. Les factures només "
    "entrenen el model quan ja consten com a emeses."
)

with st.expander("1. Extracció i preparació de l'històric", expanded=True):
    mode = st.radio(
        "Documents a processar",
        ["Mostra ràpida (3 per companyia)", "Totes les factures"],
        horizontal=True,
    )
    limit = 3 if mode.startswith("Mostra") else None
    if st.button("Extreure i preparar dades", type="primary"):
        with st.spinner("Llegint factures i construint l'històric..."):
            factures = process_invoice_files(
                limit_per_company=limit,
                show_progress=True,
            )
            taules = construir_taules_normalitzades(factures)
            historic = taules.get("historic_consum_df", pd.DataFrame())
            base = construir_base_prediccio_consum(historic)
            st.session_state["forecast_consum_base"] = base
            st.session_state["forecast_consum_historic"] = historic
        st.success(
            f"Preparació finalitzada: {len(factures)} documents, "
            f"{len(base)} mesos-companyia."
        )

if "forecast_consum_base" not in st.session_state:
    st.info("Extreu les factures per començar l'anàlisi.")
    st.stop()

base = st.session_state["forecast_consum_base"].copy()
if base.empty:
    st.warning("No s'ha pogut construir cap sèrie mensual.")
    st.stop()

st.subheader("2. Disponibilitat i qualitat de les dades")
resum = (
    base.groupby(["companyia", "unitat"], as_index=False)
    .agg(
        mesos=("mes", "count"),
        mesos_aptes=("mes_apte", "sum"),
        mesos_sense_data_emissio=("factures_sense_data_emissio", lambda s: int(s.gt(0).sum())),
        primera_data=("mes", "min"),
        ultima_data=("mes", "max"),
    )
)
st.dataframe(resum, hide_index=True, use_container_width=True)

st.caption(
    "Un mes només entra al model amb cobertura mínima del 90%, sense "
    "solapaments i amb data d'emissió coneguda per a totes les factures "
    "contributors. El consum parcial s'expressa com a equivalent de mes "
    "complet a partir de la taxa diària observada."
)
with st.expander("Detall de la base mensual"):
    st.dataframe(base, hide_index=True, use_container_width=True)
st.download_button(
    "Descarregar base mensual (CSV)",
    base.to_csv(index=False).encode("utf-8-sig"),
    "base_prediccio_consum.csv",
    "text/csv",
)

st.divider()
st.subheader("3. Backtesting retrospectiu")
st.write(
    "Per a cada mes històric apte, la simulació es fa a l'inici del mes. "
    "Només s'utilitzen factures emeses fins aquell dia; el consum final "
    "del mes es reserva per comparar la predicció."
)
detall, resum_backtest = executar_backtesting_consum(base)

if resum_backtest.empty:
    st.warning(
        "Encara no hi ha prou mesos amb dades disponibles a temps per "
        "avaluar els models. Revisa les dates d'emissió i la cobertura."
    )
else:
    st.markdown("#### Resultat comparatiu")
    st.dataframe(
        resum_backtest.round(3),
        hide_index=True,
        use_container_width=True,
    )
    with st.expander("Detall de cada predicció històrica"):
        st.dataframe(
            detall.sort_values(["companyia", "unitat", "mes", "model"]),
            hide_index=True,
            use_container_width=True,
        )
    st.download_button(
        "Descarregar resultats del backtesting (CSV)",
        detall.to_csv(index=False).encode("utf-8-sig"),
        "backtesting_consum.csv",
        "text/csv",
    )

st.divider()
st.subheader("4. Predicció d'un mes")
mes_objectiu = st.date_input(
    "Primer dia del mes que vols predir",
    value=date.today().replace(day=1) + pd.offsets.MonthBegin(1),
)
if st.button("Calcular predicció"):
    prediccio = preveure_consum_mensual(
        base,
        mes_objectiu=pd.Timestamp(mes_objectiu),
    )
    st.session_state["forecast_consum_resultat"] = prediccio

if "forecast_consum_resultat" in st.session_state:
    prediccio = st.session_state["forecast_consum_resultat"]
    st.dataframe(
        prediccio.round(3),
        hide_index=True,
        use_container_width=True,
    )
    st.caption(
        "Els dos mètodes són candidats independents: nivell recent "
        "(mediana dels darrers tres mesos) i estacionalitat "
        "(mediana del mateix mes en anys anteriors, si n'hi ha almenys dos). "
        "No se selecciona automàticament cap model fins a revisar el "
        "backtesting i la qualitat de cada sèrie."
    )
