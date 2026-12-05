import pandas as pd

from backtesting_pagaments import CONFIGURACIO_MODELS_RESERVATS
from incertesa_pagaments import (
    REPRESENTACIONS,
    avaluar_acumulats_reservats,
    aplicar_marge,
    avaluar_marges_reservats,
    avaluar_prequential,
    construir_mostra_residus,
    construir_residus_acumulats,
    resumir_residus,
    resumir_residus_acumulats,
)
from normalitzacio_moviments import SERVEIS_CANONICS


def _detail(*, delays=(0, 1), origins=range(1, 16), absent=False):
    rows = []
    start = pd.Timestamp("2024-01-01")
    for delay in delays:
        for origin_index in origins:
            origin = start + pd.DateOffset(months=origin_index - 1)
            for service in SERVEIS_CANONICS:
                config = CONFIGURACIO_MODELS_RESERVATS[service]
                for lead in range(1, 13):
                    target = origin + pd.DateOffset(months=lead)
                    if target > pd.Timestamp("2026-02-01"):
                        continue
                    actual = 0.0 if (origin_index + lead) % 4 == 0 else float(10 + lead)
                    weighted = None if absent and lead == 2 else actual - (lead % 3 - 1)
                    calendar = actual + 2.0
                    rows.append({
                        "servei": service, "model_ocurrencia": config["model_ocurrencia"],
                        "model_import": config["model_import"], "periode_entrenament": "prioritari_des_de_2023_07",
                        "inclou_transicio": False, "finestra_ocurrencia_meses": 12,
                        "data_origen": origin, "mes_objectiu": target,
                        "horitzo_referencia_meses": lead, "estat_actual_complet": True,
                        "import_real_sortides_eur": actual,
                        "import_ponderat_prediccio_eur": weighted,
                        "import_calendari_modal_prediccio_eur": calendar,
                    })
    return pd.DataFrame(rows)


def _sample():
    return construir_mostra_residus({0: {"prediccions_detallades": _detail(delays=(0,), origins=range(1, 26))}})


def test_construir_mostra_conserva_claus_signes_zeros_i_representacions():
    original = _detail(delays=(0,), origins=range(1, 5))
    before = original.copy(deep=True)
    sample = construir_mostra_residus({0: {"prediccions_detallades": original}})
    service_rows = sample.loc[sample["servei"].eq("Aigua")]
    first = service_rows.loc[
        service_rows["data_origen"].eq(pd.Timestamp("2024-01-01"))
        & service_rows["horitzo_mensual_des_de_origen"].eq(1)
    ]
    assert set(first["tipus_prediccio"]) == set(REPRESENTACIONS)
    weighted = first.loc[first["tipus_prediccio"].eq("import_ponderat")].iloc[0]
    assert weighted["residu_eur"] == 0  # real - predicció
    assert weighted["ultim_mes_complet_disponible"] == pd.Timestamp("2023-12-01")
    assert sample.loc[sample["servei"].eq("Total conjunt"), "residu_disponible"].all()
    pd.testing.assert_frame_equal(original, before)


def test_absents_no_es_converteixen_en_zero_i_no_finites_s_ignoren():
    detail = _detail(delays=(0,), origins=range(1, 3), absent=True)
    detail.loc[detail["horitzo_referencia_meses"].eq(3), "import_ponderat_prediccio_eur"] = float("inf")
    sample = construir_mostra_residus({0: {"prediccions_detallades": detail}})
    rows = sample.loc[
        sample["servei"].eq("Aigua") & sample["tipus_prediccio"].eq("import_ponderat")
        & sample["horitzo_mensual_des_de_origen"].eq(2)
    ]
    assert rows["cas_potencial"].all()
    assert not rows["residu_disponible"].any()
    assert rows["residu_eur"].isna().all()
    summary = resumir_residus(rows)
    assert (summary["casos_potencials"] == 2).all()
    assert (summary["residus_disponibles"] == 0).all()
    assert summary["MAE_eur"].isna().all()


def test_percentils_llindars_asimetria_i_biaix():
    sample = _sample()
    subset = sample.loc[
        sample["servei"].eq("Aigua") & sample["retard_mesos_complets"].eq(0)
        & sample["horitzo_mensual_des_de_origen"].eq(1)
        & sample["tipus_prediccio"].eq("calendari_probable")
    ].copy()
    summary = resumir_residus(subset)
    global_row = summary.loc[summary["cohort"].eq("global")].iloc[0]
    assert global_row["residus_disponibles"] >= 12
    assert global_row["marge_central_operativa"]
    assert global_row["metode_percentils"].find("linear") >= 0
    assert global_row["marge_ampli_operativa"]
    central_only = resumir_residus(subset.head(12))
    central_only_global = central_only.loc[central_only["cohort"].eq("global")].iloc[0]
    assert central_only_global["marge_central_operativa"]
    assert not central_only_global["marge_ampli_operativa"]
    unavailable_wide = aplicar_marge(10.0, central_only_global)
    assert unavailable_wide["superior_ampli_eur"] is None
    assert unavailable_wide["referencia_prudent_eur"] is None
    absent_central = aplicar_marge(None, central_only_global)
    assert absent_central["prediccio_central_eur"] is None
    assert absent_central["residus_calibratge_disponibles"] == 12
    assert absent_central["P25_residu_eur"] == central_only_global["P25_residu_eur"]
    short = resumir_residus(subset.head(11))
    assert not short.loc[short["cohort"].eq("global"), "marge_central_operativa"].iloc[0]
    assert not short.loc[short["cohort"].eq("global"), "marge_ampli_operativa"].iloc[0]
    biased = subset.copy()
    biased["residu_eur"] = [float(i - 4) for i in range(len(biased))]
    stats = resumir_residus(biased)
    record = stats.loc[stats["cohort"].eq("global")].iloc[0]
    assert record["mitjana_residu_eur"] > 0
    assert record["P25_residu_eur"] != -record["P75_residu_eur"]
    assert aplicar_marge(10, record)["inferior_central_eur"] != 10
    enough = resumir_residus(subset)
    assert enough.loc[enough["cohort"].eq("global"), "marge_ampli_operativa"].iloc[0]


def test_marges_zero_prediccio_poden_ser_positius_i_zero_errors_no_son_certesa():
    sample = _sample()
    subset = sample.loc[
        sample["servei"].eq("Aigua") & sample["retard_mesos_complets"].eq(0)
        & sample["horitzo_mensual_des_de_origen"].eq(1)
        & sample["tipus_prediccio"].eq("calendari_probable")
    ].copy()
    subset["residu_eur"] = 0.0
    stats = resumir_residus(subset)
    row = stats.loc[stats["cohort"].eq("global")].iloc[0]
    assert row["estat_variabilitat"] == "sense_variabilitat_observada"
    bounds = aplicar_marge(0, row)
    assert bounds["inferior_central_eur"] == 0
    assert bounds["superior_central_eur"] == 0
    assert bounds["estat_marge"] == "sense_variabilitat_observada"

    # Una mostra amb errors positius pot expandir una predicció central zero.
    subset["residu_eur"] = [float(i % 5) for i in range(len(subset))]
    stats = resumir_residus(subset)
    row = stats.loc[stats["cohort"].eq("global")].iloc[0]
    assert aplicar_marge(0, row)["superior_central_eur"] > 0


def test_horitxons_es_resumeixen_separadament():
    sample = _sample()
    result = resumir_residus(sample)
    service = result.loc[
        result["servei"].eq("Aigua") & result["retard_mesos_complets"].eq(0)
        & result["tipus_prediccio"].eq("import_ponderat") & result["cohort"].eq("global")
    ]
    assert set(service["horitzo_mensual_des_de_origen"]) == set(range(1, 13))


def test_conjunt_usa_interseccio_i_conserva_errors_compensatoris():
    detail = _detail(delays=(0,), origins=range(1, 2))
    target_mask = detail["horitzo_referencia_meses"].eq(1)
    detail.loc[target_mask, "import_real_sortides_eur"] = 10.0
    residuals = [5.0, -5.0, 4.0, -4.0]
    for service, residual in zip(SERVEIS_CANONICS, residuals):
        mask = target_mask & detail["servei"].eq(service)
        detail.loc[mask, "import_ponderat_prediccio_eur"] = 10.0 - residual
    sample = construir_mostra_residus({0: {"prediccions_detallades": detail}})
    joint = sample.loc[
        sample["servei"].eq("Total conjunt") & sample["horitzo_mensual_des_de_origen"].eq(1)
        & sample["tipus_prediccio"].eq("import_ponderat")
    ].iloc[0]
    assert joint["residu_eur"] == 0
    assert sorted(sample.loc[
        sample["servei"].isin(SERVEIS_CANONICS) & sample["horitzo_mensual_des_de_origen"].eq(1)
        & sample["tipus_prediccio"].eq("import_ponderat"), "residu_eur"
    ].tolist()) == [-5.0, -4.0, 4.0, 5.0]
    incomplete_detail = detail.copy(deep=True)
    incomplete_detail.loc[incomplete_detail["servei"].eq(SERVEIS_CANONICS[-1]) & target_mask, "import_real_sortides_eur"] = None
    incomplete = construir_mostra_residus({0: {"prediccions_detallades": incomplete_detail}})
    joint_incomplete = incomplete.loc[
        incomplete["servei"].eq("Total conjunt") & incomplete["horitzo_mensual_des_de_origen"].eq(1)
        & incomplete["tipus_prediccio"].eq("import_ponderat")
    ].iloc[0]
    assert not joint_incomplete["residu_disponible"]


def test_residus_acumulats_exigeixen_leads_consecutius_complets():
    sample = _sample()
    cumulative = construir_residus_acumulats(sample)
    assert set(cumulative["horitzo_acumulat_meses"]) == {3, 6, 12}
    group = cumulative.loc[
        cumulative["servei"].eq("Aigua") & cumulative["data_origen"].eq(pd.Timestamp("2024-01-01"))
        & cumulative["tipus_prediccio"].eq("calendari_probable") & cumulative["horitzo_acumulat_meses"].eq(3)
    ].iloc[0]
    source = sample.loc[
        sample["servei"].eq("Aigua") & sample["data_origen"].eq(pd.Timestamp("2024-01-01"))
        & sample["tipus_prediccio"].eq("calendari_probable")
        & sample["horitzo_mensual_des_de_origen"].le(3)
    ]
    assert group["residu_acumulat_eur"] == source["residu_eur"].sum()
    no_lead = sample.loc[~(
        sample["servei"].eq("Aigua") & sample["data_origen"].eq(pd.Timestamp("2024-01-01"))
        & sample["horitzo_mensual_des_de_origen"].eq(2)
    )]
    incomplete = construir_residus_acumulats(no_lead)
    incomplete_row = incomplete.loc[
        incomplete["servei"].eq("Aigua") & incomplete["data_origen"].eq(pd.Timestamp("2024-01-01"))
        & incomplete["tipus_prediccio"].eq("calendari_probable") & incomplete["horitzo_acumulat_meses"].eq(3)
    ].iloc[0]
    assert not incomplete_row["horitzo_complet"]
    assert not incomplete_row["residu_disponible"]
    summarized = resumir_residus_acumulats(cumulative)
    assert not summarized.empty

    missing_prediction = sample.copy(deep=True)
    missing_prediction.loc[
        missing_prediction["servei"].eq("Aigua")
        & missing_prediction["data_origen"].eq(pd.Timestamp("2024-01-01"))
        & missing_prediction["tipus_prediccio"].eq("import_ponderat")
        & missing_prediction["horitzo_mensual_des_de_origen"].eq(2),
        ["import_prediccio_eur", "residu_eur", "residu_disponible"],
    ] = [None, None, False]
    missing_cumulative = construir_residus_acumulats(missing_prediction)
    missing_row = missing_cumulative.loc[
        missing_cumulative["servei"].eq("Aigua")
        & missing_cumulative["data_origen"].eq(pd.Timestamp("2024-01-01"))
        & missing_cumulative["tipus_prediccio"].eq("import_ponderat")
        & missing_cumulative["horitzo_acumulat_meses"].eq(3)
    ].iloc[0]
    assert missing_row["cas_potencial"]
    assert not missing_row["residu_disponible"]


def test_prequential_no_usa_residus_posteriors_a_origen():
    sample = construir_mostra_residus({
        0: {"prediccions_detallades": _detail(delays=(0,), origins=range(1, 2))}
    })
    result = avaluar_prequential(sample)
    assert not result.empty
    # Origin Jan 2024 predates all actual target months: no calibration samples.
    first_origin = result.loc[
        result["servei"].eq("Aigua") & result["retard_mesos_complets"].eq(0)
        & result["horitzo_mensual_des_de_origen"].eq(1)
        & result["tipus_prediccio"].eq("import_ponderat")
    ]
    assert first_origin["casos_sense_marge_suficient"].iloc[0] > 0
    assert first_origin["casos_avaluables"].iloc[0] == 0
    assert first_origin["filtracio_temporal_correcta"].all()


def test_avaluacio_reservada_aplica_marges_sense_recalibrar():
    summary = pd.DataFrame([{
        "servei": "Aigua", "retard_mesos_complets": 0, "horitzo_mensual_des_de_origen": 1,
        "tipus_prediccio": "import_ponderat", "cohort": "global", "P25_residu_eur": -2,
        "P75_residu_eur": 3, "P10_residu_eur": -5, "P90_residu_eur": 7,
        "marge_central_operativa": True, "marge_ampli_operativa": True,
        "estat_variabilitat": "variabilitat_observada",
    }])
    reserved = pd.DataFrame([{
        "tipus_validacio": "reentrenament_mensual", "retard_mesos_complets": 0,
        "data_origen": pd.Timestamp("2026-04-01"), "mes_objectiu": pd.Timestamp("2026-05-01"),
        "servei": "Aigua", "import_ponderat_previst_eur": 10.0,
        "import_calendari_probable_previst_eur": None, "import_real_sortides_eur": 11.0,
    }])
    result = avaluar_marges_reservats(reserved, summary)
    weighted = result.loc[result["tipus_prediccio"].eq("import_ponderat")].iloc[0]
    assert weighted["dins"] == 1
    assert weighted["superacions_referencia_prudent"] == 0
    assert weighted["casos_avaluables_marge_ampli"] == 1
    assert weighted["cobertura_observada_marge_ampli"] == 1.0
    assert weighted["calibratge_ja_disponible_a_origen"]


def test_avaluacio_reservada_construeix_total_conjunt_des_de_quatre_serveis():
    sample = _sample()
    stats = resumir_residus(sample)
    reserve_rows = []
    for service in SERVEIS_CANONICS:
        reserve_rows.append({
            "tipus_validacio": "reentrenament_mensual", "retard_mesos_complets": 0,
            "data_origen": pd.Timestamp("2026-04-01"), "mes_objectiu": pd.Timestamp("2026-05-01"),
            "servei": service, "import_ponderat_previst_eur": 10.0,
            "import_calendari_probable_previst_eur": 12.0, "import_real_sortides_eur": 11.0,
            "estat_actual_complet": True,
        })
    evaluated = avaluar_marges_reservats(pd.DataFrame(reserve_rows), stats)
    joint = evaluated.loc[
        evaluated["servei"].eq("Total conjunt") & evaluated["tipus_prediccio"].eq("import_ponderat")
    ].iloc[0]
    assert joint["suma_reals_aparellats_eur"] == 4 * 11.0
    assert joint["suma_prediccions_centrals_aparellades_eur"] == 4 * 10.0
    assert joint["casos_total"] == 1
    assert joint["casos_avaluables"] == 1
    assert joint["disponibilitat_marge_central"] == 1.0
    assert joint["disponibilitat_marge_ampli"] == 1.0


def test_avaluacio_acumulada_reservada_reutilitza_marge_i_mostra_disponibilitat():
    sample = _sample()
    cumulative = construir_residus_acumulats(sample)
    stats = resumir_residus_acumulats(cumulative)
    reserved = pd.DataFrame([{
        "servei": "Tots els serveis", "retard_mesos_complets": 0,
        "tipus_import": "ponderat", "horitzo_acumulat_meses": 3,
        "despesa_real_acumulada_eur": 90.0,
        "despesa_prevista_acumulada_eur": 100.0,
    }])
    result = avaluar_acumulats_reservats(reserved, stats)
    assert len(result) == 1
    row = result.iloc[0]
    assert row["servei"] == "Total conjunt"
    assert row["cas_avaluable_marge_central"]
    assert row["residus_calibratge_disponibles"] >= 12
    assert row["procedencia_calibratge"].startswith("Errors rolling-origin")
    assert "no és una estimació robusta" in row["limitacio_mostra_reservada"]


def test_marge_empiric_sota_prediccio_es_conservat_i_prudent_no_baixa_de_central():
    summary = pd.Series({
        "P10_residu_eur": -8.0, "P25_residu_eur": -6.0,
        "P75_residu_eur": -3.0, "P90_residu_eur": -2.0,
        "marge_central_operativa": True, "marge_ampli_operativa": True,
        "estat_variabilitat": "variabilitat_observada", "residus_disponibles": 25,
    })
    bounds = aplicar_marge(10.0, summary)
    assert bounds["P10_residu_eur"] == -8.0
    assert bounds["superior_central_inferior_a_prediccio"]
    assert bounds["marge_ampli_totalment_sota_prediccio"]
    assert bounds["referencia_prudent_eur"] == 10.0

