"""
test_invoice_reader.py

Pantalla compacta de validació i preparació de l'històric de consums.

Flux:
1. Extreure les factures.
2. Normalitzar-les i validar quins períodes són aptes.
3. Revisar la cobertura i la reconciliació mensual.
4. Analitzar per separat el nivell anual i l'índex estacional.

Les auditories puntuals ja tancades no es repeteixen aquí.
Aquesta pantalla se centra en el conjunt de dades que alimentarà
la futura predicció.
"""

import pandas as pd
import plotly.express as px
import streamlit as st

from invoice_reader import (
    process_invoice_files,
)

from normalitzacio import (
    construir_taules_normalitzades,
    construir_historic_mensual_df,
    construir_estacionalitat_df,
    construir_solidesa_estacional_df,
)


# ================================================================
# CONFIGURACIÓ I FUNCIONS DE PRESENTACIÓ
# ================================================================

st.set_page_config(
    page_title="Validació i preparació de consums",
    layout="wide",
)

NOMS_MESOS = [
    "Gener", "Febrer", "Març", "Abril",
    "Maig", "Juny", "Juliol", "Agost",
    "Setembre", "Octubre", "Novembre", "Desembre",
]

st.title("Validació i preparació de consums")
st.caption(
    "Extracció, normalització, cobertura i estacionalitat. "
    "Aquesta pantalla prepara les dades per a la fase de predicció."
)


def mostrar_taula(titol, dataframe, columnes=None):
    """Mostra una taula dins d'un expander per mantenir la pantalla neta."""
    with st.expander(titol):
        if dataframe is None or dataframe.empty:
            st.info("No hi ha registres per mostrar.")
            return

        dades = dataframe
        if columnes is not None:
            disponibles = [c for c in columnes if c in dades.columns]
            dades = dades[disponibles]

        st.dataframe(
            dades,
            hide_index=True,
            use_container_width=True,
        )


def exportar_csv(nom, dataframe, clau):
    """Afegeix una descàrrega CSV si hi ha dades."""
    if dataframe is None or dataframe.empty:
        return

    st.download_button(
        label=f"Descarregar {nom} (CSV)",
        data=dataframe.to_csv(
            index=False,
            sep=";",
            decimal=",",
        ).encode("utf-8-sig"),
        file_name=f"{nom}.csv",
        mime="text/csv",
        key=clau,
    )


def formatar_resum_aptes(historic):
    """Resumeix factures i consums aptes, sense duplicar m³/kWh de Naturgy."""
    aptes = historic[
        historic["apte_historic_consum"].fillna(False)
    ].copy()

    if aptes.empty:
        return pd.DataFrame()

    registres = []
    for companyia, grup in aptes.groupby("companyia_normalitzada"):
        if companyia == "Agbar":
            unitat = "m³"
            columna_consum = "consum_m3_normalitzat"
        else:
            unitat = "kWh"
            columna_consum = "consum_kwh_normalitzat"

        consum = pd.to_numeric(grup[columna_consum], errors="coerce")
        dies = pd.to_numeric(grup["dies_historic"], errors="coerce")
        valid = consum.notna() & dies.gt(0)

        total_consum = consum[valid].sum()
        total_dies = dies[valid].sum()

        registres.append({
            "companyia": companyia,
            "unitat_model": unitat,
            "factures_aptes": int(len(grup)),
            "dies_coberts_factura": int(total_dies),
            f"consum_total_{unitat}": total_consum,
            f"consum_diari_ponderat_{unitat}": (
                total_consum / total_dies if total_dies else float("nan")
            ),
        })

    return pd.DataFrame(registres)


# ================================================================
# 1. EXTRACCIÓ
# ================================================================

st.subheader("1. Extracció de factures")

with st.expander("Configuració de l'extracció", expanded=True):
    mode = st.radio(
        "Documents que vols processar",
        [
            "Una factura per companyia",
            "Tres factures per companyia",
            "Totes les factures compatibles",
        ],
        horizontal=True,
    )

    limit = {
        "Una factura per companyia": 1,
        "Tres factures per companyia": 3,
        "Totes les factures compatibles": None,
    }[mode]

    if st.button("Executar extracció", type="primary"):
        with st.spinner("Llegint i processant els PDFs de Google Drive..."):
            extracted_df = process_invoice_files(
                limit_per_company=limit,
                show_progress=True,
            )

        st.session_state["invoice_test_df"] = extracted_df
        st.session_state.pop("taules_normalitzades", None)
        st.success(f"Extracció finalitzada: {len(extracted_df)} documents.")


if "invoice_test_df" not in st.session_state:
    st.info("Executa l'extracció per començar.")
    st.stop()

df = st.session_state["invoice_test_df"].copy()

if df.empty:
    st.warning("L'extracció no ha retornat cap document.")
    st.stop()

# Resum compacte de l'extracció; el detall queda plegat.
if "estat_extraccio" in df.columns:
    resum_extraccio = (
        df.groupby(
            ["servei", "companyia", "estat_extraccio"],
            dropna=False,
        )
        .size()
        .reset_index(name="documents")
    )
    st.dataframe(
        resum_extraccio,
        hide_index=True,
        use_container_width=True,
    )

metriques_extraccio = st.columns(3)
metriques_extraccio[0].metric("Documents", len(df))
if "qualitat_consum" in df.columns:
    metriques_extraccio[1].metric(
        "Consums reals",
        int(df["qualitat_consum"].eq("real_factura").sum()),
    )
    metriques_extraccio[2].metric(
        "Consums estimats",
        int(df["qualitat_consum"].eq("estimat").sum()),
    )

columnes_detall_factures = [
    c for c in [
        "servei", "companyia", "numero_factura", "data_inici", "data_fi",
        "dies_facturats", "consum", "unitat_consum", "import_total",
        "tipus_lectura", "qualitat_consum", "consum_apte_model_base",
        "tipus_factura", "estat_extraccio", "possible_duplicat",
    ]
    if c in df.columns
]
mostrar_taula(
    "Detall de factures extretes (consulta)",
    df,
    columnes_detall_factures,
)
exportar_csv("factures_extretes", df, "export_factures_extretes")


# ================================================================
# 2. NORMALITZACIÓ
# ================================================================

st.divider()
st.subheader("2. Normalització i aptitud per al model")

if st.button(
    "Executar / actualitzar normalització",
    type="primary",
    key="executar_normalitzacio",
):
    with st.spinner("Construint les taules normalitzades..."):
        st.session_state["taules_normalitzades"] = (
            construir_taules_normalitzades(df)
        )
    st.success("Normalització finalitzada.")

if "taules_normalitzades" not in st.session_state:
    st.info("Executa la normalització per continuar amb l'històric.")
    st.stop()

taules = st.session_state["taules_normalitzades"]
historic_consum_df = taules.get("historic_consum_df", pd.DataFrame())

if historic_consum_df.empty:
    st.warning(
        "La normalització no ha generat cap període de consum apte. "
        "Revisa les factures i els criteris d'inclusió."
    )
    st.stop()

total_periodes = len(historic_consum_df)
aptes_periodes = int(
    historic_consum_df["apte_historic_consum"].fillna(False).sum()
)

m1, m2, m3 = st.columns(3)
m1.metric("Factures extretes", f"{len(df):,}".replace(",", "."))
m2.metric("Períodes històrics", f"{total_periodes:,}".replace(",", "."))
m3.metric("Períodes aptes", f"{aptes_periodes:,}".replace(",", "."))

resum_aptes = formatar_resum_aptes(historic_consum_df)
st.markdown("#### Resum de consum apte")
st.dataframe(
    resum_aptes,
    hide_index=True,
    use_container_width=True,
)

mostrar_taula(
    "Detall de períodes de factura (consulta)",
    historic_consum_df,
)
exportar_csv(
    "historic_consum_periode",
    historic_consum_df,
    "export_historic_periode",
)

# Resum de documents normalitzats i criteris d'exclusió.
factures_norm_df = taules.get("factures_norm_df", pd.DataFrame())
consums_df = taules.get("consums_df", pd.DataFrame())

if not consums_df.empty and "companyia_normalitzada" in consums_df.columns:
    columnes_agregacio = {
        "factures": ("factura_id", "count"),
        "aptes": ("consum_apte_model_base", "sum"),
    }
    resum_model = (
        consums_df.groupby("companyia_normalitzada")
        .agg(**columnes_agregacio)
        .reset_index()
    )
    resum_model["no_aptes"] = resum_model["factures"] - resum_model["aptes"]
    mostrar_taula("Aptitud per companyia", resum_model)


# ================================================================
# 3. HISTÒRIC MENSUAL I QUALITAT DE COBERTURA
# ================================================================

st.divider()
st.subheader("3. Històric mensual i qualitat de les dades")

historic_mensual_df = construir_historic_mensual_df(historic_consum_df)

if historic_mensual_df.empty:
    st.warning("No s'ha pogut construir l'històric mensual.")
    st.stop()

# Reconciliació: la distribució mensual ha de conservar el consum facturat.
aptes = historic_consum_df[
    historic_consum_df["apte_historic_consum"].fillna(False)
].copy()

original = (
    aptes.groupby("companyia_normalitzada")
    .agg(
        consum_m3_original=("consum_m3_normalitzat", "sum"),
        consum_kwh_original=("consum_kwh_normalitzat", "sum"),
    )
    .reset_index()
)

mensual = (
    historic_mensual_df.groupby("companyia_normalitzada")
    .agg(
        consum_m3_mensual=("consum_m3_historic_mes", "sum"),
        consum_kwh_mensual=("consum_kwh_historic_mes", "sum"),
    )
    .reset_index()
)

reconciliacio = original.merge(
    mensual,
    on="companyia_normalitzada",
    how="outer",
)

for unitat in ["m3", "kwh"]:
    reconciliacio[f"diferencia_{unitat}"] = (
        reconciliacio[f"consum_{unitat}_mensual"].fillna(0)
        - reconciliacio[f"consum_{unitat}_original"].fillna(0)
    )

st.markdown("#### Reconciliació de consums")
st.dataframe(
    reconciliacio.round(6),
    hide_index=True,
    use_container_width=True,
)

# Cobertura i possibles solapaments.
columnes_cobertura = [
    c for c in [
        "companyia_normalitzada",
        "mes",
        "dies_coberts_m3",
        "dies_coberts_kwh",
        "dies_calendari",
        "estat_cobertura_m3",
        "estat_cobertura_kwh",
    ]
    if c in historic_mensual_df.columns
]

mostrar_taula(
    "Detall mensual i cobertura (consulta)",
    historic_mensual_df,
    columnes_cobertura,
)

columnes_solapament = [
    c for c in [
        "companyia_normalitzada",
        "mes",
        "dies_coberts_m3",
        "dies_coberts_kwh",
        "dies_calendari",
        "estat_cobertura_m3",
        "estat_cobertura_kwh",
    ]
    if c in historic_mensual_df.columns
]

solapaments = historic_mensual_df[
    historic_mensual_df.get(
        "estat_cobertura_m3",
        pd.Series(index=historic_mensual_df.index, dtype="object"),
    ).eq("solapament")
    | historic_mensual_df.get(
        "estat_cobertura_kwh",
        pd.Series(index=historic_mensual_df.index, dtype="object"),
    ).eq("solapament")
]

if solapaments.empty:
    st.success("No s'han detectat mesos amb cobertura superior al 100%.")
else:
    st.warning(f"S'han detectat {len(solapaments)} registres amb solapaments.")
    st.dataframe(
        solapaments[columnes_solapament],
        hide_index=True,
        use_container_width=True,
    )

# Qualitat global de cobertura per companyia.
resum_cobertura = (
    historic_mensual_df.groupby("companyia_normalitzada")
    .agg(
        mesos=("mes", "count"),
        mesos_complets_m3=(
            "estat_cobertura_m3",
            lambda x: x.eq("completa").sum(),
        ),
        mesos_parcials_m3=(
            "estat_cobertura_m3",
            lambda x: x.eq("parcial").sum(),
        ),
        mesos_complets_kwh=(
            "estat_cobertura_kwh",
            lambda x: x.eq("completa").sum(),
        ),
        mesos_parcials_kwh=(
            "estat_cobertura_kwh",
            lambda x: x.eq("parcial").sum(),
        ),
    )
    .reset_index()
)
mostrar_taula("Resum de cobertura", resum_cobertura)


# ================================================================
# 4. ESTACIONALITAT: CONSUM BRUT I ÍNDEX NORMALITZAT
# ================================================================

st.divider()
st.subheader("4. Anàlisi d'estacionalitat")

estacionalitat_mensual_df, estacionalitat_df = (
    construir_estacionalitat_df(historic_consum_df)
)

if estacionalitat_mensual_df.empty or estacionalitat_df.empty:
    st.warning("No hi ha dades suficients per construir l'estacionalitat.")
    st.stop()

st.markdown(
    """
    El consum diari brut mostra l'evolució real, però barreja dos fenòmens:
    canvis generals d'un any a l'altre i diferències entre estacions.
    L'índex estacional normalitza cada mes respecte del nivell mitjà del
    mateix any. Només s'utilitzen mesos amb una cobertura mínima del 75%
    per calcular aquesta base anual, i només es calcula si l'any
    disposa d'almenys nou mesos vàlids. Així evitem anomenar "anual"
    una mitjana construïda a partir d'un tram estacional curt.
    """
)

# Gràfic 1: consum diari observat per any i mes.
st.markdown("#### 4.1 Evolució del consum diari brut")

configuracions = [
    ("Agbar", "m3", "m³/dia"),
    ("Endesa", "kwh", "kWh/dia"),
    ("Naturgy", "kwh", "kWh/dia"),
]

for companyia, unitat, etiqueta in configuracions:
    dades = estacionalitat_mensual_df[
        estacionalitat_mensual_df["companyia_normalitzada"].eq(companyia)
        & estacionalitat_mensual_df["unitat"].eq(unitat)
    ].copy()

    if dades.empty:
        continue

    dades["mes_nom"] = dades["mes_num"].map(
        dict(enumerate(NOMS_MESOS, start=1))
    )

    fig = px.line(
        dades,
        x="mes_num",
        y="consum_dia",
        color="any",
        markers=True,
        hover_data=["cobertura", "dies_coberts", "factures"],
        title=f"{companyia} — consum diari per any",
        labels={
            "mes_num": "Mes",
            "consum_dia": etiqueta,
            "any": "Any",
            "cobertura": "Cobertura",
            "dies_coberts": "Dies coberts",
            "factures": "Factures",
        },
    )
    fig.update_xaxes(
        tickmode="array",
        tickvals=list(range(1, 13)),
        ticktext=NOMS_MESOS,
    )
    fig.update_layout(hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)

# Gràfic 2: índex estacional. 1.0 = mitjana anual.
st.markdown("#### 4.2 Perfil estacional normalitzat")
st.caption(
    "Un índex d'1,10 indica un consum diari un 10% superior "
    "a la mitjana d'aquell any; 0,90 indica un 10% inferior."
)

for companyia, unitat, etiqueta in configuracions:
    dades = estacionalitat_mensual_df[
        estacionalitat_mensual_df["companyia_normalitzada"].eq(companyia)
        & estacionalitat_mensual_df["unitat"].eq(unitat)
    ].copy()

    if dades.empty or "index_estacional_any" not in dades.columns:
        continue

    dades = dades[dades["index_estacional_any"].notna()].copy()
    if dades.empty:
        st.info(
            f"{companyia}: encara no hi ha prou mesos coberts "
            "per construir un perfil normalitzat."
        )
        continue

    fig = px.line(
        dades,
        x="mes_num",
        y="index_estacional_any",
        color="any",
        markers=True,
        hover_data=["cobertura", "desviacio_anual_pct"],
        title=f"{companyia} — índex estacional per any",
        labels={
            "mes_num": "Mes",
            "index_estacional_any": "Índex (1 = mitjana anual)",
            "any": "Any",
            "cobertura": "Cobertura",
            "desviacio_anual_pct": "Diferència vs mitjana anual (%)",
        },
    )
    fig.add_hline(y=1, line_dash="dash")
    fig.update_xaxes(
        tickmode="array",
        tickvals=list(range(1, 13)),
        ticktext=NOMS_MESOS,
    )
    fig.update_layout(hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)

# Resum per mes de l'any: conserva valors bruts i incorpora índex normalitzat.
columnes_estacionalitat = [
    "companyia_normalitzada",
    "unitat",
    "mes_num",
    "mes_nom",
    "anys_observats",
    "observacions",
    "mitjana_diaria_ponderada",
    "mitjana_index_estacional",
    "mediana_index_estacional",
    "desviacio_index_estacional",
    "observacions_index_valides",
    "mesos_valids_any",
]

mostrar_taula(
    "Resum estacional per mes (valors i índex)",
    estacionalitat_df,
    columnes_estacionalitat,
)

# Cobertura i estabilitat calculada sobre l'índex normalitzat.
solidesa_estacional_df = construir_solidesa_estacional_df(
    estacionalitat_mensual_df
)

st.markdown("#### 4.3 Qualitat i estabilitat del patró estacional")
columnes_solidesa = [
    "companyia_normalitzada",
    "unitat",
    "mes_num",
    "mes_nom",
    "anys_observats",
    "cobertura_mitjana",
    "cobertura_minima",
    "qualitat_cobertura",
    "anys_valids_estabilitat",
    "mitjana_index_estacional",
    "mesos_valids_any",
    "coeficient_variacio",
    "metrica_estabilitat",
    "estabilitat_consum",
]

if not solidesa_estacional_df.empty:
    disponibles = [
        c for c in columnes_solidesa
        if c in solidesa_estacional_df.columns
    ]
    st.dataframe(
        solidesa_estacional_df[disponibles].round(3),
        hide_index=True,
        use_container_width=True,
    )

# Nota interpretativa específica de la mostra actual.
st.info(
    "La solidesa no és equivalent a causalitat ni a una predicció validada. "
    "Els mesos d'un mateix període de factura comparteixen una mateixa "
    "taxa diària distribuïda; per tant, no són observacions independents. "
    "Naturgy disposa de molt poca cobertura històrica i s'ha de tractar "
    "com una sèrie exploratòria."
)

mostrar_taula(
    "Detall mensual utilitzat en l'anàlisi estacional",
    estacionalitat_mensual_df,
)
exportar_csv(
    "estacionalitat_mensual",
    estacionalitat_mensual_df,
    "export_estacionalitat_mensual",
)
exportar_csv(
    "resum_estacional",
    estacionalitat_df,
    "export_resum_estacional",
)

# ================================================================
# 5. ESTAT DE PREPARACIÓ PER A LA PREDICCIÓ
# ================================================================

st.divider()
st.subheader("5. Estat de preparació per a la predicció")

st.write(
    {
        "factures_extretes": int(len(df)),
        "períodes_històrics": int(len(historic_consum_df)),
        "períodes_aptes": int(aptes_periodes),
        "mesos_companyia": int(len(historic_mensual_df)),
        "sèries_estacionals": int(len(estacionalitat_df)),
        "mesos_amb_index_anual": int(
            estacionalitat_mensual_df.get(
                "index_estacional_any",
                pd.Series(dtype=float),
            ).notna().sum()
        ),
    }
)

st.caption(
    "La següent fase serà construir les variables de predicció "
    "a partir de l'històric validat: nivell/trend, calendari, "
    "índex estacional i qualitat/cobertura de cada observació."
)
