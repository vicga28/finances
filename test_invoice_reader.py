"""
test_invoice_reader.py

Pantalla de validació del lector de factures:
- Extracció de Naturgy, Endesa i Aigües de Barcelona.
- Auditories específiques per servei.
- Reconstrucció de lectures físiques de Naturgy.
- Validació de regularitzacions AE.
- Auditoria de períodes FE i conciliació temporal.
- Exportació dels resultats estructurats.

Aquest script no modifica Google Drive ni Google Sheets.
Els PDFs es processen mitjançant invoice_reader.py.
"""

import json

import pandas as pd
import plotly.express as px
import streamlit as st

from invoice_reader import (
    process_invoice_files,
    show_invoice_results,
    export_invoice_results,
    audit_gas_invoices,
    plot_gas_invoice_timeline,
    summarize_gas_coverage,
    build_readings_dataframe,
    build_reading_points_dataframe,
    audit_regularitzacions_naturgy,
    build_regularitzacions_dataframe,
    build_real_consumption_dataframe,
    prepare_consumption_model_dataframe,
    build_fe_billing_dataframe,
    deduplicate_fe_dataframe,
    audit_fe_continuity,
    build_temporal_reconciliation_dataframe,
    build_ae_economic_dataframe,
    summarize_ae_economic_dataframe,
    audit_endesa_invoices,
)

from normalitzacio import (
    construir_taules_normalitzades,
    construir_historic_mensual_df,
    afegir_consum_diari_mensual,
    classificar_qualitat_historic_mensual,
    construir_resum_estadistic_mensual,
    construir_resum_estadistic_factures,
    construir_estacionalitat_df,
    construir_solidesa_estacional_df,
    comparar_estacionalitat_factures,
)


def audit_aigues_barcelona(df, tolerancia=0.03):
    """
    Auditoria integral de factures d'Aigües de Barcelona.
    No modifica els registres originals.
    """

    aigua = df[
        df["servei"].astype(str).str.lower().str.contains("aigua", na=False)
    ].copy() if "servei" in df.columns else df.copy()

    if aigua.empty:
        st.error("No s'han trobat factures d'Aigües de Barcelona.")
        return {}

    # --------------------------------------------------
    # 1. Preparació
    # --------------------------------------------------

    camps = [
        "numero_factura",
        "data_inici",
        "data_fi",
        "consum",
        "unitat_consum",
        "import_total",
        "import_factura_aigua",
        "import_subministrament_aigua",
        "import_canon_aigua",
        "import_clavegueram",
        "import_iva_aigua",
        "import_residus",
        "import_tmtr",
        "estat_extraccio",
    ]

    for col in camps:
        if col not in aigua.columns:
            aigua[col] = None

    for col in ["data_inici", "data_fi"]:
        aigua[col] = pd.to_datetime(
            aigua[col], errors="coerce"
        )

    numerics = [
        "consum",
        "import_total",
        "import_factura_aigua",
        "import_subministrament_aigua",
        "import_canon_aigua",
        "import_clavegueram",
        "import_iva_aigua",
        "import_residus",
        "import_tmtr",
    ]

    for col in numerics:
        aigua[col] = pd.to_numeric(
            aigua[col], errors="coerce"
        )

    # --------------------------------------------------
    # 2. Integritat documental
    # --------------------------------------------------

    duplicats = aigua[
        aigua["numero_factura"].notna()
        & aigua["numero_factura"].duplicated(keep=False)
    ].sort_values("numero_factura")

    camps_essencials = [
        "numero_factura",
        "data_inici",
        "data_fi",
        "consum",
        "import_total",
    ]

    camps_buits = []

    for _, row in aigua.iterrows():
        for camp in camps_essencials:
            if pd.isna(row[camp]):
                camps_buits.append({
                    "factura": row["numero_factura"],
                    "camp": camp,
                })

    # --------------------------------------------------
    # 3. Coherència temporal
    # --------------------------------------------------

    aigua = aigua.sort_values(
        ["data_inici", "data_fi"]
    ).reset_index(drop=True)

    aigua["dies_periode"] = (
        aigua["data_fi"] - aigua["data_inici"]
    ).dt.days

    periodes_invalids = aigua[
        aigua["data_inici"].isna()
        | aigua["data_fi"].isna()
        | (aigua["data_fi"] <= aigua["data_inici"])
    ].copy()

    periodes_llargs = aigua[
        aigua["dies_periode"] > 100
    ].copy()

    solapaments = []
    buits = []

    valides = aigua.dropna(
        subset=["data_inici", "data_fi"]
    ).sort_values("data_inici")

    anterior = None

    for _, actual in valides.iterrows():

        if anterior is not None:

            diferencia = (
                actual["data_inici"] - anterior["data_fi"]
            ).days

            if diferencia < 0:
                solapaments.append({
                    "factura_anterior": anterior["numero_factura"],
                    "factura_actual": actual["numero_factura"],
                    "dies_solapament": abs(diferencia),
                })

            elif diferencia > 1:
                buits.append({
                    "factura_anterior": anterior["numero_factura"],
                    "factura_actual": actual["numero_factura"],
                    "dies_buit": diferencia - 1,
                })

        if anterior is None or actual["data_fi"] > anterior["data_fi"]:
            anterior = actual

    # --------------------------------------------------
    # 4. Auditoria de lectures
    # --------------------------------------------------

    problemes_lectures = []
    lectures_df = []

    for _, factura in aigua.iterrows():

        lectures = factura.get("lectures_aigua", [])

        if isinstance(lectures, str):
            try:
                lectures = json.loads(lectures)
            except Exception:
                lectures = []

        if not isinstance(lectures, list):
            lectures = []

        for lectura in lectures:

            if not isinstance(lectura, dict):
                continue

            anterior_valor = pd.to_numeric(
                lectura.get("lectura_anterior_valor"),
                errors="coerce",
            )

            actual_valor = pd.to_numeric(
                lectura.get("lectura_actual_valor"),
                errors="coerce",
            )

            consum_lectura = pd.to_numeric(
                lectura.get("consum_m3"),
                errors="coerce",
            )

            diferencia = None

            if pd.notna(anterior_valor) and pd.notna(actual_valor):
                diferencia = actual_valor - anterior_valor

                if diferencia < -tolerancia:
                    problemes_lectures.append({
                        "factura": factura["numero_factura"],
                        "problema": "Lectura actual inferior a l'anterior",
                        "diferencia": diferencia,
                    })

                elif (
                    pd.notna(consum_lectura)
                    and abs(diferencia - consum_lectura) > tolerancia
                ):
                    problemes_lectures.append({
                        "factura": factura["numero_factura"],
                        "problema": "Diferència entre lectures i consum",
                        "diferencia": diferencia - consum_lectura,
                    })

            lectures_df.append({
                "factura": factura["numero_factura"],
                "lectura_anterior": anterior_valor,
                "lectura_actual": actual_valor,
                "consum_m3": consum_lectura,
                "diferencia_lectures": diferencia,
                "tipus_anterior": lectura.get("lectura_anterior_tipus"),
                "tipus_actual": lectura.get("lectura_actual_tipus"),
            })

    factures_sense_lectures = aigua[
        aigua["lectures_aigua"].apply(
            lambda x: not isinstance(x, (list, dict)) or len(x) == 0
            if not isinstance(x, str)
            else not bool(x.strip())
        )
    ][["numero_factura", "data_inici", "data_fi", "consum"]].copy()

    # --------------------------------------------------
    # 5. Consums
    # --------------------------------------------------

    consums_negatius = aigua[
        aigua["consum"] < 0
    ].copy()

    # Els consums zero es consideren vàlids.
    consums_zero = aigua[
        aigua["consum"] == 0
    ].copy()

    # --------------------------------------------------
    # 6. Auditoria econòmica
    # --------------------------------------------------

    components = [
        "import_subministrament_aigua",
        "import_canon_aigua",
        "import_clavegueram",
        "import_iva_aigua",
        "import_residus",
        "import_tmtr",
    ]

    aigua["suma_components"] = aigua[components].sum(
        axis=1, min_count=1
    )

    aigua["diferencia_components"] = (
        aigua["import_factura_aigua"]
        - aigua["suma_components"]
    )

    imports_incoherents = aigua[
        aigua["import_factura_aigua"].notna()
        & aigua["suma_components"].notna()
        & (
            aigua["diferencia_components"].abs()
            > tolerancia
        )
    ].copy()

    imports_negatius = []

    for camp in [
        "import_total",
        "import_factura_aigua",
        *components,
    ]:
        subset = aigua[
            aigua[camp] < -tolerancia
        ]

        for _, row in subset.iterrows():
            imports_negatius.append({
                "factura": row["numero_factura"],
                "camp": camp,
                "valor": row[camp],
            })

    # --------------------------------------------------
    # 7. Estat de l'extracció
    # --------------------------------------------------

    estats = aigua["estat_extraccio"].value_counts(
        dropna=False
    ).rename_axis("estat").reset_index(name="factures")

    # --------------------------------------------------
    # 8. Resultats
    # --------------------------------------------------

    resum = {
        "factures": len(aigua),
        "factures_duplicades": len(duplicats),
        "camps_essencials_buits": len(camps_buits),
        "periodes_invalids": len(periodes_invalids),
        "periodes_superiors_100_dies": len(periodes_llargs),
        "solapaments": len(solapaments),
        "buits_temporals": len(buits),
        "factures_sense_lectures": len(factures_sense_lectures),
        "lectures_analitzades": len(lectures_df),
        "problemes_lectures": len(problemes_lectures),
        "consums_negatius": len(consums_negatius),
        "consums_zero": len(consums_zero),
        "imports_incoherents": len(imports_incoherents),
        "imports_negatius": len(imports_negatius),
    }

    st.subheader("Auditoria Aigües de Barcelona")
    st.write("Resum general")
    st.json(resum)

    resultats = {
        "duplicats": duplicats,
        "camps_buits": pd.DataFrame(camps_buits),
        "periodes_invalids": periodes_invalids,
        "periodes_llargs": periodes_llargs,
        "solapaments": pd.DataFrame(solapaments),
        "buits": pd.DataFrame(buits),
        "sense_lectures": factures_sense_lectures,
        "lectures": pd.DataFrame(lectures_df),
        "problemes_lectures": pd.DataFrame(problemes_lectures),
        "consums_negatius": consums_negatius,
        "consums_zero": consums_zero,
        "imports_incoherents": imports_incoherents,
        "imports_negatius": pd.DataFrame(imports_negatius),
        "estats": estats,
    }

    for nom, resultat in resultats.items():
        st.markdown(f"#### {nom.replace('_', ' ').capitalize()}")

        if isinstance(resultat, pd.DataFrame):
            st.write(resultat)
        else:
            st.write(resultat)

    return {
        "resum": resum,
        **resultats,
    }



# ================================================================
# CONFIGURACIÓ
# ================================================================

st.set_page_config(
    page_title="Validació del lector de factures",
    layout="wide",
)

st.title("Validació del lector de factures")

st.caption(
    "Eina de prova i auditoria. No modifica Drive ni Google Sheets, "
    "i conserva els documents originals sense eliminar duplicats."
)

# La configuració de regularitzacions es desa a Streamlit Secrets
# per evitar tenir identificadors de factures dins del codi.
#
# Exemple d'estructura a .streamlit/secrets.toml:
#
# [REGULARITZACIONS_CONFIG.REG_01]
# factures_ae = ["IDENTIFICADOR_AE_1"]
# factura_fe_posterior = "IDENTIFICADOR_FE"
# referencia_inicial_fiable = false
# observacions = "Referència inicial no reconstruïble amb seguretat."
#
# [REGULARITZACIONS_CONFIG.REG_02]
# factures_ae = ["IDENTIFICADOR_AE_1", "IDENTIFICADOR_AE_2"]
# factura_fe_posterior = "IDENTIFICADOR_FE"
# referencia_inicial_fiable = true
# observacions = "Regularització formada per diversos documents AE."

REGULARITZACIONS_CONFIG = dict(
    st.secrets.get("REGULARITZACIONS_CONFIG", {})
)


# ================================================================
# FUNCIONS AUXILIARS DE LA PANTALLA
# ================================================================

def show_service_audit(
    df: pd.DataFrame,
    service: str,
    title: str,
) -> None:
    """Mostra una auditoria bàsica d'un servei."""

    subset = df[df["servei"].astype(str).str.lower() == service].copy()

    st.subheader(title)

    if subset.empty:
        st.info("No s'han trobat documents d'aquest servei.")
        return

    summary = {
        "documents": len(subset),
        "sense_numero": int(subset["numero_factura"].isna().sum()),
        "sense_data_inici": int(subset["data_inici"].isna().sum()),
        "sense_data_fi": int(subset["data_fi"].isna().sum()),
        "sense_consum": int(subset["consum"].isna().sum()),
        "sense_import_total": int(subset["import_total"].isna().sum()),
        "documents_a_revisar": int(
            subset["estat_extraccio"].ne("correcte").sum()
        ),
        "possibles_duplicats": int(
            subset["possible_duplicat"].fillna(False).sum()
        ),
    }

    st.write(summary)


def show_dataframe(
    title: str,
    dataframe: pd.DataFrame,
    *,
    empty_message: str = "No hi ha registres per mostrar.",
) -> None:
    """Mostra una taula només quan conté dades."""

    st.markdown(f"#### {title}")

    if dataframe is None or dataframe.empty:
        st.info(empty_message)
        return

    st.dataframe(
        dataframe,
        hide_index=True,
        use_container_width=True,
    )


def show_metric_row(metrics: dict) -> None:
    """Mostra un conjunt petit de mètriques."""

    columns = st.columns(len(metrics))

    for column, (label, value) in zip(columns, metrics.items()):
        column.metric(label, value)


# ================================================================
# EXECUCIÓ DE L'EXTRACCIÓ
# ================================================================

st.subheader("1. Extracció")

mode = st.radio(
    "Documents que vols processar",
    [
        "Una factura per companyia",
        "Tres factures per companyia",
        "Totes les factures compatibles",
    ],
    horizontal=True,
)

if mode == "Una factura per companyia":
    limit = 1
elif mode == "Tres factures per companyia":
    limit = 3
else:
    limit = None

if st.button("Executar extracció", type="primary"):
    with st.spinner("Llegint i processant els PDFs de Google Drive..."):
        extracted_df = process_invoice_files(
            limit_per_company=limit,
            show_progress=True,
        )

    st.session_state["invoice_test_df"] = extracted_df
    st.success(f"Extracció finalitzada: {len(extracted_df)} documents.")


if "invoice_test_df" not in st.session_state:
    st.info("Executa l'extracció per començar les auditories.")
    st.stop()


df = st.session_state["invoice_test_df"].copy()

if df.empty:
    st.warning("L'extracció no ha retornat cap document.")
    st.stop()


# ================================================================
# 2. RESULTAT GENERAL
# ================================================================

st.divider()
st.subheader("2. Resultat general")

show_invoice_results(df)







# ================================================================
# 10. NORMALITZACIÓ DE LES DADES
# ================================================================

st.divider()
st.subheader("10. Normalització de dades")

st.write(
    "Construcció de les taules normalitzades a partir "
    "dels documents extrets."
)

if st.button(
    "Executar normalització",
    type="primary",
    key="executar_normalitzacio",
):

    with st.spinner("Construint les taules normalitzades..."):

        taules = construir_taules_normalitzades(df)

        st.session_state["taules_normalitzades"] = taules

    st.success("Normalització finalitzada.")


if "taules_normalitzades" in st.session_state:

    taules = st.session_state["taules_normalitzades"]

    factures_norm_df = taules["factures_norm_df"]
    consums_df = taules["consums_df"]
    lectures_df = taules["lectures_df"]
    economia_df = taules["economia_df"]

    # ------------------------------------------------------------
    # RESUM GENERAL
    # ------------------------------------------------------------

    st.markdown("### 10.1 Resum general")

    st.write({
        "documents_originals": len(df),
        "documents_normalitzats": len(factures_norm_df),
        "registres_consum": len(consums_df),
        "registres_lectures": len(lectures_df),
        "moviments_economics": len(economia_df),
    })

    # ------------------------------------------------------------
    # FASE D'OCUPACIÓ
    # ------------------------------------------------------------

    st.markdown("### 10.2 Segmentació temporal")

    ocupacio_summary = (
        factures_norm_df
        .groupby(
            ["companyia_normalitzada", "fase_ocupacio"],
            dropna=False,
        )
        .size()
        .rename("documents")
        .reset_index()
    )

    st.dataframe(
        ocupacio_summary,
        hide_index=True,
        use_container_width=True,
    )

    # ------------------------------------------------------------
    # APTITUD PER AL MODEL
    # ------------------------------------------------------------

    st.markdown("### 10.3 Registres aptes per al model")

    model_summary = (
        consums_df
        .groupby("companyia_normalitzada")
        .agg(
            factures=("factura_id", "count"),
            aptes=("consum_apte_model_base", "sum"),
        )
        .reset_index()
    )

    model_summary["no_aptes"] = (
        model_summary["factures"] - model_summary["aptes"]
    )

    st.dataframe(
        model_summary,
        hide_index=True,
        use_container_width=True,
    )



st.divider()
st.subheader("Històric de consums per període")

historic_consum_df = (
    st.session_state["taules_normalitzades"][
        "historic_consum_df"
    ]
)

st.write(
    "Registres totals:",
    len(historic_consum_df),
)

st.write(
    "Registres aptes:",
    int(historic_consum_df["apte_historic_consum"].sum()),
)

st.dataframe(
    historic_consum_df,
    hide_index=True,
    use_container_width=True,
)

st.markdown("### Resum per companyia")

resum_consum = (
    historic_consum_df[
        historic_consum_df["apte_historic_consum"]
    ]
    .groupby("companyia_normalitzada")
    .agg(
        factures=("numero_factura", "count"),
        consum_total_m3=("consum_m3_normalitzat", "sum"),
        consum_total_kwh=("consum_kwh_normalitzat", "sum"),
        dies_totals=("dies_historic", "sum"),
        consum_m3_dia=("consum_m3_dia", "mean"),
        consum_kwh_dia=("consum_kwh_dia", "mean"),
    )
    .reset_index()
)

st.dataframe(
    resum_consum,
    hide_index=True,
    use_container_width=True,
)


st.markdown("### Resum ponderat per companyia")

historic_apte = historic_consum_df[
    historic_consum_df["apte_historic_consum"]
].copy()

# Dies vàlids per a cada unitat.
historic_apte["dies_m3"] = (
    historic_apte["dies_historic"].where(
        historic_apte["consum_m3_normalitzat"].notna()
    )
)

historic_apte["dies_kwh"] = (
    historic_apte["dies_historic"].where(
        historic_apte["consum_kwh_normalitzat"].notna()
    )
)

resum_consum = (
    historic_apte.groupby("companyia_normalitzada")
    .agg(
        factures=("numero_factura", "count"),

        consum_total_m3=("consum_m3_normalitzat", "sum"),
        dies_m3=("dies_m3", "sum"),

        consum_total_kwh=("consum_kwh_normalitzat", "sum"),
        dies_kwh=("dies_kwh", "sum"),
    )
    .reset_index()
)

resum_consum["consum_m3_dia_ponderat"] = (
    resum_consum["consum_total_m3"]
    / resum_consum["dies_m3"]
)

resum_consum["consum_kwh_dia_ponderat"] = (
    resum_consum["consum_total_kwh"]
    / resum_consum["dies_kwh"]
)

st.dataframe(
    resum_consum,
    hide_index=True,
    use_container_width=True,
)


historic_mensual_df = construir_historic_mensual_df(
    historic_consum_df
)

st.markdown("### Històric mensual de consums")

st.dataframe(
    historic_mensual_df,
    hide_index=True,
    use_container_width=True
)


st.markdown("### Auditoria de l'històric mensual")

# 1. Cobertura mensual
resum_cobertura = (
    historic_mensual_df
    .groupby("companyia_normalitzada")
    .agg(
        mesos=("mes", "count"),

        mesos_complets_m3=(
            "estat_cobertura_m3",
            lambda x: (x == "completa").sum()
        ),
        mesos_parcials_m3=(
            "estat_cobertura_m3",
            lambda x: (x == "parcial").sum()
        ),
        mesos_sense_dades_m3=(
            "estat_cobertura_m3",
            lambda x: (x == "sense_dades").sum()
        ),
        solapaments_m3=(
            "estat_cobertura_m3",
            lambda x: (x == "solapament").sum()
        ),

        mesos_complets_kwh=(
            "estat_cobertura_kwh",
            lambda x: (x == "completa").sum()
        ),
        mesos_parcials_kwh=(
            "estat_cobertura_kwh",
            lambda x: (x == "parcial").sum()
        ),
        mesos_sense_dades_kwh=(
            "estat_cobertura_kwh",
            lambda x: (x == "sense_dades").sum()
        ),
        solapaments_kwh=(
            "estat_cobertura_kwh",
            lambda x: (x == "solapament").sum()
        ),
    )
    .reset_index()
)

st.markdown("#### 1. Cobertura")
st.dataframe(
    resum_cobertura,
    hide_index=True,
    use_container_width=True
)


# 2. Reconciliació dels consums
aptes = historic_consum_df[
    historic_consum_df["apte_historic_consum"].fillna(False)
].copy()

resum_original = (
    aptes.groupby("companyia_normalitzada")
    .agg(
        consum_original_m3=(
            "consum_m3_normalitzat", "sum"
        ),
        consum_original_kwh=(
            "consum_kwh_normalitzat", "sum"
        ),
    )
    .reset_index()
)

resum_mensual = (
    historic_mensual_df
    .groupby("companyia_normalitzada")
    .agg(
        consum_mensual_m3=(
            "consum_m3_historic_mes", "sum"
        ),
        consum_mensual_kwh=(
            "consum_kwh_historic_mes", "sum"
        ),
    )
    .reset_index()
)

reconciliacio = resum_original.merge(
    resum_mensual,
    on="companyia_normalitzada",
    how="outer"
)

reconciliacio["diferencia_m3"] = (
    reconciliacio["consum_mensual_m3"]
    - reconciliacio["consum_original_m3"]
)

reconciliacio["diferencia_kwh"] = (
    reconciliacio["consum_mensual_kwh"]
    - reconciliacio["consum_original_kwh"]
)

st.markdown("#### 2. Reconciliació de consums")
st.dataframe(
    reconciliacio,
    hide_index=True,
    use_container_width=True
)


# 3. Mesos amb cobertura superior al 100%
solapaments = historic_mensual_df[
    (historic_mensual_df["estat_cobertura_m3"] == "solapament")
    | (historic_mensual_df["estat_cobertura_kwh"] == "solapament")
]

st.markdown("#### 3. Possibles solapaments")

if solapaments.empty:
    st.success("No s'han detectat mesos amb solapaments.")
else:
    st.warning(
        f"S'han detectat {len(solapaments)} registres mensuals "
        "amb cobertura superior al 100%."
    )
    st.dataframe(
        solapaments,
        hide_index=True,
        use_container_width=True
    )

# ==================================================
# DIAGNÒSTIC: DIES DE FACTURACIÓ VS DIES CALENDARIS
# ==================================================

diagnostic_dies = historic_consum_df[
    historic_consum_df["apte_historic_consum"].fillna(False)
].copy()

diagnostic_dies["data_inici"] = pd.to_datetime(
    diagnostic_dies["data_inici"],
    errors="coerce"
)

diagnostic_dies["data_fi"] = pd.to_datetime(
    diagnostic_dies["data_fi"],
    errors="coerce"
)

diagnostic_dies["dies_calendari"] = (
    diagnostic_dies["data_fi"].dt.normalize()
    - diagnostic_dies["data_inici"].dt.normalize()
).dt.days

diagnostic_dies["diferencia_dies"] = (
    diagnostic_dies["dies_historic"]
    - diagnostic_dies["dies_calendari"]
)

# Consum que efectivament acaba repartint la funció actual.
diagnostic_dies["consum_m3_repartit"] = (
    diagnostic_dies["consum_m3_normalitzat"]
    * diagnostic_dies["dies_calendari"]
    / diagnostic_dies["dies_historic"]
)

diagnostic_dies["consum_kwh_repartit"] = (
    diagnostic_dies["consum_kwh_normalitzat"]
    * diagnostic_dies["dies_calendari"]
    / diagnostic_dies["dies_historic"]
)

diagnostic_dies["diferencia_m3"] = (
    diagnostic_dies["consum_m3_repartit"]
    - diagnostic_dies["consum_m3_normalitzat"]
)

diagnostic_dies["diferencia_kwh"] = (
    diagnostic_dies["consum_kwh_repartit"]
    - diagnostic_dies["consum_kwh_normalitzat"]
)

st.markdown("### Diagnòstic dels dies")

resum_dies = (
    diagnostic_dies
    .groupby("companyia_normalitzada")
    .agg(
        factures=("numero_factura", "count"),
        dies_historic=("dies_historic", "sum"),
        dies_calendari=("dies_calendari", "sum"),
        diferencia_dies=("diferencia_dies", "sum"),
        consum_m3_original=("consum_m3_normalitzat", "sum"),
        consum_m3_repartit=("consum_m3_repartit", "sum"),
        consum_kwh_original=("consum_kwh_normalitzat", "sum"),
        consum_kwh_repartit=("consum_kwh_repartit", "sum"),
    )
    .reset_index()
)

st.dataframe(
    resum_dies,
    hide_index=True,
    use_container_width=True
)

st.markdown("### Factures amb diferències de dies")

columnes_diagnostic = [
    "companyia_normalitzada",
    "numero_factura",
    "data_inici",
    "data_fi",
    "dies_historic",
    "dies_calendari",
    "diferencia_dies",
]

st.dataframe(
    diagnostic_dies.loc[
        diagnostic_dies["diferencia_dies"] != 0,
        columnes_diagnostic
    ],
    hide_index=True,
    use_container_width=True
)

historic_mensual_df = afegir_consum_diari_mensual(
    historic_mensual_df
)

st.markdown("### Consum diari equivalent per mes")

columnes = [
    "companyia_normalitzada",
    "mes",
    "dies_coberts_m3",
    "consum_m3_historic_mes",
    "consum_m3_dia",
    "estat_cobertura_m3",
    "dies_coberts_kwh",
    "consum_kwh_historic_mes",
    "consum_kwh_dia",
    "estat_cobertura_kwh",
]

st.dataframe(
    historic_mensual_df[columnes],
    hide_index=True,
    use_container_width=True
)

historic_mensual_df = classificar_qualitat_historic_mensual(
    historic_mensual_df
)

st.markdown("### Qualitat de les dades mensuals")

resum_qualitat = (
    historic_mensual_df
    .groupby("companyia_normalitzada")
    .agg(
        mesos=("mes", "count"),

        m3_alta=("qualitat_m3", lambda x: (x == "alta").sum()),
        m3_mitjana=("qualitat_m3", lambda x: (x == "mitjana").sum()),
        m3_baixa=("qualitat_m3", lambda x: (x == "baixa").sum()),

        kwh_alta=("qualitat_kwh", lambda x: (x == "alta").sum()),
        kwh_mitjana=("qualitat_kwh", lambda x: (x == "mitjana").sum()),
        kwh_baixa=("qualitat_kwh", lambda x: (x == "baixa").sum()),
    )
    .reset_index()
)

st.dataframe(
    resum_qualitat,
    hide_index=True,
    use_container_width=True
)

resum_estadistic_mensual_df = (
    construir_resum_estadistic_mensual(
        historic_mensual_df
    )
)

st.markdown("### Resum estadístic de consum")

st.dataframe(
    resum_estadistic_mensual_df,
    hide_index=True,
    use_container_width=True
)


resum_estadistic_factures_df = (
    construir_resum_estadistic_factures(
        historic_consum_df
    )
)

st.markdown("### Resum estadístic per factura")

st.dataframe(
    resum_estadistic_factures_df,
    hide_index=True,
    use_container_width=True
)


# ================================================================
# ANÀLISI D'ESTACIONALITAT
# ================================================================

st.divider()
st.header("Anàlisi d'estacionalitat")

# ------------------------------------------------
# 1. CONSTRUCCIÓ DE LES DADES ESTACIONALS
# ------------------------------------------------

(
    estacionalitat_mensual_df,
    estacionalitat_df,
) = construir_estacionalitat_df(
    historic_consum_df
)

st.markdown("### 1. Històric mensual detallat")

show_dataframe(
    "Distribució mensual per any",
    estacionalitat_mensual_df,
)

st.markdown("### 2. Resum estacional per mes de l'any")

show_dataframe(
    "Mitjanes estacionals",
    estacionalitat_df,
)


# ------------------------------------------------
# 2. GRÀFICS ESTACIONALS
# ------------------------------------------------

st.markdown("### 3. Evolució estacional del consum")

noms_mesos = [
    "Gener", "Febrer", "Març", "Abril",
    "Maig", "Juny", "Juliol", "Agost",
    "Setembre", "Octubre", "Novembre", "Desembre",
]

mapa_mesos = dict(enumerate(noms_mesos, start=1))

configuracio_grafics = [
    {
        "unitat": "m3",
        "companyies": ["Agbar"],
        "titol": "Consum d'aigua — Agbar",
        "eix_y": "Consum d'aigua (m³/dia)",
    },
    {
        "unitat": "kwh",
        "companyies": ["Endesa", "Naturgy"],
        "titol": "Consum d'energia",
        "eix_y": "Consum d'energia (kWh/dia)",
    },
]

for config in configuracio_grafics:

    dades = estacionalitat_df[
        (estacionalitat_df["unitat"] == config["unitat"])
        & (
            estacionalitat_df["companyia_normalitzada"].isin(
                config["companyies"]
            )
        )
    ].copy()

    if dades.empty:
        st.info(
            f"No hi ha dades per al gràfic: {config['titol']}."
        )
        continue

    # Graella completa: els mesos sense dades queden com NaN.
    companyies = config["companyies"]

    graella = pd.MultiIndex.from_product(
        [range(1, 13), companyies],
        names=["mes_num", "companyia_normalitzada"],
    ).to_frame(index=False)

    dades = graella.merge(
        dades,
        on=["mes_num", "companyia_normalitzada"],
        how="left",
    )

    dades["mes_nom"] = dades["mes_num"].map(mapa_mesos)

    fig = px.line(
        dades,
        x="mes_num",
        y="mitjana_diaria_ponderada",
        color="companyia_normalitzada",
        markers=True,
        category_orders={
            "companyia_normalitzada": config["companyies"]
        },
        labels={
            "mes_num": "Mes",
            "mitjana_diaria_ponderada": config["eix_y"],
            "companyia_normalitzada": "Companyia",
        },
        title=config["titol"],
    )

    fig.update_xaxes(
        tickmode="array",
        tickvals=list(range(1, 13)),
        ticktext=noms_mesos,
        range=[0.7, 12.3],
    )

    fig.update_traces(
        connectgaps=False,
    )

    fig.update_layout(
        xaxis_title="Mes de l'any",
        yaxis_title=config["eix_y"],
        legend_title_text="Companyia",
        hovermode="x unified",
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
    )


# ------------------------------------------------
# 3. SOLIDESA DE L'ESTACIONALITAT
# ------------------------------------------------

st.markdown("### 4. Solidesa de l'estacionalitat")

solidesa_estacional_df = construir_solidesa_estacional_df(
    estacionalitat_mensual_df
)

st.write("### Qualitat de cobertura i estabilitat estacional")

columnes_solidesa = [
    "companyia_normalitzada",
    "unitat",
    "mes_num",
    "mes_nom",
    "anys_observats",
    "observacions_valides",
    "cobertura_mitjana",
    "cobertura_minima",
    "qualitat_cobertura",
    "anys_valids_estabilitat",
    "mitjana_consum_dia",
    "coeficient_variacio",
    "estabilitat_consum",
]

if not solidesa_estacional_df.empty:
    st.dataframe(
        solidesa_estacional_df[columnes_solidesa].round(3),
        use_container_width=True,
        hide_index=True,
    )

    resum_solidesa_df = (
        solidesa_estacional_df
        .groupby(
            [
                "companyia_normalitzada",
                "unitat",
                "qualitat_cobertura",
                "estabilitat_consum",
            ],
            dropna=False,
        )
        .size()
        .reset_index(name="nombre_mesos")
        .sort_values(
            ["companyia_normalitzada", "unitat", "qualitat_cobertura"]
        )
    )

    st.write("### Resum de solidesa estacional")
    st.dataframe(
        resum_solidesa_df,
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("No hi ha dades suficients per avaluar la solidesa estacional.")

# ------------------------------------------------
# 4. COMPARACIÓ AMB LES FACTURES
# ------------------------------------------------

st.markdown("### 5. Comparació amb el consum per factura")

comparacio_estacional_df = comparar_estacionalitat_factures(
    historic_consum_df,
    estacionalitat_df,
)

columnes_comparacio = [
    "companyia_normalitzada",
    "unitat",
    "mes_num",
    "mes_nom",
    "anys_observats",
    "mitjana_diaria_ponderada",
    "nombre_factures",
    "mitjana_factura_dia",
    "mitjana_ponderada_factura_dia",
    "mediana_factura_dia",
    "desviacio_factura_dia",
    "diferencia_pct",
    "relacio_estacional_global",
]

if not comparacio_estacional_df.empty:

    show_dataframe(
        "Comparació estacional i global",
        comparacio_estacional_df[columnes_comparacio].sort_values(
            [
                "companyia_normalitzada",
                "unitat",
                "mes_num",
            ]
        ),
    )
else:
    st.info("No hi ha dades suficients per fer la comparació.")


# ------------------------------------------------
# 5. CONTEXT D'INTERPRETACIÓ
# ------------------------------------------------

st.markdown("### 6. Context dels consums")

st.write(
    """
    **Aigua (Agbar):** consum d'aigua de l'habitatge.

    **Electricitat (Endesa):** inclou els usos elèctrics de
    l'habitatge, entre els quals hi ha calefacció i aire condicionat.
    Per tant, cal estudiar possibles increments a l'hivern i a l'estiu.

    **Gas (Naturgy):** s'utilitza exclusivament per aigua calenta
    sanitària. Es representa en kWh i no es duplica en m³.
    El seu patró estacional pot reflectir variacions en l'ús d'aigua
    calenta, però no el consum de calefacció.
    """
)
