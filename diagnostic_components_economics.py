"""Diagnòstic local d'extractors econòmics per PDF seleccionats manualment."""
from __future__ import annotations

import hashlib
import pandas as pd
import streamlit as st

from components_economics import (
    anonimitzar_text_pdf,
    construir_payload_text_revisat_cmp04,
    construir_diagnostic_cmp03,
    aplicar_classificacio_documental_document,
    aplicar_data_emissio_confirmada,
    carregar_acreditacions_data_emissio,
    clau_widget_data_emissio_cmp,
    extreure_components_economics,
    identificador_documental_cmp,
    metadades_cmp03,
    netejar_text_pdf_diagnostic,
    reconstruir_total_des_de_components,
    seleccionar_text_economic,
    serialitzar_acreditacions_data_emissio,
)
from invoice_reader import compact_text, normalize_text


st.set_page_config(page_title="Diagnòstic de components de factura", layout="wide")
st.title("Diagnòstic local de components econòmics")
st.caption("Només processa PDFs seleccionats manualment en memòria. No consulta Drive/Sheets ni desa textos. CMP-04 és local i exigeix revisió abans d'exportar.")
st.warning("Extractor experimental: les etiquetes encara no s'han validat contra totes les plantilles reals.")


uploads = st.file_uploader("Selecciona una mostra petita de factures PDF", type=["pdf"], accept_multiple_files=True)
if not uploads:
    st.info("Selecciona PDFs d'Endesa o Naturgy per obtenir una taula estructurada local.")
else:
    all_components, all_contexts, text_records = [], [], []
    accreditation_upload = st.file_uploader(
        "Acreditacions manuals de data d'emissió (JSON exportat des de CMP-04 o diagnòstic massiu)",
        type=["json"], key="cmp_issue_accreditations_upload",
    )
    manual_issue_accreditations = carregar_acreditacions_data_emissio(
        accreditation_upload.getvalue() if accreditation_upload is not None else None
    )
    if accreditation_upload is not None and not manual_issue_accreditations:
        st.warning("No s'han pogut validar acreditacions manuals al fitxer JSON.")
    confirmed_issue_dates = {}
    for index, upload in enumerate(uploads, start=1):
        try:
            import fitz
            pdf_bytes = upload.getvalue()
            upload_fingerprint = hashlib.sha256(pdf_bytes).hexdigest()
            pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
            page_texts, page_blocks = [], []
            for page_number, page in enumerate(pdf, start=1):
                page_texts.append((page_number, netejar_text_pdf_diagnostic(page.get_text("text"))))
                width, height = float(page.rect.width), float(page.rect.height)
                page_blocks.extend({
                    "pagina": page_number, "bbox": block[:4],
                    "page_width": width, "page_height": height,
                    "text": netejar_text_pdf_diagnostic(block[4] if len(block) > 4 else ""),
                } for block in page.get_text("blocks") if len(block) > 4)
            pdf.close()
        except Exception as exc:
            st.error(f"Document {index}: lectura PDF no disponible ({type(exc).__name__}).")
            continue

        inferred = metadades_cmp03(page_texts)
        family_options = ["Endesa", "Naturgy"]
        inferred_family = inferred["companyia_grup"]
        family_index = family_options.index(inferred_family) if inferred_family in family_options else 0
        company = st.selectbox(
            f"Família de parser / grup del document {index}", family_options,
            index=family_index, key=f"component_family_{upload_fingerprint}",
        )
        preliminary = metadades_cmp03(page_texts, companyia=company)
        issuer_options = ["Endesa", "Energía XXI"] if company == "Endesa" else ["Naturgy", "Gas & Power"]
        inferred_issuer = preliminary["comercialitzadora_emissora"]
        issuer_index = issuer_options.index(inferred_issuer) if inferred_issuer in issuer_options else 0
        issuer = st.selectbox(
            f"Comercialitzadora emissora del document {index}", issuer_options,
            index=issuer_index, key=f"component_issuer_{upload_fingerprint}",
        )
        document_metadata = metadades_cmp03(
            page_texts, companyia=company, comercialitzadora_emissora=issuer,
        )
        doc_id = identificador_documental_cmp(upload_fingerprint)
        whole_text = "\n".join(text for _, text in page_texts)
        preview = extreure_components_economics(
            whole_text, companyia=company, document_id=doc_id,
        )
        preview["plantilla_id"] = document_metadata["plantilla_id"]
        preview_reconstruction = reconstruir_total_des_de_components(preview)
        preview_total = (
            preview_reconstruction.iloc[0]["total_documental_eur"]
            if not preview_reconstruction.empty else pd.NA
        )
        st.write({
            "document_id": doc_id,
            "companyia": company,
            "servei": document_metadata["servei"],
            "comercialitzadora_emissora": issuer,
            "total_documental_eur": preview_total,
            "fingerprint_sha256": upload_fingerprint,
        })
        extracted_issue = pd.to_datetime(document_metadata["data_emissio"], errors="coerce")
        issue_widget_key = clau_widget_data_emissio_cmp(upload_fingerprint)
        imported_issue = manual_issue_accreditations.get(upload_fingerprint)
        imported_marker = f"cmp_issue_imported_{upload_fingerprint}"
        if imported_issue and st.session_state.get(imported_marker) != imported_issue:
            st.session_state[issue_widget_key] = imported_issue
            st.session_state[imported_marker] = imported_issue
        issue_entry = st.text_input(
            f"Data d'emissió del document {index} (ISO; buida si no està acreditada)",
            value=imported_issue or (extracted_issue.date().isoformat() if pd.notna(extracted_issue) else ""),
            key=issue_widget_key,
        )
        document_metadata, valid_issue = aplicar_data_emissio_confirmada(document_metadata, issue_entry)
        if not valid_issue:
            st.error(f"Document {index}: la data d'emissió introduïda no és vàlida; es conserva l'estat anterior.")
        issue_date_origin = document_metadata["origen_data_emissio"]
        template_id = document_metadata["plantilla_id"]
        issue_date = document_metadata["data_emissio"]
        if document_metadata["origen_data_emissio"] == "confirmada_manual" and pd.notna(issue_date):
            confirmed_issue_dates[upload_fingerprint] = issue_date.date().isoformat()
        sample = document_metadata["mostra_temporal"]
        found_parts = []
        parser_input_text = normalize_text(whole_text)
        parser_search_text = compact_text(parser_input_text)
        lateral_input_text = "\n\n".join(
            f"===== PÀGINA {page_number} =====\n{page_text}"
            for page_number, page_text in page_texts
        )
        text_records.append({
            "document_id": doc_id,
            "companyia": company,
            "companyia_grup": document_metadata["companyia_grup"],
            "servei": document_metadata["servei"],
            "comercialitzadora_emissora": document_metadata["comercialitzadora_emissora"],
            "plantilla_id": template_id,
            "data_emissio": issue_date,
            "origen_data_emissio": issue_date_origin,
            "pages": page_texts,
            "parser_input_text": parser_input_text,
            "parser_search_text": parser_search_text,
            "lateral_input_text": lateral_input_text,
            "fingerprint": upload_fingerprint,
        })
        for page_number, page_text in page_texts:
            parsed = extreure_components_economics(
                page_text, companyia=company, document_id=doc_id, pagina=page_number,
                data_emissio=issue_date, origen_data_emissio=issue_date_origin,
            )
            found_parts.append(parsed.loc[parsed["estat_extraccio"].ne("absent")].copy())
        combined_found = pd.concat(found_parts, ignore_index=True) if found_parts else pd.DataFrame()
        missing = extreure_components_economics(
            whole_text, companyia=company, document_id=doc_id, data_emissio=issue_date,
            origen_data_emissio=issue_date_origin,
        ).loc[lambda frame: frame["estat_extraccio"].eq("absent")].copy()
        found_names = set(combined_found.get("component", pd.Series(dtype="object")).dropna())
        missing = missing.loc[~missing["component"].isin(found_names)]
        if not missing.empty:
            missing["pagina"] = pd.NA
        document_components = pd.concat([combined_found, missing], ignore_index=True)
        document_components = aplicar_classificacio_documental_document(document_components, whole_text)
        document_components["origen_data_emissio"] = issue_date_origin
        document_components["companyia_grup"] = document_metadata["companyia_grup"]
        document_components["servei"] = document_metadata["servei"]
        document_components["comercialitzadora_emissora"] = document_metadata["comercialitzadora_emissora"]
        document_components["plantilla_id"] = template_id
        document_components["mostra_temporal"] = sample
        all_components.append(document_components)
        context = construir_diagnostic_cmp03(
            document_components, page_blocks, document_id=doc_id, companyia=company,
            plantilla_id=template_id, data_emissio=issue_date,
        )
        context["companyia_grup"] = document_metadata["companyia_grup"]
        context["servei"] = document_metadata["servei"]
        context["comercialitzadora_emissora"] = document_metadata["comercialitzadora_emissora"]
        context["origen_data_emissio"] = issue_date_origin
        all_contexts.append(context)

    if confirmed_issue_dates:
        st.download_button(
            "Exportar acreditacions manuals de data (JSON)",
            data=serialitzar_acreditacions_data_emissio(confirmed_issue_dates),
            file_name="acreditacions_data_emissio_cmp.json", mime="application/json",
        )
    components = pd.concat(all_components, ignore_index=True) if all_components else pd.DataFrame()
    contexts = pd.concat(all_contexts, ignore_index=True) if all_contexts else pd.DataFrame()
    if components.empty:
        st.info("No s'han identificat etiquetes estructurades als documents seleccionats.")
    else:
        reconstruction = reconstruir_total_des_de_components(components)
        reconstruction["plantilla_id"] = components.groupby("document_id")["plantilla_id"].first().reindex(
            reconstruction["document_id"]
        ).to_numpy() if "plantilla_id" in components else pd.NA
        reconstruction["mostra_temporal"] = components.groupby("document_id")["mostra_temporal"].first().reindex(
            reconstruction["document_id"]
        ).to_numpy() if "mostra_temporal" in components else pd.NA
        reconstruction["data_emissio"] = components.groupby("document_id")["data_emissio"].first().reindex(
            reconstruction["document_id"]
        ).to_numpy() if "data_emissio" in components else pd.NaT
        for column in ("companyia_grup", "servei", "comercialitzadora_emissora", "plantilla_id", "origen_data_emissio"):
            if column in components:
                reconstruction[column] = components.groupby("document_id")[column].first().reindex(
                    reconstruction["document_id"]
                ).to_numpy()
        st.markdown("**CMP-01 — Reconstrucció documental parcial**")
        st.write(reconstruction)
        st.markdown("**CMP-02 — Components i procedència**")
        visible = components[[
            "document_id", "companyia", "companyia_grup", "servei", "comercialitzadora_emissora",
            "data_emissio", "origen_data_emissio",
            "naturalesa_documental", "causa_documental", "pagina",
            "component", "grup_agregacio", "nivell_agregacio", "rol_valor", "valor_original",
            "valor_numeric", "unitat", "unitat_original", "etiqueta_origen",
            "estat_extraccio", "estat_valor",
            "motiu_absencia", "ambiguitat", "ambiguitat_efectiva", "observacions",
            "estat_condicional", "evidencia_condicional", "quantitat", "unitat_quantitat",
            "preu_unitari", "unitat_preu", "dies", "divisor_temporal", "unitat_divisor",
            "factor_multiplicatiu", "metode_ponderacio", "import_calculat_eur",
            "diferencia_calculada_eur", "estat_validacio_aritmetica", "procedencia_extraccio",
            "naturalesa_documental_local", "causa_documental_local",
            "plantilla_id", "mostra_temporal",
        ]]
        st.write(visible)
        st.markdown("**CMP-03 — Context mínim de valors i etiquetes amb incidències**")
        st.write(contexts)
        st.caption("Les diferències són comparacions parcials: absència o no reconeixement d'una línia no equival a zero ni demostra una factura invàlida.")
        exports = []
        for label, frame in (("CMP-01", reconstruction), ("CMP-02", visible), ("CMP-03", contexts)):
            if isinstance(frame, pd.DataFrame) and not frame.empty:
                part = frame.copy(deep=True)
                part.insert(0, "tipus_registre", label)
                exports.append(part)
        export = pd.concat(exports, ignore_index=True, sort=False) if exports else pd.DataFrame()
        st.download_button(
            "Descarregar exportació única compacta (CMP-01/02/03)",
            data=export.to_csv(index=False).encode("utf-8-sig"),
            file_name="diagnostic_components_factura_complet.csv", mime="text/csv",
        )

    if text_records:
        st.markdown("**CMP-04 — Text original extret del PDF**")
        st.caption(
            "Consulta local de les representacions extretes. El text original no s'exporta ni es desa; "
            "la redacció automàtica pot ser incompleta i cal revisar cada text abans de descarregar-lo."
        )
        document_ids = [record["document_id"] for record in text_records]
        selected_id = st.selectbox(
            "Document (identificador compartit amb CMP-01/02/03)",
            document_ids,
            format_func=lambda value: next(
                f"{item['document_id']} | {item['companyia_grup']} / {item['servei']} / "
                f"{item['comercialitzadora_emissora']} | {item['data_emissio'].date().isoformat() if pd.notna(item['data_emissio']) else 'data no identificada'}"
                for item in text_records if item["document_id"] == value
            ),
            key="cmp04_document_selector",
        )
        selected = next(record for record in text_records if record["document_id"] == selected_id)
        issue_date = pd.to_datetime(selected["data_emissio"], errors="coerce")
        issue_label = issue_date.date().isoformat() if pd.notna(issue_date) else "no identificada"
        st.write({
            "document_id": selected["document_id"],
            "companyia": selected["companyia"],
            "companyia_grup": selected["companyia_grup"],
            "servei": selected["servei"],
            "comercialitzadora_emissora": selected["comercialitzadora_emissora"],
            "plantilla_id": selected["plantilla_id"],
            "data_emissio": issue_label,
            "origen_data_emissio": selected["origen_data_emissio"],
        })
        with st.expander("Text original extret, per pàgina", expanded=True):
            for page_number, page_text in selected["pages"]:
                st.markdown(f"**Pàgina {page_number}**")
                st.code(page_text, language=None, wrap_lines=True)
        with st.expander("Text que rep el parser consolidat"):
            st.code(selected["parser_input_text"], language=None, wrap_lines=True)
            st.caption("Text després de normalize_text(), abans de la compactació interna del parser.")
            st.code(selected["parser_search_text"], language=None, wrap_lines=True)
            st.caption("Representació en una línia usada per les expressions regulars dels parsers.")
        with st.expander("Text emprat per CMP-02 (línies preservades)"):
            for page_number, page_text in selected["pages"]:
                st.markdown(f"**Pàgina {page_number}**")
                st.code(page_text, language=None, wrap_lines=True)
            st.caption(
                "CMP-02 rep el text extret per pàgina. La causa del cas de Naturgy era la cerca "
                "línia a línia: l'etiqueta i l'import en línies consecutives no estaven associats. "
                "normalize_text() conserva salts i símbols; compact_text() els col·lapsa en espais."
            )
        with st.expander("Representació rebuda per l'extractor lateral"):
            st.code(selected["lateral_input_text"], language=None, wrap_lines=True)
            st.caption("Text de cada pàgina en l'ordre de PyMuPDF, amb separadors de pàgina afegits per a consulta.")

        st.warning(
            "Revisa manualment el text abans d'exportar-lo. L'anonimització automàtica no garanteix "
            "que noms, adreces, identificadors o altres dades personals hagin estat eliminats."
        )
        source_mode_key = f"cmp04_source_mode_{selected['fingerprint']}"
        source_mode = st.selectbox(
            "Text inicial per revisar/exportar",
            ["Seccions econòmiques (recomanat)", "Text complet extret (revisió reforçada)"],
            key=source_mode_key,
        )
        if source_mode == "Seccions econòmiques (recomanat)":
            st.caption("El text inicial omet les línies no econòmiques detectables; revisa els omissions abans d'exportar.")
        else:
            st.warning("El text complet pot contenir dades personals no reconegudes automàticament.")
        review_key = f"cmp04_review_{selected['fingerprint']}"
        confirm_key = f"cmp04_confirm_{selected['fingerprint']}"
        initial_review = "\n\n".join(
            f"===== PÀGINA {page_number} =====\n" + (
                seleccionar_text_economic(page_text) if source_mode == "Seccions econòmiques (recomanat)"
                else page_text
            )
            for page_number, page_text in selected["pages"]
        )
        reviewed_text = st.text_area(
            "Text anonimitzat automàticament; edita'l per completar la revisió",
            value=anonimitzar_text_pdf(initial_review),
            height=420,
            key=review_key,
        )
        reviewed = st.checkbox(
            "He revisat aquest text i confirmo que és el contingut que vull exportar",
            key=confirm_key,
        )

        if reviewed:
            st.download_button(
                "Descarregar text revisat d'aquest document (TXT)",
                data=construir_payload_text_revisat_cmp04(selected, reviewed_text).encode("utf-8"),
                file_name=f"{selected['document_id']}_text_revisat.txt",
                mime="text/plain; charset=utf-8",
                key=f"cmp04_download_{selected['fingerprint']}",
            )
        else:
            st.info("La descàrrega individual s'habilita després de confirmar la revisió del text.")

        reviewed_documents = []
        for record in text_records:
            record_review_key = f"cmp04_review_{record['fingerprint']}"
            record_confirm_key = f"cmp04_confirm_{record['fingerprint']}"
            if st.session_state.get(record_confirm_key) and record_review_key in st.session_state:
                reviewed_documents.append(
                    construir_payload_text_revisat_cmp04(record, st.session_state[record_review_key])
                )
        if reviewed_documents:
            st.warning("L'exportació conjunta inclourà exclusivament els textos editats i confirmats d'aquesta sessió.")
            confirm_batch = st.checkbox(
                f"Confirmo l'exportació conjunta dels {len(reviewed_documents)} textos revisats",
                key="cmp04_confirm_batch_download",
            )
            if confirm_batch:
                st.download_button(
                    "Descarregar textos revisats seleccionats (TXT)",
                    data="\n\n".join(reviewed_documents).encode("utf-8"),
                    file_name="textos_factures_revisats.txt",
                    mime="text/plain; charset=utf-8",
                    key="cmp04_download_batch",
                )
