import pandas as pd
import pytest

from models_explicatius import (
    construir_base_explicativa,
    convertir_estimacions_en_pagaments,
    construir_mostra_entrenament_explicativa,
    diagnosticar_policies_disponibilitat,
    diagnosticar_cobertura_explicativa,
    carregar_factures_csv_estructurat,
    carregar_factures_json_estructurat,
    exportar_factures_json_estructurat,
    carregar_moviments_csv_estructurat,
    preveure_cost_efectiu_unitari,
    preveure_components_factura,
    normalitzar_condicions_wifi,
    reconstruir_components_factura,
    preveure_candidat_aigua_components,
)


def _bills():
    return pd.DataFrame([
        {"factura_id": "a", "servei": "Gas", "tipus_factura": "ordinaria", "data_inici": "2025-01-01", "data_fi": "2025-01-31", "data_emissio": "2025-02-02", "data_disponibilitat": "2025-02-03", "consum": 100, "unitat_consum": "kWh", "import_total": 80, "duplicat_exclos": False},
        {"factura_id": "b", "servei": "Gas", "tipus_factura": "ordinaria", "data_inici": "2025-02-01", "data_fi": "2025-02-28", "data_emissio": "2025-03-02", "data_disponibilitat": "2025-03-03", "consum": 120, "unitat_consum": "kWh", "import_total": 90, "duplicat_exclos": False},
        {"factura_id": "c", "servei": "Gas", "tipus_factura": "ordinaria", "data_inici": "2025-03-01", "data_fi": "2025-03-31", "data_emissio": "2025-04-02", "data_disponibilitat": "2025-04-03", "consum": 100, "unitat_consum": "kWh", "import_total": 70, "duplicat_exclos": False},
        {"factura_id": "d", "servei": "Gas", "tipus_factura": "regularitzacio", "consum": 500, "unitat_consum": "kWh", "import_total": 2, "duplicat_exclos": False},
        {"factura_id": "e", "servei": "Gas", "tipus_factura": "ordinaria", "consum": 100, "unitat_consum": "kWh", "import_total": -10, "duplicat_exclos": False},
        {"factura_id": "f", "servei": "Gas", "tipus_factura": "ordinaria", "consum": 100, "unitat_consum": "kWh", "import_total": 999, "duplicat_exclos": True},
    ])


def _patch_monthly_water_forecast(monkeypatch, models):
    import normalitzacio
    import prediccio_consum

    months = pd.date_range("2025-01-01", "2025-08-01", freq="MS")
    monthly_base = pd.DataFrame({
        "companyia": "Agbar", "servei": "Aigua", "unitat": "m3",
        "mes": months, "data_disponible": months + pd.offsets.MonthEnd(0),
        "mes_apte": True, "consum_dia": 1.0,
    })
    monkeypatch.setattr(normalitzacio, "construir_historic_consum_df", lambda _: pd.DataFrame([{"synthetic": True}]))
    monkeypatch.setattr(prediccio_consum, "construir_base_prediccio_consum", lambda _: monthly_base.copy(deep=True))


def test_base_is_immutable_and_separates_physical_economic_temporal_aptitude():
    original = _bills()
    before = original.copy(deep=True)
    result = construir_base_explicativa(original)
    pd.testing.assert_frame_equal(original, before)
    assert result.loc[0, "aptitud_fisica"]
    assert result.loc[0, "aptitud_economica"]
    assert result.loc[0, "aptitud_temporal"] == "disponibilitat_acreditada"
    assert result.loc[3, "aptitud_economica"]
    assert not result.loc[3, "aptitud_fisica"]
    assert result.loc[3, "aptitud_temporal"] == "desconeguda"
    assert not result.loc[5, "aptitud_economica"]


def test_reconstruction_keeps_missing_components_absent_and_marks_partial():
    source = pd.DataFrame([{"factura_id": "x", "servei": "Electricitat", "import_total": 30,
                            "import_fix": 5, "import_variable": 20}])
    row = reconstruir_components_factura(construir_base_explicativa(source)).iloc[0]
    assert row["import_reconstruit_parcial"] == 25
    assert row["diferencia_documental_menys_reconstruccio"] == 5
    assert row["estat_reconstruccio"] == "parcial"
    assert "impostos" in row["motiu"] or "components" in row["motiu"]


def test_gas_reconstruction_is_explicitly_unavailable_and_empty_input_safe():
    gas = reconstruir_components_factura(construir_base_explicativa(_bills().iloc[:1])).iloc[0]
    assert gas["estat_reconstruccio"] == "no_disponible"
    assert pd.isna(gas["import_reconstruit_parcial"])
    assert diagnosticar_cobertura_explicativa(pd.DataFrame()).empty
    assert reconstruir_components_factura(None).empty


def test_candidate_requires_actual_availability_and_excludes_adjustments_negative_and_duplicates():
    base = construir_base_explicativa(_bills())
    strict = preveure_cost_efectiu_unitari(base, servei="Gas", consum_previst=100,
                                            data_origen="2025-05-01", minim_factures=3)
    assert strict["estat"] == "candidat_provisional"
    assert strict["observacions_entrenament"] == 3
    assert strict["prediccio_eur"] == pytest.approx(75)
    assert "no és tarifa contractual" in strict["limitacions"][0]


def test_candidate_does_not_use_emission_as_availability_without_explicit_proxy():
    source = _bills().iloc[:3].drop(columns="data_disponibilitat")
    base = construir_base_explicativa(source)
    strict = preveure_cost_efectiu_unitari(base, servei="Gas", consum_previst=100,
                                            data_origen="2026-01-01", minim_factures=1)
    assert strict["estat"] == "no_disponible"
    proxy = preveure_cost_efectiu_unitari(base, servei="Gas", consum_previst=100,
                                           data_origen="2026-01-01", minim_factures=1,
                                           politica_disponibilitat="emissio_aproximada")
    assert proxy["estat"] == "candidat_provisional"
    assert proxy["politica_disponibilitat"] == "emissio_aproximada"
    assert proxy["procedencia_temporal"] == "emissio_aproximada"

    too_early = preveure_cost_efectiu_unitari(
        construir_base_explicativa(_bills()), servei="Gas", consum_previst=10,
        data_origen="2025-02-01", minim_factures=1,
    )
    assert too_early["estat"] == "no_disponible"
    assert too_early["observacions_entrenament"] == 0


def test_payment_projection_keeps_charge_date_separate_and_never_confirms_payment():
    source = pd.DataFrame([{"servei": "Gas", "data_carrec_prevista": "2025-05-03", "import_factura_estimat_eur": 42},
                           {"servei": "Aigua", "data_carrec_prevista": None, "import_factura_estimat_eur": 20}])
    result = convertir_estimacions_en_pagaments(source)
    assert result.loc[0, "mes_sortida_prevista"] == "2025-05"
    assert result.loc[1, "mes_sortida_prevista"] is pd.NA or pd.isna(result.loc[1, "mes_sortida_prevista"])
    assert result["pagament_confirmat"].eq(False).all()
    assert result.loc[1, "estat_calendari"] == "calendari_incert"
    assert len(result) == len(source)


def test_wifi_contract_schema_requires_provenance_and_does_not_infer_expiry():
    source = pd.DataFrame([{"import_mensual_eur": 30, "data_inici": "2025-01-01",
                            "procedencia": "contracte facilitat"},
                           {"import_mensual_eur": 25, "data_inici": "2025-01-01"}])
    before = source.copy(deep=True)
    result = normalitzar_condicions_wifi(source)
    pd.testing.assert_frame_equal(source, before)
    assert pd.isna(result.loc[0, "data_fi"])
    assert result.loc[0, "estat"] == "informat_amb_procedencia"
    assert result.loc[1, "estat"] == "incomplet"


def test_paired_model_comparison_rejects_ambiguous_rows_and_uses_same_cases():
    from models_explicatius import comparar_prediccions_aparellades
    keys = {"servei": "Gas", "data_origen": "2025-01-01", "mes_objectiu": "2025-02-01", "horitzo_meses": 1}
    candidate = pd.DataFrame([{**keys, "import_real_eur": 12, "prediccio_eur": 10}])
    baseline = pd.DataFrame([{**keys, "import_real_eur": 12, "prediccio_eur": 13}])
    result = comparar_prediccions_aparellades(candidate, baseline)
    assert len(result["aparellades"]) == 1
    assert result["resum"].set_index("model").loc["candidat", "mae_eur"] == 2
    duplicate = pd.concat([baseline, baseline], ignore_index=True)
    with pytest.raises(ValueError, match="més d'una fila"):
        comparar_prediccions_aparellades(candidate, duplicate)


def test_training_sample_has_separate_policies_period_cutoff_and_required_fields():
    source = _bills().iloc[:3].copy()
    source.loc[0, "data_emissio"] = "2025-06-01"
    source.loc[1, "data_disponibilitat"] = "2025-06-01"
    source.loc[1, "data_emissio"] = "2025-03-05"
    source.loc[2, "data_fi"] = "2025-06-01"
    source.loc[3] = {"factura_id": "g", "servei": "Gas", "tipus_factura": "ordinaria",
                     "data_inici": "2025-04-01", "data_fi": "2025-04-30",
                     "data_emissio": "2025-04-30", "data_disponibilitat": "2025-04-30",
                     "consum": 90, "unitat_consum": "kWh", "import_total": 60,
                     "duplicat_exclos": False}
    base = construir_base_explicativa(source)
    strict = construir_mostra_entrenament_explicativa(base, data_origen="2025-05-01")
    approximate = construir_mostra_entrenament_explicativa(
        base, data_origen="2025-05-01", politica_disponibilitat="emissio_aproximada",
    )
    assert len(strict["mostra"]) == 1
    assert len(approximate["mostra"]) == 2
    assert "factura_emesa_despres_de_l_origen" in strict["detall"].loc[0, "motiu_no_apte_entrenament"]
    assert "disponible_despres_de_l_origen" in strict["detall"].loc[1, "motiu_no_apte_entrenament"]
    assert "periode_no_finalitzat_a_l_origen" in strict["detall"].loc[2, "motiu_no_apte_entrenament"]
    assert set(approximate["mostra"]["politica_disponibilitat"]) == {"emissio_aproximada"}
    matrix = diagnosticar_policies_disponibilitat(base, data_origen="2025-05-01")
    assert set(matrix["diagnostic_periode"]["politica_disponibilitat"]) == {"acreditada", "emissio_aproximada"}


def test_component_candidates_fit_fixed_daily_usage_and_explicit_factor_only():
    dates = [("2025-01-01", "2025-01-30", "2025-01-31"),
             ("2025-02-01", "2025-02-28", "2025-03-01"),
             ("2025-03-01", "2025-03-30", "2025-03-31")]
    source = pd.DataFrame([
        {"servei": "Electricitat", "tipus_factura": "ordinaria", "data_inici": start,
         "data_fi": end, "data_disponibilitat": available, "consum": 100,
         "import_total": 80, "import_fix": 10, "import_variable": 60, "import_iva_aigua": 7.0,
         "base_taxable": 70, "duplicat_exclos": False}
        for start, end, available in dates
    ])
    base = construir_base_explicativa(source)
    results = preveure_components_factura(
        base, servei="Electricitat", data_origen="2025-04-01", dies_prevists=30,
        consum_previst=120, components_prevists={"base_taxable": 72},
        especificacions=(
            {"component": "fix", "camp_import": "import_fix", "mode": "fix_per_factura"},
            {"component": "fix_dies", "camp_import": "import_fix", "mode": "per_dia"},
            {"component": "variable", "camp_import": "import_variable", "mode": "per_consum"},
            {"component": "iva", "camp_import": "import_iva_aigua", "mode": "factor_sobre_component", "camp_base": "base_taxable"},
        ),
    ).set_index("component")
    assert results.loc["fix", "prediccio_eur"] == 10
    assert results.loc["fix_dies", "prediccio_eur"] == pytest.approx(10)
    assert results.loc["variable", "prediccio_eur"] == pytest.approx(72)
    assert results.loc["iva", "prediccio_eur"] == pytest.approx(7.2)
    assert results["politica_disponibilitat"].eq("acreditada").all()


def test_csv_roundtrip_preserves_ids_dates_booleans_nulls_and_invalid_fields():
    import io
    csv = (
        "numero_factura;fitxer_id;data_emissio;import_total;duplicat_exclos;possible_duplicat\n"
        "000012;file-x;2025-01-04;1.234,56;False;True\n"
        ";file-y;bad-date;bad-money;;False\n"
    ).encode("utf-8")
    facts = carregar_factures_csv_estructurat(csv)
    assert facts.loc[0, "numero_factura"] == "000012"
    assert facts.loc[0, "import_total"] == pytest.approx(1234.56)
    assert facts.loc[0, "duplicat_exclos"] == False
    assert facts.loc[0, "possible_duplicat"] == True
    assert pd.isna(facts.loc[1, "numero_factura"])
    assert facts.loc[1, "csv_invalid_data_emissio"]
    assert facts.loc[1, "csv_invalid_import_total"]
    assert pd.isna(facts.loc[1, "import_total"])
    movement_csv = "Any;Mes;Dia;Tipus;Categoria;Concepte;Obs;Import\n2025;1;2;Fixe;Serveis;Gas;;-12,50\n".encode()
    movements = carregar_moviments_csv_estructurat(io.BytesIO(movement_csv))
    assert movements.loc[0, "Any"] == 2025
    assert movements.loc[0, "Import"] == pytest.approx(-12.5)


def test_json_roundtrip_preserves_nested_readings_without_eval_and_excludes_pdf_text():
    import json
    source = pd.DataFrame([{
        "factura_id": "g1", "lectures": [{"consum_m3": 12, "consum_kwh": 138}],
        "lectures_aigua": [], "pdf_text_complet": "NO EXPORTAR",
    }])
    payload = exportar_factures_json_estructurat(source)
    decoded = json.loads(payload)
    assert "pdf_text_complet" not in decoded[0]
    restored = carregar_factures_json_estructurat(payload)
    assert restored.loc[0, "lectures"] == [{"consum_m3": 12, "consum_kwh": 138}]


def test_csv_parses_only_valid_json_nested_cells_and_marks_python_repr_unparsed():
    raw = (
        'factura_id;lectures\n'
        'json;"[{""consum_m3"":12}]"\n'
        'repr;"[{\'consum_m3\': 12}]"\n'
    ).encode("utf-8")
    result = carregar_factures_csv_estructurat(raw)
    assert result.loc[0, "lectures"] == [{"consum_m3": 12}]
    assert result.loc[1, "csv_invalid_estructura_lectures"]
    assert isinstance(result.loc[1, "lectures"], str)


def test_consolidated_physical_normalization_uses_naturgy_reading_units_and_aptitude():
    from normalitzacio import normalitzar_factures
    raw = pd.DataFrame([{
        "factura_id": "ng-1", "companyia": "Naturgy", "servei": "Gas",
        "numero_factura": "FE123", "data_emissio": "2025-03-02",
        "data_disponibilitat": "2025-03-03", "data_inici": "2025-02-01",
        "data_fi": "2025-02-28", "tipus_factura": "ordinaria",
        "tipus_lectura": "real", "consum": 12, "unitat_consum": "kWh",
        "consum_apte_model_base": False, "import_total": 60,
        "lectures": [{"consum_m3": 12, "consum_kwh": 138}],
    }])
    result = construir_base_explicativa(normalitzar_factures(raw))
    assert len(result) == 1
    assert result.loc[0, "consum"] == 12
    assert result.loc[0, "consum_m3_normalitzat"] == 12
    assert result.loc[0, "consum_kwh_normalitzat"] == 138
    assert result.loc[0, "consum_model_normalitzat"] == 138
    assert result.loc[0, "unitat_consum_model"] == "kWh"
    assert bool(result.loc[0, "aptitud_fisica"])


def test_water_component_candidate_runs_asof_calendar_consumption_and_complete_amount():
    rows = []
    for month in pd.date_range("2025-01-01", "2025-08-01", freq="MS"):
        end = month + pd.offsets.MonthEnd(0)
        issue = end + pd.Timedelta(days=2)
        rows.append({
            "factura_id": f"water-{month:%Y%m}", "servei": "Aigua", "servei_normalitzat": "Aigua",
            "companyia_normalitzada": "Agbar", "tipus_factura": "ordinaria",
            "data_inici": month, "data_fi": end, "data_emissio": issue,
            "data_disponibilitat": issue + pd.Timedelta(days=1),
            "data_registre_economic_observada": issue + pd.Timedelta(days=2),
            "import_registre_economic_observat": 45.0,
            "consum": 8.0, "consum_m3_normalitzat": 8.0, "consum_apte_model_base": True,
            "unitat_consum": "m3", "import_total": 45.0, "duplicat_exclos": False,
            "import_subministrament_aigua": 24.0, "import_quota_servei_aigua": 18.0,
            "import_consum_variable_aigua": 6.0, "consum_m3_detall_subministrament": 8.0,
            "import_canon_aigua": 6.0, "import_iva_aigua": 3.0,
            "import_clavegueram": 2.0, "import_residus": 5.0, "import_tmtr": 5.0,
        })
    negative = rows[0].copy()
    negative["factura_id"] = "negative-water"
    negative["import_total"] = -45.0
    rows.append(negative)
    base = construir_base_explicativa(pd.DataFrame(rows))
    sample = construir_mostra_entrenament_explicativa(
        base, data_origen="2025-09-10", politica_disponibilitat="acreditada",
    )["mostra"]
    result = preveure_candidat_aigua_components(
        sample, moviments_entrenament=pd.DataFrame(), data_origen="2025-09-10",
        mes_objectiu="2025-10-01", horitzo_meses=3,
    )
    assert result["estat_prediccio"] == "completa"
    assert result["complet"] is True
    assert result["factures_previstes"] >= 1
    assert result["import_pagament_previst_eur"] > 0
    assert result["consum_previst"] is not None
    assert result["documents_import_negatiu_exclosos"] == 1


def test_structural_calendar_zero_is_distinct_from_unavailable_payment_prediction():
    from models_explicatius import preveure_candidat_aigua_components

    training = pd.DataFrame([
        {"factura_id": f"water-{month}", "servei": "Aigua", "servei_normalitzat": "Aigua",
         "tipus_factura": "ordinaria", "data_inici": start, "data_fi": end,
         "data_emissio": end, "data_disponibilitat": end,
         "data_registre_economic_observada": issue + pd.Timedelta(days=4),
         "import_registre_economic_observat": 40.0,
         "consum": 10.0, "unitat_consum": "m3", "import_total": 40.0,
         "duplicat_exclos": False}
        for month, start, end, issue in [
            (1, pd.Timestamp("2025-01-01"), pd.Timestamp("2025-02-28"), pd.Timestamp("2025-02-28")),
            (3, pd.Timestamp("2025-03-01"), pd.Timestamp("2025-04-30"), pd.Timestamp("2025-04-30")),
            (5, pd.Timestamp("2025-05-01"), pd.Timestamp("2025-06-30"), pd.Timestamp("2025-06-30")),
        ]
    ])
    unavailable = preveure_candidat_aigua_components(
        pd.DataFrame(), moviments_entrenament=pd.DataFrame(),
        data_origen="2025-08-01", mes_objectiu="2025-10-01", horitzo_meses=3,
    )
    structural_zero = preveure_candidat_aigua_components(
        training, moviments_entrenament=pd.DataFrame(),
        data_origen="2025-08-01", mes_objectiu="2025-10-01", horitzo_meses=3,
    )
    assert unavailable["import_pagament_previst_eur"] is None
    assert unavailable["estat_prediccio"] == "no_disponible"
    assert structural_zero["import_pagament_previst_eur"] == 0.0
    assert structural_zero["estat_prediccio"] == "no_pagament_previst_per_calendari"


def test_water_candidate_predicts_first_lead_from_documentary_calendar(monkeypatch):
    import models_explicatius as models

    rows = []
    for i, start in enumerate(pd.to_datetime([
        "2024-11-04", "2025-01-04", "2025-03-04", "2025-05-04", "2025-07-04",
    ])):
        end = start + pd.DateOffset(months=2)
        issue = end + pd.Timedelta(days=12)
        rows.append({
            "factura_id": f"water-cycle-{i}", "servei": "Aigua", "servei_normalitzat": "Aigua",
            "tipus_factura": "ordinaria", "data_inici": start, "data_fi": end,
            "data_emissio": issue, "data_disponibilitat": issue + pd.Timedelta(days=1),
            "data_registre_economic_observada": issue + pd.Timedelta(days=4),
            "import_registre_economic_observat": 43.31, "import_total": 43.31,
            "consum": 10.0, "unitat_consum": "m3", "aptitud_fisica": i not in (1, 2),
            "duplicat_exclos": False,
        })
    raw = pd.DataFrame(rows)
    physical = raw.loc[raw["aptitud_fisica"]].copy()
    # Dos absències físiques consecutives no poden transformar la cadència
    # documental bimestral en una seqüència quadrimestral.
    _patch_monthly_water_forecast(monkeypatch, models)
    observed_consumption = []
    def components(*args, **kwargs):
        observed_consumption.append(kwargs.get("consum_previst"))
        return pd.DataFrame([{"component": "subministrament", "prediccio_eur": 43.31}])
    monkeypatch.setattr(models, "preveure_components_factura", components)
    result = models.preveure_candidat_aigua_components(
        physical, calendar_training_df=raw, moviments_entrenament=pd.DataFrame(),
        data_origen="2025-10-01", mes_objectiu="2025-11-01", horitzo_meses=3,
    )
    assert result["complet"] is True
    assert result["mes_pagament_previst"] == pd.Timestamp("2025-11-01")
    assert result["import_pagament_previst_eur"] == pytest.approx(43.31)
    assert result["factures_previstes"] == 1
    assert result["diagnostic_calendari"].loc[0, "cadencia_mesos_mediana"] == 2
    assert result["consum_previst"] == pytest.approx(61.0)
    assert observed_consumption == [pytest.approx(61.0)]
    trace = result["traçabilitat_periodes"].iloc[0]
    assert trace["periode_facturacio_inici_previst"] == pd.Timestamp("2025-09-05")
    assert trace["consum_previst"] == pytest.approx(61.0)
    assert trace["components_requerits"] == "subministrament_total; import_canon_aigua; import_iva_aigua; import_clavegueram; import_residus; import_tmtr"
    assert trace["import_factura_estimat_eur"] == pytest.approx(43.31)
    assert trace["mes_registre_economic_probable"] == "2025-11"
    assert trace["estat_import"] == "import_projectat_complet"


def test_water_pending_invoice_with_past_unobserved_register_is_not_shifted_forward(monkeypatch):
    import models_explicatius as models

    rows = []
    for i, start in enumerate(pd.to_datetime([
        "2024-11-04", "2025-01-04", "2025-03-04", "2025-05-04", "2025-07-04",
    ])):
        end = start + pd.DateOffset(months=2)
        issue = end + pd.Timedelta(days=12)
        rows.append({
            "factura_id": f"water-pending-{i}", "servei": "Aigua", "servei_normalitzat": "Aigua",
            "tipus_factura": "ordinaria", "data_inici": start, "data_fi": end,
            "data_emissio": issue, "data_disponibilitat": issue + pd.Timedelta(days=1),
            "data_registre_economic_observada": issue + pd.Timedelta(days=4) if i < 4 else pd.NaT,
            "import_registre_economic_observat": 43.31 if i < 4 else None,
            "import_total": 43.31, "consum": 10.0, "unitat_consum": "m3",
            "duplicat_exclos": False,
        })
    training = pd.DataFrame(rows)
    monkeypatch.setattr(models, "preveure_components_factura", lambda *a, **k: pd.DataFrame([{
        "component": "subministrament", "prediccio_eur": 43.31,
    }]))
    result = models.preveure_candidat_aigua_components(
        training, moviments_entrenament=pd.DataFrame(), data_origen="2025-10-01",
        mes_objectiu="2025-11-01", horitzo_meses=3,
    )
    pending = result["calendari_previst"].loc[
        result["calendari_previst"]["estat_calendari"].eq("possible_pendent_no_confirmat")
    ].iloc[0]
    assert pending["data_registre_economic_probable"] < pd.Timestamp("2025-10-01")
    predicted_period = result["calendari_previst"].loc[
        result["calendari_previst"]["mes_registre_economic_probable"].eq("2025-11")
    ].iloc[0]
    assert predicted_period["periode_facturacio_inici_previst"] == pd.Timestamp("2025-09-05")
    assert predicted_period["data_registre_economic_probable"] > pd.Timestamp("2025-10-01")
    assert result["import_pagament_previst_eur"] == pytest.approx(43.31)
    assert result["complet"] is True


def test_validation_markdown_has_stable_titles_counts_truncation_and_omits_ids():
    from informe_validacio_explicatiu import construir_informe_validacio_markdown

    report = construir_informe_validacio_markdown({
        "EXP-09": {
            "title": "Factures normalitzades: detall",
            "frame": pd.DataFrame([{"servei": "Aigua", "import_total": 42.0,
                                    "fitxer_id": "drive-secret-id"}]),
            "total": 8, "truncated": True, "status": "Disponible",
            "export_exclude": ("fitxer_id",),
        },
        "EXP-10": {
            "title": "Configuració del backtesting", "frame": pd.DataFrame(),
            "total": 0, "truncated": False, "status": "Pendent",
        },
    })
    assert "## EXP-09 — Factures normalitzades: detall" in report
    assert "Files totals: 8; files exportades: 1; detall truncat: sí" in report
    assert "fitxer_id" not in report
    assert "drive-secret-id" not in report
    assert "## EXP-10 — Configuració del backtesting" in report
    assert "Taula absent o buida." in report


def test_explanatory_diagnostic_declares_the_stable_table_ids_and_download_action():
    from pathlib import Path

    source = Path("diagnostic_models_explicatius.py").read_text(encoding="utf-8")
    for identifier in ("EXP-01", "EXP-02", "EXP-03", "EXP-04", "EXP-05", "EXP-06",
                       "EXP-07", "EXP-08", "EXP-09", "EXP-10", "EXP-11", "EXP-12",
                       "EXP-13", "EXP-14", "EXP-15"):
        assert identifier in source
    assert '"Descarregar informe de validació"' in source
    assert '"data_referencia"' in source and '"final_desenvolupament"' in source
