"""Eina Streamlit independent per diagnosticar lots locals de factures.

No executa cap font en obrir-se: cada font es llegeix només després d'una
acció explícita. El text PDF roman en memòria i no entra a les exportacions.
"""
from __future__ import annotations

from pathlib import Path
from io import BytesIO

import pandas as pd
import streamlit as st

from diagnostic_components_batch import (
    PARSER_FAMILY_OPTIONS,
    TABLE_TITLES,
    anonimitzar_text_pdf,
    construir_cmp_individual_des_del_lot,
    exportar_informe_zip,
    issue_date_session_key,
    previsualitzar_pdf,
    preparar_documents_per_lot,
    processar_lot_documents,
    seleccionar_mostres_representatives_mas08,
    sha256_document,
)
from components_economics import (
    aplicar_data_emissio_confirmada,
    carregar_acreditacions_data_emissio,
    construir_payload_text_revisat_cmp04,
    seleccionar_text_economic,
    serialitzar_acreditacions_data_emissio,
)


st.set_page_config(page_title="Diagnòstic massiu de factures", layout="wide")
st.title("Diagnòstic econòmic massiu de factures")
st.caption(
    "Processa PDFs seleccionats expressament. No escriu a cap registre. "
    "Els imports són documentals, no pagaments bancaris confirmats."
)
st.warning(
    "La reserva maig–octubre de 2026 només es classifica i s'exclou d'ajustos. "
    "No s'exporten text PDF ni tokens CMP-03, perquè poden contenir identificadors personals."
)

source = st.radio(
    "Font de documents",
    ["Selecció manual de PDFs", "Carpeta local", "Google Drive (lectura explícita)"],
    horizontal=True,
)
documents = []
loaded_pdf_bytes = {}
manual_issue_dates = {}
selected_company_by_hash = {}

if source == "Selecció manual de PDFs":
    uploads = st.file_uploader("Selecciona PDFs de companyies energètiques", type=["pdf"], accept_multiple_files=True)
    documents = [{"pdf_bytes": upload.getvalue(), "source_kind": "seleccio_manual"} for upload in (uploads or [])]

elif source == "Carpeta local":
    folder = st.text_input("Carpeta local d'arxiu PDF")
    if st.button("Llegir PDFs de la carpeta", disabled=not folder.strip()):
        try:
            path = Path(folder).expanduser()
            if not path.is_dir():
                raise NotADirectoryError
            files = sorted((candidate for candidate in path.rglob("*") if candidate.is_file() and candidate.suffix.casefold() == ".pdf"), key=lambda p: str(p).casefold())
            payload = []
            progress = st.progress(0.0, text="Carregant PDFs locals")
            for index, file_path in enumerate(files, start=1):
                try:
                    payload.append({"pdf_bytes": file_path.read_bytes(), "source_kind": "arxiu_local"})
                except Exception as exc:
                    payload.append({"pdf_bytes": None, "source_kind": "arxiu_local", "error_type": type(exc).__name__})
                progress.progress(index / max(len(files), 1), text=f"Carregats {index}/{len(files)}")
            st.session_state["mass_local_documents"] = payload
        except Exception as exc:
            st.error(f"No s'ha pogut llegir la carpeta ({type(exc).__name__}).")
    documents = st.session_state.get("mass_local_documents", [])

else:
    st.caption("Aquesta acció reutilitza les funcions Drive de només lectura; no s'executa fins que es prem el botó.")
    root_folder_id = st.text_input("ID de la carpeta arrel de factures")
    confirmed_drive = st.checkbox("Confirmo que vull llegir els PDFs d'aquesta carpeta de Drive")
    if st.button("Llegir PDFs de Drive", disabled=not (root_folder_id.strip() and confirmed_drive)):
        try:
            from invoice_reader import download_pdf_bytes, get_drive_service, list_invoice_pdfs
            drive = get_drive_service()
            inventory = list_invoice_pdfs(drive, root_folder_id.strip())
            inventory = [item for item in inventory if item.get("companyia") in {"Endesa", "Naturgy"}]
            payload = []
            progress = st.progress(0.0, text="Descarregant PDFs de Drive")
            for index, item in enumerate(inventory, start=1):
                try:
                    content = download_pdf_bytes(drive, item["fitxer_id"])
                    payload.append({"pdf_bytes": content, "companyia": item.get("companyia"),
                                    "origen_companyia": "metadades_drive",
                                    "source_kind": "drive_readonly", "source_file_id": item.get("fitxer_id")})
                except Exception as exc:
                    payload.append({"pdf_bytes": None, "companyia": item.get("companyia"),
                                    "origen_companyia": "metadades_drive",
                                    "source_kind": "drive_readonly", "error_type": type(exc).__name__})
                progress.progress(index / max(len(inventory), 1), text=f"Descarregats {index}/{len(inventory)}")
            st.session_state["mass_drive_documents"] = payload
        except Exception as exc:
            st.error(f"No s'ha pogut llistar la carpeta de Drive ({type(exc).__name__}).")
    documents = st.session_state.get("mass_drive_documents", [])


if documents:
    st.write({"fitxers_carregats": len(documents)})
    accreditation_upload = st.file_uploader(
        "Acreditacions manuals de data d'emissió (JSON exportat des de CMP-04 o diagnòstic massiu)",
        type=["json"], key="mass_issue_accreditations_upload",
    )
    manual_issue_accreditations = carregar_acreditacions_data_emissio(
        accreditation_upload.getvalue() if accreditation_upload is not None else None
    )
    if accreditation_upload is not None and not manual_issue_accreditations:
        st.warning("No s'han pogut validar acreditacions manuals al fitxer JSON.")
    historic_upload = st.file_uploader(
        "Històric estructurat opcional (CSV amb hash_pdf, import_total i camps normalitzats/signats si disponibles)",
        type=["csv"], key="mass_historic_csv",
    )
    historic = None
    if historic_upload is not None:
        try:
            raw = pd.read_csv(BytesIO(historic_upload.getvalue()), usecols=lambda col: col in {
                "hash_pdf", "fingerprint_sha256", "import_total", "import_total_normalitzat",
                "import_economic_signat_conciliat",
            })
            if not ({"hash_pdf", "fingerprint_sha256"} & set(raw.columns) and
                    ({"import_total", "import_total_normalitzat", "import_economic_signat_conciliat"} & set(raw.columns))):
                raise ValueError("cal hash_pdf/fingerprint_sha256 i almenys un camp d'import reconegut")
            historic = raw
            st.caption("Els imports històrics, normalitzats i conciliats es presenten en camps separats i només amb hash unívoc.")
        except Exception as exc:
            st.error(f"CSV històric no comparable ({type(exc).__name__}); es continua sense aquesta comparació.")

    unique_inputs = {}
    for item in documents:
        content = item.get("pdf_bytes") if isinstance(item, dict) else None
        if not isinstance(content, (bytes, bytearray)):
            continue
        try:
            preview = previsualitzar_pdf(
                bytes(content), companyia=item.get("companyia"), origen_companyia=item.get("origen_companyia"),
            )
            unique_inputs.setdefault(preview["fingerprint_sha256"], (item, preview))
            loaded_pdf_bytes.setdefault(preview["fingerprint_sha256"], bytes(content))
        except Exception:
            continue

    confirmed_issue_dates = {}
    for fingerprint, (item, first_preview) in unique_inputs.items():
        family_choice = st.selectbox(
            f"Família de parser per document — {first_preview['document_id']}", PARSER_FAMILY_OPTIONS,
            index=0, key=f"mass_family_v2_{fingerprint}",
        )
        family_override = family_choice if family_choice in {"Endesa", "Naturgy"} else None
        effective_company = family_override or item.get("companyia")
        effective_origin = "seleccio_manual" if family_override else item.get("origen_companyia")
        preview = previsualitzar_pdf(
            bytes(item["pdf_bytes"]), companyia=effective_company, origen_companyia=effective_origin,
        )
        selected_company_by_hash[fingerprint] = family_override
        left, right = st.columns([3, 2])
        with left:
            st.write({
                "document_id": preview["document_id"],
                "companyia": preview["companyia"],
                "servei": preview["servei"],
                "comercialitzadora_emissora": preview["comercialitzadora_emissora"],
                "origen_familia_parser": preview["origen_familia_parser"],
                "evidencia_familia_parser": preview["evidencia_familia_parser"],
                "categoria_companyia_entrada": preview["categoria_companyia_entrada"],
                "família_del_parser": preview["companyia"],
                "total_documental_eur": preview["total_documental_eur"],
                "hash_pdf": preview["fingerprint_sha256"],
            })
        with right:
            issue = pd.to_datetime(preview.get("data_emissio"), errors="coerce")
            widget_key = issue_date_session_key(fingerprint)
            imported_issue = manual_issue_accreditations.get(fingerprint)
            imported_marker = f"mass_issue_imported_{fingerprint}"
            if imported_issue and st.session_state.get(imported_marker) != imported_issue:
                st.session_state[widget_key] = imported_issue
                st.session_state[imported_marker] = imported_issue
            value = st.text_input(
                "Data d'emissió confirmada (ISO; buida si no acreditada)",
                value=imported_issue or (issue.date().isoformat() if pd.notna(issue) else ""),
                key=widget_key,
            )
            manual_issue_dates[fingerprint] = value
            applied, valid = aplicar_data_emissio_confirmada(preview, value)
            if valid and applied.get("origen_data_emissio") == "confirmada_manual" and pd.notna(applied.get("data_emissio")):
                confirmed_issue_dates[fingerprint] = applied["data_emissio"].date().isoformat()

    if confirmed_issue_dates:
        st.download_button(
            "Exportar acreditacions manuals de data (JSON)",
            data=serialitzar_acreditacions_data_emissio(confirmed_issue_dates),
            file_name="acreditacions_data_emissio_mass.json", mime="application/json",
        )

    if st.button("Processar lot localment", type="primary"):
        progress = st.progress(0.0, text="Processant documents")
        total = len(documents)
        def update_progress(index, count):
            progress.progress(index / max(count, 1), text=f"Processats {index}/{count}")
        batch_documents = preparar_documents_per_lot(documents, selected_company_by_hash)
        report = processar_lot_documents(
            batch_documents, manual_issue_dates=manual_issue_dates,
            historic_imports=historic, progress_callback=update_progress,
        )
        st.session_state["mass_diagnostic_report"] = report

report = st.session_state.get("mass_diagnostic_report")
if report:
    has_development = "tables_desenvolupament" in report
    development_view = has_development and st.radio(
        "Abast de l'informe",
        ("Mostra de desenvolupament", "Inventari del lot complet"),
        horizontal=True,
    ) == "Mostra de desenvolupament"
    tables = report["tables_desenvolupament"] if development_view else report["tables"]
    st.markdown("### Resum")
    st.markdown(report["summary_desenvolupament"] if development_view else report["summary_markdown"])
    for table_id in ("MAS-01", "MAS-02", "MAS-03", "MAS-04", "MAS-05", "MAS-06", "MAS-07", "MAS-08", "MAS-09", "MAS-10", "MAS-11", "SIG-01", "SIG-02", "SIG-03", "SIG-04"):
        st.markdown(f"### {table_id} — {TABLE_TITLES[table_id]}")
        if table_id != "MAS-08":
            table = tables[table_id]
            st.write(table)
            if table_id == "MAS-07" and not table.empty and "traça_segura" in table.columns:
                errors = table.loc[table.get("tipus_registre", pd.Series(index=table.index, dtype="object")).eq("detall")
                                   & table.get("traça_segura", pd.Series(index=table.index, dtype="object")).notna()]
                if not errors.empty:
                    with st.expander("Traça tècnica segura dels errors (només mòdul, funció i línia)"):
                        st.write(errors[[
                            col for col in ("document_id", "fase_processament", "tipus_error", "modul_error",
                                            "funcio_error", "linia_error", "codi_causa", "traça_segura",
                                            "companyia_grup_detectada", "servei_detectat",
                                            "comercialitzadora_detectada", "origen_familia_parser",
                                            "evidencia_familia_parser", "categoria_companyia_entrada")
                            if col in errors.columns
                        ]])
            continue
        issues = tables["MAS-08"]
        if issues.empty:
            st.write(issues)
            continue
        cause_options = sorted(issues["causa"].dropna().astype(str).unique())
        impact_options = sorted(issues["impacte"].dropna().astype(str).unique())
        selected_causes = st.multiselect("Causes d'incidència", cause_options, default=cause_options, key="mass_mas08_causes")
        selected_impacts = st.multiselect("Impactes", impact_options, default=impact_options, key="mass_mas08_impacts")
        filtered_issues = issues.loc[issues["causa"].isin(selected_causes) & issues["impacte"].isin(selected_impacts)]
        st.write(filtered_issues)
        sample_plan = seleccionar_mostres_representatives_mas08(filtered_issues)
        if not sample_plan.empty:
            st.caption("Conjunt representatiu reduït per cobrir les causes de components i fórmules del lot; no calibra regles amb residuals.")
            st.write(sample_plan)
        candidate_ids = sorted(filtered_issues["document_id"].dropna().astype(str).unique())
        selected_documents = st.multiselect(
            "Documents del lot per obrir el diagnòstic individual CMP",
            candidate_ids, key="mass_mas08_selected_documents",
        )
        for document_id in selected_documents:
            match = filtered_issues.loc[filtered_issues["document_id"].eq(document_id)].iloc[0]
            fingerprint = str(match["hash_pdf"])
            pdf_bytes = loaded_pdf_bytes.get(fingerprint)
            if pdf_bytes is None:
                st.info(f"{document_id}: aquest PDF no és al lot carregat actualment; selecciona la mateixa font/lot per consultar CMP.")
                continue
            try:
                individual = construir_cmp_individual_des_del_lot(
                    pdf_bytes,
                    companyia=(selected_company_by_hash.get(fingerprint)
                               or unique_inputs[fingerprint][0].get("companyia")),
                    origen_companyia=("seleccio_manual" if selected_company_by_hash.get(fingerprint)
                                      else unique_inputs[fingerprint][0].get("origen_companyia")),
                    data_emissio_manual=manual_issue_dates.get(fingerprint),
                )
            except Exception as exc:
                st.error(f"{document_id}: diagnòstic CMP no disponible ({type(exc).__name__}).")
                continue
            metadata = individual["metadades"]
            st.markdown(f"#### CMP individual — {document_id}")
            st.write({
                "document_id": document_id, "companyia": metadata.get("companyia_grup"),
                "servei": metadata.get("servei"), "plantilla_id": metadata.get("plantilla_id"),
                "data_emissio": metadata.get("data_emissio"),
                "origen_data_emissio": metadata.get("origen_data_emissio"),
                "total_documental_eur": individual["reconstruccio"].iloc[0].get("total_documental_eur") if not individual["reconstruccio"].empty else None,
                "hash_pdf": fingerprint,
            })
            st.markdown("**CMP-01 — Reconstrucció documental**")
            st.write(individual["reconstruccio"])
            st.markdown("**CMP-02 — Components estructurats**")
            st.write(individual["components"])
            st.markdown("**CMP-03 — Context mínim de tokens i etiquetes**")
            st.write(individual["context_cmp03"])
            st.markdown("**CMP-04 — Text local, anonimització revisable**")
            with st.expander("Consultar text original extret, no exportable directament"):
                st.text(individual["text_original_complet"])
            reviewed_default = anonimitzar_text_pdf(seleccionar_text_economic(individual["text_original_complet"]))
            reviewed_text = st.text_area(
                "Text econòmic preanonimitzat: revisa'l i elimina manualment dades personals que quedin",
                value=reviewed_default, height=260,
                key=f"mass_cmp04_review_{fingerprint}",
            )
            confirmed_export = st.checkbox(
                "He revisat el text i confirmo que vull exportar només aquesta versió editada",
                key=f"mass_cmp04_confirm_{fingerprint}",
            )
            payload_text = construir_payload_text_revisat_cmp04({
                "document_id": document_id, "data_emissio": metadata.get("data_emissio"),
                "origen_data_emissio": metadata.get("origen_data_emissio"),
                "companyia_grup": metadata.get("companyia_grup"), "servei": metadata.get("servei"),
                "comercialitzadora_emissora": metadata.get("comercialitzadora_emissora"),
                "plantilla_id": metadata.get("plantilla_id"),
            }, reviewed_text)
            st.download_button(
                "Descarregar text revisat d'aquest document", data=payload_text,
                file_name=f"{document_id}_text_revisat.txt", mime="text/plain",
                disabled=not confirmed_export, key=f"mass_cmp04_download_{fingerprint}",
            )
    if has_development:
        st.download_button(
            "Descarregar informe de desenvolupament (ZIP)",
            data=exportar_informe_zip(report, nomes_desenvolupament=True),
            file_name="mas09_desenvolupament_fins_2026-02-28.zip", mime="application/zip",
        )
    st.download_button(
        "Descarregar informe global (ZIP)",
        data=exportar_informe_zip(report),
        file_name="diagnostic_massiu_factures.zip",
        mime="application/zip",
    )
else:
    st.info("Selecciona una font i prem l'acció corresponent; cap lectura externa o de carpeta es fa automàticament.")
