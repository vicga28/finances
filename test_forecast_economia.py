"""
test_forecast_economia.py
Auditoria de la informació econòmica disponible abans de construir el model d'import.
"""
import pandas as pd
import streamlit as st

from invoice_reader import process_invoice_files
from normalitzacio import construir_taules_normalitzades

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

st.subheader("6. Descàrregues")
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
