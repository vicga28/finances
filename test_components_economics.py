import pandas as pd
import pytest

from components_economics import (
    anonimitzar_text_pdf,
    aplicar_classificacio_documental_document,
    aplicar_data_emissio_confirmada,
    carregar_acreditacions_data_emissio,
    clau_widget_data_emissio_cmp,
    construir_payload_text_revisat_cmp04,
    construir_diagnostic_cmp03,
    extreure_components_economics,
    extreure_data_emissio_explicita,
    identificador_documental_cmp,
    metadades_cmp03,
    netejar_text_pdf_diagnostic,
    reconstruir_total_des_de_components,
    seleccionar_text_economic,
    serialitzar_acreditacions_data_emissio,
)
from models_explicatius import (
    preveure_candidat_components_documentals,
    preparar_mostra_components_model_explicatiu,
)


def test_endesa_extracts_monetary_components_and_avoids_aggregate_double_count():
    text = """Factura de electricidad
Término de potencia 12,00 €
Término de energía 60,00 €
Punta 10,00 €
Llano 20,00 €
Valle 30,00 €
Descuento -5,00 €
Alquiler de contador 0,81 €
Impuesto electricidad 3,20 €
IVA 15,00 €
TOTAL FACTURA 86,01 €"""
    result = extreure_components_economics(
        text, companyia="Endesa", document_id="E-1", pagina=2,
        data_emissio="2025-01-03", data_disponibilitat="2025-01-04",
    )
    extracted = result[result["estat_extraccio"].eq("extret")]
    assert extracted.loc[extracted["component"].eq("descompte"), "valor_numeric"].iloc[0] == -5
    assert extracted.loc[extracted["component"].eq("preu_unitari"), "valor_numeric"].empty
    reconstruction = reconstruir_total_des_de_components(result).iloc[0]
    assert reconstruction["total_documental_eur"] == pytest.approx(86.01)
    # Energia agregada (60) i P1/P2/P3 (60) no es compten dues vegades.
    assert reconstruction["components_extrets_eur"] == pytest.approx(86.01)
    assert reconstruction["estat_reconstruccio"] == "parcial_no_concloent"


def test_naturgy_preserves_unit_rate_conversion_and_regularization_as_distinct_dimensions():
    text = """Factura gas
Término fijo 8,00 €
Término variable 25,00 €
Precio variable 0,08 €/kWh
Factor de conversión 11,70 kWh/m³
Alquiler de contador 0,50 €
Impuesto hidrocarburos 1,20 €
IVA 7,35 €
TOTAL IVA 7,35 €
Abono por regularización
Total a pagar 42,05 €"""
    result = extreure_components_economics(text, companyia="Naturgy", document_id="N-1")
    nature = result["naturalesa_documental"].iloc[0]
    cause = result["causa_documental"].iloc[0]
    assert (nature, cause) == ("abonament", "regularitzacio")
    rate = result.loc[result["component"].eq("preu_unitari")].iloc[0]
    conversion = result.loc[result["component"].eq("factor_conversio")].iloc[0]
    assert rate["valor_numeric"] == pytest.approx(0.08)
    assert rate["rol_valor"] == "preu_unitari"
    assert rate["unitat"] == "EUR/kWh"
    assert rate["unitat_original"] == "kWh"
    assert conversion["valor_numeric"] == pytest.approx(11.7)
    assert conversion["rol_valor"] == "factor_conversio"
    assert result.loc[result["component"].eq("total_factura"), "valor_numeric"].iloc[0] == pytest.approx(42.05)
    iva_subtotal = result.loc[result["component"].eq("subtotal_iva")].iloc[0]
    assert iva_subtotal["rol_valor"] == "subtotal"
    assert not iva_subtotal["incloure_en_reconstruccio"]


def test_missing_and_ambiguous_values_remain_absent_or_reviewable_not_zero():
    result = extreure_components_economics(
        "Factura de electricidad\nTérmino de potencia 5,00 € y 6,00 €",
        companyia="Endesa", document_id="E-ambiguous",
    )
    power = result.loc[result["component"].eq("terme_potencia")].iloc[0]
    absent_energy = result.loc[result["component"].eq("terme_energia")].iloc[0]
    assert power["estat_extraccio"] == "ambiguu"
    assert pd.isna(power["valor_numeric"])
    assert absent_energy["estat_extraccio"] == "absent"
    assert pd.isna(absent_energy["valor_numeric"])
    assert "no implica zero" in absent_energy["motiu_absencia"]


def test_regularization_without_credit_evidence_does_not_become_credit_nature():
    result = extreure_components_economics(
        "Factura de electricidad\nEsta factura regulariza su lectura anterior\nRegularización de lectura 4,25 €",
        companyia="Endesa", document_id="E-reg",
    )
    assert set(result["naturalesa_documental"]) == {"regularitzacio"}
    assert set(result["causa_documental"]) == {"regularitzacio"}


def test_isolated_regularization_word_is_not_sufficient_classification_evidence():
    result = extreure_components_economics(
        "Factura de electricidad\nRegularización 4,25 €",
        companyia="Endesa", document_id="E-uncertain",
    )
    assert set(result["naturalesa_documental"]) == {"ordinaria"}
    assert set(result["causa_documental"]) == {"no_identificada"}


def test_component_training_is_asof_and_candidate_stays_pending_without_required_evidence():
    records = []
    for i, amount in enumerate((8.0, 9.0, 10.0)):
        records.append(extreure_components_economics(
            f"Factura gas\nTérmino fijo {amount:.2f} €\nTérmino variable 20,00 €\nTotal a pagar 30,00 €",
            companyia="Naturgy", document_id=f"N-{i}",
            data_emissio=f"2025-0{i + 1}-02", data_disponibilitat=f"2025-0{i + 1}-03",
            duplicat_exclos=i == 2,
        ))
    frame = pd.concat(records, ignore_index=True)
    detail = preparar_mostra_components_model_explicatiu(
        frame, servei="Gas", data_origen="2025-04-01",
    )
    assert detail["mostra"]["document_id"].nunique() == 2
    candidate = preveure_candidat_components_documentals(
        frame, servei="Gas", data_origen="2025-04-01",
        components_requerits=("terme_fix", "terme_variable"),
    )
    assert candidate["complet"] is False
    assert candidate["import_total_estimat_eur"] is None
    assert candidate["estat_prediccio"] == "pendent"


def test_extraction_distinguishes_explicit_zero_absence_ambiguity_and_documented_non_applicability():
    text = """Factura eléctrica
TOTAL FACTURA 0,00 EUR
Término de potencia 4,00 EUR y 5,00 EUR
IVA no aplica"""
    result = extreure_components_economics(text, companyia="Endesa", document_id="E-state")
    total = result.loc[result["component"].eq("total_factura")].iloc[0]
    power = result.loc[result["component"].eq("terme_potencia")].iloc[0]
    vat = result.loc[result["component"].eq("iva")].iloc[0]
    energy = result.loc[result["component"].eq("terme_energia")].iloc[0]
    assert total["estat_extraccio"] == "extret"
    assert total["estat_valor"] == "zero_explictit"
    assert total["valor_numeric"] == 0
    assert power["estat_extraccio"] == "ambiguu"
    assert pd.isna(power["valor_numeric"])
    assert vat["estat_extraccio"] == "no_aplicable_acreditat"
    assert pd.isna(vat["valor_numeric"])
    assert energy["estat_extraccio"] == "absent"
    assert pd.isna(energy["valor_numeric"])


def test_extractor_keeps_amount_rate_quantity_percentage_factor_and_tax_base_roles_separate():
    result = extreure_components_economics(
        """Factura eléctrica
Base imponible 100,00 EUR
IVA 21%
Potencia contratada 4,60 kW
Precio energía 0,08 EUR/kWh
Término de potencia 12,00 EUR""",
        companyia="Endesa", document_id="E-roles",
    )
    gas = extreure_components_economics(
        "Factura gas\nFactor de conversión 11,70 kWh/m³",
        companyia="Naturgy", document_id="N-factor",
    )
    base = result.loc[result["component"].eq("base_imposable")].iloc[0]
    percent = result.loc[result["component"].eq("percentatge_iva")].iloc[0]
    quantity = result.loc[result["component"].eq("potencia_contractada")].iloc[0]
    rate = result.loc[result["component"].eq("preu_unitari")].iloc[0]
    factor = gas.loc[gas["component"].eq("factor_conversio")].iloc[0]
    assert (base["rol_valor"], base["valor_numeric"], base["unitat"]) == ("subtotal", 100.0, "EUR")
    assert (percent["rol_valor"], percent["valor_numeric"], percent["unitat"]) == ("percentatge", 21.0, "%")
    assert (quantity["rol_valor"], quantity["valor_numeric"], quantity["unitat"]) == ("quantitat", 4.6, "kW")
    assert (rate["rol_valor"], rate["valor_numeric"], rate["unitat"]) == ("preu_unitari", 0.08, "EUR/kWh")
    assert (factor["rol_valor"], factor["valor_numeric"], factor["unitat"]) == ("factor_conversio", 11.7, "kWh/m³")


def test_reconstruction_does_not_sum_repeated_components_or_overlapping_energy_families():
    result = extreure_components_economics(
        """Factura eléctrica
Término de potencia 8,00 EUR
Término de potencia 8,00 EUR
Happy 10,00 EUR
P1 4,00 EUR
Total factura 30,00 EUR""",
        companyia="Endesa", document_id="E-overlap",
    )
    reconstruction = reconstruir_total_des_de_components(result).iloc[0]
    assert reconstruction["components_repetits_ambigus"] == 2
    assert reconstruction["components_energia_superposats_ambigus"] == 2
    assert reconstruction["components_extrets_eur"] is None or pd.isna(reconstruction["components_extrets_eur"])


def test_cmp03_has_only_minimal_economic_tokens_and_marks_heldout_period():
    components = extreure_components_economics(
        "TOTAL A PAGAR 42,05 EUR 41,00 EUR", companyia="Naturgy", document_id="N-safe",
        data_emissio="2026-06-14",
    )
    contexts = construir_diagnostic_cmp03(
        components,
        [{"pagina": 1, "bbox": (40, 100, 300, 120), "page_width": 600,
          "page_height": 800, "text": "TOTAL A PAGAR 42,05 EUR 41,00 EUR CUPS ES12345678901234567890"}],
        document_id="N-safe", companyia="Naturgy", plantilla_id="plantilla-test",
        data_emissio="2026-06-14",
    )
    assert not contexts.empty
    assert set(contexts["mostra_temporal"]) == {"reserva_2026_05_10_exclosa_dajust"}
    assert "42,05" in contexts.iloc[0]["tokens_numerics"]
    assert "ES12345678901234567890" not in contexts.to_string()
    assert "CUPS" not in contexts.to_string()


def test_cmp03_metadata_extracts_only_explicit_emission_and_masks_template_signature():
    metadata = metadades_cmp03([
        (1, "Naturgy\nFecha de emisión: 14/12/2024\nTotal a pagar"),
    ])
    assert metadata["data_emissio"] == pd.Timestamp("2024-12-14")
    assert metadata["mostra_temporal"] == "desenvolupament_fins_2026_02"
    assert metadata["plantilla_id"].startswith("plantilla-")
    missing = metadades_cmp03([(1, "Factura Naturgy sin fecha explícita")])
    assert pd.isna(missing["data_emissio"])
    assert missing["mostra_temporal"] == "data_emissio_absent_no_apta_per_ajust_empiric"


@pytest.mark.parametrize("label,value", [
    ("Fecha de emisión de la factura", "27 de enero de 2026"),
    ("FECHA EXPEDICIÓN FACTURA", "2026-01-27"),
    ("Data d'emissió", "27/01/2026"),
    ("Fecha emisión factura", "27.ene.2026"),
])
def test_lateral_issue_date_accepts_explicit_spanish_catalan_and_linebreak_variants(label, value):
    metadata = metadades_cmp03([(1, f"Energía XXI\n{label}:\n{value}")], companyia="Endesa")
    assert metadata["data_emissio"] == pd.Timestamp("2026-01-27")
    assert metadata["origen_data_emissio"] == "etiqueta_pdf"


@pytest.mark.parametrize("text", [
    "Fecha de cargo: 27/01/2026",
    "Periodo de consumo: 27/01/2026 a 28/02/2026",
    "Fecha de contrato: 27/01/2026",
])
def test_lateral_issue_date_does_not_infer_from_charge_period_or_contract(text):
    assert pd.isna(extreure_data_emissio_explicita(text))


def test_manual_issue_date_accreditations_roundtrip_by_fingerprint_and_reject_conflicts():
    first = "a" * 64
    second = "b" * 64
    payload = serialitzar_acreditacions_data_emissio({first: "2026-01-27", second: "2024-12-14"})
    assert carregar_acreditacions_data_emissio(payload) == {
        first: "2026-01-27", second: "2024-12-14",
    }
    conflict = serialitzar_acreditacions_data_emissio([
        {"fingerprint_sha256": first, "data_emissio": "2026-01-27"},
        {"fingerprint_sha256": first, "data_emissio": "2026-01-28"},
    ])
    assert carregar_acreditacions_data_emissio(conflict) == {}


def test_naturgy_contextual_amounts_without_currency_preserve_signs_and_roles():
    text = """Factura gas
Importe total -29,63
Base imponible -28,04
IVA 5 | -28,04 | 5 | -1,40
Hidrocarburos -434 0,002340 -1,01; kWh"""
    result = extreure_components_economics(text, companyia="Naturgy", document_id="N-sintetic-context")

    total = result.loc[result["component"].eq("total_factura")].iloc[0]
    bases = result.loc[result["component"].eq("base_imposable")]
    tax = result.loc[result["component"].eq("iva")].iloc[0]
    percent = result.loc[result["component"].eq("percentatge_iva")].iloc[0]
    quantity = result.loc[result["component"].eq("quantitat_impost_hidrocarburs")].iloc[0]
    rate = result.loc[result["component"].eq("preu_unitari_impost_hidrocarburs")].iloc[0]
    hydrocarbon = result.loc[result["component"].eq("impost_hidrocarburs")].iloc[0]

    assert total["valor_numeric"] == pytest.approx(-29.63)
    assert total["unitat"] == "EUR" and "sense símbol EUR" in total["unitat_original"]
    # La base surt en dues seccions: no s'elimina cap valor ni s'escull un
    # valor silenciosament per a reconstruir components.
    assert sorted(bases["valor_numeric"].tolist()) == pytest.approx([-28.04, -28.04])
    assert tax["valor_numeric"] == pytest.approx(-1.40)
    assert percent["valor_numeric"] == pytest.approx(5.0)
    assert percent["valor_original"] == "5 | 5"
    assert quantity["valor_numeric"] == pytest.approx(-434)
    assert quantity["unitat"] == "kWh"
    assert rate["valor_numeric"] == pytest.approx(0.002340)
    assert rate["unitat"] == "EUR/kWh"
    assert hydrocarbon["valor_numeric"] == pytest.approx(-1.01)
    signed_amounts = result.loc[
        result["rol_valor"].isin({"total", "subtotal", "component"}) & result["valor_numeric"].notna(),
        "valor_numeric",
    ]
    assert all(value < 0 for value in signed_amounts)
    assert set(result["naturalesa_documental"]) == {"ordinaria"}
    assert set(result["causa_documental"]) == {"no_identificada"}


def test_negative_amount_without_credit_evidence_does_not_infer_credit_or_cause():
    result = extreure_components_economics(
        "Factura gas\nImporte total -29,63", companyia="Naturgy", document_id="N-negative",
    )
    assert set(result["naturalesa_documental"]) == {"ordinaria"}
    assert set(result["causa_documental"]) == {"no_identificada"}
    assert "abonament" not in set(result["naturalesa_documental"])


def test_generic_tax_percentage_is_not_reported_as_vat():
    result = extreure_components_economics(
        "Factura electricidad\nImpuesto electricidad 5%", companyia="Endesa", document_id="E-tax-rate",
    )
    vat_percent = result.loc[result["component"].eq("percentatge_iva")].iloc[0]
    assert vat_percent["estat_extraccio"] == "absent"
    assert pd.isna(vat_percent["valor_numeric"])


def test_repeated_identical_invoice_totals_across_pages_are_deduplicated_and_reported():
    first = extreure_components_economics(
        "Importe total -29,63", companyia="Naturgy", document_id="N-two-pages", pagina=1,
    )
    second = extreure_components_economics(
        "Importe total -29,63", companyia="Naturgy", document_id="N-two-pages", pagina=2,
    )
    combined = pd.concat([first, second], ignore_index=True)
    reconstruction = reconstruir_total_des_de_components(combined).iloc[0]
    assert reconstruction["total_documental_eur"] == pytest.approx(-29.63)
    assert reconstruction["totals_repetits_deduplicats"] == 1
    assert reconstruction["totals_ambigus"] == 0


def test_conflicting_totals_remain_ambiguous_instead_of_selecting_one():
    first = extreure_components_economics(
        "Importe total -29,63", companyia="Naturgy", document_id="N-conflicting", pagina=1,
    )
    second = extreure_components_economics(
        "Importe total 29,63", companyia="Naturgy", document_id="N-conflicting", pagina=2,
    )
    reconstruction = reconstruir_total_des_de_components(pd.concat([first, second], ignore_index=True)).iloc[0]
    assert pd.isna(reconstruction["total_documental_eur"])
    assert reconstruction["totals_ambigus"] == 1


def test_cmp03_exports_extracted_roles_and_context_without_raw_pdf_text():
    text = "Factura gas\nImporte total -29,63\nBase imponible -28,04"
    components = extreure_components_economics(text, companyia="Naturgy", document_id="N-cmp03")
    contexts = construir_diagnostic_cmp03(
        components,
        [{"pagina": 1, "bbox": (10, 20, 200, 80), "page_width": 400, "page_height": 800,
          "text": "Importe total -29,63 Base imponible -28,04 CUPS ES12345678901234567890"}],
        document_id="N-cmp03", companyia="Naturgy", plantilla_id="plantilla-sintetica",
        data_emissio="2023-02-10",
    )
    total_context = contexts.loc[contexts["component"].eq("total_factura")].iloc[0]
    assert total_context["rol_valor"] == "total"
    assert total_context["valor_numeric"] == pytest.approx(-29.63)
    assert total_context["seccio_economica"] == "total_factura"
    assert total_context["familia_context"] == "resum_documental"
    assert "29,63" in total_context["tokens_numerics"]
    assert "CUPS" not in contexts.to_string()
    assert "ES12345678901234567890" not in contexts.to_string()


def test_anonimitzacio_cmp04_preserves_economic_tokens_and_redacts_personal_data():
    original = (
        "TOTAL FACTURA -29,63 €\nIVA 5% sobre base -28,04\n"
        "CUPS: ES12345678901234567890\nIBAN: ES12 1234 5678 9012 3456 7890\n"
        "DNI: 12345678Z\nTitular: Ana Pérez\nDirección: Calle Mayor 1\n"
        "Teléfono: 612345678\nEmail: ana@example.invalid\n"
    )
    anonymized = anonimitzar_text_pdf(original)
    assert anonymized.count("\n") == original.count("\n")
    assert "TOTAL FACTURA -29,63 €" in anonymized
    assert "IVA 5% sobre base -28,04" in anonymized
    assert "ES12345678901234567890" not in anonymized
    assert "ES12 1234 5678 9012 3456 7890" not in anonymized
    assert "12345678Z" not in anonymized
    assert "Ana Pérez" not in anonymized
    assert "Calle Mayor 1" not in anonymized
    assert "612345678" not in anonymized
    assert "ana@example.invalid" not in anonymized
    assert anonymized.count("[DADA PERSONAL ELIMINADA]") >= 7


NATURGY_RECTIFICATIVE_SYNTHETIC = """Factura rectificativa
Fecha de emisión: 10.02.2023
Resumen
Importe total
-29,63€
Gas
-28,04€
IVA
-1,40€
Otros conceptos
-0,19€
Detalle de tu factura
Concepto
Cálculo
Importe
Tarifa TUR 1
121 días
Consumo gas
Período de 11.08.2022 a 30.09.2022
-104 kWh
0,058283€/kWh
-6,06€
Período de 01.10.2022 a 09.12.2022
-330 kWh
0,063555€/kWh
-20,97€
Impuesto Especial sobre hidrocarburos
-434 kWh
0,002340€/kWh
-1,01€
Base imponible
-28,04€
Total IVA Reducido 5%
-28,04€
5%
-1,40€
Otros conceptos gas
Intereses moratorios (3%) 1
-0,19€
Lecturas físicas del documento: 0 m3 y 0 kWh
Peajes informativos 0,00€"""


ENDESA_TEMPO_HAPPY_SYNTHETIC = """Factura de electricidad Tempo Happy
Fecha emisión factura: 12/03/2024
Resumen
Potencia
16,83 €
Energía
20,68 €
Varios
0,92 €
Impuestos
9,21 €
Total
47,64 €
DETALLE DE LA FACTURA
Consumo comercial
Pot.Punta 4,600 kW x 0,099793 Eur/kW x 28 días .... 12,85 €
Pot. Valle 4,600 kW x 0,030929 Eur/kW x 28 días .... 3,98 €
Horas Happy de mayor consumo 36,002 kWh x 0,000000 Eur/kWh .... 0,00 €
Resto de horas 19,062 kWh x 0,327130 Eur/kWh .... 6,24 €
Resto de horas 44,163 kWh x 0,327081 Eur/kWh .... 14,44 €
Consumo tarifario de acceso
P1 21,40 kWh
P2 28,09 kWh
P3 49,74 kWh
Financiación Bono Social 28 días x 0,006282 Eur/día .... 0,18 €
Alquiler del contador (8 días x 0,026557 Eur/día) .... 0,21 €
Alquiler del contador (20 días x 0,026557 Eur/día) .... 0,53 €
Impuesto electricidad (37,69 Eur X 2,5 %) .... 0,94 €
IVA normal 21 % s/ 39,37 .... 8,27 €
TOTAL
47,64 €"""


NATURGY_ORDINARY_SYNTHETIC = """Factura de gas
Gas & Power
Fecha emisión factura: 15/02/2026
Fecha de cargo: 20/02/2026
Periodo de consumo: 04/12/2025 a 05/02/2026
Término fijo
64 días
0,129205 EUR/día
8,27€
Consumo gas
Periodo de 04.12.2025 a 31.12.2025
55 kWh
0,045038 EUR/kWh
2,48 €
Periodo de 01.01.2026 a 05.02.2026
94 kWh
0,042596 EUR/kWh
4,00€
Impuesto Especial sobre hidrocarburos 149 kWh x 0,002340 EUR/kWh 0,35 €
Otros conceptos gas
Alquiler de contador
64días
0,019068EUR/día
1,22 €
Total gas
16,32 EUR
Base imponible
16,32 EUR
Total IVA 21%
16,32 EUR
21%
3,43 €
Total a pagar
19,75 EUR"""


ENERGIA_XXI_PVPC_SYNTHETIC = """Factura de electricidad PVPC
Energía XXI
Fecha de cargo: 03/02/2026
Periodo de consumo: 20/12/2025 a 19/01/2026
IMPORTE FACTURA:
32,17 EUR
RESUMEN DE LA FACTURA
Por potencia contratada
11,81 EUR
Por energía consumida
12,23 EUR
Impuesto electricidad
1,25 EUR
Alquiler del contador
0,80 EUR
Otros
0,50 EUR
IVA normal
5,58 EUR
TOTAL IMPORTE FACTURA
32,17 EUR
Facturación por potencia contratada ("TÉRMINO FIJO")
11,81 EUR
Importe por peajes de transporte y distribución y cargos:
P1 (Punta-Llano) 4,600 kW x 26,930550 Eur/kW y año x (11 /365) días ... 3,73 EUR
P1 (Punta-Llano) 4,600 kW x 27,704413 Eur/kW y año x (19 /365) días ... 6,64 EUR
P3 (valle) 4,600 kW x 0,697588 Eur/kW y año x (11 /365) días ... 0,10 EUR
P3 (valle) 4,600 kW x 0,725423 Eur/kW y año x (19 /365) días ... 0,17 EUR
4,600 kW x 3,113 Eur/kW y año x (11 /365) días ... 0,43 EUR
4,600 kW x 3,113 Eur/kW y año x (19 /365) días ... 0,74 EUR
Facturación por energía consumida ("TÉRMINO VARIABLE")
12,23 EUR
Importe por peajes de transporte y distribución y cargos:
P1 (punta) 7,660 kWh x 0,092539 Eur/kWh ... 0,71 EUR
P1 (punta) 11,870 kWh x 0,097553 Eur/kWh ... 1,16 EUR
8,190 kWh x 0,028201 Eur/kWh ... 0,23 EUR
10,530 kWh x 0,029267 Eur/kWh ... 0,31 EUR
P3 (valle) 10,560 kWh x 0,002994 Eur/kWh ... 0,03 EUR
P3 (valle) 28,140 kWh x 0,003292 Eur/kWh ... 0,09 EUR
Costes de la energía
................................. 9,70 €
Financiación Bono Social
11 días x 0,012742 Eur/día x 1,000000 ... 0,14 EUR
Financiación Bono Social
19 días x 0,019121 Eur/día x 1,000000 ... 0,36 EUR
Impuesto electricidad: (24,54 EUR X 5,1126963 %) ... 1,25 EUR
Alquiler del contador:
(11 días x 0,026630 Eur/día) ... 0,29 EUR
Alquiler del contador:
(19 días x 0,026630 Eur/día) ... 0,51 EUR
IVA normal: 21 % s/ 26,59 ... 5,58 EUR
TOTAL IMPORTE FACTURA
32,17 EUR"""


def test_naturgy_rectificativa_multiline_economic_reconstruction_uses_detail_only():
    components = extreure_components_economics(
        NATURGY_RECTIFICATIVE_SYNTHETIC,
        companyia="Naturgy",
        document_id="DOC-NATURGY-RECT-TEST",
    )
    metadata = metadades_cmp03([(1, NATURGY_RECTIFICATIVE_SYNTHETIC)], companyia="Naturgy")
    assert metadata["data_emissio"] == pd.Timestamp("2023-02-10")
    assert metadata["plantilla_id"] == "plantilla-naturgy-rectificativa"
    assert set(components["naturalesa_documental"]) == {"rectificativa"}
    assert set(components["causa_documental"]) == {"regularitzacio"}

    tranches = components.loc[
        components["component"].eq("terme_variable_tram") & components["rol_valor"].eq("component")
    ].sort_values("linia_origen")
    assert tranches["valor_numeric"].tolist() == pytest.approx([-6.06, -20.97])
    assert tranches["quantitat"].tolist() == pytest.approx([-104, -330])
    assert tranches["preu_unitari"].tolist() == pytest.approx([0.058283, 0.063555])
    assert sum(tranches["quantitat"].tolist()) == pytest.approx(-434)
    assert sum(tranches["valor_numeric"].tolist()) == pytest.approx(-27.03)

    hydrocarbon = components.loc[
        components["component"].eq("impost_hidrocarburs") & components["rol_valor"].eq("component")
    ].iloc[0]
    assert hydrocarbon["valor_numeric"] == pytest.approx(-1.01)
    assert hydrocarbon["quantitat"] == pytest.approx(-434)
    assert hydrocarbon["unitat_quantitat"] == "kWh"
    assert hydrocarbon["preu_unitari"] == pytest.approx(0.002340)

    physical = components.loc[components["component"].isin({"consum_fisic_m3", "consum_fisic_kwh"})]
    assert set(physical["component"]) == {"consum_fisic_m3", "consum_fisic_kwh"}
    assert set(physical["valor_numeric"]) == {0.0}

    fixed_term = components.loc[components["component"].eq("terme_fix")].iloc[0]
    assert fixed_term["estat_extraccio"] == "absent"
    assert pd.isna(fixed_term["valor_numeric"])

    reconstruction = reconstruir_total_des_de_components(components).iloc[0]
    assert reconstruction["total_documental_eur"] == pytest.approx(-29.63)
    assert reconstruction["components_extrets_eur"] == pytest.approx(-29.63)
    assert reconstruction["diferencia_documental_menys_components_eur"] == pytest.approx(0)
    assert reconstruction["components_energia_superposats_ambigus"] == 0
    assert reconstruction["components_extrets_eur"] == pytest.approx(-29.63)
    assert components.loc[components["component"].eq("base_imposable") &
                          components["valor_numeric"].eq(-28.04), "rol_valor"].eq("subtotal").any()
    informative_toll = components.loc[
        components["component"].eq("altres_carregs") & components["etiqueta_origen"].eq("Peajes")
    ].iloc[0]
    assert informative_toll["estat_extraccio"] == "ambiguu"
    assert "informatiu" in informative_toll["motiu_absencia"]


def test_endesa_tempo_happy_reconstructs_detail_without_summing_summary_twice():
    components = extreure_components_economics(
        ENDESA_TEMPO_HAPPY_SYNTHETIC,
        companyia="Endesa",
        document_id="DOC-ENDESA-TEMPO-TEST",
    )
    metadata = metadades_cmp03([(1, ENDESA_TEMPO_HAPPY_SYNTHETIC)], companyia="Endesa")
    assert metadata["data_emissio"] == pd.Timestamp("2024-03-12")
    assert metadata["plantilla_id"] == "plantilla-endesa-tempo-happy"
    assert metadata["comercialitzadora_emissora"] == "Endesa"
    assert metadata["servei"] == "Electricitat"

    happy = components.loc[components["component"].eq("energia_happy")].iloc[0]
    assert happy["valor_numeric"] == 0
    assert happy["estat_valor"] == "zero_explictit"
    punta = components.loc[components["component"].eq("potencia_punta")].iloc[0]
    assert punta["valor_numeric"] == pytest.approx(12.85)
    assert punta["quantitat"] == pytest.approx(4.6)
    assert punta["preu_unitari"] == pytest.approx(0.099793)
    assert punta["dies"] == pytest.approx(28)
    assert punta["unitat_preu"] == "kW"

    restos = components.loc[components["component"].eq("energia_resto")]
    assert sorted(restos["valor_numeric"].tolist()) == pytest.approx([6.24, 14.44])
    assert sum(restos["quantitat"].tolist()) == pytest.approx(63.225)
    access_consumption = components.loc[
        components["component"].isin({"consum_acces_p1", "consum_acces_p2", "consum_acces_p3"})
    ]
    assert access_consumption.set_index("component")["valor_numeric"].to_dict() == pytest.approx({
        "consum_acces_p1": 21.40, "consum_acces_p2": 28.09, "consum_acces_p3": 49.74,
    })
    assert not access_consumption["incloure_en_reconstruccio"].any()
    lloguers = components.loc[components["component"].eq("lloguer_comptador")]
    assert sorted(lloguers["valor_numeric"].tolist()) == pytest.approx([0.21, 0.53])
    assert components.loc[components["component"].eq("bo_social"), "valor_numeric"].iloc[0] == pytest.approx(0.18)
    assert components.loc[components["component"].eq("impost_electric"), "valor_numeric"].iloc[0] == pytest.approx(0.94)
    assert components.loc[components["component"].eq("iva"), "valor_numeric"].eq(8.27).any()

    reconstruction = reconstruir_total_des_de_components(components).iloc[0]
    assert reconstruction["total_documental_eur"] == pytest.approx(47.64)
    assert reconstruction["components_extrets_eur"] == pytest.approx(47.64)
    assert reconstruction["diferencia_documental_menys_components_eur"] == pytest.approx(0)
    assert reconstruction["components_repetits_ambigus"] == 0
    assert reconstruction["totals_repetits_deduplicats"] == 1


def test_endesa_multiline_component_rate_and_amount_remain_associated():
    text = """DETALLE DE LA FACTURA
Pot.Punta 4,600 kW x 0,099793 Eur/kW
x 28 días .... 12,85 €"""
    components = extreure_components_economics(text, companyia="Endesa", document_id="DOC-MULTILINE")
    punta = components.loc[components["component"].eq("potencia_punta")].iloc[0]
    assert punta["valor_numeric"] == pytest.approx(12.85)
    assert punta["quantitat"] == pytest.approx(4.6)
    assert punta["preu_unitari"] == pytest.approx(0.099793)
    assert punta["dies"] == pytest.approx(28)
    assert punta["procedencia_extraccio"] == "component_i_import_en_linies_adjacent"


def test_cmp04_identity_metadata_text_cleanup_and_economic_export_are_stable():
    fingerprints = [
        __import__("hashlib").sha256(item.encode("utf-8")).hexdigest()
        for item in ("doc-nat-1", "doc-nat-2", "doc-end-1", "doc-end-2")
    ]
    ids = [identificador_documental_cmp(item) for item in fingerprints]
    assert len(set(ids)) == 4
    assert identificador_documental_cmp(fingerprints[0]) == ids[0]

    metadata = metadades_cmp03(
        [(1, "Energía XXI\nFecha emisión factura: 12/03/2024")],
        companyia="Endesa", comercialitzadora_emissora="Energía XXI",
    )
    assert metadata["companyia_grup"] == "Endesa"
    assert metadata["servei"] == "Electricitat"
    assert metadata["comercialitzadora_emissora"] == "Energía XXI"
    assert metadata["data_emissio"] == pd.Timestamp("2024-03-12")
    assert metadata["plantilla_id"].startswith("plantilla-")
    assert metadata["plantilla_id"] != "plantilla-endesa-tempo-happy"

    naturgy = metadades_cmp03([(1, "Fecha de emisión: 10.02.2023")], companyia="Naturgy")
    assert naturgy["data_emissio"] == pd.Timestamp("2023-02-10")
    assert naturgy["servei"] == "Gas"

    cleaned = netejar_text_pdf_diagnostic("TOTAL -29,63 €\n\x00Código QR: ABC123\nPunta\u200b 12,85 €\n")
    assert "Código QR" not in cleaned
    assert "\x00" not in cleaned and "\u200b" not in cleaned
    assert "TOTAL -29,63 €" in cleaned and "Punta 12,85 €" in cleaned

    from invoice_reader import compact_text, normalize_text

    adjacent = "Importe total\n-29,63€"
    assert normalize_text(adjacent) == adjacent
    assert compact_text(adjacent) == "Importe total -29,63€"
    adjacent_component = extreure_components_economics(
        adjacent, companyia="Naturgy", document_id=ids[0],
    )
    adjacent_total = adjacent_component.loc[
        adjacent_component["component"].eq("total_factura")
    ].iloc[0]
    assert adjacent_total["valor_numeric"] == pytest.approx(-29.63)
    assert adjacent_total["procedencia_extraccio"] == "etiqueta_i_import_en_linies_adjacent"

    payload = construir_payload_text_revisat_cmp04({
        "document_id": ids[0], "data_emissio": "2023-02-10", "companyia_grup": "Naturgy",
        "servei": "Gas", "comercialitzadora_emissora": "Naturgy",
        "plantilla_id": "plantilla-naturgy-rectificativa",
    }, "Importe total -29,63€")
    assert f"Document: {ids[0]}" in payload
    assert "Data d'emissió: 2023-02-10" in payload
    assert "Servei: Gas" in payload and "Naturgy" in payload
    assert payload.endswith("Importe total -29,63€")

    safe = seleccionar_text_economic(
        "Titular: Persona Sintética\nNúmero de contrato: 123456\nImporte total\n-29,63€\n"
        "Domicilio: Calle Sintética 1\nIVA 5%\n-1,40€"
    )
    assert "Importe total" in safe and "-29,63€" in safe and "IVA 5%" in safe
    assert "Persona Sintética" not in safe and "123456" not in safe and "Calle Sintética" not in safe

    redacted = anonimitzar_text_pdf(
        "Nº de cliente: 12345678\nNúmero de contador: ABC12345\nReferencia de mandato SEPA: XYZ98765\n"
        "CUPS: ES12345678901234567890\nTotal -29,63 €"
    )
    assert "12345678" not in redacted and "ABC12345" not in redacted
    assert "XYZ98765" not in redacted and "ES12345678901234567890" not in redacted
    assert redacted.count("\n") == 4


def test_naturgy_ordinary_reconstructs_daily_components_with_contextual_fields():
    metadata = metadades_cmp03([(1, NATURGY_ORDINARY_SYNTHETIC)], companyia="Naturgy")
    assert metadata["data_emissio"] == pd.Timestamp("2026-02-15")
    assert metadata["mostra_temporal"] == "desenvolupament_fins_2026_02"
    assert metadata["plantilla_id"] == "plantilla-naturgy-gas-ordinaria-v1"
    assert metadata["comercialitzadora_emissora"] == "Gas & Power"

    components = extreure_components_economics(
        NATURGY_ORDINARY_SYNTHETIC, companyia="Naturgy", document_id="DOC-NAT-ORD-20260215",
        data_emissio=metadata["data_emissio"],
    )
    components["plantilla_id"] = metadata["plantilla_id"]
    fixed = components.loc[components["component"].eq("terme_fix")].iloc[0]
    rental = components.loc[components["component"].eq("lloguer_comptador")].iloc[0]
    assert fixed["valor_numeric"] == pytest.approx(8.27)
    assert fixed["quantitat"] == pytest.approx(64)
    assert fixed["dies"] == pytest.approx(64)
    assert fixed["preu_unitari"] == pytest.approx(0.129205)
    assert fixed["procedencia_extraccio"] == "component_diari_multilinia_pdf"
    assert rental["valor_numeric"] == pytest.approx(1.22)
    assert rental["dies"] == pytest.approx(64)
    assert rental["preu_unitari"] == pytest.approx(0.019068)
    assert rental["procedencia_extraccio"] == "component_diari_multilinia_pdf"

    tranches = components.loc[components["component"].eq("terme_variable_tram")]
    assert sorted(tranches["valor_numeric"].tolist()) == pytest.approx([2.48, 4.00])
    hydro = components.loc[components["component"].eq("impost_hidrocarburs")].iloc[0]
    assert hydro["valor_numeric"] == pytest.approx(0.35)
    assert hydro["quantitat"] == pytest.approx(149)
    assert hydro["preu_unitari"] == pytest.approx(0.002340)
    assert components.loc[components["component"].eq("iva"), "valor_numeric"].iloc[0] == pytest.approx(3.43)

    reconstruction = reconstruir_total_des_de_components(components).iloc[0]
    assert reconstruction["total_documental_eur"] == pytest.approx(19.75)
    assert reconstruction["components_extrets_eur"] == pytest.approx(19.75)
    assert reconstruction["diferencia_documental_menys_components_eur"] == pytest.approx(0)
    assert reconstruction["components_obligatoris_contracte"] == (
        "terme_fix", "terme_variable_tram", "impost_hidrocarburs", "lloguer_comptador", "iva"
    )
    assert "potencia_punta" not in reconstruction["components_absents_contracte"]
    assert "altres_carregs" not in reconstruction["components_condicionals_pendents"]
    assert {"regularitzacio", "abonament", "descompte"}.issubset(
        set(reconstruction["components_condicionals_no_activats"])
    )
    assert not {"regularitzacio", "abonament", "descompte"}.intersection(
        reconstruction["components_condicionals_pendents"]
    )
    assert "altres_carregs" not in reconstruction["components_condicionals_pendents"]
    assert "altres_carregs" in reconstruction["components_condicionals_no_activats"]
    assert reconstruction["completesa_parametres_model"] == "completa"
    assert reconstruction["completesa_monetaria"] == "completa_per_contracte"
    assert reconstruction["aptitud_potencial_modelitzacio"] == "parametres_disponibles_per_estudi"
    assert reconstruction["estat_reconstruccio"] == "completa_per_contracte"


def test_completeness_contract_distinguishes_explicit_not_applicable_and_explicit_zero():
    not_applicable_text = NATURGY_ORDINARY_SYNTHETIC.replace("Término fijo\n64 días\n0,129205 EUR/día\n8,27€", "Término fijo no aplica")
    metadata = metadades_cmp03([(1, not_applicable_text)], companyia="Naturgy")
    not_applicable = extreure_components_economics(
        not_applicable_text, companyia="Naturgy", document_id="DOC-NA",
        data_emissio=metadata["data_emissio"],
    )
    not_applicable["plantilla_id"] = metadata["plantilla_id"]
    not_applicable_result = reconstruir_total_des_de_components(not_applicable).iloc[0]
    assert "terme_fix" in not_applicable_result["components_no_aplicables_acreditats"]
    assert "terme_fix" not in not_applicable_result["components_absents_contracte"]

    happy = extreure_components_economics(
        ENDESA_TEMPO_HAPPY_SYNTHETIC, companyia="Endesa", document_id="DOC-ZERO",
    )
    happy["plantilla_id"] = "plantilla-endesa-tempo-happy"
    happy_result = reconstruir_total_des_de_components(happy).iloc[0]
    assert "energia_happy" in happy_result["components_zero_explicits"]
    assert "energia_happy" not in happy_result["components_absents_contracte"]


def test_naturgy_daily_context_rejects_mismatched_amount_and_following_subtotal():
    mismatched = """Factura gas
Término fijo
64 días
0,129205 EUR/día
8,28 €
Consumo gas
55 kWh"""
    components = extreure_components_economics(mismatched, companyia="Naturgy", document_id="DOC-BAD-DAILY")
    fixed = components.loc[components["component"].eq("terme_fix")].iloc[0]
    assert fixed["estat_extraccio"] == "absent"
    assert pd.isna(fixed["valor_numeric"])
    assert not components["valor_numeric"].eq(8.28).any()

    no_amount = """Factura gas
Término fijo
64 días
0,129205 EUR/día
Consumo gas
55 kWh"""
    components = extreure_components_economics(no_amount, companyia="Naturgy", document_id="DOC-NO-AMOUNT")
    assert not components["valor_numeric"].eq(55).any()
    assert not components["valor_numeric"].eq(8.27).any()


def test_document_level_nature_is_coherent_and_local_page_evidence_is_preserved():
    first = extreure_components_economics(
        "Factura de gas\nTérmino fijo 8,00 €", companyia="Naturgy", document_id="DOC-MULTIPAGE", pagina=1,
    )
    second = extreure_components_economics(
        "Factura rectificativa\nRegularización de lectura", companyia="Naturgy",
        document_id="DOC-MULTIPAGE", pagina=2,
    )
    joined = pd.concat([first, second], ignore_index=True)
    corrected = aplicar_classificacio_documental_document(
        joined, "Factura de gas\nTérmino fijo 8,00 €\nFactura rectificativa\nRegularización de lectura",
    )
    assert set(corrected["naturalesa_documental"]) == {"rectificativa"}
    assert set(corrected["causa_documental"]) == {"regularitzacio"}
    assert set(corrected.loc[corrected["pagina"].eq(1), "naturalesa_documental_local"]) == {"ordinaria"}
    assert set(corrected.loc[corrected["pagina"].eq(2), "naturalesa_documental_local"]) == {"rectificativa"}


def test_cmp04_keeps_economic_labels_and_redacts_contractual_references():
    text = """Término fijo
64 días
0,129205 EUR/día
8,27 €
Referencia de contrato: CT-123456789
Identificador de contador: MTR-987654321
Total a pagar 19,75 EUR"""
    selected = seleccionar_text_economic(text)
    assert "Término fijo" in selected
    assert "0,129205 EUR/día" in selected and "8,27 €" in selected
    redacted = anonimitzar_text_pdf(text)
    assert "CT-123456789" not in redacted
    assert "MTR-987654321" not in redacted
    assert "19,75 EUR" in redacted


def test_energia_xxi_pvpc_reconstructs_tariffs_without_collapsing_or_guessing_labels():
    metadata = metadades_cmp03(
        [(1, ENERGIA_XXI_PVPC_SYNTHETIC)], companyia="Endesa",
    )
    assert metadata["companyia_grup"] == "Endesa"
    assert metadata["servei"] == "Electricitat"
    assert metadata["comercialitzadora_emissora"] == "Energía XXI"
    assert metadata["plantilla_id"] == "plantilla-energia-xxi-pvpc"
    assert pd.isna(metadata["data_emissio"])
    assert metadata["origen_data_emissio"] == "no_acreditada"

    confirmed, valid = aplicar_data_emissio_confirmada(metadata, "2026-01-27")
    assert valid is True
    assert confirmed["data_emissio"] == pd.Timestamp("2026-01-27")
    assert confirmed["origen_data_emissio"] == "confirmada_manual"
    assert confirmed["mostra_temporal"] == "desenvolupament_fins_2026_02"
    unchanged, valid = aplicar_data_emissio_confirmada(metadata, "03/02/2026")
    assert valid is False
    assert pd.isna(unchanged["data_emissio"])

    components = extreure_components_economics(
        ENERGIA_XXI_PVPC_SYNTHETIC, companyia="Endesa", document_id="DOC-PVPC-SYNTHETIC",
        data_emissio=confirmed["data_emissio"], origen_data_emissio=confirmed["origen_data_emissio"],
    )
    components["plantilla_id"] = metadata["plantilla_id"]
    components["mostra_temporal"] = confirmed["mostra_temporal"]

    power = components.loc[components["component"].str.startswith("potencia_pvpc_")]
    power_p1 = power.loc[power["component"].eq("potencia_pvpc_p1")]
    power_p3 = power.loc[power["component"].eq("potencia_pvpc_p3")]
    power_unknown = power.loc[power["component"].eq("potencia_pvpc_tram_sense_etiqueta")]
    assert power_p1["valor_numeric"].tolist() == pytest.approx([3.73, 6.64])
    assert power_p3["valor_numeric"].tolist() == pytest.approx([0.10, 0.17])
    assert power_unknown["valor_numeric"].tolist() == pytest.approx([0.43, 0.74])
    assert power_unknown["estat_validacio_aritmetica"].tolist() == [
        "coherent_a_centim", "diferencia_revisable",
    ]
    assert power_unknown.loc[power_unknown["valor_numeric"].eq(0.74),
                             "diferencia_calculada_eur"].iloc[0] == pytest.approx(-0.0054142466, abs=1e-8)
    assert power_p1["preu_unitari"].tolist() == pytest.approx([26.930550, 27.704413])
    assert power_p1["estat_validacio_aritmetica"].tolist() == ["coherent_a_centim", "diferencia_revisable"]
    assert power_p1["valor_numeric"].tolist() == pytest.approx([3.73, 6.64])
    assert set(power_p1["unitat_preu"]) == {"EUR/(kW*any)"}
    assert set(power_p1["unitat_quantitat"]) == {"kW"}
    assert set(power_p1["divisor_temporal"]) == {365.0}
    assert set(power_p1["unitat_divisor"]) == {"dies/any"}
    assert len(set(power_p1["tram_id"])) == 2
    assert power_unknown["ambiguitat"].str.contains("sense etiqueta suficient").all()
    assert power["valor_numeric"].sum() == pytest.approx(11.81)

    energy = components.loc[components["component"].str.startswith("energia_pvpc_")]
    energy_p1 = energy.loc[energy["component"].eq("energia_pvpc_p1")]
    energy_p3 = energy.loc[energy["component"].eq("energia_pvpc_p3")]
    energy_unknown = energy.loc[energy["component"].eq("energia_pvpc_tram_sense_etiqueta")]
    assert energy_p1["valor_numeric"].tolist() == pytest.approx([0.71, 1.16])
    assert energy_p3["valor_numeric"].tolist() == pytest.approx([0.03, 0.09])
    assert energy_unknown["valor_numeric"].tolist() == pytest.approx([0.23, 0.31])
    assert energy_unknown["quantitat"].sum() == pytest.approx(18.72)
    assert energy_unknown["component"].eq("energia_pvpc_tram_sense_etiqueta").all()
    assert energy["quantitat"].sum() == pytest.approx(76.95)
    assert energy["valor_numeric"].sum() == pytest.approx(2.53)

    cost = components.loc[components["component"].eq("cost_energia")].iloc[0]
    assert cost["valor_numeric"] == pytest.approx(9.70)
    assert pd.isna(cost["preu_unitari"])
    social = components.loc[components["component"].eq("bo_social")]
    assert social["valor_numeric"].sum() == pytest.approx(0.50)
    assert social["factor_multiplicatiu"].tolist() == pytest.approx([1.0, 1.0])
    rental = components.loc[components["component"].eq("lloguer_comptador")
                            & components["origen_seccio"].astype("string").str.startswith("detall", na=False)]
    assert rental["valor_numeric"].sum() == pytest.approx(0.80)
    assert rental["dies"].tolist() == pytest.approx([11, 19])
    assert components.loc[components["component"].eq("impost_electric"), "valor_numeric"].iloc[-1] == pytest.approx(1.25)
    assert components.loc[components["component"].eq("iva"), "valor_numeric"].eq(5.58).any()
    tax_base = components.loc[components["component"].eq("base_imposable")
                              & components["valor_original"].astype("string").str.contains("24,54", na=False)]
    assert tax_base["valor_numeric"].tolist() == pytest.approx([24.54])
    assert components.loc[components["component"].eq("percentatge_impost_electric"), "valor_numeric"].tolist() == pytest.approx([5.1126963])
    iva_base = components.loc[components["component"].eq("base_imposable")
                              & components["valor_original"].astype("string").str.contains("26,59", na=False)]
    assert iva_base["valor_numeric"].tolist() == pytest.approx([26.59])
    iva_rate = components.loc[components["component"].eq("percentatge_iva"), "valor_numeric"].dropna()
    assert iva_rate.tolist() == pytest.approx([21.0])
    assert components.loc[components["component"].eq("cost_energia"), "valor_numeric"].tolist() == pytest.approx([9.70])
    assert components["origen_data_emissio"].eq("confirmada_manual").all()

    reconstruction = reconstruir_total_des_de_components(components).iloc[0]
    assert reconstruction["total_documental_eur"] == pytest.approx(32.17)
    assert reconstruction["components_extrets_eur"] == pytest.approx(32.17)
    assert reconstruction["diferencia_documental_menys_components_eur"] == pytest.approx(0)
    assert reconstruction["coincidencia_monetaria"] == "coincideix"
    assert reconstruction["completesa_components_exigibles"] == "completa"
    assert reconstruction["completesa_monetaria"] == "parcial_no_concloent"
    assert reconstruction["components_condicionals_pendents"]
    assert "potencia_pvpc_tram_sense_etiqueta" in reconstruction["components_ambigus_contracte"]
    assert "energia_pvpc_tram_sense_etiqueta" in reconstruction["components_ambigus_contracte"]
    assert "energia_pvpc_tram_sense_etiqueta" not in reconstruction["parametres_model_absents"]
    assert "potencia_pvpc_p1" not in reconstruction["components_ambigus_contracte"]
    assert power_p1["ambiguitat"].eq("").all()
    assert power_p1.loc[power_p1["estat_validacio_aritmetica"].eq("diferencia_revisable"),
                        "diferencia_calculada_eur"].iloc[0] == pytest.approx(0.00612138, abs=1e-8)
    assert reconstruction["completesa_parametres_model"] == "completa"
    assert reconstruction["aptitud_potencial_modelitzacio"] == "requereix_revisio_d_etiquetes"
    assert reconstruction["components_repetits_ambigus"] == 0

    export_payload = construir_payload_text_revisat_cmp04({
        "document_id": "DOC-SYNTHETIC", "data_emissio": confirmed["data_emissio"],
        "origen_data_emissio": confirmed["origen_data_emissio"], "companyia_grup": "Endesa",
        "servei": "Electricitat", "comercialitzadora_emissora": "Energía XXI",
        "plantilla_id": metadata["plantilla_id"],
    }, "TERMINO FIJO 11,81 €")
    assert "Data d'emissió: 2026-01-27" in export_payload
    assert "Procedència de la data d'emissió: confirmada_manual" in export_payload


def test_pvpc_absent_unlabeled_tranches_are_not_invented_or_required():
    text = ENERGIA_XXI_PVPC_SYNTHETIC.replace(
        "4,600 kW x 3,113 Eur/kW y año x (11 /365) días ... 0,43 EUR\n"
        "4,600 kW x 3,113 Eur/kW y año x (19 /365) días ... 0,74 EUR\n", ""
    ).replace(
        "8,190 kWh x 0,028201 Eur/kWh ... 0,23 EUR\n"
        "10,530 kWh x 0,029267 Eur/kWh ... 0,31 EUR\n", ""
    )
    components = extreure_components_economics(text, companyia="Endesa", document_id="DOC-PVPC-NO-UNLABELED")
    reconstruction = reconstruir_total_des_de_components(components).iloc[0]
    absent = components.loc[components["component"].isin({
        "potencia_pvpc_tram_sense_etiqueta", "energia_pvpc_tram_sense_etiqueta",
    })]
    assert absent.empty
    assert not any(name in reconstruction["components_condicionals_pendents"] for name in (
        "potencia_pvpc_tram_sense_etiqueta", "energia_pvpc_tram_sense_etiqueta",
    ))

def test_energia_xxi_pvpc_multiline_rate_retains_documentary_annual_divisor():
    text = """Factura PVPC
Facturación por potencia contratada (TÉRMINO FIJO)
11,81 EUR
P1 (Punta-Llano)
4,600 kW
x 26,930550 EUR/kW y año
x (11 / 365) días ... 3,73 €"""
    components = extreure_components_economics(text, companyia="Endesa", document_id="DOC-PVPC-MULTILINE")
    row = components.loc[components["component"].eq("potencia_pvpc_p1")].iloc[0]
    assert row["valor_numeric"] == pytest.approx(3.73)
    assert row["preu_unitari"] == pytest.approx(26.930550)
    assert row["unitat_preu"] == "EUR/(kW*any)"
    assert row["dies"] == pytest.approx(11)
    assert row["divisor_temporal"] == pytest.approx(365)
    assert row["procedencia_extraccio"] == "pvpc_tram_multilinia"


def test_manual_issue_date_state_key_is_bound_to_full_pdf_fingerprint():
    first = "a" * 64
    second = "b" * 64
    assert clau_widget_data_emissio_cmp(first) == f"component_issue_date_{first}"
    assert clau_widget_data_emissio_cmp(first) != clau_widget_data_emissio_cmp(second)
    with pytest.raises(ValueError):
        clau_widget_data_emissio_cmp("DOC-123")
