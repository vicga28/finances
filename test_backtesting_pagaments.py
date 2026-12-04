import pandas as pd
import pytest

from normalitzacio_moviments import SERVEIS_CANONICS
from backtesting_pagaments import (
    CONFIGURACIO_MODELS_RESERVATS,
    MESOS_VALIDACIO_RESERVADA,
    _metrics,
    _paired_table,
    backtest_pagaments,
    construir_comparacio_compacta,
    filtrar_detall_backtesting,
    generar_origenes_potencials,
    validar_mostra_reservada,
)
from prediccio_pagaments import MODEL_FREQ_RECENT, MODEL_MEDIANA_3, MODEL_MENSUAL, predecir_pagaments


def _historic(*, all_zero=False, sparse=False, step_amount=False):
    reference = pd.Timestamp("2026-12-04")
    months = pd.date_range("2022-01-01", "2026-12-01", freq="MS")
    rows = []
    for service in SERVEIS_CANONICS:
        for month in months:
            period = "transicio_2022_2023_06" if month < pd.Timestamp("2023-07-01") else "prioritari_des_de_2023_07"
            status = "complet" if month <= pd.Timestamp("2026-10-01") else "provisional" if month.month == 11 else "parcial"
            if status != "complet":
                occurred = pd.NA
                amount = None
            elif all_zero:
                occurred, amount = False, 0.0
            elif sparse:
                occurred = month >= pd.Timestamp("2026-07-01") and month <= pd.Timestamp("2026-10-01")
                amount = 25.0 if occurred else 0.0
            else:
                occurred = True
                amount = (100.0 if month >= pd.Timestamp("2024-12-01") else 10.0) if step_amount else 20.0
            rows.append({
                "servei": service,
                "any": month.year,
                "mes": month.month,
                "mes_clau": month.strftime("%Y-%m"),
                "periode_historic": period,
                "estat_completesa": status,
                "import_sortides_observades_eur": amount,
                "import_entrades_observades_eur": 0.0 if status == "complet" else None,
                "despesa_neta_observada_eur": amount,
                "ocurrencia_pagament": occurred,
                "incidencies_import": 0,
                "incidencies_classificacio": 0,
                "moviments_sentit_no_determinat": 0,
            })
    return {
        "data_referencia": reference,
        "retard_mesos_complets": 1,
        "mes_complet_mes_recent": pd.Timestamp("2026-10-01"),
        "historic_mensual": pd.DataFrame(rows),
    }


def _run(history=None, origins=("2025-01-04", "2025-04-04", "2025-07-04", "2025-10-04", "2026-01-04", "2026-04-04", "2026-07-04"), **kwargs):
    return backtest_pagaments(
        history or _historic(),
        dates_origen=origins,
        minim_casos_metriques=2,
        **kwargs,
    )


def _historics_reservats():
    result = {}
    for delay in (0, 1):
        history = _historic()
        history["retard_mesos_complets"] = delay
        frame = history["historic_mensual"]
        months = pd.to_datetime(frame["mes_clau"] + "-01")
        odd = months.dt.month.mod(2).eq(1)
        for service, occurred in (("Aigua", odd), ("Gas", ~odd)):
            mask = frame["servei"].eq(service)
            values = occurred.loc[mask].to_numpy()
            frame.loc[mask, "ocurrencia_pagament"] = values
            frame.loc[mask, "import_sortides_observades_eur"] = [20.0 if value else 0.0 for value in values]
        result[delay] = history
    return result


@pytest.fixture(scope="module")
def _validacio_reservada():
    return validar_mostra_reservada(_historics_reservats())


def test_rolling_origin_aplica_retard_i_separa_horitzo_de_distancia():
    result = _run(origins=("2025-01-04",), horitzons=(1,))
    rows = result["prediccions_detallades"]
    assert rows["mes_objectiu"].eq(pd.Timestamp("2025-02-01")).all()
    assert rows["horitzo_referencia_meses"].eq(1).all()
    # Amb retard 1, el novembre anterior és l'últim mes complet; febrer
    # és a tres mesos de distància, tot i ser horitzó 1.
    assert rows["distancia_darrer_mes_complet_meses"].eq(3).all()
    assert rows["periode_entrenament"].eq("prioritari_des_de_2023_07").all()


def test_no_hi_ha_filtracio_futura_i_cada_origen_reentrena():
    history = _historic(step_amount=True)
    baseline = _run(history, origins=("2024-12-04", "2025-03-04"), horitzons=(1,))
    altered = history["historic_mensual"].copy(deep=True)
    altered.loc[altered["mes_clau"].ge("2025-02"), "import_sortides_observades_eur"] = 99999.0
    alternative = {**history, "historic_mensual": altered}
    rerun = _run(alternative, origins=("2024-12-04", "2025-03-04"), horitzons=(1,))
    key = ["data_origen", "servei", "model_ocurrencia", "model_import", "import_condicional_prediccio_eur"]
    left = baseline["prediccions_detallades"].query("model_ocurrencia == @MODEL_FREQ_RECENT and model_import == @MODEL_MEDIANA_3")[key].reset_index(drop=True)
    right = rerun["prediccions_detallades"].query("model_ocurrencia == @MODEL_FREQ_RECENT and model_import == @MODEL_MEDIANA_3")[key].reset_index(drop=True)
    pd.testing.assert_frame_equal(left, right)
    original = history["historic_mensual"].copy(deep=True)
    _run(history, origins=("2025-01-04",), horitzons=(1,))
    pd.testing.assert_frame_equal(history["historic_mensual"], original)
    medians = baseline["prediccions_detallades"].query(
        "servei == 'Aigua' and model_ocurrencia == @MODEL_FREQ_RECENT and model_import == @MODEL_MEDIANA_3"
    ).set_index("data_origen")["import_condicional_prediccio_eur"]
    assert medians.loc[pd.Timestamp("2024-12-04")] == pytest.approx(10)
    assert medians.loc[pd.Timestamp("2025-03-04")] == pytest.approx(100)


def test_reentrenament_amb_i_sense_transicio_i_wapE_zero():
    zero = _run(_historic(all_zero=True), origins=("2025-10-04",), horitzons=(1,), incloure_transicio=(False, True))
    assert set(zero["prediccions_detallades"]["periode_entrenament"]) == {
        "prioritari_des_de_2023_07", "transicio_i_prioritari"
    }
    combined = zero["metriques_combinacio"]
    weighted = combined.loc[combined["metrica"].eq("ponderat_per_probabilitat")]
    assert weighted["mae"].dropna().eq(0).all()
    assert weighted.loc[weighted["n_prediccions_valides"].gt(0), "wape"].isna().all()


def test_probabilitat_mig_i_empats_no_es_classifiquen_arbitrariament():
    history = _historic()
    frame = history["historic_mensual"]
    mask = frame["servei"].eq("Aigua") & frame["mes_clau"].between("2024-11", "2025-10")
    months = pd.to_datetime(frame.loc[mask, "mes_clau"])
    occurred = months.dt.month.isin([1, 3, 5, 7, 9, 11])
    frame.loc[mask, "ocurrencia_pagament"] = occurred.to_numpy()
    frame.loc[mask, "import_sortides_observades_eur"] = occurred.map(lambda value: 20.0 if value else 0.0).to_numpy()
    result = _run(history, origins=("2025-12-04",), horitzons=(1,))
    row = result["prediccions_detallades"].query(
        "servei == 'Aigua' and model_ocurrencia == @MODEL_FREQ_RECENT and model_import == @MODEL_MEDIANA_3"
    ).iloc[0]
    assert row["probabilitat_ocurrencia"] == pytest.approx(0.5)
    assert pd.isna(row["ocurrencia_prevista"])
    metric = result["metriques_ocurrencia"].query(
        "servei == 'Aigua' and model_ocurrencia == @MODEL_FREQ_RECENT"
    ).iloc[0]
    assert metric["n_prediccions_disponibles"] == 1
    assert metric["n_classificables"] == 0
    assert pd.notna(metric["brier_score"])


def test_prediccions_insuficients_cobertura_i_mostra_aparellada():
    sparse = _run(_historic(sparse=True), origins=("2026-08-04",), horitzons=(1,))
    metrics = sparse["metriques_import_condicional"]
    medians = metrics.loc[metrics["model_import"].eq(MODEL_MEDIANA_3)]
    assert not medians.empty
    assert medians["n_prediccions_disponibles"].eq(0).all()
    assert medians["cobertura_prediccio"].eq(0).all()
    preliminary = sparse["candidats_preliminars"]
    if not preliminary.empty and preliminary["candidat_preliminar"].any():
        selected = preliminary.loc[preliminary["candidat_preliminar"]]
        assert selected["n_prediccions_disponibles"].eq(
            selected["n_casos_potencialment_avaluables"]
        ).all()
    paired = _run(origins=("2025-01-04", "2025-04-04"), horitzons=(1,))
    assert not paired["metriques_aparellades"].empty
    assert paired["metriques_aparellades"]["n_mostra_comuna"].ge(1).all()


def test_errors_acumulats_només_inclouen_horitzons_complets():
    result = _run(origins=("2025-01-04", "2026-07-04"), horitzons=(3, 6, 12))
    cumulative = result["errors_acumulats"]
    assert {3, 6}.issubset(set(cumulative["horitzo_acumulat_meses"]))
    detail = result["errors_acumulats_detall"]
    assert not ((detail["data_origen"] == pd.Timestamp("2026-07-04")) & detail["horitzo_acumulat_meses"].eq(12)).any()
    assert cumulative["n_origens"].gt(0).all()


def test_horitzo_complet_sense_import_condicional_compte_com_potencial_no_disponible():
    history = _historic(sparse=True)
    frame = history["historic_mensual"]
    training_event = frame["servei"].eq("Aigua") & frame["mes_clau"].eq("2025-12")
    frame.loc[training_event, "ocurrencia_pagament"] = True
    frame.loc[training_event, "import_sortides_observades_eur"] = 25.0
    result = _run(
        history, origins=("2026-04-01",), horitzons=(3,),
        incloure_transicio=(False,), finestres_ocurrencia_meses=(12,),
    )
    cumulative = result["errors_acumulats"].query(
        "servei == 'Aigua' and model_ocurrencia == @MODEL_FREQ_RECENT and model_import == @MODEL_MEDIANA_3 and metrica == 'ponderat_per_probabilitat'"
    ).iloc[0]
    assert cumulative["n_horitzo_complet_avaluable"] == 1
    assert cumulative["n_prediccions_acumulades_disponibles"] == 0
    assert pd.isna(cumulative["mae_acumulat"])


def test_rebutja_origen_futur_i_horitzons_invalids():
    with pytest.raises(ValueError):
        _run(origins=("2027-01-01",), horitzons=(1,))
    with pytest.raises(ValueError):
        _run(origins=("2025-01-01",), horitzons=(0,))


def test_finestra_ocurrencia_recent_i_cohorts_global_i_recent_se_separen():
    result = _run(
        origins=("2024-12-04", "2025-12-04"),
        horitzons=(1,),
        finestres_ocurrencia_meses=(6, 12),
    )
    metrics = result["metriques_ocurrencia"]
    assert set(metrics["finestra_ocurrencia_meses"]) == {6, 12}
    assert {"global", "recent_12_mesos"}.issubset(set(metrics["cohort_avaluacio"]))


def test_finestra_mensual_de_sis_meses_es_no_aplicable_i_dotze_es_avaluable():
    result = _run(
        origins=("2025-01-04", "2025-04-04", "2025-07-04"),
        horitzons=(1,), finestres_ocurrencia_meses=(6, 12),
    )
    detail = result["prediccions_detallades"]
    monthly = detail.loc[detail["model_ocurrencia"].eq(MODEL_MENSUAL)]
    six = monthly.loc[monthly["finestra_ocurrencia_meses"].eq(6)]
    twelve = monthly.loc[monthly["finestra_ocurrencia_meses"].eq(12)]
    assert not six.empty and six["estat_suficiencia_ocurrencia"].eq("observacions_insuficients").all()
    assert six["probabilitat_ocurrencia"].isna().all()
    assert twelve["probabilitat_ocurrencia"].notna().any()
    assert result["minim_observacions_mensual"] == 8


def test_metrices_ignoren_prediccions_no_finites_i_no_fan_mape():
    metrics = _metrics(pd.Series([10.0, 0.0]), pd.Series([float("inf"), 0.0]))
    assert metrics["n_prediccions_valides"] == 1
    assert metrics["mae"] == pytest.approx(0.0)
    assert metrics["wape"] is None


def test_origenes_mensuals_es_deriven_de_minims_i_horitzo():
    history = _historic()
    result = generar_origenes_potencials(
        history, data_objectiu_final="2026-02-28", horitzons=(1, 3, 6, 12)
    )
    assert result["primer_origen"] == pd.Timestamp("2024-04-01")
    assert result["inici_mostra_prioritaria"] == pd.Timestamp("2023-07-01")
    assert result["n_origenes_per_horitzo"] == {1: 22, 3: 20, 6: 17, 12: 11}
    assert result["origenes_per_horitzo"][12][-1] == pd.Timestamp("2025-02-01")

    # Els recomptes observats (23/21/18/12) corresponen exactament al selector
    # de retard zero, no a la política predeterminada d'un mes.
    zero_delay = dict(history, retard_mesos_complets=0)
    zero_result = generar_origenes_potencials(
        zero_delay, data_objectiu_final="2026-02-28", horitzons=(1, 3, 6, 12)
    )
    assert zero_result["primer_origen"] == pd.Timestamp("2024-03-01")
    assert zero_result["n_origenes_per_horitzo"] == {1: 23, 3: 21, 6: 18, 12: 12}


def test_origen_març_no_compleix_vuit_mesos_amb_retard_un_i_abril_si():
    history = _historic()
    march = predecir_pagaments(
        history, data_referencia="2024-03-01", horitzo_meses=1,
        finestra_ocurrencia_meses=12,
    )
    april = predecir_pagaments(
        history, data_referencia="2024-04-01", horitzo_meses=1,
        finestra_ocurrencia_meses=12,
    )
    march_training = march["observacions_entrenament"].query("servei == 'Aigua'")
    april_training = april["observacions_entrenament"].query("servei == 'Aigua'")
    assert march["ultim_mes_complet"] == pd.Timestamp("2024-01-01")
    assert march_training["mes_clau"].tolist() == [
        "2023-07", "2023-08", "2023-09", "2023-10", "2023-11", "2023-12", "2024-01"
    ]
    assert len(march_training) == 7
    assert april["ultim_mes_complet"] == pd.Timestamp("2024-02-01")
    assert len(april_training) == 8


def test_comparacio_compacta_reutilitza_metrics_sense_declarar_guanyador():
    result = _run(
        origins=("2025-01-04", "2025-04-04", "2025-07-04", "2025-10-04"),
        horitzons=(1, 3, 6, 12), finestres_ocurrencia_meses=(6, 12),
    )
    compact = construir_comparacio_compacta(result)
    assert not compact.empty
    assert {
        "servei", "model_ocurrencia", "model_import", "finestra_ocurrencia_meses",
        "horitzo_puntual_meses", "casos_potencials", "casos_valids", "cobertura",
        "MAE", "RMSE", "biaix", "WAPE", "MAE_recent", "resultats_aparellats",
        "MAE_acumulat_3m", "MAE_acumulat_6m", "MAE_acumulat_12m",
        "apte_candidat_complet", "estat_configuracio_ocurrencia",
    }.issubset(compact.columns)
    monthly_six = compact.loc[
        compact["model_ocurrencia"].eq(MODEL_MENSUAL)
        & compact["finestra_ocurrencia_meses"].eq(6)
    ]
    assert monthly_six["estat_configuracio_ocurrencia"].str.startswith("no aplicable").all()
    assert not result["candidats_preliminars"]["candidat_preliminar"].any()


def test_mostra_desenvolupament_exclou_objectius_reservats_i_usa_horitzo_puntual():
    result = _run(
        origins=("2025-01-01", "2025-10-01", "2026-01-01"),
        horitzons=(1, 3, 6, 12),
        data_avaluacio="2026-02-28",
    )
    metrics = result["metriques_combinacio"]
    assert metrics["mes_objectiu_fi"].max() <= pd.Timestamp("2026-02-01")
    assert set(metrics["horitzo_puntual_meses"].dropna().astype(int)).issubset({1, 3, 6, 12})
    detail = result["prediccions_detallades"]
    assert detail["mes_objectiu"].max() <= pd.Timestamp("2026-02-01")
    keys = ["data_origen", "mes_objectiu", "servei", "model_ocurrencia", "model_import", "periode_entrenament", "finestra_ocurrencia_meses"]
    assert not detail.duplicated(keys).any()
    # El cas d'avaluació a tres mesos conté el tercer mes, no els tres leads.
    point3 = metrics.loc[
        metrics["horitzo_puntual_meses"].eq(3)
        & metrics["metrica"].eq("ponderat_per_probabilitat")
    ]
    assert point3["n_casos_potencialment_avaluables"].eq(2).all()


def test_mostres_aparellades_usa_exactament_les_claus_temporals_comunes():
    frame = pd.DataFrame([
        {"model": "A", "data_origen": pd.Timestamp("2025-01-01"), "mes_objectiu": pd.Timestamp("2025-02-01"), "real": 10.0, "pred": 12.0},
        {"model": "A", "data_origen": pd.Timestamp("2025-02-01"), "mes_objectiu": pd.Timestamp("2025-03-01"), "real": 20.0, "pred": 21.0},
        {"model": "B", "data_origen": pd.Timestamp("2025-01-01"), "mes_objectiu": pd.Timestamp("2025-02-01"), "real": 10.0, "pred": 8.0},
    ])
    paired = _paired_table(
        frame.assign(metric="x"), base_columns=["metric"], model_column="model", actual_col="real",
        predicted_col="pred", metric_name="test",
    ).iloc[0]
    assert paired["n_mostra_comuna"] == 1
    assert paired["mae_esquerra"] == pytest.approx(2.0)
    assert paired["mae_dreta"] == pytest.approx(2.0)


def test_filtrar_detall_no_modifica_la_mostra_original():
    source = _run(origins=("2025-01-01",), horitzons=(1,))["prediccions_detallades"]
    original = source.copy(deep=True)
    selected = filtrar_detall_backtesting(
        source, serveis=("Aigua",), horitzo_puntual=(1, 3), finestra_ocurrencia=(6, 12)
    )
    assert selected["servei"].eq("Aigua").all()
    assert set(selected["horitzo_referencia_meses"]).issubset({1, 3})
    pd.testing.assert_frame_equal(source, original)


def test_validacio_reservada_separa_mostra_i_configuracio_fixada(_validacio_reservada):
    result = _validacio_reservada
    detail = result["detall_mensual"]
    assert set(detail["mes_objectiu"].unique()) == set(MESOS_VALIDACIO_RESERVADA)
    monthly = detail.loc[detail["tipus_validacio"].eq("reentrenament_mensual")]
    planning = detail.loc[detail["tipus_validacio"].eq("origen_fix_abril_2026")]
    assert set(monthly["data_origen"].unique()) == set(pd.date_range("2026-04-01", "2026-09-01", freq="MS"))
    assert planning["data_origen"].eq(pd.Timestamp("2026-04-01")).all()
    assert (detail["ultim_mes_complet_entrenament"] < detail["mes_objectiu"]).all()
    configured = result["configuracio_models"].set_index("servei")
    for service, model in CONFIGURACIO_MODELS_RESERVATS.items():
        assert configured.loc[service, "model_ocurrencia"] == model["model_ocurrencia"]
        assert configured.loc[service, "model_import"] == model["model_import"]
        rows = detail.loc[detail["servei"].eq(service)]
        assert rows["model_ocurrencia"].eq(model["model_ocurrencia"]).all()
        assert rows["model_import"].eq(model["model_import"]).all()
    assert set(result["resum_validacio_mensual"]["retard_mesos_complets"]) == {0, 1}
    assert set(result["resum_acumulat_planificacio"]["horitzo_acumulat_meses"]) == {3, 6}


def test_validacio_aplica_cutoffs_diferents_per_retard(_validacio_reservada):
    detail = _validacio_reservada["detall_mensual"]
    april = detail.loc[
        detail["tipus_validacio"].eq("reentrenament_mensual")
        & detail["data_origen"].eq(pd.Timestamp("2026-04-01"))
    ]
    assert april.loc[april["retard_mesos_complets"].eq(0), "ultim_mes_complet_entrenament"].eq(pd.Timestamp("2026-03-01")).all()
    assert april.loc[april["retard_mesos_complets"].eq(1), "ultim_mes_complet_entrenament"].eq(pd.Timestamp("2026-02-01")).all()


def test_prediccio_fixa_no_es_reentrena_i_no_usa_resultats_futurs(_validacio_reservada):
    baseline = _validacio_reservada["detall_mensual"]
    altered_histories = _historics_reservats()
    for history in altered_histories.values():
        frame = history["historic_mensual"]
        future = frame["mes_clau"].between("2026-05", "2026-10")
        frame.loc[future, "import_sortides_observades_eur"] = 9876.0
        frame.loc[future, "ocurrencia_pagament"] = True
    altered = validar_mostra_reservada(altered_histories)["detall_mensual"]
    forecast_columns = [
        "import_condicional_previst_eur", "import_ponderat_previst_eur",
        "import_calendari_probable_previst_eur", "ocurrencia_prevista",
    ]
    relevant = (
        baseline["tipus_validacio"].eq("origen_fix_abril_2026")
        | (
            baseline["tipus_validacio"].eq("reentrenament_mensual")
            & baseline["data_origen"].eq(pd.Timestamp("2026-04-01"))
        )
    )
    keys = ["tipus_validacio", "retard_mesos_complets", "data_origen", "mes_objectiu", "servei"]
    left = baseline.loc[relevant].sort_values(keys).reset_index(drop=True)
    right = altered.loc[relevant].sort_values(keys).reset_index(drop=True)
    pd.testing.assert_frame_equal(
        left[keys + forecast_columns], right[keys + forecast_columns], check_dtype=False
    )
    fixed = right.loc[right["tipus_validacio"].eq("origen_fix_abril_2026")]
    assert fixed.groupby(["retard_mesos_complets", "servei"])["data_origen"].nunique().eq(1).all()


def test_import_absent_no_es_confon_amb_zero(_validacio_reservada):
    histories = _historics_reservats()
    frame = histories[0]["historic_mensual"]
    absent = frame["servei"].eq("Aigua") & frame["mes_clau"].eq("2026-05")
    frame.loc[absent, "estat_completesa"] = "provisional"
    frame.loc[absent, "import_sortides_observades_eur"] = None
    frame.loc[absent, "ocurrencia_pagament"] = pd.NA
    zero = frame["servei"].eq("Aigua") & frame["mes_clau"].eq("2026-06")
    frame.loc[zero, "import_sortides_observades_eur"] = 0.0
    frame.loc[zero, "ocurrencia_pagament"] = False
    detail = validar_mostra_reservada(histories)["detall_mensual"]
    may = detail.loc[
        detail["tipus_validacio"].eq("reentrenament_mensual")
        & detail["retard_mesos_complets"].eq(0)
        & detail["servei"].eq("Aigua")
        & detail["mes_objectiu"].eq(pd.Timestamp("2026-05-01"))
    ].iloc[0]
    june = detail.loc[
        detail["tipus_validacio"].eq("reentrenament_mensual")
        & detail["retard_mesos_complets"].eq(0)
        & detail["servei"].eq("Aigua")
        & detail["mes_objectiu"].eq(pd.Timestamp("2026-06-01"))
    ].iloc[0]
    assert pd.isna(may["import_real_sortides_eur"])
    assert not may["estat_actual_complet"]
    assert june["import_real_sortides_eur"] == 0.0
    assert june["estat_actual_complet"]


def test_totals_conjunts_sumen_models_independents_i_comparacio_es_aparellada(_validacio_reservada):
    result = _validacio_reservada
    detail = result["detall_mensual"]
    joint = result["despesa_conjunta_i_retards"]
    key = (
        joint["tipus_resultat"].eq("despesa_conjunta_mensual")
        & joint["tipus_validacio"].eq("reentrenament_mensual")
        & joint["retard_mesos_complets"].eq(0)
        & joint["mes_objectiu"].eq(pd.Timestamp("2026-05-01"))
        & joint["tipus_import"].eq("ponderat")
    )
    row = joint.loc[key].iloc[0]
    components = detail.loc[
        detail["tipus_validacio"].eq("reentrenament_mensual")
        & detail["retard_mesos_complets"].eq(0)
        & detail["mes_objectiu"].eq(pd.Timestamp("2026-05-01"))
    ]
    assert len(components) == 4
    assert row["despesa_prevista_eur"] == pytest.approx(components["import_ponderat_previst_eur"].sum())
    paired = joint.loc[joint["tipus_resultat"].eq("comparacio_retards_aparellada")]
    assert not paired.empty
    assert paired["casos_comuns"].gt(0).any()
    assert "Tots els serveis" in set(paired["servei"])
    accumulated = result["resum_acumulat_planificacio"].loc[
        result["resum_acumulat_planificacio"]["servei"].eq("Tots els serveis")
        & result["resum_acumulat_planificacio"]["retard_mesos_complets"].eq(0)
        & result["resum_acumulat_planificacio"]["tipus_import"].eq("ponderat")
        & result["resum_acumulat_planificacio"]["horitzo_acumulat_meses"].eq(3)
    ].iloc[0]
    fixed = detail.loc[
        detail["tipus_validacio"].eq("origen_fix_abril_2026")
        & detail["retard_mesos_complets"].eq(0)
        & detail["mes_objectiu"].isin(MESOS_VALIDACIO_RESERVADA[:3])
    ]
    assert accumulated["despesa_prevista_acumulada_eur"] == pytest.approx(
        fixed["import_ponderat_previst_eur"].sum()
    )


def test_no_calcula_total_conjunt_si_falta_una_prediccio():
    from backtesting_pagaments import _resum_acumulat_planificacio, _resum_despesa_conjunta

    rows = []
    for index, service in enumerate(CONFIGURACIO_MODELS_RESERVATS):
        rows.append({
            "tipus_validacio": "reentrenament_mensual",
            "retard_mesos_complets": 0,
            "mes_objectiu": pd.Timestamp("2026-05-01"),
            "servei": service,
            "import_real_sortides_eur": 10.0,
            "import_ponderat_previst_eur": None if index == 3 else 10.0,
            "import_calendari_probable_previst_eur": 10.0,
        })
    joint = _resum_despesa_conjunta(pd.DataFrame(rows))
    weighted = joint.loc[
        joint["tipus_resultat"].eq("despesa_conjunta_mensual")
        & joint["tipus_import"].eq("ponderat")
    ].iloc[0]
    assert weighted["serveis_amb_prediccio_i_real_valids"] == 3
    assert weighted["despesa_prevista_eur"] is None or pd.isna(weighted["despesa_prevista_eur"])

    accumulated_rows = []
    for service_index, service in enumerate(CONFIGURACIO_MODELS_RESERVATS):
        for month_index, month in enumerate(MESOS_VALIDACIO_RESERVADA):
            accumulated_rows.append({
                "servei": service,
                "retard_mesos_complets": 0,
                "mes_objectiu": month,
                "estat_actual_complet": True,
                "import_real_sortides_eur": 10.0,
                "import_ponderat_previst_eur": None if service_index == 3 and month_index == 1 else 10.0,
                "import_calendari_probable_previst_eur": 10.0,
            })
    accumulated = _resum_acumulat_planificacio(pd.DataFrame(accumulated_rows))
    combined_three = accumulated.loc[
        accumulated["servei"].eq("Tots els serveis")
        & accumulated["tipus_import"].eq("ponderat")
        & accumulated["horitzo_acumulat_meses"].eq(3)
    ].iloc[0]
    assert pd.isna(combined_three["despesa_prevista_acumulada_eur"])

