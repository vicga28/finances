"""
test_forecast_consum.py
Entorn de validació de models i predicció de consums.
"""
from datetime import date
import pandas as pd
import streamlit as st

from invoice_reader import process_invoice_files
from normalitzacio import construir_taules_normalitzades
from prediccio_consum import (
    construir_base_prediccio_consum, executar_backtesting_consum,
    preveure_consum_mensual,
)

st.set_page_config(page_title="Predicció de consums", layout="wide")
st.title("Predicció de consums")
st.caption("Validació temporal dels models de consum, com a pas previ a predir imports.")

if st.button("Actualitzar dades des de Google Drive", type="primary"):
    with st.spinner("Extracció i preparació de les dades..."):
        factures = process_invoice_files(show_progress=False)
        taules = construir_taules_normalitzades(factures)
        historic = taules.get("historic_consum_df", pd.DataFrame())
        base = construir_base_prediccio_consum(historic)
    st.session_state["forecast_consum_base"] = base
    st.session_state["forecast_consum_historic"] = historic
    st.success("Dades actualitzades.")

if "forecast_consum_base" not in st.session_state:
    st.info("Actualitza les dades per començar.")
    st.stop()

base = st.session_state["forecast_consum_base"].copy()
if base.empty:
    st.warning("No s'ha pogut construir cap sèrie mensual.")
    st.stop()

st.subheader("1. Disponibilitat de dades")
resum = base.groupby(["companyia", "unitat"], as_index=False).agg(
    mesos=("mes", "count"),
    mesos_aptes=("mes_apte", "sum"),
    mesos_no_aptes=("mes_apte", lambda s: int((~s.fillna(False)).sum())),
    mesos_sense_data_emissio=("factures_sense_data_emissio", lambda s: int(s.gt(0).sum())),
    primer_mes=("mes", "min"), ultim_mes=("mes", "max"),
)
resum["percentatge_apte"] = (
    resum["mesos_aptes"] / resum["mesos"] * 100
).round(1)
st.dataframe(resum, hide_index=True, use_container_width=True)

# Recompte de motius: un mateix mes pot tenir més d'un motiu d'exclusió.
diagnostics = []
for _, fila in base.loc[~base["mes_apte"].fillna(False)].iterrows():
    for motiu in str(fila.get("motius_no_apte", "")).split("; "):
        if motiu:
            diagnostics.append({
                "companyia": fila["companyia"],
                "unitat": fila["unitat"],
                "motiu": motiu,
                "mes": fila["mes"],
            })
if diagnostics:
    diagnosi_df = pd.DataFrame(diagnostics)
    resum_motius = (
        diagnosi_df.groupby(["companyia", "unitat", "motiu"], as_index=False)
        .agg(mesos_afectats=("mes", "nunique"))
        .sort_values(["companyia", "unitat", "mesos_afectats"],
                     ascending=[True, True, False])
    )
    st.subheader("Motius d'exclusió dels mesos")
    st.caption("Els recomptes no són excloents: un mes pot presentar més d'un problema.")
    st.dataframe(resum_motius, hide_index=True, use_container_width=True)
    with st.expander("Consultar els mesos exclosos i els seus motius"):
        st.dataframe(
            base.loc[~base["mes_apte"].fillna(False),
                     ["companyia", "unitat", "mes", "cobertura",
                      "dies_coberts", "dies_mes", "factures_contribuents",
                      "factures_sense_data_emissio", "data_disponible",
                      "motius_no_apte"]].sort_values(
                          ["companyia", "unitat", "mes"]),
            hide_index=True, use_container_width=True
        )

with st.expander("Consultar base mensual completa"):
    st.dataframe(base, hide_index=True, use_container_width=True)
st.download_button("Descarregar base de predicció", base.to_csv(index=False).encode("utf-8-sig"),
                   "base_prediccio_consum.csv", "text/csv")

st.divider()
st.subheader("2. Backtesting")
st.caption(
    "Cada predicció històrica només utilitza factures emeses a l'inici del mes objectiu. "
    "El consum final es reserva per avaluar l'error. La qualitat de mostra és orientativa: "
    "les observacions mensuals consecutives no són independents."
)
detall, resum_backtest = executar_backtesting_consum(base)
if resum_backtest.empty:
    st.warning("No hi ha prou observacions disponibles a temps per avaluar els models.")
else:
    st.dataframe(resum_backtest.round(3), hide_index=True, use_container_width=True)
    with st.expander("Detall de prediccions històriques"):
        st.dataframe(detall.sort_values(["companyia", "unitat", "mes", "model"]),
                     hide_index=True, use_container_width=True)
    st.download_button("Descarregar backtesting", detall.to_csv(index=False).encode("utf-8-sig"),
                       "backtesting_consum.csv", "text/csv")

st.divider()
st.subheader("3. Predicció d'un mes")
mes_objectiu = st.date_input("Mes objectiu", value=(pd.Timestamp(date.today()) + pd.offsets.MonthBegin(1)).date().replace(day=1))
if st.button("Calcular predicció"):
    st.session_state["forecast_consum_resultat"] = preveure_consum_mensual(base, pd.Timestamp(mes_objectiu))
if "forecast_consum_resultat" in st.session_state:
    st.dataframe(st.session_state["forecast_consum_resultat"].round(3),
                 hide_index=True, use_container_width=True)
    st.caption("Models candidats: mediana dels darrers tres mesos i mediana del mateix mes en anys anteriors. No se selecciona cap model fins a valorar-ne el backtesting.")
