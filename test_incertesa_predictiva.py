import json
from decimal import Decimal
from zipfile import ZipFile

import pandas as pd
import pytest

import conciliacio_economica
import diagnostic_previsio_operativa as diagnostic
from backtesting_execution import CheckpointStore
from incertesa_predictiva import avaluar_intervals, preparar_mostra, resumir_intervals, resumir_residus_predictius
from test_backtesting_explicatiu import _movements


def _case(origin, lead, residual=0, *, service="A", delay=0, predicted=20, regime="no_acreditat"):
    origin = pd.Timestamp(origin)
    target = origin + pd.DateOffset(months=lead)
    return {
        "serie": service, "retard": delay, "tipus_finestra": "mensual", "horitzo": lead,
        "origen": origin, "inici": target, "fi": target,
        "disponible_des_de": target + pd.offsets.MonthBegin(delay + 1),
        "real_eur": predicted + residual, "prediccio_eur": predicted,
        "regim_asof": regime, "canvi_estructural_asof": "no_acreditat",
    }


def _sample(rows, **kwargs):
    return preparar_mostra(pd.DataFrame(rows), tall="2026-02-28", **kwargs)


def test_asymmetric_empirical_order_statistics_and_tail_coverage():
    origins = pd.date_range("2023-07-01", periods=21, freq="MS")
    values = [-4, -2, -1, 0, *range(1, 17), 70]
    historical = _sample([_case(origin, 1, error) for origin, error in zip(origins, values)], acumulats=())
    request = pd.DataFrame([_case("2025-06-01", 1, error) for error in (-5, 0, 40)])
    evaluated = avaluar_intervals(historical, sol_licituds=request)
    central = evaluated.loc[evaluated["nivell_solicitat_pct"].eq(80)]
    assert set(central["estat_interval"]) == {"empiric_calibrat"}
    assert central["limit_residu_inferior_eur"].eq(-2).all()
    assert central["limit_residu_superior_eur"].eq(16).all()
    assert central["inferior_eur"].eq(18).all() and central["superior_eur"].eq(36).all()
    assert central["amplada_eur"].eq(18).all()
    assert central["per_sota"].tolist() == [True, False, False]
    assert central["dins"].tolist() == [False, True, False]
    assert central["per_sobre"].tolist() == [False, False, True]
    summary = resumir_intervals(evaluated)
    assert summary.loc[summary["nivell_solicitat_pct"].eq(80), "cobertura_observada"].iat[0] == pytest.approx(1 / 3)
    assert evaluated.loc[evaluated["nivell_solicitat_pct"].eq(95), "inferior_eur"].isna().all()


def test_temporal_eligibility_late_real_and_lead_pooling_never_share_delay():
    months = pd.date_range("2024-01-01", periods=11, freq="MS")
    rows = [_case(origin, 1, index, delay=1) for index, origin in enumerate(months)]
    rows[0]["disponible_des_de"] = pd.Timestamp("2025-03-01")
    rows[1]["disponible_des_de"] = pd.NaT
    rows.extend(_case(origin, 2, 1000, delay=0) for origin in months)
    history = _sample(rows, acumulats=())
    request = pd.DataFrame([_case("2025-01-01", 2, 50, delay=1), _case("2025-02-01", 2, 50, delay=1)])
    central = avaluar_intervals(history, sol_licituds=request).query("nivell_solicitat_pct == 80")
    assert central["cohort_calibratge"].tolist() == ["franja_h1_h3", "franja_h1_h3"]
    assert central["unitats_sense_solapament"].tolist() == [8, 9]
    assert central["estat_interval"].tolist() == ["orientatiu", "orientatiu"]
    assert central["limit_residu_superior_eur"].tolist() == [9, 10]
    assert central["ultim_real_disponible_des_de"].tolist() == list(request["origen"])
    assert "2024-01/2024-02" not in central["claus_calibratge"].iat[0]
    assert "2024-11/2024-12" not in central["claus_calibratge"].iat[0]


def test_short_samples_and_structural_zeros_have_no_empirical_coverage_claim():
    rows = [_case(origin, 1, predicted=0) for origin in pd.date_range("2023-07-01", periods=23, freq="MS")]
    history = _sample(rows, acumulats=())
    early = avaluar_intervals(history.iloc[:7], sol_licituds=pd.DataFrame([_case("2025-10-01", 1)]))
    assert set(early["estat_interval"]) == {"informacio_insuficient"}
    request = pd.DataFrame([{**_case("2025-10-01", 1), "prediccio_eur": None}])
    absent = avaluar_intervals(history, sol_licituds=request)
    assert set(absent["estat_interval"]) == {"prediccio_absent"}
    assert absent["inferior_eur"].isna().all()
    zero = avaluar_intervals(history, sol_licituds=pd.DataFrame([_case("2025-10-01", 1, predicted=0)]))
    assert zero.iloc[0]["estat_interval"] == "orientatiu"
    assert zero.iloc[0]["inferior_eur"] == zero.iloc[0]["superior_eur"] == 0


def test_95_percent_needs_tail_support_and_bounds_respect_expense_floor():
    origins = pd.date_range("2018-01-01", periods=80, freq="MS")
    history = _sample([_case(origin, 1, index - 79, predicted=100) for index, origin in enumerate(origins)], acumulats=())
    request = pd.DataFrame([_case("2025-01-01", 1, predicted=20)])
    large = avaluar_intervals(history, sol_licituds=request, terra_import=0).query("nivell_solicitat_pct == 95").iloc[0]
    assert large["estat_interval"] == "empiric_calibrat"
    assert (large["limit_residu_inferior_eur"], large["limit_residu_superior_eur"]) == (-78, -1)
    assert (large["inferior_eur"], large["superior_eur"]) == (0, 19)
    short = avaluar_intervals(history.iloc[1:], sol_licituds=request).query("nivell_solicitat_pct == 95").iloc[0]
    assert short["estat_interval"] == "orientatiu" and short["metode"] == "minim_maxim_observats"


def test_zero_vs_absence_occurrence_and_descriptive_counts():
    rows = [_case("2024-01-01", 1, 22, predicted=0), _case("2024-02-01", 1, -20),
            {**_case("2024-03-01", 1, 10), "prediccio_eur": None}]
    history = _sample(rows, acumulats=())
    summary = resumir_residus_predictius(history).query("desglossament == 'global'").iloc[0]
    assert (summary["casos"], summary["residus"], summary["zeros_estructurals"]) == (3, 2, 1)
    assert summary["falsos_positius_ocurrencia"] == summary["falsos_negatius_ocurrencia"] == 1
    assert (summary["biaix_residu_eur"], summary["mae_eur"]) == (1, 21)
    assert (summary["origenes_diferents"], summary["mesos_objectiu_diferents"]) == (2, 2)


def test_complete_joint_windows_keep_correlated_errors_and_measure_overlap():
    rows = []
    for index, origin in enumerate(pd.date_range("2024-01-01", periods=5, freq="MS")):
        for lead in (1, 2, 3):
            for service in ("A", "B", "C", "D"):
                if index == 4 and lead == 2 and service == "D":
                    continue
                rows.append(_case(origin, lead, 3 if index % 2 else -3, service=service))
    history = _sample(rows, serveis_conjunt=("A", "B", "C", "D"), acumulats=(3,))
    joint = history.query("serie == 'Conjunt' and tipus_finestra == 'acumulada'")
    assert joint["residu_eur"].iloc[:4].tolist() == [-36, 36, -36, 36]
    assert pd.isna(joint.iloc[-1]["residu_eur"]) and pd.isna(joint.iloc[-1]["disponible_des_de"])
    monthly = history.query("serie == 'Conjunt' and tipus_finestra == 'mensual'")
    assert monthly.query("origen == '2024-05-01' and horitzo == 2")["real_eur"].isna().all()
    description = resumir_residus_predictius(joint).query("desglossament == 'global'").iloc[0]
    assert description["parelles_finestres_solapades"] == 5
    assert description["max_finestres_al_mateix_mes"] == 3
    request = joint.iloc[-1:].assign(origen=pd.Timestamp("2024-06-01"))
    fit = avaluar_intervals(joint, sol_licituds=request).iloc[0]
    assert fit["residus_elegibles"] == 2  # Les dues finestres amb fi a juny o juliol encara són obertes.
    assert fit["unitats_sense_solapament"] == 1


def test_development_cutoff_and_invalid_temporal_inputs():
    rows = [_case("2026-01-01", 1), _case("2026-02-01", 3, 1000)]
    history = _sample(rows, acumulats=(3,))
    assert history["fi"].tolist() == [pd.Timestamp("2026-02-01")]
    invalid = [{**rows[0], "disponible_des_de": pd.Timestamp("2026-02-28")}]
    with pytest.raises(ValueError, match="final del mes"):
        _sample(invalid)
    with pytest.raises(ValueError, match="duplicada"):
        _sample([rows[0], rows[0]])


def test_corrections_reference_export_checkpoint_and_contract_context(tmp_path, monkeypatch):
    synthetic = _movements()
    synthetic.loc[synthetic["Concepte"].eq("Electricitat") & synthetic["Any"].eq(2024) & synthetic["Mes"].eq(10), "Import"] = 50
    synthetic.loc[synthetic["Concepte"].eq("Electricitat") & synthetic["Any"].eq(2024) & synthetic["Mes"].eq(11), "Import"] = 70
    extra = {"Any": 2025, "Mes": 2, "Dia": 6, "Tipus": "Fixe", "Categoria": "Serveis",
             "Concepte": "Electricitat", "Import": 180, "Obs": "private-synthetic-token"}
    synthetic = pd.concat([synthetic, pd.DataFrame([extra, {**extra, "Any": 2026, "Mes": 5}])], ignore_index=True)
    spec = {"id": "fixture", "data": (2025, 2, 6), "tipus": "Fixe", "categoria": "Serveis", "concepte": "Electricitat",
            "import": Decimal("180"), "data_corr": (2024, 12, 6), "motiu": "synthetic"}
    absent = {**spec, "data": (2025, 2, 7)}
    monkeypatch.setattr(conciliacio_economica, "_CORRECCIONS_MANUALS", [absent, absent, spec])
    origins = pd.to_datetime(["2025-01-01", "2025-02-01", "2026-02-01"])
    config = dict(moviments=synthetic, origins=origins, horizon=3)
    reference, metadata = diagnostic.executar_avaluacio_operativa(**config)
    archived = tmp_path / "reference.zip"
    diagnostic._write_zip(archived, reference, metadata)
    monkeypatch.setattr(diagnostic, "CheckpointStore", lambda *args: CheckpointStore(
        *args, repository_root=tmp_path / "fake-repo",
    ))
    monkeypatch.setattr(diagnostic, "construir_avaluador_fisic", lambda *_: pytest.fail("T09 triggered physical models"))
    invoices = pd.DataFrame([
        dict(servei="Electricitat", regim_tarifari=regime, vigencia_contracte_des_de=start,
             data_disponibilitat=seen, data_emissio=seen)
        for regime, start, seen in [("Tempo Happy", "2023-01-01", "2023-01-01"), ("PVPC", "2024-12-01", "2025-01-15")]
    ])
    t09_config = dict(**config, incertesa=True, factures=invoices, checkpoint_root=tmp_path / "checkpoints")

    def cancel(event):
        if event["event"] == "origin_completed":
            raise KeyboardInterrupt

    _, partial = diagnostic.executar_avaluacio_operativa(**t09_config, progress_callback=cancel)
    tables, final = diagnostic.executar_avaluacio_operativa(**t09_config, resume_id=partial["experiment_id"])
    assert partial["estat"] == "partial" and final["estat"] == "complete"
    assert final["execution"]["checkpoint"]["resumed"]
    for name in reference:
        pd.testing.assert_frame_equal(tables[name], reference[name])
    comparison = tables["EXP-35_comparacio"]
    electric = comparison.loc[comparison["servei"].eq("Electricitat")]
    january, february = pd.Timestamp("2025-01-01"), pd.Timestamp("2025-02-01")
    affected = electric.loc[
        electric["politica_completesa_moviments"].eq(0)
        & electric["data_origen"].eq(january) & electric["horitzo_meses"].eq(1)
    ].iloc[0]
    assert (affected["prediccio_baseline_eur"], affected["prediccio_original_eur"]) == (70, 60)
    assert (affected["actual_eur"], affected["real_original_eur"]) == (60, 240)
    assert affected["residu_consolidada"] == -10 and affected["residu_registre_original"] == 180
    assert affected["canvi_material_prediccio"] and affected["canvi_material_objectiu"]
    assert affected["regim_asof"] == "Tempo Happy"
    future = electric.loc[electric["data_origen"].eq(february)]
    assert not future.empty and future["canvi_estructural_asof"].str.contains("PVPC").all()
    corrections = tables["EXP-35_correccions"]
    assert corrections.loc[corrections["data_origen"].eq(january) & corrections["retard"].eq(0),
                           "registre_corregit_avanca_moviment"].iat[0]
    assert final["incertesa"]["correccions_serveis_diferents"] == 1
    assert tables["EXP-36_residuals"]["fi"].le(pd.Timestamp("2026-02-28")).all()
    ref = diagnostic._check_economic_reference(archived, tables["EXP-28_detall_baseline"])
    assert ref["experiment_id"] == metadata["experiment_id"] and ref["files_comprovades"] > 0
    modified = reference["EXP-28_detall_baseline"].copy()
    modified.iloc[0, modified.columns.get_loc("actual_eur")] = -999
    with pytest.raises(ValueError, match="difereix"):
        diagnostic._check_economic_reference(archived, modified)
    duplicated = tmp_path / "duplicate-reference.zip"
    baseline = reference["EXP-28_detall_baseline"]
    diagnostic._write_zip(duplicated, {"EXP-28_detall_baseline": pd.concat([baseline, baseline])}, metadata)
    with pytest.raises(ValueError, match="duplicades"):
        diagnostic._check_economic_reference(duplicated, baseline)

    movement_path = tmp_path / "synthetic.csv"
    synthetic.to_csv(movement_path, sep=";", index=False)
    output = tmp_path / "uncertainty.zip"
    assert diagnostic.main([
        "avaluar", "--incertesa", "--moviments", str(movement_path),
        "--referencia-economica", str(archived), "--origen-inici", "2025-01-01",
        "--origen-fi", "2025-02-01", "--horitzo", "3", "--sortida", str(output),
    ]) == 0
    with ZipFile(output) as archive:
        inventory = json.loads(archive.read("manifest.json"))
        assert inventory["tasca"] == "FIN-B06-T09" and inventory["incertesa"]["referencia_arxivada"] == ref
        assert {"EXP-35_correccions.csv", "EXP-36_residuals.csv", "EXP-37_descriptiu.csv", "EXP-38_intervals.csv"} <= set(archive.namelist())
        assert all(b"private-synthetic-token" not in archive.read(name) for name in archive.namelist())
