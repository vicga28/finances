import pandas as pd
import pytest

from calendari_explicatiu import (
    agregar_consum_previst_per_periode,
    agregar_factures_per_mes_registre,
    construir_calendari_futur_factures,
)


def _bills():
    return pd.DataFrame([
        {"factura_id": f"g{i}", "servei": "Gas", "tipus_factura": "ordinaria",
         "data_inici": start, "data_fi": end, "data_emissio": issue,
         "data_disponibilitat": available, "consum": 100, "unitat_consum": "kWh",
         "import_total": 80, "duplicat_exclos": False}
        for i, (start, end, issue, available) in enumerate([
            ("2025-01-01", "2025-01-31", "2025-02-02", "2025-02-03"),
            ("2025-02-01", "2025-02-28", "2025-03-02", "2025-03-03"),
            ("2025-03-01", "2025-03-31", "2025-04-02", "2025-04-03"),
        ])
    ])


def test_future_calendar_learns_service_period_and_separates_register_pattern():
    matches = pd.DataFrame([
        {"servei": "Gas", "data_emissio": issue, "data_registre_economic": registered}
        for issue, registered in [
            ("2025-02-02", "2025-02-06"),
            ("2025-03-02", "2025-03-06"),
            ("2025-04-02", "2025-04-06"),
        ]
    ])
    imports = pd.DataFrame([{"data_inici": "2025-04-01", "data_fi": "2025-04-30", "import_factura_estimat_eur": 90}])
    result = construir_calendari_futur_factures(
        _bills(), servei="Gas", data_origen="2025-05-01", horitzo_meses=2,
        correspondencies_df=matches, imports_prevists_df=imports,
    )
    assert result["diagnostic"].loc[0, "estat"] == "disponible"
    assert result["diagnostic"].loc[0, "mostra_retard_registre"] == 3
    calendar = result["calendari"]
    assert len(calendar) >= 1
    row = calendar.iloc[0]
    assert row["periode_facturacio_inici_previst"] >= pd.Timestamp("2025-05-01")
    assert row["data_emissio_probable"] == row["periode_facturacio_fi_previst"] + pd.Timedelta(days=2)
    assert row["data_registre_economic_probable"] == row["data_emissio_probable"] + pd.Timedelta(days=4)
    assert row["pagament_confirmat"] == False
    assert row["estat_import"] == "no_disponible"
    grouped = agregar_factures_per_mes_registre(calendar)
    assert len(grouped) >= 1
    assert grouped["factures_previstes"].ge(1).all()
    assert grouped["import_factures_previstes_eur"].isna().all()


def test_calendar_can_be_inferred_from_ordinary_documents_without_physical_aptitude():
    invoices = pd.DataFrame([
        {
            "servei": "Gas", "companyia": "Naturgy", "tipus_factura": "ordinaria",
            "data_inici": start, "data_fi": start + pd.offsets.MonthEnd(0),
            "data_emissio": start + pd.offsets.MonthEnd(0) + pd.Timedelta(days=5),
            "data_disponibilitat": start + pd.offsets.MonthEnd(0) + pd.Timedelta(days=6),
            "aptitud_fisica": False, "consum": pd.NA, "import_total": 25.0,
            "factura_id": f"GAS-{start:%Y%m}", "duplicat_exclos": False,
        }
        for start in pd.date_range("2024-07-01", "2024-10-01", freq="MS")
    ])
    pairs = pd.DataFrame([
        {
            "servei": "Gas", "data_emissio": row["data_emissio"],
            "data_registre_economic": row["data_emissio"] + pd.Timedelta(days=10),
        }
        for _, row in invoices.iterrows()
    ])

    result = construir_calendari_futur_factures(
        invoices, servei="Gas", data_origen="2024-11-15", horitzo_meses=3,
        politica_disponibilitat="emissio_aproximada", correspondencies_df=pairs,
    )

    diagnostic = result["diagnostic"].iloc[0]
    assert diagnostic["documents_aptes"] == 4
    assert diagnostic["documents_aptes_fisicament"] == 0
    assert diagnostic["estat"] == "disponible"
    assert not result["calendari"].empty
    assert not bool(result["calendari"].iloc[0]["pagament_confirmat"])


def _bimonthly_bills(first_month: int, *, pending_last: bool = False) -> pd.DataFrame:
    rows = []
    for offset in range(4):
        start = pd.Timestamp(2025, first_month, 1) + pd.DateOffset(months=2 * offset)
        end = start + pd.DateOffset(months=2) - pd.Timedelta(days=1)
        issue = end
        row = {
            "factura_id": f"bi-{first_month}-{offset}", "servei": "Aigua",
            "tipus_factura": "ordinaria", "data_inici": start, "data_fi": end,
            "data_emissio": issue, "data_disponibilitat": issue,
            "consum": 10.0, "unitat_consum": "m3", "import_total": 42.0 + offset,
            "duplicat_exclos": False,
        }
        if pending_last:
            row["data_registre_economic_observada"] = pd.NaT if offset == 3 else issue + pd.Timedelta(days=4)
        rows.append(row)
    return pd.DataFrame(rows)


@pytest.mark.parametrize(
    ("first_month", "origin_a", "expected_a", "origin_b", "expected_b"),
    [
        (1, "2025-10-01", "2025-09-01", "2025-11-01", "2025-11-01"),
        (2, "2025-10-01", "2025-10-01", "2025-11-01", "2025-10-01"),
    ],
)
def test_bimonthly_calendar_preserves_even_or_odd_phase_across_origins(
    first_month, origin_a, expected_a, origin_b, expected_b,
):
    bills = _bimonthly_bills(first_month)
    a = construir_calendari_futur_factures(
        bills, servei="Aigua", data_origen=origin_a, horitzo_meses=6,
        politica_disponibilitat="acreditada",
    )
    b = construir_calendari_futur_factures(
        bills, servei="Aigua", data_origen=origin_b, horitzo_meses=6,
        politica_disponibilitat="acreditada",
    )
    diag_a = a["diagnostic"].iloc[0]
    diag_b = b["diagnostic"].iloc[0]
    assert diag_a["cadencia_mesos_mediana"] == 2
    assert diag_a["primer_inici_periodicitat_previst"] == pd.Timestamp(expected_a)
    assert diag_b["primer_inici_periodicitat_previst"] == pd.Timestamp(expected_b)
    assert a["calendari"]["pagament_confirmat"].eq(False).all()
    if first_month == 1:
        assert pd.Timestamp("2026-01-01") in set(b["calendari"]["periode_facturacio_inici_previst"])


@pytest.mark.parametrize(("delay_days", "expected_month"), [(4, "2025-09"), (35, "2025-10")])
def test_known_invoice_without_observed_register_is_only_a_possible_pending_candidate(
    delay_days, expected_month,
):
    bills = _bimonthly_bills(1, pending_last=True)
    issue_dates = pd.to_datetime(bills.loc[:2, "data_emissio"])
    matches = pd.DataFrame({
        "servei": "Aigua", "data_emissio": issue_dates,
        "data_registre_economic": issue_dates + pd.to_timedelta(delay_days, unit="D"),
    })
    result = construir_calendari_futur_factures(
        bills, servei="Aigua", data_origen="2025-08-31", horitzo_meses=6,
        politica_disponibilitat="acreditada", correspondencies_df=matches,
    )
    possible_pending = result["calendari"].loc[
        result["calendari"]["estat_calendari"].eq("possible_pendent_no_confirmat")
    ].iloc[0]
    assert possible_pending["mes_registre_economic_probable"] == expected_month
    assert possible_pending["import_factura_estimat_eur"] == 45.0
    assert possible_pending["pagament_confirmat"] == False
    assert result["diagnostic"].loc[0, "factures_emeses_sense_registre_observat"] == 1


def test_in_progress_period_and_unresolved_pending_are_not_zero_or_future_evidence():
    bills = _bimonthly_bills(1, pending_last=True)
    bills.loc[2, "data_fi"] = pd.Timestamp("2025-08-30")
    bills.loc[3, "data_fi"] = pd.Timestamp("2025-09-30")
    bills.loc[3, "data_emissio"] = pd.Timestamp("2025-08-01")
    bills.loc[3, "data_disponibilitat"] = pd.Timestamp("2025-08-01")
    result = construir_calendari_futur_factures(
        bills, servei="Aigua", data_origen="2025-08-01", horitzo_meses=3,
        politica_disponibilitat="emissio_aproximada",
        correspondencies_df=pd.DataFrame(columns=["servei", "data_emissio", "data_registre_economic"]),
    )
    assert result["diagnostic"].loc[0, "periodes_iniciats_abans_de_l_origen"] == 2
    assert result["diagnostic"].loc[0, "documents_aptes"] < 3
    assert result["calendari"].empty


def test_calendar_does_not_use_future_correspondence_evidence():
    matches = pd.DataFrame([
        {"servei": "Aigua", "data_emissio": issue, "data_registre_economic": registered}
        for issue, registered in [
            ("2025-02-28", "2025-03-04"),
            ("2025-04-30", "2025-05-04"),
            ("2025-06-30", "2025-07-04"),
            ("2025-08-31", "2025-09-04"),
        ]
    ])
    result = construir_calendari_futur_factures(
        _bimonthly_bills(1), servei="Aigua", data_origen="2025-07-01",
        politica_disponibilitat="acreditada", correspondencies_df=matches,
    )
    diagnostic = result["diagnostic"].iloc[0]
    assert diagnostic["mostra_retard_registre"] == 2
    assert pd.isna(diagnostic["retard_registre_dies_median"])


def test_document_amount_is_attached_to_the_matching_future_consumption_period():
    bills = _bimonthly_bills(1)
    projected = pd.DataFrame([{
        "data_inici": "2025-09-01", "data_fi": "2025-10-31",
        "import_factura_estimat_eur": 123.45,
    }])
    result = construir_calendari_futur_factures(
        bills, servei="Aigua", data_origen="2025-09-01", horitzo_meses=6,
        politica_disponibilitat="acreditada", imports_prevists_df=projected,
    )
    row = result["calendari"].loc[
        result["calendari"]["periode_facturacio_inici_previst"].eq(pd.Timestamp("2025-09-01"))
    ].iloc[0]
    assert row["periode_facturacio_fi_previst"] == pd.Timestamp("2025-10-31")
    assert row["import_factura_estimat_eur"] == pytest.approx(123.45)
    assert row["estat_import"] == "disponible"


def test_sufficient_periods_without_emission_or_payment_evidence_leave_dates_absent():
    bills = _bimonthly_bills(1).drop(columns=["data_emissio"])
    result = construir_calendari_futur_factures(
        bills, servei="Aigua", data_origen="2025-10-01", horitzo_meses=3,
        politica_disponibilitat="acreditada",
    )
    assert result["diagnostic"].loc[0, "estat"] == "disponible"
    assert result["calendari"]["data_emissio_probable"].isna().all()
    assert result["calendari"]["data_registre_economic_probable"].isna().all()
    assert result["calendari"]["mes_registre_economic_probable"].isna().all()


def test_empty_calendar_evidence_stays_unavailable_not_structural_zero():
    result = construir_calendari_futur_factures(
        pd.DataFrame(), servei="Aigua", data_origen="2025-01-01",
    )
    assert result["calendari"].empty
    assert result["diagnostic"].loc[0, "estat"] == "insuficient_documents"


def test_calendar_keeps_periods_and_amounts_absent_when_evidence_is_insufficient():
    result = construir_calendari_futur_factures(
        _bills().iloc[:2], servei="Gas", data_origen="2025-05-01",
        politica_disponibilitat="emissio_aproximada",
    )
    assert result["calendari"].empty
    assert result["diagnostic"].loc[0, "estat"] == "insuficient_documents"


def test_interior_origin_keeps_first_bimonthly_period_without_overlap():
    starts = pd.to_datetime(["2025-01-04", "2025-03-04", "2025-05-04", "2025-07-04"])
    bills = pd.DataFrame([{
        "factura_id": f"water-boundary-{i}", "servei": "Aigua",
        "tipus_factura": "ordinaria", "data_inici": start,
        "data_fi": start + pd.DateOffset(months=2),
        "data_emissio": start + pd.DateOffset(months=2) + pd.Timedelta(days=12),
        "data_disponibilitat": start + pd.DateOffset(months=2) + pd.Timedelta(days=13),
        "import_total": 43.31, "consum": 10.0, "aptitud_fisica": i != 1,
        "duplicat_exclos": False,
    } for i, start in enumerate(starts)])
    result = construir_calendari_futur_factures(
        bills, servei="Aigua", data_origen="2025-10-01", horitzo_meses=3,
        correspondencies_df=pd.DataFrame({
            "servei": "Aigua",
            "data_emissio": bills["data_emissio"].iloc[:3],
            "data_registre_economic": bills["data_emissio"].iloc[:3] + pd.Timedelta(days=4),
        }),
    )
    calendar = result["calendari"]
    first = calendar.iloc[0]
    assert first["periode_facturacio_inici_previst"] == pd.Timestamp("2025-09-05")
    assert first["periode_facturacio_fi_previst"] == pd.Timestamp("2025-11-04")
    second = calendar.iloc[1]
    assert second["periode_facturacio_inici_previst"] == first["periode_facturacio_fi_previst"] + pd.Timedelta(days=1)
    assert first["mes_registre_economic_probable"] == "2025-11"
    assert result["diagnostic"].loc[0, "cadencia_mesos_mediana"] == 2
    assert result["diagnostic"].loc[0, "documents_aptes_fisicament"] == 3


def test_monthly_consumption_is_prorated_by_days_and_missing_months_are_not_zero():
    monthly = pd.DataFrame([
        {"mes_objectiu": "2025-01-01", "prediccio_recent": 310},
        {"mes_objectiu": "2025-02-01", "prediccio_recent": 280},
    ])
    complete = agregar_consum_previst_per_periode(monthly, "2025-01-16", "2025-02-14")
    assert complete["estat"] == "disponible"
    assert complete["consum_previst"] == pytest.approx(160 + 140)
    partial = agregar_consum_previst_per_periode(monthly.iloc[:1], "2025-01-16", "2025-02-14")
    assert partial["consum_previst"] is None
    assert partial["mesos_absents"] == ["2025-02"]
