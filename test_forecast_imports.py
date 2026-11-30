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
    # Mostrem només factures ordinàries del període d'ocupació i sense
    # duplicats coneguts, que són les observacions pertinents per al model.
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
            "Taula principal: una fila per factura. Inclou lectures reals i "
            "estimades per poder auditar l'extracció; després decidirem quines "
            "observacions entren al model."
        )
        taula_aigua = factures_agbar[columnes_aigua].copy()
        if "data_inici" in taula_aigua.columns:
            taula_aigua = taula_aigua.sort_values("data_inici")
        st.dataframe(
            taula_aigua.round(4),
            hide_index=True,
            use_container_width=True,
        )

        # Diagnòstic de conciliació: el detall ha de reproduir tant el
        # consum com l'import de subministrament de la primera pàgina.
        diagnostics = factures_agbar.copy()
        for col in [
            "consum", "import_subministrament_aigua",
            "import_quota_servei_aigua", "import_consum_variable_aigua",
            "consum_m3_detall_subministrament",
        ]:
            if col in diagnostics.columns:
                diagnostics[col] = pd.to_numeric(
                    diagnostics[col], errors="coerce"
                )

        diagnostics["diferencia_consum_m3"] = (
            diagnostics["consum_m3_detall_subministrament"]
            - diagnostics["consum"]
        )
        diagnostics["diferencia_import_eur"] = (
            diagnostics["import_quota_servei_aigua"]
            + diagnostics["import_consum_variable_aigua"]
            - diagnostics["import_subministrament_aigua"]
        )
        diagnostics["consum_conciliat"] = (
            diagnostics["diferencia_consum_m3"].abs() <= 0.01
        )
        diagnostics["import_conciliat"] = (
            diagnostics["diferencia_import_eur"].abs() <= 0.02
        )

        st.write("Resum de cobertura i conciliació")
        resum_detall = (
            diagnostics.groupby(
                "estat_detall_subministrament", dropna=False
            )
            .agg(
                factures=("numero_factura", "count"),
                quota_identificada=("import_quota_servei_aigua", "count"),
                variable_identificat=("import_consum_variable_aigua", "count"),
                consum_detall_identificat=("consum_m3_detall_subministrament", "count"),
            )
            .reset_index()
        )
        st.dataframe(
            resum_detall, hide_index=True, use_container_width=True
        )
        st.write("Comprovacions factura a factura")
        columnes_diag = [
            "numero_factura", "consum", "consum_m3_detall_subministrament",
            "diferencia_consum_m3", "consum_conciliat",
            "import_subministrament_aigua", "import_quota_servei_aigua",
            "import_consum_variable_aigua", "diferencia_import_eur",
            "import_conciliat", "estat_detall_subministrament",
        ]
        st.dataframe(
            diagnostics[[c for c in columnes_diag if c in diagnostics.columns]]
            .sort_values("numero_factura")
            .round(4),
            hide_index=True,
            use_container_width=True,
        )

        # Despleguem els trams: una fila per factura i tram, més fàcil
        # de copiar i analitzar que una llista de diccionaris dins una cel·la.
        registres_trams = []
        for _, factura in factures_agbar.iterrows():
            trams = factura.get("trams_consum_aigua")
            if not isinstance(trams, (list, tuple)):
                continue
            for ordre, tram in enumerate(trams, start=1):
                if not isinstance(tram, dict):
                    continue
                registres_trams.append({
                    "numero_factura": factura.get("numero_factura"),
                    "data_inici": factura.get("data_inici"),
                    "data_fi": factura.get("data_fi"),
                    "consum_factura_m3": factura.get("consum"),
                    "ordre_tram": ordre,
                    "tram": tram.get("tram"),
                    "volum_m3": tram.get("volum_m3"),
                    "preu_eur_m3": tram.get("preu_eur_m3"),
                    "import_eur": tram.get("import_eur"),
                })

        st.write("Detall dels trams de consum — una fila per tram")
        if registres_trams:
            taula_trams = pd.DataFrame(registres_trams)
            st.dataframe(
                taula_trams.round(5),
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.warning(
                "No s'han identificat trams en aquestes factures. "
                "Cal revisar el text extret del PDF abans de modelar."
            )

        st.download_button(
            "Descarregar taula de factures d'aigua",
            taula_aigua.to_csv(index=False).encode("utf-8-sig"),
            "agbar_subministrament_factures.csv",
            "text/csv",
        )
        if registres_trams:
            st.download_button(
                "Descarregar detall dels trams",
                pd.DataFrame(registres_trams).to_csv(index=False).encode("utf-8-sig"),
                "agbar_subministrament_trams.csv",
                "text/csv",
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
