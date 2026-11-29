"""
test_forecast_economia.py
Auditoria de la informació econòmica disponible abans de construir el model d'import.
"""
import pandas as pd
import streamlit as st

from invoice_reader import process_invoice_files
from normalitzacio import construir_taules_normalitzades
from prediccio_economia import (
    construir_historic_mensual_economia_df,
    auditar_integritat_economia,
)

st.set_page_config(page_title="Auditoria econòmica", layout="wide")
st.title("Auditoria econòmica de factures")
st.caption(
    "Inventariem els imports extrets i la seva cobertura abans de definir "
    "les regles de càlcul de cada companyia."
)

if st.button("Actualitzar dades des de Google Drive", type="primary"):
    with st.spinner("Llegint factures i construint taules..."):
        factures = process_invoice_files(show_progress=False)
        taules = construir_taules_normalitzades(factures)

    st.session_state["forecast_economia_factures"] = taules.get(
        "factures_norm_df", pd.DataFrame()
    )
    st.session_state["forecast_economia_df"] = taules.get(
        "economia_df", pd.DataFrame()
    )
    st.success("Dades actualitzades.")

if (
    "forecast_economia_factures" not in st.session_state
    or "forecast_economia_df" not in st.session_state
):
    st.info("Actualitza les dades per començar.")
    st.stop()

factures = st.session_state["forecast_economia_factures"].copy()
economia = st.session_state["forecast_economia_df"].copy()

if factures.empty:
    st.warning("No s'han recuperat factures.")
    st.stop()

st.subheader("1. Cobertura econòmica per companyia")
columnes_import = [
    c for c in [
        "import_total", "import_fix", "import_variable",
        "import_factura_aigua", "import_subministrament_aigua",
        "import_canon_aigua", "import_iva_aigua",
        "import_clavegueram", "import_residus", "import_tmtr",
    ] if c in factures.columns
]

for c in columnes_import:
    factures[c] = pd.to_numeric(factures[c], errors="coerce")

resum_cobertura = []
for companyia, grup in factures.groupby("companyia_normalitzada", dropna=False):
    fila = {
        "companyia": companyia,
        "factures": len(grup),
        "factures_amb_import_total": int(grup["import_total"].notna().sum())
            if "import_total" in grup else 0,
    }
    for c in columnes_import:
        fila[c + "_identificat"] = int(grup[c].notna().sum())
    resum_cobertura.append(fila)

st.dataframe(
    pd.DataFrame(resum_cobertura),
    hide_index=True,
    use_container_width=True,
)

st.subheader("2. Conceptes econòmics normalitzats")
if economia.empty:
    st.warning("La taula economia_df és buida.")
else:
    resum_conceptes = (
        economia.groupby(
            ["companyia", "concepte", "tipus_factura"],
            dropna=False,
            as_index=False,
        )
        .agg(
            registres=("import_eur", "count"),
            import_total_eur=("import_eur", "sum"),
            import_mitja_eur=("import_eur", "mean"),
            primer_periode=("data_inici", "min"),
            ultim_periode=("data_fi", "max"),
        )
        .sort_values(["companyia", "concepte", "tipus_factura"])
    )
    st.dataframe(
        resum_conceptes.round(3),
        hide_index=True,
        use_container_width=True,
    )

st.subheader("3. Revisió de factures i imports")
columnes_detall = [
    "companyia_normalitzada", "numero_factura", "data_emissio",
    "data_inici", "data_fi", "dies_facturats",
    "tipus_factura_normalitzat", "duplicat_exclos",
    "import_total", "import_fix", "import_variable",
    "import_factura_aigua", "import_subministrament_aigua",
    "import_canon_aigua", "import_iva_aigua",
    "import_clavegueram", "import_residus", "import_tmtr",
    "estat_extraccio", "observacions",
]
columnes_detall = [c for c in columnes_detall if c in factures.columns]
st.dataframe(
    factures[columnes_detall].sort_values(
        ["companyia_normalitzada", "data_inici", "data_emissio"],
        na_position="last",
    ),
    hide_index=True,
    use_container_width=True,
)

st.subheader("4. Control de coherència d'Agbar")
if "Agbar" in factures["companyia_normalitzada"].dropna().unique():
    aigua = factures[
        factures["companyia_normalitzada"].eq("Agbar")
    ].copy()
    components = [
        c for c in [
            "import_subministrament_aigua", "import_canon_aigua",
            "import_iva_aigua", "import_clavegueram",
            "import_residus", "import_tmtr",
        ] if c in aigua.columns
    ]
    aigua["suma_components_eur"] = aigua[components].sum(
        axis=1, min_count=1
    )
    aigua["diferencia_total_eur"] = (
        aigua["suma_components_eur"] - aigua["import_total"]
    )
    st.caption(
        "La suma compara els conceptes desglossats amb l'import total. "
        "No s'hi afegeix import_factura_aigua perquè és un subtotal."
    )
    st.dataframe(
        aigua[[
            c for c in [
                "numero_factura", "data_emissio", "import_total",
                "import_factura_aigua", *components,
                "suma_components_eur", "diferencia_total_eur",
            ] if c in aigua.columns
        ]].round(3),
        hide_index=True,
        use_container_width=True,
    )
else:
    st.info("No hi ha factures d'Agbar.")

st.subheader("5. Registres utilitzables després de l'ocupació")
if not economia.empty:
    economia_model = economia.copy()

    if "duplicat_exclos" in economia_model.columns:
        economia_model["duplicat_exclos"] = (
            economia_model["duplicat_exclos"]
            .fillna(False)
            .astype(bool)
        )
        duplicats = int(economia_model["duplicat_exclos"].sum())
        economia_model = economia_model[
            ~economia_model["duplicat_exclos"]
        ].copy()
    else:
        duplicats = 0

    if "fase_ocupacio" in economia_model.columns:
        anteriors_transicio = int(
            economia_model["fase_ocupacio"].ne("ocupacio").sum()
        )
        economia_model = economia_model[
            economia_model["fase_ocupacio"].eq("ocupacio")
        ].copy()
    else:
        anteriors_transicio = 0

    c1, c2, c3 = st.columns(3)
    c1.metric("Registres econòmics totals", len(economia))
    c2.metric("Registres duplicats exclosos", duplicats)
    c3.metric("Registres abans / transició", anteriors_transicio)

    st.caption(
        "Aquesta vista exclou duplicats i períodes anteriors o de transició. "
        "Les regularitzacions es mantenen identificades separadament: no "
        "s'han de barrejar amb les factures ordinàries en el model de consum."
    )

    resum_model = (
        economia_model.groupby(
            ["companyia", "concepte", "tipus_factura"],
            dropna=False,
            as_index=False,
        )
        .agg(
            registres=("import_eur", "count"),
            import_total_eur=("import_eur", "sum"),
            import_mitja_eur=("import_eur", "mean"),
            primer_periode=("data_inici", "min"),
            ultim_periode=("data_fi", "max"),
        )
        .sort_values(["companyia", "concepte", "tipus_factura"])
    )
    st.dataframe(
        resum_model.round(3),
        hide_index=True,
        use_container_width=True,
    )

    if "tipus_factura" in economia_model.columns:
        no_identificades = economia_model[
            economia_model["tipus_factura"].eq("no_identificada")
        ]

        if not no_identificades.empty:
            # economia_df té diverses files per factura d'Agbar.
            # Comptem factures úniques, no conceptes econòmics.
            claus_factura = [
                c for c in ["factura_id", "companyia", "numero_factura"]
                if c in no_identificades.columns
            ]
            factures_no_identificades = (
                no_identificades[claus_factura]
                .drop_duplicates()
            )

            resum_no_identificades = (
                factures_no_identificades.groupby(
                    "companyia",
                    dropna=False,
                    as_index=False,
                )
                .agg(factures_no_identificades=("numero_factura", "count"))
            )

            st.warning(
                f"Hi ha {len(factures_no_identificades)} factures "
                "d'ocupació sense tipus de factura identificat "
                "(no són registres/conceptes individuals)."
            )
            st.dataframe(
                resum_no_identificades,
                hide_index=True,
                use_container_width=True,
            )
            st.caption(
                "En el cas d'Agbar, la classificació no identificada no "
                "impedeix utilitzar els imports desglossats: cal validar "
                "que no siguin ajustos abans d'etiquetar-los com a "
                "factures ordinàries. En Endesa, cal revisar les factures "
                "no classificades abans de separar-les de les regularitzacions."
            )

st.subheader("6. Històric econòmic mensual normalitzat")

resultat_economia = construir_historic_mensual_economia_df(
    economia,
    cobertura_minima=0.90,
)
economia_mensual = resultat_economia["mensual"]
regularitzacions = resultat_economia["regularitzacions"]
economia_detall_mensual = resultat_economia["detall_mensual"]
economia_exclosos = resultat_economia["exclosos"]

if economia_mensual.empty:
    st.info("Encara no hi ha registres ordinaris amb períodes vàlids per construir l'històric mensual.")
else:
    c1, c2, c3 = st.columns(3)
    c1.metric("Sèries companyia/concepte/mes", len(economia_mensual))
    c2.metric("Mesos aptes per al model", int(economia_mensual["mes_apte_model"].sum()))
    c3.metric("Mesos amb solapaments", int(economia_mensual["solapament"].sum()))

    st.caption(
        "Els imports ordinaris es distribueixen pels dies del període "
        "[inici, fi). La cobertura compta dies únics: els solapaments "
        "es detecten explícitament i impedeixen considerar apte el mes."
    )
    st.dataframe(
        economia_mensual.round(3),
        hide_index=True,
        use_container_width=True,
    )

with st.expander("Detall mensual per factura"):
    st.dataframe(
        economia_detall_mensual.round(3),
        hide_index=True,
        use_container_width=True,
    )

st.markdown("**Regularitzacions separades**")
if regularitzacions.empty:
    st.info("No hi ha regularitzacions posteriors a l'ocupació.")
else:
    st.caption(
        "No es reparteixen com a despesa recurrent: es conserven com "
        "a esdeveniments econòmics en el mes d'emissió."
    )
    st.dataframe(
        regularitzacions,
        hide_index=True,
        use_container_width=True,
    )

if not economia_exclosos.empty:
    with st.expander("Registres exclosos de la sèrie mensual"):
        st.dataframe(
            economia_exclosos,
            hide_index=True,
            use_container_width=True,
        )

st.subheader("7. Auditoria d'integritat econòmica")

resultat_integritat = auditar_integritat_economia(
    factures,
    economia,
    tolerancia_eur=0.02,
)

resum_integritat = resultat_integritat["resum"]
if not resum_integritat.empty:
    fila_integritat = resum_integritat.iloc[0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Claus de factura repetides",
        int(fila_integritat["claus_factura_duplicades"]),
    )
    c2.metric(
        "Conceptes repetits per factura",
        int(fila_integritat["parelles_factura_concepte_duplicades"]),
    )
    c3.metric(
        "Agbar conciliades",
        f'{int(fila_integritat["factures_agbar_conciliades"])} / '
        f'{int(fila_integritat["factures_agbar_conciliables"])}',
    )
    c4.metric(
        "Agbar amb diferències",
        int(fila_integritat["factures_agbar_amb_diferencia"]),
    )
    st.dataframe(resum_integritat, hide_index=True, use_container_width=True)

with st.expander("Claus de factura repetides"):
    st.dataframe(
        resultat_integritat["duplicats_factures"],
        hide_index=True,
        use_container_width=True,
    )

with st.expander("Conceptes econòmics repetits dins d'una factura"):
    st.dataframe(
        resultat_integritat["duplicats_conceptes"],
        hide_index=True,
        use_container_width=True,
    )

with st.expander("Conciliació dels imports d'Agbar"):
    st.caption(
        "La conciliació només és concloent quan tots sis conceptes "
        "desglossats i l'import total estan disponibles. Tolerància: 0,02 €."
    )
    st.dataframe(
        resultat_integritat["reconciliacio_agbar"].round(3),
        hide_index=True,
        use_container_width=True,
    )

# Comprovem que la distribució mensual conserva l'import de cada
# factura/concepte ordinari vàlid, sense extrapolacions ni pèrdues.
if not economia.empty and not economia_detall_mensual.empty:
    base_conservacio = economia.copy()
    base_conservacio["data_inici"] = pd.to_datetime(
        base_conservacio["data_inici"], errors="coerce"
    )
    base_conservacio["data_fi"] = pd.to_datetime(
        base_conservacio["data_fi"], errors="coerce"
    )
    base_conservacio["import_eur"] = pd.to_numeric(
        base_conservacio["import_eur"], errors="coerce"
    )
    base_conservacio["duplicat_exclos"] = (
        base_conservacio["duplicat_exclos"]
        .map(
            lambda valor: (
                valor
                if isinstance(valor, bool)
                else str(valor).strip().lower()
                in {"true", "1", "sí", "si", "yes"}
            )
        )
        .fillna(False)
    )
    base_conservacio = base_conservacio[
        base_conservacio["tipus_factura"].eq("ordinaria")
        & base_conservacio["fase_ocupacio"].eq("ocupacio")
        & ~base_conservacio["duplicat_exclos"]
        & base_conservacio["import_eur"].notna()
        & base_conservacio["data_inici"].notna()
        & base_conservacio["data_fi"].notna()
        & (base_conservacio["data_fi"] > base_conservacio["data_inici"])
    ].copy()

    totals_origen = (
        base_conservacio.groupby(
            ["factura_id", "concepte"], as_index=False, dropna=False
        )
        .agg(import_origen_eur=("import_eur", "sum"))
    )
    totals_distribuits = (
        economia_detall_mensual.groupby(
            ["factura_id", "concepte"], as_index=False, dropna=False
        )
        .agg(import_distribuit_eur=("import_ordinari_mes_eur", "sum"))
    )
    conservacio = totals_origen.merge(
        totals_distribuits,
        on=["factura_id", "concepte"],
        how="left",
    )
    conservacio["import_distribuit_eur"] = (
        conservacio["import_distribuit_eur"].fillna(0)
    )
    conservacio["diferencia_eur"] = (
        conservacio["import_distribuit_eur"]
        - conservacio["import_origen_eur"]
    )
    conservacio["conserva_import"] = (
        conservacio["diferencia_eur"].abs() <= 0.02
    )

    c1, c2, c3 = st.columns(3)
    c1.metric("Imports origen comprovats", len(conservacio))
    c2.metric(
        "Imports conservats",
        int(conservacio["conserva_import"].sum()),
    )
    c3.metric(
        "Diferències de distribució",
        int((~conservacio["conserva_import"]).sum()),
    )
    with st.expander("Detall de conservació dels imports mensuals"):
        st.dataframe(
            conservacio.round(4),
            hide_index=True,
            use_container_width=True,
        )
else:
    st.info(
        "No hi ha prou detall mensual per executar la comprovació "
        "de conservació d'imports."
    )

st.subheader("8. Descàrregues")
st.download_button(
    "Descarregar històric econòmic mensual",
    economia_mensual.to_csv(index=False).encode("utf-8-sig"),
    "economia_mensual.csv",
    "text/csv",
)
st.download_button(
    "Descarregar regularitzacions",
    regularitzacions.to_csv(index=False).encode("utf-8-sig"),
    "regularitzacions.csv",
    "text/csv",
)

st.download_button(
    "Descarregar economia_df",
    economia.to_csv(index=False).encode("utf-8-sig"),
    "economia_df.csv",
    "text/csv",
)
st.download_button(
    "Descarregar factures normalitzades",
    factures.to_csv(index=False).encode("utf-8-sig"),
    "factures_norm_df.csv",
    "text/csv",
)
