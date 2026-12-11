import json
from decimal import Decimal
from zipfile import ZipFile

import pandas as pd
import pytest

import conciliacio_economica
import diagnostic_previsio_operativa as diagnostic
from backtesting_explicatiu import _selected_baseline_predictions
from calibratge_operatiu_serveis import MostraT09
from historic_pagaments import construir_historic_pagaments
from incertesa_predictiva import preparar_mostra
from incertesa_serveis import JOINT, PROTOCOL
from previsio_serveis import CompletesaMoviments, EvidenciaCorreccio, predir_serveis


ORIGIN = pd.Timestamp("2025-02-01")


def _movement(month, service, amount):
    month = pd.Timestamp(month)
    return dict(Any=month.year, Mes=month.month, Dia=6, Tipus="Fixe",
                Categoria="Serveis", Concepte=service, Import=amount)


def _movements():
    rows = []
    for index, month in enumerate(pd.date_range("2023-07-01", "2025-01-01", freq="MS")):
        rows.extend([_movement(month, "Electricitat", 40 + index), _movement(month, "WiFi", 30 + index)])
        if month.month % 2:
            rows.append(_movement(month, "Aigua", 10 + index))
        else:
            rows.append(_movement(month, "Gas", 20 + index))
    return pd.DataFrame(rows)


def test_serveis_separa_captura_disponibilitat_i_cobertura():
    dades = _movements()
    resultat = predir_serveis(dades, origen=ORIGIN, snapshot_data_captura="2025-03-01")
    pd.testing.assert_frame_equal(resultat.mensual, predir_serveis(dades, origen=ORIGIN).mensual)
    with pytest.raises(ValueError, match="registre_posterior_a_snapshot"):
        predir_serveis(dades, origen=ORIGIN, snapshot_data_captura="2025-01-02")
    with pytest.raises(ValueError, match="disponibilitat_posterior_a_snapshot"):
        predir_serveis(dades.assign(data_disponibilitat="2025-01-30"), origen=ORIGIN,
                      snapshot_data_captura="2025-01-29")
    with pytest.raises(ValueError, match="cobertura_incompatible_amb_snapshot"):
        predir_serveis(dades, origen=ORIGIN, snapshot_data_captura="2025-01-31",
                      completesa=CompletesaMoviments("2025-01", "2025-02-01", "sintetic"))


def _sample(count=25):
    rows = []
    for service, delay in (("WiFi", 1), ("Electricitat", 1), ("Gas", 1), ("Aigua", 0)):
        for index, origin in enumerate(pd.date_range("2023-07-01", periods=count, freq="MS")):
            target = origin + pd.offsets.MonthBegin()
            residual = (6 if index % 2 else -6) if service != "WiFi" else index
            rows.append(dict(serie=service, retard=delay, horitzo=1, tipus_finestra="mensual",
                             origen=origin, inici=target, fi=target, prediccio_eur=40,
                             real_eur=40 + residual, disponible_des_de=target + pd.offsets.MonthBegin(1 + delay)))
    return MostraT09(preparar_mostra(pd.DataFrame(rows), tall="2026-02-28"), "t09-fixture", "2026-02-28")


def test_baselines_t09_equivalent_and_full_months_and_windows():
    movements = _movements()
    result = predir_serveis(movements, origen=ORIGIN)
    historic = construir_historic_pagaments(
        movements, data_referencia=ORIGIN, retard_mesos_complets=1, aplicar_correccions=False,
    )
    reference = _selected_baseline_predictions(historic, ORIGIN, 12).set_index(["servei", "mes_objectiu"])
    points = result.mensual.set_index(["servei", "mes_objectiu"]).sort_index()
    pd.testing.assert_series_equal(points["prediccio_eur"], reference["prediccio_baseline_eur"].sort_index(),
                                   check_names=False)
    march, april = "2025-03-01", "2025-04-01"
    assert points.loc[("Aigua", march), "prediccio_eur"] == 21
    assert points.loc[("Aigua", april), "tipus_prediccio"] == "zero_estructural"
    assert points.loc[("Gas", march), "prediccio_eur"] == 0
    assert points.loc[("Gas", april), "prediccio_eur"] == 35
    assert points.loc[("Electricitat", march), "prediccio_eur"] == 56
    assert points.loc[("WiFi", march), "prediccio_eur"] == 47
    assert points.loc[("WiFi", march), "n_observacions_entrenament_import"] == 1
    assert points.loc[("WiFi", march), "darrera_observacio_admissible"] == pd.Timestamp("2024-12-01")
    assert result.conjunt["estat"].eq("complet").all()
    for length in (3, 6, 12):
        joint = result.acumulats.query("servei == @JOINT and horitzo_meses == @length").iloc[0]
        assert joint["prediccio_eur"] == result.conjunt["prediccio_eur"].head(length).sum()
        assert joint["components_disponibles"] == length * 4


def test_partial_absent_and_short_accumulated_windows():
    movements = _movements().query("Concepte != 'WiFi'")
    result = predir_serveis(movements, origen=ORIGIN, horitzo=3)
    wifi = result.mensual.query("servei == 'WiFi'")
    assert wifi["tipus_prediccio"].eq("absent").all()
    assert wifi["motiu_absencia"].eq("patro_mensual_no_confirmat").all()
    joint = result.conjunt.iloc[0]
    assert (joint["estat"], joint["components_disponibles"], joint["import_parcial_conegut_eur"]) == ("parcial", 3, 77)
    assert result.conjunt["prediccio_eur"].isna().all()
    acc = result.acumulats.query("servei == @JOINT").set_index("horitzo_meses")
    assert acc["prediccio_eur"].isna().all()
    assert acc.loc[3, "import_parcial_conegut_eur"] == result.conjunt["import_parcial_conegut_eur"].sum()
    assert acc.loc[6, "motiu_absencia"] == "horitzo_solicitat_inferior"
    absent = predir_serveis(movements.iloc[:0], origen=ORIGIN, horitzo=1)
    assert absent.conjunt["estat"].iat[0] == "absent"
    assert pd.isna(absent.conjunt["import_parcial_conegut_eur"].iat[0])


def test_r0_requires_evidence_and_r1_respects_known_gaps_and_snapshots():
    def wifi(result):
        return result.mensual.query("servei == 'WiFi'")["prediccio_eur"].iat[0]

    movements = _movements()
    valid = CompletesaMoviments("2025-01", "2025-02-01", "fixture")
    late = CompletesaMoviments("2025-01", "2025-02-02", "fixture")
    gap = CompletesaMoviments("2025-01", "2025-02-01", "fixture", ("2025-01", "2024-12"))
    assert wifi(predir_serveis(movements, origen=ORIGIN, politica="R0", completesa=valid)) == 48
    assert wifi(predir_serveis(movements, origen=ORIGIN, politica="R1", completesa=valid)) == 47
    with_gap = predir_serveis(movements, origen=ORIGIN, politica="R1", completesa=gap)
    assert wifi(with_gap) == 46
    assert with_gap.mensual["darrer_mes_admes_politica"].eq(pd.Timestamp("2024-11-01")).all()
    for evidence in (None, late, gap):
        blocked = predir_serveis(movements, origen=ORIGIN, politica="R0", completesa=evidence)
        assert blocked.mensual["motiu_absencia"].eq("completesa_r0_no_acreditada").all()
    blocked = predir_serveis(movements, origen=ORIGIN, snapshot_disponible_des_de="2025-02-02")
    assert blocked.mensual["motiu_absencia"].eq("snapshot_no_disponible_a_origen").all()


def test_future_and_unaccredited_rows_invisible_and_t09_proxy_not_used_for_dated_rows():
    movements = _movements()
    movements["data_disponibilitat"] = "2025-01-31"
    future = pd.DataFrame([
        {**_movement("2024-12-01", "WiFi", 8000), "data_disponibilitat": "2025-02-02"},
        {**_movement("2025-02-01", "WiFi", 9000), "data_disponibilitat": "2025-02-10"},
        {**_movement("2024-12-01", "WiFi", 6000), "data_disponibilitat": None},
    ])
    original = predir_serveis(movements, origen=ORIGIN, mostra_t09=_sample())
    with_future = predir_serveis(pd.concat([movements, future]), origen=ORIGIN, mostra_t09=_sample())
    for field in ("mensual", "conjunt", "acumulats", "intervals", "cobertura", "fonts", "correccions"):
        pd.testing.assert_frame_equal(getattr(original, field), getattr(with_future, field))
    assert original.intervals["limitacions"].eq("suport_temporal_diferent_t09").all()
    assert original.cobertura.empty


def test_correction_as_of_excludes_late_original_and_incompatible_t09(monkeypatch):
    movements = _movements()
    extra = _movement("2024-12-01", "WiFi", 180)
    spec = dict(id="fixture_date", data=(2024, 12, 6), tipus="Fixe", categoria="Serveis",
                concepte="WiFi", import_=Decimal("180"), data_corr=(2024, 11, 6), motiu="sintètic")
    spec["import"] = spec.pop("import_")
    monkeypatch.setattr(conciliacio_economica, "_CORRECCIONS_MANUALS",
                        [{**spec, "id": "parella_a", "data": (2023, 1, 6)},
                         {**spec, "id": "parella_b", "data": (2023, 2, 6)}, spec])
    movements = pd.concat([movements, pd.DataFrame([extra])], ignore_index=True)
    future = EvidenciaCorreccio("fixture_date", "2025-02-02", "auditoria", "evidència sintètica")
    known = EvidenciaCorreccio("fixture_date", "2025-02-01", "auditoria", "evidència sintètica")
    config = dict(origen=ORIGIN, mostra_t09=_sample(), horitzo=1)
    original = predir_serveis(movements, **config)
    not_known = predir_serveis(movements, **config, correccions=(future,))
    corrected = predir_serveis(movements, **config, correccions=(known,))
    pd.testing.assert_frame_equal(original.mensual, not_known.mensual)
    pd.testing.assert_frame_equal(original.correccions, not_known.correccions)
    assert original.correccions["estat_consolidat"].iat[0] == "consolidable_dins_tall"
    assert original.correccions["estat_operatiu"].iat[0] == "disponibilitat_no_acreditada"
    assert original.mensual.query("servei == 'WiFi'")["prediccio_eur"].iat[0] == 227
    assert corrected.mensual.query("servei == 'WiFi'")["prediccio_eur"].iat[0] == 47
    assert corrected.mensual.query("servei == 'WiFi'")["correccions_aplicades"].iat[0] == "fixture_date"
    assert corrected.correccions["estat_operatiu"].iat[0] == "aplicada"
    assert corrected.intervals["limitacions"].eq("via_amb_correccions_incompatible_t09").all()
    assert corrected.cobertura.empty
    # El registre de desembre encara és provisional sota R1 al gener.
    early = predir_serveis(movements, origen="2025-01-01", correccions=(
        EvidenciaCorreccio("fixture_date", "2024-12-25", "auditoria", "fixture"),
    ))
    assert early.configuracio["via_predictor"] == "registre_original"


def test_linked_corrections_require_both_evidence_dates(monkeypatch):
    movements = _movements()
    signatures = [
        {"id": alias, "data": (2024, 12, 6), "tipus": "Fixe", "categoria": "Serveis", "concepte": before,
         "import": Decimal(amount), "concepte_corr": after, "motiu": "sintètic"}
        for alias, before, amount, after in (
            ("a", "Electricitat", "57", "WiFi"), ("b", "WiFi", "47", "Electricitat"),
        )
    ]
    monkeypatch.setattr(conciliacio_economica, "_CORRECCIONS_MANUALS", signatures)
    a = EvidenciaCorreccio("a", "2025-02-01", "audit", "fixture")
    b = EvidenciaCorreccio("b", "2025-02-02", "audit", "fixture")
    before = predir_serveis(movements, origen=ORIGIN, correccions=(a, b), horitzo=1)
    after = predir_serveis(movements, origen="2025-02-02", correccions=(a, b), horitzo=1)
    assert not before.correccions["estat_operatiu"].eq("aplicada").any()
    assert after.correccions["estat_operatiu"].eq("aplicada").all()
    assert after.mensual.query("servei == 'WiFi'")["prediccio_eur"].iat[0] == 57


def test_calibrates_as_of_with_wifi_warning_and_without_changing_point():
    movements = _movements()
    sample = _sample()
    origin = pd.Timestamp("2025-03-01")

    def fit(result, service):
        return result.intervals.query("serie == @service and tipus_finestra == 'mensual' and horitzo == 1 "
                                      "and nivell_solicitat_pct == 80").iloc[0]

    early = predir_serveis(movements, origen="2024-03-01", horitzo=1, mostra_t09=sample)
    assert fit(early, "WiFi")["estat_calibratge"] == "informacio_insuficient"
    result = predir_serveis(movements, origen=origin, horitzo=3, mostra_t09=sample)
    wifi = fit(result, "WiFi")
    assert wifi["estat_interval"] == "orientatiu"
    assert wifi["unitats_sense_solapament"] == wifi["residus_elegibles"] == 18
    assert wifi["fiabilitat"] == "cobertura_desfavorable"
    assert wifi["avaluables"] == 8 and wifi["dins"] == 0
    assert wifi["inferior_eur"] == 48 and wifi["superior_eur"] == 65
    assert wifi["ultim_real_disponible_des_de"] == origin
    assert result.intervals.query("nivell_solicitat_pct == 95 or tipus_finestra == 'acumulada'")["inferior_eur"].isna().all()
    mature = predir_serveis(movements, origen="2025-05-03", horitzo=1, mostra_t09=sample)
    assert fit(mature, "Electricitat")["estat_interval"] == "empiric_calibrat"
    assert fit(mature, "WiFi")["estat_evidencia_cobertura"] == "cobertura_desfavorable"
    assert fit(mature, "Aigua")["unitats_sense_solapament"] == 0  # La mostra d'aigua és R0.
    future = sample.casos["disponible_des_de"].gt(origin)
    changed = MostraT09(sample.casos.assign(real_eur=sample.casos["real_eur"].mask(future, 8000)),
                        sample.experiment_id, sample.tall)
    again = predir_serveis(movements, origen=origin, horitzo=3, mostra_t09=changed)
    pd.testing.assert_frame_equal(result.intervals, again.intervals)
    pd.testing.assert_frame_equal(result.cobertura, again.cobertura)


def test_cli_zip_consumes_current_t09_format_excludes_private_columns(tmp_path, monkeypatch):
    sample = _sample()
    movements = tmp_path / "synthetic.csv"
    _movements().assign(Obs="sensitive-fixture-text").to_csv(movements, sep=";", index=False)
    archive_path = tmp_path / "t09.zip"
    with ZipFile(archive_path, "w") as archive:
        archive.writestr("manifest.json", json.dumps({
            "tasca": "FIN-B06-T09", "estat": "complete", "experiment_id": sample.experiment_id,
            "tall_desenvolupament": str(sample.tall), "incertesa": PROTOCOL,
        }))
        archive.writestr("EXP-36_residuals.csv", sample.casos.to_csv(index=False))
        archive.writestr("EXP-38_intervals.csv", "ignored_fixture")
    result = tmp_path / "output.zip"
    monkeypatch.setattr(diagnostic, "ROOT", tmp_path / "fake_repo")
    monkeypatch.setattr(diagnostic, "executar_avaluacio_operativa", lambda **_: pytest.fail("No T09 rerun"))
    args = ["predir", "--desenvolupament", "--moviments", str(movements), "--calibratge-t09",
            str(archive_path), "--origen", "2025-02-01", "--horitzo", "12"]
    assert diagnostic.main([*args, "--sortida", str(result)]) == 0
    with ZipFile(result) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["tasca"] == "FIN-B06-T10" and len(manifest["sha256_exp36"]) == 64
        assert len(manifest["taules"]) == 7 and manifest["taules"]["OP-01_prediccions_servei"]["files"] == 48
        for name in archive.namelist():
            contents = archive.read(name)
            assert b"sensitive-fixture-text" not in contents and b"synthetic.csv" not in contents
        assert b"orientatiu" in archive.read("OP-04_incertesa.csv")
    with pytest.raises(SystemExit):
        diagnostic.main([*args, "--sortida", str(archive_path)])
    with pytest.raises(ValueError, match="dins del desenvolupament"):
        diagnostic.main([*args, "--origen", "2025-03-01", "--sortida", str(result)])
