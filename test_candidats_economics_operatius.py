import json
from zipfile import ZipFile

import pandas as pd
import pytest

import diagnostic_previsio_operativa as diagnostic
from candidats_economics_operatius import ELECTRICITAT, GAS_SEMESTRES, GAS_TRIMESTRES
from test_backtesting_explicatiu import _movements
from test_previsio_operativa import _invoice


def _electricity():
    movements = _movements()
    invoices = []
    for month in pd.date_range("2023-07-01", "2024-09-01", freq="MS"):
        new = month >= pd.Timestamp("2024-07-01")
        bill = _invoice(month, month + pd.offsets.MonthBegin(), 2, regime="PVPC" if new else "Tempo Happy")
        bill["data_disponibilitat"] += pd.Timedelta(days=5)
        bill["vigencia_contracte_des_de"] = "2024-07-01" if new else "2023-07-01"
        invoices.append(bill)
        mask = movements["Concepte"].eq("Electricitat") & movements["Any"].eq(month.year) & movements["Mes"].eq(month.month)
        movements.loc[mask, "Import"] = (month.month - 4) * 10 if new else 90
        movements.loc[mask, "hash_pdf"] = bill["hash_pdf"]
    return pd.DataFrame(invoices), movements


def _forecast(tables, model, origin, target, delay):
    rows = tables["EXP-31_detall_candidats"].set_index(
        ["candidat", "data_origen", "mes_objectiu", "politica_completesa_moviments"],
    )
    assert rows.index.is_unique
    return rows.loc[model, pd.Timestamp(origin), pd.Timestamp(target), delay]


def test_electricity_uses_accredited_change_and_exact_links_without_changing_baselines():
    bills, movements = _electricity()
    args = dict(factures=bills, moviments=movements, origins=["2024-08-01", "2025-01-01"], horizon=3)
    reference, reference_manifest = diagnostic.executar_avaluacio_operativa(**args)
    tables, manifest = diagnostic.executar_avaluacio_operativa(**args, candidats_economics=True)
    assert manifest["origenes_completats"] == reference_manifest["origenes_completats"]
    assert manifest["execution"]["code_sha256"] != reference_manifest["execution"]["code_sha256"]
    for key in reference:
        pd.testing.assert_frame_equal(tables[key], reference[key])

    unknown = _forecast(tables, ELECTRICITAT, "2024-08-01", "2024-09-01", 0)
    assert unknown["regim_asof"] == "Tempo Happy"
    assert unknown["prediccio_pura_eur"] == 90
    assert unknown["ultim_mes_import_candidat"] == pd.Timestamp("2024-06-01")
    known = _forecast(tables, ELECTRICITAT, "2025-01-01", "2025-02-01", 1)
    assert known["regim_asof"] == "PVPC"
    assert known["prediccio_baseline_eur"] == 60
    assert known["prediccio_pura_eur"] == 40
    assert known["observacions_import_candidat"] == 3


def test_electricity_falls_back_without_vigency_linkage_or_target_coverage():
    bills, movements = _electricity()
    origin = "2025-01-01"
    original = bills.copy()
    bills.loc[bills["regim_tarifari"].eq("PVPC"), "vigencia_contracte_des_de"] = pd.NA
    tables, _ = diagnostic.executar_avaluacio_operativa(
        factures=bills, moviments=movements, origins=[origin], horizon=1, candidats_economics=True,
    )
    conflict = _forecast(tables, ELECTRICITAT, origin, "2025-02-01", 1)
    assert conflict["estat_candidat_pur"] == "regim_documental_en_conflicte"
    assert conflict["prediccio_amb_fallback_eur"] == conflict["prediccio_baseline_eur"]

    original.loc[original["regim_tarifari"].eq("PVPC"), "vigencia_contracte_fins_a"] = "2025-03-01"
    movements.loc[movements["hash_pdf"].eq("sintetic-Electricitat-20240801"), "hash_pdf"] = pd.NA
    tables, _ = diagnostic.executar_avaluacio_operativa(
        factures=original, moviments=movements, origins=[origin], horizon=2, candidats_economics=True,
    )
    unlinked = _forecast(tables, ELECTRICITAT, origin, "2025-02-01", 1)
    assert unlinked["estat_candidat_pur"] == "pagaments_vinculats_insuficients"
    assert unlinked["observacions_import_candidat"] == 2
    assert pd.isna(unlinked["prediccio_pura_eur"])
    outside = _forecast(tables, ELECTRICITAT, origin, "2025-03-01", 1)
    assert outside["estat_candidat_pur"] == "objectiu_fora_vigencia_coneguda"
    assert outside["estat_amb_fallback"] == "baseline"


def _gas_movements():
    movements = _movements()
    is_gas = movements["Concepte"].eq("Gas")
    movements.loc[is_gas, "Import"] = movements.loc[is_gas, "Mes"].map({
        2: 70, 4: 20, 6: 20, 8: 20, 10: 80, 12: 90,
    })
    return movements


def test_gas_groups_positive_payments_and_distinguishes_fallback_zero_and_absence():
    movements = _gas_movements()
    tables, _ = diagnostic.executar_avaluacio_operativa(
        moviments=movements, origins=["2023-12-01", "2024-01-01", "2024-03-01"],
        horizon=6, candidats_economics=True,
    )
    absent = _forecast(tables, GAS_SEMESTRES, "2023-12-01", "2024-01-01", 0)
    assert absent["estat_amb_fallback"] == "absent"
    actual = _forecast(tables, GAS_SEMESTRES, "2024-01-01", "2024-02-01", 0)
    assert actual["prediccio_pura_eur"] == 85
    assert actual["observacions_import_candidat"] == 2
    assert actual["actual_eur"] == 70
    assert actual["fase_bimestral"] == "parell"
    fallback = _forecast(tables, GAS_TRIMESTRES, "2024-01-01", "2024-02-01", 0)
    assert fallback["estat_candidat_pur"] == "mostra_estacional_insuficient"
    assert fallback["prediccio_amb_fallback_eur"] == 80
    assert pd.isna(fallback["prediccio_pura_eur"])
    zero = _forecast(tables, GAS_TRIMESTRES, "2024-01-01", "2024-03-01", 0)
    assert zero["prediccio_pura_eur"] == zero["actual_eur"] == 0
    assert zero["estat_candidat_pur"] == "zero_estructural"
    assert zero["observacions_import_candidat"] == 0


def test_gas_excludes_future_and_out_of_phase_movements_and_keeps_completeness_policies():
    origin = "2024-03-01"
    movements = _gas_movements()
    # Una incidència de calendarització pot conviure amb la fase parella inferida.
    extra = pd.DataFrame([{"Any": 2024, "Mes": 1, "Dia": 5, "Tipus": "Fixe", "Categoria": "Serveis",
                           "Concepte": "Gas", "Import": 9999}])
    movements = pd.concat([movements, extra], ignore_index=True)
    args = dict(origins=[origin], horizon=12, candidats_economics=True)
    tables, _ = diagnostic.executar_avaluacio_operativa(moviments=movements, **args)
    r0 = _forecast(tables, GAS_SEMESTRES, origin, "2024-10-01", 0)
    r1 = _forecast(tables, GAS_SEMESTRES, origin, "2024-10-01", 1)
    assert r0["prediccio_pura_eur"] == 80 and r0["observacions_import_candidat"] == 3
    assert r1["prediccio_pura_eur"] == 85 and r1["observacions_import_candidat"] == 2
    later = movements["Concepte"].eq("Gas") & movements["Any"].ge(2025)
    movements.loc[later, "Import"] = 99999
    altered, _ = diagnostic.executar_avaluacio_operativa(moviments=movements, **args)
    fields = ["prediccio_pura_eur", "prediccio_amb_fallback_eur", "ultim_mes_import_candidat"]
    pd.testing.assert_frame_equal(tables["EXP-31_detall_candidats"][fields], altered["EXP-31_detall_candidats"][fields])


def test_pure_candidate_ignores_retrospective_reassignment_from_after_the_origin(monkeypatch):
    import historic_pagaments

    def retrospective_correction(movements):
        corrected = movements.copy()
        late = corrected["Concepte"].eq("Gas") & corrected["Any"].eq(2024) & corrected["Mes"].eq(4)
        corrected.loc[late, "_fase24_data_registre_original"] = pd.Timestamp("2024-04-05")
        corrected.loc[late, ["Any", "Mes", "Import"]] = [2023, 10, 9999]
        return corrected, pd.DataFrame()

    monkeypatch.setattr(historic_pagaments, "aplicar_correccions_manuals_moviments", retrospective_correction)
    tables, _ = diagnostic.executar_avaluacio_operativa(
        moviments=_gas_movements(), origins=["2024-01-01"], horizon=3, candidats_economics=True,
    )
    row = _forecast(tables, GAS_SEMESTRES, "2024-01-01", "2024-02-01", 0)
    assert row["prediccio_baseline_eur"] == 90
    assert row["prediccio_pura_eur"] == 85


def test_startup_and_paired_metrics_only_use_full_common_windows():
    movements = _gas_movements()
    args = dict(origins=["2023-12-01", "2024-01-01", "2024-12-01", "2026-01-01"], horizon=12,
                candidats_economics=True)
    tables, _ = diagnostic.executar_avaluacio_operativa(moviments=movements, **args)
    startup = tables["EXP-34_arrencada_2023"]
    assert len(startup) == 8
    assert startup["objectius_amb_sortida"].gt(0).all()
    assert startup["prediccions_baseline"].eq(0).all()
    assert startup["estat_model_ocurrencia"].eq("observacions_insuficients").all()
    metrics = tables["EXP-31_metriques"].query(
        "candidat_comparat == @GAS_TRIMESTRES and desglossament == 'global' and variant == 'pur'"
        " and politica_completesa_moviments == 0 and horitzo_meses == 1"
    ).set_index("model")
    assert metrics.loc["baseline", "casos_disponibles"] == 3
    assert metrics.loc["candidat", "casos_disponibles"] == 2
    assert metrics["casos_aparellats"].eq(2).all()
    assert tables["EXP-31_detall_candidats"]["mes_objectiu"].max() == pd.Timestamp("2026-02-01")

    joint = tables["EXP-33_conjunt"].query(
        "candidat_comparat == @GAS_SEMESTRES and variant == 'amb_fallback' and model == 'candidat'"
        " and politica_completesa_moviments == 0 and horitzo_acumulat_meses == 12"
    ).set_index("data_origen")
    assert joint.loc[pd.Timestamp("2024-12-01"), "casos_aparellats"] == 12
    assert joint.loc[pd.Timestamp("2026-01-01"), "casos_aparellats"] == 0
    assert pd.isna(joint.loc[pd.Timestamp("2026-01-01"), "error_acumulat_eur"])
    without_wifi, _ = diagnostic.executar_avaluacio_operativa(
        moviments=movements.loc[movements["Concepte"].ne("WiFi")], **args,
    )
    assert without_wifi["EXP-33_conjunt"]["casos_aparellats"].eq(0).all()
    assert without_wifi["EXP-32_acumulats"]["casos_aparellats"].gt(0).any()


def test_candidate_checkpoint_resume_and_cli_zip(tmp_path):
    arguments = dict(moviments=_gas_movements(), origins=["2024-01-01"], horizon=3,
                     candidats_economics=True, checkpoint_root=tmp_path / "checkpoints")

    def cancel(event):
        if event["event"] == "origin_completed":
            raise KeyboardInterrupt

    partial, manifest = diagnostic.executar_avaluacio_operativa(**arguments, progress_callback=cancel)
    assert manifest["estat"] == "partial"
    assert set(partial["EXP-31_detall_candidats"]["politica_completesa_moviments"]) == {0}
    experiment_id = manifest["experiment_id"]
    with pytest.raises(ValueError):
        diagnostic.executar_avaluacio_operativa(**{**arguments, "candidats_economics": False}, resume_id=experiment_id)
    full, manifest = diagnostic.executar_avaluacio_operativa(**arguments, resume_id=experiment_id)
    assert manifest["estat"] == "complete"
    assert manifest["execution"]["prior_sessions"]["sessions"]
    fresh, _ = diagnostic.executar_avaluacio_operativa(**{**arguments, "checkpoint_root": None})
    for name in fresh:
        pd.testing.assert_frame_equal(full[name], fresh[name])

    movements = tmp_path / "movements.csv"
    arguments["moviments"].to_csv(movements, sep=";", index=False)
    output = tmp_path / "t17.zip"
    assert diagnostic.main([
        "avaluar", "--moviments", str(movements), "--candidats-economics",
        "--origen-inici", "2024-01-01", "--origen-fi", "2024-01-01", "--horitzo", "3", "--sortida", str(output),
    ]) == 0
    with ZipFile(output) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["tasca"] == "FIN-B06-T17"
        assert manifest["taules"]["EXP-31_detall_candidats"]["files"] == len(fresh["EXP-31_detall_candidats"])
        assert b"hash_pdf" not in archive.read("EXP-31_detall_candidats.csv")
