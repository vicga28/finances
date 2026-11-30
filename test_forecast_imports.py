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
    construir_base_subministrament_agbar,
    executar_backtesting_subministrament_agbar,
    construir_base_consum_endesa,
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
        st.session_state["forecast_agbar_subministrament"] = construir_base_subministrament_agbar(
            taules.get("factures_norm_df", pd.DataFrame())
        )
        st.session_state["forecast_endesa_consum"] = construir_base_consum_endesa(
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

        st.write("Experiment específic: quota fixa + consum × tarifa variable")
        base_sub = st.session_state.get(
            "forecast_agbar_subministrament", pd.DataFrame()
        )
        if base_sub.empty:
            st.info(
                "No hi ha prou factures Agbar amb lectura real i desglossament "
                "de quota, variable i consum per construir aquesta sèrie."
            )
        else:
            mesos_comuns = (
                detall_comp.loc[
                    detall_comp["component"].eq("total_directe"), "mes"
                ].drop_duplicates()
                if not detall_comp.empty else pd.Series(dtype="datetime64[ns]")
            )
            detall_sub, resum_sub = executar_backtesting_subministrament_agbar(
                base_sub, mesos_objectiu=mesos_comuns
            )
            st.caption(
                "Comparació restringida als mesos objectiu del backtest "
                "d'Agbar per components, sempre que el subministrament tingui "
                "cobertura vàlida. Els dos models s'avaluen exactament sobre "
                "els mateixos mesos: import directe recent versus quota "
                "coneguda + consum recent × preu variable conegut."
            )
            st.write("Cobertura de la nova base mensual")
            st.dataframe(
                base_sub[[
                    "mes", "quota_fixa", "import_variable", "consum_m3",
                    "preu_variable_eur_m3", "import_subministrament_eur",
                    "cobertura", "mes_apte_model", "data_disponible",
                ]].round(4),
                hide_index=True, use_container_width=True,
            )
            if resum_sub.empty:
                st.warning(
                    "No hi ha prou mesos comuns amb tres mesos previs "
                    "consecutius disponibles per fer la comparació."
                )
            else:
                st.dataframe(
                    resum_sub.round(3),
                    hide_index=True, use_container_width=True,
                )
                with st.expander("Detall mensual de les dues prediccions"):
                    st.dataframe(
                        detall_sub.sort_values(["mes", "model"]).round(3),
                        hide_index=True, use_container_width=True,
                    )


st.subheader("5. Auditoria i consum per franges — Endesa")
endesa_data = st.session_state.get("forecast_endesa_consum", {})

if not endesa_data:
    st.info("Actualitza les dades per construir l'auditoria d'Endesa.")
else:
    st.write("Resum de qualitat i cobertura")
    st.dataframe(endesa_data["resum"], hide_index=True, use_container_width=True)
    st.caption(
        "P1/P2/P3 només entren a l'històric quan els tres valors existeixen "
        "i la seva suma concilia amb el consum total (tolerància: màxim entre "
        "0,5 kWh i 0,5%). Les factures anteriors a l'ocupació, de transició, "
        "regularitzacions i duplicades queden fora."
    )

    st.write("Continuïtat dels períodes de facturació")
    if endesa_data["buits"].empty:
        st.success("No s'han detectat buits temporals entre factures ordinàries.")
    else:
        st.warning(
            "S'han detectat intervals sense factura ordinària registrada. "
            "Això no prova que falti un rebut: pot ser un buit real de servei "
            "o una incidència d'extracció."
        )
        st.dataframe(endesa_data["buits"], hide_index=True, use_container_width=True)
    if not endesa_data["solapaments"].empty:
        st.warning("S'han detectat períodes de facturació solapats.")
        st.dataframe(endesa_data["solapaments"], hide_index=True, use_container_width=True)

    st.write("Auditoria factura a factura")
    st.dataframe(
        endesa_data["factures_auditoria"].round(4),
        hide_index=True,
        use_container_width=True,
    )

    st.write("Històric mensual estimat per període tarifari")
    mensual_endesa = endesa_data["mensual"]
    if mensual_endesa.empty:
        st.info("Encara no hi ha prou factures conciliades per crear l'històric mensual.")
    else:
        st.dataframe(
            mensual_endesa.sort_values(["concepte", "mes"]).round(3),
            hide_index=True,
            use_container_width=True,
        )
        st.caption(
            "Els kWh de cada factura es distribueixen uniformement pels dies "
            "del període [inici, fi). Per tant, les xifres mensuals són una "
            "estimació de repartiment temporal, no lectures reals per mes."
        )

st.subheader("6. Anàlisi del subministrament d'aigua")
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

        # Lectura orientada al model: quant pesa realment la tarifa per trams?
        # Un tram únic només descriu el volum facturat; NO revela el límit del tram.
        if registres_trams:
            trams_df = pd.DataFrame(registres_trams)
            trams_df["volum_m3"] = pd.to_numeric(
                trams_df["volum_m3"], errors="coerce"
            )
            trams_df["preu_eur_m3"] = pd.to_numeric(
                trams_df["preu_eur_m3"], errors="coerce"
            )
            trams_df["import_eur"] = pd.to_numeric(
                trams_df["import_eur"], errors="coerce"
            )

            consum_factura = factures_agbar[
                ["numero_factura", "consum", "tipus_lectura",
                 "import_quota_servei_aigua", "import_consum_variable_aigua",
                 "data_inici", "data_fi"]
            ].copy()
            consum_factura["consum"] = pd.to_numeric(
                consum_factura["consum"], errors="coerce"
            )
            consum_factura["n_trams"] = consum_factura["numero_factura"].map(
                trams_df.groupby("numero_factura").size()
            ).fillna(0).astype(int)
            consum_factura["dies_period"] = (
                pd.to_datetime(consum_factura["data_fi"], errors="coerce")
                - pd.to_datetime(consum_factura["data_inici"], errors="coerce")
            ).dt.days
            consum_factura["consum_m3_per_30_dies"] = (
                consum_factura["consum"] / consum_factura["dies_period"] * 30.4375
            )

            st.write("Quin pes tenen els trams superiors?")
            n_factures = len(consum_factura)
            n_multitram = int((consum_factura["n_trams"] > 1).sum())
            percent_multitram = (
                100 * n_multitram / n_factures if n_factures else 0
            )
            c1, c2, c3 = st.columns(3)
            c1.metric("Factures analitzades", n_factures)
            c2.metric("Factures amb més d'un tram", n_multitram)
            c3.metric("Freqüència de diversos trams", f"{percent_multitram:.1f}%")

            resum_consum = consum_factura["consum"].describe(
                percentiles=[0.25, 0.5, 0.75, 0.9]
            )
            st.caption(
                "Distribució del consum per factura (m³). És la dada més "
                "directament útil per saber si els trams superiors afecten "
                "sovint la despesa."
            )
            st.dataframe(
                resum_consum.rename_axis("estadístic").rename("m3").to_frame().round(2),
                use_container_width=True,
            )

            # Tarifes observades ponderades pel volum. La mitjana simple de
            # preus no és adequada perquè cada tram pot tenir volums diferents.
            resum_tarifes = (
                trams_df.dropna(subset=["preu_eur_m3", "volum_m3"])
                .groupby("preu_eur_m3", as_index=False)
                .agg(
                    volum_total_m3=("volum_m3", "sum"),
                    import_total_eur=("import_eur", "sum"),
                    observacions=("numero_factura", "count"),
                    factures=("numero_factura", "nunique"),
                )
            )
            resum_tarifes["preu_ponderat_eur_m3"] = (
                resum_tarifes["import_total_eur"] / resum_tarifes["volum_total_m3"]
            )
            st.write("Tarifes variables observades")
            st.dataframe(
                resum_tarifes.sort_values("preu_eur_m3").round(4),
                hide_index=True,
                use_container_width=True,
            )

            # Només les factures amb diversos trams permeten observar
            # directament un canvi de tarifa dins del mateix període.
            factures_multitram = set(
                consum_factura.loc[
                    consum_factura["n_trams"] > 1, "numero_factura"
                ]
            )
            if factures_multitram:
                evidencia_multitram = trams_df[
                    trams_df["numero_factura"].isin(factures_multitram)
                ].copy()
                evidencia_multitram = evidencia_multitram.sort_values(
                    ["numero_factura", "ordre_tram"]
                )
                st.write("Factures que realment han arribat a més d'un tram")
                st.dataframe(
                    evidencia_multitram.round(5),
                    hide_index=True,
                    use_container_width=True,
                )
                primers_trams = (
                    evidencia_multitram.sort_values(
                        ["numero_factura", "ordre_tram"]
                    )
                    .groupby("numero_factura", as_index=False)
                    .first()
                )
                primers_trams = primers_trams.merge(
                    consum_factura[
                        ["numero_factura", "dies_period"]
                    ],
                    on="numero_factura",
                    how="left",
                )
                primers_trams["primer_tram_m3_per_30_dies"] = (
                    primers_trams["volum_m3"]
                    / primers_trams["dies_period"] * 30.4375
                )
                st.caption(
                    "El volum del primer tram en aquestes factures és una "
                    "evidència del punt on s'ha produït el salt de tarifa. "
                    "La normalització a 30,44 dies facilita comparar períodes "
                    "de durada diferent; no pressuposa que el llindar sigui fix."
                )
                st.dataframe(
                    primers_trams[
                        ["numero_factura", "dies_period", "volum_m3",
                         "primer_tram_m3_per_30_dies", "preu_eur_m3"]
                    ].round(4),
                    hide_index=True,
                    use_container_width=True,
                )
            else:
                st.info(
                    "En aquesta mostra no hi ha factures amb més d'un tram. "
                    "Per tant, no podem estimar els llindars superiors; no "
                    "els inferirem a partir de les etiquetes de tram únic."
                )

            st.write("Quota fixa i part variable")
            consum_factura["pes_quota_fixa_pct"] = (
                100 * consum_factura["import_quota_servei_aigua"]
                / (
                    consum_factura["import_quota_servei_aigua"]
                    + consum_factura["import_consum_variable_aigua"]
                )
            )
            resum_estructura = pd.DataFrame({
                "indicador": [
                    "Quota fixa mediana (€)",
                    "Part variable mediana (€)",
                    "Pes de la quota fixa (mediana, %)",
                    "Consum mensualitzat (mediana, m³/30 dies)",
                ],
                "valor": [
                    consum_factura["import_quota_servei_aigua"].median(),
                    consum_factura["import_consum_variable_aigua"].median(),
                    consum_factura["pes_quota_fixa_pct"].median(),
                    consum_factura["consum_m3_per_30_dies"].median(),
                ],
            })
            st.dataframe(
                resum_estructura.round(3),
                hide_index=True,
                use_container_width=True,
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

st.subheader("7. Auditoria de factures d'electricitat — Endesa")
factures_endesa = st.session_state.get(
    "forecast_imports_factures", pd.DataFrame()
).copy()

if factures_endesa.empty:
    st.info("Actualitza les dades per analitzar les factures d'Endesa.")
else:
    if "companyia_normalitzada" in factures_endesa.columns:
        factures_endesa = factures_endesa[
            factures_endesa["companyia_normalitzada"].eq("Endesa")
        ].copy()

    if factures_endesa.empty:
        st.info("No s'han trobat factures d'Endesa en les dades importades.")
    else:
        # Aquesta taula és d'auditoria: mostra també regularitzacions i
        # duplicats, però els identifica perquè no es confonguin amb mesos
        # ordinaris aptes per al model.
        columnes_endesa = [
            "numero_factura", "data_inici", "data_fi", "data_emissio",
            "tipus_factura_normalitzat", "fase_ocupacio", "duplicat_exclos",
            "consum", "consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh",
            "import_total",
        ]
        columnes_endesa = [
            c for c in columnes_endesa if c in factures_endesa.columns
        ]
        diagnostics_endesa = factures_endesa.copy()
        for col in [
            "consum", "consum_p1_kwh", "consum_p2_kwh",
            "consum_p3_kwh", "import_total",
        ]:
            if col in diagnostics_endesa.columns:
                diagnostics_endesa[col] = pd.to_numeric(
                    diagnostics_endesa[col], errors="coerce"
                )

        camps_tarifa = [
            c for c in ["consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh"]
            if c in diagnostics_endesa.columns
        ]
        if len(camps_tarifa) == 3 and "consum" in diagnostics_endesa.columns:
            diagnostics_endesa["consum_tarifes_sum_kwh"] = (
                diagnostics_endesa[camps_tarifa].sum(axis=1, min_count=1)
            )
            diagnostics_endesa["diferencia_tarifes_kwh"] = (
                diagnostics_endesa["consum_tarifes_sum_kwh"]
                - diagnostics_endesa["consum"]
            )
            diagnostics_endesa["tarifes_conciliades"] = (
                diagnostics_endesa["diferencia_tarifes_kwh"].abs() <= 0.02
            )
            columnes_endesa += [
                "consum_tarifes_sum_kwh",
                "diferencia_tarifes_kwh",
                "tarifes_conciliades",
            ]

        if "data_inici" in diagnostics_endesa.columns:
            diagnostics_endesa = diagnostics_endesa.sort_values(
                "data_inici", na_position="last"
            )

        st.caption(
            "Una fila per factura Endesa. Es mostren totes les factures "
            "detectades, incloses les regularitzacions i els duplicats, "
            "amb la seva classificació per evitar barrejar-les amb el model."
        )
        st.dataframe(
            diagnostics_endesa[columnes_endesa].round(4),
            hide_index=True,
            use_container_width=True,
        )
        st.download_button(
            "Descarregar auditoria de factures Endesa",
            diagnostics_endesa[columnes_endesa].to_csv(
                index=False
            ).encode("utf-8-sig"),
            "endesa_factures_auditoria.csv",
            "text/csv",
        )

st.subheader("8. Descàrregues")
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
