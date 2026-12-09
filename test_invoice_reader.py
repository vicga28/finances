"""
test_invoice_reader.py
Pantalla de control de qualitat de l'històric de consums.
"""
import hashlib
import math

import pandas as pd
import plotly.express as px
import streamlit as st

from auth import load_data
from conciliacio_economica import (
    VERSIO_ESQUEMA_CONCILIACIO,
    diagnosticar_fase24,
)
from invoice_reader import (
    diagnosticar_procedencia_imports_naturgy,
    process_invoice_files,
)
from models_explicatius import exportar_factures_json_estructurat
from normalitzacio import (
    construir_taules_normalitzades, construir_historic_mensual_df,
    construir_estacionalitat_df, construir_solidesa_estacional_df,
    diagnosticar_esdeveniments_factura_df,
)

st.set_page_config(page_title="Auditoria de consums", layout="wide")
st.title("Auditoria i preparació de consums")
st.caption("Control de qualitat, cobertura i comportament estacional de l'històric.")

NOMS_MESOS = ["Gener", "Febrer", "Març", "Abril", "Maig", "Juny",
              "Juliol", "Agost", "Setembre", "Octubre", "Novembre", "Desembre"]


def taula(titol, df):
    with st.expander(titol):
        if df is None or df.empty:
            st.info("Sense registres.")
        else:
            st.dataframe(df, hide_index=True, use_container_width=True)


def descarrega(nom, df):
    if df is not None and not df.empty:
        st.download_button(
            f"Descarregar {nom}",
            df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
            f"{nom}.csv", "text/csv",
        )


def _credencials_sheets():
    """Llegeix secrets només quan es prem el botó de lectura de DATA."""
    credentials = {
        "type": st.secrets["type"],
        "project_id": st.secrets["project_id"],
        "private_key_id": st.secrets["private_key_id"],
        "private_key": st.secrets["private_key"].replace("\\\\n", "\\n"),
        "client_email": st.secrets["client_email"],
        "client_id": st.secrets["client_id"],
        "auth_uri": st.secrets["auth_uri"],
        "token_uri": st.secrets["token_uri"],
        "auth_provider_x509_cert_url": st.secrets[
            "auth_provider_x509_cert_url"
        ],
        "client_x509_cert_url": st.secrets["client_x509_cert_url"],
    }
    return credentials, st.secrets["INPUT_SPREADSHEET_ID"]


def _fingerprint_dataframe(df, columnes):
    columnes_present = [camp for camp in columnes if camp in df.columns]
    digest = hashlib.sha256()
    digest.update(str(df.shape).encode("utf-8"))
    digest.update("|".join(columnes_present).encode("utf-8"))
    if columnes_present:
        selected = df[columnes_present]
        try:
            hashed = pd.util.hash_pandas_object(
                selected, index=True, categorize=True
            )
            digest.update(hashed.to_numpy().tobytes())
        except (TypeError, ValueError):
            digest.update(
                selected.astype("string").to_json(
                    orient="split", date_format="iso"
                ).encode("utf-8")
            )
    return digest.hexdigest()


def _fingerprint_conciliacio(esdeveniments, moviments):
    return _fingerprint_dataframe(
        esdeveniments,
        list(esdeveniments.columns),
    ) + ":" + _fingerprint_dataframe(
        moviments,
        list(moviments.columns),
    )


def amb_etiqueta_servei(df):
    """Etiqueta els serveis antics buits només a la còpia de presentació."""
    resultat = df.copy()
    if "servei" in resultat.columns:
        resultat["servei"] = (
            resultat["servei"].fillna("").astype(str).str.strip()
            .replace("", "Servei no especificat (dades antigues)")
        )
    return resultat


def _resum_disponibilitat_i_no_seleccionats_fase24(esdeveniments, conciliacio):
    """Agrega cobertura i registres no seleccionats sense alterar cap font."""
    selected = conciliacio.get("correspondencies_seleccionades_plausibles", pd.DataFrame())
    selected_docs = set(selected.get("referencia_esdeveniment", pd.Series(dtype=object)))
    selected_movements = set(selected.get("referencia_moviment", pd.Series(dtype=object)))
    groups = {}

    def period(value):
        date = pd.to_datetime(value, errors="coerce")
        if pd.isna(date) or date < pd.Timestamp("2022-01-01"):
            return None
        return "transicio_2022_2023_06" if date < pd.Timestamp("2023-07-01") else "prioritari_des_de_2023_07"

    def amount(value):
        parsed = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        if pd.isna(parsed):
            return None
        parsed = float(parsed)
        return parsed if math.isfinite(parsed) else None

    def service_name(value):
        return "Servei no identificat" if pd.isna(value) or not str(value).strip() else str(value).strip()

    def group_for(service, phase):
        key = (service, phase)
        return groups.setdefault(key, {
            "servei": service, "periode": phase,
            "documents_totals_inclosos_duplicats": 0,
            "documents_duplicats_exclosos": 0,
            "documents_disponibles_no_duplicats": 0,
            "documents_seleccionats_per_data_document": 0,
            "documents_no_seleccionats": 0,
            "imports_documents_no_seleccionats_eur": [],
            "moviments_rellevants": 0,
            "moviments_seleccionats_per_data_registre": 0,
            "moviments_no_seleccionats": 0,
            "imports_moviments_no_seleccionats_eur": [],
        })

    for ref, (_, row) in enumerate(esdeveniments.iterrows(), start=1):
        due = pd.to_datetime(row.get("data_carrec_prevista"), errors="coerce")
        issue = pd.to_datetime(row.get("data_emissio"), errors="coerce")
        phase = period(due if pd.notna(due) else issue)
        service = service_name(row.get("servei"))
        if phase is None:
            continue
        bucket = group_for(service, phase)
        bucket["documents_totals_inclosos_duplicats"] += 1
        duplicate = row.get("duplicat_exclos", False)
        duplicate = bool(duplicate) if pd.notna(duplicate) else False
        if duplicate:
            bucket["documents_duplicats_exclosos"] += 1
            continue
        bucket["documents_disponibles_no_duplicats"] += 1
        if ref in selected_docs:
            bucket["documents_seleccionats_per_data_document"] += 1
        else:
            bucket["documents_no_seleccionats"] += 1
            raw_amount = amount(row.get("import_total"))
            if raw_amount is not None:
                signed = -abs(raw_amount) if str(row.get("classificacio_document", "")).casefold() == "abonament" else raw_amount
                bucket["imports_documents_no_seleccionats_eur"].append(signed)

    nested = conciliacio.get("diagnostic_moviments_corregits", {})
    movement_detail = nested.get("moviments_aptes", pd.DataFrame()).copy()
    unfit = nested.get("registres_no_aptes", pd.DataFrame())
    if not unfit.empty and "tipus_registre" in unfit:
        movement_detail = pd.concat([
            movement_detail, unfit.loc[unfit["tipus_registre"].eq("moviment")]
        ], ignore_index=True, sort=False)
    if not movement_detail.empty:
        for _, row in movement_detail.iterrows():
            phase = period(row.get("data_registre_economic"))
            if phase is None:
                continue
            service = service_name(row.get("servei"))
            bucket = group_for(service, phase)
            bucket["moviments_rellevants"] += 1
            ref = row.get("referencia_moviment")
            if ref in selected_movements:
                bucket["moviments_seleccionats_per_data_registre"] += 1
            else:
                bucket["moviments_no_seleccionats"] += 1
                movement_amount = amount(row.get("import_amb_signe_economic"))
                if movement_amount is not None:
                    bucket["imports_moviments_no_seleccionats_eur"].append(movement_amount)

    output = []
    for bucket in groups.values():
        row = dict(bucket)
        for amount_column in ("imports_documents_no_seleccionats_eur", "imports_moviments_no_seleccionats_eur"):
            values = row.pop(amount_column)
            row[amount_column] = sum(values) if values else None
        row["comparacio_documental_inclosa"] = row["servei"].casefold() != "wifi"
        if not row["comparacio_documental_inclosa"]:
            row["imports_documents_no_seleccionats_eur"] = None
        output.append(row)
    return pd.DataFrame(output).sort_values(["servei", "periode"]).reset_index(drop=True) if output else pd.DataFrame()


st.subheader("1. Extracció")
if st.button("Extreure totes les factures", type="primary"):
    with st.spinner("Processant factures de Google Drive..."):
        factures = process_invoice_files(show_progress=False)
    st.session_state["invoice_test_df"] = factures
    st.session_state.pop("taules_normalitzades", None)
    st.session_state.pop("conciliacio_resultat", None)
    st.session_state.pop("conciliacio_fingerprint_fonts", None)
    st.success(f"Extracció completada: {len(factures)} documents.")

if "invoice_test_df" not in st.session_state:
    st.info("Executa l'extracció per començar.")
    st.stop()

factures_df = st.session_state["invoice_test_df"].copy()
if factures_df.empty:
    st.warning("No s'han trobat factures compatibles.")
    st.stop()

st.subheader("Procedència de l'import total de Naturgy")
if "fitxer_id" in factures_df.columns:
    naturgy_mask = factures_df["companyia"].astype("string").str.contains(
        "naturgy", case=False, na=False
    )
    naturgy_ids = factures_df.loc[naturgy_mask, "fitxer_id"].dropna().astype(str).str.strip()
    naturgy_ids = sorted({value for value in naturgy_ids if value and value.casefold() not in {"none", "nan", "<na>"}})
else:
    naturgy_ids = []
if st.button("Actualitzar procedència només de les factures Naturgy carregades"):
    if not naturgy_ids:
        st.warning("No hi ha fitxer_id Naturgy a la sessió; cal tornar a carregar les factures.")
    else:
        with st.spinner("Actualitzant només els PDFs Naturgy identificats a la sessió..."):
            naturgy_actualitzades = process_invoice_files(
                file_ids=naturgy_ids, show_progress=False
            )
        if naturgy_actualitzades.empty or "fitxer_id" not in naturgy_actualitzades.columns:
            st.warning("No s'ha pogut actualitzar cap PDF Naturgy; les dades de sessió es conserven.")
        else:
            actualitzats_ids = set(naturgy_actualitzades["fitxer_id"].dropna().astype(str))
            existents = st.session_state["invoice_test_df"].copy(deep=True)
            conservats = existents.loc[
                ~existents.get("fitxer_id", pd.Series(index=existents.index, dtype=object)).astype(str).isin(actualitzats_ids)
            ]
            factures_df = pd.concat([conservats, naturgy_actualitzades], ignore_index=True, sort=False)
            st.session_state["invoice_test_df"] = factures_df.copy(deep=True)
            st.session_state.pop("taules_normalitzades", None)
            st.session_state.pop("conciliacio_resultat", None)
            st.session_state.pop("conciliacio_fingerprint_fonts", None)
            st.session_state.pop("conciliacio_esquema_version", None)
            st.success(f"Procedència actualitzada per {len(naturgy_actualitzades)} PDFs Naturgy.")
diagnostic_import_naturgy = diagnosticar_procedencia_imports_naturgy(factures_df)
if not diagnostic_import_naturgy["camp_disponible"]:
    st.warning(
        "Les dades Naturgy de la sessió no contenen origen_import_total. "
        "Cal actualitzar l'extracció per obtenir la procedència documental."
    )
st.write("Documents Naturgy per procedència de l'import:")
st.write(diagnostic_import_naturgy["recompte"])
st.write("Documents amb TOTAL IVA o procedència absent/no identificada:")
st.write(diagnostic_import_naturgy["detall_revisio"])
st.write("Documents AE emesos el 14/12/2024:")
st.write(diagnostic_import_naturgy["ae_14_12_2024"])

estat = factures_df.groupby(["companyia", "estat_extraccio"], dropna=False).size().reset_index(name="factures")
st.caption("Recompte d'extracció agregat per companyia, entre serveis.")
st.dataframe(estat, hide_index=True, use_container_width=True)
descarrega("factures_extretes", factures_df)
st.download_button(
    "Descarregar factures estructurades (JSON)",
    exportar_factures_json_estructurat(factures_df),
    "factures_extretes.json", "application/json",
    help="Conserva lectures i components niats per al diagnòstic local; exclou camps de text íntegre del PDF.",
)

st.subheader("Diagnòstic de la base documental d'esdeveniments")
diagnostic_esdeveniments = diagnosticar_esdeveniments_factura_df(factures_df)
resum_esdeveniments = diagnostic_esdeveniments["resum"].iloc[0]
st.write(
    "Documents originals:", int(resum_esdeveniments["documents_originals"]),
    "| Esdeveniments:", int(resum_esdeveniments["esdeveniments_generats"]),
    "| Diferència de recompte:", int(resum_esdeveniments["diferencia_recompte"]),
    "| Casos no reconciliables individualment:",
    int(resum_esdeveniments["documents_no_reconciliables_individualment"]),
)
st.write(
    "Imports facturats (EUR): originals =",
    resum_esdeveniments["import_original_total"],
    "| esdeveniments =", resum_esdeveniments["import_esdeveniments_total"],
    "| duplicats exclosos =", resum_esdeveniments["import_duplicats_exclosos"],
    "| no exclosos =", resum_esdeveniments["import_no_exclosos"],
    "| diferència =", resum_esdeveniments["diferencia_import_total"],
)
if bool(resum_esdeveniments["totals_parcials"]):
    st.warning(
        "Els totals són parcials perquè hi ha imports absents o invàlids. "
        "Són imports facturats, no pagaments confirmats."
    )
else:
    st.caption(
        "Els imports són facturats; no representen pagaments confirmats. "
        "Les dates de disponibilitat i pagament real no s'infereixen."
    )
st.write(
    "Imports originals vàlids/absents/invàlids:",
    int(resum_esdeveniments["import_original_valids"]), "/",
    int(resum_esdeveniments["import_original_absents"]), "/",
    int(resum_esdeveniments["import_originals_invalids"]),
    "| imports d'esdeveniments vàlids/absents/invàlids:",
    int(resum_esdeveniments["import_esdeveniments_valids"]), "/",
    int(resum_esdeveniments["import_esdeveniments_absents"]), "/",
    int(resum_esdeveniments["import_esdeveniments_invalids"]),
)

taula(
    "Resum per companyia i servei",
    diagnostic_esdeveniments["resum_companyia_servei"],
)
taula(
    "Classificacions documentals i casos revisables",
    diagnostic_esdeveniments["resum_classificacio"],
)
taula("Cobertura de camps i procedència de dates", diagnostic_esdeveniments["cobertura"])
taula("Incidències estructurals", diagnostic_esdeveniments["incidencies_estructurals"])
taula("Mancances de camps obligatoris (inclou duplicats)", diagnostic_esdeveniments["mancances_obligatories"])
taula("Absències de camps opcionals", diagnostic_esdeveniments["absencies_opcionals"])
taula("Documents marcats per revisar i motius", diagnostic_esdeveniments["documents_revisar"])
taula("Revisió de classificació documental", diagnostic_esdeveniments["revisions_classificacio"])
taula(
    "Reconciliació individual d'import (inclou casos no reconciliables)",
    diagnostic_esdeveniments["reconciliacio_individual"],
)

st.write("Detall filtrable dels esdeveniments")
detall_esdeveniments = diagnostic_esdeveniments["esdeveniments"].copy()
filtres_detall = st.columns(3)
for columna_filtre, camp, etiqueta in [
    (filtres_detall[0], "companyia", "Companyia"),
    (filtres_detall[1], "servei", "Servei"),
    (filtres_detall[2], "classificacio_document", "Classificació"),
]:
    valors = detall_esdeveniments[camp].astype("string").fillna("(sense dada)")
    opcions = sorted(valors.unique().tolist())
    seleccionats = columna_filtre.multiselect(
        etiqueta, opcions, default=opcions, key=f"diagnostic_factures_{camp}"
    )
    detall_esdeveniments = detall_esdeveniments.loc[
        valors.isin(seleccionats)
    ].copy()

estat_revisio_detall = (
    detall_esdeveniments["estat_validacio"].eq("revisar")
    | detall_esdeveniments["estat_classificacio_documental"].eq("revisar")
)
filtres_detall = st.columns(2)
seleccio_revisio = filtres_detall[0].selectbox(
    "Revisió", ["Tots", "Requereix revisió", "Sense revisió"],
    key="diagnostic_factures_revisio",
)
if seleccio_revisio == "Requereix revisió":
    detall_esdeveniments = detall_esdeveniments.loc[estat_revisio_detall].copy()
elif seleccio_revisio == "Sense revisió":
    detall_esdeveniments = detall_esdeveniments.loc[~estat_revisio_detall].copy()
seleccio_duplicats = filtres_detall[1].selectbox(
    "Duplicats", ["Tots", "Només exclosos", "No exclosos"],
    key="diagnostic_factures_duplicats",
)
if seleccio_duplicats == "Només exclosos":
    detall_esdeveniments = detall_esdeveniments.loc[
        detall_esdeveniments["duplicat_exclos"].fillna(False)
    ].copy()
elif seleccio_duplicats == "No exclosos":
    detall_esdeveniments = detall_esdeveniments.loc[
        ~detall_esdeveniments["duplicat_exclos"].fillna(False)
    ].copy()

detall_esdeveniments["data_emissio"] = pd.to_datetime(
    detall_esdeveniments["data_emissio"], errors="coerce"
)
detall_esdeveniments["data_carrec_prevista"] = pd.to_datetime(
    detall_esdeveniments["data_carrec_prevista"], errors="coerce"
)
detall_esdeveniments = detall_esdeveniments.sort_values(
    ["data_emissio", "data_carrec_prevista"], na_position="last"
)
columnes_detall = [
    "factura_id", "fitxer_id", "hash_pdf", "numero_factura", "companyia",
    "servei", "classificacio_document", "causa_ajust_documental",
    "import_total", "data_inici", "data_fi", "data_emissio",
    "data_carrec_prevista", "origen_data_carrec_prevista",
    "data_disponibilitat", "data_pagament_real", "estat_validacio",
    "estat_classificacio_documental", "duplicat_exclos", "possible_duplicat",
    "estat_extraccio",
]
columnes_detall = [
    camp for camp in columnes_detall if camp in detall_esdeveniments.columns
]
st.write(detall_esdeveniments[columnes_detall])

st.divider()
st.subheader("3. Diagnòstic de conciliació econòmica (candidats, no pagaments confirmats)")
st.caption(
    "La lectura de DATA i el càlcul de candidats són accions separades. "
    "Els filtres reutilitzen les dades locals i no tornen a llegir serveis externs. "
    "Una correspondència candidata no acredita per si sola un pagament bancari."
)
st.info(
    "Per veure les taules de cobertura, correccions i registres no seleccionats, "
    "carrega DATA i prem «Calcular candidats i diagnòstics localment». Si es "
    "canvien les factures o els moviments, el resultat anterior s'invalida i cal recalcular-lo."
)

if st.button("Llegir moviments de DATA per a la conciliació"):
    try:
        credencials, spreadsheet_id = _credencials_sheets()
        moviments_llegits = load_data(
            credencials, spreadsheet_id, sheet_name="DATA"
        )
    except Exception:
        st.error("No s'ha pogut llegir DATA. No s'ha escrit cap dada externa.")
    else:
        st.session_state["conciliacio_moviments_originals"] = (
            moviments_llegits.copy(deep=True)
        )
        st.session_state.pop("conciliacio_resultat", None)
        st.session_state.pop("conciliacio_fingerprint_fonts", None)
        st.session_state.pop("conciliacio_esquema_version", None)
        st.success(f"Lectura completada: {len(moviments_llegits)} moviments.")

esdeveniments_conciliacio = diagnostic_esdeveniments["esdeveniments"].copy(deep=True)
moviments_conciliacio = st.session_state.get("conciliacio_moviments_originals")
if not isinstance(moviments_conciliacio, pd.DataFrame):
    st.info("Prem el botó anterior per carregar explícitament els moviments de DATA.")
else:
    st.write("Moviments llegits (recompte total; el detall personal no es mostra):", len(moviments_conciliacio))
    if st.button("Calcular candidats i diagnòstics localment"):
        with st.spinner("Calculant candidats sense assignar pagaments..."):
            conciliacio = diagnosticar_fase24(
                esdeveniments_conciliacio, moviments_conciliacio
            )
        st.session_state["conciliacio_resultat"] = conciliacio
        st.session_state["conciliacio_esquema_version"] = VERSIO_ESQUEMA_CONCILIACIO
        st.session_state["conciliacio_fingerprint_fonts"] = _fingerprint_conciliacio(
            esdeveniments_conciliacio, moviments_conciliacio
        )

    conciliacio = st.session_state.get("conciliacio_resultat")
    fingerprint_actual = _fingerprint_conciliacio(
        esdeveniments_conciliacio, moviments_conciliacio
    )
    if isinstance(conciliacio, dict) and (
        st.session_state.get("conciliacio_esquema_version")
        != VERSIO_ESQUEMA_CONCILIACIO
        or st.session_state.get("conciliacio_fingerprint_fonts")
        != fingerprint_actual
    ):
        st.session_state.pop("conciliacio_resultat", None)
        st.session_state.pop("conciliacio_fingerprint_fonts", None)
        conciliacio = None
        st.info(
            "El resultat guardat correspon a un esquema o unes dades anteriors. "
            "Torna a calcular els candidats amb les fonts actuals."
        )

    if not isinstance(conciliacio, dict):
        st.info("Carrega DATA i prem el botó de càlcul per veure els diagnòstics.")
    else:
        resum_conciliacio = conciliacio["resum_reconciliacio"].iloc[0]
        st.subheader("A. Documents i moviments disponibles, aptes i exclosos")
        st.write({
            "Documents originals / aptes / no aptes / duplicats exclosos": (
                int(resum_conciliacio["documents_originals"]),
                int(resum_conciliacio["documents_aptes"]),
                int(resum_conciliacio["documents_no_aptes"]),
                int(resum_conciliacio["documents_exclosos_duplicats"]),
            ),
            "Moviments originals / rellevants per servei / aptes / no aptes": (
                int(resum_conciliacio["moviments_originals"]),
                int(resum_conciliacio["moviments_rellevants_serveis"]),
                int(resum_conciliacio["moviments_aptes"]),
                int(resum_conciliacio["moviments_no_aptes"]),
            ),
            "Parelles candidates / unívoques per ambdós costats": (
                int(resum_conciliacio["parelles_candidates"]),
                int(resum_conciliacio["parelles_univoces_dos_costats"]),
            ),
        })

        st.subheader("B. Cobertura de candidats per servei")
        st.write(conciliacio["cobertura_servei"])

        if conciliacio.get("diagnostic_fase24"):
            st.subheader("B1. Cobertura seleccionada per servei i període")
            st.write(conciliacio["cobertura_servei_periode"])
            st.subheader("Disponibilitat i registres no seleccionats (transició i període prioritari)")
            st.write(_resum_disponibilitat_i_no_seleccionats_fase24(
                esdeveniments_conciliacio, conciliacio
            ))
            st.caption(
                "Període prioritari des de juliol de 2023; període de transició "
                "de gener de 2022 a juny de 2023 consultable separadament. "
                "Abans de 2022 queda fora de l'abast actual, sense eliminar dades."
            )
            st.caption(
                "Documents agrupats per càrrec previst (emissió si manca) i moviments per data registrada. "
                "WiFi es conserva al resum, sense comparació documental; imports absents no es tracten com a zero."
            )
            st.subheader("B2. Correccions manuals explícites")
            st.write(conciliacio["correccions_manuales"])
            st.subheader("B3. Moviment Fixe / Serveis de 2,29 EUR sense concepte")
            st.write(conciliacio["diagnostic_moviment_2_29"])

        st.subheader("C. Desfasaments temporals segons cardinalitat")
        st.write(conciliacio["estadistiques_desfasaments"])

        st.subheader("D. Possibles registres el dia 1 del mes següent")
        st.write(conciliacio["possibles_desplacaments_dia_1"])

        st.subheader("E. Correspondències candidates individuals")
        candidats_detall = conciliacio.get(
            "candidats_amb_filtre_temporal", conciliacio["candidats_individuals"]
        ).copy()
        if not candidats_detall.empty:
            filtres_candidats = st.columns(3)
            serveis_candidats = sorted(candidats_detall["servei"].dropna().unique().tolist())
            serveis_triats = filtres_candidats[0].multiselect(
                "Servei", serveis_candidats, default=serveis_candidats,
                key="conciliacio_filtres_servei",
            )
            cardinality_column = "estat_seleccio" if "estat_seleccio" in candidats_detall else "cardinalitat"
            cardinalitats = sorted(candidats_detall[cardinality_column].dropna().unique().tolist())
            cardinalitats_triades = filtres_candidats[1].multiselect(
                "Selecció temporal" if "estat_seleccio" in candidats_detall else "Cardinalitat",
                cardinalitats, default=cardinalitats,
                key="conciliacio_filtres_cardinalitat",
            )
            candidats_detall = candidats_detall.loc[
                candidats_detall["servei"].isin(serveis_triats)
                & candidats_detall[cardinality_column].isin(cardinalitats_triades)
            ].copy()
            dates_moviment = pd.to_datetime(
                candidats_detall["data_registre_economic"], errors="coerce"
            ).dropna()
            if not dates_moviment.empty:
                rang = filtres_candidats[2].date_input(
                    "Interval de data registrada",
                    value=(dates_moviment.min().date(), dates_moviment.max().date()),
                    key="conciliacio_filtres_data_registre",
                )
                if isinstance(rang, (tuple, list)) and len(rang) == 2:
                    inici, final = pd.Timestamp(rang[0]), pd.Timestamp(rang[1])
                    dates_parelles = pd.to_datetime(
                        candidats_detall["data_registre_economic"], errors="coerce"
                    )
                    candidats_detall = candidats_detall.loc[
                        dates_parelles.isna()
                        | dates_parelles.between(inici, final, inclusive="both")
                    ].copy()
            else:
                filtres_candidats[2].write("Sense dates de registre vàlides")
            candidats_detall = candidats_detall.sort_values(
                ["data_registre_economic", "data_carrec_prevista"],
                na_position="last",
            )
        st.write(candidats_detall)

        if conciliacio.get("diagnostic_fase24"):
            st.subheader("E1. Parelles seleccionades plausibles (no pagaments confirmats)")
            st.write(conciliacio["correspondencies_seleccionades_plausibles"])
            pendents = conciliacio["casos_pendents_prioritat_transicio"]
            st.write("Pendents — període prioritari")
            st.write(pendents.loc[pendents["periode_fase24"].eq("prioritari_des_de_2023_07")])
            st.write("Pendents — període de transició")
            st.write(pendents.loc[pendents["periode_fase24"].eq("transicio_2022_2023_06")])
            st.write("Pendents — fora d'abast o sense data")
            st.write(pendents.loc[~pendents["periode_fase24"].isin([
                "prioritari_des_de_2023_07", "transicio_2022_2023_06"
            ])])

        st.subheader("F. Ingressos de Gas, abonaments, regularitzacions i signes negatius")
        st.write(conciliacio["diagnostic_ingressos_gas_i_signes"])

        st.subheader("G. Registres sense candidat, no aptes o exclosos")
        st.write("Documents aptes sense candidat")
        st.write(conciliacio["documents_sense_candidat"])
        st.write("Moviments rellevants aptes sense candidat")
        st.write(conciliacio["moviments_sense_candidat"])
        st.write("Documents exclosos per duplicació (amb traçabilitat)")
        st.write(conciliacio["registres_exclosos_duplicats"])
        st.write("Registres rellevants no aptes per generar candidats")
        st.write(conciliacio["registres_no_aptes"])

        st.subheader("H. Hipòtesis complexes i límits de cerca")
        st.write(conciliacio["hipotesis_complexes"])
        st.write(conciliacio["limitacions_cerca"])
        st.caption(
            "Les hipòtesis agrupades, fraccionades o compensades són alternatives "
            "revisables. No reutilitzen files dins d'una mateixa hipòtesi ni creen assignacions."
        )

        st.subheader("I. Resum monetari sense doble recompte de candidats")
        camps_resum_monetari = [
            "import_signat_documents_aptes", "import_signat_moviments_aptes",
            "import_signat_documents_univocs", "import_signat_moviments_univocs",
            "diferencia_import_univocs", "confirmacions_pagament",
        ]
        st.write(resum_conciliacio[camps_resum_monetari].to_dict())
        st.caption(
            "Els imports resumeixen registres un cop per fila; no se sumen les arestes "
            "candidates repetides ni es confirmen càrrecs bancaris."
        )

st.divider()
st.subheader("2. Normalització")
if st.button("Construir / actualitzar històric normalitzat"):
    with st.spinner("Normalitzant factures i construint l'històric..."):
        st.session_state["taules_normalitzades"] = construir_taules_normalitzades(factures_df)
    st.success("Històric normalitzat.")

if "taules_normalitzades" not in st.session_state:
    st.info("Executa la normalització per continuar.")
    st.stop()

taules = st.session_state["taules_normalitzades"]
historic = taules.get("historic_consum_df", pd.DataFrame())
if historic.empty:
    st.warning("No s'ha pogut construir l'històric de consums.")
    st.stop()

aptes = historic[historic["apte_historic_consum"].fillna(False)].copy()
resum = []
for companyia, grup in historic.groupby("companyia_normalitzada"):
    bons = grup[grup["apte_historic_consum"].fillna(False)]
    dates = pd.to_datetime(grup["data_emissio"], errors="coerce") if "data_emissio" in grup else pd.Series(pd.NaT, index=grup.index)
    resum.append({
        "companyia": companyia, "factures_historic": len(grup),
        "factures_aptes": len(bons), "factures_excloses": len(grup) - len(bons),
        "sense_data_emissio": int(dates.isna().sum()),
    })
st.caption("Recompte de factures agregat per companyia, entre serveis; el detall següent identifica cada servei.")
st.dataframe(pd.DataFrame(resum), hide_index=True, use_container_width=True)
taula("Detall de factures i motius d'exclusió", amb_etiqueta_servei(historic))
descarrega("historic_consum_periode", historic)

st.divider()
st.subheader("3. Històric mensual i cobertura")
mensual = construir_historic_mensual_df(historic)
if mensual.empty:
    st.warning("No hi ha prou dades per construir l'històric mensual.")
    st.stop()

original = aptes.groupby("companyia_normalitzada", as_index=False).agg(
    m3_facturats=("consum_m3_normalitzat", "sum"),
    kwh_facturats=("consum_kwh_normalitzat", "sum"),
)
distribuit = mensual.groupby("companyia_normalitzada", as_index=False).agg(
    m3_mensuals=("consum_m3_historic_mes", "sum"),
    kwh_mensuals=("consum_kwh_historic_mes", "sum"),
)
reconciliacio = original.merge(distribuit, on="companyia_normalitzada", how="outer").fillna(0)
reconciliacio["diferencia_m3"] = reconciliacio["m3_mensuals"] - reconciliacio["m3_facturats"]
reconciliacio["diferencia_kwh"] = reconciliacio["kwh_mensuals"] - reconciliacio["kwh_facturats"]
st.markdown("**Total de companyia agregat entre serveis — reconciliació de consums**")
st.dataframe(reconciliacio.round(5), hide_index=True, use_container_width=True)

cobertura_cols = [c for c in [
    "companyia_normalitzada", "servei", "mes", "dies_mes",
    "dies_coberts_m3", "dies_solapats_m3", "dies_descoberts_m3",
    "cobertura_m3_pct", "estat_cobertura_m3",
    "dies_coberts_kwh", "dies_solapats_kwh", "dies_descoberts_kwh",
    "cobertura_kwh_pct", "estat_cobertura_kwh",
] if c in mensual.columns]
taula("Cobertura mensual detallada", amb_etiqueta_servei(mensual[cobertura_cols]))
solapaments = mensual[
    mensual.get("estat_cobertura_m3", pd.Series(index=mensual.index, dtype=object)).eq("solapament")
    | mensual.get("estat_cobertura_kwh", pd.Series(index=mensual.index, dtype=object)).eq("solapament")
]
if solapaments.empty:
    st.success("No s'han detectat solapaments mensuals.")
else:
    st.warning(f"S'han detectat {len(solapaments)} mesos amb solapaments.")
    st.dataframe(amb_etiqueta_servei(solapaments[cobertura_cols]), hide_index=True, use_container_width=True)

st.divider()
st.subheader("4. Estacionalitat")
mensual_est, resum_est = construir_estacionalitat_df(historic)
if mensual_est.empty or resum_est.empty:
    st.info("Encara no hi ha prou dades per analitzar l'estacionalitat.")
    st.stop()

mensual_est = mensual_est.copy()
if "servei" not in mensual_est.columns:
    mensual_est["servei"] = ""
mensual_est["servei"] = mensual_est["servei"].fillna("").astype(str).str.strip()
for (companyia, servei, unitat), dades in mensual_est.groupby(
    ["companyia_normalitzada", "servei", "unitat"], dropna=False
):
    etiqueta = "m³/dia" if unitat == "m3" else "kWh/dia"
    servei_label = str(servei).strip() or "Servei no especificat (dades antigues)"
    titol_serie = f"{companyia} · {servei_label} · {unitat}"
    fig = px.line(dades, x="mes_num", y="consum_dia", color="any", markers=True,
                  title=f"{titol_serie}: consum diari per any",
                  labels={"mes_num": "Mes", "consum_dia": etiqueta, "any": "Any"})
    fig.update_xaxes(tickmode="array", tickvals=list(range(1, 13)), ticktext=NOMS_MESOS)
    st.plotly_chart(fig, use_container_width=True)
    indexades = dades[dades["index_estacional_any"].notna()]
    if not indexades.empty:
        fig_idx = px.line(indexades, x="mes_num", y="index_estacional_any", color="any", markers=True,
                          title=f"{titol_serie}: índex estacional",
                          labels={"mes_num": "Mes", "index_estacional_any": "Índex (1 = mitjana anual)", "any": "Any"})
        fig_idx.add_hline(y=1, line_dash="dash")
        fig_idx.update_xaxes(tickmode="array", tickvals=list(range(1, 13)), ticktext=NOMS_MESOS)
        st.plotly_chart(fig_idx, use_container_width=True)

solidesa = construir_solidesa_estacional_df(mensual_est)
taula("Resum estacional per mes", amb_etiqueta_servei(resum_est))
taula("Qualitat i estabilitat del patró estacional", amb_etiqueta_servei(solidesa))
descarrega("historic_mensual", mensual)
descarrega("resum_estacional", amb_etiqueta_servei(resum_est))
st.caption("Els índexs estacionals són exploratoris: els mesos derivats d'una mateixa factura no són observacions independents. La validació predictiva es fa a la pantalla de predicció.")
