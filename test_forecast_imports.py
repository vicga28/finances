"""
test_forecast_imports.py
Primera aplicació de predicció i backtesting d'import total de factures.
"""
import pandas as pd
import streamlit as st

from invoice_reader import process_invoice_files
from normalitzacio import construir_taules_normalitzades
from prediccio_economia import (
    construir_base_prediccio_imports,
    preveure_import_mensual,
    executar_backtesting_imports,
    construir_base_components_agbar,
    executar_backtesting_components_agbar,
)

st.set_page_config(page_title="Predicció d'imports", layout="wide")
st.title("Predicció econòmica de factures")
st.caption(
    "Primera línia base: predicció de l'import total mensual per companyia. "
    "Les regularitzacions i els períodes no aptes queden fora."
)

if st.button("Actualitzar dades des de Google Drive", type="primary"):
    with st.spinner("Llegint factures i construint la base econòmica..."):
        factures = process_invoice_files(show_progress=False)
        taules = construir_taules_normalitzades(factures)
        base = construir_base_prediccio_imports(
            taules.get("factures_norm_df", pd.DataFrame())
        )
        st.session_state["forecast_imports_base"] = base
        st.session_state["forecast_imports_factures"] = taules.get(
            "factures_norm_df", pd.DataFrame()
        )
        st.session_state["forecast_agbar_components"] = construir_base_components_agbar(
            taules.get("factures_norm_df", pd.DataFrame())
        )
    st.success("Base econòmica actualitzada.")

if "forecast_imports_base" not in st.session_state:
    st.info("Actualitza les dades per començar.")
    st.stop()

base = st.session_state["forecast_imports_base"].copy()
if base.empty:
    st.warning("No hi ha mesos econòmics per analitzar.")
    st.stop()

base["mes"] = pd.to_datetime(base["mes"], errors="coerce")
base["data_disponible"] = pd.to_datetime(
    base["data_disponible"], errors="coerce"
)

st.subheader("1. Històric mensual d'import total")
st.caption(
    "Cada observació representa l'import total de factures ordinàries "
    "distribuït pels dies de servei. No és necessàriament l'import d'un "
    "rebut individual si el període travessa mesos."
)
resum = base.groupby("companyia", as_index=False).agg(
    mesos=("mes", "nunique"),
    mesos_aptes=("mes_apte", "sum"),
    primer_mes=("mes", "min"),
    ultim_mes=("mes", "max"),
    import_mitja_mes=("import_observat_eur", "mean"),
)
st.dataframe(resum.round(2), hide_index=True, use_container_width=True)
st.dataframe(
    base.sort_values(["companyia", "mes"]).round(3),
    hide_index=True,
    use_container_width=True,
)

st.subheader("2. Backtesting dels models base")
st.caption(
    "Es comparen la mediana dels tres mesos recents vàlids i la mediana "
    "del mateix mes en anys anteriors. El càlcul rolling-origin només "
    "utilitza informació que ja era disponible a l'inici de cada mes objectiu."
)
detall, resum_backtest = executar_backtesting_imports(base)

if resum_backtest.empty:
    st.info(
        "Encara no hi ha prou mesos aptes per calcular una comparació "
        "de backtesting. Calen almenys tres observacions prèvies per "
        "activar cada model."
    )
else:
    st.dataframe(
        resum_backtest.round(3),
        hide_index=True,
        use_container_width=True,
    )
    with st.expander("Detall de cada predicció del backtesting"):
        st.dataframe(
            detall.sort_values(["companyia", "mes", "model"]).round(3),
            hide_index=True,
            use_container_width=True,
        )

st.subheader("3. Predicció del mes següent")
darrer_mes = base["mes"].max()
mes_objectiu = darrer_mes + pd.offsets.MonthBegin(1)
prediccions = preveure_import_mensual(
    base, mes_objectiu, data_origen=mes_objectiu
)
st.write(f"Mes objectiu: **{mes_objectiu:%B %Y}**")
if prediccions.empty:
    st.info("No hi ha prou dades per generar prediccions.")
else:
    st.dataframe(
        prediccions.round(2),
        hide_index=True,
        use_container_width=True,
    )
    st.caption(
        "Les dues columnes de predicció són referències independents, "
        "no imports garantits ni una factura final amb impostos futurs."
    )

st.subheader("4. Experiment: desglossament econòmic d'Agbar")
st.caption(
    "Aquest experiment només incorpora factures amb els sis conceptes "
    "identificats i conciliats amb l'import total. Si només falta el "
    "clavegueram i els altres cinc conceptes ja sumen el total, es tracta "
    "com a 0 €. La resta de factures incompletes s'exclouen, sense imputar."
)
if "forecast_agbar_components" not in st.session_state:
    st.info("Actualitza les dades per construir l'experiment per components.")
else:
    comp = st.session_state["forecast_agbar_components"]
    diag = comp["diagnostic"]
    if not diag.empty:
        st.write("Tractament de factures Agbar")
        st.dataframe(
            diag.groupby("tractament", as_index=False).size(),
            hide_index=True, use_container_width=True,
        )
        with st.expander("Diagnòstic factura a factura"):
            st.dataframe(diag, hide_index=True, use_container_width=True)
    mensual_comp = comp["mensual"]
    if mensual_comp.empty:
        st.warning("No hi ha prou dades conciliades per components.")
    else:
        st.write("Històric mensual per concepte")
        st.dataframe(
            mensual_comp.sort_values(["concepte", "mes"]).round(3),
            hide_index=True, use_container_width=True,
        )
        st.write("Cobertura i mesos aptes per concepte")
        st.dataframe(
            mensual_comp.groupby("concepte", as_index=False).agg(
                mesos=("mes", "nunique"),
                mesos_aptes=("mes_apte_model", "sum"),
                primer_mes=("mes", "min"),
                ultim_mes=("mes", "max"),
            ),
            hide_index=True, use_container_width=True,
        )

        st.write("Backtesting: suma dels components vs import total directe")
        detall_comp, resum_comp = executar_backtesting_components_agbar(
            mensual_comp, base
        )
        if resum_comp.empty:
            st.info(
                "Encara no hi ha prou mesos comuns amb els sis components aptes "
                "i tres mesos previs disponibles per comparar els dos models."
            )
        else:
            st.caption(
                "Comparació estricta sobre els mateixos mesos objectiu. "
                "Cada component i el total directe utilitzen la mediana dels "
                "tres últims mesos aptes, consecutius i disponibles a l'inici "
                "del mes objectiu."
            )
            st.dataframe(
                resum_comp.round(3),
                hide_index=True, use_container_width=True,
            )
            with st.expander("Detall de prediccions per mes i component"):
                st.dataframe(
                    detall_comp.sort_values(
                        ["mes", "model", "component"]
                    ).round(3),
                    hide_index=True, use_container_width=True,
                )

st.subheader("5. Anàlisi del subministrament d'aigua")
factures_agbar = st.session_state.get(
    "forecast_imports_factures", pd.DataFrame()
).copy()
if factures_agbar.empty:
    st.info("Actualitza les dades per analitzar el desglossament del subministrament.")
else:
    if "companyia_normalitzada" in factures_agbar.columns:
        factures_agbar = factures_agbar[
            factures_agbar["companyia_normalitzada"].eq("Agbar")
        ].copy()
    if "fase_ocupacio" in factures_agbar.columns:
        factures_agbar = factures_agbar[
            factures_agbar["fase_ocupacio"].eq("ocupacio")
        ].copy()
    if "tipus_factura_normalitzat" in factures_agbar.columns:
        factures_agbar = factures_agbar[
            factures_agbar["tipus_factura_normalitzat"].eq("ordinaria")
        ].copy()
    if "duplicat_exclos" in factures_agbar.columns:
        factures_agbar = factures_agbar[
            ~factures_agbar["duplicat_exclos"].fillna(False).astype(bool)
        ].copy()

    columnes_aigua = [
        "numero_factura", "data_inici", "data_fi", "data_emissio",
        "consum", "tipus_lectura", "import_subministrament_aigua",
        "import_quota_servei_aigua", "import_consum_variable_aigua",
        "consum_m3_detall_subministrament",
        "preu_mitja_variable_aigua_eur_m3",
        "estat_detall_subministrament", "trams_consum_aigua",
    ]
    columnes_aigua = [
        c for c in columnes_aigua if c in factures_agbar.columns
    ]
    if factures_agbar.empty:
        st.info("No hi ha factures ordinàries d'Agbar aptes per mostrar.")
    else:
        st.caption(
            "El detall de tarifa prové de la taula del dors de cada factura. "
            "La quota del servei i el consum per trams es mantenen separats; "
            "els registres parcials no s'imputen."
        )
        st.dataframe(
            factures_agbar[columnes_aigua].sort_values(
                "data_inici"
            ).round(4),
            hide_index=True,
            use_container_width=True,
        )
        if "estat_detall_subministrament" in factures_agbar.columns:
            st.write("Cobertura del detall tarifari")
            st.dataframe(
                factures_agbar.groupby(
                    "estat_detall_subministrament", dropna=False
                ).size().reset_index(name="factures"),
                hide_index=True,
                use_container_width=True,
            )

st.subheader("6. Descàrregues")
st.download_button(
    "Descarregar base mensual",
    base.to_csv(index=False).encode("utf-8-sig"),
    "base_prediccio_imports.csv",
    "text/csv",
)
if not detall.empty:
    st.download_button(
        "Descarregar backtesting detallat",
        detall.to_csv(index=False).encode("utf-8-sig"),
        "backtesting_imports_detall.csv",
        "text/csv",
    )
