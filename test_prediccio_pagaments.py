import pandas as pd
import pytest

from normalitzacio_moviments import SERVEIS_CANONICS
from historic_pagaments import construir_historic_pagaments
from prediccio_pagaments import (
    MODEL_BIMENSUAL,
    MODEL_ESTACIONAL,
    MODEL_FREQ_RECENT,
    MODEL_MENSUAL,
    MODEL_MEDIANA_3,
    MODEL_MEDIANA_6,
    MODEL_NIVELL_ESTABLE,
    MODEL_ULTIM,
    agregar_totals_prediccio_per_servei,
    predecir_pagaments,
)


def _historic(
    reference="2026-12-04",
    *,
    event_fn=None,
    amount_fn=None,
    incoming_fn=None,
    recent_overrides=None,
    add_future_row=False,
    start="2022-01-01",
):
    ref = pd.Timestamp(reference)
    ref_month = ref.to_period("M").to_timestamp()
    cutoff = ref_month - pd.DateOffset(months=2)
    months = pd.date_range(start, ref_month, freq="MS")
    rows = []
    for service in SERVEIS_CANONICS:
        for month in months:
            period = "transicio_2022_2023_06" if month < pd.Timestamp("2023-07-01") else "prioritari_des_de_2023_07"
            status = "complet" if month <= cutoff else "provisional" if month < ref_month else "parcial"
            occurred = bool(event_fn(service, month) if event_fn else False) if status == "complet" else pd.NA
            outflow = float(amount_fn(service, month)) if amount_fn and occurred is True else 0.0 if occurred is False else None
            incoming = float(incoming_fn(service, month)) if incoming_fn else 0.0
            if status != "complet" and (service, month.strftime("%Y-%m")) in (recent_overrides or {}):
                outflow = float(recent_overrides[(service, month.strftime("%Y-%m"))])
                occurred = outflow > 0
            rows.append({
                "servei": service,
                "any": int(month.year), "mes": int(month.month),
                "mes_clau": month.strftime("%Y-%m"),
                "periode_historic": period,
                "estat_completesa": status,
                "import_sortides_observades_eur": outflow,
                "import_entrades_observades_eur": incoming,
                "despesa_neta_observada_eur": (
                    outflow - incoming if outflow is not None else None
                ),
                "ocurrencia_pagament": occurred,
                "incidencies_import": 0,
                "incidencies_classificacio": 0,
                "moviments_sentit_no_determinat": 0,
            })
    if add_future_row:
        rows.append({
            "servei": "Aigua", "any": 2027, "mes": 1,
            "mes_clau": "2027-01", "periode_historic": "prioritari_des_de_2023_07",
            "estat_completesa": "complet", "import_sortides_observades_eur": 9999.0,
            "import_entrades_observades_eur": 0.0, "despesa_neta_observada_eur": 9999.0,
            "ocurrencia_pagament": True, "incidencies_import": 0,
            "incidencies_classificacio": 0,
        })
    return {
        "data_referencia": ref,
        "retard_mesos_complets": 1,
        "mes_complet_mes_recent": cutoff,
        "historic_mensual": pd.DataFrame(rows),
    }


def _model_row(result, service, model):
    return result["models_ocurrencia"].query(
        "servei == @service and model_ocurrencia == @model"
    ).iloc[0]


def _prediction(result, service, month, occurrence_model, amount_model):
    return result["prediccions_mensuals"].loc[
        result["prediccions_mensuals"]["servei"].eq(service)
        & result["prediccions_mensuals"]["mes_objectiu"].eq(pd.Timestamp(month))
        & result["prediccions_mensuals"]["model_ocurrencia"].eq(occurrence_model)
        & result["prediccions_mensuals"]["model_import"].eq(amount_model)
    ].iloc[0]


def test_inferix_periodicitat_mensual_i_freq_empirica_sobre_sortides():
    history = _historic(event_fn=lambda service, month: True)
    result = predecir_pagaments(history)
    monthly = _model_row(result, "Aigua", MODEL_MENSUAL)
    recent = _model_row(result, "Aigua", MODEL_FREQ_RECENT)
    assert monthly["estat_model_ocurrencia"] == "patro_mensual_inferit"
    assert monthly["probabilitat_mensual"] == 1.0
    assert recent["n_observacions"] == 12
    assert recent["frequencia_empirica"] == pytest.approx(1.0)
    first = _prediction(result, "Aigua", "2027-01-01", MODEL_MENSUAL, MODEL_MEDIANA_3)
    assert first["ocurrencia_prevista"] is True
    assert first["probabilitat_ocurrencia_sortida"] == 1.0


@pytest.mark.parametrize(("parity", "expected_phase"), [(1, "senar"), (0, "parell")])
def test_inferix_fase_bimestral_sense_regla_fixa(parity, expected_phase):
    history = _historic(event_fn=lambda service, month: month.month % 2 == parity)
    result = predecir_pagaments(history)
    model = _model_row(result, "Aigua", MODEL_BIMENSUAL)
    assert model["estat_model_ocurrencia"] == "fase_bimestral_inferida"
    assert model["fase_bimestral"] == expected_phase
    jan = _prediction(result, "Aigua", "2027-01-01", MODEL_BIMENSUAL, MODEL_MEDIANA_3)
    feb = _prediction(result, "Aigua", "2027-02-01", MODEL_BIMENSUAL, MODEL_MEDIANA_3)
    assert jan["probabilitat_ocurrencia_sortida"] == float(parity == 1)
    assert feb["probabilitat_ocurrencia_sortida"] == float(parity == 0)


def test_fase_empatada_i_patron_poc_clar_queden_explicits():
    selected = {"2025-11", "2025-12", "2026-01", "2026-02", "2026-03", "2026-04"}

    def event(service, month):
        return month.strftime("%Y-%m") in selected

    history = _historic(event_fn=event)
    result = predecir_pagaments(history)
    model = _model_row(result, "Aigua", MODEL_BIMENSUAL)
    assert model["estat_model_ocurrencia"] in {"fase_ambigua_per_empat", "patro_bimestral_no_confirmat"}
    empirical = _model_row(result, "Aigua", MODEL_FREQ_RECENT)
    assert empirical["estat_model_ocurrencia"] == "referencia_empirica_recent"


def test_ingressos_no_compten_com_a_pagaments_i_no_es_prediuen():
    history = _historic(incoming_fn=lambda service, month: 25.0)
    result = predecir_pagaments(history)
    model = _model_row(result, "Gas", MODEL_FREQ_RECENT)
    assert model["ocurrencies_observades"] == 0
    assert model["frequencia_empirica"] == 0.0
    item = _prediction(result, "Gas", "2027-01-01", MODEL_FREQ_RECENT, MODEL_MEDIANA_3)
    assert item["probabilitat_ocurrencia_sortida"] == 0.0
    assert item["import_ponderat_per_probabilitat_eur"] == 0.0
    assert item["import_condicional_pagament_eur"] is None
    assert item["import_calendari_mes_probable_eur"] == 0.0
    assert not any("ingress" in column.casefold() for column in result["prediccions_mensuals"].columns)


def test_medianes_condicionades_exclouen_zeros_i_conserven_imports_alts():
    values = {"2026-02": 10.0, "2026-04": 20.0, "2026-06": 100.0}

    def event(service, month):
        return month.strftime("%Y-%m") in values

    def amount(service, month):
        return values[month.strftime("%Y-%m")]

    result = predecir_pagaments(_historic(event_fn=event, amount_fn=amount))
    three = _prediction(result, "Aigua", "2027-01-01", MODEL_FREQ_RECENT, MODEL_MEDIANA_3)
    six = _prediction(result, "Aigua", "2027-01-01", MODEL_FREQ_RECENT, MODEL_MEDIANA_6)
    assert three["import_condicional_pagament_eur"] == pytest.approx(20)
    assert three["n_observacions_entrenament_import"] == 3
    assert pd.isna(six["import_condicional_pagament_eur"])
    assert six["n_observacions_entrenament_import"] == 3

    configured = predecir_pagaments(
        _historic(event_fn=event, amount_fn=amount), finestres_medianes_import=(2,)
    )
    custom = _prediction(
        configured, "Aigua", "2027-01-01", MODEL_FREQ_RECENT,
        "mediana_ultims_2_pagaments",
    )
    assert custom["import_condicional_pagament_eur"] == pytest.approx(60)
    assert custom["n_observacions_entrenament_import"] == 2


def test_mes_amb_diverses_sortides_conserva_el_total_mensual_com_a_una_ocurrencia():
    source = pd.DataFrame([
        {"Any": 2026, "Mes": 8, "Dia": 5, "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Electricitat", "Import": 20.0},
        {"Any": 2026, "Mes": 9, "Dia": 5, "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Electricitat", "Import": 20.0},
        {"Any": 2026, "Mes": 10, "Dia": 3, "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Electricitat", "Import": 42.0},
        {"Any": 2026, "Mes": 10, "Dia": 20, "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Electricitat", "Import": 77.15},
    ])
    history = construir_historic_pagaments(source, data_referencia="2026-12-04")
    october = history["historic_mensual"].query(
        "servei == 'Electricitat' and any == 2026 and mes == 10"
    ).iloc[0]
    assert october["moviments_sortida"] == 2
    assert october["import_sortides_observades_eur"] == pytest.approx(119.15)
    result = predecir_pagaments(history)
    last = _prediction(result, "Electricitat", "2027-01-01", MODEL_FREQ_RECENT, MODEL_ULTIM)
    median = _prediction(result, "Electricitat", "2027-01-01", MODEL_FREQ_RECENT, MODEL_MEDIANA_3)
    assert last["import_condicional_pagament_eur"] == pytest.approx(119.15)
    assert median["import_condicional_pagament_eur"] == pytest.approx(20.0)


def test_estacional_te_minim_configurable_i_recompte():
    history = _historic(event_fn=lambda service, month: month.month == 1, amount_fn=lambda s, m: 40 + m.year % 3)
    result = predecir_pagaments(history, minim_observacions_estacionals=4)
    jan = _prediction(result, "Aigua", "2027-01-01", MODEL_FREQ_RECENT, MODEL_ESTACIONAL)
    assert jan["n_observacions_entrenament_import"] == 3
    assert pd.isna(jan["import_condicional_pagament_eur"])
    assert jan["estat_suficiencia_import"] == "historial_estacional_insuficient"


def test_model_estacional_usa_el_mes_objectiu_concret():
    result = predecir_pagaments(
        _historic(
            event_fn=lambda service, month: month.month in {1, 2},
            amount_fn=lambda service, month: (month.year - 2021) * (10 if month.month == 1 else 100),
        )
    )
    january = _prediction(result, "Aigua", "2027-01-01", MODEL_FREQ_RECENT, MODEL_ESTACIONAL)
    february = _prediction(result, "Aigua", "2027-02-01", MODEL_FREQ_RECENT, MODEL_ESTACIONAL)
    # La finestra prioritària comença al juliol de 2023: per tant la mediana
    # usa gener/febrer de 2024, 2025 i 2026, no els anys de transició.
    assert january["import_condicional_pagament_eur"] == pytest.approx(40)
    assert february["import_condicional_pagament_eur"] == pytest.approx(400)


def test_nivell_estable_i_ultim_pagament_son_models_separats():
    values = {"2026-08": 7.0, "2026-09": 7.0, "2026-10": 7.0}
    event = lambda s, m: m.strftime("%Y-%m") in values
    amount = lambda s, m: values[m.strftime("%Y-%m")]
    result = predecir_pagaments(_historic(event_fn=event, amount_fn=amount))
    stable = _prediction(result, "WiFi", "2027-01-01", MODEL_FREQ_RECENT, MODEL_NIVELL_ESTABLE)
    last = _prediction(result, "WiFi", "2027-01-01", MODEL_FREQ_RECENT, MODEL_ULTIM)
    assert stable["import_condicional_pagament_eur"] == pytest.approx(7)
    assert stable["estat_suficiencia_import"] == "darrer_nivell_estable_inferit"
    assert last["import_condicional_pagament_eur"] == pytest.approx(7)

    changed = {"2026-08": 5.0, "2026-09": 7.0, "2026-10": 9.0}
    changed_result = predecir_pagaments(
        _historic(event_fn=lambda s, m: m.strftime("%Y-%m") in changed,
                  amount_fn=lambda s, m: changed[m.strftime("%Y-%m")])
    )
    changed_stable = _prediction(changed_result, "WiFi", "2027-01-01", MODEL_FREQ_RECENT, MODEL_NIVELL_ESTABLE)
    assert pd.isna(changed_stable["import_condicional_pagament_eur"])


def test_no_utilitza_provisional_parcial_ni_observacions_futures():
    history = _historic(
        event_fn=lambda service, month: True,
        amount_fn=lambda service, month: 10.0,
        recent_overrides={("Aigua", "2026-11"): 5000.0, ("Aigua", "2026-12"): 6000.0},
        add_future_row=True,
    )
    snapshot = history["historic_mensual"].copy(deep=True)
    result = predecir_pagaments(history)
    assert result["ultim_mes_complet"] == pd.Timestamp("2026-10-01")
    assert result["observacions_entrenament"]["mes_clau"].max() == "2026-10"
    assert set(result["observacions_provisionals_parcials_no_entrenament"]["mes_clau"]) == {"2026-11", "2026-12"}
    assert result["observacions_provisionals_parcials_no_entrenament"]["utilitzat_entrenament"].eq(False).all()
    pd.testing.assert_frame_equal(history["historic_mensual"], snapshot)
    assert not result["prediccions_mensuals"]["mes_objectiu"].isin(
        pd.to_datetime(["2026-11-01", "2026-12-01"])
    ).any()


def test_finestra_prioritaria_per_defecte_i_transicio_alternativa():
    result_priority = predecir_pagaments(_historic())
    result_all = predecir_pagaments(_historic(), incloure_transicio=True)
    assert result_priority["observacions_entrenament"]["periode_historic"].eq(
        "prioritari_des_de_2023_07"
    ).all()
    assert len(result_priority["observacions_entrenament"]) == 4 * 40
    assert len(result_all["observacions_entrenament"]) == 4 * 58
    assert result_all["periode_entrenament"] == "transicio_i_prioritari"


def test_data_referencia_historica_i_horitzo_12_meses_canvi_any():
    result = predecir_pagaments(_historic(), data_referencia="2024-12-18")
    months = sorted(result["prediccions_mensuals"]["mes_objectiu"].drop_duplicates())
    assert len(months) == 12
    assert months[0] == pd.Timestamp("2025-01-01")
    assert months[-1] == pd.Timestamp("2025-12-01")
    assert result["data_referencia"] == pd.Timestamp("2024-12-18")
    assert result["ultim_mes_complet"] == pd.Timestamp("2024-10-01")
    assert result["prediccions_mensuals"]["estat_mes_objectiu"].eq("futur_post_referencia").all()


def test_prediccio_absent_no_es_converteix_en_zero_i_calendar_empatat():
    sparse = _historic(start="2026-07-01")
    result = predecir_pagaments(sparse)
    row = _prediction(result, "Aigua", "2027-01-01", MODEL_FREQ_RECENT, MODEL_MEDIANA_3)
    assert pd.isna(row["probabilitat_ocurrencia_sortida"])
    assert pd.isna(row["import_ponderat_per_probabilitat_eur"])
    assert pd.isna(row["import_calendari_mes_probable_eur"])

    # Empat exacte 0,5: no es tria artificialment ni sí ni no per al calendari modal.
    selected = {"2025-11", "2025-12", "2026-01", "2026-02", "2026-03", "2026-04"}
    frame = _historic()["historic_mensual"]
    selected_rows = frame["servei"].eq("Aigua") & frame["mes_clau"].isin(selected)
    frame.loc[selected_rows, "ocurrencia_pagament"] = True
    frame.loc[selected_rows, "import_sortides_observades_eur"] = 40.0
    frame.loc[selected_rows, "despesa_neta_observada_eur"] = 40.0
    tied = {
        "data_referencia": pd.Timestamp("2026-12-04"), "retard_mesos_complets": 1,
        "historic_mensual": frame,
    }
    tied_result = predecir_pagaments(tied)
    tied_row = _prediction(tied_result, "Aigua", "2027-01-01", MODEL_FREQ_RECENT, MODEL_ULTIM)
    assert tied_row["probabilitat_ocurrencia_sortida"] == pytest.approx(0.5)
    assert pd.isna(tied_row["ocurrencia_prevista"])
    assert pd.isna(tied_row["import_calendari_mes_probable_eur"])


def test_totals_només_es_mostren_amb_prediccions_disponibles_per_tots_els_serveis():
    history = _historic(
        event_fn=lambda service, month: True,
        amount_fn=lambda service, month: 8.0,
    )
    result = predecir_pagaments(history)
    totals = result["totals_mensuals_disponibles"]
    assert not totals.empty
    row = totals.loc[
        totals["mes_objectiu"].eq(pd.Timestamp("2027-01-01"))
        & totals["model_ocurrencia"].eq(MODEL_FREQ_RECENT)
        & totals["model_import"].eq(MODEL_MEDIANA_3)
    ].iloc[0]
    assert row["serveis_inclosos"] == 4
    assert row["total_mensual_ponderat_probabilitat_eur"] == pytest.approx(32)
    annual = result["totals_anuals_disponibles"].query(
        "model_ocurrencia == @MODEL_FREQ_RECENT and model_import == @MODEL_MEDIANA_3"
    ).iloc[0]
    assert annual["any_objectiu"] == 2027
    assert annual["mesos_disponibles"] == 12
    assert annual["total_anual_ponderat_probabilitat_eur"] == pytest.approx(384)


def test_totals_admeten_models_diferents_per_servei():
    def event(service, month):
        if service == "Gas":
            return month.month % 2 == 0
        if service == "Electricitat":
            return month.month % 2 == 1
        return True

    history = _historic(
        event_fn=event,
        amount_fn=lambda service, month: {
            "Aigua": 11.0, "Gas": 13.0,
            "Electricitat": 17.0, "WiFi": 19.0,
        }[service],
    )
    result = predecir_pagaments(history)
    selections = {
        "Aigua": {"model_ocurrencia": MODEL_MENSUAL, "model_import": MODEL_MEDIANA_3},
        "Gas": {"model_ocurrencia": MODEL_BIMENSUAL, "model_import": MODEL_MEDIANA_6},
        "Electricitat": {"model_ocurrencia": MODEL_BIMENSUAL, "model_import": MODEL_ULTIM},
        "WiFi": {"model_ocurrencia": MODEL_FREQ_RECENT, "model_import": MODEL_ESTACIONAL},
    }
    totals = agregar_totals_prediccio_per_servei(result["prediccions_mensuals"], selections)
    january = totals["totals_mensuals"].loc[
        totals["totals_mensuals"]["mes_objectiu"].eq(pd.Timestamp("2027-01-01"))
    ].iloc[0]
    assert january["total_mensual_ponderat_probabilitat_eur"] == pytest.approx(47.0)
    assert january["models_per_servei"] == selections
    assert len(totals["totals_anuals"]) == 1
    # La fase inferida alterna Gas i Electricitat, de manera que només un
    # d'aquests serveis aporta el seu import cada mes.
    assert totals["totals_anuals"].iloc[0]["total_anual_ponderat_probabilitat_eur"] == pytest.approx(540.0)


def test_rebutja_esquemes_i_parametres_invalids():
    with pytest.raises(TypeError):
        predecir_pagaments(pd.DataFrame())
    with pytest.raises(ValueError):
        predecir_pagaments(_historic(), horitzo_meses=0)
    with pytest.raises(ValueError):
        predecir_pagaments(_historic(), data_referencia="data invàlida")
    with pytest.raises(ValueError):
        predecir_pagaments(_historic(), minim_observacions_estacionals=0)
    with pytest.raises(ValueError):
        predecir_pagaments(_historic(), finestres_medianes_import=(0,))
