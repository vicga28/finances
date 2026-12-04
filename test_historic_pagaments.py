import pandas as pd
import pytest

from historic_pagaments import construir_historic_pagaments


def _moviment(data, amount, *, service="Aigua", type_="Fixe", category="Serveis", concept=None, **extra):
    year, month, day = data
    result = {
        "Any": year, "Mes": month, "Dia": day,
        "Tipus": type_, "Categoria": category,
        "Concepte": concept if concept is not None else service,
        "Obs": "nota sintètica", "Import": amount,
    }
    result.update(extra)
    return result


def test_agrega_sortides_entrades_i_despesa_neta_sense_modificar_font():
    source = pd.DataFrame([
        _moviment((2025, 1, 3), 20),
        _moviment((2025, 1, 18), 5, type_="Income", category="Altres"),
        _moviment((2025, 1, 23), -2, service="Aigua", type_="Fixe"),
    ])
    snapshot = source.copy(deep=True)

    result = construir_historic_pagaments(source, data_referencia="2025-03-04")
    jan = result["historic_mensual"].query("servei == 'Aigua' and any == 2025 and mes == 1").iloc[0]
    assert jan["estat_completesa"] == "complet"
    assert jan["moviments_sortida"] == 2
    assert jan["moviments_entrada"] == 1
    assert jan["import_sortides_observades_eur"] == pytest.approx(22)
    assert jan["import_entrades_observades_eur"] == pytest.approx(5)
    assert jan["despesa_neta_observada_eur"] == pytest.approx(17)
    assert jan["ocurrencia_pagament"] is True
    assert result["reconciliacio_imports"].iloc[0]["reconciliat"]
    assert result["moviments_individuals"]["Import"].tolist() == [20, 5, -2]
    pd.testing.assert_frame_equal(source, snapshot)


def test_completesa_58_mesos_des_de_gener_2022_i_separa_aptitud():
    result = construir_historic_pagaments(pd.DataFrame(), data_referencia="2026-12-04")
    history = result["historic_mensual"]
    aigua = history.loc[history["servei"].eq("Aigua")]
    complete = aigua.loc[aigua["estat_completesa"].eq("complet")]
    transition = complete.loc[complete["periode_historic"].eq("transicio_2022_2023_06")]
    priority = complete.loc[complete["periode_historic"].eq("prioritari_des_de_2023_07")]
    assert len(complete) == 58
    assert len(transition) == 18
    assert len(priority) == 40
    period_summary = result["resum_per_servei_i_periode"].query("servei == 'Aigua'").set_index("periode_historic")
    assert period_summary.loc["transicio_2022_2023_06", "mesos_complets"] == 18
    assert period_summary.loc["prioritari_des_de_2023_07", "mesos_complets"] == 40
    assert aigua.iloc[-2]["mes_clau"] == "2026-11"
    assert aigua.iloc[-2]["estat_completesa"] == "provisional"
    assert aigua.iloc[-1]["mes_clau"] == "2026-12"
    assert aigua.iloc[-1]["estat_completesa"] == "parcial"
    assert complete["import_sortides_observades_eur"].eq(0).all()
    assert complete["ocurrencia_pagament"].eq(False).all()
    assert complete["representativitat"].eq("no_avaluada").all()
    assert complete["aptitud_predictiva"].eq("pendent_validacio_qualitat_i_representativitat").all()
    assert result["mes_complet_mes_recent"] == pd.Timestamp("2026-10-01")


def test_provisional_parcial_i_futurs_no_inventen_totals_o_ocurrencia():
    source = pd.DataFrame([
        _moviment((2026, 10, 12), 10),
        _moviment((2026, 11, 12), 12),
        _moviment((2026, 12, 2), 8),
        _moviment((2027, 1, 1), 9),
    ])
    result = construir_historic_pagaments(source, data_referencia="2026-12-04")
    history = result["historic_mensual"]
    nov = history.query("servei == 'Aigua' and any == 2026 and mes == 11").iloc[0]
    dec = history.query("servei == 'Aigua' and any == 2026 and mes == 12").iloc[0]
    assert nov["estat_completesa"] == "provisional"
    assert nov["import_sortides_observades_eur"] == pytest.approx(12)
    assert nov["ocurrencia_pagament"] is True
    assert dec["estat_completesa"] == "parcial"
    assert dec["import_sortides_observades_eur"] == pytest.approx(8)
    assert dec["ocurrencia_pagament"] is True
    assert not result["historic_mensual"]["mes_clau"].eq("2027-01").any()
    future = result["moviments_individuals"].loc[
        result["moviments_individuals"]["Concepte"].eq("Aigua")
        & result["moviments_individuals"]["Any"].eq(2027)
    ].iloc[0]
    assert not future["inclòs_historic_mensual"]
    assert future["motiu_forade_historic"] == "data_futura_respecte_referencia"
    summary = result["resum_per_servei"].set_index("servei").loc["Aigua"]
    assert summary["import_total_sortides_observades_eur"] == pytest.approx(30)
    assert summary["import_total_sortides_mesos_complets_eur"] == pytest.approx(10)
    by_period = result["resum_per_servei_i_periode"].query(
        "servei == 'Aigua' and periode_historic == 'prioritari_des_de_2023_07'"
    ).iloc[0]
    assert by_period["sortides_observades_eur"] == pytest.approx(30)
    assert by_period["sortides_només_mesos_complets_eur"] == pytest.approx(10)


def test_correccions_acceptades_preserven_dates_i_serveis_originals():
    source = pd.DataFrame([
        _moviment((2022, 8, 19), 7.19, service="Electricitat"),
        _moviment((2022, 8, 19), 16.60, service="Gas"),
        _moviment((2023, 12, 28), 32.74, service="Gas"),
    ])
    result = construir_historic_pagaments(source, data_referencia="2024-02-04")
    rows = result["moviments_individuals"]
    assert rows["id_correccio_manual"].notna().all()
    assert rows["data_registre_original"].tolist() == [
        pd.Timestamp("2022-08-19"), pd.Timestamp("2022-08-19"), pd.Timestamp("2023-12-28")
    ]
    assert rows["data_registre_efectiva"].tolist() == [
        pd.Timestamp("2022-08-19"), pd.Timestamp("2022-08-19"), pd.Timestamp("2022-12-28")
    ]
    assert rows["data_registre_corregida"].isna().tolist() == [True, True, False]
    assert rows["servei"].tolist() == ["Gas", "Electricitat", "Gas"]
    assert result["correccions_aplicades_i_auditoria"]["estat_aplicacio"].eq("aplicada").all()
    assert rows["Import"].tolist() == [7.19, 16.60, 32.74]


def test_wifi_ingressos_regularitzacio_i_moviments_sense_factura_es_conserven():
    source = pd.DataFrame([
        _moviment((2025, 1, 4), 35, service="WiFi"),
        _moviment((2025, 1, 9), 20, service="Gas", type_="Income", category="Altres", concept="Regulerització Gas"),
        _moviment((2025, 1, 10), 14, service="", type_="Oci", category="Altres", concept="Compra sense servei"),
    ])
    result = construir_historic_pagaments(source, data_referencia="2025-03-04")
    individual = result["moviments_individuals"]
    assert len(individual) == 3
    assert individual.loc[individual["Concepte"].eq("Compra sense servei"), "servei"].isna().all()
    assert individual.loc[individual["Concepte"].eq("Compra sense servei"), "inclòs_historic_mensual"].eq(False).all()
    wifi = result["historic_mensual"].query("servei == 'WiFi' and any == 2025 and mes == 1").iloc[0]
    gas = result["historic_mensual"].query("servei == 'Gas' and any == 2025 and mes == 1").iloc[0]
    assert wifi["import_sortides_observades_eur"] == pytest.approx(35)
    assert gas["import_entrades_observades_eur"] == pytest.approx(20)
    assert gas["despesa_neta_observada_eur"] == pytest.approx(-20)
    assert gas["moviments_regularitzacio"] == 1
    assert gas["import_regularitzacions_observades_eur"] == pytest.approx(20)


def test_mes_complet_amb_només_ingressos_té_zero_sortides_registrades():
    source = pd.DataFrame([
        _moviment((2025, 1, 10), 12, type_="Income", category="Altres")
    ])
    result = construir_historic_pagaments(source, data_referencia="2025-03-04")
    row = result["historic_mensual"].query("servei == 'Aigua' and any == 2025 and mes == 1").iloc[0]
    assert row["estat_completesa"] == "complet"
    assert row["import_sortides_observades_eur"] == 0
    assert row["import_entrades_observades_eur"] == pytest.approx(12)
    assert row["despesa_neta_observada_eur"] == pytest.approx(-12)
    assert row["ocurrencia_pagament"] is False


def test_mesos_amb_diversos_pagaments_i_exclusions_explicites():
    source = pd.DataFrame([_moviment((2025, 1, 2), 3), _moviment((2025, 1, 15), 4)])
    result = construir_historic_pagaments(
        source, data_referencia="2025-03-04", mesos_exclosos=["2025-01"], serveis_exclosos=["Gas"]
    )
    aigua = result["historic_mensual"].query("servei == 'Aigua' and any == 2025 and mes == 1").iloc[0]
    gas = result["historic_mensual"].query("servei == 'Gas' and any == 2025 and mes == 1").iloc[0]
    assert aigua["estat_completesa"] == "exclos"
    assert aigua["moviments"] == 2
    assert pd.isna(aigua["ocurrencia_pagament"])
    assert gas["estat_completesa"] == "exclos"
    assert result["historic_mensual"].query("servei == 'Aigua' and any == 2025 and mes == 2").iloc[0]["moviments"] == 0


def test_dates_imports_incorrectes_i_sentit_desconegut_es_reporten():
    source = pd.DataFrame([
        _moviment((2025, 1, 2), None),
        _moviment((2025, 2, 30), 4),
        _moviment((2025, 1, 8), 11, type_="Oci"),
    ])
    result = construir_historic_pagaments(source, data_referencia="2025-03-04")
    assert len(result["incidencies_qualitat"]) == 3
    assert result["incidencies_qualitat"]["estat_import"].eq("absent").sum() == 1
    assert result["incidencies_qualitat"]["estat_import"].eq("valid").sum() == 2
    assert result["incidencies_qualitat"]["estat_data"].eq("invalid").sum() == 1
    february = result["historic_mensual"].query("servei == 'Aigua' and any == 2025 and mes == 2").iloc[0]
    assert february["estat_completesa"] == "provisional"
    assert february["incidencies_import"] == 0  # date failure is in the quality table, without invented month attribution
    january = result["historic_mensual"].query("servei == 'Aigua' and any == 2025 and mes == 1").iloc[0]
    assert january["incidencies_import"] == 1
    assert pd.isna(january["import_sortides_observades_eur"])
    assert january["ocurrencia_pagament"] is True
    assert january["aptitud_predictiva"] == "revisar_qualitat_dades"
    service_summary = result["resum_per_servei"].set_index("servei").loc["Aigua"]
    assert service_summary["moviments_data_invalida_o_absent"] == 1
    assert service_summary["moviments_import_invalid_o_absent"] == 1
    assert service_summary["aptitud_predictiva_serie"] == "revisar_qualitat_dades"


def test_data_referencia_historica_i_retard_configurable_canvien_completesa():
    source = pd.DataFrame()
    later = construir_historic_pagaments(source, data_referencia="2027-01-03")
    november = later["historic_mensual"].query("servei == 'Aigua' and any == 2026 and mes == 11").iloc[0]
    assert november["estat_completesa"] == "complet"

    delayed = construir_historic_pagaments(
        source, data_referencia="2026-12-04", retard_mesos_complets=2
    )
    october = delayed["historic_mensual"].query("servei == 'Aigua' and any == 2026 and mes == 10").iloc[0]
    assert october["estat_completesa"] == "provisional"
    assert delayed["mes_complet_mes_recent"] == pd.Timestamp("2026-09-01")


def test_resultats_mensuals_i_resum_per_servei_conserven_reconciliacio():
    source = pd.DataFrame([
        _moviment((2024, 1, 5), 10),
        _moviment((2024, 2, 5), 20),
        _moviment((2024, 2, 12), 5, type_="Income", category="Altres"),
    ])
    result = construir_historic_pagaments(source, data_referencia="2024-04-04")
    monthly = result["historic_mensual"].query("servei == 'Aigua'")
    observed = monthly.loc[monthly["moviments"].gt(0), "despesa_neta_observada_eur"].sum()
    assert observed == pytest.approx(25)
    summary = result["resum_per_servei"].set_index("servei").loc["Aigua"]
    assert summary["moviments"] == 3
    assert summary["import_total_sortides_observades_eur"] == pytest.approx(30)
    assert summary["import_total_entrades_observades_eur"] == pytest.approx(5)
    assert summary["despesa_neta_observada_eur"] == pytest.approx(25)
    assert summary["mesos_complets"] > 0


def test_parametres_invalids_i_comptabilitat_robusta():
    with pytest.raises(ValueError):
        construir_historic_pagaments(pd.DataFrame(), data_referencia="invalid")
    with pytest.raises(ValueError):
        construir_historic_pagaments(pd.DataFrame(), data_referencia="2026-12-04", retard_mesos_complets=-1)
    result = construir_historic_pagaments(pd.DataFrame(), data_referencia="2026-12-04")
    assert len(result["historic_mensual"]) == 60 * 4
    assert result["reconciliacio_imports"].iloc[0]["moviments_originals_abast"] == 0
    assert pd.isna(result["reconciliacio_imports"].iloc[0]["reconciliat"])
