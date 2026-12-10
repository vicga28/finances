from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import fitz
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from diagnostic_components_batch import (
    PARSER_FAMILY_OPTIONS,
    SAMPLE_DEVELOPMENT,
    SAMPLE_POST,
    SAMPLE_RESERVED,
    SAMPLE_UNKNOWN,
    _build_tables,
    _historic_audit_values,
    _historic_values,
    comparar_signe_documental,
    construir_cmp_individual_des_del_lot,
    exportar_informe_zip,
    issue_date_session_key,
    preparar_documents_per_lot,
    processar_lot_documents,
    previsualitzar_pdf,
    seleccionar_mostres_representatives_mas08,
    sha256_document,
)
from models_components_energia_gas import carregar_components_mas09_zip
from test_components_economics import (
    ENDESA_TEMPO_HAPPY_SYNTHETIC,
    ENERGIA_XXI_PVPC_SYNTHETIC,
    NATURGY_ORDINARY_SYNTHETIC,
    NATURGY_RECTIFICATIVE_SYNTHETIC,
)


def _pdf(text: str) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((50, 50), text)
    payload = document.tobytes()
    document.close()
    return payload


def _pdf_multiline(text: str) -> bytes:
    document = fitz.open()
    page = document.new_page()
    # La font base Helvetica de PyMuPDF no conté alguns glifs; EUR manté el token monetari.
    page.insert_textbox(fitz.Rect(45, 45, 550, 780), text.replace(chr(8364), " EUR"), fontsize=8)
    payload = document.tobytes()
    document.close()
    return payload


NATURGY_TUR_DETAIL_SYNTHETIC = """Factura de gas
Gas & Power
Fecha emisión factura: 15/02/2026
Detalle de tu factura
Importe
Tarifa TUR 1
64 días
64 días
0,129205€/día
8,27€
Consumo gas
Período de 04.12.2025 a 31.12.2025
55 kWh
0,045038€/kWh
2,48€
Período de 01.01.2026 a 05.02.2026
94 kWh
0,042596€/kWh
4,00€
Impuesto Especial sobre hidrocarburos
149 kWh
0,002340€/kWh
0,35€
Otros conceptos gas
Alquiler de contador
64 días
0,019068€/día
1,22€
Total gas
16,32€
Base imponible
16,32€
Total IVA 21%
16,32€
21%
3,43€
Total a pagar
19,75€
Tus últimas lecturas y consumos de gas"""


@pytest.mark.parametrize("alteration", ["", "dies", "unitat", "base", "carrec", "tancament"])
def test_real_layout_naturgy_evidence_requires_the_daily_charge_and_reconciled_fiscal_base(alteration):
    source = NATURGY_TUR_DETAIL_SYNTHETIC
    expected_reason = {
        "dies": "components_obligatoris_sense_detall",
        "unitat": "components_obligatoris_sense_detall",
        "base": "subtotal_fiscal_no_conciliat",
        "carrec": "linies_economiques_no_assignades",
        "tancament": "detall_sense_obertura_i_tancament_univocs_en_una_pagina",
    }
    if alteration == "dies":
        source = source.replace("64 días\n64 días", "63 días\n64 días")
    elif alteration == "unitat":
        source = source.replace("0,129205€/día", "0,129205€/kWh")
    elif alteration == "base":
        source = source.replace("Base imponible\n16,32€", "Base imponible\n16,31€")
    elif alteration == "carrec":
        source = source.replace("Total gas", "Cargo sin clasificar 0,00€\nTotal gas")
    elif alteration == "tancament":
        source = source.replace("Tus últimas", "Total a pagar\n19,75€\nTus últimas")
    report = processar_lot_documents([{"pdf_bytes": _pdf_multiline(source), "companyia": "Naturgy"}])
    assert report["errors"] == 0
    document = report["documents"].iloc[0]
    assert document["plantilla_id"] == "plantilla-naturgy-gas-ordinaria-v1"
    if alteration:
        assert expected_reason[alteration] in document["motius_abast_detall_economic"]
        assert pd.isna(document["import_ordinari_documentat_eur"])
        if alteration not in {"dies", "unitat"}:
            assert document["coincidencia_monetaria"] == "coincideix"
    else:
        assert document["estat_abast_detall_economic"] == "detall_ordinari_acreditat", document.to_dict()
        assert document["linies_economiques_no_assignades"] == 0
        assert document["subtotals_detall_conciliats"] == "base_imposable_abans_iva|subtotal_gas"
        assert document["import_ordinari_documentat_eur"] == pytest.approx(19.75)
        mas09 = carregar_components_mas09_zip(exportar_informe_zip(report))
        fixed = mas09.loc[mas09["component"].eq("terme_fix")].iloc[0]
        assert (fixed["valor_numeric"], fixed["dies"]) == (8.27, 64)
        assert mas09.loc[mas09["component"].eq("terme_variable_tram"), "valor_numeric"].tolist() == [2.48, 4.0]
        assert mas09.loc[mas09["component"].eq("descompte"), "estat_documental_component"].tolist() == [
            "absencia_observada",
        ]


@pytest.mark.parametrize("power_subtotal", ["11,81", "11,82"])
def test_real_layout_pvpc_separates_reconciled_subtotals_and_unlabelled_tranches(power_subtotal):
    source = ENERGIA_XXI_PVPC_SYNTHETIC.replace(
        '("TÉRMINO FIJO")\n11,81', f'("TÉRMINO FIJO")\n{power_subtotal}'
    ).replace("Fecha de cargo:", "Fecha emisión factura:")
    with fitz.open() as pdf:
        pdf.new_page().insert_text((50, 50), "Informacion general")
        with fitz.open(stream=_pdf_multiline(source), filetype="pdf") as detail:
            pdf.insert_pdf(detail)
        payload = pdf.tobytes()
    report = processar_lot_documents([{"pdf_bytes": payload, "companyia": "Endesa"}])
    assert report["errors"] == 0
    document = report["documents"].iloc[0]
    assert document["abast_detall_economic"].startswith("2:")
    assert document["linies_economiques_no_assignades"] == 0
    reasons = document["motius_abast_detall_economic"].split("|")
    assert "components_obligatoris_sense_detall" not in reasons
    assert "trams_pvpc_sense_etiqueta_inequivoca" in reasons
    assert document["coincidencia_monetaria"] == "coincideix"
    assert document["estat_abast_detall_economic"] == "abast_insuficient"
    assert pd.isna(document["import_ordinari_documentat_eur"])
    assert ("subtotal_no_conciliat:terme_potencia" in reasons) == (power_subtotal != "11,81")
    assert document["subtotals_detall_conciliats"] == (
        "terme_potencia|terme_energia" if power_subtotal == "11,81" else "terme_energia"
    )


def _invoice(label: str, amount: str, *, emission: str = "", company: str = "Naturgy", extras: str = "") -> bytes:
    return _pdf(
        f"Factura de gas\n{company}\n{emission}\n{extras}\n{label}\n{amount} €\n"
    )


def test_manual_dates_are_isolated_by_full_fingerprint_across_documents():
    first = _invoice("Total a pagar", "29,63", extras="Gas natural")
    second = _invoice("Total a pagar", "18,40", extras="Gas natural")
    first_hash = sha256_document(first)
    second_hash = sha256_document(second)
    report = processar_lot_documents(
        [{"pdf_bytes": first}, {"pdf_bytes": second}],
        manual_issue_dates={first_hash: "2026-01-27"},
    )
    docs = report["documents"].set_index("hash_pdf")
    assert docs.loc[first_hash, "data_emissio"] == pd.Timestamp("2026-01-27")
    assert docs.loc[first_hash, "origen_data_emissio"] == "confirmada_manual"
    assert docs.loc[first_hash, "mostra_temporal"] == SAMPLE_DEVELOPMENT
    assert pd.isna(docs.loc[second_hash, "data_emissio"])
    assert docs.loc[second_hash, "mostra_temporal"] == SAMPLE_UNKNOWN
    assert issue_date_session_key(first_hash) != issue_date_session_key(second_hash)


def test_emitida_el_date_flows_from_consolidated_parser_to_mass_mas02():
    from invoice_reader import parse_endesa

    text = (
        "Factura de electricidad PVPC\nEndesa\n"
        "emitida el 27 de enero de 2026\n"
        "IMPORTE FACTURA: 32,17 EUR\n"
    )
    consolidated = parse_endesa(text, {"servei": "Electricitat", "companyia": "Endesa"})
    assert consolidated["data_emissio"].isoformat() == "2026-01-27"

    payload = _pdf(text)
    report = processar_lot_documents([{"pdf_bytes": payload, "companyia": "Endesa"}])
    doc = report["tables"]["MAS-02"].iloc[0]
    assert pd.to_datetime(doc["data_emissio"]) == pd.Timestamp("2026-01-27")
    assert doc["origen_data_emissio"] == "etiqueta_pdf"
    assert report["components"]["data_emissio"].eq(pd.Timestamp("2026-01-27")).all()


def test_manual_date_json_transfer_is_applied_by_pdf_fingerprint_to_mas02():
    from components_economics import (
        carregar_acreditacions_data_emissio,
        serialitzar_acreditacions_data_emissio,
    )

    payload = _invoice("Total a pagar", "32,17", company="Endesa", extras="PVPC Energia XXI")
    fingerprint = sha256_document(payload)
    accreditation_json = serialitzar_acreditacions_data_emissio({fingerprint: "2026-01-27"})
    imported = carregar_acreditacions_data_emissio(accreditation_json)
    report = processar_lot_documents(
        [{"pdf_bytes": payload, "companyia": "Endesa"}], manual_issue_dates=imported,
    )
    doc = report["tables"]["MAS-02"].iloc[0]
    assert pd.to_datetime(doc["data_emissio"]) == pd.Timestamp("2026-01-27")
    assert doc["origen_data_emissio"] == "confirmada_manual"
    assert report["components"]["origen_data_emissio"].eq("confirmada_manual").all()


def test_pvpc_fiscal_components_keep_bases_rates_and_quotas_in_mas05():
    text = (
        "Factura PVPC Energia XXI\nEndesa\n"
        "IMPORTE FACTURA: 32,17 EUR\n"
        "Impuesto electricidad: (24,54 Eur X 5,1126963 %) ... 1,25 EUR\n"
        "IVA normal: 21 % s/ 26,59 ... 5,58 EUR\n"
    )
    report = processar_lot_documents([{"pdf_bytes": _pdf(text), "companyia": "Endesa"}])
    components = report["components"]
    tax = components.loc[components["component"].eq("impost_electric")].iloc[0]
    tax_base = components.loc[components["component"].eq("base_imposable")
                              & components["valor_original"].eq("24,54")].iloc[0]
    tax_rate = components.loc[components["component"].eq("percentatge_impost_electric")].iloc[0]
    vat = components.loc[components["component"].eq("iva")].iloc[0]
    vat_base = components.loc[components["component"].eq("base_imposable")
                              & components["valor_original"].eq("26,59")].iloc[0]
    vat_rate = components.loc[components["component"].eq("percentatge_iva")].iloc[0]
    assert tax["valor_numeric"] == pytest.approx(1.25)
    assert tax_base["valor_numeric"] == pytest.approx(24.54)
    assert tax_rate["valor_numeric"] == pytest.approx(5.1126963)
    assert vat["valor_numeric"] == pytest.approx(5.58)
    assert vat_base["valor_numeric"] == pytest.approx(26.59)
    assert vat_rate["valor_numeric"] == pytest.approx(21.0)
    assert tax["tram_id"] == tax_base["tram_id"] == tax_rate["tram_id"]
    assert vat["tram_id"] == vat_base["tram_id"] == vat_rate["tram_id"]

    mas05 = report["tables"]["MAS-05"]
    def available(component, parameter):
        return int(mas05.loc[
            mas05["component"].eq(component) & mas05["parametre"].eq(parameter),
            "documents_amb_parametre",
        ].iloc[0])

    assert available("impost_electric", "base_imposable") == 1
    assert available("impost_electric", "percentatge_impost_electric") == 1
    assert available("iva", "base_imposable") == 1
    assert available("iva", "percentatge_iva") == 1
    assert not (mas05["component"].eq("impost_electric") & mas05["parametre"].eq("percentatge_iva")).any()
    assert not (mas05["component"].eq("iva") & mas05["parametre"].eq("percentatge_impost_electric")).any()


def test_pvpc_multiline_fiscal_labels_flow_through_batch_tram_and_mas05():
    text = "\n".join((
        "Factura de electricidad PVPC", "Energ" + chr(237) + "a XXI", "IMPORTE FACTURA: 32,17 EUR",
        "Impuesto electricidad:", "(24,54 Eur X 5,1126963 %) ... 1,25 " + chr(8364),
        "IVA normal:", "21 % s/ 26,59 ... 5,58 " + chr(8364),
    ))
    report = processar_lot_documents([{"pdf_bytes": _pdf_multiline(text), "companyia": "Endesa"}])
    assert report["errors_df"].empty
    components = report["components"]
    expected = {
        "impost_electric": 1.25, "iva": 5.58,
    }
    for component, amount in expected.items():
        actual = components.loc[components["component"].eq(component), "valor_numeric"].dropna()
        assert actual.tolist() == pytest.approx([amount])
    fiscal = components.loc[components["component"].isin(
        ["impost_electric", "iva", "base_imposable", "percentatge_impost_electric", "percentatge_iva"]
    ) & components["estat_extraccio"].eq("extret")]
    tax_base = fiscal.loc[fiscal["component"].eq("base_imposable") & fiscal["valor_numeric"].eq(24.54)].iloc[0]
    tax = fiscal.loc[fiscal["component"].eq("impost_electric")].iloc[0]
    tax_rate = fiscal.loc[fiscal["component"].eq("percentatge_impost_electric")].iloc[0]
    vat_base = fiscal.loc[fiscal["component"].eq("base_imposable") & fiscal["valor_numeric"].eq(26.59)].iloc[0]
    vat = fiscal.loc[fiscal["component"].eq("iva")].iloc[0]
    vat_rate = fiscal.loc[fiscal["component"].eq("percentatge_iva")].iloc[0]
    assert {tax_base["tram_id"], tax["tram_id"], tax_rate["tram_id"]} == {tax["tram_id"]}
    assert {vat_base["tram_id"], vat["tram_id"], vat_rate["tram_id"]} == {vat["tram_id"]}
    mas05 = report["tables"]["MAS-05"]
    for component, parameter in (
        ("impost_electric", "base_imposable"),
        ("impost_electric", "percentatge_impost_electric"),
        ("iva", "base_imposable"), ("iva", "percentatge_iva"),
    ):
        row = mas05.loc[mas05["component"].eq(component) & mas05["parametre"].eq(parameter)].iloc[0]
        assert row["documents_amb_parametre"] == 1


def test_naturgy_existing_synthetic_templates_process_end_to_end_in_batch():
    rectificativa = _pdf_multiline(NATURGY_RECTIFICATIVE_SYNTHETIC)
    ordinary_feb = _pdf_multiline(NATURGY_ORDINARY_SYNTHETIC)
    ordinary_apr = _pdf_multiline(NATURGY_ORDINARY_SYNTHETIC.replace("15/02/2026", "28/04/2026").replace("19,75 EUR", "19,99 EUR"))
    report = processar_lot_documents([
        {"pdf_bytes": rectificativa, "companyia": "Naturgy"},
        {"pdf_bytes": ordinary_feb, "companyia": "Naturgy"},
        {"pdf_bytes": ordinary_apr, "companyia": "Naturgy"},
    ])
    assert report["errors_df"].empty
    assert len(report["documents"]) == 3
    totals = sorted(report["documents"]["total_documental_eur"].tolist())
    assert totals == pytest.approx([-29.63, 19.75, 19.99])


def test_manual_upload_family_selection_flows_independently_through_mixed_batch():
    endesa = _pdf_multiline("Factura de electricidad Endesa\nTotal factura\n24,10 EUR")
    endesa_auto = _pdf_multiline("Factura de electricidad Endesa\nTotal factura\n18,40 EUR")
    naturgy_ordinary = _pdf_multiline(NATURGY_ORDINARY_SYNTHETIC)
    naturgy_rectificative = _pdf_multiline(
        NATURGY_RECTIFICATIVE_SYNTHETIC.replace("Factura rectificativa", "Factura rectificativa" + chr(10) + "Gas & Power")
    )
    uploads = [{"pdf_bytes": payload, "source_kind": "seleccio_manual"} for payload in
               (endesa, endesa_auto, naturgy_ordinary, naturgy_rectificative)]
    selected = {
        sha256_document(endesa): "Endesa",
        sha256_document(naturgy_ordinary): "Naturgy",
        sha256_document(naturgy_rectificative): "Naturgy",
    }
    prepared = preparar_documents_per_lot(uploads, selected)
    assert all("companyia" not in item for item in uploads)  # la preparació no muta l'entrada
    assert PARSER_FAMILY_OPTIONS[0] == "Detecció automàtica"
    assert prepared[1]["origen_companyia"] == "deteccio_automatica_pdf"
    assert [item["origen_companyia"] for item in (prepared[0], prepared[2], prepared[3])] == ["seleccio_manual"] * 3
    report = processar_lot_documents(prepared)
    assert report["errors_df"].empty
    docs = report["documents"].set_index("hash_pdf")
    assert docs.loc[sha256_document(endesa), "companyia"] == "Endesa"
    automatic = docs.loc[sha256_document(endesa_auto)]
    assert automatic["companyia"] == "Endesa"
    assert automatic["origen_familia_parser"] == "deteccio_automatica_pdf"
    for payload in (naturgy_ordinary, naturgy_rectificative):
        row = docs.loc[sha256_document(payload)]
        assert row["companyia"] == "Naturgy"
        assert row["servei"] == "Gas"
        assert row["comercialitzadora_emissora"] == "Gas & Power"
        assert row["origen_familia_parser"] == "seleccio_manual"
    assert docs.loc[sha256_document(naturgy_rectificative), "naturalesa_documental"] == "rectificativa"


def test_unknown_gas_issuer_is_not_defaulted_and_safe_categories_reach_mas07():
    payload = _pdf_multiline("Factura de gas\nGas & Power\nTotal a pagar\n18,75 EUR")
    preview = previsualitzar_pdf(payload)
    assert preview["companyia"] == "desconeguda"
    assert preview["servei"] is None
    assert preview["comercialitzadora_emissora"] == "Gas & Power"
    assert preview["origen_familia_parser"] == "indeterminada"
    report = processar_lot_documents(preparar_documents_per_lot(
        [{"pdf_bytes": payload, "source_kind": "seleccio_manual"}], {},
    ))
    error = report["errors_df"].iloc[0]
    assert error["codi_causa"] == "familia_parser_no_identificada"
    assert error["companyia_grup_detectada"] == "desconeguda"
    assert pd.isna(error["servei_detectat"])
    assert error["comercialitzadora_detectada"] == "Gas & Power"
    assert error["origen_familia_parser"] == "indeterminada"
    assert report["tables"]["MAS-07"].loc[lambda frame: frame["tipus_registre"].eq("detall"),
        "companyia_grup_detectada"].iloc[0] == "desconeguda"


def test_manual_and_drive_company_metadata_keep_distinct_provenance():
    payload = _pdf_multiline(NATURGY_ORDINARY_SYNTHETIC)
    manual = preparar_documents_per_lot(
        [{"pdf_bytes": payload, "source_kind": "seleccio_manual"}],
        {sha256_document(payload): "Naturgy"},
    )
    drive = preparar_documents_per_lot(
        [{"pdf_bytes": payload, "companyia": "Naturgy", "source_kind": "drive_readonly"}], {},
    )
    manual_doc = processar_lot_documents(manual)["documents"].iloc[0]
    drive_doc = processar_lot_documents(drive)["documents"].iloc[0]
    assert manual_doc["companyia"] == drive_doc["companyia"] == "Naturgy"
    assert manual_doc["servei"] == drive_doc["servei"] == "Gas"
    assert manual_doc["comercialitzadora_emissora"] == drive_doc["comercialitzadora_emissora"] == "Gas & Power"
    assert manual_doc["origen_familia_parser"] == "seleccio_manual"
    assert drive_doc["origen_familia_parser"] == "metadades_drive"


def test_batch_errors_expose_safe_trace_and_keep_error_state(monkeypatch):
    import diagnostic_components_batch as batch

    def fail_with_synthetic_value_error(*args, **kwargs):
        raise ValueError("synthetic message must not be stored")

    monkeypatch.setattr(batch, "extreure_components_economics", fail_with_synthetic_value_error)
    report = processar_lot_documents([{"pdf_bytes": _invoice("Total a pagar", "19,75", company="Naturgy")}])
    error = report["errors_df"].iloc[0]
    assert error["fase_processament"] == "extraccio_components_per_pagina"
    assert error["tipus_error"] == "ValueError"
    assert error["modul_error"] == "test_diagnostic_components_batch.py"
    assert error["funcio_error"] == "fail_with_synthetic_value_error"
    assert error["linia_error"] > 0
    assert error["codi_causa"] == "value_error_no_classificat"
    assert "synthetic message" not in error["traça_segura"]
    assert "C:\\" not in error["traça_segura"]
    assert report["inventari"]["estat_processament"].iloc[0] == "error"


def test_batch_keeps_duplicates_and_isolates_a_bad_pdf_from_valid_documents():
    good = _invoice("Total a pagar", "19,75", emission="Fecha de emision: 15/02/2026")
    report = processar_lot_documents([
        {"pdf_bytes": good, "source_kind": "seleccio_manual"},
        {"pdf_bytes": good, "source_kind": "arxiu_local"},
        {"pdf_bytes": b"not a PDF", "source_kind": "arxiu_local"},
    ])
    assert report["files_processats"] == 3
    assert report["documents_unics"] == 2
    assert report["documents_processats"] == 1
    assert report["errors"] == 1
    assert report["inventari"]["duplicat"].fillna(False).sum() == 1
    assert report["inventari"]["estat_processament"].eq("duplicat_conservat").sum() == 1
    assert report["errors_df"]["tipus_error"].iloc[0] != ""
    assert report["errors_df"]["fase_processament"].iloc[0] == "extraccio_pdf"
    assert report["errors_df"]["traça_segura"].notna().all()
    assert report["documents"]["data_emissio"].iloc[0] == pd.Timestamp("2026-02-15")


def test_temporal_samples_keep_development_reserved_post_and_unknown_separate():
    payloads = [
        _invoice("Total a pagar", "10,00", extras=f"sample-{i}")
        for i in range(4)
    ]
    hashes = [sha256_document(payload) for payload in payloads]
    report = processar_lot_documents(
        [{"pdf_bytes": payload} for payload in payloads],
        manual_issue_dates={
            hashes[0]: "2026-02-28",
            hashes[1]: "2026-07-01",
            hashes[2]: "2026-04-01",
        },
    )
    sample_by_hash = report["documents"].set_index("hash_pdf")["mostra_temporal"].to_dict()
    assert sample_by_hash[hashes[0]] == SAMPLE_DEVELOPMENT
    assert sample_by_hash[hashes[1]] == SAMPLE_RESERVED
    assert sample_by_hash[hashes[2]] == SAMPLE_POST
    assert sample_by_hash[hashes[3]] == SAMPLE_UNKNOWN
    assert set(report["tables"]["MAS-01"]["mostra_temporal"]) >= {
        SAMPLE_DEVELOPMENT, SAMPLE_RESERVED, SAMPLE_POST, SAMPLE_UNKNOWN, "TOTAL"
    }


def test_sign_audit_separates_legacy_capture_from_corrected_and_historical_values():
    payload = _invoice(
        "Total a pagar", "-29,63", emission="Fecha de emision: 10/02/2023",
        extras="Factura rectificativa",
    )
    fingerprint = sha256_document(payload)
    history = pd.DataFrame([{"hash_pdf": fingerprint, "import_total": 29.63}])
    historic = _historic_values(history)[fingerprint]
    row = comparar_signe_documental(
        "Naturgy\nFecha de emision: 10/02/2023\nFactura rectificativa\nTotal a pagar -29,63 €",
        "Naturgy", {"document_id": "DOC-SYNTHETIC", "hash_pdf": fingerprint,
                    "data_emissio": pd.Timestamp("2023-02-10")}, historic,
    )
    assert row["import_antic_reproduit_eur"] == 29.63
    assert row["import_corregit_eur"] == -29.63
    assert row["diferencia_corregit_menys_antic_eur"] == -59.26
    assert row["import_historic_emmagatzemat_eur"] == 29.63
    assert row["diferencia_historic_menys_antic_eur"] == 0
    assert row["causa_documental"] == "regularitzacio"
    assert row["naturalesa_documental"] == "rectificativa"
    assert row["evidencia_rectificacio"] is True
    assert row["impacte_potencial_conciliacio"] == "canvi_de_signe_revisar_candidates"


def test_tempo_happy_noncomparable_is_classified_without_forcing_an_alternative_label():
    text = "Factura de electricidad\nHoras Happy de mayor consumo\nTOTAL 47,64 EUR"
    row = comparar_signe_documental(
        text, "Endesa", {"document_id": "DOC-TEMPO", "hash_pdf": "b" * 64}, (None, "no_disponible"),
    )
    assert row["ruta_parser_consolidat"] == "parse_endesa_legacy"
    assert row["comparable_estrategies"] is False
    assert row["causa_no_comparable"] == "etiqueta_amount_after_label_absent"
    assert row["abast_defecte_captura_signe"] == "no_afectat_per_la_captura_d_aquesta_etiqueta"
    assert pd.isna(row["import_corregit_eur"])


def test_sign_audit_reports_unidentified_amounts_without_fabricating_zero():
    payload = _pdf("Factura gas\nNaturgy\nFecha de emision: 10/02/2023\nSin total identificable\n")
    row = comparar_signe_documental(
        "Factura gas\nNaturgy\nFecha de emision: 10/02/2023\nSin total identificable\n",
        "Naturgy", {"document_id": "DOC-SYNTHETIC", "hash_pdf": sha256_document(payload),
                    "data_emissio": pd.Timestamp("2023-02-10")}, (None, "no_disponible"),
    )
    assert row["import_antic_reproduit_eur"] is None
    assert row["import_corregit_eur"] is None
    assert row["impacte_potencial_conciliacio"] == "no_comparable"


def test_zip_contains_all_mas_and_sig_tables_but_no_pdf_text_or_personal_tokens():
    personal = "Titular: Ada Example\nCUPS: ES0021000000000000AA\nIBAN: ES9121000418450200051332"
    payload = _invoice("Total a pagar", "12,34", emission="Fecha de emisión: 10/02/2023", extras=personal)
    report = processar_lot_documents([{"pdf_bytes": payload}])
    package = exportar_informe_zip(report)
    with ZipFile(BytesIO(package)) as archive:
        names = archive.namelist()
        assert "RESUM.md" in names
        for key in ("MAS-01", "MAS-02", "MAS-03", "MAS-04", "MAS-05", "MAS-06", "MAS-07", "MAS-08", "MAS-09", "MAS-10", "MAS-11", "SIG-01", "SIG-02", "SIG-03", "SIG-04"):
            assert any(name.startswith(f"{key}_") and name.endswith(".csv") for name in names)
        content = b"".join(archive.read(name) for name in names)
        for secret in (b"Ada Example", b"ES0021000000000000AA", b"ES9121000418450200051332", b"tokens_numerics"):
            assert secret not in content
        assert b"tokens_numerics" not in content
        assert b"txt" not in b"".join(name.encode() for name in names).lower()


def test_historic_import_conflicts_are_reported_separately_and_not_collapsed():
    payload = _invoice("Total a pagar", "14,50")
    fingerprint = sha256_document(payload)
    history = pd.DataFrame([
        {"hash_pdf": fingerprint, "import_total": 14.50},
        {"hash_pdf": fingerprint, "import_total": 15.50},
    ])
    historic = _historic_values(history)[fingerprint]
    row = comparar_signe_documental(
        "Naturgy\nTotal a pagar 14,50 €", "Naturgy",
        {"document_id": "DOC-SYNTHETIC", "hash_pdf": fingerprint}, historic,
    )
    assert row["estat_import_historic"] == "imports_historics_conflictius"
    assert pd.isna(row["import_historic_emmagatzemat_eur"])
    assert pd.isna(row["diferencia_historic_menys_antic_eur"])


def test_empty_batch_returns_all_tables_and_no_zero_document_totals():
    report = processar_lot_documents([])
    assert report["files_processats"] == 0
    assert report["documents_unics"] == 0
    assert report["tables"].keys() >= {"MAS-01", "MAS-02", "MAS-03", "MAS-04", "MAS-05", "MAS-06", "MAS-07", "MAS-08", "MAS-09", "MAS-10", "MAS-11", "SIG-01", "SIG-02", "SIG-03", "SIG-04"}
    assert report["tables"]["MAS-01"].iloc[-1]["documents_unics_processats"] == 0
    assert report["documents"].empty
    assert report["tables"]["MAS-03"].empty
    assert report["tables"]["MAS-04"].iloc[0]["causa"] == "TOTAL"
    assert report["tables"]["MAS-04"].iloc[0]["incidencies"] == 0
    assert report["tables"]["MAS-06"].iloc[0]["components_aritmetica_avaluable"] == 0
    assert pd.isna(report["tables"]["MAS-06"].iloc[0]["percentatge_diferencies"])


def test_mass_tables_report_denominators_and_percentages_for_completeness():
    inventory = pd.DataFrame([
        {"mostra_temporal": SAMPLE_DEVELOPMENT, "estat_processament": "processat", "duplicat": False},
        {"mostra_temporal": SAMPLE_DEVELOPMENT, "estat_processament": "error", "duplicat": False},
    ])
    documents = pd.DataFrame([{
        "document_id": "DOC-A", "mostra_temporal": SAMPLE_DEVELOPMENT,
        "servei": "Gas", "plantilla_id": "fixture", "estat_total_documental": "identificat",
        "coincidencia_monetaria": "coincideix", "completesa_monetaria": "completa_per_contracte",
        "total_documental_eur": 10.0, "residual_documental_menys_components_eur": 0.0,
        "parametres_model_absents": (),
    }])
    components = pd.DataFrame([{
        "document_id": "DOC-A", "component": "potencia", "servei": "Gas", "plantilla_id": "fixture",
        "rol_valor": "component", "estat_extraccio": "extret", "quantitat": 1.0,
        "estat_validacio_aritmetica": "coherent_a_centim", "diferencia_calculada_eur": 0.0,
    }])
    errors = pd.DataFrame([{"document_id": "DOC-B", "hash_pdf": "h", "tipus_error": "ValueError"}])
    signs = pd.DataFrame([{"comparable_estrategies": True, "impacte_potencial_conciliacio": "cap_canvi_de_signe_observat",
                           "estat_import_historic": "no_disponible"}])
    tables = _build_tables(inventory, documents, components, errors, signs)
    assert tables["MAS-03"].iloc[0]["documents_unics"] == 1
    assert tables["MAS-03"].iloc[0]["cobertura_total_identificat_pct"] == 100
    assert tables["MAS-04"].iloc[0]["documents_processats_denominador"] == 1
    assert tables["MAS-05"].loc[tables["MAS-05"]["parametre"].eq("quantitat"),
                                "documents_plantilla"].iloc[0] == 1
    assert tables["MAS-05"].loc[tables["MAS-05"]["parametre"].eq("quantitat"),
                                "documents_component_exigible"].iloc[0] == 0
    assert tables["MAS-06"].iloc[0]["components_aritmetica_avaluable"] == 1
    assert tables["MAS-06"].iloc[0]["percentatge_diferencies"] == 0
    assert tables["MAS-07"].iloc[0]["fitxers_total_denominador"] == 2
    assert tables["MAS-07"].iloc[0]["percentatge_errors"] == 50
    assert tables["SIG-01"].iloc[0]["documents_auditats_denominador"] == 1
    assert tables["SIG-01"].iloc[0]["cobertura_comparable_pct"] == 100


def test_mas09_component_apte_encara_que_la_factura_global_sigui_parcial_i_kwh_no_es_consum_fisic():
    documents = pd.DataFrame([{
        "document_id": "DOC-A", "hash_pdf": "a" * 64, "servei": "Gas", "companyia": "Naturgy",
        "plantilla_id": "fixture", "naturalesa_documental": "ordinaria", "causa_documental": "cap",
        "mostra_temporal": SAMPLE_DEVELOPMENT, "data_emissio": "2025-01-15", "origen_data_emissio": "etiqueta_pdf",
        "estat_total_documental": "identificat", "total_documental_eur": 10.0,
        "completesa_monetaria": "parcial_no_concloent", "coincidencia_monetaria": "diferencia",
        "components_obligatoris_contracte": ("terme_variable_tram", "iva"),
        "components_condicionals_contracte": ("descompte",), "components_condicionals_estat": (("descompte", "no_activat"),),
        "components_condicionals_pendents": (),
    }])
    components = pd.DataFrame([{
        "document_id": "DOC-A", "hash_pdf": "a" * 64, "servei": "Gas", "component": "terme_variable_tram",
        "tram_id": "DOC-A-gas-1", "estat_extraccio": "extret", "valor_original": "5,00 €",
        "valor_numeric": 5.0, "unitat": "EUR", "quantitat": 100.0, "unitat_quantitat": "kWh",
        "preu_unitari": 0.05, "unitat_preu": "EUR/kWh", "ambiguitat_efectiva": False,
        "incloure_en_reconstruccio": True, "estat_validacio_aritmetica": "coherent_a_centim",
        "diferencia_calculada_eur": 0.0,
    }])
    tables = _build_tables(pd.DataFrame(), documents, components, pd.DataFrame(), pd.DataFrame())
    row = tables["MAS-09"].loc[tables["MAS-09"]["tram_id"].eq("DOC-A-gas-1")].iloc[0]
    assert row["aptitud_cost_variable"] == "apte_documentalment"
    assert row["aptitud_reconstruccio_factura"] == "no_apte_reconstruccio_global_incompleta"
    assert row["aptitud_estimacio_consum_fisic"] == "no_apte_quantitat_tarifaria_no_consum_fisic"
    assert row["aptitud_temporal"] == "pendent_disponibilitat_historica_no_acreditada"
    assert row["data_emissio"] == "2025-01-15"
    assert pd.isna(row["data_disponibilitat"])


def test_mas09_mas10_separen_total_global_inapte_trams_documents_i_duplicats():
    documents = pd.DataFrame([{
        "document_id": "DOC-B", "hash_pdf": "b" * 64, "servei": "Electricitat", "companyia": "Endesa",
        "plantilla_id": "plantilla-energia-xxi-pvpc", "naturalesa_documental": "ordinaria",
        "causa_documental": "cap", "mostra_temporal": SAMPLE_DEVELOPMENT,
        "estat_total_documental": "identificat", "total_documental_eur": 12.0,
        "completesa_monetaria": "completa_per_contracte", "coincidencia_monetaria": "coincideix",
            "totals_ambigus": 0, "components_obligatoris_contracte": ("energia_pvpc_p1", "energia_pvpc_p3"),
            "components_condicionals_contracte": (), "components_condicionals_pendents": (),
    }])
    components = pd.DataFrame([
        {"document_id": "DOC-B", "hash_pdf": "b" * 64, "servei": "Electricitat", "component": "energia_pvpc_p1",
         "tram_id": "p1-a", "estat_extraccio": "extret", "valor_original": "6,00 €", "valor_numeric": 6.0,
         "quantitat": 30.0, "unitat_quantitat": "kWh", "preu_unitari": 0.2, "unitat_preu": "EUR/kWh",
         "ambiguitat_efectiva": False, "estat_validacio_aritmetica": "coherent_a_centim", "diferencia_calculada_eur": 0.0},
        {"document_id": "DOC-B", "hash_pdf": "b" * 64, "servei": "Electricitat", "component": "energia_pvpc_p1",
         "tram_id": "p1-b", "estat_extraccio": "extret", "valor_original": "6,00 €", "valor_numeric": 6.0,
         "quantitat": 30.0, "unitat_quantitat": "kWh", "preu_unitari": 0.2, "unitat_preu": "EUR/kWh",
         "ambiguitat_efectiva": True, "estat_validacio_aritmetica": "diferencia_revisable", "diferencia_calculada_eur": 0.25},
        {"document_id": "DOC-B", "hash_pdf": "b" * 64, "servei": "Electricitat", "component": "energia_pvpc_p3",
         "tram_id": "p3-a", "estat_extraccio": "extret", "valor_original": "3,00 €", "valor_numeric": 3.0,
         "quantitat": 30.0, "unitat_quantitat": "kWh", "preu_unitari": 0.1, "unitat_preu": "EUR/kWh",
         "ambiguitat_efectiva": False, "estat_validacio_aritmetica": "coherent_a_centim", "diferencia_calculada_eur": 0.0},
    ])
    inventory = pd.DataFrame([{"document_id": "DOC-B", "hash_pdf": "b" * 64, "duplicat": False},
                              {"document_id": "DOC-B", "hash_pdf": "b" * 64, "duplicat": True, "mostra_temporal": SAMPLE_DEVELOPMENT}])
    tables = _build_tables(inventory, documents, components, pd.DataFrame(), pd.DataFrame())
    mas09 = tables["MAS-09"]
    total = mas09.loc[mas09["scope_fila"].eq("document_total")].iloc[0]
    assert total["aptitud_validacio_import_final"] == "apte_documentalment"
    assert total["aptitud_reconstruccio_factura"] == "no_aplicable"
    assert mas09.loc[mas09["tram_id"].eq("p1-b"), "motiu_aptitud_documental"].iloc[0] == "ambiguitat_documental"
    assert not mas09["component"].eq("descompte").any()
    assert mas09["scope_fila"].eq("fitxer_duplicat_conservat").sum() == 1
    aggregate = tables["MAS-10"].loc[
        tables["MAS-10"]["component"].eq("energia_pvpc_p1")
        & tables["MAS-10"]["us_predictiu"].eq("cost_variable")
    ].iloc[0]
    assert aggregate["documents_denominador_component_aplicable"] == 1
    assert aggregate["documents_aptitud_us_documental"] == 1
    assert aggregate["documents_aptitud_predictiva_temporal_confirmada"] == 0
    assert aggregate["documents_totals_mostra_servei_regim"] == 1
    assert aggregate["trams_denominador_amb_tram_id"] == 2
    assert aggregate["documents_aptitud_temporal_acreditada"] == 0


def test_mas09_rectificativa_reserva_solapament_i_total_ambigu_no_entren_a_mostra_ordinaria():
    documents = pd.DataFrame([
        {"document_id": "DOC-R", "hash_pdf": "r" * 64, "servei": "Gas", "companyia": "Naturgy",
         "plantilla_id": "gas-fixture", "naturalesa_documental": "rectificativa", "causa_documental": "regularitzacio",
         "mostra_temporal": SAMPLE_DEVELOPMENT, "estat_total_documental": "identificat", "total_documental_eur": -29.63,
         "completesa_monetaria": "parcial_no_concloent", "coincidencia_monetaria": "diferencia",
         "components_obligatoris_contracte": ("terme_variable_tram",), "components_condicionals_contracte": (),
         "components_condicionals_pendents": (), "components_energia_superposats_ambigus": 0},
        {"document_id": "DOC-S", "hash_pdf": "s" * 64, "servei": "Electricitat", "companyia": "Endesa",
         "plantilla_id": "plantilla-energia-xxi-pvpc", "naturalesa_documental": "ordinaria", "causa_documental": "cap",
         "mostra_temporal": SAMPLE_RESERVED, "estat_total_documental": "identificat", "total_documental_eur": 10.0,
         "totals_ambigus": 1, "completesa_monetaria": "parcial_no_concloent", "coincidencia_monetaria": "no_comparable",
         "components_obligatoris_contracte": ("energia_pvpc_p1",), "components_condicionals_contracte": (),
         "components_condicionals_pendents": (), "components_energia_superposats_ambigus": 1},
    ])
    components = pd.DataFrame([
        {"document_id": "DOC-R", "hash_pdf": "r" * 64, "servei": "Gas", "component": "terme_variable_tram",
         "tram_id": "r-1", "estat_extraccio": "extret", "valor_original": "-29,63 €", "valor_numeric": -29.63,
         "quantitat": -200.0, "unitat_quantitat": "kWh", "unitat": "EUR", "ambiguitat_efectiva": False,
         "estat_validacio_aritmetica": "coherent_a_centim", "diferencia_calculada_eur": 0.0},
        {"document_id": "DOC-S", "hash_pdf": "s" * 64, "servei": "Electricitat", "component": "energia_pvpc_p1",
         "tram_id": "s-1", "estat_extraccio": "extret", "valor_original": "10,00 €", "valor_numeric": 10.0,
         "quantitat": 30.0, "unitat_quantitat": "kWh", "unitat": "EUR", "ambiguitat_efectiva": False,
         "estat_validacio_aritmetica": "coherent_a_centim", "diferencia_calculada_eur": 0.0},
    ])
    tables = _build_tables(pd.DataFrame(), documents, components, pd.DataFrame(), pd.DataFrame())
    mas09 = tables["MAS-09"]
    rect = mas09.loc[mas09["document_id"].eq("DOC-R") & mas09["component"].eq("terme_variable_tram")].iloc[0]
    reserved = mas09.loc[mas09["document_id"].eq("DOC-S") & mas09["component"].eq("energia_pvpc_p1")].iloc[0]
    ambiguous_total = mas09.loc[mas09["document_id"].eq("DOC-S") & mas09["scope_fila"].eq("document_total")].iloc[0]
    assert rect["valor_numeric"] == -29.63
    assert rect["aptitud_cost_variable"] == "exclos_mostra_ordinaria_naturalesa_documental"
    assert reserved["mostra_temporal"] == SAMPLE_RESERVED
    assert reserved["aptitud_temporal"] == "reserva_exclosa_d_ajust"
    assert reserved["tipus_disponibilitat"] == "desconeguda_historica"
    assert reserved["aptitud_cost_variable"] == "pendent_solapament_energetic_documental"
    assert ambiguous_total["aptitud_validacio_import_final"] == "pendent_total_o_reconstruccio_ambigu"


def test_mas09_excludes_regularization_cause_and_mas10_distinguishes_any_vs_all_tranches():
    from diagnostic_components_batch import _build_mas09_mas10

    documents = pd.DataFrame([
        {"document_id": "ordinary", "hash_pdf": "h-ordinary", "servei": "Electricitat",
         "companyia": "Endesa", "plantilla_id": "plantilla-energia-xxi-pvpc",
         "naturalesa_documental": "ordinaria", "causa_documental": "no_identificada",
         "mostra_temporal": SAMPLE_DEVELOPMENT, "data_emissio": "2025-01-03",
         "components_obligatoris_contracte": ("energia_pvpc_p1",),
         "components_condicionals_contracte": (), "estat_total_documental": "identificat",
         "completesa_monetaria": "parcial"},
        {"document_id": "adjustment", "hash_pdf": "h-adjustment", "servei": "Electricitat",
         "companyia": "Endesa", "plantilla_id": "plantilla-energia-xxi-pvpc",
         "naturalesa_documental": "ordinaria", "causa_documental": "regularitzacio",
         "mostra_temporal": SAMPLE_DEVELOPMENT, "data_emissio": "2025-01-03",
         "components_obligatoris_contracte": ("energia_pvpc_p1",),
         "components_condicionals_contracte": (), "estat_total_documental": "identificat",
         "completesa_monetaria": "parcial"},
    ])
    components = pd.DataFrame([
        {"document_id": "ordinary", "hash_pdf": "h-ordinary", "servei": "Electricitat", "companyia": "Endesa",
         "component": "energia_pvpc_p1", "tram_id": "p1-good", "estat_extraccio": "extret",
         "valor_numeric": 5.0, "preu_unitari": 0.1, "unitat_preu": "EUR/kWh",
         "quantitat": 50, "unitat_quantitat": "kWh", "rol_valor": "component",
         "naturalesa_documental": "ordinaria", "causa_documental": "no_identificada"},
        {"document_id": "ordinary", "hash_pdf": "h-ordinary", "servei": "Electricitat", "companyia": "Endesa",
         "component": "energia_pvpc_p1", "tram_id": "p1-missing", "estat_extraccio": "ambiguu",
         "valor_numeric": None, "preu_unitari": None, "unitat_preu": None,
         "quantitat": None, "unitat_quantitat": None, "rol_valor": "component",
         "naturalesa_documental": "ordinaria", "causa_documental": "no_identificada"},
        {"document_id": "adjustment", "hash_pdf": "h-adjustment", "servei": "Electricitat", "companyia": "Endesa",
         "component": "energia_pvpc_p1", "tram_id": "p1-adjustment", "estat_extraccio": "extret",
         "valor_numeric": 9.0, "preu_unitari": 0.2, "unitat_preu": "EUR/kWh",
         "quantitat": 45, "unitat_quantitat": "kWh", "rol_valor": "component",
         "naturalesa_documental": "ordinaria", "causa_documental": "regularitzacio"},
    ])
    mas09, mas10 = _build_mas09_mas10(pd.DataFrame(), documents, components)
    adjustment = mas09.loc[mas09["document_id"].eq("adjustment") & mas09["component"].eq("energia_pvpc_p1")].iloc[0]
    assert adjustment["aptitud_cost_variable"] == "exclos_mostra_ordinaria_causa_documental"
    aggregate = mas10.loc[
        mas10["component"].eq("energia_pvpc_p1") & mas10["us_predictiu"].eq("cost_variable")
    ].iloc[0]
    assert aggregate["documents_denominador_naturalesa_ordinaria"] == 1
    assert aggregate["documents_almenys_un_tram_apte"] == 1
    assert aggregate["documents_tots_trams_component_aptes"] == 0
    assert aggregate["trams_denominador_exigibles_component"] >= 3


def test_mas04_total_separates_unique_residual_from_nonadditive_incidents():
    documents = pd.DataFrame([{
        "document_id": "DOC-A", "mostra_temporal": SAMPLE_DEVELOPMENT, "servei": "Gas",
        "plantilla_id": "fixture", "naturalesa_documental": "ordinaria",
        "estat_total_documental": "identificat", "completesa_monetaria": "parcial_no_concloent",
        "total_documental_eur": 10.0, "residual_documental_menys_components_eur": 1.25,
        "parametres_model_absents": (), "components_obligatoris_contracte": (),
        "components_condicionals_contracte": (), "components_condicionals_estat": (),
        "coincidencia_monetaria": "diferencia", "completesa_components_exigibles": "completa",
        "completesa_parametres_model": "completa", "aptitud_potencial_modelitzacio": "requereix_revisio",
    }])
    tables = _build_tables(pd.DataFrame(), documents, pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    total = tables["MAS-04"].iloc[0]
    assert total["causa"] == "TOTAL"
    assert total["residual_documental_abs_unic_eur"] == pytest.approx(1.25)
    assert pd.isna(total["magnitud_abs_eur"])
    assert "completesa_parcial_no_concloent" in set(tables["MAS-04"]["causa"])
    completeness = tables["MAS-04"].loc[tables["MAS-04"]["causa"].eq("completesa_parcial_no_concloent")].iloc[0]
    assert pd.isna(completeness["magnitud_abs_eur"])
    assert not completeness["additiva_entre_documents"]


def test_partial_batch_error_denominators_and_focused_document_state_are_distinct():
    target = "DOC-F60587732DC3086C0216CC17"
    processed_target = "DOC-173E88440B8174E79C0EEDBC"
    inventory = pd.DataFrame([
        {"document_id": target, "hash_pdf": "a", "duplicat": False, "estat_processament": "error"},
        {"document_id": processed_target, "hash_pdf": "b", "duplicat": False, "estat_processament": "processat"},
        *[{
            "document_id": f"DOC-OK-{index}", "hash_pdf": str(index), "duplicat": False,
            "estat_processament": "processat",
        } for index in range(1, 6)],
    ])
    documents = pd.DataFrame([{
        "document_id": document_id, "mostra_temporal": SAMPLE_DEVELOPMENT,
        "servei": "Gas", "plantilla_id": "fixture", "naturalesa_documental": "ordinaria",
        "estat_total_documental": "identificat", "total_documental_eur": 10.0,
        "residual_documental_menys_components_eur": 0.0,
        "coincidencia_monetaria": "coincideix",
        "components_obligatoris_contracte": (), "components_condicionals_contracte": (),
        "components_ambigus_contracte": (), "components_condicionals_pendents": (),
        "parametres_model_absents": (), "completesa_components_exigibles": "completa",
        "completesa_monetaria": "completa", "completesa_parametres_model": "completa",
        "aptitud_potencial_modelitzacio": "apta",
    } for document_id in [processed_target, "DOC-OK-1", "DOC-OK-2", "DOC-OK-3"]])
    error = pd.DataFrame([{
        "document_id": target, "hash_pdf": "a", "tipus_error": "ValueError",
        "fase_processament": "extraccio_components_document", "modul_error": "components_economics.py",
        "funcio_error": "extreure_components_economics", "linia_error": 123,
        "codi_causa": "value_error_no_classificat", "traça_segura": "components_economics.py:123 extreure_components_economics",
    }])
    signs = pd.DataFrame([{
        "document_id": processed_target, "comparable_estrategies": True,
        "impacte_potencial_conciliacio": "cap_canvi_de_signe_observat",
        "estat_import_historic": "no_disponible",
    }])
    tables = _build_tables(inventory, documents, pd.DataFrame(), error, signs)
    issue = tables["MAS-04"].loc[tables["MAS-04"]["causa"].eq("error_processament:ValueError")].iloc[0]
    assert issue["documents_afectats"] == 1
    assert issue["denominador_percentatge"] == "documents_carregats"
    assert issue["documents_carregats_denominador"] == 7
    assert issue["documents_processats_denominador"] == 4
    assert issue["percentatge_documents_afectats"] == pytest.approx(100 / 7)
    focused = tables["SIG-04"].set_index("document_id").loc[target]
    assert focused["estat_document"] == "carregat_amb_error"
    assert focused["tipus_error"] == "ValueError"
    assert focused["linia_error"] == 123
    sig04 = tables["SIG-04"].set_index("document_id")
    assert sig04.loc[processed_target, "estat_document"] == "processat"
    assert sig04.loc["DOC-15C67CC6C98F04D0E99B296D", "estat_document"] == "no_carregat"


def test_mas06_export_keeps_all_discrepancy_rows_and_reconciles_count_and_magnitude():
    docs = pd.DataFrame([{
        "document_id": "DOC-A", "mostra_temporal": SAMPLE_DEVELOPMENT, "servei": "Gas",
        "plantilla_id": "fixture", "naturalesa_documental": "ordinaria",
        "estat_total_documental": "identificat", "completesa_monetaria": "parcial_no_concloent",
        "total_documental_eur": 10.0, "residual_documental_menys_components_eur": 0.0,
        "parametres_model_absents": (), "components_obligatoris_contracte": (),
        "components_condicionals_contracte": (), "components_condicionals_estat": (),
        "coincidencia_monetaria": "coincideix", "completesa_components_exigibles": "completa",
        "completesa_parametres_model": "completa", "aptitud_potencial_modelitzacio": "requereix_revisio",
    }])
    diffs = [0.006095] + [0.006354333333333333] * 12
    components = pd.DataFrame([{
        "document_id": "DOC-A", "hash_pdf": "f" * 64, "companyia": "Naturgy", "servei": "Gas",
        "plantilla_id": "fixture", "naturalesa_documental": "ordinaria", "data_emissio": pd.Timestamp("2024-01-01"),
        "component": "terme_variable_tram", "linia_origen": i + 1, "tram_id": f"row-{i}",
        "valor_numeric": 1.0, "unitat": "EUR", "import_calculat_eur": 1.01,
        "diferencia_calculada_eur": diff, "estat_validacio_aritmetica": "diferencia_revisable",
        "rol_valor": "component", "estat_extraccio": "extret", "quantitat": 1.0,
    } for i, diff in enumerate(diffs)])
    tables = _build_tables(pd.DataFrame(), docs, components, pd.DataFrame(), pd.DataFrame())
    table = tables["MAS-06"]
    detail = table.loc[table["tipus_registre"].eq("detall")]
    summary = table.loc[table["tipus_registre"].eq("resum")].iloc[0]
    assert len(detail) == summary["components_amb_diferencia_revisable"] == 13
    assert detail["diferencia_calculada_eur"].abs().sum() == pytest.approx(0.082347)
    assert summary["magnitud_abs_diferencies_eur"] == pytest.approx(0.082347)


def test_mass_individual_diagnostic_uses_selected_loaded_pdf_and_exposes_only_structured_cmp_tables():
    payload = _invoice("Total a pagar", "19,75", emission="Fecha de emision: 15/02/2026")
    result = construir_cmp_individual_des_del_lot(payload)
    assert result["document_id"] == f"DOC-{sha256_document(payload)[:24].upper()}"
    assert result["metadades"]["origen_data_emissio"] == "etiqueta_pdf"
    assert not result["reconstruccio"].empty
    assert not result["components"].empty
    assert "tokens_numerics" in result["context_cmp03"]
    assert "text_original_complet" in result  # només per render local; no s'incorpora a les exportacions MAS/SIG


def test_mass_screen_opens_cmp04_and_requires_review_before_download(monkeypatch):
    private_marker = "cmp04-synthetic@example.invalid"
    payload = _pdf_multiline(
        "Factura de gas\nNaturgy\nFecha de emisión: 15/02/2026\n"
        f"Contacto de factura: {private_marker}\nTotal a pagar: 19,75 EUR"
    )
    fingerprint = sha256_document(payload)
    review_key = f"mass_cmp04_review_{fingerprint}"
    confirm_key = f"mass_cmp04_confirm_{fingerprint}"
    download_key = f"mass_cmp04_download_{fingerprint}"
    downloads = {}

    def upload(label, **_kwargs):
        if label == "Selecciona PDFs de companyies energètiques":
            return [SimpleNamespace(getvalue=lambda: payload)]
        return None

    original_download = st.download_button

    def observe_download(*args, **kwargs):
        if kwargs.get("key") == download_key:
            downloads[download_key] = (kwargs["disabled"], kwargs["data"])
        return original_download(*args, **kwargs)

    monkeypatch.setattr(st, "file_uploader", upload)
    monkeypatch.setattr(st, "download_button", observe_download)
    screen = AppTest.from_file(str(Path(__file__).with_name("diagnostic_components_economics_batch.py")),
                               default_timeout=20).run()
    next(button for button in screen.button if button.label == "Processar lot localment").click().run()
    documents = screen.multiselect(key="mass_mas08_selected_documents")
    documents.select(f"DOC-{fingerprint[:24].upper()}").run()

    assert not screen.exception
    assert any(private_marker in item.value for item in screen.text)
    review = screen.text_area(key=review_key).value
    assert "Total a pagar" in review
    assert "[DADA PERSONAL ELIMINADA]" in review
    assert private_marker not in review
    assert not screen.checkbox(key=confirm_key).value
    assert downloads[download_key][0] is True

    edited = "Versió sintètica revisada: 19,75 EUR"
    screen.text_area(key=review_key).set_value(edited).run()
    assert downloads[download_key][0] is True
    screen.checkbox(key=confirm_key).check().run()
    assert not screen.exception
    disabled, exported = downloads[download_key]
    assert disabled is False
    assert exported.endswith(edited)
    assert private_marker not in exported
    assert "Total a pagar" not in exported


def test_mas09_tempo_happy_ignores_explicit_information_already_in_detail():
    text = ENDESA_TEMPO_HAPPY_SYNTHETIC + (
        "\nDesglose informativo de otros cargos incluidos en Varios: "
        "Bono Social 0,18 EUR; Alquiler del contador 0,74 EUR"
        "\nInformación sobre la regularización:"
    )
    report = processar_lot_documents([{"pdf_bytes": _pdf_multiline(text), "companyia": "Endesa"}])
    assert report["errors"] == 0
    rows = report["tables"]["MAS-09"].set_index("component")
    for component in ("altres_carregs", "regularitzacio"):
        assert rows.at[component, "estat_valor"] == "absent"
        assert rows.at[component, "estat_condicional"] == "indeterminat"
        assert rows.at[component, "evidencia_condicional"] == "sense_indici_condicional"
        assert pd.isna(rows.at[component, "valor_numeric"])
    assert rows.at["subtotal_altres", "valor_numeric"] == pytest.approx(0.92)
    assert rows.at["bo_social", "valor_numeric"] == pytest.approx(0.18)
    assert rows.loc["lloguer_comptador", "valor_numeric"].tolist() == pytest.approx([0.21, 0.53])
    assert report["documents"].iloc[0]["residual_documental_menys_components_eur"] == pytest.approx(0)


@pytest.mark.parametrize("heading", ["Otros conceptos gas", "Otros conceptos de gas:"])
def test_mas09_gas_section_heading_does_not_count_as_a_separate_charge(heading):
    text = NATURGY_ORDINARY_SYNTHETIC.replace("Otros conceptos gas", heading)
    report = processar_lot_documents([{"pdf_bytes": _pdf_multiline(text), "companyia": "Naturgy"}])
    assert report["errors"] == 0
    rows = report["tables"]["MAS-09"].set_index("component")
    assert rows.at["altres_carregs", "estat_condicional"] == "indeterminat"
    assert rows.at["altres_carregs", "evidencia_condicional"] == "sense_indici_condicional"
    assert rows.at["altres_carregs", "estat_valor"] == "absent"
    assert pd.isna(rows.at["altres_carregs", "valor_numeric"])
    assert rows.at["lloguer_comptador", "valor_numeric"] == pytest.approx(1.22)
    document = report["documents"].iloc[0]
    assert document["residual_documental_menys_components_eur"] == pytest.approx(0)
    assert document["completesa_monetaria"] == "completa_per_contracte"


def test_mas09_pvpc_section_heading_does_not_resolve_unlabelled_tranches():
    text = ENERGIA_XXI_PVPC_SYNTHETIC + "\nFecha emisión factura: 31/01/2026"
    report = processar_lot_documents([{"pdf_bytes": _pdf_multiline(text), "companyia": "Endesa"}])
    assert report["errors"] == 0
    rows = report["tables"]["MAS-09"]
    other = rows.loc[rows["component"].eq("altres_carregs")].iloc[0]
    assert other["evidencia_condicional"] == "sense_indici_condicional"
    assert pd.isna(other["valor_numeric"])
    for component in ("potencia_pvpc_tram_sense_etiqueta", "energia_pvpc_tram_sense_etiqueta"):
        unlabelled = rows.loc[rows["component"].eq(component)]
        assert len(unlabelled) == 2
        assert unlabelled["estat_condicional"].eq("indeterminat").all()
        assert unlabelled["estat_valor"].eq("ambiguu").all()
    document = report["documents"].iloc[0]
    assert document["residual_documental_menys_components_eur"] == pytest.approx(0)
    assert document["completesa_monetaria"] == "parcial_no_concloent"


@pytest.mark.parametrize("adjustment,expected_state,expected_class", [
    ("", "absencia_observada", "naturalesa_no_determinada"),
    ("Otros conceptos de gas\nCargo sin etiqueta 0,00 EUR", "absencia_indeterminada", "naturalesa_no_determinada"),
    ("Descuento no aplica", "no_aplicable_acreditat", "naturalesa_no_determinada"),
    ("Descuento contractual recurrente 0,00 EUR", "zero_explictit", "condicional_recurrent_acreditat"),
    ("Descuento 0,00 EUR 0,00 EUR", "ambigu_documental", "naturalesa_no_determinada"),
])
def test_documentary_absence_requires_bounded_complete_detail(adjustment, expected_state, expected_class):
    source = NATURGY_ORDINARY_SYNTHETIC.replace(
        "Término fijo", "Detalle de la factura\nTérmino fijo"
    ).replace("Base imponible", f"{adjustment}\nBase imponible")
    report = processar_lot_documents([{"pdf_bytes": _pdf_multiline(source), "companyia": "Naturgy"}])
    assert report["errors"] == 0
    mas09 = carregar_components_mas09_zip(exportar_informe_zip(report, nomes_desenvolupament=True))
    discount = mas09.loc[mas09["component"].eq("descompte")].iloc[0]
    assert discount["estat_documental_component"] == expected_state
    assert discount["classe_economica"] == expected_class
    if expected_state == "zero_explictit":
        assert discount["valor_numeric"] == 0
    else:
        assert pd.isna(discount["valor_numeric"])
    assert report["documents"].iloc[0]["residual_documental_menys_components_eur"] == pytest.approx(0)
    if expected_state == "absencia_observada":
        assert discount["estat_condicional"] == "indeterminat"
        assert discount["abast_detall_economic"].startswith("1:")
        assert discount["subtotals_detall_conciliats"] == "base_imposable_abans_iva|subtotal_gas"
        assert discount["import_ordinari_documentat_eur"] == pytest.approx(19.75)
        counts = report["tables"]["MAS-10"].loc[lambda t: t["component"].eq("descompte")]
        assert counts["documents_absencia_observada_mostra"].eq(1).all()
        assert counts["documents_denominador_component_aplicable"].eq(1).all()
    assert "iva" in set(report["tables"]["MAS-11"]["component_fiscal"])


def test_development_report_recalculates_aggregates_before_export():
    development = _pdf_multiline(NATURGY_ORDINARY_SYNTHETIC)
    reserved = _pdf_multiline(NATURGY_ORDINARY_SYNTHETIC.replace("15/02/2026", "15/05/2026"))
    post = _pdf_multiline(NATURGY_ORDINARY_SYNTHETIC.replace("15/02/2026", "15/03/2026"))
    unknown = _pdf_multiline(NATURGY_ORDINARY_SYNTHETIC.replace("Fecha emisión factura: 15/02/2026\n", ""))
    docs = [{"pdf_bytes": pdf, "companyia": "Naturgy"} for pdf in (development, reserved, post, unknown, development)]
    report = processar_lot_documents(docs)
    expected = processar_lot_documents([docs[0], docs[-1]])
    assert report["errors"] == 0
    assert len(report["documents"]) == 4
    assert report["tables"]["SIG-01"].iloc[0]["documents_auditats_denominador"] == 4
    for key in ("MAS-03", "MAS-04", "MAS-05", "MAS-06", "MAS-09", "MAS-10", "MAS-11", "SIG-01"):
        pd.testing.assert_frame_equal(
            report["tables_desenvolupament"][key].reset_index(drop=True),
            expected["tables_desenvolupament"][key].reset_index(drop=True),
        )
    scoped = carregar_components_mas09_zip(exportar_informe_zip(report, nomes_desenvolupament=True))
    assert set(scoped["hash_pdf"]) == {sha256_document(development)}
    assert scoped["mostra_temporal"].eq(SAMPLE_DEVELOPMENT).all()
    assert scoped["scope_fila"].eq("fitxer_duplicat_conservat").sum() == 1


@pytest.mark.parametrize("line,value_state,conditional,evidence,value", [
    ("Regularización", "absent", "indeterminat", "indici_textual_sense_import_inequivoc", None),
    ("Otros cargos 0,00 EUR", "zero_explictit", "activat", "component_extret", 0.0),
    ("Otros cargos no aplica", "no_aplicable_acreditat", "no_aplicable_acreditat", "no_aplicabilitat_explicita", None),
    ("Otros cargos 0,10 EUR 0,20 EUR", "ambiguu", "indeterminat", "component_present_ambiguu", None),
])
def test_mas09_reconciled_tempo_happy_distinguishes_conditional_evidence(line, value_state, conditional, evidence, value):
    text = ENDESA_TEMPO_HAPPY_SYNTHETIC + "\n" + line
    report = processar_lot_documents([{"pdf_bytes": _pdf_multiline(text), "companyia": "Endesa"}])
    assert report["errors"] == 0
    components = report["tables"]["MAS-09"].set_index("component")
    component = "regularitzacio" if line.startswith("Regularización") else "altres_carregs"
    row = components.loc[component]
    assert row["estat_valor"] == value_state
    assert row["estat_condicional"] == conditional
    assert row["evidencia_condicional"] == evidence
    if value is None:
        assert pd.isna(row["valor_numeric"])
    else:
        assert row["valor_numeric"] == value
    document = report["documents"].iloc[0]
    assert document["residual_documental_menys_components_eur"] == pytest.approx(0)
    if conditional == "indeterminat":
        assert component in document["components_condicionals_pendents"]
        assert document["completesa_monetaria"] == "parcial_no_concloent"


def test_focused_sign_audit_keeps_historical_normalized_and_reconciled_amounts_separate():
    fingerprint = "a" * 64
    history = pd.DataFrame([{
        "hash_pdf": fingerprint, "import_total": 29.63,
        "import_total_normalitzat": -29.63, "import_economic_signat_conciliat": 29.63,
    }])
    values = _historic_audit_values(history)[fingerprint]
    assert values["import_total_normalitzat"] == -29.63
    assert values["import_economic_signat_conciliat"] == 29.63
    conflict = pd.concat([history, history.assign(import_total_normalitzat=1.0)], ignore_index=True)
    assert _historic_audit_values(conflict)[fingerprint]["estat_import_total_normalitzat"] == "imports_historics_conflictius"


def test_mas08_recommends_a_small_development_sample_covering_distinct_missing_causes():
    incidents = pd.DataFrame([
        {"document_id": "DOC-A", "servei": "Gas", "plantilla_id": "N1", "naturalesa_documental": "ordinaria", "causa": "component_absent:terme_fix"},
        {"document_id": "DOC-A", "servei": "Gas", "plantilla_id": "N1", "naturalesa_documental": "ordinaria", "causa": "component_absent:iva"},
        {"document_id": "DOC-B", "servei": "Gas", "plantilla_id": "N1", "naturalesa_documental": "ordinaria", "causa": "component_absent:terme_fix"},
        {"document_id": "DOC-C", "servei": "Gas", "plantilla_id": "N1", "naturalesa_documental": "ordinaria", "causa": "parametre_absent:percentatge_iva"},
    ])
    plan = seleccionar_mostres_representatives_mas08(incidents)
    assert plan["document_id"].tolist() == ["DOC-A", "DOC-C"]
    assert plan.iloc[0]["causes_pendents_despres"] == 1
    assert plan.iloc[1]["causes_pendents_despres"] == 0
