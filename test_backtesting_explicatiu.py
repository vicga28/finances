import pandas as pd
import pytest

from backtesting_explicatiu import (
    executar_backtesting_rolling_origin_explicatiu,
    fusionar_traçabilitat_calendari,
    generar_origens_desenvolupament,
    preparar_detall_exp12,
    resumir_disponibilitat_lead,
)


def test_fusionar_traçabilitat_exp14_reuses_candidate_output_without_multiplying_rows():
    calendar = pd.DataFrame([{
        "servei": "Aigua", "data_origen": pd.Timestamp("2025-10-01"),
        "periode_facturacio_inici_previst": pd.Timestamp("2025-09-05"),
        "periode_facturacio_fi_previst": pd.Timestamp("2025-11-04"),
        "mes_registre_economic_probable": "2025-11", "estat_import": "no_disponible",
    }])
    trace = pd.DataFrame([{
        "servei": "Aigua", "data_origen": pd.Timestamp("2025-10-01"),
        "periode_facturacio_inici_previst": pd.Timestamp("2025-09-05"),
        "periode_facturacio_fi_previst": pd.Timestamp("2025-11-04"),
        "mes_registre_economic_probable": "2025-11", "horitzo_meses": 1,
        "consum_previst": 61.0, "components_requerits": "quota; consum",
        "components_estimats": "quota=10 EUR; consum=20 EUR",
        "import_factura_estimat_eur": 30.0, "estat_import": "import_projectat_complet",
    }])
    result = fusionar_traçabilitat_calendari(calendar, trace)
    assert len(result) == len(calendar) == 1
    assert result.loc[0, "import_factura_estimat_eur"] == 30.0
    assert calendar.loc[0, "estat_import"] == "no_disponible"
    with pytest.raises(ValueError, match="no és unívoca"):
        fusionar_traçabilitat_calendari(calendar, pd.concat([trace, trace], ignore_index=True))


def _movements():
    rows = []
    amounts = {"Aigua": 40.0, "Electricitat": 60.0, "Gas": 25.0, "WiFi": 30.0}
    for month in pd.date_range("2022-01-01", "2025-12-01", freq="MS"):
        for service, amount in amounts.items():
            if service in {"Aigua", "Gas"} and month.month % 2:
                continue
            rows.append({"Any": month.year, "Mes": month.month, "Dia": 5,
                         "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": service,
                         "Obs": "synthetic", "Import": amount})
    return pd.DataFrame(rows)


def _invoices():
    rows = []
    for month in pd.date_range("2023-01-01", "2024-12-01", freq="MS"):
        start = month
        end = month + pd.offsets.MonthEnd(0)
        issue = end + pd.Timedelta(days=2)
        for service in ("Aigua", "Electricitat", "Gas", "WiFi"):
            rows.append({
                "factura_id": f"{service}-{month:%Y%m}", "servei": service,
                "companyia": {"Aigua": "Agbar", "Electricitat": "Endesa",
                              "Gas": "Naturgy", "WiFi": "Contracte"}[service],
                "tipus_factura": "ordinaria", "data_inici": start,
                "data_fi": end, "data_emissio": issue,
                "data_disponibilitat": issue + pd.Timedelta(days=1),
                "consum": 10.0, "import_total": 25.0,
                "duplicat_exclos": False,
            })
    for row in rows:
        if row["factura_id"] == "Aigua-202412":
            row["numero_factura"] = "AG-202412"
            row["hash_pdf"] = "same-water-pdf"
    for row in rows:
        if row["factura_id"] == "Aigua-202412":
            row["numero_factura"] = "AG-202412"
            row["hash_pdf"] = "same-water-pdf"
    rows.extend([
        {"factura_id": "future-duplicate", "servei": "Aigua", "companyia": "Agbar",
         "numero_factura": "AG-202412", "hash_pdf": "same-water-pdf",
         "tipus_factura": "ordinaria", "data_inici": "2024-12-01",
         "data_fi": "2024-12-31", "data_emissio": "2025-02-01",
         "data_disponibilitat": "2025-02-02", "consum": 999,
         "import_total": 999, "duplicat_exclos": False},
        {"factura_id": "future", "servei": "Gas", "tipus_factura": "ordinaria",
         "companyia": "Naturgy",
         "data_inici": "2024-12-01", "data_fi": "2024-12-31",
         "data_emissio": "2025-02-01", "data_disponibilitat": "2025-02-02",
         "consum": 999, "import_total": 999, "duplicat_exclos": False},
        {"factura_id": "adjustment", "servei": "Gas", "tipus_factura": "regularitzacio",
         "companyia": "Naturgy",
         "data_inici": "2024-10-01", "data_fi": "2024-10-31",
         "data_emissio": "2024-11-02", "data_disponibilitat": "2024-11-03",
         "consum": 500, "import_total": 500, "duplicat_exclos": False},
    ])
    return pd.DataFrame(rows)


def test_rolling_backtest_is_asof_policy_specific_and_paired_on_same_targets():
    seen = []

    def candidate(training, *, moviments_entrenament, servei, data_origen, mes_objectiu,
                  horitzo_meses, politica_disponibilitat):
        assert training["data_fi"].le(data_origen).all()
        assert training["data_disponibilitat_model"].le(data_origen).all()
        assert training["politica_disponibilitat"].eq(politica_disponibilitat).all()
        assert not training["factura_id"].eq("future").any()
        assert not training["factura_id"].eq("adjustment").any()
        if servei == "Aigua":
            prior_copy = training.loc[training["factura_id"].eq("Aigua-202412")]
            assert len(prior_copy) == 1
            assert not bool(prior_copy.iloc[0].get("duplicat_exclos", False))
        assert moviments_entrenament["estat_completesa"].eq("complet").all()
        assert moviments_entrenament["periode_historic"].eq("prioritari_des_de_2023_07").all()
        movement_months = pd.to_datetime(moviments_entrenament["mes_clau"]).dt.to_period("M")
        assert movement_months.max() <= (data_origen.to_period("M") - 2)
        seen.append((servei, data_origen, mes_objectiu, horitzo_meses, politica_disponibilitat))
        return {"consum_previst": 10.0, "import_factura_estimat_eur": 25.0,
                "import_pagament_previst_eur": 25.0, "mes_pagament_previst": mes_objectiu}

    result = executar_backtesting_rolling_origin_explicatiu(
        _invoices(), _movements(), dates_origen=["2025-01-15"],
        data_avaluacio="2026-12-05", predictor_candidat=candidate,
        politica_disponibilitat="acreditada", retard_mesos_complets=1,
        horitzo_maxim=2, fi_mostra_desenvolupament="2025-12-01",
    )
    detail = result["detall"]
    assert len(detail) == 8
    assert detail["horitzo_meses"].tolist() == [1, 2] * 4
    assert detail["politica_disponibilitat"].eq("acreditada").all()
    assert detail["politica_completesa_moviments"].eq(1).all()
    assert len(seen) == 8
    assert detail["prediccio_candidat_eur"].eq(25.0).all()
    assert result["aparellades"]["cas_aparellat"].all()
    assert result["metriques"]["casos_aparellats"].eq(1).all()
    assert result["metriques"]["mae_aparellada_eur"].notna().all()
    assert {"exactitud_ocurrencia_pct", "recall_ocurrencia_pct"}.issubset(result["metriques"].columns)
    assert {"acumulades", "auditoria_calendari", "calendari_projectat"}.issubset(result)
    assert not detail["mostra_reservada_exclosa"].any()
    assert result["auditoria_entrenament"]["documents_aptes_entrenament"].gt(0).all()


def test_full_development_origin_window_is_explicitly_configurable():
    origins = generar_origens_desenvolupament()
    assert len(origins) == 32
    assert origins[0] == pd.Timestamp("2023-07-01")
    assert origins[-1] == pd.Timestamp("2026-02-01")


def test_report_helpers_prioritize_missing_first_leads_and_label_structural_zero_mae():
    detail = pd.DataFrame([
        {"servei": "Aigua", "data_origen": "2025-01-01", "horitzo_meses": 1,
         "estat_prediccio_candidat": "no_disponible", "motiu_no_disponibilitat_candidat": "consum_absent",
         "prediccio_candidat_eur": None, "actual_eur": 43.31, "error_candidat_eur": None, "cas_aparellat": False},
        {"servei": "Aigua", "data_origen": "2025-03-01", "horitzo_meses": 1,
         "estat_prediccio_candidat": "no_disponible", "motiu_no_disponibilitat_candidat": "component_absent",
         "prediccio_candidat_eur": None, "actual_eur": 43.31, "error_candidat_eur": None, "cas_aparellat": False},
        {"servei": "Aigua", "data_origen": "2025-02-01", "horitzo_meses": 2,
         "estat_prediccio_candidat": "no_pagament_previst_per_calendari", "motiu_no_disponibilitat_candidat": "",
         "prediccio_candidat_eur": 0.0, "actual_eur": 0.0, "error_candidat_eur": 0.0, "cas_aparellat": True},
    ])
    prioritized = preparar_detall_exp12(detail, limit=3)
    assert prioritized.iloc[0]["data_origen"] == "2025-03-01"
    assert prioritized.iloc[1]["data_origen"] == "2025-01-01"
    cadence = pd.DataFrame([
        {"servei": "Aigua", "data_origen": "2025-02-01", "cadencia_mesos_mediana": 2},
        {"servei": "Aigua", "data_origen": "2025-03-01", "cadencia_mesos_mediana": 2},
    ])
    summary = resumir_disponibilitat_lead(detail, cadence)
    zero = summary.loc[summary["estat_prediccio_candidat"].eq("no_pagament_previst_per_calendari")].iloc[0]
    assert zero["cadencia_mesos_mediana"] == 2
    assert zero["zeros_estructurals"] == 1
    assert zero["mae_eur"] == 0
    assert zero["interpretacio_mae"] == "només mesos sense pagament"


def test_explanatory_baseline_matches_consolidated_predictor_on_same_keys():
    from backtesting_explicatiu import _BASELINE, _selected_baseline_predictions
    from historic_pagaments import construir_historic_pagaments
    from prediccio_pagaments import predecir_pagaments

    origin = pd.Timestamp("2025-01-01")
    historic = construir_historic_pagaments(
        _movements(), data_referencia="2026-12-05", retard_mesos_complets=1,
    )
    expected = predecir_pagaments(
        historic, data_referencia=origin, horitzo_meses=3,
        incloure_transicio=False, finestra_ocurrencia_meses=12,
    )["prediccions_mensuals"]
    actual = _selected_baseline_predictions(historic, origin, 3)
    for service, (occurrence, amount) in _BASELINE.items():
        selected = expected.loc[
            expected["servei"].eq(service)
            & expected["model_ocurrencia"].eq(occurrence)
            & expected["model_import"].eq(amount)
        ].sort_values("mes_objectiu").reset_index(drop=True)
        observed = actual.loc[actual["servei"].eq(service)].sort_values("mes_objectiu").reset_index(drop=True)
        assert observed["mes_objectiu"].tolist() == pd.to_datetime(selected["mes_objectiu"]).tolist()
        assert observed["prediccio_baseline_eur"].tolist() == selected["import_calendari_mes_probable_eur"].tolist()


def test_monthly_occurrence_and_accumulated_metrics_require_available_months():
    def candidate(training, *, mes_objectiu, **kwargs):
        return {
            "import_pagament_previst_eur": 25.0,
            "import_factura_estimat_eur": 30.0,
            "mes_pagament_previst": mes_objectiu,
            "complet": True,
        }

    result = executar_backtesting_rolling_origin_explicatiu(
        _invoices(), _movements(), dates_origen=["2025-01-15"],
        data_avaluacio="2026-12-05", predictor_candidat=candidate,
        politica_disponibilitat="acreditada", retard_mesos_complets=1,
        horitzo_maxim=6, fi_mostra_desenvolupament="2026-02-01",
    )
    metrics = result["metriques"]
    candidate_metrics = metrics[metrics["model"].eq("candidat")]
    assert candidate_metrics["casos_ocurrencia"].gt(0).all()
    assert candidate_metrics["casos_import_documental_estimats"].gt(0).all()
    accumulated = result["acumulades"]
    assert set(accumulated["horitzo_acumulat_meses"]) == {3, 6, 12}
    assert accumulated.loc[accumulated["horitzo_acumulat_meses"].eq(3), "estat"].eq("disponible").all()
    assert accumulated.loc[accumulated["horitzo_acumulat_meses"].eq(12), "estat"].eq("horitzo_incomplet_o_prediccio_absent").any()
    compact = result["resum_acumulades"]
    assert compact["horitzo_acumulat_meses"].isin([3, 6, 12]).all()
    assert {"mae_aparellada_acumulada_eur", "cobertura_pct"}.issubset(compact.columns)


def test_completeness_delays_zero_and_one_keep_distinct_training_cutoffs():
    max_months = {}
    for delay in (0, 1):
        def candidate(training, *, moviments_entrenament, **kwargs):
            month = pd.to_datetime(moviments_entrenament["mes_clau"], errors="coerce").max()
            max_months[delay] = month.to_period("M") if pd.notna(month) else None
            return {"import_pagament_previst_eur": 1.0, "mes_pagament_previst": kwargs.get("mes_objectiu")}

        executar_backtesting_rolling_origin_explicatiu(
            _invoices(), _movements(), dates_origen=["2025-01-15"],
            data_avaluacio="2026-12-05", predictor_candidat=candidate,
            politica_disponibilitat="emissio_aproximada", retard_mesos_complets=delay,
            horitzo_maxim=1, fi_mostra_desenvolupament="2025-12-01",
        )
    assert max_months[0] > max_months[1]


def test_origin_checkpoint_resume_matches_uninterrupted_result():
    kwargs = dict(
        factures_raw_df=_invoices(),
        moviments_df=_movements(),
        dates_origen=["2025-01-15", "2025-02-15"],
        data_avaluacio="2026-02-28",
        predictor_candidat=None,
        politica_disponibilitat="emissio_aproximada",
        retard_mesos_complets=1,
        horitzo_maxim=1,
        fi_mostra_desenvolupament="2025-12-01",
    )
    complete = executar_backtesting_rolling_origin_explicatiu(**kwargs)
    persisted_events = []

    def persist_one_origin(event):
        if event["event"] == "origin_completed":
            persisted_events.append(event)

    partial = executar_backtesting_rolling_origin_explicatiu(
        **kwargs,
        progress_callback=persist_one_origin,
        stop_requested=lambda: bool(persisted_events),
    )
    assert partial["execution_status"] == "partial"
    assert len(persisted_events) == 1
    saved = persisted_events[0]
    resumed = executar_backtesting_rolling_origin_explicatiu(
        **kwargs,
        initial_partial_rows=saved["tables"],
        completed_origin_keys=[saved["origin"]],
    )
    assert resumed["execution_status"] == "complete"
    for key in (
        "detall", "aparellades", "metriques", "acumulades",
        "resum_acumulades", "auditoria_entrenament", "auditoria_calendari",
        "calendari_projectat", "traçabilitat_candidat",
    ):
        pd.testing.assert_frame_equal(complete[key], resumed[key])


def test_approximate_policy_is_explicit_and_never_uses_missing_availability_as_fallback():
    invoices = _invoices().drop(columns="data_disponibilitat")
    seen = []

    def candidate(training, *, moviments_entrenament, servei, data_origen, mes_objectiu,
                  horitzo_meses, politica_disponibilitat):
        seen.append((training.copy(), politica_disponibilitat))
        return {"import_pagament_previst_eur": 20, "mes_pagament_previst": mes_objectiu}

    strict = executar_backtesting_rolling_origin_explicatiu(
        invoices, _movements(), dates_origen=["2025-01-15"],
        data_avaluacio="2026-12-05", predictor_candidat=candidate,
        politica_disponibilitat="acreditada", retard_mesos_complets=0,
        horitzo_maxim=1, fi_mostra_desenvolupament="2025-12-01",
    )
    assert strict["auditoria_entrenament"]["disponibilitat_absent"].gt(0).all()
    assert strict["auditoria_entrenament"]["documents_aptes_entrenament"].eq(0).all()
    assert strict["detall"]["n_documents_entrenament"].eq(0).all()
    assert len(seen) == 4 and all(frame.empty for frame, _ in seen)
    seen.clear()

    result = executar_backtesting_rolling_origin_explicatiu(
        invoices, _movements(), dates_origen=["2025-01-15"],
        data_avaluacio="2026-12-05", predictor_candidat=candidate,
        politica_disponibilitat="emissio_aproximada", retard_mesos_complets=0,
        horitzo_maxim=1, fi_mostra_desenvolupament="2025-12-01",
    )
    assert len(seen) == 4
    assert all(policy == "emissio_aproximada" for _, policy in seen)
    assert all(frame["politica_disponibilitat"].eq("emissio_aproximada").all()
               for frame, _ in seen)
    assert result["detall"]["politica_disponibilitat"].eq("emissio_aproximada").all()
    assert result["auditoria_entrenament"]["documents_aptes_entrenament"].gt(0).all()


def test_reserved_period_is_marked_and_candidate_not_called_for_reserved_targets(monkeypatch):
    import backtesting_explicatiu as backtest

    calls = []
    movement_input = _movements()
    heldout = pd.DataFrame([
        {"Any": 2026, "Mes": month, "Dia": 5, "Tipus": "Fixe",
         "Categoria": "Serveis", "Concepte": service, "Obs": "heldout synthetic",
         "Import": 9999.0}
        for month in range(5, 11)
        for service in ("Aigua", "Electricitat", "Gas", "WiFi")
    ])
    movement_input = pd.concat([movement_input, heldout], ignore_index=True)
    seen_by_historic = {}
    original_builder = backtest.construir_historic_pagaments

    def observe_input(frame, **kwargs):
        seen_by_historic["max_month"] = max(zip(frame["Any"], frame["Mes"]))
        return original_builder(frame, **kwargs)

    monkeypatch.setattr(backtest, "construir_historic_pagaments", observe_input)

    def candidate(training, *, moviments_entrenament, mes_objectiu, **kwargs):
        calls.append(mes_objectiu)
        return {"import_pagament_previst_eur": 1, "mes_pagament_previst": mes_objectiu}

    result = executar_backtesting_rolling_origin_explicatiu(
        _invoices(), movement_input, dates_origen=["2026-04-15"],
        data_avaluacio="2026-12-05", predictor_candidat=candidate,
        politica_disponibilitat="acreditada", retard_mesos_complets=1,
        horitzo_maxim=6, fi_mostra_desenvolupament="2026-02-01",
    )
    detail = result["detall"]
    assert detail.loc[detail["mostra_reservada_exclosa"], "estat_candidat"].eq(
        "mostra_reservada_no_utilitzada"
    ).all()
    reserved_rows = detail[detail["mostra_reservada_exclosa"]]
    assert reserved_rows["actual_eur"].isna().all()
    assert reserved_rows["prediccio_baseline_eur"].isna().all()
    assert reserved_rows["cas_potencial"].eq(False).all()
    assert not any(pd.Timestamp("2026-05-01") <= month <= pd.Timestamp("2026-10-01") for month in calls)
    assert seen_by_historic["max_month"] <= (2026, 2)
