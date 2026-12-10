import json
import hashlib
from io import BytesIO
from zipfile import ZipFile

import pandas as pd
import pyarrow as pa
import backtesting_components_explicatius as backtesting_components
from integracio_models_explicatius import construir_driver_provider_diagnostic
from models_components_energia_gas import carregar_components_mas09_zip
from models_explicatius import (
    carregar_factures_json_estructurat,
    carregar_moviments_csv_estructurat,
    exportar_factures_json_estructurat,
)
from normalitzacio import normalitzar_factures
from normalitzacio_moviments import preparar_moviments_economics
from backtesting_explicatiu import generar_origens_desenvolupament

from backtesting_components_explicatius import (
    assegurar_esquema_exp22_trace,
    executar_backtesting_components_energia_gas,
    executar_quatre_configuracions_components,
    exportar_quatre_configuracions_zip,
    resum_comparatiu_quatre_configuracions,
    resumir_aptitud_exp22,
    _metric_table,
    arrow_compatible_presentation_copy,
)
from test_backtesting_explicatiu import _invoices, _movements


def _components():
    rows = []
    for month in pd.date_range("2023-01-01", "2024-12-01", freq="MS"):
        issue = month + pd.offsets.MonthEnd(0) + pd.Timedelta(days=2)
        rows.append({
            "document_id": f"DOC-{month:%Y%m}", "factura_id": f"Electricitat-{month:%Y%m}",
            "servei": "Electricitat", "companyia": "Endesa", "regim_tarifari": "PVPC",
            "naturalesa_documental": "ordinaria", "causa_documental": "no_identificada",
            "data_emissio": issue, "data_disponibilitat": issue + pd.Timedelta(days=1),
            "duplicat_exclos": False, "component": "energia_pvpc_p1", "tram_id": f"p1-{month:%Y%m}",
            "valor_numeric": 1.0, "preu_unitari": 0.1, "unitat_preu": "EUR/kWh",
            "quantitat": 10.0, "unitat_quantitat": "kWh", "estat_extraccio": "extret",
            "rol_valor": "component", "import_calculat_eur": 1.0,
        })
    return pd.DataFrame(rows)


def test_rolling_candidate_reuses_asof_engine_and_reports_paired_and_cumulative_metrics():
    seen = []

    def provider(training, *, servei, data_origen, mes_objectiu, horitzo_meses,
                 politica_disponibilitat, calendar_training_df):
        assert training["data_fi"].le(data_origen).all()
        assert training["data_disponibilitat_model"].le(data_origen).all()
        seen.append((servei, data_origen, mes_objectiu, horitzo_meses))
        if servei == "Gas":
            return {
                "components_requerits": ("terme_fix",),
                "unitats_previstes": {"terme_fix": "EUR/dia"},
                "dies_prevists": 30, "fallback_baseline_eur": 25.0,
                "mes_pagament_previst": mes_objectiu,
            }
        if servei != "Electricitat":
            return {"components_requerits": ()}
        return {
            "regim_tarifari": "PVPC", "components_requerits": ("energia_pvpc_p1",),
            "quantitats_previstes": {"energia_pvpc_p1": 10.0},
            "unitats_previstes": {"energia_pvpc_p1": "EUR/kWh"},
            "unitats_quantitat_previstes": {"energia_pvpc_p1": "kWh"},
            "mes_pagament_previst": mes_objectiu, "factures_previstes": 1,
        }

    result = executar_backtesting_components_energia_gas(
        _invoices(), _movements(), _components(), driver_provider=provider,
        dates_origen=["2025-01-15"], data_avaluacio="2026-12-08",
        politica_disponibilitat="acreditada", retard_mesos_complets=1,
        horitzo_maxim=3, fi_mostra_desenvolupament="2025-12-01",
    )
    details = result["detall"]
    electric = details.loc[details["servei"].eq("Electricitat")]
    assert len(electric) == 3
    assert electric["estat_prediccio_candidat"].eq("explicativa_completa").all()
    assert electric["prediccio_candidat_eur"].eq(1.0).all()
    metrics = result["metriques_candidates"]
    pure = metrics.loc[metrics["servei"].eq("Electricitat") & metrics["model"].eq("explicatiu_pur")]
    assert len(pure) == 3
    assert pure["casos_potencials"].eq(1).all()
    assert pure["parelles_baseline"].eq(1).all()
    assert set(result["comparacio_aparellada_candidates"]["servei"]) == {"Electricitat", "Gas"}
    paired_metrics = result["metriques_aparellades_candidates"]
    assert set(paired_metrics["model"]) == {"explicatiu_pur", "explicatiu_amb_fallback"}
    assert paired_metrics["casos_aparellats"].eq(1).all()
    gas_fallback = metrics.loc[
        metrics["servei"].eq("Gas") & metrics["model"].eq("explicatiu_amb_fallback")
    ]
    assert not gas_fallback.empty
    assert gas_fallback["fallbacks"].eq(1).all()
    assert gas_fallback["casos_valids"].eq(gas_fallback["casos_potencials"]).all()
    assert result["errors_acumulats_candidates"].loc[
        result["errors_acumulats_candidates"]["servei"].eq("Electricitat")
        & result["errors_acumulats_candidates"]["model"].eq("explicatiu_pur")
        & result["errors_acumulats_candidates"]["horitzo_acumulat"].eq(3), "estat"
    ].iloc[0] == "complet"
    assert all(not pd.isna(item[1]) for item in seen)
    assert not details["mostra_reservada_exclosa"].any()


def test_reserved_targets_never_call_component_driver_provider():
    called = []

    def provider(*args, **kwargs):
        called.append(kwargs.get("mes_objectiu"))
        return {"components_requerits": ()}

    result = executar_backtesting_components_energia_gas(
        _invoices(), _movements(), _components(), driver_provider=provider,
        dates_origen=["2026-04-01"], data_avaluacio="2026-12-08",
        politica_disponibilitat="emissio_aproximada", retard_mesos_complets=1,
        horitzo_maxim=1, fi_mostra_desenvolupament="2026-02-01",
    )
    assert called == []
    assert result["detall"]["mostra_reservada_exclosa"].all()
    # L'estat d'avaluabilitat el reporta el motor existent; la predicció
    # pròpiament dita queda absent perquè el provider no s'ha invocat.
    assert result["detall"]["estat_candidat"].eq("mostra_reservada_no_utilitzada").all()
    assert result["detall"]["estat_prediccio_candidat"].isna().all()


def test_four_configurations_reuse_inputs_and_export_identified_scenarios():
    invoices, movements, components = _invoices(), _movements(), _components()
    invoices_before = invoices.copy(deep=True)
    movements_before = movements.copy(deep=True)
    components_before = components.copy(deep=True)
    factory_delays = []

    def provider_factory(delay):
        factory_delays.append(delay)

        def provider(*_args, **kwargs):
            return {
                "components_requerits": (),
                "causa_absencia": f"fixture_sintetic_R{delay}",
                "mes_pagament_previst": kwargs.get("mes_objectiu"),
            }

        return provider

    results = executar_quatre_configuracions_components(
        invoices, movements, components, driver_provider_factory=provider_factory,
        dates_origen=["2025-01-15"], data_avaluacio="2026-12-08",
        horitzo_maxim=1, fi_mostra_desenvolupament="2025-12-01",
    )
    expected = {
        "acreditada_R0", "acreditada_R1",
        "emissio_aproximada_R0", "emissio_aproximada_R1",
    }
    assert set(results) == expected
    assert factory_delays == [0, 1, 0, 1]
    for scenario, result in results.items():
        assert result["escenari_id"] == scenario
        assert result["detall"]["escenari_id"].eq(scenario).all()
    comparison = resum_comparatiu_quatre_configuracions(results)
    assert set(comparison["escenari_id"]) == expected
    payload = exportar_quatre_configuracions_zip(results)
    with ZipFile(BytesIO(payload)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    assert {item["escenari_id"] for item in manifest["escenaris"]} == expected
    pd.testing.assert_frame_equal(invoices, invoices_before)
    pd.testing.assert_frame_equal(movements, movements_before)
    pd.testing.assert_frame_equal(components, components_before)


def test_exp22_schema_and_summary_keep_unavailable_values_absent():
    diagnostic_only = pd.DataFrame([{
        "escenari_id": "acreditada_R0", "servei": "Electricitat",
        "data_origen": pd.Timestamp("2025-02-01"),
        "mes_objectiu": pd.Timestamp("2025-03-01"),
        "estat_calendari": "no_projectable",
    }])
    trace = assegurar_esquema_exp22_trace(diagnostic_only)
    assert str(trace["consum_previst"].dtype) == "Float64"
    assert str(trace["import_factura_estimat_eur"].dtype) == "Float64"
    assert pd.isna(trace.loc[0, "consum_previst"])
    assert pd.isna(trace.loc[0, "import_factura_estimat_eur"])
    summary = resumir_aptitud_exp22(trace)
    assert summary.loc[0, "periodes"] == 1
    assert summary.loc[0, "consums_disponibles"] == 0
    assert summary.loc[0, "imports_complets"] == 0

    complete_and_absent = assegurar_esquema_exp22_trace(pd.DataFrame([
        {"escenari_id": "emissio_aproximada_R0", "servei": "Gas",
         "mes_objectiu": pd.Timestamp("2025-03-01"), "consum_previst": 12.5,
         "import_factura_estimat_eur": 21.25, "estat_import": "explicativa_completa"},
        {"escenari_id": "emissio_aproximada_R0", "servei": "Gas",
         "mes_objectiu": pd.Timestamp("2025-04-01"), "estat_import": "no_disponible"},
    ]))
    summary = resumir_aptitud_exp22(complete_and_absent)
    assert summary.loc[0, "periodes"] == 2
    assert summary.loc[0, "consums_disponibles"] == 1
    assert summary.loc[0, "imports_complets"] == 1

    empty = assegurar_esquema_exp22_trace(pd.DataFrame())
    assert empty.empty
    assert str(empty["consum_previst"].dtype) == "Float64"
    assert str(empty["data_origen"].dtype).startswith("datetime64")
    empty_summary = resumir_aptitud_exp22(empty)
    assert empty_summary.empty
    assert str(empty_summary["periodes"].dtype) == "Int64"


def test_partial_four_scenario_export_keeps_exp22_when_approximate_scenarios_fail(monkeypatch):
    def run_one(_invoices, _movements, _components, *, politica_disponibilitat,
                retard_mesos_complets, **_kwargs):
        if politica_disponibilitat == "emissio_aproximada":
            raise TypeError("private value and local path")
        return {
            "metriques_candidates": pd.DataFrame([{
                "servei": "Electricitat", "model": "baseline", "horitzo_meses": 1,
            }]),
            "traçabilitat_candidat": pd.DataFrame([{
                "servei": "Electricitat", "mes_objectiu": pd.Timestamp("2025-03-01"),
                "estat_calendari": "no_projectable",
            }]),
        }

    monkeypatch.setattr(backtesting_components, "executar_backtesting_components_energia_gas", run_one)
    results = executar_quatre_configuracions_components(
        pd.DataFrame(), pd.DataFrame(), pd.DataFrame(),
        driver_provider_factory=lambda _delay: lambda *_args, **_kwargs: {},
        dates_origen=["2025-02-01"], data_avaluacio="2026-02-28",
    )
    assert results["acreditada_R0"]["traçabilitat_candidat"].loc[0, "import_factura_estimat_eur"] is pd.NA
    assert "error_execucio" in results["emissio_aproximada_R0"]
    assert "error_execucio" in results["emissio_aproximada_R1"]
    payload = exportar_quatre_configuracions_zip(results, include_partial=True)
    with ZipFile(BytesIO(payload)) as archive:
        names = archive.namelist()
        assert "acreditada_R0/EXP22_periode.csv" in names
        assert "acreditada_R1/EXP22_periode.csv" in names
        assert "emissio_aproximada_R0/EXP22_periode.csv" not in names
        manifest = json.loads(archive.read("manifest.json"))
        assert sum(item["estat"] == "error" for item in manifest["escenaris"]) == 2
        exp22 = archive.read("acreditada_R0/EXP22_periode.csv").decode("utf-8-sig")
        assert "consum_previst" in exp22.splitlines()[0]
        assert "import_factura_estimat_eur" in exp22.splitlines()[0]
        assert "private value and local path" not in archive.read("manifest.json").decode("utf-8")


def test_streamlit_renders_partial_four_scenario_exp22_and_download_without_rerun():
    from streamlit.testing.v1 import AppTest

    source = pd.DataFrame([{
        "factura_id": "synthetic-water", "companyia": "Agbar", "servei": "Aigua",
        "numero_factura": "AG-TEST-1", "tipus_factura": "ordinaria",
        "data_inici": "2025-01-01", "data_fi": "2025-01-31",
        "data_emissio": "2025-02-02", "consum": 8.0, "unitat_consum": "m3",
        "import_total": 45.0,
    }])
    digest = hashlib.sha256()
    digest.update("\x1f".join(map(str, source.columns)).encode("utf-8"))
    digest.update(pd.util.hash_pandas_object(source, index=True).values.tobytes())
    origins = generar_origens_desenvolupament("2023-07-01", "2026-02-01")
    cache_key = (
        digest.hexdigest(), "absent", "absent",
        tuple(pd.to_datetime(origins).astype(str)),
        "2026-12-08", 3, "2026-02-01", True,
        "rapid", 120, 1, False, "",
    )
    result_by_scenario = {}
    for scenario in ("acreditada_R0", "acreditada_R1"):
        trace = assegurar_esquema_exp22_trace(pd.DataFrame([{
            "servei": "Electricitat", "data_origen": pd.Timestamp("2025-02-01"),
            "mes_objectiu": pd.Timestamp("2025-03-01"),
            "estat_calendari": "no_projectable",
        }]))
        trace["escenari_id"] = scenario
        result_by_scenario[scenario] = {
            "escenari_id": scenario,
            "politica_disponibilitat": "acreditada",
            "retard_completesa_moviments": int(scenario[-1]),
            "traçabilitat_candidat": trace,
            "metriques_candidates": pd.DataFrame(),
            "incloure_candidat_ordinari": True,
            "traçabilitat_cost_ordinari": pd.DataFrame([{
                "servei": "Electricitat", "regim_cost_ordinari": "PVPC",
                "data_origen": pd.Timestamp("2025-02-01"), "mes_objectiu": pd.Timestamp("2025-03-01"),
                "periode_projectat": True, "estat_cost_ordinari": "no_disponible",
                "import_ordinari_estimat_eur": None, "motiu_cost_ordinari": "estructurals_no_resolts",
            }]),
        }
    for delay in (0, 1):
        scenario = f"emissio_aproximada_R{delay}"
        result_by_scenario[scenario] = {
            "escenari_id": scenario,
            "politica_disponibilitat": "emissio_aproximada",
            "retard_completesa_moviments": delay,
            "error_execucio": {
                "escenari_id": scenario, "fase": "calendari", "tipus_error": "TypeError",
                "modul_projecte": "integracio_models_explicatius.py",
                "funcio_projecte": "enriquir_calendari_amb_imports_univocs",
                "linia_projecte": 732, "modul_intern_dependencia": "blocks.py",
                "servei": "Electricitat", "origen_predictiu": "2025-02-01T00:00:00",
                "codi_causa": "tipus_incompatible_en_calcul_o_contracte",
            },
        }

    app = AppTest.from_file("diagnostic_models_explicatius.py", default_timeout=30)
    result_by_scenario["acreditada_R0"]["execution_metadata"] = {
        "experiment_id": "synthetic-run",
        "current_session": {"wall_seconds": 5.2},
    }
    app.session_state["invoice_test_df"] = source
    app.session_state["t15_include_ordinary"] = True
    app.session_state["_t06_t07_backtest_quatre_cache"] = {
        "key": cache_key, "result": result_by_scenario,
    }
    app.run()
    assert len(app.exception) == 0
    assert any("EXP-23-4X-ERRORS" in item.value for item in app.markdown)
    assert any("EXP-22-ORD" in item.value for item in app.markdown)
    download_buttons = app.get("download_button")
    download = next(item for item in download_buttons if "Descarrega resultats parcials identificats" in item.label)
    assert download.proto.ignore_rerun
    app.run()
    assert any("synthetic-run" in item.value and "5.2" in item.value for item in app.caption)
    assert any("Descarregar informe de validació" in item.label for item in download_buttons)
    app.checkbox(key="t15_include_ordinary").uncheck().run()
    assert len(app.exception) == 0
    assert "_t06_t07_backtest_quatre_cache" not in app.session_state


def test_four_scenarios_survive_synthetic_json_csv_and_mas09_import_route():
    raw_invoices = _invoices()
    raw_invoices.loc[
        raw_invoices["factura_id"].eq("Electricitat-202412"), "data_disponibilitat"
    ] = None
    invoices = carregar_factures_json_estructurat(exportar_factures_json_estructurat(raw_invoices))
    movements = carregar_moviments_csv_estructurat(
        _movements().to_csv(sep=";", index=False).encode("utf-8")
    )
    zip_buffer = BytesIO()
    with ZipFile(zip_buffer, "w") as archive:
        archive.writestr("MAS-09_fixture.csv", _components().to_csv(index=False))
    components = carregar_components_mas09_zip(zip_buffer.getvalue())

    # Mateix recorregut de preparació de fonts que la pantalla, tot en memòria.
    normalized = normalitzar_factures(invoices)
    assert len(normalized) == len(invoices)
    prepared_movements = preparar_moviments_economics(movements)
    assert len(prepared_movements) == len(movements)

    def provider_factory(delay):
        return construir_driver_provider_diagnostic(
            movements, components, retard_mesos_complets=delay,
            factures_raw_df=invoices,
        )

    results = executar_quatre_configuracions_components(
        invoices, movements, components, driver_provider_factory=provider_factory,
        dates_origen=["2025-01-15"], data_avaluacio="2026-02-28",
        horitzo_maxim=1, fi_mostra_desenvolupament="2025-12-01",
    )
    assert set(results) == {
        "acreditada_R0", "acreditada_R1",
        "emissio_aproximada_R0", "emissio_aproximada_R1",
    }
    assert all("error_execucio" not in result for result in results.values())
    for delay in (0, 1):
        strict = results[f"acreditada_R{delay}"]["detall"].sort_values(
            ["servei", "mes_objectiu"]
        )["prediccio_baseline_eur"].reset_index(drop=True)
        approximate = results[f"emissio_aproximada_R{delay}"]["detall"].sort_values(
            ["servei", "mes_objectiu"]
        )["prediccio_baseline_eur"].reset_index(drop=True)
        pd.testing.assert_series_equal(strict, approximate)


def test_zero_only_structural_candidate_is_flagged_as_incomplete_for_selection():
    metrics = _metric_table(pd.DataFrame([{
        "servei": "Electricitat", "regim_tarifari_candidat": "PVPC",
        "politica_disponibilitat": "emissio_aproximada",
        "politica_completesa_moviments": 0, "horitzo_meses": 1,
        "cas_potencial": True, "estat_prediccio_candidat": "zero_estructural_calendari",
        "prediccio_candidat_eur": 0.0, "prediccio_baseline_eur": 18.0,
        "import_factura_estimat_eur": 0.0, "actual_eur": 18.0,
        "mostra_reservada_exclosa": False,
    }]))
    pure = metrics.loc[metrics["model"].eq("explicatiu_pur")].iloc[0]
    assert pure["nomes_zeros_estructurals"]
    assert pure["prediccions_completes_sense_fallback"] == 0
    assert pure["casos_potencials"] == 1


def test_arrow_presentation_copy_homogenizes_only_mixed_temporal_columns():
    original = pd.DataFrame({
        "data_origen": [pd.Timestamp("2024-01-01"), "2024-02-01", None],
        "estimacio_eur": [1.234567890123, None, 4.0],
    })
    shown = arrow_compatible_presentation_copy(original)
    assert pd.api.types.is_datetime64_any_dtype(shown["data_origen"])
    assert pd.api.types.is_float_dtype(shown["estimacio_eur"])
    assert shown.loc[0, "estimacio_eur"] == original.loc[0, "estimacio_eur"]
    assert isinstance(original.loc[1, "data_origen"], str)
    pa.Table.from_pandas(shown, preserve_index=False)
    empty = arrow_compatible_presentation_copy(pd.DataFrame(columns=["data_origen", "x"]))
    pa.Table.from_pandas(empty, preserve_index=False)


def test_four_scenario_orchestration_keeps_successes_and_exports_safe_failure(monkeypatch):
    calls = []

    def run_one(_invoices, _movements, _components, *, politica_disponibilitat,
                retard_mesos_complets, **_kwargs):
        scenario = f"{politica_disponibilitat}_R{retard_mesos_complets}"
        calls.append(scenario)
        if scenario == "acreditada_R0":
            incompatible = pd.DataFrame({"n": pd.Series([1], dtype="int64")})
            incompatible.loc[0, "n"] = "private/path/data"
        return {"metriques_candidates": pd.DataFrame([{
            "servei": "Gas", "model": "explicatiu_pur", "horitzo_meses": 1,
            "data_origen": pd.Timestamp("2025-01-01"),
        }])}

    monkeypatch.setattr(backtesting_components, "executar_backtesting_components_energia_gas", run_one)
    results = executar_quatre_configuracions_components(
        pd.DataFrame(), pd.DataFrame(), pd.DataFrame(),
        driver_provider_factory=lambda _delay: lambda *_args, **_kwargs: {},
        dates_origen=["2025-01-01"], data_avaluacio="2026-02-28",
    )
    assert len(results) == 4
    error = results["acreditada_R0"]["error_execucio"]
    assert error["escenari_id"] == "acreditada_R0"
    assert error["fase"] == "backtesting"
    assert error["tipus_error"] == "TypeError"
    assert error["modul_projecte"] == "backtesting_components_explicatius.py"
    assert error["funcio_projecte"] == "executar_quatre_configuracions_components"
    assert error["linia_projecte"] is not None
    assert error["modul_intern_dependencia"] == "blocks.py"
    assert error["servei"] is None
    assert error["origen_predictiu"] is None
    assert error["frames_projecte"][-1]["funcio"] == "executar_quatre_configuracions_components"
    assert len(resum_comparatiu_quatre_configuracions(results)) == 3
    with ZipFile(BytesIO(exportar_quatre_configuracions_zip(results, include_partial=True))) as archive:
        manifest_bytes = archive.read("manifest.json")
        manifest = json.loads(manifest_bytes)
        assert "acreditada_R0/EXP23_individuals.csv" not in archive.namelist()
    assert b"private/path/data" not in manifest_bytes
    assert any(item["estat"] == "error" for item in manifest["escenaris"])
    assert manifest["estat_execucio"] == "partial"
    assert calls == ["acreditada_R0", "acreditada_R1", "emissio_aproximada_R0", "emissio_aproximada_R1"]
