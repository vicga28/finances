import pandas as pd
import pytest
from io import BytesIO
from zipfile import ZipFile

from models_components_energia_gas import (
    carregar_components_mas09_zip,
    estimar_consum_fisic_per_periode,
    estimar_distribucio_consum_per_components_asof,
    preparar_mostra_components_asof,
    preveure_candidat_components_energia_gas,
    preveure_candidat_electricitat_components,
    preveure_candidat_gas_components,
    projectar_parametres_fiscals_per_tram,
    seleccionar_components_per_documents,
    vincular_components_amb_consums_fisics,
)


def _component(doc, name, *, issue="2025-01-02", available="2025-01-03", regime="PVPC",
              company="Endesa", tram="t1", amount=1.0, rate=None, rate_unit=None,
              quantity=None, quantity_unit=None, days=None, divisor=None,
              nature="ordinaria", cause="no_identificada", duplicate=False):
    return {
        "document_id": doc, "hash_pdf": f"hash-{doc}", "servei": "Electricitat" if company == "Endesa" else "Gas",
        "companyia": company, "regim_tarifari": regime, "naturalesa_documental": nature,
        "causa_documental": cause, "data_emissio": issue, "data_disponibilitat": available,
        "duplicat_exclos": duplicate, "component": name, "tram_id": tram,
        "valor_numeric": amount, "estat_extraccio": "extret", "rol_valor": "component",
        "preu_unitari": rate, "unitat_preu": rate_unit, "quantitat": quantity,
        "unitat_quantitat": quantity_unit, "dies": days, "divisor_temporal": divisor,
        "import_calculat_eur": amount,
    }


def test_physical_link_uses_unique_hash_and_never_uses_amount_or_date_proximity():
    components = pd.DataFrame([
        {**_component("D1", "energia_pvpc_p1"), "hash_pdf": "h1"},
        {**_component("D1", "iva"), "hash_pdf": "h1"},
        {**_component("D2", "energia_pvpc_p1"), "hash_pdf": "missing"},
    ])
    physical = pd.DataFrame([
        {"hash_pdf": "h1", "servei": "Electricitat", "companyia_normalitzada": "Endesa",
         "data_inici": "2025-01-01", "data_fi": "2025-01-31", "consum_kwh_normalitzat": 100,
         "consum_apte_model_base": True},
        {"hash_pdf": "other", "servei": "Electricitat", "companyia_normalitzada": "Endesa",
         "data_inici": "2025-01-01", "data_fi": "2025-01-31", "consum_kwh_normalitzat": 100,
         "consum_apte_model_base": True},
    ])
    before = components.copy(deep=True)
    linked = vincular_components_amb_consums_fisics(components, physical)
    assert linked["auditoria"].loc[linked["auditoria"]["document_id"].eq("D1"), "estat_enllac"].iloc[0] == "enllac_univoc_i_consum_apte"
    assert linked["components"].loc[linked["components"]["document_id"].eq("D1"), "consum_enllac_consum_kwh_normalitzat"].eq(100).all()
    assert linked["auditoria"].loc[linked["auditoria"]["document_id"].eq("D2"), "estat_enllac"].iloc[0] == "no_trobat_consum_fisic"
    pd.testing.assert_frame_equal(components, before)


def test_ambiguous_physical_hash_is_not_linked_even_when_amount_and_dates_match():
    components = pd.DataFrame([{**_component("D1", "terme_variable_tram"), "hash_pdf": "same"}])
    physical = pd.DataFrame([
        {"hash_pdf": "same", "servei": "Electricitat", "companyia_normalitzada": "Endesa", "data_inici": "2025-01-01", "data_fi": "2025-01-31", "consum_apte_model_base": True},
        {"hash_pdf": "same", "servei": "Electricitat", "companyia_normalitzada": "Endesa", "data_inici": "2025-01-01", "data_fi": "2025-01-31", "consum_apte_model_base": True},
    ])
    result = vincular_components_amb_consums_fisics(components, physical)
    assert result["auditoria"].iloc[0]["estat_enllac"] == "consum_fisic_ambigu"
    assert not result["components"]["aptitud_consum_fisic_enllac"].any()


def test_physical_link_does_not_override_model_inaptitude_or_duplicate_exclusion():
    components = pd.DataFrame([
        {**_component("D1", "energia_pvpc_p1"), "hash_pdf": "h1"},
        {**_component("D2", "energia_pvpc_p1", duplicate=True), "hash_pdf": "h2"},
    ])
    physical = pd.DataFrame([
        {"hash_pdf": "h1", "servei": "Electricitat", "companyia_normalitzada": "Endesa",
         "data_inici": "2025-01-01", "data_fi": "2025-01-31", "consum_kwh_normalitzat": 100,
         "unitat_consum_model": "kwh", "consum_apte_model_base": False, "aptitud_fisica": True},
        {"hash_pdf": "h2", "servei": "Electricitat", "companyia_normalitzada": "Endesa",
         "data_inici": "2025-01-01", "data_fi": "2025-01-31", "consum_kwh_normalitzat": 100,
         "unitat_consum_model": "kwh", "consum_apte_model_base": True},
    ])
    result = vincular_components_amb_consums_fisics(components, physical)
    states = result["auditoria"].set_index("document_id")["estat_enllac"]
    assert states["D1"] == "enllac_documental_sense_consum_apte"
    assert states["D2"] == "document_exclos_duplicat"


def test_mas09_zip_loader_reads_only_structured_csv_in_memory():
    content = pd.DataFrame([{
        "document_id": "DOC-SYNTHETIC", "servei": "Electricitat",
        "component": "energia_pvpc_p1", "naturalesa_documental": "ordinaria",
    }]).to_csv(index=False).encode("utf-8-sig")
    payload = BytesIO()
    with ZipFile(payload, "w") as archive:
        archive.writestr("MAS-09_components.csv", content)
        archive.writestr("sample.pdf", b"not read by the loader")
    result = carregar_components_mas09_zip(payload.getvalue())
    assert result.loc[0, "document_id"] == "DOC-SYNTHETIC"
    assert result.loc[0, "component"] == "energia_pvpc_p1"
    assert "sample.pdf" not in result.columns


def test_fiscal_roles_are_projected_by_document_tranche_and_tax_identity():
    rows = []
    for doc in ("D1", "D2", "D3"):
        common = {"document_id": doc, "hash_pdf": f"h-{doc}", "servei": "Electricitat", "companyia": "Endesa"}
        rows.extend([
            {**common, "tram_id": "tax-t1", "component": "impost_electric", "valor_numeric": 1.25, "procedencia_extraccio": "pdf"},
            {**common, "tram_id": "tax-t1", "component": "base_imposable", "valor_numeric": 24.54, "procedencia_extraccio": "pdf"},
            {**common, "tram_id": "tax-t1", "component": "percentatge_impost_electric", "valor_numeric": 5.1126963, "procedencia_extraccio": "pdf"},
            {**common, "tram_id": "vat-t1", "component": "iva", "valor_numeric": 5.58, "procedencia_extraccio": "pdf"},
            {**common, "tram_id": "vat-t1", "component": "base_imposable", "valor_numeric": 26.59, "procedencia_extraccio": "pdf"},
            {**common, "tram_id": "vat-t1", "component": "percentatge_iva", "valor_numeric": 21.0, "procedencia_extraccio": "pdf"},
        ])
    result = projectar_parametres_fiscals_per_tram(pd.DataFrame(rows))
    tax = result.loc[result["component_fiscal"].eq("impost_electric")].iloc[0]
    vat = result.loc[result["component_fiscal"].eq("iva")].iloc[0]
    assert tax["base_imposable_eur"] == pytest.approx(24.54)
    assert tax["percentatge"] == pytest.approx(5.1126963)
    assert tax["quota_eur"] == pytest.approx(1.25)
    assert vat["base_imposable_eur"] == pytest.approx(26.59)
    assert vat["percentatge"] == pytest.approx(21)
    assert vat["quota_eur"] == pytest.approx(5.58)
    assert tax["tram_id"] != vat["tram_id"]
    assert set(result["estat_parametres"]) == {"complet_per_tram"}


def test_asof_policy_is_explicit_and_excludes_adjustments_duplicates_future_and_reserved():
    rows = [
        _component("A", "energia_pvpc_p1", available=None),
        _component("B", "energia_pvpc_p1", cause="regularitzacio"),
        _component("C", "energia_pvpc_p1", duplicate=True),
        _component("D", "energia_pvpc_p1", issue="2025-05-02", available="2025-05-03"),
        _component("E", "energia_pvpc_p1", issue="2026-06-02", available="2026-06-03"),
    ]
    strict = preparar_mostra_components_asof(pd.DataFrame(rows), servei="Electricitat",
                                             data_origen="2025-04-01", politica_disponibilitat="acreditada")
    proxy = preparar_mostra_components_asof(pd.DataFrame(rows), servei="Electricitat",
                                             data_origen="2025-04-01", politica_disponibilitat="emissio_aproximada")
    assert "A" not in set(strict["mostra"]["document_id"])
    assert "A" in set(proxy["mostra"]["document_id"])
    assert "B" not in set(proxy["mostra"]["document_id"])
    assert "C" not in set(proxy["mostra"]["document_id"])
    assert "D" not in set(proxy["mostra"]["document_id"])
    assert "E" not in set(proxy["mostra"]["document_id"])
    assert "causa_documental_no_recurrent" in proxy["detall"].loc[proxy["detall"]["document_id"].eq("B"), "motiu_no_apte_asof"].iloc[0]


def test_daily_and_annual_power_rates_are_unit_safe_and_require_documented_divisor():
    daily = pd.DataFrame([
        _component(f"D{i}", "potencia_punta", regime="Tempo Happy", rate=0.1,
                   rate_unit="EUR/kW/dia", quantity=4.6, quantity_unit="kW", days=30,
                   issue=f"2025-0{i}-01", available=f"2025-0{i}-02")
        for i in (1, 2, 3)
    ])
    prediction = preveure_candidat_electricitat_components(
        daily, regim_tarifari="Tempo Happy", data_origen="2025-04-01",
        politica_disponibilitat="acreditada", components_requerits=("potencia_punta",),
        quantitats_previstes={"potencia_punta": 4.6}, unitats_previstes={"potencia_punta": "EUR/kW/dia"},
        potencia_kw=4.6, dies_prevists=30,
    )
    assert prediction["estat_prediccio"] == "explicativa_completa"
    assert prediction["import_factura_estimat_eur"] == pytest.approx(13.8)

    annual = daily.assign(unitat_preu="EUR/kW/any", preu_unitari=36.5,
                          divisor_temporal=365, regim_tarifari="PVPC")
    annual_prediction = preveure_candidat_electricitat_components(
        annual, regim_tarifari="PVPC", data_origen="2025-04-01",
        politica_disponibilitat="acreditada", components_requerits=("potencia_punta",),
        quantitats_previstes={"potencia_punta": 4.6}, unitats_previstes={"potencia_punta": "EUR/kW/any"},
        potencia_kw=4.6, dies_prevists=30,
    )
    assert annual_prediction["import_factura_estimat_eur"] == pytest.approx(4.6 * 36.5 * 30 / 365)
    no_divisor = annual.assign(divisor_temporal=pd.NA)
    invalid = preveure_candidat_electricitat_components(
        no_divisor, regim_tarifari="PVPC", data_origen="2025-04-01",
        politica_disponibilitat="acreditada", components_requerits=("potencia_punta",),
        quantitats_previstes={"potencia_punta": 4.6}, unitats_previstes={"potencia_punta": "EUR/kW/any"},
        potencia_kw=4.6, dies_prevists=30,
    )
    assert invalid["estat_prediccio"] == "no_disponible"
    assert "divisor_anual_absent" in invalid["components"].iloc[0]["motiu"]


def test_electricity_regimes_are_not_mixed_and_gas_units_are_not_converted():
    rows = []
    for i in (1, 2, 3):
        rows.append(_component(f"T{i}", "energia_happy", regime="Tempo Happy", rate=0.1,
                               rate_unit="EUR/kWh", quantity=100, quantity_unit="kWh",
                               issue=f"2025-0{i}-01", available=f"2025-0{i}-02"))
        rows.append(_component(f"P{i}", "energia_happy", regime="PVPC", rate=0.5,
                               rate_unit="EUR/kWh", quantity=100, quantity_unit="kWh",
                               issue=f"2025-0{i}-01", available=f"2025-0{i}-02"))
    frame = pd.DataFrame(rows)
    frame_before = frame.copy(deep=True)
    happy = preveure_candidat_electricitat_components(
        frame, regim_tarifari="Tempo Happy", data_origen="2025-04-01",
        politica_disponibilitat="acreditada", components_requerits=("energia_happy",),
        quantitats_previstes={"energia_happy": 50}, unitats_previstes={"energia_happy": "EUR/kWh"},
        unitats_quantitat_previstes={"energia_happy": "kWh"},
    )
    assert happy["import_factura_estimat_eur"] == pytest.approx(5)
    assert set(happy["auditoria_asof"].loc[happy["auditoria_asof"]["apte_asof"], "regim_tarifari"]) == {"Tempo Happy"}
    unavailable_regime = preveure_candidat_electricitat_components(
        frame.loc[frame["regim_tarifari"].eq("Tempo Happy")], regim_tarifari="PVPC",
        data_origen="2025-04-01", politica_disponibilitat="acreditada",
        components_requerits=("energia_pvpc_p1",),
        quantitats_previstes={"energia_pvpc_p1": 50}, unitats_previstes={"energia_pvpc_p1": "EUR/kWh"},
        unitats_quantitat_previstes={"energia_pvpc_p1": "kWh"},
    )
    assert unavailable_regime["estat_prediccio"] == "no_disponible"

    gas = pd.DataFrame([
        {**_component(f"G{i}", "terme_variable_tram", company="Naturgy", regime="no_identificat",
                     rate=0.08, rate_unit="EUR/kWh", quantity=10, quantity_unit="kWh",
                     issue=f"2025-0{i}-01", available=f"2025-0{i}-02"), "servei": "Gas"}
        for i in (1, 2, 3)
    ])
    incompatible = preveure_candidat_gas_components(
        gas, companyia="Naturgy", data_origen="2025-04-01", politica_disponibilitat="acreditada",
        components_requerits=("terme_variable_tram",), quantitats_previstes={"terme_variable_tram": 8},
        unitats_previstes={"terme_variable_tram": "EUR/m3"},
        unitats_quantitat_previstes={"terme_variable_tram": "kWh"},
    )
    assert incompatible["estat_prediccio"] == "no_disponible"
    missing_quantity_unit = preveure_candidat_gas_components(
        gas, companyia="Naturgy", data_origen="2025-04-01", politica_disponibilitat="acreditada",
        components_requerits=("terme_variable_tram",), quantitats_previstes={"terme_variable_tram": 8},
        unitats_previstes={"terme_variable_tram": "EUR/kWh"},
    )
    assert missing_quantity_unit["estat_prediccio"] == "no_disponible"
    assert missing_quantity_unit["components"].iloc[0]["motiu"] == "unitat_quantitat_futura_absent"
    compatible = preveure_candidat_gas_components(
        gas, companyia="Naturgy", data_origen="2025-04-01", politica_disponibilitat="acreditada",
        components_requerits=("terme_variable_tram",), quantitats_previstes={"terme_variable_tram": 0},
        unitats_previstes={"terme_variable_tram": "EUR/kWh"},
        unitats_quantitat_previstes={"terme_variable_tram": "kWh"},
    )
    assert compatible["estat_prediccio"] == "explicativa_completa"
    assert compatible["import_factura_estimat_eur"] == 0
    pd.testing.assert_frame_equal(frame, frame_before)


def test_gas_fixed_daily_cost_and_electric_tranches_are_not_collapsed():
    gas_rows = [
        {**_component(f"G{i}", "terme_fix", company="Naturgy", regime="no_identificat",
                      rate=0.3, rate_unit="EUR/dia", days=60,
                      issue=f"2025-0{i}-01", available=f"2025-0{i}-02"), "servei": "Gas"}
        for i in (1, 2, 3)
    ]
    gas = preveure_candidat_gas_components(
        pd.DataFrame(gas_rows), companyia="Naturgy", data_origen="2025-04-01",
        politica_disponibilitat="acreditada", components_requerits=("terme_fix",),
        unitats_previstes={"terme_fix": "EUR/dia"}, dies_prevists=60,
    )
    assert gas["estat_prediccio"] == "explicativa_completa"
    assert gas["import_factura_estimat_eur"] == pytest.approx(18)

    tranche_rows = []
    for i in (1, 2, 3):
        for tranche, rate in (("p1", 0.1), ("p2", 0.2)):
            tranche_rows.append(_component(
                f"E{i}", "energia_pvpc_p1", regime="PVPC", tram=tranche,
                rate=rate, rate_unit="EUR/kWh", quantity=10, quantity_unit="kWh",
                issue=f"2025-0{i}-01", available=f"2025-0{i}-02",
            ))
    unresolved = preveure_candidat_electricitat_components(
        pd.DataFrame(tranche_rows), regim_tarifari="PVPC", data_origen="2025-04-01",
        politica_disponibilitat="acreditada", components_requerits=("energia_pvpc_p1",),
        quantitats_previstes={"energia_pvpc_p1": 100}, unitats_previstes={"energia_pvpc_p1": "EUR/kWh"},
        unitats_quantitat_previstes={"energia_pvpc_p1": "kWh"},
    )
    assert unresolved["estat_prediccio"] == "no_disponible"
    assert unresolved["import_factura_estimat_eur"] is None


def test_tariff_period_distribution_uses_only_complete_linked_asof_documents():
    rows = []
    distributions = ((20, 30, 50), (30, 30, 40), (10, 40, 50))
    components = ("energia_pvpc_p1", "energia_pvpc_p2", "energia_pvpc_p3")
    physical_rows = []
    for i, distribution in enumerate(distributions, start=1):
        doc = f"D{i}"
        issue = f"2025-0{i}-01"
        available = f"2025-0{i}-02"
        for component, quantity in zip(components, distribution):
            rows.append(_component(
                doc, component, issue=issue, available=available, regime="PVPC",
                tram=f"{doc}-{component}", amount=1.0, quantity=quantity,
                quantity_unit="kWh",
            ))
        physical_rows.append({
            "hash_pdf": f"hash-{doc}", "servei": "Electricitat",
            "companyia_normalitzada": "Endesa", "data_inici": issue,
            "data_fi": pd.Timestamp(issue) + pd.offsets.MonthEnd(0), "consum_model_normalitzat": 100,
            "consum_kwh_normalitzat": 100, "unitat_consum_model": "kwh",
            "consum_apte_model_base": True, "duplicat_exclos": False,
        })
    component_frame = pd.DataFrame(rows)
    physical_frame = pd.DataFrame(physical_rows)
    component_before = component_frame.copy(deep=True)
    physical_before = physical_frame.copy(deep=True)
    linked = vincular_components_amb_consums_fisics(component_frame, physical_frame)
    result = estimar_distribucio_consum_per_components_asof(
        linked["components"], servei="Electricitat", components_requerits=components,
        consum_total_previst=1000, unitat_consum="kWh", data_origen="2025-04-01",
        politica_disponibilitat="acreditada", regim_tarifari="PVPC", minim_documents=3,
    )
    assert result["estat"] == "distribucio_empirica_asof"
    assert result["documents_aptes"] == 3
    predicted = result["components"].set_index("component")["consum_component_previst"]
    assert predicted.to_dict() == pytest.approx({
        "energia_pvpc_p1": 200, "energia_pvpc_p2": 300, "energia_pvpc_p3": 500,
    })
    assert result["components"]["proporcio_mediana_asof"].sum() == pytest.approx(1.0)
    pd.testing.assert_frame_equal(component_frame, component_before)
    pd.testing.assert_frame_equal(physical_frame, physical_before)


def test_fiscal_candidate_uses_percent_for_explicit_forecast_base_and_fallback_is_distinct():
    rows = []
    for i in (1, 2, 3):
        doc = f"D{i}"
        rows.extend([
            _component(doc, "iva", rate=None, tram="iva-1", issue=f"2025-0{i}-01", available=f"2025-0{i}-02"),
            {**_component(doc, "base_imposable", tram="iva-1", issue=f"2025-0{i}-01", available=f"2025-0{i}-02"), "valor_numeric": 20},
            {**_component(doc, "percentatge_iva", tram="iva-1", issue=f"2025-0{i}-01", available=f"2025-0{i}-02"), "valor_numeric": 21},
        ])
    tax = preveure_candidat_components_energia_gas(
        pd.DataFrame(rows), servei="Electricitat", regim_tarifari="PVPC", data_origen="2025-04-01",
        politica_disponibilitat="acreditada", components_requerits=("iva",),
        bases_fiscals_previstes={"iva": 30}, minim_documents=3,
    )
    assert tax["import_factura_estimat_eur"] == pytest.approx(6.3)
    assert tax["components"].iloc[0]["procedencia_parametre"] == "mediana_percentatge_asof_per_document_i_tram"

    fallback = preveure_candidat_components_energia_gas(
        pd.DataFrame(), servei="Gas", companyia="Naturgy", data_origen="2025-04-01",
        politica_disponibilitat="emissio_aproximada", components_requerits=("terme_fix",),
        fallback_baseline_eur=18.5,
    )
    assert fallback["estat_prediccio"] == "fallback_baseline"
    assert fallback["import_pagament_previst_eur"] == pytest.approx(18.5)
    assert fallback["import_factura_estimat_eur"] is None
    assert not fallback["pagament_confirmat"]

    partial_rows = pd.DataFrame([
        _component(f"P{i}", "potencia_punta", rate=0.1, rate_unit="EUR/kW/dia",
                   quantity=4, quantity_unit="kW", days=30,
                   issue=f"2025-0{i}-01", available=f"2025-0{i}-02")
        for i in (1, 2, 3)
    ])
    partial = preveure_candidat_components_energia_gas(
        partial_rows, servei="Electricitat", regim_tarifari="PVPC", data_origen="2025-04-01",
        politica_disponibilitat="acreditada",
        components_requerits=("potencia_punta", "iva"),
        quantitats_previstes={"potencia_punta": 4},
        unitats_previstes={"potencia_punta": "EUR/kW/dia"},
        potencia_kw=4, dies_prevists=30, fallback_baseline_eur=27.0,
    )
    assert partial["estat_prediccio"] == "fallback_baseline"
    assert partial["complet"] is False
    assert partial["import_factura_estimat_eur"] is None
    assert partial["import_components_parcials_eur"] == pytest.approx(12)
    assert partial["import_pagament_previst_eur"] == pytest.approx(27)
    assert "parcial" in partial["motiu_no_disponibilitat"]


def test_fiscal_estimator_counts_documents_once_and_rejects_multiple_tranche_rates():
    rows = []
    for i in (1, 2, 3):
        doc = f"D{i}"
        rates = (21.0, 10.0) if doc == "D1" else (21.0,)
        for tranche_index, rate in enumerate(rates, start=1):
            tranche = f"{doc}-iva-{tranche_index}"
            rows.extend([
                _component(doc, "iva", tram=tranche, issue=f"2025-0{i}-01", available=f"2025-0{i}-02"),
                {**_component(doc, "base_imposable", tram=tranche, issue=f"2025-0{i}-01", available=f"2025-0{i}-02"), "valor_numeric": 20},
                {**_component(doc, "percentatge_iva", tram=tranche, issue=f"2025-0{i}-01", available=f"2025-0{i}-02"), "valor_numeric": rate},
            ])
    result = preveure_candidat_components_energia_gas(
        pd.DataFrame(rows), servei="Electricitat", regim_tarifari="PVPC", data_origen="2025-04-01",
        politica_disponibilitat="acreditada", components_requerits=("iva",),
        bases_fiscals_previstes={"iva": 30}, minim_documents=3,
    )
    assert result["estat_prediccio"] == "no_disponible"
    assert result["components"].iloc[0]["observacions_entrenament"] == 2
    assert result["components"].iloc[0]["documents_fiscals_amb_trams_ambigus"] == 1
    assert result["components"].iloc[0]["prediccio_eur"] is None


def test_components_are_selected_only_by_unambiguous_training_hash():
    components = pd.DataFrame([
        {**_component("D1", "energia_pvpc_p1"), "hash_pdf": "h1"},
        {**_component("D2", "energia_pvpc_p1"), "hash_pdf": "h2"},
        {**_component("D3", "energia_pvpc_p1"), "hash_pdf": "h3"},
    ])
    training = pd.DataFrame([{"hash_pdf": "h1"}, {"hash_pdf": "h2"}, {"hash_pdf": "h2"}])
    selected = seleccionar_components_per_documents(components, training)
    assert set(selected["hash_pdf"]) == {"h1"}


def test_period_forecast_keeps_past_part_and_forecasts_only_remaining_month(monkeypatch):
    import normalitzacio
    import prediccio_consum

    raw = pd.DataFrame([
        {"factura_id": f"E{i}", "servei": "Electricitat", "servei_normalitzat": "Electricitat",
         "tipus_factura": "ordinaria", "tipus_factura_normalitzat": "ordinaria",
         "data_inici": f"2024-{i:02d}-01", "data_fi": f"2024-{i:02d}-28",
         "data_emissio": f"2024-{i:02d}-28", "data_disponibilitat": f"2024-{i:02d}-28",
         "consum": 100, "unitat_consum": "kWh", "import_total": 30,
         "companyia": "Endesa", "companyia_normalitzada": "Endesa", "duplicat_exclos": False,
         "aptitud_fisica": True, "consum_apte_model_base": True}
        for i in (1, 2, 3)
    ])
    monkeypatch.setattr(normalitzacio, "construir_consums_df", lambda _: pd.DataFrame([{"synthetic": True}]))
    monkeypatch.setattr(normalitzacio, "construir_historic_consum_df", lambda _: pd.DataFrame([{"synthetic": True}]))
    monthly_base = pd.DataFrame([
        {"servei": "Electricitat", "unitat": "kwh", "mes": "2025-03-01", "data_disponible": "2025-03-31",
         "mes_apte": True, "consum_mes_equivalent": 310, "prediccio_recent": None, "prediccio_estacional": None},
        {"servei": "Electricitat", "unitat": "kwh", "mes": "2025-04-01", "data_disponible": "2025-03-31",
         "mes_apte": True, "consum_mes_equivalent": 300, "prediccio_recent": 300, "prediccio_estacional": 305},
    ])
    monkeypatch.setattr(prediccio_consum, "construir_base_prediccio_consum", lambda _: monthly_base.copy(deep=True))
    monkeypatch.setattr(prediccio_consum, "preveure_consum_mensual", lambda *_args, **_kwargs: pd.DataFrame([
        {"servei": "Electricitat", "unitat": "kwh", "prediccio_recent": 300, "prediccio_estacional": 305}
    ]))
    result = estimar_consum_fisic_per_periode(
        raw, servei="Electricitat", data_inici="2025-03-15", data_fi="2025-04-14",
        data_origen="2025-04-01", politica_disponibilitat="emissio_aproximada",
    )
    assert result["estat"] == "estimacio_fisica_empirica_asof"
    assert result["consum_previst"] == pytest.approx(310 * 17 / 31 + 300 * 14 / 30)
    assert result["detall_mesos"]["procedencia"].tolist() == [
        "observacio_mensual_apta_abans_origen", "prediccio_recent"
    ]


def test_bimonthly_period_sums_only_asof_physical_months_without_unit_conversion(monkeypatch):
    import normalitzacio
    import prediccio_consum

    raw = pd.DataFrame([{
        "factura_id": f"G{i}", "servei": "Gas", "servei_normalitzat": "Gas",
        "tipus_factura": "ordinaria", "tipus_factura_normalitzat": "ordinaria",
        "data_inici": f"2024-{i:02d}-01", "data_fi": f"2024-{i:02d}-28",
        "data_emissio": f"2024-{i:02d}-28", "data_disponibilitat": f"2024-{i:02d}-28",
        "consum": 10, "unitat_consum": "m3", "import_total": 20,
        "companyia": "Naturgy", "companyia_normalitzada": "Naturgy", "duplicat_exclos": False,
        "aptitud_fisica": True, "consum_apte_model_base": True,
    } for i in (1, 2, 3)])
    monkeypatch.setattr(normalitzacio, "construir_consums_df", lambda _: pd.DataFrame([{"synthetic": True}]))
    monkeypatch.setattr(normalitzacio, "construir_historic_consum_df", lambda _: pd.DataFrame([{"synthetic": True}]))
    monthly_base = pd.DataFrame([
        {"servei": "Gas", "unitat": "m3", "mes": "2025-01-01", "data_disponible": "2025-01-31",
         "mes_apte": True, "consum_mes_equivalent": 310, "prediccio_recent": None, "prediccio_estacional": None},
        {"servei": "Gas", "unitat": "m3", "mes": "2025-02-01", "data_disponible": "2025-01-31",
         "mes_apte": True, "consum_mes_equivalent": 280, "prediccio_recent": 280, "prediccio_estacional": None},
        {"servei": "Gas", "unitat": "m3", "mes": "2025-03-01", "data_disponible": "2025-01-31",
         "mes_apte": True, "consum_mes_equivalent": 300, "prediccio_recent": 300, "prediccio_estacional": None},
    ])
    monkeypatch.setattr(prediccio_consum, "construir_base_prediccio_consum", lambda _: monthly_base.copy(deep=True))
    monkeypatch.setattr(prediccio_consum, "preveure_consum_mensual", lambda *_args, **_kwargs: pd.DataFrame([
        {"servei": "Gas", "unitat": "m3", "prediccio_recent": 300, "prediccio_estacional": None}
    ]))
    result = estimar_consum_fisic_per_periode(
        raw, servei="Gas", data_inici="2025-01-15", data_fi="2025-03-14",
        data_origen="2025-02-01", politica_disponibilitat="emissio_aproximada",
    )
    assert result["estat"] == "estimacio_fisica_empirica_asof"
    assert result["unitat"] == "m3"
    assert result["consum_previst"] == pytest.approx(310 * 17 / 31 + 300 + 300 * 14 / 31)
    assert result["detall_mesos"]["procedencia"].tolist() == [
        "observacio_mensual_apta_abans_origen", "prediccio_recent", "prediccio_recent"
    ]


def test_zero_physical_consumption_is_a_valid_asof_prediction(monkeypatch):
    import models_explicatius
    import normalitzacio
    import prediccio_consum

    raw = pd.DataFrame([{
        "factura_id": "G-ZERO", "servei": "Gas", "servei_normalitzat": "Gas",
        "aptitud_fisica": True, "data_inici": "2024-11-01", "data_fi": "2024-11-30",
    }])
    monkeypatch.setattr(
        models_explicatius, "construir_mostra_entrenament_explicativa",
        lambda frame, **_kwargs: {"mostra": frame.copy(deep=True)},
    )
    monkeypatch.setattr(normalitzacio, "construir_consums_df", lambda _: pd.DataFrame())
    monkeypatch.setattr(normalitzacio, "construir_historic_consum_df", lambda _: pd.DataFrame())
    monthly_base = pd.DataFrame([{
        "servei": "Gas", "unitat": "kwh", "mes": "2025-01-01",
        "data_disponible": "2024-12-01", "mes_apte": True,
        "consum_mes_equivalent": 10.0, "prediccio_recent": None,
        "prediccio_estacional": None,
    }])
    monkeypatch.setattr(
        prediccio_consum, "construir_base_prediccio_consum",
        lambda _: monthly_base.copy(deep=True),
    )
    monkeypatch.setattr(
        prediccio_consum, "preveure_consum_mensual",
        lambda *_args, **_kwargs: pd.DataFrame([{
            "servei": "Gas", "unitat": "kwh", "prediccio_recent": 0.0,
            "prediccio_estacional": None,
        }]),
    )
    result = estimar_consum_fisic_per_periode(
        raw, servei="Gas", data_inici="2025-01-01", data_fi="2025-01-31",
        data_origen="2024-12-15", politica_disponibilitat="emissio_aproximada",
    )
    assert result["estat"] == "estimacio_fisica_empirica_asof"
    assert result["consum_previst"] == 0.0
    assert result["detall_mesos"].loc[0, "consum_mes_equivalent"] == 0.0
