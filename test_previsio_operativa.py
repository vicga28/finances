import json
from zipfile import ZipFile

import pandas as pd
import pytest

import diagnostic_previsio_operativa as diagnostic
from backtesting_explicatiu import executar_backtesting_rolling_origin_explicatiu
from backtesting_fisic import construir_avaluador_fisic
from diagnostic_components_batch import processar_lot_documents
from test_backtesting_explicatiu import _movements
from test_diagnostic_components_batch import NATURGY_TUR_DETAIL_SYNTHETIC, _pdf_multiline


ORIGIN = pd.Timestamp("2025-01-01")


def _invoice(start, end, rate, *, service="Electricitat", inclusive=False, regime=None):
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    days = (end - start).days
    usage = days * rate
    return {
        "servei": service, "companyia": "Naturgy" if service == "Gas" else "Endesa",
        "hash_pdf": f"sintetic-{service}-{start:%Y%m%d}", "numero_factura": f"F-{service}-{start:%Y%m%d}",
        "data_inici": start, "data_fi": end - pd.Timedelta(days=int(inclusive)), "dies_facturats": days,
        "data_emissio": end, "data_disponibilitat": end,
        "tipus_factura": "ordinaria", "tipus_lectura": "real",
        "unitat_consum": "kWh", "consum": usage, "regim_tarifari": regime,
        "lectures": [{"consum_m3": usage / 10, "consum_kwh": usage}] if service == "Gas" else [],
    }


def _shifted_electricity():
    return [
        _invoice(month, month + pd.offsets.MonthBegin(), 2, regime="Tempo Happy")
        for month in pd.date_range("2024-07-01", "2024-11-01", freq="MS")
    ] + [
        _invoice("2024-12-01", "2025-01-03", 2, regime="PVPC"),
        _invoice("2025-01-03", "2025-02-03", 10, regime="PVPC"),
        _invoice("2025-02-03", "2025-03-01", 10, regime="PVPC"),
    ]


def _gas():
    return [
        _invoice(month, month + pd.offsets.MonthBegin(2), 3, service="Gas", inclusive=True)
        for month in pd.date_range("2024-07-01", "2025-01-01", freq="2MS")
    ]


def _physical(result, key, *, service="Electricitat", unit="kwh", model="nivell_recent"):
    return [row for row in result[key] if row["servei"] == service and row["unitat"] == unit and row["model"] == model]


def test_shifted_calendar_scores_the_same_support_and_keeps_gas_units_separate():
    evaluate, invoices = construir_avaluador_fisic(pd.DataFrame(_shifted_electricity() + _gas()))
    result = evaluate(ORIGIN, "acreditada", 2)
    january = _physical(result, "periode")[0]
    assert (january["data_inici"], january["data_fi_exclusiva"]) == (ORIGIN, pd.Timestamp("2025-02-01"))
    assert january["metode_real"] == "repartiment_diari_uniforme"
    assert january["consum_previst"] == 62
    assert january["consum_real"] == 2 * 2 + 29 * 10
    assert january["error"] == -232
    assert (january["regim_asof"], january["regim_real"]) == ("Tempo Happy", "PVPC")
    match = next(row for row in result["calendari"] if row["servei"] == "Electricitat" and row.get("inici_projectat") == ORIGIN)
    assert (match["error_inici_dies"], match["error_fi_dies"]) == (-2, -2)
    actual_bill = next(row for row in invoices if row["data_inici"] == pd.Timestamp("2025-01-03"))
    assert actual_bill["consum_facturat"] == 310
    month = _physical(result, "mensual")[0]
    assert month["consum_real"] == january["consum_real"]
    assert month["error_referencia_aparellada"] == january["error"]
    for unit, rate in [("kwh", 3), ("m3", 0.3)]:
        gas = _physical(result, "periode", service="Gas", unit=unit)[0]
        assert gas["metode_real"] == "suma_intervals_documentats"
        assert (gas["dies_coberts_real"], gas["dies_projectats"]) == (59, 59)
        assert gas["consum_real"] == pytest.approx(59 * rate)
        assert gas["consum_previst"] == pytest.approx(gas["consum_real"])


def test_partial_support_and_invalid_bills_never_produce_a_period_error():
    rows = _shifted_electricity()
    rows[5]["tipus_factura"] = "regularitzacio"
    rows.append({**rows[6], "duplicat_exclos": True, "consum": 100000})
    rows.append(_invoice("2025-02-12", "2025-02-22", 100))
    evaluate, invoices = construir_avaluador_fisic(pd.DataFrame(rows))
    january = _physical(evaluate(ORIGIN, "acreditada", 2), "periode")[0]
    assert january["dies_coberts_real"] == 29
    assert january["consum_real"] is None
    assert january["error"] is None
    assert {row["estat_fisic"] for row in invoices} >= {
        "apte", "document_no_ordinari_o_interval_invalid", "solapament",
    }


def test_origin_precedes_late_availability_future_issue_and_later_tariff():
    rows = _shifted_electricity()
    rows[4]["data_disponibilitat"] = pd.Timestamp("2025-01-12")
    rows[4]["consum"] = 3000
    rows.insert(0, {**rows[3], "consum": 100000, "data_emissio": pd.Timestamp("2025-01-18")})
    rows[1]["regim_tarifari"] = None
    mas09 = pd.DataFrame([{
        "hash_pdf": rows[1]["hash_pdf"], "servei": "Electricitat",
        "plantilla_id": "plantilla-energia-xxi-pvpc", "data_emissio": "2025-01-16",
        "data_disponibilitat": "2024-08-01",
    }])
    evaluate, _ = construir_avaluador_fisic(pd.DataFrame(rows), mas09)
    accredited = evaluate(ORIGIN, "acreditada", 1)
    proxy = evaluate(ORIGIN, "emissio_aproximada", 1)
    left = _physical(accredited, "mensual")[0]
    right = _physical(proxy, "mensual")[0]
    assert left["ultima_data_disponible"] == pd.Timestamp("2024-11-01")
    assert right["ultima_data_disponible"] == pd.Timestamp("2024-12-01")
    assert left["observacions_entrenament"] == 4 and right["observacions_entrenament"] == 5
    assert left["consum_previst"] == right["consum_previst"] == 62
    assert accredited["cobertura"][0]["documents_pvpc"] == 0
    assert left["consum_real"] == right["consum_real"]


def test_unknown_availability_leaves_forecasts_empty_but_keeps_common_targets():
    rows = pd.DataFrame(_shifted_electricity()).drop(columns="data_disponibilitat")
    evaluate, _ = construir_avaluador_fisic(rows)
    accredited, proxy = (evaluate(ORIGIN, policy, 1) for policy in ("acreditada", "emissio_aproximada"))
    assert _physical(accredited, "mensual")[0]["consum_previst"] is None
    assert accredited["cobertura"][0]["documents_fisics_aptes_servei"] == 0
    assert len(accredited["periode"]) == 0 < len(proxy["periode"])
    assert _physical(accredited, "mensual")[0]["consum_real"] == _physical(proxy, "mensual")[0]["consum_real"]


def test_baseline_matches_shared_rolling_forecast_and_compares_r0_r1():
    movements = _movements()
    tables, manifest = diagnostic.executar_avaluacio_operativa(
        moviments=movements, origins=[ORIGIN, pd.Timestamp("2026-02-01")], horizon=12,
    )
    assert manifest["estat"] == "complete"
    assert list(manifest["origenes_completats"]) == ["baseline_R0", "baseline_R1"]
    detail = tables["EXP-28_detall_baseline"]
    assert detail["mes_objectiu"].max() <= pd.Timestamp("2026-02-28")
    reference = executar_backtesting_rolling_origin_explicatiu(
        pd.DataFrame(), movements, dates_origen=[ORIGIN], data_avaluacio="2026-04-01",
        predictor_candidat=None, retard_mesos_complets=1, horitzo_maxim=12,
    )["detall"]
    fields = ["servei", "mes_objectiu", "prediccio_baseline_eur", "actual_eur"]
    pd.testing.assert_frame_equal(
        detail.loc[detail["politica_completesa_moviments"].eq(1), fields].reset_index(drop=True),
        reference[fields],
    )
    assert set(detail["horitzo_meses"]) == set(range(1, 13))
    assert set(tables["EXP-29_acumulats"]["horitzo_acumulat_meses"]) == {3, 6, 12}
    assert tables["EXP-28_aparellades_R0_R1"]["casos_aparellats_R0_R1"].gt(0).any()


def test_joint_zip_and_t15_checkpoint_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostic, "ROOT", tmp_path / "fake-repo")
    monkeypatch.setattr(diagnostic, "CODI", ())
    from backtesting_execution import CheckpointStore

    monkeypatch.setattr(diagnostic, "CheckpointStore", lambda *args: CheckpointStore(
        *args, repository_root=diagnostic.ROOT,
    ))
    args = {
        "factures": pd.DataFrame(_shifted_electricity()), "moviments": _movements(),
        "origins": [ORIGIN], "horizon": 2, "checkpoint_root": tmp_path / "checkpoints",
    }

    def cancel(event):
        if event["event"] == "origin_completed":
            raise KeyboardInterrupt

    partial_tables, partial = diagnostic.executar_avaluacio_operativa(**args, progress_callback=cancel)
    assert partial["estat"] == "partial"
    assert partial["motiu_aturada"] == "cancelled"
    diagnostic._write_zip(tmp_path / "partial.zip", partial_tables, partial)
    with ZipFile(tmp_path / "partial.zip") as output:
        first = json.loads(output.read("manifest.json"))["execution"]
    assert first["status"] == "partial"
    assert first["mode"] == "complete"
    assert first["models"][-1] == "baseline"
    tables, manifest = diagnostic.executar_avaluacio_operativa(**args, resume_id=partial["experiment_id"])
    assert manifest["estat"] == "complete"
    assert all(len(completed) == 1 for completed in manifest["origenes_completats"].values())
    path = tmp_path / "joint.zip"
    diagnostic._write_zip(path, tables, manifest)
    with ZipFile(path) as output:
        archive_manifest = output.read("manifest.json")
        final = json.loads(archive_manifest)["execution"]
        assert final["status"] == "complete"
        assert final["experiment_id"] == first["experiment_id"]
        assert final["checkpoint"]["resumed"]
        assert final["prior_sessions"]["sessions"] == [first["current_session"]]
        assert final["origins_completed_all_scenarios"] == 1
        assert final["scenario_configuration"]["baseline_R1"]["delay_months"] == 1
        assert tmp_path.name.encode() not in archive_manifest
        assert {"EXP-24_mensual.csv", "EXP-28_detall_baseline.csv"}.issubset(output.namelist())
        assert all(b"sintetic-Electricitat" not in output.read(name) for name in output.namelist())


def test_gas_line_audit_matches_documentary_veto_without_exposing_text(tmp_path):
    original = NATURGY_TUR_DETAIL_SYNTHETIC.replace(
        "Total gas", "Rótulo de ejemplo\nCargo sin clasificar 0,00€\nTotal gas",
    )
    pdf_bytes = _pdf_multiline(original)
    report = processar_lot_documents(
        [{"pdf_bytes": pdf_bytes, "companyia": "Naturgy"}], auditar_linies_gas=True,
    )
    doc = report["documents"].iloc[0]
    lines = report["auditoria_linies_gas"]
    assert doc["motius_abast_detall_economic"] == "linies_economiques_no_assignades"
    assert len(lines) == doc["linies_economiques_no_assignades"] == 2
    assert lines["marca_moneda"].tolist() == [False, True]
    assert lines["patro_carrec_sense_etiqueta"].tolist() == [False, True]
    assert lines["dins_detall"].all()
    assert "Rótulo" not in lines.to_csv() and "Cargo sin clasificar" not in lines.to_csv()
    assert pd.isna(doc["import_ordinari_documentat_eur"])
    pdf = tmp_path / "synthetic-private-name.pdf"
    pdf.write_bytes(pdf_bytes)
    archive_path = tmp_path / "gas.zip"
    diagnostic._write_zip(archive_path, diagnostic._diagnose_gas([pdf], None), {"diagnostic": "gas"})
    with ZipFile(archive_path) as output:
        assert {"EXP-30_linies_gas.csv", "EXP-30_estat_seleccio.csv"} <= set(output.namelist())
        for name in output.namelist():
            contents = output.read(name).decode("utf-8-sig")
            for private in (pdf.name, doc["hash_pdf"], "Cargo sin clasificar", "document_id"):
                assert private not in contents
