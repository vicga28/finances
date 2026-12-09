import pandas as pd
import pytest
import subprocess
import sys

from app_next.data.demo import load_demo_transactions
from app_next.data.demo import load_demo_payment_movements
from app_next.data.contracts import snapshot_from_frames
from app_next.data.local_files import fingerprint_local_files, invalidate_dependent_results, load_local_snapshot
from app_next.domain.finance import (
    annual_category_matrix, annual_summary, category_summary, concept_summary,
    filter_transactions, fixed_concept_breakdown, fixed_expenses,
    category_label_ca, format_eur_catalan, historical_accumulation, legacy_metric_reference,
    legacy_annual_summary, legacy_period_summary, month_label_ca, monthly_summary,
    prepare_transactions,
)
from app_next.services.forecasts import (
    afegir_marges_incertesa,
    preveure_baseline_pagaments,
    preveure_consum_amb_model_existent,
)
from app_next.services.data_sources import movements_for_model_training


def test_demo_is_synthetic_well_formed_and_functions_do_not_mutate_source():
    source = load_demo_transactions()
    before = source.copy(deep=True)
    prepared = prepare_transactions(source)
    assert len(prepared) == len(source)
    assert "Import" in prepared
    pd.testing.assert_frame_equal(source, before)


def test_monthly_annual_category_and_fixed_summaries_reconcile():
    source = load_demo_transactions()
    monthly = monthly_summary(source)
    annual = annual_summary(source)
    assert monthly.groupby("Tipus")["Import"].sum().to_dict() == annual.groupby("Tipus")["Import"].sum().to_dict()
    categories = category_summary(source, year=2026, month=1)
    assert categories["Import"].sum() == pytest.approx(source.loc[source["Date"].dt.month.eq(1), "Import"].sum())
    fixed = fixed_expenses(source)
    assert fixed["Tipus"].eq("Fixe").all()


def test_shared_period_filter_keeps_all_summaries_on_the_same_rows():
    source = load_demo_transactions()
    filtered = filter_transactions(source, year=2026, month=1)
    assert len(filtered) == 7
    assert monthly_summary(filtered)["Import"].sum() == pytest.approx(filtered["Import"].sum())
    assert annual_summary(filtered)["Import"].sum() == pytest.approx(filtered["Import"].sum())
    assert category_summary(filtered)["Import"].sum() == pytest.approx(filtered["Import"].sum())
    assert fixed_expenses(filtered)["Date"].dt.month.eq(1).all()


def test_demo_absences_are_not_manufactured_as_zero_rows():
    source = load_demo_transactions()
    # Els zeros presents al fixture són moviments sintètics explícits; no es
    # genera una graella de mesos/serveis absent en la font.
    assert len(source[source["Import"].eq(0)]) == 2
    assert len(source) == 14


def test_catalan_labels_and_currency_keep_values_and_summary_scope_explicit():
    assert format_eur_catalan(1234.5) == "1.234,50 €"
    assert format_eur_catalan(-0.2) == "-0,20 €"
    assert format_eur_catalan(None) == "—"
    assert month_label_ca(None) == "Tots"
    assert month_label_ca(3) == "Març"
    assert category_label_ca("Serveis") == "Serveis de la llar"
    scoped = filter_transactions(load_demo_transactions(), year=2026, month=1)
    summary = monthly_summary(scoped)
    assert set(summary["Mes"]) == {"2026-01"}
    assert summary["Import"].sum() == pytest.approx(scoped["Import"].sum())


def test_baseline_adapter_reuses_existing_models_with_synthetic_movements():
    movements = load_demo_payment_movements()
    before = movements.copy(deep=True)
    forecast = preveure_baseline_pagaments(
        movements, data_referencia="2026-12-05", horitzo_meses=3,
        retard_mesos_complets=1,
    )
    pd.testing.assert_frame_equal(movements, before)
    assert not forecast.empty
    assert forecast["servei"].nunique() == 4
    assert forecast["pagament_confirmat"].eq(False).all()
    assert forecast["mes_objectiu"].min() == pd.Timestamp("2027-01-01")
    assert set(forecast["model_import"]) == {
        "mediana_ultims_6_pagaments", "mediana_ultims_3_pagaments", "ultim_pagament_valid"
    }


def test_existing_consumption_adapter_filters_future_rows_and_rejects_policy_mismatch():
    base = pd.DataFrame([
        {"companyia": "Naturgy", "servei": "Gas", "unitat": "kwh", "mes": month,
         "mes_apte": True, "data_disponible": available, "consum_dia": 2.0,
         "consum_mes_equivalent": 62.0}
        for month, available in [
            ("2024-01-01", "2024-02-01"), ("2024-02-01", "2024-03-01"),
            ("2024-03-01", "2024-04-01"), ("2024-04-01", "2024-05-01"),
        ]
    ])
    result = preveure_consum_amb_model_existent(
        base, mes_objectiu="2024-04-01", data_origen="2024-04-15",
        politica_disponibilitat="emissio_aproximada", origen_camp_data_disponible="data_emissio",
    )
    assert result["ultim_mes_entrenament"].max() == pd.Timestamp("2024-03-01")
    assert result["politica_disponibilitat"].eq("emissio_aproximada").all()
    with pytest.raises(ValueError, match="procedència declarada"):
        preveure_consum_amb_model_existent(
            base, mes_objectiu="2024-04-01", data_origen="2024-04-15",
            politica_disponibilitat="acreditada", origen_camp_data_disponible="data_emissio",
        )


def test_uncertainty_adapter_keeps_margins_absent_without_compatible_residuals():
    predictions = pd.DataFrame([{"servei": "Gas", "horitzo_meses": 1, "import_prediccio_eur": 25.0}])
    result = afegir_marges_incertesa(predictions, pd.DataFrame())
    assert result.loc[0, "estat_marge"] == "marge_no_disponible"
    assert pd.isna(result.loc[0, "marge_central_inferior_eur"])


def test_synthetic_prediction_screen_renders_without_runtime_errors():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file("app_next/app.py", default_timeout=30).run()
    assert len(app.exception) == 0
    assert any("SINTÈTIQUES" in warning.value for warning in app.warning)
    assert any("no s'integra el candidat explicatiu provisional" in item.value.casefold()
               for item in app.caption)
    assert any("límits originals" in item.value.casefold() for item in app.caption)


def test_explanatory_diagnostic_screen_renders_from_local_session_data_only():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file("diagnostic_models_explicatius.py", default_timeout=15)
    app.session_state["invoice_test_df"] = pd.DataFrame([{
        "factura_id": "synthetic-water", "companyia": "Agbar", "servei": "Aigua",
        "numero_factura": "AG-TEST-1", "tipus_factura": "ordinaria",
        "data_inici": "2025-01-01", "data_fi": "2025-01-31",
        "data_emissio": "2025-02-02", "consum": 8.0, "unitat_consum": "m3",
        "import_total": 45.0,
    }])
    app.run()
    assert len(app.exception) == 0
    assert any("Cobertura per servei" in item.value for item in app.subheader)


def _parity_fixture():
    return pd.DataFrame([
        {"Date": "2024-12-31", "Tipus": "Income", "Categoria": "Nòmina", "Concepte": "Salaris", "Import": 80.0},
        {"Date": "2024-12-31", "Tipus": "Income", "Categoria": "Ajustos", "Concepte": "Regularització", "Import": -10.0},
        {"Date": "2025-01-03", "Tipus": "Income", "Categoria": "Nòmina", "Concepte": "Salaris", "Import": 100.0},
        {"Date": "2025-01-04", "Tipus": "Oci", "Categoria": "Cultura", "Concepte": "Cinema", "Import": 10.0},
        {"Date": "2025-01-05", "Tipus": "Oci", "Categoria": "Cultura", "Concepte": "Devolució", "Import": -5.0},
        {"Date": "2025-01-06", "Tipus": "Fixe", "Categoria": "Lloguer", "Concepte": "Lloguer", "Import": 20.0},
        {"Date": "2025-01-07", "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Aigua", "Import": -2.0},
        {"Date": "2025-02-01", "Tipus": "Income", "Categoria": "Nòmina", "Concepte": "Salaris", "Import": 0.0},
        {"Date": "2025-02-03", "Tipus": "Oci", "Categoria": "Cultura", "Concepte": "Ajust", "Import": 0.0},
        {"Date": "2025-02-04", "Tipus": "Fixe", "Categoria": "Lloguer", "Concepte": "Lloguer", "Import": -4.0},
        {"Date": "2025-03-01", "Tipus": "Fixe", "Categoria": None, "Concepte": "Regularització", "Import": 3.0},
    ])


def test_pure_legacy_references_preserve_formula_signs_missingness_and_periods():
    frame = _parity_fixture()
    assert legacy_metric_reference(frame, period="month", year=2025, month=1, tipus="Oci") == pytest.approx(5.0)
    assert legacy_metric_reference(frame, period="year", year=2025, tipus="Fixe") == pytest.approx(17.0)
    assert legacy_metric_reference(frame, period="all", categoria="Lloguer") == pytest.approx(16.0)
    assert pd.isna(legacy_metric_reference(frame, period="month", year=2025, month=4, tipus="Fixe"))

    summary = legacy_period_summary(frame).set_index("Mes")
    assert summary.loc["2025-01", "Despeses"] == pytest.approx(23.0)
    assert summary.loc["2025-01", "Balanç"] == pytest.approx(77.0)
    assert summary.loc["2025-01", "Esforç_pct"] == pytest.approx(23.0)
    assert pd.isna(summary.loc["2025-02", "Esforç_pct"])  # ingressos zero
    assert pd.isna(summary.loc["2025-03", "Ingressos"])
    assert pd.isna(summary.loc["2025-03", "Balanç"])
    assert "2025-04" not in summary.index  # cap mes buit sintètic

    matrix = annual_category_matrix(frame, year=2025).set_index("Categoria")
    assert matrix.loc["Lloguer", "Gener"] == pytest.approx(20.0)
    assert pd.isna(matrix.loc["Lloguer", "Abril"])
    concepts = concept_summary(frame, year=2025)
    assert concepts.loc[concepts["Concepte"].eq("Devolució"), "Import"].iloc[0] == pytest.approx(-5.0)
    fixed = fixed_concept_breakdown(frame, year=2025)
    assert set(fixed["Concepte"]) == {"Lloguer", "Aigua", "Regularització"}

    accum = historical_accumulation(frame)
    december = accum.loc[accum["Tipus"].eq("Income") & accum["Mes"].eq("2024-12"), "Acumulat"].iloc[0]
    january = accum.loc[accum["Tipus"].eq("Income") & accum["Mes"].eq("2025-01"), "Acumulat"].iloc[0]
    assert december == pytest.approx(70.0)
    assert january == pytest.approx(170.0)
    yearly = legacy_annual_summary(frame).set_index("Any")
    assert yearly.loc[2024, "Ingressos"] == pytest.approx(70.0)
    assert yearly.loc[2025, "Despeses"] == pytest.approx(22.0)


def test_combined_period_type_and_category_filters_match_independent_expected_rows():
    frame = _parity_fixture()
    selected = filter_transactions(frame, year=2025, month=1)
    selected = selected.loc[selected["Tipus"].eq("Fixe") & selected["Categoria"].eq("Serveis")]
    detail = concept_summary(selected)
    assert len(detail) == 1
    assert detail.loc[0, "Concepte"] == "Aigua"
    assert detail.loc[0, "Import"] == pytest.approx(-2.0)
    assert legacy_metric_reference(
        frame, period="month", year=2025, month=1, tipus="Fixe", categoria="Serveis"
    ) == pytest.approx(-2.0)


def test_local_csv_source_validates_schema_dates_amounts_and_preserves_input():
    movements_csv = (
        "Any;Mes;Dia;Tipus;Categoria;Concepte;Obs;Import\n"
        "2025;1;2;Fixe;Serveis;Aigua;No s'ha de mostrar;12,34\n"
        "2025;13;2;Fixe;;Ajust;;bad\n"
        ";;;Fixe;Serveis;;;\n"
    ).encode("utf-8")
    invoices_csv = (
        'companyia;servei;import_total;data_emissio;lectures\n'
        'Agbar;Aigua;45,50;2025-02-02;"[{""m3"": 8}]"\n'
        'Endesa;Electricitat;invàlid;data-incorrecta;\n'
        'Agbar;Aigua;;;\n'
    ).encode("utf-8")
    frame_before = movements_csv[:]
    snapshot = load_local_snapshot(movements_csv, invoices_csv)
    assert movements_csv == frame_before
    assert snapshot.source_kind == "local_csv"
    assert snapshot.schema_version == "finance-local-v1"
    assert snapshot.source_version == fingerprint_local_files(movements_csv, invoices_csv)
    assert snapshot.period_start == pd.Timestamp("2025-01-02")
    assert snapshot.period_end == pd.Timestamp("2025-01-02")
    assert len(snapshot.movements_raw_df) == 3
    assert snapshot.validation["dates_moviments_invalides"] == 1
    assert snapshot.validation["dates_moviments_absents"] == 1
    assert snapshot.validation["imports_moviments_invalides"] == 1
    assert snapshot.validation["imports_moviments_absents"] == 1
    assert snapshot.invoices_df.loc[0, "import_total"] == pytest.approx(45.5)
    assert isinstance(snapshot.invoices_df.loc[0, "lectures"], list)
    assert snapshot.validation["imports_factura_invalids"] == 1
    assert snapshot.validation["imports_factura_absents"] == 1
    assert snapshot.validation["dates_factura_invalides"] == 1
    assert pd.isna(snapshot.transactions_df.loc[1, "Date"])
    assert pd.isna(snapshot.transactions_df.loc[1, "Import"])
    assert "Obs" not in snapshot.transactions_df.columns or snapshot.transactions_df.loc[0, "Obs"] == "No s'ha de mostrar"


def test_local_source_requires_data_schema_and_invalidates_results_on_change():
    with pytest.raises(ValueError, match="Manquen columnes DATA"):
        load_local_snapshot(b"Any;Import\n2025;1,00\n")
    source_a = fingerprint_local_files(b"a")
    source_b = fingerprint_local_files(b"b")
    state = {"_app_next_source_version": source_a,
             "_app_next_result_baseline": {"source_version": source_a},
             "unrelated": 1}
    assert invalidate_dependent_results(state, source_b) is True
    assert "_app_next_result_baseline" not in state
    assert state["unrelated"] == 1
    assert state["_app_next_source_version"] == source_b


def test_display_period_does_not_trim_injected_model_training_movements():
    transactions = load_demo_transactions()
    movements = load_demo_payment_movements()
    snapshot = snapshot_from_frames(source_kind="synthetic", source_name="fixture",
                                    transactions=transactions, movements=movements)
    original_model_source = movements_for_model_training(snapshot)
    january_display = filter_transactions(snapshot.transactions_df, year=2026, month=1)
    february_display = filter_transactions(snapshot.transactions_df, year=2026, month=2)
    assert len(january_display) == len(february_display)
    assert len(original_model_source) > len(january_display)
    pd.testing.assert_frame_equal(movements_for_model_training(snapshot), movements)
    pd.testing.assert_frame_equal(original_model_source, movements)


def test_local_mode_screen_is_offline_and_does_not_fall_back_to_demo_forecast():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file("app_next/app.py", default_timeout=15).run()
    app.sidebar.radio[0].set_value("Fitxers locals").run()
    assert len(app.exception) == 0
    assert any("CSV de moviments" in item.proto.label for item in app.sidebar.get("file_uploader"))
    assert any("no s'ha carregat cap dada externa" in item.value.casefold() for item in app.info)


def test_pure_data_and_domain_imports_do_not_load_google_connectors():
    code = (
        "import sys; import app_next.domain.finance; import app_next.data.local_files; "
        "assert not any(name == 'auth' or name.startswith('gspread') for name in sys.modules)"
    )
    result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr


def test_original_tab_helpers_preserve_observed_periods_and_signed_amounts():
    from app_next.domain.finance import (
        historical_category_matrix, monthly_limit_table, period_category_series,
        period_concept_series, type_plot_overlays,
    )

    frame = pd.DataFrame([
        {"Date": "2025-01-03", "Tipus": "Oci", "Categoria": "Cultura", "Concepte": "Cinema", "Import": 10.0},
        {"Date": "2025-01-05", "Tipus": "Oci", "Categoria": "Menjar", "Concepte": "Restaurant", "Import": -2.0},
        {"Date": "2025-03-03", "Tipus": "Oci", "Categoria": "Cultura", "Concepte": "Cinema", "Import": 4.0},
        {"Date": "2025-03-08", "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Aigua", "Import": 25.0},
    ])
    limits = monthly_limit_table(frame, year=2025, month=1, limits={"Cultura": 20, "Menjar": 5},
                                 categories=["Cultura", "Menjar"])
    culture = limits.set_index("Categoria").loc["Cultura"]
    assert culture["Import"] == pytest.approx(10.0)
    assert culture["Límit"] == 20
    assert culture["Diferència"] == pytest.approx(10.0)
    assert culture["Trend"][-2:] == pytest.approx([10.0, 4.0])
    assert len(culture["Trend"]) == 6
    assert sum(pd.notna(value) for value in culture["Trend"]) == 2
    category_series = period_category_series(frame, year=2025, tipus="Oci")
    assert category_series["Import"].sum() == pytest.approx(12.0)
    concept_series = period_concept_series(frame, year=2025, categoria="Serveis", tipus="Fixe")
    assert concept_series.to_dict("records") == [{"Mes": "2025-03", "Concepte": "Aigua", "Import": 25.0}]
    history = historical_category_matrix(frame)
    assert history.set_index("Categoria").loc["Cultura", "2025"] == pytest.approx(14.0)
    overlay_source = pd.DataFrame([
        {"Date": "2025-01-03", "Tipus": "Income", "Categoria": "Feina", "Concepte": "Nòmina", "Import": 100.0},
        {"Date": "2025-01-04", "Tipus": "Oci", "Categoria": "Cultura", "Concepte": "Cinema", "Import": 30.0},
        {"Date": "2025-03-03", "Tipus": "Income", "Categoria": "Feina", "Concepte": "Nòmina", "Import": 100.0},
        {"Date": "2025-03-08", "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Aigua", "Import": 25.0},
    ])
    overlays = type_plot_overlays(overlay_source, period="month")
    assert overlays["Benefici acumulat"].tolist() == pytest.approx([70.0, 145.0])


def test_original_tabs_app_test_renders_without_external_sources():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file("app_next/app.py", default_timeout=15).run()
    assert len(app.exception) == 0
    assert [tab.label for tab in app.tabs] == [
        "Distribució mensual", "Vista anual", "Històric", "Models", "Configuració",
        "Prediccions", "Factures i consums",
    ]
    monthly, annual, history, models, *_ = app.tabs
    assert len(monthly.get("plotly_chart")) == 1
    assert len(annual.get("plotly_chart")) == 6
    assert len(history.get("plotly_chart")) == 5
    assert [len(tab.dataframe) for tab in (monthly, annual, history)] == [2, 2, 2]
    assert [row.label for row in monthly.expander] == ["Veure despeses"]
    assert not models.info

    app.sidebar.selectbox(key="app_next_display_month").set_value(1).run()
    assert not app.exception
    assert app.tabs[0].metric[0].value == "18,50 €"
    assert app.tabs[0].metric[0].delta == "18,50 €"
    annual_table = app.tabs[1].dataframe[0].value
    assert list(annual_table.index) == ["Income", "Oci", "Fixe", "Expenses", "Balance", "Esforç"]
    assert annual_table.loc["Balance", "Gener"] == pytest.approx(1440.1)






def test_parity_grid_and_tables_restore_zeros_across_year_boundaries():
    from datetime import date

    from app_next.domain.parity import balance_table, expense_table, monthly_grid, profit_series

    records = [
        ("2024-12-17", "Income", "Nomina", "Sou", 100),
        ("2024-12-18", "Oci", "Transport", "Metro", 20),
        ("2024-12-19", "Estalvi", None, "Traspàs", 5),
        ("2025-01-03", "Fixe", "Lloguer", "Quota", 30),
        ("2025-03-08", "Income", "Nomina", "Sou", 200),
        ("2025-03-09", "Oci", "Compres", "Retorn", -10),
    ]
    source = pd.DataFrame(records, columns=["Date", "Tipus", "Categoria", "Concepte", "Import"])
    grid = monthly_grid(source, today=date(2025, 3, 10))
    assert len(grid) == 13 * 5
    assert grid["Import"].sum() == 345
    assert list(grid.loc[grid["Any"].eq(2024), "Mes"].unique()) == [12]
    annual = grid.loc[grid["Any"].eq(2025)]
    monthly = balance_table(annual, period="Mes", periods=range(1, 4))
    assert monthly.loc["Balance"].tolist() == [-30, 0, 210]
    assert pd.isna(monthly.loc["Esforç", "Gener"])
    assert monthly.loc["Esforç", "Març"] == -5
    ocio = expense_table(annual, period="Mes", periods=[1, 2, 3], categories=["Transport", "Compres"])
    assert ocio.loc["Transport"].tolist() == [0, 0, 0, 0, 0]
    assert ocio.loc["Compres", "Mitja"] == pytest.approx(-10 / 3)
    history = balance_table(grid, period="Any", periods=[2024, 2025])
    assert history.loc["Balance"].tolist() == [80, 180]
    ocio_history = expense_table(grid, period="Any", periods=[2024, 2025], categories=["Transport", "Compres"])
    assert ocio_history.loc["Transport"].tolist() == [20, 0]
    assert ocio_history.loc["Compres"].tolist() == [0, -10]
    _, costs, profit = profit_series(grid, period="Any")
    assert costs.tolist() == [20, 20]
    assert profit.tolist() == [80, 260]


def test_parity_figures_restore_hover_and_current_year_overlay_scope():
    from app_next.parity_charts import monthly_ocio_chart, period_chart

    series = pd.DataFrame([
        (1, "Income", 1000), (1, "Oci", 50), (1, "Estalvi", 10),
        (2, "Income", 0), (2, "Oci", 20), (2, "Estalvi", 0),
        (3, "Income", 500), (3, "Oci", 0), (3, "Estalvi", 0),
    ], columns=["Mes", "Tipus", "Import"])
    chart = period_chart(series, period="Mes", level="Tipus", spacing=500, overlay_end=2)
    traces = {trace.name: trace for trace in chart.data}
    assert list(traces["Income"].x) == [1, 2, 3]
    assert traces["Income"].hovertemplate == "Income<br>%{customdata[0]}<extra></extra>"
    assert traces["Income"].customdata[0][0] == "1.000 €"
    assert traces["Despeses mean"].hoverinfo == "none"
    assert traces["Despeses mean"].hoveron == "fills"
    assert list(traces["Benefici acumulat"].y) == [950, 930]
    assert "Estalvi" not in traces
    assert chart.layout.xaxis.labelalias[1] == "Gener"
    assert list(chart.layout.yaxis.tickvals) == [0, 500, 1000]
    monthly = monthly_ocio_chart(pd.DataFrame({"Categoria": ["Transport", "Compres"], "Import": [0, 20]}))
    assert monthly.data[0].hovertemplate == "%{value:,.02f} €"
    assert list(monthly.data[1].x) == [0]

    historical = period_chart(pd.DataFrame({
        "Any": [2024, 2024, 2025], "Concepte": ["Aigua"] * 3, "Import": [40, -10, 0],
    }), period="Any", level="Concepte", spacing=50)
    assert historical.layout.barmode == "relative"
    assert list(historical.data[0].x) == [2024, 2024, 2025]
    assert list(historical.data[0].y) == [40, -10, 0]
    assert list(historical.layout.yaxis.tickvals) == [-50, 0, 50]


def test_parity_concepts_complete_current_year_without_changing_observed_average():
    from app_next.domain.parity import complete_concepts, monthly_concepts

    fixture = pd.DataFrame({
        "Date": pd.to_datetime(["2025-02-01", "2025-03-01", "2025-02-01", "2025-02-01"]),
        "Tipus": ["Fixe", "Fixe", "Income", "Income"],
        "Categoria": ["Serveis", "Serveis", "Nomina", "Nomina"],
        "Concepte": ["Aigua", "Gas", "Sou", "Extra"],
        "Import": [40, -5, 100, 25],
    })
    services = monthly_concepts(fixture, tipus="Fixe", category="Serveis")
    complete = complete_concepts(services).set_index(["Mes", "Concepte"])
    assert len(complete) == 24
    assert complete.loc[(2, "Gas"), "Import"] == 0
    assert complete.loc[(3, "Gas"), "Import"] == -5
    payroll = monthly_concepts(fixture, tipus="Income", category="Nomina")
    assert payroll["Import"].tolist() == [125]
    assert payroll["Concepte"].tolist() == ["SouExtra"]


def test_parity_renders_csv_shaped_fixture_with_only_income():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string("""
import pandas as pd
from app_next.ui import render

render(pd.DataFrame([{
    "Date": "2025-01-03", "Tipus": "Income", "Categoria": "Nomina",
    "Concepte": "Sou", "Import": 100.0,
}]))
""", default_timeout=20).run()
    assert not app.exception
    assert len(app.tabs[1].get("plotly_chart")) == 6
    assert len(app.tabs[2].get("plotly_chart")) == 5
    assert app.tabs[1].dataframe[0].value.loc["Balance", "Gener"] == 100


def test_cutoff_preserves_snapshot_and_model_source_and_signed_values():
    from datetime import date

    from app_next.data.local_files import load_local_snapshot
    from app_next.domain.parity import historic_duration, monthly_grid
    from app_next.services.data_sources import movements_for_model_training

    source = ("Any;Mes;Dia;Tipus;Categoria;Concepte;Import\n"
              "2026;12;20;Fixe;Serveis;;-1.234,56 €\n"
              "2027;1;1;Fixe;Serveis;Gas;2,50 €\n"
              "2026;1.5;2;Fixe;Serveis;Gas;- €\n"
              "2026;2;30;Fixe;Serveis;Gas;\n").encode()
    snapshot = load_local_snapshot(source, accounting_dash_zero=True)
    assert snapshot.validation["dates_moviments_invalides"] == 2
    assert snapshot.validation["imports_moviments_absents"] == 1
    assert snapshot.validation["guions_comptables_zero"] == 1
    assert len(snapshot.movements_raw_df) == 4
    assert movements_for_model_training(snapshot)["Any"].eq(2027).any()
    assert snapshot.period_end.year == 2027
    grid = monthly_grid(snapshot.transactions_df, today=date(2026, 12, 9))
    assert grid["Any"].tolist() == [2026]
    assert grid["Import"].tolist() == [-1234.56]
    assert historic_duration(snapshot.transactions_df)[2] == 31
    assert historic_duration(snapshot.transactions_df.iloc[:0]) == (None, None, None, None)
    day_one = snapshot.transactions_df.iloc[[1]]
    assert historic_duration(day_one)[2:] == (0, 0.0)


def test_historical_chart_preserves_months_signed_points_and_empty_labels():
    from app_next.domain.parity import monthly_concepts
    from app_next.parity_charts import historical_concept_chart

    frame = pd.DataFrame({
        "Date": pd.to_datetime(["2026-02-02", "2026-01-01", "2026-02-03", "2026-01-04"]),
        "Tipus": ["Fixe"] * 4, "Categoria": ["Serveis"] * 4,
        "Concepte": ["Aigua", "Aigua", "", None], "Import": [-12, 51, 8, 3],
    })
    points = monthly_concepts(frame, tipus="Fixe", category="Serveis")
    assert points["Import"].sum() == frame["Import"].sum()
    assert points.groupby("Mes")["Import"].sum().mean() == 25
    chart = historical_concept_chart(points, spacing=50)
    traces = {trace.name: trace for trace in chart.data}
    assert list(traces["Aigua"].x) == ["2026-01-01", "2026-02-01"]
    assert list(traces["Aigua"].y) == [51, -12]
    assert list(traces["(Concepte buit)"].y) == [8]
    assert list(traces["(Concepte nul)"].y) == [3]
    assert chart.layout.barmode == "relative"
    assert chart.layout.xaxis.type == "category"
    assert list(chart.layout.xaxis.categoryarray) == ["2026-01-01", "2026-02-01"]
    assert list(chart.layout.yaxis.tickvals) == [0, 50]
    assert list(chart.layout.yaxis.ticktext) == ["0 €", "50 €"]
    assert traces["Aigua"].hovertemplate == "Aigua<br>%{customdata[0]}<extra></extra>"
    assert list(traces["Aigua"].customdata[:, 0]) == ["51 €", "-12 €"]


@pytest.mark.parametrize("rows", ["X;1\nX;2", "Y;1", "X;-2", "X;bad", "X;"])
def test_local_limits_reject_entire_invalid_import(rows):
    from app_next.data.local_files import load_local_limits

    with pytest.raises(ValueError):
        load_local_limits(f"Categoria;Limit\n{rows}\n".encode(), ["X"])


def test_parity_csv_through_ui_with_limit_import_edit_and_detail_intersection():
    import json
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string("""
from datetime import date
from io import BytesIO
from unittest.mock import patch
import pandas as pd
import streamlit as st
from app_next.ui import render

data = '''Any;Mes;Dia;Tipus;Categoria;Concepte;Import
2026;1;2;Income;X;Sou;100,00 €
2026;1;5;Oci;X;Sortida;20,00 €
2026;1;7;Fixe;Serveis;;12,00 €
2026;2;1;Fixe;Serveis;;-2,00 €
2027;1;1;Oci;X;Futur;999,00 €
'''.encode()

def upload(label, **kwargs):
    if kwargs.get("key") == "app_next_movement_upload":
        return BytesIO(data)
    if kwargs.get("key") == "app_next_limit_upload":
        amount = "invalid" if st.session_state.get("invalid_limit") else "30,50"
        return BytesIO(f"Categoria;Limit\\nX;{amount}\\n".encode())
    return None

with patch.object(st.sidebar, "file_uploader", side_effect=upload):
    render(pd.DataFrame(), today=date(2026, 1, 10))
""", default_timeout=30)
    app.session_state["app_next_source_mode"] = "Fitxers locals"
    app.run()
    assert not app.exception
    monthly, annual, history, _, config, *_ = app.tabs
    assert annual.dataframe[0].value.loc["Balance", "Gener"] == 68
    assert annual.dataframe[1].value.loc["X", "Gener"] == 120
    assert history.dataframe[1].value.loc["X", 2026] == 120
    charts = [json.loads(chart.proto.spec) for chart in history.get("plotly_chart")]
    service = next(trace for fig in charts for trace in fig["data"] if trace.get("name") == "(Concepte buit)")
    assert service["x"] == ["2026-01-01", "2026-02-01"]

    app.sidebar.button[0].click().run()
    assert not app.exception
    assert app.tabs[0].dataframe[0].value.loc["X", "Limit"] == 30.50
    app.tabs[4].number_input[0].set_value(42.25).run()
    assert app.tabs[0].dataframe[0].value.loc["X", "Limit"] == 42.25
    app.session_state["invalid_limit"] = True
    app.sidebar.button[0].click().run()
    assert app.sidebar.error
    assert app.tabs[0].dataframe[0].value.loc["X", "Limit"] == 42.25
    assert any("42,25 €" in item.value for item in app.tabs[4].markdown)

    app.selectbox(key="app_next_month_type").set_value("Oci").run()
    app.selectbox(key="app_next_month_category").set_value("X").run()
    assert app.tabs[0].dataframe[1].value["Import"].tolist() == [20]


def test_savings_preserve_register_and_do_not_change_economic_series():
    from datetime import date

    from app_next.data.local_files import load_local_snapshot
    from app_next.domain.parity import balance_table, economic_grid, expense_table, monthly_grid, profit_series

    header = "Any;Mes;Dia;Tipus;Categoria;Concepte;Import\n"
    economic = ("2025;11;2;Income;X;Sou;100\n2025;11;3;Oci;X;Sortida;24\n"
                "2026;1;2;Income;X;Sou;90\n2026;1;3;Fixe;X;Quota;10\n")
    transfers = ("2024;2;2;Estalvi;X;Traspas;15\n2025;11;4;Estalvi;;Traspas;9\n"
                 "2025;11;5;Estalvi;<NULL>;Traspas;-3\n2025;12;1;Estalvi;X;Traspas;-8\n"
                 "2026;1;4;Estalvi;X;Traspas;12\n")
    source = load_local_snapshot((header + economic + transfers).encode(), null_token="<NULL>")
    raw = source.movements_raw_df.query('Tipus == "Estalvi"')
    labels = raw["Categoria"].tolist()
    assert labels[:2] == ["X", ""]
    assert pd.isna(labels[2])
    assert labels[3:] == ["X", "X"]
    assert raw["Import"].tolist() == [15, 9, -3, -8, 12]
    original = source.transactions_df.copy(deep=True)
    today = date(2026, 2, 2)
    register = monthly_grid(original, today=today)
    assert register.query('Tipus == "Estalvi"')["Import"].sum() == 25
    grid = economic_grid(original, today=today)
    only_economic = load_local_snapshot((header + economic).encode())
    pd.testing.assert_frame_equal(grid, economic_grid(only_economic.transactions_df, today=today))
    assert profit_series(grid, period="Any")[2].tolist() == [76, 156]
    current = grid.loc[grid["Any"].eq(2025)]
    assert profit_series(current, period="Mes")[2].tolist() == [76, 76]
    balances = balance_table(grid, period="Any", periods=[2025, 2026]).loc["Balance"]
    assert balances.tolist() == [76, 80]
    assert expense_table(grid, period="Any", periods=[2025, 2026], categories=["X"]).loc["X"].tolist() == [124, 100]
    savings_only = original.loc[original["Tipus"].eq("Estalvi")]
    assert economic_grid(savings_only, today=today).empty
    assert profit_series(monthly_grid(savings_only, today=today), period="Any")[2].empty
    pd.testing.assert_frame_equal(source.transactions_df, original)


def test_savings_remain_in_ui_detail_and_are_excluded_from_actual_plotly_traces():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string("""
from datetime import date
from unittest.mock import patch
import pandas as pd
import streamlit as st
from app_next.ui import render

frame = pd.DataFrame([
    ("2025-01-03", "Income", "X", "Sou", 100),
    ("2025-01-04", "Oci", "X", "Sortida", 30),
    ("2025-01-05", "Estalvi", "X", "Traspas", 12),
    ("2026-01-03", "Income", "X", "Sou", 40),
    ("2026-01-05", "Estalvi", "", "Traspas", -7),
], columns=["Date", "Tipus", "Categoria", "Concepte", "Import"])
draw = st.plotly_chart

def record(fig, *args, **kwargs):
    key = kwargs.get("key")
    if key in {"annual_types", "history_types"}:
        st.session_state[key] = {trace.name: (list(trace.x), list(trace.y)) for trace in fig.data}
    return draw(fig, *args, **kwargs)

with patch.object(st, "plotly_chart", side_effect=record):
    render(frame, today=date(2026, 2, 2))
""", default_timeout=30).run()
    assert not app.exception
    annual, history = (app.session_state[key] for key in ("annual_types", "history_types"))
    assert "Estalvi" not in annual and "Estalvi" not in history
    assert annual["Benefici acumulat"] == ([1, 2], [40, 40])
    assert history["Benefici acumulat"] == ([2025, 2026], [70, 110])
    assert app.tabs[2].dataframe[0].value.loc["Balance"].tolist() == [70, 40]
    app.sidebar.selectbox(key="app_next_display_month").set_value(1).run()
    app.selectbox(key="app_next_month_type").set_value("Estalvi").run()
    assert app.tabs[0].dataframe[1].value["Import"].tolist() == [-7]
