import hashlib
import json
from zipfile import ZipFile

import pandas as pd
import pytest

import avaluacio_reserva_serveis as reserve
import diagnostic_previsio_operativa as diagnostic
from calibratge_operatiu_serveis import MostraT09
from incertesa_predictiva import preparar_mostra
from incertesa_serveis import JOINT, PROTOCOL


def _movement(month, service, amount):
    return {"Any": month.year, "Mes": month.month, "Dia": 6, "Tipus": "Fixe",
            "Categoria": "Serveis", "Concepte": service, "Import": amount}


def test_puntuacio_serveis_rebutja_cobertura_posterior_a_captura():
    dades = pd.DataFrame([_movement(pd.Timestamp("2026-10-01"), "WiFi", 30)])
    with pytest.raises(ValueError, match="cobertura_incompatible_amb_snapshot"):
        reserve._reals_mensuals(dades, {
            "data_referencia": "2026-12-01", "mesos_complets": ["2026-10"],
            "snapshot_data_captura": "2026-10-31",
        })


@pytest.fixture(scope="module")
def inputs():
    rows = []
    updates = dict(zip(pd.date_range("2026-03-01", "2026-08-01", freq="MS"), range(200, 800, 100)))
    for month in pd.date_range("2023-07-01", "2026-10-01", freq="MS"):
        rows.append(_movement(month, "WiFi", updates.get(month, 30)))
        rows.append(_movement(month, "Electricitat", 44))
        service = "Aigua" if month.month % 2 else "Gas"
        rows.append(_movement(month, service, 20))
    history = pd.DataFrame(rows)
    cases = []
    for index, month in enumerate(pd.date_range("2024-01-01", periods=12, freq="MS")):
        target = month + pd.offsets.MonthBegin()
        cases.append({"serie": "WiFi", "retard": 1, "tipus_finestra": "mensual", "horitzo": 1,
                      "origen": month, "inici": target, "fi": target, "prediccio_eur": 30,
                      "real_eur": 33 if index % 2 else 27, "disponible_des_de": target + pd.offsets.MonthBegin(2)})
    sample = MostraT09(preparar_mostra(pd.DataFrame(cases), tall="2026-02-28"),
                      reserve.EXPERIMENT_T09, "2026-02-28")

    actual = []
    for month, wifi in zip(reserve.OBJECTIUS, [27, 38, 22, 40, 30, 30]):
        actual.append(_movement(month, "WiFi", wifi))
        actual.append(_movement(month, "Electricitat", 42))
    actual.append(_movement(reserve.OBJECTIUS[0], "Aigua", 10))
    actual.append(_movement(pd.Timestamp("2026-04-01"), "Electricitat", 123456))
    coverage = {
        "entrenament": {"inici_mes": "2023-07", "fi_mes": "2026-07", "mesos_exclosos": []},
        "puntuacio": {"data_referencia": "2026-12-01", "mesos_complets": [m.strftime("%Y-%m") for m in reserve.OBJECTIUS]},
    }
    return history, sample, pd.DataFrame(actual), coverage


@pytest.fixture(scope="module")
def forecast(inputs):
    history, sample, _, coverage = inputs
    return reserve.generar_previsions(history, sample, coverage["entrenament"])


def test_origins_r1_frozen_models_and_calibration(forecast):
    tables, manifest = forecast
    points = tables["OP-01_prediccions_servei"]
    a = points.query("modalitat == 'A' and servei == 'WiFi'")
    b = points.query("modalitat == 'B' and servei == 'WiFi'")
    assert a["mes_objectiu"].tolist() == b["mes_objectiu"].tolist() == list(reserve.OBJECTIUS)
    assert a["data_origen"].eq(pd.Timestamp("2026-04-01")).all()
    assert b["data_origen"].tolist() == list(pd.date_range("2026-04-01", "2026-09-01", freq="MS"))
    assert a["horitzo_meses"].tolist() == list(range(1, 7)) and b["horitzo_meses"].eq(1).all()
    assert a["darrer_mes_admes_politica"].eq(pd.Timestamp("2026-02-01")).all()
    assert b["darrer_mes_admes_politica"].tolist() == list(pd.date_range("2026-02-01", "2026-07-01", freq="MS"))
    assert a["prediccio_eur"].tolist() == [30] * 6
    assert b["prediccio_eur"].tolist() == [30, 200, 300, 400, 500, 600]
    assert points["via_predictor"].eq("registre_original").all()
    assert manifest["models"] == reserve.MODELS and manifest["protocol_t09"] == PROTOCOL
    assert manifest["experiment_t09"] == reserve.EXPERIMENT_T09
    fit = tables["OP-04_incertesa"]
    h1 = fit.query("serie == 'WiFi' and tipus_finestra == 'mensual' and horitzo == 1 and nivell_solicitat_pct == 80")
    assert h1["claus_calibratge"].nunique() == 1
    assert h1["ultim_real_disponible_des_de"].lt(pd.Timestamp("2026-05-01")).all()
    assert h1["estat_interval"].eq("orientatiu").all()
    assert h1["inferior_eur"].tolist() == [27, 27, 197, 297, 397, 497, 597]
    assert h1["superior_eur"].tolist() == [33, 33, 203, 303, 403, 503, 603]
    assert len(fit.query("tipus_finestra == 'acumulada'")) == 10
    assert fit.query("tipus_finestra == 'acumulada'")["modalitat"].eq("A").all()


def test_puntuacio_aparellada_zeros_acumulats_i_cues(inputs, forecast):
    _, _, actual, coverage = inputs
    tables, _ = forecast
    monthly_before = tables["OP-01_prediccions_servei"].copy(deep=True)
    scored = reserve.puntuar_previsions(tables, actual, coverage["puntuacio"])
    monthly = scored["EF-01_puntuacio_mensual"]
    zeros = monthly.loc[monthly["servei"].eq("Gas") & monthly["mes_objectiu"].eq("2026-05-01")]
    assert len(zeros) == 2 and (zeros[["prediccio_eur", "real_eur", "residu_eur"]] == 0).all().all()
    assert len(monthly) == 60 and len(scored["EF-04_comparacio_aparellada"]) == 30
    paired = scored["EF-04_comparacio_aparellada"].set_index(["servei", "mes_objectiu"])
    pair = paired.loc[("WiFi", "2026-06-01"), :]
    assert (pair["error_a_eur"], pair["error_b_eur"], pair["delta_error_absolut_b_menys_a_eur"]) == (-8, 162, 154)
    metrics = scored["EF-02_metriques_mensuals"].query("servei == 'WiFi' and modalitat == 'A'")
    assert metrics["mesos_avaluats"].tolist() == [6, 6]
    assert metrics["mae_eur"].iat[0] == pytest.approx(29 / 6)
    assert metrics["rmse_eur"].iat[0] == pytest.approx((237 / 6) ** 0.5)
    assert metrics["biaix_eur"].iat[0] == pytest.approx(-7 / 6)
    semester = scored["EF-03_acumulat_semestral"].set_index(["modalitat", "servei"])
    assert semester.loc[("A", "WiFi"), "error_eur"] == -7
    assert semester.loc[("B", "WiFi"), "prediccio_eur"] == 2030
    assert semester.loc[("A", JOINT), "real_eur"] == 449
    intervals = scored["EF-06_resum_intervals"].query(
        "modalitat == 'A' and serie == 'WiFi' and estat_interval == 'orientatiu' and nivell_solicitat_pct == 80"
    ).iloc[0]
    assert intervals[["dins", "per_sota", "per_sobre", "avaluables"]].tolist() == [1, 1, 1, 3]
    assert intervals["cobertura_observada"] == pytest.approx(1 / 3)
    assert intervals["amplada_mitjana_eur"] == 6
    pd.testing.assert_frame_equal(monthly_before, tables["OP-01_prediccions_servei"])


def test_buits_talls_i_prediccions_absents(inputs, forecast):
    _, _, actual, coverage = inputs
    tables, _ = forecast
    points = tables["OP-01_prediccions_servei"].copy()
    joint = tables["OP-02_conjunt_mensual"].copy()
    points.loc[points.eval("modalitat == 'B' and servei == 'WiFi'") & points["mes_objectiu"].eq("2026-06-01"),
               "prediccio_eur"] = None
    joint.loc[joint["modalitat"].eq("B") & joint["mes_objectiu"].eq("2026-06-01"), "prediccio_eur"] = None
    tables = {**tables, "OP-01_prediccions_servei": points, "OP-02_conjunt_mensual": joint}
    partial_actual = actual.copy()
    partial_actual.loc[partial_actual["Mes"].eq(5) & partial_actual["Concepte"].eq("Aigua"), "Import"] = None
    scoring = {**coverage["puntuacio"], "data_referencia": "2026-11-30",
               "mesos_complets": [m for m in coverage["puntuacio"]["mesos_complets"] if m != "2026-08"]}
    scored = reserve.puntuar_previsions(tables, partial_actual, scoring)
    monthly = scored["EF-01_puntuacio_mensual"]
    assert monthly.loc[monthly["mes_objectiu"].isin(["2026-08-01", "2026-10-01"]), "real_eur"].isna().all()
    incomplete = monthly.loc[monthly["mes_objectiu"].eq("2026-05-01") & monthly["servei"].eq(JOINT)]
    assert incomplete["real_eur"].isna().all() and incomplete["components_reals_disponibles"].eq(3).all()
    semester = scored["EF-03_acumulat_semestral"].set_index(["modalitat", "servei"])
    assert semester[["real_eur", "error_eur"]].isna().all().all()
    assert pd.isna(semester.loc[("B", JOINT), "prediccio_eur"])
    metrics = scored["EF-02_metriques_mensuals"].query("servei == 'WiFi'").set_index(["modalitat", "suport"])
    assert metrics["mesos_avaluats"].to_dict() == {("A", "propi"): 4, ("A", "aparellat"): 3,
                                                  ("B", "propi"): 3, ("B", "aparellat"): 3}


def test_retall_i_dades_tardanes_desactiven_el_calibratge_incompatible(inputs, monkeypatch):
    history, sample, actual, coverage = inputs
    monkeypatch.setattr(reserve, "PLA", (("A", reserve.ORIGENS[0], 6),))
    gap = {**coverage["entrenament"], "mesos_exclosos": ["2026-02"]}
    tables, _ = reserve.generar_previsions(history, sample, gap)
    points = tables["OP-01_prediccions_servei"]
    assert points["darrer_mes_admes_politica"].eq("2026-01-01").all()
    assert tables["OP-04_incertesa"]["limitacions"].eq("suport_temporal_diferent_t09").all()

    actual = actual.assign(data_disponibilitat="2026-11-15")
    actual.loc[actual["Concepte"].eq("WiFi") & actual["Mes"].eq(10), "data_disponibilitat"] = "2026-12-02"
    reals = reserve._reals_mensuals(actual, coverage["puntuacio"]).set_index(["servei", "mes_objectiu"])
    assert pd.isna(reals.loc[("WiFi", "2026-10-01"), "real_eur"])
    assert reals.loc[("Electricitat", "2026-10-01"), "real_eur"] == 42


def test_cli_verifica_mostra_i_obre_reals_despres_de_predir(inputs, tmp_path, monkeypatch):
    history, sample, actual, coverage = inputs
    history_csv, actual_csv = tmp_path / "privat-historic.csv", tmp_path / "privat-reals.csv"
    for frame, path in ((history, history_csv), (actual, actual_csv)):
        frame.assign(Obs="private-fixture-do-not-export").to_csv(path, sep=";", index=False)
    coverage_file = tmp_path / "privat-cobertura.json"
    coverage_file.write_text(json.dumps(coverage), encoding="utf-8")
    t09_path, zip_out = tmp_path / "privat-t09.zip", tmp_path / "reserva.zip"
    exp36 = sample.casos.to_csv(index=False).encode()
    digest = hashlib.sha256(exp36).hexdigest()
    with ZipFile(t09_path, "w") as archive:
        archive.writestr("manifest.json", json.dumps({"tasca": "FIN-B06-T09", "estat": "complete",
                         "experiment_id": sample.experiment_id, "tall_desenvolupament": sample.tall, "incertesa": PROTOCOL}))
        archive.writestr("EXP-36_residuals.csv", exp36)
    events = []
    read = diagnostic._read_movements
    predict = reserve.generar_previsions

    def observe_read(path):
        events.append(path)
        return read(path)

    def observe_forecast(movements, loaded_sample, criteria):
        assert loaded_sample.experiment_id == reserve.EXPERIMENT_T09
        assert criteria == coverage["entrenament"] and events == [history_csv]
        result = predict(movements, loaded_sample, criteria)
        events.append("prediccions_generades")
        return result

    monkeypatch.setattr(diagnostic, "_read_movements", observe_read)
    monkeypatch.setattr(reserve, "generar_previsions", observe_forecast)
    args = ["avaluar-reserva", "--moviments", str(history_csv), "--reals", str(actual_csv),
            "--calibratge-t09", str(t09_path), "--cobertura", str(coverage_file), "--sortida", str(zip_out)]
    with pytest.raises(ValueError, match="SHA-256"):
        diagnostic.main([*args, "--sha256-exp36", "0" * 64])
    assert not events and not zip_out.exists()
    assert diagnostic.main([*args, "--sha256-exp36", digest]) == 0
    assert events == [history_csv, "prediccions_generades", actual_csv]
    with ZipFile(zip_out) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["tasca"] == "FIN-B06-T11.2" and manifest["sha256_exp36"] == digest
        assert len(manifest["taules"]) == 10 and manifest["taules"]["EF-04_comparacio_aparellada"]["files"] == 30
        assert all(len(value) == 64 for value in manifest["sha256_codi"].values())
        assert archive.testzip() is None
        for name in archive.namelist():
            contents = archive.read(name)
            assert b"private-fixture-do-not-export" not in contents and b"privat-" not in contents
        assert "EXP-36_residuals.csv" not in archive.namelist()
