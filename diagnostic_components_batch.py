"""Processament local massiu i auditoria comparativa del signe.

El mòdul no connecta amb serveis, no desa PDF/text i no modifica registres.
Rep bytes triats explícitament per una interfície i retorna només dades
estructurades i resumides, sense línies ni tokens lliures del document.
"""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import re
import traceback
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

from components_economics import (
    anonimitzar_text_pdf,
    aplicar_classificacio_documental_document,
    aplicar_data_emissio_confirmada,
    construir_diagnostic_cmp03,
    construir_payload_text_revisat_cmp04,
    extreure_components_economics,
    identificador_documental_cmp,
    metadades_cmp03,
    netejar_text_pdf_diagnostic,
    reconstruir_total_des_de_components,
    seleccionar_text_economic,
)
from invoice_reader import normalize_text
from evidencia_components_economics import (
    documentar_evidencia_economica,
    estat_documental_component,
)


SAMPLE_DEVELOPMENT = "desenvolupament_fins_2026_02"
SAMPLE_RESERVED = "reserva_2026_05_10_exclosa_dajust"
SAMPLE_POST = "fora_tall_desenvolupament"
SAMPLE_UNKNOWN = "data_emissio_absent_no_apta_per_ajust_empiric"
PARSER_FAMILY_OPTIONS = ("Detecció automàtica", "Endesa", "Naturgy")

MAS_KEYS = ("MAS-01", "MAS-02", "MAS-03", "MAS-04", "MAS-05", "MAS-06", "MAS-07", "MAS-08", "MAS-09", "MAS-10", "MAS-11")
SIG_KEYS = ("SIG-01", "SIG-02", "SIG-03", "SIG-04")
FOCUSED_SIGN_DOCUMENT_IDS = (
    "DOC-F60587732DC3086C0216CC17",
    "DOC-173E88440B8174E79C0EEDBC",
    "DOC-15C67CC6C98F04D0E99B296D",
    "DOC-66E986EA774BC9A2EE155FCB",
)
TABLE_TITLES = {
    "MAS-01": "Inventari i cobertura documental",
    "MAS-02": "Reconstrucció per document",
    "MAS-03": "Cobertura per plantilla i servei",
    "MAS-04": "Incidències agrupades per causa",
    "MAS-05": "Disponibilitat de paràmetres",
    "MAS-06": "Discrepàncies aritmètiques",
    "MAS-07": "Errors i documents no processats",
    "MAS-08": "Incidències de la mostra de desenvolupament",
    "MAS-09": "Aptitud predictiva per component i tram",
    "MAS-10": "Cobertura d'aptitud per servei i ús",
    "MAS-11": "Rols fiscals projectats per document, tram i impost",
    "SIG-01": "Resum de l'auditoria del signe",
    "SIG-02": "Documents amb canvi de signe",
    "SIG-03": "Documents no comparables",
    "SIG-04": "Auditoria focalitzada d'imports històrics i signe",
}


def sha256_document(pdf_bytes: bytes) -> str:
    if not isinstance(pdf_bytes, (bytes, bytearray)):
        raise TypeError("El contingut del document ha de ser bytes")
    return sha256(bytes(pdf_bytes)).hexdigest()


def issue_date_session_key(fingerprint: str) -> str:
    """Clau de sessió manual estable, impossible de compartir entre PDFs diferents."""
    value = str(fingerprint or "").strip().casefold()
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("fingerprint PDF SHA-256 invàlid")
    return f"mass_issue_date_{value}"


def _temporal_sample(issue_date: Any) -> str:
    issue = pd.to_datetime(issue_date, errors="coerce")
    if pd.isna(issue):
        return SAMPLE_UNKNOWN
    issue = issue.normalize()
    if issue <= pd.Timestamp("2026-02-28"):
        return SAMPLE_DEVELOPMENT
    if pd.Timestamp("2026-05-01") <= issue <= pd.Timestamp("2026-10-31"):
        return SAMPLE_RESERVED
    return SAMPLE_POST


def _extract_pages(pdf_bytes: bytes) -> tuple[list[tuple[int, str]], list[dict[str, Any]]]:
    import fitz

    pages, blocks = [], []
    with fitz.open(stream=bytes(pdf_bytes), filetype="pdf") as pdf:
        for page_number, page in enumerate(pdf, start=1):
            text = netejar_text_pdf_diagnostic(page.get_text("text"))
            pages.append((page_number, text))
            width, height = float(page.rect.width), float(page.rect.height)
            for block in page.get_text("blocks"):
                if len(block) > 4:
                    blocks.append({
                        "pagina": page_number, "bbox": block[:4],
                        "page_width": width, "page_height": height,
                        "text": netejar_text_pdf_diagnostic(block[4]),
                    })
    return pages, blocks


def previsualitzar_pdf(
    pdf_bytes: bytes, *, companyia: str | None = None,
    origen_companyia: str | None = None,
) -> dict[str, Any]:
    """Retorna només identificació estructurada; mai el text del PDF."""
    fingerprint = sha256_document(pdf_bytes)
    document_id = identificador_documental_cmp(fingerprint)
    pages, _ = _extract_pages(pdf_bytes)
    metadata = metadades_cmp03(pages, companyia=companyia, origen_companyia=origen_companyia)
    family = metadata["companyia_grup"]
    components = extreure_components_economics(
        "\n".join(text for _, text in pages), companyia=family,
        document_id=document_id,
    ) if family in {"Endesa", "Naturgy"} else pd.DataFrame()
    if not components.empty:
        components["plantilla_id"] = metadata["plantilla_id"]
        reconstruction = reconstruir_total_des_de_components(components)
        total = reconstruction.iloc[0]["total_documental_eur"] if not reconstruction.empty else None
    else:
        total = None
    issue = metadata.get("data_emissio")
    return {
        "fingerprint_sha256": fingerprint,
        "document_id": document_id,
        "companyia": family,
        "servei": metadata.get("servei"),
        "comercialitzadora_emissora": metadata.get("comercialitzadora_emissora"),
        "origen_familia_parser": metadata.get("origen_familia_parser"),
        "evidencia_familia_parser": metadata.get("evidencia_familia_parser"),
        "categoria_companyia_entrada": metadata.get("categoria_companyia_entrada"),
        "plantilla_id": metadata.get("plantilla_id"),
        "data_emissio": issue,
        "origen_data_emissio": metadata.get("origen_data_emissio"),
        "mostra_temporal": _temporal_sample(issue),
        "total_documental_eur": total,
    }


def construir_cmp_individual_des_del_lot(
    pdf_bytes: bytes, *, companyia: str | None = None, data_emissio_manual: str | None = None,
    origen_companyia: str | None = None,
) -> dict[str, Any]:
    """Regenera CMP-01/02/03/04 per un PDF ja carregat al lot, sense rellegir-ne cap altre."""
    fingerprint = sha256_document(pdf_bytes)
    document_id = identificador_documental_cmp(fingerprint)
    pages, blocks = _extract_pages(pdf_bytes)
    inferred = metadades_cmp03(pages, companyia=companyia, origen_companyia=origen_companyia)
    metadata, date_valid = aplicar_data_emissio_confirmada(inferred, data_emissio_manual)
    family = metadata.get("companyia_grup")
    if family not in {"Endesa", "Naturgy"}:
        raise ValueError("família de parser no identificada")
    full_text = "\n".join(text for _, text in pages)
    parser_text = normalize_text(full_text)
    found_parts = []
    for page_number, page_text in pages:
        extracted = extreure_components_economics(
            page_text, companyia=family, document_id=document_id, pagina=page_number,
            data_emissio=metadata.get("data_emissio"),
            origen_data_emissio=metadata.get("origen_data_emissio"),
        )
        found_parts.append(extracted.loc[extracted["estat_extraccio"].ne("absent")].copy())
    found = pd.concat(found_parts, ignore_index=True) if found_parts else pd.DataFrame()
    whole = extreure_components_economics(
        full_text, companyia=family, document_id=document_id,
        data_emissio=metadata.get("data_emissio"),
        origen_data_emissio=metadata.get("origen_data_emissio"),
    )
    found_names = set(found.get("component", pd.Series(dtype="object")).dropna())
    missing = whole.loc[
        whole["estat_extraccio"].eq("absent") & ~whole["component"].isin(found_names)
    ].copy()
    if not missing.empty:
        missing["pagina"] = pd.NA
    components = aplicar_classificacio_documental_document(
        pd.concat([found, missing], ignore_index=True), full_text
    )
    for key in ("plantilla_id", "mostra_temporal", "companyia_grup", "servei",
                "comercialitzadora_emissora", "origen_data_emissio", "hash_pdf"):
        components[key] = fingerprint if key == "hash_pdf" else metadata.get(key)
    reconstruction = reconstruir_total_des_de_components(components)
    context = construir_diagnostic_cmp03(
        components, blocks, document_id=document_id, companyia=family,
        plantilla_id=metadata.get("plantilla_id"), data_emissio=metadata.get("data_emissio"),
    )
    component_cols = [
        "document_id", "companyia", "companyia_grup", "servei", "comercialitzadora_emissora",
        "data_emissio", "origen_data_emissio", "naturalesa_documental", "causa_documental", "pagina",
        "component", "grup_agregacio", "nivell_agregacio", "rol_valor", "valor_original", "valor_numeric",
        "unitat", "estat_extraccio", "estat_valor", "motiu_absencia", "ambiguitat_efectiva", "observacions",
        "estat_condicional", "evidencia_condicional", "quantitat", "unitat_quantitat", "preu_unitari",
        "unitat_preu", "dies", "divisor_temporal", "unitat_divisor", "factor_multiplicatiu",
        "import_calculat_eur", "diferencia_calculada_eur", "estat_validacio_aritmetica", "procedencia_extraccio",
    ]
    return {
        "document_id": document_id, "hash_pdf": fingerprint, "metadades": metadata,
        "data_manual_valida": date_valid, "reconstruccio": reconstruction,
        "components": components[[column for column in component_cols if column in components]],
        "context_cmp03": context, "text_pagines": pages, "parser_input_text": parser_text,
        "lateral_input_text": "\n\n".join(f"===== PÀGINA {number} =====\n{text}" for number, text in pages),
        "text_original_complet": full_text,
    }


def preparar_documents_per_lot(
    documents: list[dict[str, Any]], selected_family_by_hash: dict[str, str | None],
) -> list[dict[str, Any]]:
    """Aplica seleccions manuals per fingerprint sense barrejar-les entre PDFs."""
    prepared = []
    for item in documents:
        if not isinstance(item, dict):
            continue
        record = dict(item)
        payload = record.get("pdf_bytes")
        if not isinstance(payload, (bytes, bytearray)):
            prepared.append(record)
            continue
        fingerprint = sha256_document(bytes(payload))
        selected = selected_family_by_hash.get(fingerprint)
        if selected in {"Endesa", "Naturgy"}:
            record["companyia"] = selected
            record["origen_companyia"] = "seleccio_manual"
        elif record.get("companyia"):
            record["origen_companyia"] = record.get("origen_companyia") or (
                "metadades_drive" if record.get("source_kind") == "drive_readonly" else "metadades_font"
            )
        else:
            record.pop("companyia", None)
            record["origen_companyia"] = "deteccio_automatica_pdf"
        prepared.append(record)
    return prepared


def comparar_signe_documental(
    text: str, company: str, document: dict[str, Any], historic: tuple[Any, str],
    historic_detail: dict[str, Any] | None = None,
):
    # La implementació corregida s'invoca sobre el mateix text, etiqueta i finestra
    # que la reproducció de l'estratègia antiga sense captura de signe.
    from invoice_reader import amount_after_label, compact_text, normalize_key, parse_european_decimal

    flat = compact_text(text)
    label_options = (
        [("IMPORTE FACTURA", r"IMPORTE\s+FACTURA\s*:", 450),
         ("TOTAL IMPORTE FACTURA", r"TOTAL\s+IMPORTE\s+FACTURA", 450)]
        if company.casefold() == "endesa" else
        [("Total a pagar", r"Total\s+a\s+pagar", 450),
         ("IMPORTE TOTAL", r"IMPORTE\s+TOTAL", 120)]
    )
    selected_label = None
    old_value = new_value = None
    supported_label_present = False
    for label, pattern, width in label_options:
        new_candidate = amount_after_label(flat, pattern, max_chars=width)
        match = re.search(pattern, flat, re.IGNORECASE)
        if not match:
            continue
        supported_label_present = True
        section = flat[match.end():match.end() + width]
        old_match = re.search(
            r"(?<![\d.,])((?:\d{1,3}(?:\.\d{3})+|\d+),\d{2})\s*€",
            section,
        )
        old_candidate = parse_european_decimal(old_match.group(1)) if old_match else None
        if new_candidate is not None:
            selected_label, old_value, new_value = label, old_candidate, new_candidate
            break
        if old_candidate is not None and selected_label is None:
            # La mateixa etiqueta és present però el parser corregit no n'aïlla
            # un import: es conserva a SIG-03, no es força una altra estratègia.
            selected_label, old_value = label, old_candidate

    from components_economics import classificar_naturalesa_causa
    nature, cause = classificar_naturalesa_causa(text)
    evidence_rectification = bool(re.search(
        r"(?i)factura\s+rectificativa|\brectificativa\b|\brectifica\b|complementa\s*/\s*rectifica",
        text,
    ))
    evidence_credit = bool(re.search(
        r"(?i)\babono\b|\babonament\b|nota\s+de\s+abono|devoluci[oó]n|devoluci[oó]",
        text,
    ))
    normalized_company = normalize_key(company)
    normalized_text = normalize_key(text)
    if normalized_company == "naturgy":
        parser_route = "parse_naturgy"
    elif normalized_company == "endesa":
        legacy = any(token in normalized_text for token in (
            "consumo horas happy", "horas happy de mayor consumo", "fecha emision factura",
        ))
        parser_route = "parse_endesa_legacy" if legacy else "parse_endesa"
    else:
        parser_route = "parser_no_inclòs_a_l_auditoria"
    historic_value, historic_state = historic
    historic_diff = (
        float(historic_value) - old_value
        if historic_state == "coincidencia_univoca" and old_value is not None else None
    )
    sign_changed = old_value is not None and new_value is not None and old_value * new_value < 0
    comparable = old_value is not None and new_value is not None
    if comparable:
        comparison_reason = None
        scope_status = "canvi_de_signe" if sign_changed else "sense_canvi_de_signe"
    elif not supported_label_present:
        comparison_reason = "etiqueta_amount_after_label_absent"
        scope_status = "no_afectat_per_la_captura_d_aquesta_etiqueta"
    elif old_value is None:
        comparison_reason = "import_antic_no_identificat_a_la_finestra"
        scope_status = "document_no_comparable_import_antic_absent"
    else:
        comparison_reason = "import_corregit_no_identificat_a_la_finestra"
        scope_status = "document_no_comparable_import_corregit_absent"
    historic_detail = historic_detail or {}
    return {
        "document_id": document["document_id"],
        "hash_pdf": document.get("fingerprint_sha256", document.get("hash_pdf")),
        "data_emissio": document.get("data_emissio"),
        "etiqueta_seleccionada": selected_label,
        "import_antic_reproduit_eur": old_value,
        "import_corregit_eur": new_value,
        "diferencia_corregit_menys_antic_eur": new_value - old_value if comparable else None,
        "naturalesa_documental": nature,
        "causa_documental": cause,
        "evidencia_rectificacio": evidence_rectification,
        "incoherencia_rectificativa_sense_evidencia": nature == "rectificativa" and not evidence_rectification,
        "evidencia_abonament": evidence_credit,
        "ruta_parser_consolidat": parser_route,
        "causa_no_comparable": comparison_reason,
        "abast_defecte_captura_signe": scope_status,
        "impacte_potencial_conciliacio": (
            "canvi_de_signe_revisar_candidates" if sign_changed else
            "cap_canvi_de_signe_observat" if comparable else "no_comparable"
        ),
        "import_historic_emmagatzemat_eur": historic_value,
        "estat_import_historic": historic_state,
        "diferencia_historic_menys_antic_eur": historic_diff,
        "import_total_normalitzat": historic_detail.get("import_total_normalitzat"),
        "estat_import_total_normalitzat": historic_detail.get("estat_import_total_normalitzat", "no_disponible"),
        "import_economic_signat_conciliat": historic_detail.get("import_economic_signat_conciliat"),
        "estat_import_economic_signat_conciliat": historic_detail.get("estat_import_economic_signat_conciliat", "no_disponible"),
        "comparable_estrategies": comparable,
    }


def _historic_values(historic_df: pd.DataFrame | None) -> dict[str, tuple[Any, str]]:
    if not isinstance(historic_df, pd.DataFrame) or historic_df.empty:
        return {}
    hash_col = next((name for name in ("hash_pdf", "fingerprint_sha256") if name in historic_df), None)
    value_col = "import_total" if "import_total" in historic_df else None
    if not hash_col or not value_col:
        return {}
    result = {}
    for fingerprint, group in historic_df.groupby(hash_col, dropna=True):
        values = pd.to_numeric(group[value_col], errors="coerce").dropna().drop_duplicates()
        if len(values) == 1:
            result[str(fingerprint)] = (float(values.iloc[0]), "coincidencia_univoca")
        elif len(values) > 1:
            result[str(fingerprint)] = (None, "imports_historics_conflictius")
    return result


def _historic_audit_values(historic_df: pd.DataFrame | None) -> dict[str, dict[str, Any]]:
    """Recupera camps històrics opcionals només per hash unívoc, sense inferir camps."""
    if not isinstance(historic_df, pd.DataFrame) or historic_df.empty:
        return {}
    hash_col = next((name for name in ("hash_pdf", "fingerprint_sha256") if name in historic_df), None)
    if not hash_col:
        return {}
    fields = ("import_total_normalitzat", "import_economic_signat_conciliat")
    result: dict[str, dict[str, Any]] = {}
    for fingerprint, group in historic_df.groupby(hash_col, dropna=True):
        record: dict[str, Any] = {}
        for field in fields:
            if field not in group:
                record[field] = None
                record[f"estat_{field}"] = "font_no_disponible"
                continue
            values = pd.to_numeric(group[field], errors="coerce").dropna().drop_duplicates()
            if len(values) == 1:
                record[field] = float(values.iloc[0])
                record[f"estat_{field}"] = "coincidencia_univoca_per_hash"
            elif len(values) > 1:
                record[field] = None
                record[f"estat_{field}"] = "imports_historics_conflictius"
            else:
                record[field] = None
                record[f"estat_{field}"] = "valor_no_disponible"
        result[str(fingerprint)] = record
    return result


def _safe_total(component_rows: pd.DataFrame) -> tuple[Any, str]:
    totals = component_rows.loc[
        component_rows["rol_valor"].eq("total") & component_rows["estat_extraccio"].eq("extret"),
        "valor_numeric",
    ]
    values = pd.to_numeric(totals, errors="coerce").dropna().drop_duplicates()
    if len(values) == 1:
        return float(values.iloc[0]), "identificat"
    if len(values) > 1:
        return None, "ambigu"
    return None, "no_identificat"


def _serialize_records(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame.copy()
    result = frame.copy()
    for column in result:
        if result[column].map(lambda value: isinstance(value, (tuple, list, dict, set))).any():
            result[column] = result[column].map(
                lambda value: " | ".join(map(str, value)) if isinstance(value, (tuple, list, set))
                else str(value) if isinstance(value, dict) else value
            )
    return result


def processar_lot_documents(
    documents: list[dict[str, Any]], *,
    manual_issue_dates: dict[str, str] | None = None,
    historic_imports: pd.DataFrame | None = None,
    progress_callback=None,
    auditar_linies_gas: bool = False,
) -> dict[str, Any]:
    """Analitza bytes PDF locals; errors documentals s'aïllen per fitxer.

    Cada entrada té `pdf_bytes`, opcionalment `companyia`, `source_kind` i
    `source_file_id`. Els noms/rutes, textos i identificadors de serveis no
    s'inclouen a les taules/exportacions.
    """
    manual_issue_dates = manual_issue_dates or {}
    historic_by_hash = _historic_values(historic_imports)
    historic_audit_by_hash = _historic_audit_values(historic_imports)
    inventory, errors, document_rows, component_rows, sign_rows = [], [], [], [], []
    gas_line_audit = []
    seen: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(documents, start=1):
        if progress_callback is not None:
            progress_callback(index - 1, len(documents))
        pdf_bytes = item.get("pdf_bytes") if isinstance(item, dict) else None
        if not isinstance(pdf_bytes, (bytes, bytearray)):
            error_type = str(item.get("error_type") or "contingut_bytes_absent") if isinstance(item, dict) else "contingut_bytes_absent"
            errors.append({"document_id": None, "hash_pdf": None, "tipus_error": error_type})
            inventory.append({"document_id": None, "hash_pdf": None, "duplicat": False,
                              "estat_processament": "error", "mostra_temporal": SAMPLE_UNKNOWN,
                              "tipus_error": error_type})
            continue
        fingerprint = sha256_document(bytes(pdf_bytes))
        document_id = identificador_documental_cmp(fingerprint)
        source_kind = str(item.get("source_kind") or "seleccio_local")
        inferred = None
        if fingerprint in seen:
            canonical = seen[fingerprint]
            canonical["nombre_fitxers_amb_hash"] += 1
            inventory.append({"document_id": document_id, "hash_pdf": fingerprint,
                              "duplicat": True, "duplicat_de": document_id,
                              "estat_processament": "duplicat_conservat", "mostra_temporal": canonical["mostra_temporal"],
                              "tipus_error": None, "source_kind": source_kind})
            continue

        phase = "extraccio_pdf"
        cause_code = None
        try:
            pages, page_blocks = _extract_pages(bytes(pdf_bytes))
            phase = "metadades_i_familia_parser"
            inferred = metadades_cmp03(
                pages, companyia=item.get("companyia"), origen_companyia=item.get("origen_companyia"),
            )
            company = inferred.get("companyia_grup")
            if company not in {"Endesa", "Naturgy"}:
                cause_code = "familia_parser_no_identificada"
                raise ValueError("família de parser no identificada")
            manual_date = manual_issue_dates.get(fingerprint, "")
            metadata, date_valid = aplicar_data_emissio_confirmada(inferred, manual_date)
            if not date_valid:
                cause_code = "data_manual_iso_invalida"
                raise ValueError("data manual ISO no vàlida per aquest fingerprint")
            phase = "extraccio_components_per_pagina"
            issue = metadata.get("data_emissio")
            issue_origin = metadata.get("origen_data_emissio")
            full_text = "\n".join(value for _, value in pages)
            component_parts = []
            assigned_by_page = {}
            for page_number, text in pages:
                page_components = extreure_components_economics(
                    text, companyia=company, document_id=document_id, pagina=page_number,
                    data_emissio=issue, origen_data_emissio=issue_origin, auditar_abast=True,
                )
                assigned_by_page[page_number] = page_components.attrs.pop("linies_economiques_assignades")
                component_parts.append(page_components.loc[
                    page_components["estat_extraccio"].ne("absent")
                ].copy())
            phase = "extraccio_components_document"
            whole = extreure_components_economics(
                full_text, companyia=company, document_id=document_id,
                data_emissio=issue, origen_data_emissio=issue_origin,
            )
            found = pd.concat(component_parts, ignore_index=True) if component_parts else pd.DataFrame()
            found_names = set(found.get("component", pd.Series(dtype="object")).dropna())
            missing = whole.loc[
                whole["estat_extraccio"].eq("absent") & ~whole["component"].isin(found_names)
            ].copy()
            components = pd.concat([found, missing], ignore_index=True)
            phase = "classificacio_i_contractes"
            components = aplicar_classificacio_documental_document(components, full_text)
            for key, value in {
                "plantilla_id": metadata.get("plantilla_id"),
                "mostra_temporal": _temporal_sample(issue),
                "companyia_grup": metadata.get("companyia_grup"),
                "servei": metadata.get("servei"),
                "comercialitzadora_emissora": metadata.get("comercialitzadora_emissora"),
                "origen_familia_parser": metadata.get("origen_familia_parser"),
                "evidencia_familia_parser": metadata.get("evidencia_familia_parser"),
                "categoria_companyia_entrada": metadata.get("categoria_companyia_entrada"),
                "origen_data_emissio": issue_origin,
                "hash_pdf": fingerprint,
            }.items():
                components[key] = value
            phase = "reconstruccio_documental"
            reconstruction = reconstruir_total_des_de_components(components)
            rec = reconstruction.iloc[0].to_dict() if not reconstruction.empty else {}
            line_audit = [] if (
                auditar_linies_gas and company == "Naturgy" and _temporal_sample(issue) == SAMPLE_DEVELOPMENT
            ) else None
            documentary_scope = documentar_evidencia_economica(
                components, pages, assigned_by_page, rec, auditoria_no_assignades=line_audit,
            )
            total, total_state = _safe_total(components)
            physical_component_names = {
                "consum_fisic_kwh", "consum_fisic_m3", "terme_variable_tram", "energia_happy",
                "energia_resto", "energia_punta", "energia_llano", "energia_valle",
                "energia_pvpc_p1", "energia_pvpc_p2", "energia_pvpc_p3", "energia_pvpc_tram_sense_etiqueta",
            }
            physical_rows = components.loc[
                components["component"].isin(physical_component_names)
                & components["estat_extraccio"].eq("extret")
                & components["quantitat"].notna()
            ] if "quantitat" in components else pd.DataFrame()
            physical_evidence = tuple(sorted(physical_rows["component"].dropna().astype(str).unique())) if not physical_rows.empty else ()
            temporal_aptitude = (
                "data_no_acreditada"
                if pd.isna(issue) or issue_origin not in {"etiqueta_pdf", "confirmada_manual"}
                else "desenvolupament_apte_per_estudi" if _temporal_sample(issue) == SAMPLE_DEVELOPMENT
                else "reserva_exclosa_d_ajust" if _temporal_sample(issue) == SAMPLE_RESERVED
                else "fora_tall_de_desenvolupament"
            )
            doc = {
                **documentary_scope,
                "document_id": document_id, "hash_pdf": fingerprint,
                "companyia": company, "servei": metadata.get("servei"),
                "comercialitzadora_emissora": metadata.get("comercialitzadora_emissora"),
                "origen_familia_parser": metadata.get("origen_familia_parser"),
                "evidencia_familia_parser": metadata.get("evidencia_familia_parser"),
                "categoria_companyia_entrada": metadata.get("categoria_companyia_entrada"),
                "plantilla_id": metadata.get("plantilla_id"),
                "data_emissio": issue, "origen_data_emissio": issue_origin,
                "mostra_temporal": _temporal_sample(issue),
                "aptitud_temporal_estudi": temporal_aptitude,
                "components_amb_quantitat_fisica": physical_evidence,
                "aptitud_fisica_documental": "evidencia_de_quantitat" if physical_evidence else "quantitat_fisica_no_identificada",
                "naturalesa_documental": components["naturalesa_documental"].dropna().iloc[0]
                if components["naturalesa_documental"].notna().any() else "no_identificada",
                "causa_documental": components["causa_documental"].dropna().iloc[0]
                if components["causa_documental"].notna().any() else "no_identificada",
                "total_documental_eur": total,
                "estat_total_documental": total_state,
                "components_extrets_eur": rec.get("components_extrets_eur"),
                "residual_documental_menys_components_eur": rec.get("diferencia_documental_menys_components_eur"),
                "coincidencia_monetaria": rec.get("coincidencia_monetaria"),
                "totals_ambigus": rec.get("totals_ambigus", 0),
                "components_obligatoris_contracte": rec.get("components_obligatoris_contracte", ()),
                "components_condicionals_contracte": rec.get("components_condicionals_contracte", ()),
                "components_absents_contracte": rec.get("components_absents_contracte", ()),
                "components_ambigus_contracte": rec.get("components_ambigus_contracte", ()),
                "components_repetits_ambigus": rec.get("components_repetits_ambigus", 0),
                "components_energia_superposats_ambigus": rec.get("components_energia_superposats_ambigus", 0),
                "totals_repetits_deduplicats": rec.get("totals_repetits_deduplicats", 0),
                "components_condicionals_no_activats": rec.get("components_condicionals_no_activats", ()),
                "components_no_aplicables_acreditats": rec.get("components_no_aplicables_acreditats", ()),
                "components_ambigus_contracte": rec.get("components_ambigus_contracte", ()),
                "components_condicionals_estat": rec.get("components_condicionals_estat", ()),
                "components_condicionals_pendents": rec.get("components_condicionals_pendents", ()),
                "completesa_components_exigibles": rec.get("completesa_components_exigibles"),
                "completesa_monetaria": rec.get("completesa_monetaria"),
                "completesa_parametres_model": rec.get("completesa_parametres_model"),
                "aptitud_potencial_modelitzacio": rec.get("aptitud_potencial_modelitzacio"),
                "parametres_model_absents": rec.get("parametres_model_absents", ()),
                "estat_processament": "processat",
                "nombre_fitxers_amb_hash": 1,
            }
            document_rows.append(doc)
            seen[fingerprint] = doc
            # No s'inclouen contextos/tokens CMP-03 al paquet, ja que també
            # poden contenir identificadors personals sense etiqueta.
            component_safe_columns = [
                "document_id", "hash_pdf", "companyia", "servei", "naturalesa_documental",
                "causa_documental", "data_emissio", "origen_data_emissio", "mostra_temporal",
                "origen_familia_parser", "evidencia_familia_parser", "categoria_companyia_entrada",
                "plantilla_id", "component", "grup_agregacio", "nivell_agregacio", "rol_valor",
                "valor_original", "valor_numeric", "unitat", "estat_extraccio", "estat_valor", "motiu_absencia",
                "ambiguitat_efectiva", "observacions", "estat_condicional", "evidencia_condicional",
                "classe_economica", "evidencia_classe_economica",
                "quantitat", "unitat_quantitat", "preu_unitari", "unitat_preu", "dies",
                "divisor_temporal", "unitat_divisor", "factor_multiplicatiu",
                "import_calculat_eur", "diferencia_calculada_eur", "estat_validacio_aritmetica",
                "procedencia_extraccio", "pagina", "origen_seccio", "linia_origen", "tram_id",
                "base_imposable", "percentatge_iva", "percentatge_impost_electric",
                "incloure_en_reconstruccio", "duplicat_exclos", "data_disponibilitat",
                "origen_data_disponibilitat", "periode_valid_des_de", "periode_valid_fins_a",
            ]
            component_rows.append(components[[col for col in component_safe_columns if col in components]].copy())
            phase = "auditoria_signe"
            sign_rows.append(comparar_signe_documental(
                full_text, company, doc, historic_by_hash.get(fingerprint, (None, "no_disponible")),
                historic_detail=historic_audit_by_hash.get(fingerprint, {}),
            ))
            inventory.append({"document_id": document_id, "hash_pdf": fingerprint, "duplicat": False,
                              "estat_processament": "processat", "mostra_temporal": doc["mostra_temporal"],
                              "tipus_error": None, "source_kind": source_kind})
            if line_audit:
                gas_line_audit.extend({
                    **row, "fitxer_seleccionat": index, "plantilla_id": doc["plantilla_id"],
                    "motius_abast_detall_economic": doc["motius_abast_detall_economic"],
                    "abast_detall_economic": doc["abast_detall_economic"],
                    "linies_economiques_no_assignades": doc["linies_economiques_no_assignades"],
                } for row in line_audit)
        except Exception as exc:
            error_type = type(exc).__name__
            trace_frames = traceback.extract_tb(exc.__traceback__)
            safe_trace = " -> ".join(
                f"{frame.filename.replace(chr(92), '/').rsplit('/', 1)[-1]}:{frame.lineno} {frame.name}"
                for frame in trace_frames[-8:]
            )
            exception_frame = trace_frames[-1] if trace_frames else None
            module_name = (
                exception_frame.filename.replace(chr(92), "/").rsplit("/", 1)[-1]
                if exception_frame else None
            )
            function_name = exception_frame.name if exception_frame else None
            line_number = exception_frame.lineno if exception_frame else None
            if cause_code is None:
                cause_code = "value_error_no_classificat" if isinstance(exc, ValueError) else "error_no_classificat"
            error_details = {
                "fase_processament": phase,
                "tipus_error": error_type,
                "modul_error": module_name,
                "funcio_error": function_name,
                "linia_error": line_number,
                "codi_causa": cause_code,
                "traça_segura": safe_trace,
                "companyia_grup_detectada": inferred.get("companyia_grup") if inferred is not None else None,
                "servei_detectat": inferred.get("servei") if inferred is not None else None,
                "comercialitzadora_detectada": inferred.get("comercialitzadora_emissora") if inferred is not None else None,
                "origen_familia_parser": inferred.get("origen_familia_parser") if inferred is not None else None,
                "evidencia_familia_parser": inferred.get("evidencia_familia_parser") if inferred is not None else None,
                "categoria_companyia_entrada": inferred.get("categoria_companyia_entrada") if inferred is not None else None,
            }
            errors.append({"document_id": document_id, "hash_pdf": fingerprint, **error_details})
            failed = {"document_id": document_id, "hash_pdf": fingerprint,
                      "mostra_temporal": SAMPLE_UNKNOWN, "nombre_fitxers_amb_hash": 1,
                      "estat_processament": "error", **error_details}
            seen[fingerprint] = failed
            inventory.append({"document_id": document_id, "hash_pdf": fingerprint, "duplicat": False,
                              "estat_processament": "error", "mostra_temporal": SAMPLE_UNKNOWN,
                              **error_details, "source_kind": source_kind})

    for fingerprint, record in seen.items():
        if record.get("estat_processament") == "processat":
            record["nombre_fitxers_amb_hash"] = sum(row["hash_pdf"] == fingerprint for row in inventory)
    if progress_callback is not None:
        progress_callback(len(documents), len(documents))
    documents_df = pd.DataFrame(document_rows)
    components_df = pd.concat(component_rows, ignore_index=True) if component_rows else pd.DataFrame()
    sign_df = pd.DataFrame(sign_rows)
    inventory_df = pd.DataFrame(inventory)
    error_columns = ["document_id", "hash_pdf", "fase_processament", "tipus_error", "modul_error",
                     "funcio_error", "linia_error", "codi_causa", "traça_segura",
                     "companyia_grup_detectada", "servei_detectat", "comercialitzadora_detectada",
                     "origen_familia_parser", "evidencia_familia_parser", "categoria_companyia_entrada"]
    errors_df = pd.DataFrame(errors, columns=error_columns)
    tables = _build_tables(inventory_df, documents_df, components_df, errors_df, sign_df)
    summary = _summary_markdown(tables, len(inventory_df), len(documents_df), len(errors_df))
    development_inventory = inventory_df.loc[inventory_df.get(
        "mostra_temporal", pd.Series(index=inventory_df.index, dtype="object")
    ).eq(SAMPLE_DEVELOPMENT)]
    development_ids = set(development_inventory.get("document_id", pd.Series(dtype="object")).dropna())

    def development_only(frame):
        return frame.loc[frame["document_id"].isin(development_ids)] if not frame.empty else frame

    if len(development_inventory) == len(inventory_df):
        development_tables = tables.copy()
    else:
        development_tables = _build_tables(
            development_inventory, development_only(documents_df), development_only(components_df),
            development_only(errors_df), development_only(sign_df),
        )
    development_tables["SIG-04"] = development_only(development_tables["SIG-04"])
    return {
        "files_processats": len(inventory_df),
        "documents_unics": len(seen),
        "documents_processats": len(documents_df),
        "errors": len(errors_df),
        "inventari": inventory_df,
        "documents": documents_df,
        "components": components_df,
        "auditoria_signe": sign_df,
        "errors_df": errors_df,
        "tables": tables,
        "summary_markdown": summary + "- Abast: lot complet, amb agregats d'inventari per a totes les mostres.\n",
        "tables_desenvolupament": development_tables,
        **({"auditoria_linies_gas": pd.DataFrame(gas_line_audit)} if auditar_linies_gas else {}),
        "summary_desenvolupament": _summary_markdown(
            development_tables, len(development_inventory), len(development_ids),
            len(development_only(errors_df)),
        ) + "- Abast: només emissió acreditada fins al 28/02/2026, inclòs.\n",
    }


MAS09_USES = (
    "estimacio_tarifa", "estimacio_consum_fisic", "cost_fix", "cost_variable",
    "reconstruccio_factura", "validacio_import_final",
)
DOCUMENTARY_SCOPE_FIELDS = (
    "estat_abast_detall_economic", "motius_abast_detall_economic", "abast_detall_economic",
    "subtotals_detall_conciliats", "linies_economiques_no_assignades", "import_ordinari_documentat_eur",
)


def _finite_value(value):
    try:
        number = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        return pd.notna(number) and bool(pd.notna(float(number))) and abs(float(number)) != float("inf")
    except (TypeError, ValueError, OverflowError):
        return False


def _component_use_family(component):
    name = str(component or "").casefold()
    fixed = ("potencia", "terme_fix", "bo_social", "lloguer_comptador", "quota_fix")
    variable = ("energia", "terme_energia", "terme_variable", "impost", "iva", "regularitzacio", "abonament", "descompte")
    is_physical_candidate = name in {"consum_fisic_kwh", "consum_fisic_m3"} or name.startswith(("energia_", "terme_variable"))
    return any(token in name for token in fixed), any(token in name for token in variable), is_physical_candidate


def _component_predictive_class(component, service):
    name = str(component or "").casefold()
    service_key = str(service or "").casefold()
    if name == "__total_factura__":
        return "reconstruccio_factura"
    if any(token in name for token in ("iva", "impost", "base_imposable", "percentatge")):
        return "fiscalitat"
    if any(token in name for token in ("comptador", "bo_social", "altres_carregs", "descompte", "abonament", "regularitzacio", "interessos")):
        return "comptador_i_cost_auxiliar"
    if "potencia" in name or name == "terme_potencia":
        return "potencia_electrica"
    if "terme_fix" in name or "quota_fix" in name:
        return "terme_fix_gas" if service_key == "gas" else "cost_fix_no_classificat"
    if any(token in name for token in ("energia", "terme_energia", "terme_variable", "consum_fisic")):
        return "terme_variable_gas" if service_key == "gas" else "energia_electrica" if service_key == "electricitat" else "component_variable_no_classificat"
    return "altres"


def _name_set(value):
    if isinstance(value, (tuple, list, set, frozenset)):
        return {str(item) for item in value if item is not None and not pd.isna(item)}
    if isinstance(value, str) and value:
        return {value}
    return set()


def _mas09_status(row, doc, use, *, applicable, duplicated):
    component = str(row.get("component") or "")
    fixed_component, variable_component, is_physical_candidate = _component_use_family(component)
    extracted = row.get("estat_extraccio") == "extret"
    ambiguous = bool(row.get("ambiguitat_efectiva")) if pd.notna(row.get("ambiguitat_efectiva")) else False
    excluded = duplicated or (bool(row.get("duplicat_exclos")) if pd.notna(row.get("duplicat_exclos")) else False)
    values_exist = any(_finite_value(row.get(field)) for field in (
        "valor_numeric", "quantitat", "preu_unitari", "base_imposable",
        "percentatge_iva", "percentatge_impost_electric", "import_calculat_eur",
    ))
    documentary = extracted and values_exist and not ambiguous and not excluded
    if excluded:
        return "exclos_duplicat"
    if not applicable:
        return "no_aplicable"
    nature = str(doc.get("naturalesa_documental") or "").casefold()
    cause = str(doc.get("causa_documental") or "").casefold()
    adjustment_cause = any(token in cause for token in (
        "regularitz", "regulariz", "abon", "rectific", "credit", "crèdit", "devoluc",
    ))
    if nature in {"rectificativa", "abonament", "abono"} and use in {
        "estimacio_tarifa", "estimacio_consum_fisic", "cost_fix", "cost_variable",
    }:
        return "exclos_mostra_ordinaria_naturalesa_documental"
    if adjustment_cause and use in {
        "estimacio_tarifa", "estimacio_consum_fisic", "cost_fix", "cost_variable",
    }:
        return "exclos_mostra_ordinaria_causa_documental"
    if use in {"estimacio_consum_fisic", "cost_variable"} and _safe_positive_count(doc.get("components_energia_superposats_ambigus")):
        return "pendent_solapament_energetic_documental"
    if use == "estimacio_tarifa":
        rate = _finite_value(row.get("preu_unitari")) or _finite_value(row.get("percentatge_iva")) or _finite_value(row.get("percentatge_impost_electric"))
        return "apte_documentalment" if documentary and rate and row.get("unitat_preu") else "pendent_parametre_tarifari" if documentary else "no_apte_documentalment"
    if use == "estimacio_consum_fisic":
        unit = str(row.get("unitat_quantitat") or "").casefold().replace("³", "3")
        explicit_physical = component in {"consum_fisic_kwh", "consum_fisic_m3"}
        if not is_physical_candidate or not (_finite_value(row.get("quantitat")) and unit in {"kwh", "m3"}):
            return "no_aplicable"
        # A quantity on an energy-price tranche is not sufficient physical evidence.
        # This lot has no normalized consumption history/interval link to validate it.
        return "pendent_enllac_consum_normalitzat_i_interval" if explicit_physical else "no_apte_quantitat_tarifaria_no_consum_fisic"
    if use == "cost_fix":
        return "apte_documentalment" if fixed_component and documentary else "no_apte_documentalment" if fixed_component else "no_aplicable"
    if use == "cost_variable":
        return "apte_documentalment" if variable_component and documentary else "no_apte_documentalment" if variable_component else "no_aplicable"
    if use == "reconstruccio_factura":
        include = row.get("incloure_en_reconstruccio")
        include_ok = True if pd.isna(include) else bool(include)
        complete = doc.get("completesa_monetaria") == "completa_per_contracte"
        return "apte_documentalment" if documentary and include_ok and complete else "no_apte_reconstruccio_global_incompleta" if documentary else "no_apte_documentalment"
    if use == "validacio_import_final":
        identified = doc.get("estat_total_documental") == "identificat"
        matched = doc.get("coincidencia_monetaria") == "coincideix"
        unambiguous = not bool(doc.get("totals_ambigus") or 0)
        return "apte_documentalment" if identified and matched and unambiguous else "pendent_total_o_reconstruccio_ambigu"
    return "no_aplicable"


def _safe_positive_count(value):
    try:
        return _finite_value(value) and float(value) > 0
    except (TypeError, ValueError, OverflowError):
        return False


def _build_mas09_mas10(inventory, documents, components):
    """Construeix aptitud per document/component/tram sense inferir disponibilitat històrica."""
    mas09_columns = [
        "document_id", "hash_pdf", "servei", "companyia", "comercialitzadora_emissora",
        "plantilla_id", "regim_tarifari", "naturalesa_documental", "causa_documental",
        "components_obligatoris_contracte", "components_condicionals_contracte",
        "component", "component_predictiu", "grup_agregacio", "nivell_agregacio", "rol_valor", "tram_id", "pagina", "linia_origen", "scope_fila", "duplicat_exclos",
        "mostra_temporal", "data_emissio", "origen_data_emissio", "data_disponibilitat",
        "origen_data_disponibilitat", "tipus_disponibilitat", "proxy_disponibilitat_temporal", "aptitud_temporal", "vigencia_des_de", "vigencia_fins_a",
        "valor_original", "valor_numeric", "unitat", "origen_valor", "quantitat", "unitat_quantitat",
        "preu_unitari", "unitat_preu", "dies", "divisor_temporal", "unitat_divisor",
        "base_imposable", "percentatge_iva", "percentatge_impost_electric", "import_calculat_eur",
        "procedencia_extraccio", "estat_extraccio", "ambiguitat_efectiva", "estat_validacio_aritmetica",
        "estat_valor", "motiu_absencia", "estat_condicional", "evidencia_condicional", "origen_seccio",
        "estat_documental_component", "classe_economica", "evidencia_classe_economica",
        *DOCUMENTARY_SCOPE_FIELDS,
        "components_repetits_ambigus", "components_energia_superposats_ambigus", "estat_superposicio_energia",
        "estat_total_documental", "completesa_monetaria", "motiu_aptitud_documental",
        "aptitud_fisica", *[f"aptitud_{use}" for use in MAS09_USES],
    ]
    if not isinstance(documents, pd.DataFrame) or documents.empty:
        docs = pd.DataFrame()
    else:
        docs = documents.copy()
    comps = components.copy() if isinstance(components, pd.DataFrame) else pd.DataFrame()
    rows = []
    docs_by_id = {str(r.get("document_id")): r for r in docs.to_dict("records") if pd.notna(r.get("document_id"))}
    for doc_id, doc in docs_by_id.items():
        doc_components = comps.loc[comps.get("document_id", pd.Series(index=comps.index, dtype="object")).astype(str).eq(doc_id)] if not comps.empty else pd.DataFrame()
        required = _name_set(doc.get("components_obligatoris_contracte"))
        conditional = _name_set(doc.get("components_condicionals_contracte"))
        pending = _name_set(doc.get("components_condicionals_pendents"))
        raw_conditional_states = doc.get("components_condicionals_estat") or ()
        conditional_states = {
            str(pair[0]): str(pair[1]) for pair in raw_conditional_states
            if isinstance(pair, (tuple, list)) and len(pair) == 2
        } if isinstance(raw_conditional_states, (tuple, list)) else {}
        existing_names = set(doc_components.get("component", pd.Series(dtype="object")).dropna().astype(str))
        active_or_unknown = {name for name in conditional if conditional_states.get(name, "indeterminat") in {"activat", "indeterminat"}}
        # L'exportació de files informatives no amplia els denominadors d'aptitud.
        expected_for_aptitude = required | pending | active_or_unknown
        expected = required | pending | conditional
        for name in sorted(expected - existing_names):
            placeholder = {"document_id": doc_id, "component": name, "estat_extraccio": "absent", "estat_valor": "absent"}
            doc_components = pd.concat([doc_components, pd.DataFrame([placeholder])], ignore_index=True)
        if doc_components.empty:
            doc_components = pd.DataFrame([{"document_id": doc_id, "component": "__document__", "estat_extraccio": "absent"}])
        for _, component_row in doc_components.iterrows():
            record = component_row.to_dict()
            name = str(record.get("component") or "no_identificat")
            applicable = (name in expected_for_aptitude
                          or (name not in conditional and record.get("estat_extraccio") == "extret"))
            excluded = bool(record.get("duplicat_exclos")) if pd.notna(record.get("duplicat_exclos")) else False
            data_available = record.get("data_disponibilitat")
            availability_origin = record.get("origen_data_disponibilitat")
            available_date = pd.to_datetime(data_available, errors="coerce")
            if pd.notna(available_date) and availability_origin in {"etiqueta_pdf", "confirmada_manual"}:
                temporal_status = "disponibilitat_documentada_origen_no_especificat"
                availability_type = "acreditada"
            elif doc.get("mostra_temporal") == SAMPLE_RESERVED:
                temporal_status = "reserva_exclosa_d_ajust"
                availability_type = "desconeguda_historica"
            elif doc.get("mostra_temporal") == SAMPLE_POST:
                temporal_status = "fora_tall_de_desenvolupament"
                availability_type = "desconeguda_historica"
            elif doc.get("mostra_temporal") == SAMPLE_UNKNOWN:
                temporal_status = "data_emissio_no_acreditada"
                availability_type = "desconeguda_historica"
            else:
                temporal_status = "pendent_disponibilitat_historica_no_acreditada"
                availability_type = "desconeguda_historica"
            numeric_value = record.get("valor_numeric")
            derived_value = record.get("import_calculat_eur")
            if pd.notna(record.get("valor_original")):
                value_origin = "literal_documental"
            elif _finite_value(derived_value):
                value_origin = "derivat_des_de_components"
            elif _finite_value(numeric_value):
                value_origin = "numeric_extret_origen_no_etiquetat"
            else:
                value_origin = "no_identificat"
            extraction = record.get("estat_extraccio")
            ambiguous = (pd.notna(record.get("ambiguitat_efectiva")) and bool(record["ambiguitat_efectiva"])
                         or extraction == "ambiguu" or str(record.get("estat_valor")) == "ambiguu")
            conditional_state = record.get("estat_condicional")
            conditional_evidence = record.get("evidencia_condicional")
            if name in conditional:
                if ambiguous:
                    conditional_state = "indeterminat"
                elif extraction == "extret" and pd.isna(conditional_state):
                    conditional_state = "activat"
                    conditional_evidence = "component_extret"
                elif conditional_state not in {"activat", "no_aplicable_acreditat", "indeterminat"}:
                    conditional_state = "indeterminat"
            record["ambiguitat_efectiva"] = ambiguous
            diagnostic_row = {
                **{field: doc.get(field) for field in DOCUMENTARY_SCOPE_FIELDS},
                **{field: doc.get(field) for field in (
                    "document_id", "hash_pdf", "servei", "companyia", "comercialitzadora_emissora",
                    "plantilla_id", "naturalesa_documental", "causa_documental", "mostra_temporal",
                    "components_obligatoris_contracte", "components_condicionals_contracte",
                    "data_emissio", "origen_data_emissio", "estat_total_documental", "completesa_monetaria",
                )},
                "regim_tarifari": "PVPC" if doc.get("plantilla_id") == "plantilla-energia-xxi-pvpc" else "Tempo Happy" if doc.get("plantilla_id") == "plantilla-endesa-tempo-happy" else "no_identificat",
                "component": name, "tram_id": record.get("tram_id"), "pagina": record.get("pagina"),
                "component_predictiu": _component_predictive_class(name, doc.get("servei")),
                "grup_agregacio": record.get("grup_agregacio"), "nivell_agregacio": record.get("nivell_agregacio"), "rol_valor": record.get("rol_valor"),
                "linia_origen": record.get("linia_origen"), "scope_fila": "document_component_tram" if pd.notna(record.get("tram_id")) else "document_component_sense_tram",
                "duplicat_exclos": excluded, "data_disponibilitat": available_date if pd.notna(available_date) else pd.NaT,
                "origen_data_disponibilitat": availability_origin,
                "aptitud_temporal": temporal_status,
                "tipus_disponibilitat": availability_type,
                "proxy_disponibilitat_temporal": "no_aplicat",
                "vigencia_des_de": record.get("vigencia_des_de"), "vigencia_fins_a": record.get("vigencia_fins_a"),
                "valor_original": record.get("valor_original"), "valor_numeric": numeric_value, "unitat": record.get("unitat"),
                "origen_valor": value_origin, "quantitat": record.get("quantitat"), "unitat_quantitat": record.get("unitat_quantitat"),
                "preu_unitari": record.get("preu_unitari"), "unitat_preu": record.get("unitat_preu"),
                "dies": record.get("dies"), "divisor_temporal": record.get("divisor_temporal"), "unitat_divisor": record.get("unitat_divisor"),
                "base_imposable": record.get("base_imposable"), "percentatge_iva": record.get("percentatge_iva"),
                "percentatge_impost_electric": record.get("percentatge_impost_electric"), "import_calculat_eur": derived_value,
                "procedencia_extraccio": record.get("procedencia_extraccio"), "estat_extraccio": record.get("estat_extraccio"),
                "ambiguitat_efectiva": ambiguous, "estat_validacio_aritmetica": record.get("estat_validacio_aritmetica"),
                "estat_valor": "ambiguu" if ambiguous else record.get("estat_valor"),
                "motiu_absencia": record.get("motiu_absencia"), "origen_seccio": record.get("origen_seccio"),
                "estat_condicional": conditional_state, "evidencia_condicional": conditional_evidence,
                "estat_documental_component": estat_documental_component(
                    {**record, "estat_condicional": conditional_state, "evidencia_condicional": conditional_evidence},
                    doc, name, ambiguous=ambiguous,
                ),
                "classe_economica": record.get("classe_economica"),
                "evidencia_classe_economica": record.get("evidencia_classe_economica"),
                "components_repetits_ambigus": doc.get("components_repetits_ambigus"),
                "components_energia_superposats_ambigus": doc.get("components_energia_superposats_ambigus"),
                "estat_superposicio_energia": "revisio_solapament" if doc.get("components_energia_superposats_ambigus") else "sense_solapament_detectat",
            }
            basic_numeric = any(_finite_value(record.get(field)) for field in ("valor_numeric", "quantitat", "preu_unitari", "base_imposable", "import_calculat_eur"))
            documentary_ok = record.get("estat_extraccio") == "extret" and basic_numeric and not ambiguous and not excluded
            overlap = _safe_positive_count(doc.get("components_energia_superposats_ambigus")) and _component_use_family(name)[2]
            diagnostic_row["motiu_aptitud_documental"] = (
                "duplicat_exclos" if excluded else "ambiguitat_documental" if ambiguous
                else "pendent_solapament_energetic_documental" if overlap
                else "valor_documental_identificat_sense_ambiguitat" if documentary_ok
                else "valor_o_component_no_identificat"
            )
            _, _, physical_candidate = _component_use_family(name)
            if not physical_candidate:
                diagnostic_row["aptitud_fisica"] = "no_aplicable"
            elif (str(doc.get("naturalesa_documental") or "").casefold() in {"rectificativa", "abonament", "abono"}
                  or any(token in str(doc.get("causa_documental") or "").casefold()
                         for token in ("regularitz", "regulariz", "abon", "rectific", "credit", "crèdit", "devoluc"))):
                diagnostic_row["aptitud_fisica"] = "no_apte_naturalesa_no_ordinaria"
            elif name in {"consum_fisic_kwh", "consum_fisic_m3"} and documentary_ok:
                diagnostic_row["aptitud_fisica"] = "pendent_enllac_consum_normalitzat_i_interval"
            else:
                diagnostic_row["aptitud_fisica"] = "no_apte_quantitat_tarifaria_no_consum_fisic"
            for use in MAS09_USES:
                diagnostic_row[f"aptitud_{use}"] = _mas09_status(record, doc, use, applicable=applicable, duplicated=excluded)
            rows.append(diagnostic_row)
        # La validació del total és documental i no es replica com si fos un component.
        total_record = {"component": "__total_factura__", "estat_extraccio": "extret" if doc.get("estat_total_documental") == "identificat" else "absent", "valor_numeric": doc.get("total_documental_eur")}
        total_ambiguous = _safe_positive_count(doc.get("totals_ambigus"))
        total_reason = (
            "ambiguitat_documental" if total_ambiguous else
            "valor_documental_identificat_sense_ambiguitat" if total_record["estat_extraccio"] == "extret" else
            "total_documental_no_identificat"
        )
        total_row = {**{field: doc.get(field) for field in ("document_id", "hash_pdf", "servei", "companyia", "comercialitzadora_emissora", "plantilla_id", "naturalesa_documental", "causa_documental", "components_obligatoris_contracte", "components_condicionals_contracte", "mostra_temporal", "data_emissio", "origen_data_emissio", "estat_total_documental", "completesa_monetaria")},
                     "regim_tarifari": "PVPC" if doc.get("plantilla_id") == "plantilla-energia-xxi-pvpc" else "Tempo Happy" if doc.get("plantilla_id") == "plantilla-endesa-tempo-happy" else "no_identificat",
                     "component": "__total_factura__", "scope_fila": "document_total", "valor_numeric": doc.get("total_documental_eur"), "origen_valor": "literal_documental" if doc.get("estat_total_documental") == "identificat" else "no_identificat", "estat_extraccio": total_record["estat_extraccio"],
                     "component_predictiu": "reconstruccio_factura", "tipus_disponibilitat": "desconeguda_historica", "proxy_disponibilitat_temporal": "no_aplicat",
                     "aptitud_temporal": "pendent_disponibilitat_historica_no_acreditada" if doc.get("mostra_temporal") == SAMPLE_DEVELOPMENT else doc.get("mostra_temporal"),
                     "duplicat_exclos": False, "motiu_aptitud_documental": total_reason, "aptitud_fisica": "no_aplicable"}
        for use in MAS09_USES:
            total_row[f"aptitud_{use}"] = _mas09_status(total_record, doc, use, applicable=use == "validacio_import_final", duplicated=False)
        rows.append(total_row)
    # Els PDFs idèntics es conserven al diagnòstic com a exclosos, sense tornar a comptar el document canònic.
    if isinstance(inventory, pd.DataFrame) and not inventory.empty:
        duplicates = inventory.loc[inventory.get("duplicat", pd.Series(False, index=inventory.index)).fillna(False)]
        for _, duplicate in duplicates.iterrows():
            rows.append({"document_id": duplicate.get("document_id"), "hash_pdf": duplicate.get("hash_pdf"),
                         "component": "__document_duplicat__", "scope_fila": "fitxer_duplicat_conservat",
                         "duplicat_exclos": True, "mostra_temporal": duplicate.get("mostra_temporal"),
                         "aptitud_temporal": "no_aplicable_document_duplicat", "motiu_aptitud_documental": "duplicat_conservat_i_exclos",
                         "aptitud_fisica": "no_aplicable", **{f"aptitud_{use}": "exclos_duplicat" for use in MAS09_USES}})
    mas09 = pd.DataFrame(rows)
    for column in mas09_columns:
        if column not in mas09.columns:
            mas09[column] = None
    mas09 = mas09[mas09_columns]
    if mas09.empty:
        return mas09, pd.DataFrame(columns=["servei", "regim_tarifari", "component", "mostra_temporal", "us_predictiu"])
    # Una fila per (document, component, ús) al denominador documental; els trams es compten a part.
    aggregate_rows = []
    group_fields = ["servei", "regim_tarifari", "component", "component_predictiu", "mostra_temporal"]
    duplicate_counts = (
        inventory.loc[inventory.get("duplicat", pd.Series(False, index=inventory.index)).fillna(False)]
        .groupby("document_id", dropna=True).size().to_dict()
        if isinstance(inventory, pd.DataFrame) and not inventory.empty and "document_id" in inventory
        else {}
    )
    for keys, group in mas09.groupby(group_fields, dropna=False, sort=True):
        state_counts = group.groupby("estat_documental_component")["document_id"].nunique().to_dict()
        for use in MAS09_USES:
            applicable = group.loc[~group[f"aptitud_{use}"].eq("no_aplicable") & ~group[f"aptitud_{use}"].eq("exclos_duplicat")]
            if applicable.empty:
                continue
            unique_doc = applicable.groupby("document_id", dropna=True).agg(
                component_extret=("estat_extraccio", lambda values: bool(values.eq("extret").any())),
                aptitud_us=(f"aptitud_{use}", lambda values: bool(values.eq("apte_documentalment").any())),
                aptitud_documental=("motiu_aptitud_documental", lambda values: bool(values.eq("valor_documental_identificat_sense_ambiguitat").any())),
                aptitud_temporal=("aptitud_temporal", lambda values: bool(values.eq("apte_temporalment").any())),
                disponibilitat_documentada=("tipus_disponibilitat", lambda values: bool(values.eq("acreditada").any())),
                aptitud_fisica=("aptitud_fisica", lambda values: bool(values.eq("apte_fisicament").any())),
                revisio=("motiu_aptitud_documental", lambda values: bool(values.ne("valor_documental_identificat_sense_ambiguitat").any())),
            ).reset_index()
            observed_tranches = applicable.loc[applicable["tram_id"].notna()]
            statuses = applicable[f"aptitud_{use}"]
            document_count = int(unique_doc["document_id"].nunique())
            same_stratum = mas09.loc[
                mas09["servei"].eq(keys[0])
                & mas09["regim_tarifari"].eq(keys[1])
                & mas09["mostra_temporal"].eq(keys[4])
                & mas09["scope_fila"].ne("fitxer_duplicat_conservat")
            ]
            total_docs_in_stratum = int(same_stratum["document_id"].nunique())
            nature_values = same_stratum.get("naturalesa_documental", pd.Series(index=same_stratum.index, dtype="object")).astype("string").str.casefold()
            cause_values = same_stratum.get("causa_documental", pd.Series(index=same_stratum.index, dtype="object")).astype("string").str.casefold()
            ordinary_cause = ~cause_values.str.contains(
                r"regularitz|regulariz|abon|rectific|credit|crèdit|devoluc", regex=True, na=False
            )
            ordinary_docs = set(same_stratum.loc[nature_values.isin({"ordinaria", "ordinari", "factura_ordinaria"})
                                                 & ordinary_cause, "document_id"].dropna())
            all_tranche_docs = set()
            any_tranche_docs = set()
            sufficient_tariff_docs = set()
            sufficient_cost_docs = set()
            tranche_denominator = 0
            for document_id, doc_rows in applicable.groupby("document_id", dropna=True, sort=False):
                status_rows = doc_rows[f"aptitud_{use}"].astype("string")
                if status_rows.eq("apte_documentalment").any():
                    any_tranche_docs.add(document_id)
                tranche_ids = doc_rows.get("tram_id", pd.Series(index=doc_rows.index, dtype="object")).dropna().astype(str).unique()
                tranche_denominator += max(1, len(tranche_ids))
                # Cada registre de tram/component és exigible; un component absent
                # o ambigu impedeix declarar tots els trams d'aquest component aptes.
                if len(doc_rows) and status_rows.eq("apte_documentalment").all():
                    all_tranche_docs.add(document_id)
                if len(doc_rows) and doc_rows.apply(
                    lambda row: _finite_value(row.get("preu_unitari")) is not None
                    and pd.notna(row.get("unitat_preu")), axis=1
                ).all():
                    sufficient_tariff_docs.add(document_id)
                if use == "estimacio_tarifa":
                    cost_ok = doc_rows.apply(lambda row: _finite_value(row.get("preu_unitari")) is not None
                                              and pd.notna(row.get("unitat_preu")), axis=1)
                elif use == "cost_fix":
                    cost_ok = doc_rows.apply(lambda row:
                        _finite_value(row.get("preu_unitari")) is not None
                        and pd.notna(row.get("unitat_preu"))
                        and _finite_value(row.get("quantitat")) is not None
                        and pd.notna(row.get("unitat_quantitat"))
                        and (_finite_value(row.get("dies")) is not None
                             or (_finite_value(row.get("divisor_temporal")) is not None
                                 and _finite_value(row.get("divisor_temporal")) > 0)), axis=1)
                elif use == "cost_variable":
                    cost_ok = doc_rows.apply(lambda row:
                        _finite_value(row.get("preu_unitari")) is not None
                        and pd.notna(row.get("unitat_preu"))
                        and _finite_value(row.get("quantitat")) is not None
                        and pd.notna(row.get("unitat_quantitat")), axis=1)
                else:
                    cost_ok = status_rows.eq("apte_documentalment")
                if len(cost_ok) and bool(cost_ok.all()):
                    sufficient_cost_docs.add(document_id)
            if use == "estimacio_tarifa":
                parameter_ok = applicable.apply(lambda row: _finite_value(row.get("preu_unitari")) and pd.notna(row.get("unitat_preu")), axis=1)
            elif use == "estimacio_consum_fisic":
                parameter_ok = applicable.apply(lambda row: _finite_value(row.get("quantitat")) and pd.notna(row.get("unitat_quantitat")), axis=1)
            elif use in {"cost_fix", "cost_variable"}:
                parameter_ok = applicable["valor_numeric"].map(_finite_value)
            else:
                parameter_ok = applicable[f"aptitud_{use}"].eq("apte_documentalment")
            parameter_doc_ids = set(applicable.loc[parameter_ok, "document_id"].dropna())
            duplicate_count = sum(int(duplicate_counts.get(document_id, 0)) for document_id in unique_doc["document_id"].dropna().unique())
            tranche_count = int(observed_tranches[["document_id", "tram_id"]].drop_duplicates().shape[0])
            usable_tranches = int(applicable.loc[applicable[f"aptitud_{use}"].eq("apte_documentalment")]
                                  .dropna(subset=["tram_id"])[["document_id", "tram_id"]].drop_duplicates().shape[0])
            documentary_count = int(unique_doc["aptitud_documental"].sum())
            temporal_count = int(unique_doc["aptitud_temporal"].sum())
            use_documentary_count = int(unique_doc["aptitud_us"].sum())
            strict_use_count = int(unique_doc.loc[unique_doc["aptitud_us"] & unique_doc["aptitud_temporal"], "document_id"].nunique())
            aggregate_rows.append({
                **dict(zip(group_fields, keys)), "us_predictiu": use,
                "documents_absencia_observada_mostra": state_counts.get("absencia_observada", 0),
                "documents_absencia_indeterminada_mostra": state_counts.get("absencia_indeterminada", 0),
                "documents_totals_mostra_servei_regim": total_docs_in_stratum,
                "documents_denominador_naturalesa_ordinaria": len(ordinary_docs),
                "documents_denominador_component_aplicable": document_count,
                "documents_almenys_un_tram_apte": len(any_tranche_docs),
                "documents_tots_trams_component_aptes": len(all_tranche_docs),
                "trams_denominador_exigibles_component": tranche_denominator,
                "documents_component_extret": int(unique_doc["component_extret"].sum()),
                "documents_parametres_suficients": len(parameter_doc_ids),
                "documents_parametres_suficients_per_estimar_tarifa": len(sufficient_tariff_docs),
                "documents_parametres_suficients_per_cost_prospectiu": len(sufficient_cost_docs),
                "documents_aptitud_us_documental": use_documentary_count,
                "documents_aptitud_documental": documentary_count,
                "documents_disponibilitat_documentada": int(unique_doc["disponibilitat_documentada"].sum()),
                "documents_aptitud_temporal_acreditada": int(unique_doc["aptitud_temporal"].sum()),
                "documents_aptitud_predictiva_temporal_confirmada": strict_use_count,
                 "documents_aptitud_fisica_acreditada": int(unique_doc["aptitud_fisica"].sum()),
                 "documents_aptitud_fisica_pendent": int(applicable.loc[applicable["aptitud_fisica"].str.startswith("pendent", na=False), "document_id"].nunique()) if "aptitud_fisica" in applicable else 0,
                "documents_revisio": int(unique_doc["revisio"].sum()),
                "documents_exclosos_per_duplicacio_denominador_separat": duplicate_count,
                "documents_denominador_temporal": document_count,
                "trams_denominador_amb_tram_id": tranche_count,
                "trams_aptitud_us_documental": usable_tranches,
                "cobertura_aptitud_documental_pct": 100 * documentary_count / document_count if document_count else None,
                "cobertura_aptitud_temporal_pct": 100 * temporal_count / document_count if document_count else None,
                "cobertura_aptitud_us_documental_pct": 100 * use_documentary_count / document_count if document_count else None,
                "cobertura_aptitud_predictiva_temporal_confirmada_pct": 100 * strict_use_count / document_count if document_count else None,
                "cobertura_trams_aptitud_us_pct": 100 * usable_tranches / tranche_count if tranche_count else None,
                "files_component_tram": int(len(applicable)),
                "estatus_observats": "; ".join(sorted(statuses.astype(str).unique())),
                "motius_i_estats_documentals": "; ".join(sorted(applicable["motiu_aptitud_documental"].dropna().astype(str).unique())),
                "aptitud_temporal_historica": "no_acreditada" if int(unique_doc["aptitud_temporal"].sum()) == 0 else "data_documentada_sense_origen_temporal",
                "aptitud_fisica": "pendent_enllac_consum_normalitzat" if use == "estimacio_consum_fisic" else "no_aplicable_a_aquest_us",
            })
    return mas09, pd.DataFrame(aggregate_rows)


def _build_tables(inventory, documents, components, errors, sign_df):
    documents = documents.copy()
    for column in (
        "mostra_temporal", "servei", "plantilla_id", "naturalesa_documental",
        "estat_total_documental", "total_documental_eur",
        "residual_documental_menys_components_eur", "coincidencia_monetaria",
        "completesa_components_exigibles", "completesa_monetaria",
        "completesa_parametres_model", "aptitud_potencial_modelitzacio",
        "components_obligatoris_contracte", "components_condicionals_contracte",
        "components_ambigus_contracte", "components_condicionals_pendents",
        "parametres_model_absents",
    ):
        if column not in documents.columns:
            documents[column] = None
    categories = [SAMPLE_DEVELOPMENT, SAMPLE_RESERVED, SAMPLE_POST, SAMPLE_UNKNOWN]
    mas01 = []
    for category in categories:
        files = inventory.loc[inventory.get("mostra_temporal", pd.Series(index=inventory.index, dtype="object")).eq(category)] if not inventory.empty else inventory
        uniques = documents.loc[documents.get("mostra_temporal", pd.Series(index=documents.index, dtype="object")).eq(category)] if not documents.empty else documents
        error_count = int(files.get("estat_processament", pd.Series(dtype="object")).eq("error").sum()) if not files.empty else 0
        mas01.append({"mostra_temporal": category, "fitxers_carregats": len(files),
                      "documents_unics_processats": len(uniques),
                      "documents_unics_amb_total": int(uniques.get("estat_total_documental", pd.Series(dtype="object")).eq("identificat").sum()) if not uniques.empty else 0,
                      "fitxers_duplicats": int(files.get("duplicat", pd.Series(dtype=bool)).fillna(False).sum()) if not files.empty else 0,
                      "errors": error_count,
                      "cobertura_total_pct": 100 * int(uniques.get("estat_total_documental", pd.Series(dtype="object")).eq("identificat").sum()) / len(uniques) if len(uniques) else None})
    mas01.append({"mostra_temporal": "TOTAL", "fitxers_carregats": len(inventory),
                  "documents_unics_processats": len(documents),
                  "documents_unics_amb_total": int(documents.get("estat_total_documental", pd.Series(dtype="object")).eq("identificat").sum()) if not documents.empty else 0,
                  "fitxers_duplicats": int(inventory.get("duplicat", pd.Series(dtype=bool)).fillna(False).sum()) if not inventory.empty else 0,
                  "errors": len(errors),
                  "cobertura_total_pct": 100 * int(documents.get("estat_total_documental", pd.Series(dtype="object")).eq("identificat").sum()) / len(documents) if len(documents) else None})
    mas02 = documents.copy()
    if not mas02.empty:
        mas02["residual_abs_eur"] = pd.to_numeric(mas02["residual_documental_menys_components_eur"], errors="coerce").abs()
    mas03 = (documents.groupby(["mostra_temporal", "servei", "plantilla_id", "naturalesa_documental"], dropna=False)
             .agg(documents_unics=("document_id", "nunique"), totals_identificats=("estat_total_documental", lambda s: int(s.eq("identificat").sum())),
                  coincidencies_monetaries=("coincidencia_monetaria", lambda s: int(s.eq("coincideix").sum())),
                  reconstruccions_completes=("completesa_monetaria", lambda s: int(s.eq("completa_per_contracte").sum())),
                  totals_documentals_eur=("total_documental_eur", lambda s: pd.to_numeric(s, errors="coerce").sum(min_count=1)),
                  residual_abs_eur=("residual_documental_menys_components_eur", lambda s: pd.to_numeric(s, errors="coerce").abs().sum(min_count=1)))
             .reset_index() if not documents.empty else pd.DataFrame())
    if not mas03.empty:
        for field, numerator in (
            ("cobertura_total_identificat_pct", "totals_identificats"),
            ("cobertura_coincidencia_monetaria_pct", "coincidencies_monetaries"),
            ("cobertura_reconstruccio_completa_pct", "reconstruccions_completes"),
        ):
            denominator = mas03["documents_unics"].where(mas03["documents_unics"].ne(0))
            mas03[field] = 100 * mas03[numerator] / denominator
    mas04_items = []
    for _, doc in documents.iterrows():
        residual = pd.to_numeric(pd.Series([doc.get("residual_documental_menys_components_eur")]), errors="coerce").iloc[0]
        if pd.notna(residual) and abs(residual) > 0.005:
            mas04_items.append({"causa": "diferencia_reconstruccio_monetaria", "document_id": doc["document_id"],
                                "categoria_magnitud": "residual_documental_unic", "magnitud_abs_eur": abs(float(residual)),
                                "additiva_entre_documents": True})
        if doc.get("estat_total_documental") != "identificat":
            mas04_items.append({"causa": f"total_{doc.get('estat_total_documental')}", "document_id": doc["document_id"],
                                "categoria_magnitud": "sense_magnitud_monetaria", "magnitud_abs_eur": None,
                                "additiva_entre_documents": False})
        if doc.get("completesa_monetaria") not in {"completa_per_contracte", None}:
            mas04_items.append({"causa": f"completesa_{doc.get('completesa_monetaria')}", "document_id": doc["document_id"],
                                "categoria_magnitud": "condicio_contractual_no_additiva", "magnitud_abs_eur": None,
                                "additiva_entre_documents": False})
        for field in doc.get("parametres_model_absents", ()) or ():
            mas04_items.append({"causa": f"parametre_absent:{field}", "document_id": doc["document_id"],
                                "categoria_magnitud": "sense_magnitud_monetaria", "magnitud_abs_eur": None,
                                "additiva_entre_documents": False})
        for component in doc.get("components_absents_contracte", ()) or ():
            mas04_items.append({"causa": f"component_absent:{component}", "document_id": doc["document_id"],
                                "categoria_magnitud": "sense_magnitud_monetaria", "magnitud_abs_eur": None,
                                "additiva_entre_documents": False})
        for component in doc.get("components_ambigus_contracte", ()) or ():
            mas04_items.append({"causa": f"component_ambigu:{component}", "document_id": doc["document_id"],
                                "categoria_magnitud": "sense_magnitud_monetaria", "magnitud_abs_eur": None,
                                "additiva_entre_documents": False})
        for component in doc.get("components_condicionals_pendents", ()) or ():
            mas04_items.append({"causa": f"condicional_pendent:{component}", "document_id": doc["document_id"],
                                "categoria_magnitud": "condicio_contractual_no_additiva", "magnitud_abs_eur": None,
                                "additiva_entre_documents": False})
    for _, row in components.loc[components.get("estat_validacio_aritmetica", pd.Series(index=components.index, dtype="object")).eq("diferencia_revisable")].iterrows() if not components.empty else []:
        diff = pd.to_numeric(pd.Series([row.get("diferencia_calculada_eur")]), errors="coerce").iloc[0]
        mas04_items.append({"causa": "formula_aritmetica_diferent_a_import_documental", "document_id": row["document_id"],
                            "categoria_magnitud": "diferencia_formula_no_additiva_amb_residual", "magnitud_abs_eur": abs(float(diff)) if pd.notna(diff) else None,
                            "additiva_entre_documents": False})
    for _, error in errors.iterrows():
        mas04_items.append({"causa": f"error_processament:{error['tipus_error']}", "document_id": error["document_id"],
                            "categoria_magnitud": "sense_magnitud_monetaria", "magnitud_abs_eur": None,
                            "additiva_entre_documents": False})
    mas04_raw = pd.DataFrame(mas04_items, columns=["causa", "document_id", "categoria_magnitud", "magnitud_abs_eur", "additiva_entre_documents"])
    mas04 = (mas04_raw.groupby("causa", dropna=False)
             .agg(incidencies=("document_id", "size"), documents_afectats=("document_id", "nunique"),
                  categoria_magnitud=("categoria_magnitud", "first"),
                  magnitud_abs_eur=("magnitud_abs_eur", lambda s: pd.to_numeric(s, errors="coerce").sum(min_count=1)),
                  additiva_entre_documents=("additiva_entre_documents", "all"))
             .reset_index() if not mas04_raw.empty else mas04_raw)
    loaded_ids = (
        inventory.loc[~inventory.get("duplicat", pd.Series(False, index=inventory.index)).fillna(False), "document_id"]
        if not inventory.empty and "document_id" in inventory.columns else pd.Series(dtype="object")
    )
    loaded_unique_count = loaded_ids.dropna().nunique()
    processed_count = documents.get("document_id", pd.Series(dtype="object")).nunique()
    if not mas04.empty:
        mas04["documents_carregats_denominador"] = loaded_unique_count
        mas04["documents_processats_denominador"] = processed_count
        mas04["denominador_percentatge"] = mas04.apply(
            lambda row: "documents_carregats" if str(row["causa"]).startswith("error_processament:")
            else "documents_processats", axis=1,
        )
        mas04["percentatge_documents_afectats"] = mas04.apply(
            lambda row: (
                100 * row["documents_afectats"] /
                (loaded_unique_count if row["denominador_percentatge"] == "documents_carregats" else processed_count)
            ) if (loaded_unique_count if row["denominador_percentatge"] == "documents_carregats" else processed_count) else None,
            axis=1,
        )
        # El total barreja errors de càrrega i incidències de documents processats;
        # no hi ha un únic denominador semànticament correcte.
        mas04 = pd.concat([pd.DataFrame([{
            "causa": "TOTAL", "incidencies": len(mas04_raw),
            "documents_afectats": mas04_raw["document_id"].nunique(),
            "categoria_magnitud": "categories_no_additives",
            "magnitud_abs_eur": None,
            "additiva_entre_documents": False,
            "residual_documental_abs_unic_eur": pd.to_numeric(
                documents["residual_documental_menys_components_eur"], errors="coerce"
            ).abs().sum(min_count=1),
            "magnitud_formules_no_additiva_eur": pd.to_numeric(
                mas04_raw.loc[mas04_raw["categoria_magnitud"].eq("diferencia_formula_no_additiva_amb_residual"), "magnitud_abs_eur"],
                errors="coerce",
            ).sum(min_count=1),
            "documents_carregats_denominador": loaded_unique_count,
            "documents_processats_denominador": processed_count,
            "denominador_percentatge": "no_aplicable_total_heterogeni",
            "percentatge_documents_afectats": None,
        }]), mas04], ignore_index=True, sort=False)
    else:
        mas04 = pd.DataFrame([{
            "causa": "TOTAL", "incidencies": 0, "documents_afectats": 0,
            "categoria_magnitud": "categories_no_additives", "magnitud_abs_eur": None,
            "additiva_entre_documents": False, "residual_documental_abs_unic_eur": None,
            "magnitud_formules_no_additiva_eur": None,
            "documents_carregats_denominador": loaded_unique_count,
            "documents_processats_denominador": processed_count,
            "denominador_percentatge": "documents_processats",
            "percentatge_documents_afectats": None,
        }])
    parameter_fields = (
        "quantitat", "preu_unitari", "dies", "divisor_temporal", "factor_multiplicatiu",
        "import_calculat_eur",
    )
    fiscal_parameters_by_component = {
        "impost_electric": ("base_imposable", "percentatge_impost_electric"),
        "iva": ("base_imposable", "percentatge_iva"),
    }
    mas05_rows = []
    if not documents.empty and not components.empty:
        for (sample, service, template, nature), doc_group in documents.groupby(
            ["mostra_temporal", "servei", "plantilla_id", "naturalesa_documental"], dropna=False
        ):
            ids = set(doc_group["document_id"].dropna())
            component_group = components.loc[
                components["document_id"].isin(ids)
                & components["component"].notna()
            ]
            required_by_doc = {
                row["document_id"]: set(row.get("components_obligatoris_contracte", ()) or ())
                for _, row in doc_group.iterrows()
            }
            conditional_by_doc = {}
            for _, row in doc_group.iterrows():
                raw_states = row.get("components_condicionals_estat", ()) or ()
                conditional_by_doc[row["document_id"]] = dict(raw_states) if isinstance(raw_states, (list, tuple)) else {}
            if "rol_valor" in component_group:
                names = set(component_group.loc[
                    component_group["rol_valor"].isin({"component", "quantitat"}), "component"
                ].dropna().astype(str))
            else:
                names = set(component_group["component"].dropna().astype(str))
            for row in doc_group.itertuples(index=False):
                names.update(getattr(row, "components_obligatoris_contracte", ()) or ())
                names.update(getattr(row, "components_condicionals_contracte", ()) or ())
            for component_name in sorted(names):
                part = component_group.loc[component_group["component"].eq(component_name)]
                extracted_ids = set(part.loc[part["estat_extraccio"].eq("extret"), "document_id"].dropna())
                applicable_ids = {
                    doc_id for doc_id in ids
                    if component_name in required_by_doc.get(doc_id, set())
                    or conditional_by_doc.get(doc_id, {}).get(component_name) == "activat"
                }
                indeterminate_ids = {
                    doc_id for doc_id in ids
                    if conditional_by_doc.get(doc_id, {}).get(component_name) == "indeterminat"
                }
                for field in parameter_fields + fiscal_parameters_by_component.get(component_name, ()):
                    available_ids = set()
                    if field in {"base_imposable", "percentatge_iva", "percentatge_impost_electric"}:
                        parameter_rows = component_group.loc[
                            component_group["component"].eq(field)
                            & component_group["estat_extraccio"].eq("extret")
                            & component_group["valor_numeric"].notna()
                        ]
                        for doc_id in applicable_ids:
                            charge_rows = part.loc[
                                part["document_id"].eq(doc_id) & part["estat_extraccio"].eq("extret")
                            ]
                            candidate_rows = parameter_rows.loc[parameter_rows["document_id"].eq(doc_id)]
                            if charge_rows.empty or candidate_rows.empty:
                                continue
                            charge_tranches = set(charge_rows.get("tram_id", pd.Series(dtype="object")).dropna())
                            parameter_tranches = set(candidate_rows.get("tram_id", pd.Series(dtype="object")).dropna())
                            if charge_tranches and parameter_tranches:
                                if charge_tranches.intersection(parameter_tranches):
                                    available_ids.add(doc_id)
                            elif len(charge_rows) == 1 and len(candidate_rows) == 1:
                                # Compatibilitat conservadora amb exports antics:
                                # només s'enllaça si la relació és unívoca al document.
                                available_ids.add(doc_id)
                    elif field in part.columns:
                        parameter_rows = part.loc[
                            part["estat_extraccio"].eq("extret") & part[field].notna()
                        ]
                        available_ids = set(parameter_rows["document_id"].dropna())
                    applicable_available = available_ids & applicable_ids
                    mas05_rows.append({
                        "mostra_temporal": sample, "servei": service, "plantilla_id": template,
                        "naturalesa_documental": nature, "component": component_name, "parametre": field,
                        "documents_plantilla": len(ids),
                        "documents_component_exigible": len(applicable_ids),
                        "documents_condicional_indeterminat": len(indeterminate_ids),
                        "documents_component_extret": len(extracted_ids),
                        "documents_amb_parametre": len(applicable_available),
                        "cobertura_component_extret_pct": 100 * len(extracted_ids & applicable_ids) / len(applicable_ids) if applicable_ids else None,
                        "cobertura_parametre_pct": 100 * len(applicable_available) / len(applicable_ids) if applicable_ids else None,
                    })
    mas05 = pd.DataFrame(mas05_rows)
    if not components.empty:
        arithmetic_applicable = components["estat_validacio_aritmetica"].isin(
            ["coherent_a_centim", "diferencia_revisable"]
        )
        arithmetic_rows = components.loc[arithmetic_applicable]
        discrepancies = arithmetic_rows.loc[
            arithmetic_rows["estat_validacio_aritmetica"].eq("diferencia_revisable")
        ]
        detail_columns = [column for column in (
            "document_id", "hash_pdf", "companyia", "servei", "plantilla_id", "data_emissio",
            "component", "linia_origen", "tram_id", "valor_numeric", "unitat",
            "import_calculat_eur", "diferencia_calculada_eur", "estat_validacio_aritmetica",
        ) if column in components]
        mas06_details = discrepancies[detail_columns].copy()
        differences = pd.to_numeric(mas06_details.get("diferencia_calculada_eur"), errors="coerce")
        mas06_summary = pd.DataFrame([{
            "tipus_registre": "resum",
            "components_aritmetica_avaluable": len(arithmetic_rows),
            "components_amb_diferencia_revisable": len(mas06_details),
            "percentatge_diferencies": 100 * len(mas06_details) / len(arithmetic_rows) if len(arithmetic_rows) else None,
            "magnitud_abs_diferencies_eur": differences.abs().sum(min_count=1),
        }])
        mas06_details.insert(0, "tipus_registre", "detall")
        mas06 = pd.concat([mas06_summary, mas06_details], ignore_index=True, sort=False)
    else:
        mas06 = pd.DataFrame([{
            "tipus_registre": "resum", "components_aritmetica_avaluable": 0,
            "components_amb_diferencia_revisable": 0, "percentatge_diferencies": None,
            "magnitud_abs_diferencies_eur": None,
        }])
    mas07 = pd.concat([errors.assign(estat_processament="error"),
                       inventory.loc[inventory.get("duplicat", pd.Series(index=inventory.index, dtype=bool)).eq(True)].assign(estat_processament="duplicat_conservat")],
                      ignore_index=True, sort=False) if not inventory.empty else errors.copy()
    error_count = int(inventory.get("estat_processament", pd.Series(dtype="object")).eq("error").sum()) if not inventory.empty else 0
    mas07 = pd.concat([pd.DataFrame([{
        "tipus_registre": "resum", "fitxers_total_denominador": len(inventory),
        "errors_processament": error_count,
        "percentatge_errors": 100 * error_count / len(inventory) if len(inventory) else None,
        "duplicats_conservats": int(inventory.get("duplicat", pd.Series(dtype=bool)).fillna(False).sum()) if not inventory.empty else 0,
    }]), mas07.assign(tipus_registre="detall")], ignore_index=True, sort=False)
    dev_docs = documents.loc[documents.get("mostra_temporal", pd.Series(dtype="object")).eq(SAMPLE_DEVELOPMENT)] if not documents.empty else documents
    dev_ids = set(dev_docs.get("document_id", pd.Series(dtype="object")).dropna())
    mas08_rows = []
    for _, issue in mas04_raw.loc[mas04_raw.get("document_id", pd.Series(dtype="object")).isin(dev_ids)].iterrows() if not mas04_raw.empty else []:
        cause = str(issue["causa"])
        impact = (
            "validacio_aritmetica" if cause.startswith("formula_aritmetica") else
            "residual_monetari_documental" if cause == "diferencia_reconstruccio_monetaria" else
            "total_documental_no_identificat" if cause.startswith("total_") else
            "completesa_contractual" if cause.startswith("completesa_") else
            "parametres_modelitzacio" if cause.startswith("parametre_absent:") else
            "component_absent_o_ambigu" if cause.startswith(("component_absent:", "component_ambigu:")) else
            "condicional_documental_pendent" if cause.startswith("condicional_pendent:") else
            "error_processament"
        )
        doc_rows = dev_docs.loc[dev_docs["document_id"].eq(issue["document_id"])]
        if doc_rows.empty:
            continue
        doc = doc_rows.iloc[0]
        mas08_rows.append({
            "document_id": doc["document_id"], "hash_pdf": doc.get("hash_pdf"),
            "mostra_temporal": doc.get("mostra_temporal"), "servei": doc.get("servei"),
            "plantilla_id": doc.get("plantilla_id"), "naturalesa_documental": doc.get("naturalesa_documental"),
            "data_emissio": doc.get("data_emissio"), "causa": cause, "impacte": impact,
            "estat_total_documental": doc.get("estat_total_documental"),
            "total_documental_eur": doc.get("total_documental_eur"),
            "residual_documental_menys_components_eur": doc.get("residual_documental_menys_components_eur"),
            "coincidencia_monetaria": doc.get("coincidencia_monetaria"),
            "completesa_components_exigibles": doc.get("completesa_components_exigibles"),
            "completesa_monetaria": doc.get("completesa_monetaria"),
            "completesa_parametres_model": doc.get("completesa_parametres_model"),
            "aptitud_potencial_modelitzacio": doc.get("aptitud_potencial_modelitzacio"),
            "aptitud_temporal_estudi": doc.get("aptitud_temporal_estudi"),
            "components_amb_quantitat_fisica": doc.get("components_amb_quantitat_fisica"),
            "aptitud_fisica_documental": doc.get("aptitud_fisica_documental"),
            "magnitud_abs_eur": issue.get("magnitud_abs_eur"),
        })
    mas08 = pd.DataFrame(mas08_rows)
    sign02 = sign_df.loc[sign_df.get("impacte_potencial_conciliacio", pd.Series(index=sign_df.index, dtype="object")).eq("canvi_de_signe_revisar_candidates")].copy() if not sign_df.empty else pd.DataFrame()
    sign03 = sign_df.loc[~sign_df.get("comparable_estrategies", pd.Series(index=sign_df.index, dtype=bool)).fillna(False)].copy() if not sign_df.empty else pd.DataFrame()
    sign01 = pd.DataFrame([{
        "documents_comparats": int(sign_df.get("comparable_estrategies", pd.Series(dtype=bool)).fillna(False).sum()) if not sign_df.empty else 0,
        "documents_auditats_denominador": len(sign_df),
        "cobertura_comparable_pct": 100 * int(sign_df.get("comparable_estrategies", pd.Series(dtype=bool)).fillna(False).sum()) / len(sign_df) if len(sign_df) else None,
        "documents_no_comparables": len(sign03),
        "documents_amb_canvi_de_signe": len(sign02),
        "canvis_signe_pct_documents_auditats": 100 * len(sign02) / len(sign_df) if len(sign_df) else None,
        "documents_amb_import_historic_univoc": int(sign_df.get("estat_import_historic", pd.Series(dtype="object")).eq("coincidencia_univoca").sum()) if not sign_df.empty else 0,
        "advertiment": "No acredita pagaments bancaris ni equivalència amb imports històrics sense correspondència unívoca per hash.",
    }])
    focused_rows = []
    for document_id in FOCUSED_SIGN_DOCUMENT_IDS:
        found = sign_df.loc[sign_df["document_id"].eq(document_id)] if not sign_df.empty and "document_id" in sign_df.columns else pd.DataFrame()
        inventory_match = inventory.loc[inventory.get("document_id", pd.Series(index=inventory.index, dtype="object")).eq(document_id)] if not inventory.empty else pd.DataFrame()
        error_match = errors.loc[errors.get("document_id", pd.Series(index=errors.index, dtype="object")).eq(document_id)] if not errors.empty else pd.DataFrame()
        if not inventory_match.empty and not error_match.empty:
            error = error_match.iloc[0].to_dict()
            focused_rows.append({
                "document_id": document_id, "estat_document": "carregat_amb_error",
                "tipus_error": error.get("tipus_error"), "fase_processament": error.get("fase_processament"),
                "modul_error": error.get("modul_error"), "funcio_error": error.get("funcio_error"),
                "linia_error": error.get("linia_error"), "codi_causa": error.get("codi_causa"),
                "traça_segura": error.get("traça_segura"),
                "companyia_grup_detectada": error.get("companyia_grup_detectada"),
                "servei_detectat": error.get("servei_detectat"),
                "comercialitzadora_detectada": error.get("comercialitzadora_detectada"),
                "origen_familia_parser": error.get("origen_familia_parser"),
                "evidencia_familia_parser": error.get("evidencia_familia_parser"),
                "categoria_companyia_entrada": error.get("categoria_companyia_entrada"),
                "import_historic_emmagatzemat_eur": None, "import_total_normalitzat": None,
                "import_economic_signat_conciliat": None,
                "nota": "El PDF consta al lot però ha fallat; imports no disponibles.",
            })
        elif not found.empty:
            row = found.iloc[0].to_dict()
            row["estat_document"] = "processat"
            row["nota"] = "Les fonts històriques només es comparen per hash unívoc; no es dedueix cap pagament bancari."
            focused_rows.append(row)
        elif not inventory_match.empty:
            focused_rows.append({"document_id": document_id, "estat_document": "carregat_sense_resultat_de_signe",
                                 "import_historic_emmagatzemat_eur": None, "import_total_normalitzat": None,
                                 "import_economic_signat_conciliat": None,
                                 "nota": "El document és a l'inventari, sense fila d'auditoria de signe."})
        else:
            focused_rows.append({"document_id": document_id, "estat_document": "no_carregat",
                                 "import_historic_emmagatzemat_eur": None, "import_total_normalitzat": None,
                                 "import_economic_signat_conciliat": None,
                                 "nota": "No s'ha carregat el PDF d'aquest identificador; la font històrica tampoc s'ha consultat automàticament."})
    sign04 = pd.DataFrame(focused_rows)
    mas09, mas10 = _build_mas09_mas10(inventory, documents, components)
    from models_components_energia_gas import projectar_parametres_fiscals_per_tram
    mas11 = projectar_parametres_fiscals_per_tram(mas09)
    return {
        "MAS-01": pd.DataFrame(mas01), "MAS-02": mas02, "MAS-03": mas03,
        "MAS-04": mas04, "MAS-05": mas05, "MAS-06": mas06, "MAS-07": mas07, "MAS-08": mas08,
        "MAS-09": mas09, "MAS-10": mas10, "MAS-11": mas11,
        "SIG-01": sign01, "SIG-02": sign02, "SIG-03": sign03, "SIG-04": sign04,
    }


def seleccionar_mostres_representatives_mas08(incidents: pd.DataFrame) -> pd.DataFrame:
    """Proposa un conjunt petit de PDFs de desenvolupament que cobreixi causes observades per plantilla."""
    columns = ["mostra_ordem", "servei", "plantilla_id", "naturalesa_documental", "document_id", "causes_cobertes"]
    if not isinstance(incidents, pd.DataFrame) or incidents.empty:
        return pd.DataFrame(columns=columns)
    target_prefixes = ("component_absent:", "component_ambigu:", "parametre_absent:", "formula_aritmetica")
    relevant = incidents.loc[incidents["causa"].astype(str).str.startswith(target_prefixes)].copy()
    if relevant.empty:
        return pd.DataFrame(columns=columns)
    selected_rows = []
    group_fields = [field for field in ("servei", "plantilla_id", "naturalesa_documental") if field in relevant]
    for keys, group in relevant.groupby(group_fields, dropna=False, sort=True):
        if not isinstance(keys, tuple):
            keys = (keys,)
        group_key = dict(zip(group_fields, keys))
        coverage = {
            document_id: set(rows["causa"].astype(str))
            for document_id, rows in group.groupby("document_id", dropna=True)
        }
        uncovered = set().union(*coverage.values()) if coverage else set()
        order = 0
        while uncovered:
            candidates = [(len(causes & uncovered), str(document_id), document_id, causes)
                          for document_id, causes in coverage.items() if causes & uncovered]
            if not candidates:
                break
            count, _, document_id, causes = sorted(candidates, key=lambda item: (-item[0], item[1]))[0]
            order += 1
            selected_rows.append({"mostra_ordem": order, **group_key, "document_id": document_id,
                                  "causes_cobertes": tuple(sorted(causes & uncovered)),
                                  "causes_pendents_despres": len(uncovered - causes)})
            uncovered -= causes
    return pd.DataFrame(selected_rows)


def _summary_markdown(tables: dict[str, pd.DataFrame], files: int, unique: int, errors: int) -> str:
    return (
        "# Diagnòstic econòmic massiu de factures\n\n"
        f"- Fitxers examinats en memòria: {files}.\n"
        f"- Hashos/documentos únics: {unique}.\n"
        f"- Documents amb error de processament: {errors}.\n"
        "- Les xifres són imports documentals, no pagaments bancaris confirmats.\n"
        "- La reserva 2026-05–2026-10 es classifica separadament i no s'utilitza per ajustar regles.\n"
        "- Els totals no identificats o ambigus romanen absents; no es consideren residual zero.\n"
        "- No s'inclou text PDF ni context/tokens CMP-03 a les exportacions.\n"
    )


def exportar_informe_zip(result: dict[str, Any], *, nomes_desenvolupament: bool = False) -> bytes:
    """Genera CSVs i resum Markdown sense text lliure ni tokens CMP-03."""
    memory = BytesIO()
    if nomes_desenvolupament:
        tables = result["tables_desenvolupament"]
        summary = result["summary_desenvolupament"]
    else:
        tables = result.get("tables", {})
        summary = result.get("summary_markdown", "")
    with ZipFile(memory, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("RESUM.md", str(summary))
        for key in (*MAS_KEYS, *SIG_KEYS):
            frame = tables.get(key)
            if not isinstance(frame, pd.DataFrame):
                frame = pd.DataFrame()
            safe = _serialize_records(frame)
            archive.writestr(f"{key}_{TABLE_TITLES[key].lower().replace(' ', '_')}.csv",
                             safe.to_csv(index=False).encode("utf-8-sig"))
    return memory.getvalue()
