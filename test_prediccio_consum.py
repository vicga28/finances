"""Regressions de granularitat servei en backtesting i estacionalitat."""

import pandas as pd
import pytest

from normalitzacio import (
    construir_historic_mensual_df,
    construir_estacionalitat_df,
    construir_solidesa_estacional_df,
)
from prediccio_consum import (
    construir_base_prediccio_consum,
    executar_backtesting_consum,
)


@pytest.fixture
def historic_dos_serveis():
    """Cinc anys de dos serveis per exercitar backtesting estacional."""
    files = []
    mesos = pd.date_range("2020-01-01", "2024-12-01", freq="MS")
    for servei, kwh_dia in [
        ("Electricitat habitatge", 10.0),
        ("Electricitat local", 20.0),
    ]:
        for i, inici in enumerate(mesos):
            fi = inici + pd.offsets.MonthBegin(1)
            dies = (fi - inici).days
            files.append({
                "factura_id": f"{servei}-{i}",
                "numero_factura": f"{servei}-{i}",
                "companyia_normalitzada": "Endesa",
                "servei": servei,
                "data_inici": inici,
                "data_fi": fi,
                # La factura queda disponible a l'inici del mes següent.
                "data_emissio": fi,
                "dies_historic": dies,
                "consum_kwh_normalitzat": kwh_dia * dies,
                "consum_m3_normalitzat": None,
                "apte_historic_consum": True,
            })
    return pd.DataFrame(files)


def test_backtesting_mante_detall_i_metricques_separades_per_servei(
    historic_dos_serveis,
):
    base = construir_base_prediccio_consum(historic_dos_serveis)
    detall, resum = executar_backtesting_consum(base)

    serveis = {"Electricitat habitatge", "Electricitat local"}
    assert set(base["servei"]) == serveis
    assert set(detall["servei"]) == serveis
    assert set(resum["servei"]) == serveis

    reals = detall.groupby("servei")["consum_real"].mean()
    assert reals["Electricitat local"] == pytest.approx(
        2 * reals["Electricitat habitatge"]
    )

    prediccions_per_servei = detall.groupby("servei")["mes"].nunique()
    assert prediccions_per_servei.nunique() == 1
    assert resum.groupby("servei")["model"].nunique().eq(2).all()
    assert resum.groupby("servei")["prediccions"].sum().nunique() == 1


def test_resums_estacionals_no_combinen_serveis(historic_dos_serveis):
    mensual, resum_estacional = construir_estacionalitat_df(
        historic_dos_serveis
    )
    solidesa = construir_solidesa_estacional_df(mensual)

    serveis = {"Electricitat habitatge", "Electricitat local"}
    assert set(mensual["servei"]) == serveis
    assert set(resum_estacional["servei"]) == serveis
    assert set(solidesa["servei"]) == serveis

    gener = resum_estacional.loc[resum_estacional["mes_num"].eq(1)]
    mitjanes = gener.set_index("servei")["mitjana_diaria"]
    assert mitjanes["Electricitat habitatge"] == pytest.approx(10.0)
    assert mitjanes["Electricitat local"] == pytest.approx(20.0)
    assert len(gener) == 2

    solidesa_gener = solidesa.loc[solidesa["mes_num"].eq(1)]
    assert len(solidesa_gener) == 2
    assert solidesa_gener.set_index("servei")["mitjana_consum_dia"].to_dict() == {
        "Electricitat habitatge": pytest.approx(10.0),
        "Electricitat local": pytest.approx(20.0),
    }


def test_backtesting_no_avalua_el_real_duna_serie_no_apta():
    mes_objectiu = pd.Timestamp("2024-12-01")
    mesos_historics = pd.date_range("2024-09-01", "2024-11-01", freq="MS")
    files = []

    for servei, consum_dia in [
        ("Servei apte", 10.0),
        ("Servei no apte", 20.0),
    ]:
        for mes in mesos_historics:
            files.append({
                "companyia": "Endesa",
                "servei": servei,
                "unitat": "kwh",
                "mes": mes,
                "mes_apte": True,
                "cobertura": 1.0,
                "data_disponible": mes + pd.offsets.MonthBegin(1),
                "consum_dia": consum_dia,
                "consum_mes_equivalent": consum_dia * mes.days_in_month,
            })

    files.extend([
        {
            "companyia": "Endesa",
            "servei": "Servei apte",
            "unitat": "kwh",
            "mes": mes_objectiu,
            "mes_apte": True,
            "cobertura": 1.0,
            "data_disponible": pd.Timestamp("2025-01-01"),
            "consum_dia": 10.0,
            "consum_mes_equivalent": 310.0,
        },
        {
            "companyia": "Endesa",
            "servei": "Servei no apte",
            "unitat": "kwh",
            "mes": mes_objectiu,
            "mes_apte": False,
            "cobertura": 0.8,
            "data_disponible": pd.Timestamp("2025-01-01"),
            "consum_dia": 20.0,
            # El valor existeix, perÃ² no Ã©s un real vÃ lid per al backtest.
            "consum_mes_equivalent": 620.0,
        },
    ])

    detall, resum = executar_backtesting_consum(
        pd.DataFrame(files),
        data_inici=mes_objectiu,
        data_fi=mes_objectiu,
    )

    detall_objectiu = detall.loc[detall["mes"].eq(mes_objectiu)]
    assert set(detall_objectiu["servei"]) == {"Servei apte"}
    assert detall_objectiu["consum_real"].eq(310.0).all()
    assert set(resum["servei"]) == {"Servei apte"}


def _base_backtest_amb_disponibilitat_variable():
    files = []
    historial_comu = [
        ("2020-01-01", 10.0),
        ("2021-01-01", 20.0),
        ("2021-09-01", 10.0),
        ("2021-10-01", 20.0),
        ("2021-11-01", 30.0),
    ]
    serveis = [
        ("Servei A", [], 25.0, 0.0),
        ("Servei B", [("2019-01-01", 5.0)], 15.0, 30.0),
    ]

    for servei, historial_extra, consum_gener_2022_dia, consum_gener_2023_dia in serveis:
        historial = historial_extra + historial_comu
        for data, consum_dia in historial:
            mes = pd.Timestamp(data)
            files.append({
                "companyia": "Endesa",
                "servei": servei,
                "unitat": "kwh",
                "mes": mes,
                "mes_apte": True,
                "cobertura": 1.0,
                "data_disponible": mes + pd.offsets.MonthBegin(1),
                "consum_dia": consum_dia,
                "consum_mes_equivalent": consum_dia * mes.days_in_month,
            })

        for data, consum_dia in [
            ("2022-01-01", consum_gener_2022_dia),
            ("2023-01-01", consum_gener_2023_dia),
        ]:
            mes = pd.Timestamp(data)
            files.append({
                "companyia": "Endesa",
                "servei": servei,
                "unitat": "kwh",
                "mes": mes,
                "mes_apte": True,
                "cobertura": 1.0,
                "data_disponible": mes + pd.offsets.MonthBegin(1),
                "consum_dia": consum_dia,
                "consum_mes_equivalent": consum_dia * mes.days_in_month,
            })

    return pd.DataFrame(files)


def _fila_resum_model(resum, servei, model):
    fila = resum.loc[
        resum["servei"].eq(servei) & resum["model"].eq(model)
    ]
    assert len(fila) == 1
    return fila.iloc[0]


def test_backtesting_calcula_metricques_individuals_i_aparellades():
    base = _base_backtest_amb_disponibilitat_variable()
    _, resum = executar_backtesting_consum(
        base,
        data_inici="2022-01-01",
        data_fi="2023-01-01",
    )

    recent_a = _fila_resum_model(resum, "Servei A", "nivell_recent")
    seasonal_a = _fila_resum_model(
        resum, "Servei A", "estacional_mateix_mes"
    )
    assert recent_a["prediccions"] == 2
    assert recent_a["error_absolut_mitja"] == pytest.approx(465.0)
    assert recent_a["rmse"] == pytest.approx((312325.0) ** 0.5)
    assert recent_a["biaix"] == pytest.approx(310.0)
    assert recent_a["prediccions_mape"] == 1
    assert recent_a["error_percentual_absolut_mitja"] == pytest.approx(20.0)
    assert seasonal_a["prediccions"] == 1
    assert seasonal_a["error_absolut_mitja"] == pytest.approx(620.0)
    assert seasonal_a["rmse"] == pytest.approx(620.0)
    assert seasonal_a["biaix"] == pytest.approx(620.0)

    # Servei A: només gener de 2023 és comú; errors recents +775 i estacionals +620.
    assert recent_a["prediccions_aparellades"] == 1
    assert recent_a["error_absolut_mitja_aparellat"] == pytest.approx(775.0)
    assert recent_a["rmse_aparellat"] == pytest.approx(775.0)
    assert recent_a["biaix_aparellat"] == pytest.approx(775.0)
    assert seasonal_a["prediccions_aparellades"] == 1
    assert seasonal_a["error_absolut_mitja_aparellat"] == pytest.approx(620.0)
    assert seasonal_a["rmse_aparellat"] == pytest.approx(620.0)
    assert seasonal_a["biaix_aparellat"] == pytest.approx(620.0)

    recent_b = _fila_resum_model(resum, "Servei B", "nivell_recent")
    seasonal_b = _fila_resum_model(
        resum, "Servei B", "estacional_mateix_mes"
    )
    assert recent_b["prediccions"] == 2
    assert recent_b["error_absolut_mitja"] == pytest.approx(232.5)
    assert recent_b["rmse"] == pytest.approx((60062.5) ** 0.5)
    assert recent_b["biaix"] == pytest.approx(-77.5)
    assert seasonal_b["prediccions"] == 2
    assert seasonal_b["error_absolut_mitja"] == pytest.approx(348.75)
    assert seasonal_b["rmse"] == pytest.approx((159165.625) ** 0.5)
    assert seasonal_b["biaix"] == pytest.approx(-348.75)
    assert recent_b["prediccions_aparellades"] == 2
    assert seasonal_b["prediccions_aparellades"] == 2
    assert recent_b["prediccions_mape_aparellades"] == 2
    assert recent_b["error_percentual_absolut_mitja_aparellat"] == pytest.approx(
        100 / 3
    )

    # Servei B: recents [+155, -310], estacionals [-155, -542.5].
    assert recent_b["error_absolut_mitja_aparellat"] == pytest.approx(232.5)
    assert recent_b["rmse_aparellat"] == pytest.approx((60062.5) ** 0.5)
    assert recent_b["biaix_aparellat"] == pytest.approx(-77.5)
    assert seasonal_b["error_absolut_mitja_aparellat"] == pytest.approx(348.75)
    assert seasonal_b["rmse_aparellat"] == pytest.approx((159165.625) ** 0.5)
    assert seasonal_b["biaix_aparellat"] == pytest.approx(-348.75)


def test_backtesting_reals_zero_compten_a_mae_rmse_i_biaix_pero_no_a_mape():
    base = _base_backtest_amb_disponibilitat_variable()
    detall, resum = executar_backtesting_consum(
        base,
        data_inici="2022-01-01",
        data_fi="2023-01-01",
    )

    zero = detall.loc[
        detall["servei"].eq("Servei A")
        & detall["mes"].eq(pd.Timestamp("2023-01-01"))
    ]
    assert len(zero) == 2
    assert zero["consum_real"].eq(0.0).all()
    assert zero["prediccio_disponible"].all()
    assert zero["error_pct"].isna().all()

    recent = _fila_resum_model(resum, "Servei A", "nivell_recent")
    seasonal = _fila_resum_model(
        resum, "Servei A", "estacional_mateix_mes"
    )
    assert recent["prediccions"] == 2
    assert recent["prediccions_mape"] == 1
    assert recent["error_absolut_mitja"] == pytest.approx(465.0)
    assert recent["rmse"] == pytest.approx((312325.0) ** 0.5)
    assert recent["biaix"] == pytest.approx(310.0)
    assert seasonal["prediccions"] == 1
    assert seasonal["prediccions_mape"] == 0
    assert seasonal["error_absolut_mitja"] == pytest.approx(620.0)
    assert seasonal["rmse"] == pytest.approx(620.0)
    assert seasonal["biaix"] == pytest.approx(620.0)
    assert pd.isna(seasonal["error_percentual_absolut_mitja"])

    # El mes zero és l'única observació aparellada: entra a MAE/RMSE/biaix, no a MAPE.
    assert recent["prediccions_aparellades"] == 1
    assert seasonal["prediccions_aparellades"] == 1
    assert recent["prediccions_mape_aparellades"] == 0
    assert seasonal["prediccions_mape_aparellades"] == 0
    assert pd.isna(recent["error_percentual_absolut_mitja_aparellat"])
    assert pd.isna(seasonal["error_percentual_absolut_mitja_aparellat"])


def test_backtesting_detall_identifica_prediccions_disponibles_i_mesos_compartits():
    base = _base_backtest_amb_disponibilitat_variable()
    detall, resum = executar_backtesting_consum(
        base,
        data_inici="2022-01-01",
        data_fi="2023-01-01",
    )

    # Gener de 2022: Servei A només té nivell_recent; Servei B té tots dos models.
    gener_2022 = detall.loc[
        detall["mes"].eq(pd.Timestamp("2022-01-01"))
    ]
    a_2022 = gener_2022.loc[gener_2022["servei"].eq("Servei A")].set_index(
        "model"
    )
    assert a_2022.loc["nivell_recent", "prediccio_disponible"]
    assert not a_2022.loc["estacional_mateix_mes", "prediccio_disponible"]
    assert not a_2022["mes_aparellat"].any()

    b_2022 = gener_2022.loc[gener_2022["servei"].eq("Servei B")]
    assert b_2022["prediccio_disponible"].all()
    assert b_2022["mes_aparellat"].all()

    # Gener de 2023: els dos models ja tenen prediccions a tots dos serveis.
    gener_2023 = detall.loc[
        detall["mes"].eq(pd.Timestamp("2023-01-01"))
    ]
    assert gener_2023["prediccio_disponible"].all()
    assert gener_2023["mes_aparellat"].all()

    resum_a = resum.loc[resum["servei"].eq("Servei A")]
    resum_b = resum.loc[resum["servei"].eq("Servei B")]
    assert resum_a["prediccions_aparellades"].eq(1).all()
    assert resum_b["prediccions_aparellades"].eq(2).all()


def _base_mes_objectiu(series):
    mes = pd.Timestamp("2024-01-01")
    files = []
    for companyia, servei, unitat, consum_real in series:
        files.append({
            "companyia": companyia,
            "servei": servei,
            "unitat": unitat,
            "mes": mes,
            "mes_apte": True,
            "cobertura": 1.0,
            "data_disponible": mes + pd.offsets.MonthBegin(1),
            "consum_dia": consum_real / mes.days_in_month,
            "consum_mes_equivalent": consum_real,
        })
    return pd.DataFrame(files)


def _base_mes_objectiu_amb_historial(series):
    base = _base_mes_objectiu([
        (companyia, servei, unitat, consum_real)
        for companyia, servei, unitat, consum_real, _ in series
    ])
    historial = []

    for companyia, servei, unitat, _, estacional_disponible in series:
        consums = [
            ("2023-09-01", 10.0),
            ("2023-10-01", 20.0),
            ("2023-11-01", 30.0),
        ]
        mesos_gener = (
            ["2021-01-01", "2022-01-01", "2023-01-01"]
            if estacional_disponible
            else ["2022-01-01", "2023-01-01"]
        )
        consums.extend(
            (mes, (i + 1) * 10.0)
            for i, mes in enumerate(mesos_gener)
        )

        for data, consum_dia in consums:
            mes = pd.Timestamp(data)
            historial.append({
                "companyia": companyia,
                "servei": servei,
                "unitat": unitat,
                "mes": mes,
                "mes_apte": True,
                "cobertura": 1.0,
                "data_disponible": mes + pd.offsets.MonthBegin(1),
                "consum_dia": consum_dia,
                "consum_mes_equivalent": consum_dia * mes.days_in_month,
            })

    return pd.concat([pd.DataFrame(historial), base], ignore_index=True)


def _controlar_prediccions(monkeypatch, prediccions_per_serie):
    def preveure_controlat(base, mes_objectiu, data_origen=None):
        files = []
        for (companyia, servei, unitat), (recent, estacional) in (
            prediccions_per_serie.items()
        ):
            files.append({
                "companyia": companyia,
                "servei": servei,
                "unitat": unitat,
                "prediccio_recent": recent,
                "prediccio_estacional": estacional,
                "observacions_entrenament": 3,
                "ultima_data_disponible": pd.Timestamp("2023-12-01"),
            })
        return pd.DataFrame(files)

    monkeypatch.setattr(
        "prediccio_consum.preveure_consum_mensual",
        preveure_controlat,
    )


def test_mesos_aparellats_no_barregen_companyies():
    base = _base_mes_objectiu_amb_historial([
        ("Endesa", "Servei compartit", "kwh", 100.0, False),
        ("Naturgy", "Servei compartit", "kwh", 200.0, True),
    ])

    detall, resum = executar_backtesting_consum(
        base,
        data_inici="2024-01-01",
        data_fi="2024-01-01",
    )
    detall_reordenat, resum_reordenat = executar_backtesting_consum(
        base.iloc[::-1].reset_index(drop=True),
        data_inici="2024-01-01",
        data_fi="2024-01-01",
    )

    assert set(detall["companyia"]) == {"Endesa", "Naturgy"}
    assert not detall.loc[
        detall["companyia"].eq("Endesa"), "mes_aparellat"
    ].any()
    assert detall.loc[
        detall["companyia"].eq("Naturgy"), "mes_aparellat"
    ].all()
    assert detall.groupby("companyia")["prediccio_disponible"].sum().to_dict() == {
        "Endesa": 1,
        "Naturgy": 2,
    }

    resum_valid = resum.loc[resum["prediccions"].gt(0)]
    claus = ["companyia", "servei", "unitat", "model"]
    assert set(map(tuple, resum_valid[claus].to_numpy())) == {
        ("Endesa", "Servei compartit", "kwh", "nivell_recent"),
        ("Naturgy", "Servei compartit", "kwh", "nivell_recent"),
        ("Naturgy", "Servei compartit", "kwh", "estacional_mateix_mes"),
    }
    comptatges = {
        (fila.companyia, fila.unitat, fila.model): (
            fila.prediccions,
            fila.prediccions_aparellades,
        )
        for fila in resum_valid.itertuples(index=False)
    }
    assert comptatges == {
        ("Endesa", "kwh", "nivell_recent"): (1, 0),
        ("Naturgy", "kwh", "nivell_recent"): (1, 1),
        ("Naturgy", "kwh", "estacional_mateix_mes"): (1, 1),
    }
    errors_mitjans = {
        (fila.companyia, fila.model): fila.error_absolut_mitja
        for fila in resum_valid.itertuples(index=False)
    }
    assert errors_mitjans == {
        ("Endesa", "nivell_recent"): pytest.approx(520.0),
        ("Naturgy", "nivell_recent"): pytest.approx(420.0),
        ("Naturgy", "estacional_mateix_mes"): pytest.approx(420.0),
    }
    claus_detall = ["companyia", "servei", "unitat", "mes", "model"]
    pd.testing.assert_frame_equal(
        detall.sort_values(claus_detall).reset_index(drop=True),
        detall_reordenat.sort_values(claus_detall).reset_index(drop=True),
        check_dtype=False,
    )
    pd.testing.assert_frame_equal(
        resum.sort_values(claus).reset_index(drop=True),
        resum_reordenat.sort_values(claus).reset_index(drop=True),
        check_dtype=False,
    )


def test_mesos_aparellats_no_barregen_unitats():
    base = _base_mes_objectiu_amb_historial([
        ("Endesa", "Servei compartit", "kwh", 100.0, False),
        ("Endesa", "Servei compartit", "m3", 200.0, True),
    ])

    detall, resum = executar_backtesting_consum(
        base,
        data_inici="2024-01-01",
        data_fi="2024-01-01",
    )
    detall_reordenat, resum_reordenat = executar_backtesting_consum(
        base.iloc[::-1].reset_index(drop=True),
        data_inici="2024-01-01",
        data_fi="2024-01-01",
    )

    assert set(detall["unitat"]) == {"kwh", "m3"}
    assert not detall.loc[
        detall["unitat"].eq("kwh"), "mes_aparellat"
    ].any()
    assert detall.loc[
        detall["unitat"].eq("m3"), "mes_aparellat"
    ].all()
    assert detall.groupby("unitat")["prediccio_disponible"].sum().to_dict() == {
        "kwh": 1,
        "m3": 2,
    }

    resum_valid = resum.loc[resum["prediccions"].gt(0)]
    claus = ["companyia", "servei", "unitat", "model"]
    assert set(map(tuple, resum_valid[claus].to_numpy())) == {
        ("Endesa", "Servei compartit", "kwh", "nivell_recent"),
        ("Endesa", "Servei compartit", "m3", "nivell_recent"),
        ("Endesa", "Servei compartit", "m3", "estacional_mateix_mes"),
    }
    comptatges = {
        (fila.companyia, fila.unitat, fila.model): (
            fila.prediccions,
            fila.prediccions_aparellades,
        )
        for fila in resum_valid.itertuples(index=False)
    }
    assert comptatges == {
        ("Endesa", "kwh", "nivell_recent"): (1, 0),
        ("Endesa", "m3", "nivell_recent"): (1, 1),
        ("Endesa", "m3", "estacional_mateix_mes"): (1, 1),
    }
    errors_mitjans = {
        (fila.unitat, fila.model): fila.error_absolut_mitja
        for fila in resum_valid.itertuples(index=False)
    }
    assert errors_mitjans == {
        ("kwh", "nivell_recent"): pytest.approx(520.0),
        ("m3", "nivell_recent"): pytest.approx(420.0),
        ("m3", "estacional_mateix_mes"): pytest.approx(420.0),
    }
    claus_detall = ["companyia", "servei", "unitat", "mes", "model"]
    pd.testing.assert_frame_equal(
        detall.sort_values(claus_detall).reset_index(drop=True),
        detall_reordenat.sort_values(claus_detall).reset_index(drop=True),
        check_dtype=False,
    )
    pd.testing.assert_frame_equal(
        resum.sort_values(claus).reset_index(drop=True),
        resum_reordenat.sort_values(claus).reset_index(drop=True),
        check_dtype=False,
    )


def test_prediccio_infinita_no_es_disponible_ni_entra_a_metricques(monkeypatch):
    base = _base_mes_objectiu([
        ("Endesa", "Servei A", "kwh", 100.0),
    ])
    _controlar_prediccions(monkeypatch, {
        ("Endesa", "Servei A", "kwh"): (float("inf"), 80.0),
    })

    detall, resum = executar_backtesting_consum(base)
    recent = detall.loc[detall["model"].eq("nivell_recent")].iloc[0]
    estacional = detall.loc[
        detall["model"].eq("estacional_mateix_mes")
    ].iloc[0]

    assert not recent["prediccio_disponible"]
    assert estacional["prediccio_disponible"]
    assert not detall["mes_aparellat"].any()

    recent_resum = resum.loc[resum["model"].eq("nivell_recent")]
    assert recent_resum.empty or (
        recent_resum["prediccions"].eq(0).all()
        and recent_resum["error_absolut_mitja"].isna().all()
        and recent_resum["rmse"].isna().all()
        and recent_resum["biaix"].isna().all()
    )
    estacional_resum = resum.loc[
        resum["model"].eq("estacional_mateix_mes")
    ].iloc[0]
    assert estacional_resum["prediccions"] == 1
    assert estacional_resum["prediccions_aparellades"] == 0


def test_error_no_finit_no_forma_parella_ni_contamina_metricques(monkeypatch):
    base = _base_mes_objectiu([
        ("Endesa", "Servei A", "kwh", 1e308),
        ("Endesa", "Servei B", "kwh", 1e308),
    ])
    _controlar_prediccions(monkeypatch, {
        ("Endesa", "Servei A", "kwh"): (-1e308, 5e307),
        ("Endesa", "Servei B", "kwh"): (5e307, 5e307),
    })

    detall, resum = executar_backtesting_consum(base)
    recent = detall.loc[
        detall["servei"].eq("Servei A")
        & detall["model"].eq("nivell_recent")
    ].iloc[0]
    estacional = detall.loc[
        detall["servei"].eq("Servei A")
        & detall["model"].eq("estacional_mateix_mes")
    ].iloc[0]

    assert recent["prediccio_disponible"]
    assert pd.isna(recent["error"])
    assert pd.isna(recent["error_absolut"])
    assert pd.isna(recent["error_pct"])
    assert not detall.loc[
        detall["servei"].eq("Servei A"), "mes_aparellat"
    ].any()
    assert estacional["prediccio_disponible"]
    assert estacional["error"] == pytest.approx(-5e307)

    recent_resum = resum.loc[
        resum["servei"].eq("Servei A")
        & resum["model"].eq("nivell_recent")
    ].iloc[0]
    assert recent_resum["prediccions"] == 0
    assert recent_resum["prediccions_mape"] == 0
    assert recent_resum["prediccions_aparellades"] == 0
    assert recent_resum["prediccions_mape_aparellades"] == 0
    for metrica in [
        "error_absolut_mitja",
        "rmse",
        "biaix",
        "error_percentual_absolut_mitja",
        "error_absolut_mitja_aparellat",
        "rmse_aparellat",
        "biaix_aparellat",
        "error_percentual_absolut_mitja_aparellat",
    ]:
        assert pd.isna(recent_resum[metrica])
    estacional_resum = resum.loc[
        resum["servei"].eq("Servei A")
        & resum["model"].eq("estacional_mateix_mes")
    ].iloc[0]
    assert estacional_resum["prediccions"] == 1
    assert estacional_resum["prediccions_aparellades"] == 0
    assert 0 <= estacional_resum["rmse"] < float("inf")
    assert estacional_resum["rmse"] == pytest.approx(5e307)

    detall_parella = detall.loc[detall["servei"].eq("Servei B")]
    assert detall_parella["mes_aparellat"].all()
    for model in ["nivell_recent", "estacional_mateix_mes"]:
        resum_parella = resum.loc[
            resum["servei"].eq("Servei B") & resum["model"].eq(model)
        ].iloc[0]
        assert resum_parella["prediccions_aparellades"] == 1
        assert 0 <= resum_parella["rmse_aparellat"] < float("inf")
        assert resum_parella["rmse_aparellat"] == pytest.approx(5e307)


def test_real_absent_no_genera_detall_ni_metricques_aparellades():
    base = _base_mes_objectiu_amb_historial([
        ("Endesa", "Servei A", "kwh", float("nan"), True),
    ])

    detall, resum = executar_backtesting_consum(
        base,
        data_inici="2024-01-01",
        data_fi="2024-01-01",
    )

    # Els reals absents es filtren abans del merge: la funció no crea files de detall.
    assert detall.empty
    assert resum.empty


def test_real_infinit_no_genera_detall_ni_metricques():
    base = _base_mes_objectiu_amb_historial([
        ("Endesa", "Servei A", "kwh", float("inf"), True),
    ])

    detall, resum = executar_backtesting_consum(
        base,
        data_inici="2024-01-01",
        data_fi="2024-01-01",
    )

    # L'historial habilita prediccions finites, perÃ² el real infinit es filtra abans del detall.
    assert detall.empty
    assert resum.empty


def test_resum_estacional_exclou_mes_amb_factures_solapades():
    factures = pd.DataFrame([
        {
            "factura_id": "gener-net-2023",
            "numero_factura": "gener-net-2023",
            "companyia_normalitzada": "Endesa",
            "servei": "Electricitat",
            "data_inici": "2023-01-01",
            "data_fi": "2023-02-01",
            "dies_historic": 31,
            "consum_kwh_normalitzat": 310.0,
            "consum_m3_normalitzat": None,
            "apte_historic_consum": True,
        },
        {
            "factura_id": "gener-solapat-2024-a",
            "numero_factura": "gener-solapat-2024-a",
            "companyia_normalitzada": "Endesa",
            "servei": "Electricitat",
            "data_inici": "2024-01-01",
            "data_fi": "2024-02-01",
            "dies_historic": 31,
            "consum_kwh_normalitzat": 310.0,
            "consum_m3_normalitzat": None,
            "apte_historic_consum": True,
        },
        {
            "factura_id": "gener-solapat-2024-b",
            "numero_factura": "gener-solapat-2024-b",
            "companyia_normalitzada": "Endesa",
            "servei": "Electricitat",
            "data_inici": "2024-01-16",
            "data_fi": "2024-02-01",
            "dies_historic": 16,
            "consum_kwh_normalitzat": 320.0,
            "consum_m3_normalitzat": None,
            "apte_historic_consum": True,
        },
    ])

    altres_serveis = factures.iloc[[0, 1]].copy()
    altres_serveis["factura_id"] = (
        altres_serveis["factura_id"] + "-altre-servei"
    )
    altres_serveis["numero_factura"] = altres_serveis["factura_id"]
    altres_serveis["servei"] = "Electricitat local"
    factures = pd.concat([factures, altres_serveis], ignore_index=True)

    factures_addicionals = []
    for inici in pd.date_range("2024-02-01", "2024-10-01", freq="MS"):
        fi = inici + pd.offsets.MonthBegin(1)
        dies = (fi - inici).days
        factures_addicionals.append({
            "factura_id": f"factura-{inici:%Y-%m}",
            "numero_factura": f"factura-{inici:%Y-%m}",
            "companyia_normalitzada": "Endesa",
            "servei": "Electricitat",
            "data_inici": inici,
            "data_fi": fi,
            "dies_historic": dies,
            "consum_kwh_normalitzat": dies * 10.0,
            "consum_m3_normalitzat": None,
            "apte_historic_consum": True,
        })
    factures = pd.concat(
        [factures, pd.DataFrame(factures_addicionals)],
        ignore_index=True,
    )

    mensual = construir_historic_mensual_df(factures)
    gener_2024 = mensual.loc[
        mensual["mes"].eq(pd.Timestamp("2024-01-01"))
        & mensual["servei"].eq("Electricitat")
    ].iloc[0]
    assert gener_2024["dies_solapats_kwh"] == 16

    mensual_estacional, resum_estacional = construir_estacionalitat_df(
        factures
    )
    mensual_2024_electricitat = mensual_estacional.loc[
        mensual_estacional["any"].eq(2024)
        & mensual_estacional["servei"].eq("Electricitat")
    ]
    fila_mensual_2024 = mensual_2024_electricitat.loc[
        mensual_2024_electricitat["mes_num"].eq(1)
    ].iloc[0]
    assert fila_mensual_2024["mes_solapat"]
    assert not fila_mensual_2024["mes_valid_index"]
    mesos_nets_2024 = mensual_2024_electricitat.loc[
        mensual_2024_electricitat["mes_num"].between(2, 10)
    ]
    assert len(mesos_nets_2024) == 9
    assert mesos_nets_2024["mes_valid_index"].all()
    assert mensual_2024_electricitat["mesos_valids_any"].eq(9).all()
    gener_estacional = resum_estacional.loc[
        resum_estacional["mes_num"].eq(1)
        & resum_estacional["servei"].eq("Electricitat")
    ].iloc[0]
    gener_altre_servei = resum_estacional.loc[
        resum_estacional["mes_num"].eq(1)
        & resum_estacional["servei"].eq("Electricitat local")
    ].iloc[0]

    # El gener de 2024 està contaminat; només hauria de contribuir el gener net de 2023.
    assert gener_estacional["observacions"] == 1
    assert gener_estacional["mitjana_diaria"] == pytest.approx(10.0)
    assert gener_altre_servei["observacions"] == 2


def _factures_gener_amb_solapament(servei="Electricitat"):
    return pd.DataFrame([
        {
            "factura_id": "gener-net-2023",
            "numero_factura": "gener-net-2023",
            "companyia_normalitzada": "Endesa",
            "servei": servei,
            "data_inici": "2023-01-01",
            "data_fi": "2023-02-01",
            "dies_historic": 31,
            "consum_kwh_normalitzat": 310.0,
            "consum_m3_normalitzat": None,
            "apte_historic_consum": True,
        },
        {
            "factura_id": "gener-solapat-2024-a",
            "numero_factura": "gener-solapat-2024-a",
            "companyia_normalitzada": "Endesa",
            "servei": servei,
            "data_inici": "2024-01-01",
            "data_fi": "2024-02-01",
            "dies_historic": 31,
            "consum_kwh_normalitzat": 310.0,
            "consum_m3_normalitzat": None,
            "apte_historic_consum": True,
        },
        {
            "factura_id": "gener-solapat-2024-b",
            "numero_factura": "gener-solapat-2024-b",
            "companyia_normalitzada": "Endesa",
            "servei": servei,
            "data_inici": "2024-01-16",
            "data_fi": "2024-02-01",
            "dies_historic": 16,
            "consum_kwh_normalitzat": 320.0,
            "consum_m3_normalitzat": None,
            "apte_historic_consum": True,
        },
    ])


def test_solapament_sassocia_amb_servei_amb_espais_sobrants():
    factures = _factures_gener_amb_solapament("  Electricitat  ")

    mensual, estacional = construir_estacionalitat_df(factures)
    gener_2024 = mensual.loc[
        mensual["any"].eq(2024) & mensual["mes_num"].eq(1)
    ].iloc[0]
    gener_resum = estacional.loc[estacional["mes_num"].eq(1)].iloc[0]

    assert gener_2024["servei"] == "Electricitat"
    assert gener_2024["mes_solapat"]
    assert gener_resum["observacions"] == 1


def test_dies_historic_inconsistent_no_oculta_solapament_estacional():
    factures = _factures_gener_amb_solapament()
    factures.loc[
        factures["factura_id"].eq("gener-solapat-2024-b"),
        "dies_historic",
    ] = 0

    mensual, estacional = construir_estacionalitat_df(factures)
    gener_2024 = mensual.loc[
        mensual["any"].eq(2024) & mensual["mes_num"].eq(1)
    ].iloc[0]
    gener_resum = estacional.loc[estacional["mes_num"].eq(1)].iloc[0]

    assert gener_2024["mes_solapat"]
    assert gener_resum["observacions"] == 1
