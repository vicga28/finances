"""Regressions de granularitat servei en backtesting i estacionalitat."""

import pandas as pd
import pytest

from normalitzacio import (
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
