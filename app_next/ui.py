"""Streamlit presentation layer; data and domain calculations stay injectable."""
from __future__ import annotations

import calendar
from datetime import date

import pandas as pd
import streamlit as st

from app_next.data.local_files import invalidate_dependent_results, load_local_limits, load_local_snapshot
from app_next.data.contracts import snapshot_from_frames
from app_next.domain.finance import filter_transactions, format_eur_catalan, month_label_ca
from app_next.domain.parity import (
    balance_table,
    complete_concepts,
    expense_table,
    historic_duration,
    monthly_concepts,
    economic_grid,
    economic_movements,
)
from app_next.parity_charts import historical_concept_chart, monthly_ocio_chart, period_chart, title_eur
from app_next.services.forecasts import preveure_baseline_pagaments
from app_next.services.data_sources import movements_for_model_training


def _sum_for(frame, tipus):
    return frame.loc[frame["Tipus"].eq(tipus), "Import"].sum()


def _ratio(numerator, denominator):
    return numerator * 100 / denominator if denominator else float("nan")


def _percentage(value):
    return "—" if pd.isna(value) else format_eur_catalan(value).replace("€", "%")


def _difference_color(value):
    return f"color: {'red' if value < 0 else 'green' if value > 0 else 'yellow'}"


def _balance_display(table):
    return (table.style.format(format_eur_catalan)
            .format(_percentage, subset=pd.IndexSlice[["Esforç"], :])
            .map(_difference_color, subset=pd.IndexSlice[["Balance"], :]))


def _source_inputs(demo_transactions: pd.DataFrame, demo_movements: pd.DataFrame | None):
    source_mode = st.sidebar.radio("Font de dades", ["Demo sintètica", "Fitxers locals"], key="app_next_source_mode")
    if source_mode == "Demo sintètica":
        snapshot = snapshot_from_frames(
            source_kind="synthetic", source_name="Fixture sintètic integrat",
            transactions=demo_transactions, movements=demo_movements,
            schema_version="app-next-v1",
        )
        return (snapshot.transactions_df.copy(deep=True), movements_for_model_training(snapshot),
                snapshot, snapshot.source_version,
                "DADES SINTÈTIQUES DE DEMOSTRACIÓ — no són dades reals ni previsions operatives.")

    st.sidebar.caption("La càrrega és local. No s'accedeix a Google Sheets, Drive ni secrets.")
    movement_upload = st.sidebar.file_uploader("CSV de moviments DATA", type=["csv"], key="app_next_movement_upload")
    invoice_upload = st.sidebar.file_uploader("CSV estructurat de factures (opcional)", type=["csv"], key="app_next_invoice_upload")
    dash_zero = st.sidebar.checkbox("Interpreta el guió comptable de DATA com a zero",
                                      key="app_next_dash_zero")
    if movement_upload is None:
        return None, None, None, "local_csv_pendent", ""
    try:
        snapshot = load_local_snapshot(
            movement_upload.getvalue(),
            invoice_upload.getvalue() if invoice_upload is not None else None,
            accounting_dash_zero=dash_zero,
        )
    except (ValueError, TypeError, UnicodeError, pd.errors.ParserError) as exc:
        st.error(f"No s'han pogut validar els fitxers locals: {exc}")
        return None, None, None, "local_csv_invalid", ""
    invalidate_dependent_results(st.session_state, snapshot.source_version)
    return (snapshot.transactions_df.copy(deep=True), movements_for_model_training(snapshot),
            snapshot, snapshot.source_version, "")


def render(transactions: pd.DataFrame, payment_movements: pd.DataFrame | None = None,
           *, today: date | None = None) -> None:
    st.set_page_config(page_title="Finances · prototip", layout="wide", page_icon="📊",
                       initial_sidebar_state="collapsed")
    st.title("Finances · prototip independent")
    transactions, payment_movements, snapshot, source_version, source_warning = _source_inputs(
        transactions, payment_movements
    )
    if transactions is None:
        st.info("Selecciona un CSV de moviments per carregar la font local. No s'ha carregat cap dada externa.")
        st.caption("El prototip no escriu fitxers ni serveis; els fitxers seleccionats només s'utilitzen en aquesta sessió.")
        return

    if source_warning:
        st.warning(source_warning)
    elif snapshot is not None and snapshot.source_kind == "local_csv":
        st.success(f"Font local: CSV seleccionat · esquema {snapshot.schema_version} · versió {snapshot.source_version[:12]}")
        period_label = "sense dates vàlides" if snapshot.period_start is None else (
            f"{snapshot.period_start:%Y-%m-%d} – {snapshot.period_end:%Y-%m-%d}"
        )
        st.caption(f"Rang observat: {period_label}; no acredita completesa. Carregat UTC: {snapshot.loaded_at_utc:%Y-%m-%d %H:%M}.")
        st.write({"moviments": snapshot.validation["documents_moviments"],
                  "dates_invàlides": snapshot.validation["dates_moviments_invalides"],
                  "dates_absents": snapshot.validation["dates_moviments_absents"],
                  "imports_invàlids": snapshot.validation["imports_moviments_invalides"],
                  "imports_absents": snapshot.validation["imports_moviments_absents"],
                  "imports_zero": snapshot.validation["imports_moviments_zero"],
                  "guions_comptables_zero": snapshot.validation["guions_comptables_zero"],
                  "factures_carregades": snapshot.validation["documents_factura"],
                  "imports_factura_invàlids": snapshot.validation["imports_factura_invalids"],
                  "imports_factura_absents": snapshot.validation["imports_factura_absents"],
                  "dates_factura_invàlides": snapshot.validation["dates_factura_invalides"]})
        if snapshot.validation["camps_factura_absents"] != ["export_de_factures_no_carregat"]:
            st.caption(f"Columnes absents/opcionals de l'export de factures: {snapshot.validation['camps_factura_absents']}")

    prepared = transactions.copy(deep=True)
    prepared["Date"] = pd.to_datetime(prepared["Date"], errors="coerce")
    prepared["Import"] = pd.to_numeric(prepared["Import"], errors="coerce")
    available_years = sorted(prepared["Date"].dropna().dt.year.unique().tolist())
    if not available_years:
        st.warning("No hi ha dates vàlides per mostrar moviments.")
        return

    current_date = today or date.today()
    st.sidebar.markdown("### Període de visualització")
    default_year = current_date.year if current_date.year in available_years else available_years[-1]
    year = st.sidebar.selectbox("Any visible", available_years, index=available_years.index(default_year),
                                key="app_next_display_year")
    month = st.sidebar.selectbox("Mes visible", list(range(1, 13)), index=current_date.month - 1,
                                 format_func=month_label_ca, key="app_next_display_month")
    original_monthly, original_annual, original_history, original_models, original_config, \
        predictions_tab, invoices_tab = st.tabs([
            "Distribució mensual", "Vista anual", "Històric", "Models", "Configuració",
            "Prediccions", "Factures i consums",
        ])

    grid = economic_grid(prepared, today=current_date)
    annual = grid.loc[grid["Any"].eq(year)]
    current = annual.loc[annual["Mes"].eq(month)]
    previous_month = pd.Period(year=int(year), month=month, freq="M") - 1
    previous = grid.loc[grid["Any"].eq(previous_month.year) & grid["Mes"].eq(previous_month.month)]
    categories = sorted(grid.loc[grid["Tipus"].eq("Oci"), "Categoria"].unique())
    concept_data = {
        category: monthly_concepts(prepared, tipus=tipus, category=category)
        for category, tipus in [("Lloguer", "Fixe"), ("Serveis", "Fixe"), ("Nomina", "Income")]
    }
    limit_upload = st.sidebar.file_uploader("CSV de límits (opcional)", type=["csv"], key="app_next_limit_upload")
    if st.sidebar.button("Aplica els límits del CSV", disabled=limit_upload is None):
        try:
            limits = load_local_limits(limit_upload.getvalue(), categories)
        except ValueError as exc:
            st.sidebar.error(f"No s'han carregat els límits: {exc}")
        else:
            for category, value in limits.items():
                st.session_state[f"app_next_limit_{category}"] = value
            st.sidebar.success("Límits carregats a la sessió.")

    with original_monthly:
        st.subheader(f"{month_label_ca(month)} {year}")
        income, ocio, fixe = (_sum_for(current, kind) for kind in ("Income", "Oci", "Fixe"))
        prev_income, prev_ocio, prev_fixe = (_sum_for(previous, kind) for kind in ("Income", "Oci", "Fixe"))
        expenses = ocio + fixe
        metric_cols = st.columns(4)
        for col, label, amount, prior in zip(metric_cols, ["Oci", "Fixe"], [ocio, fixe], [prev_ocio, prev_fixe]):
            col.metric(label, format_eur_catalan(amount), delta=format_eur_catalan(amount - prior), delta_color="inverse")
            if expenses:
                col.metric(f"Percentatge {label}", _percentage(_ratio(amount, expenses)), label_visibility="hidden")
        metric_cols[2].metric("Despesa mensual", format_eur_catalan(expenses),
                              delta=format_eur_catalan(expenses - prev_ocio - prev_fixe), delta_color="inverse")
        metric_cols[2].metric("Esforç econòmic", _percentage(_ratio(expenses, income or prev_income)))
        if month == current_date.month:
            days = calendar.monthrange(current_date.year, current_date.month)[1]
            projected = ocio * days / current_date.day + fixe
            metric_cols[3].metric("Previsió gast mensual", format_eur_catalan(projected),
                                  delta=format_eur_catalan(prev_income - projected))
        else:
            metric_cols[3].metric("Balanç mensual", format_eur_catalan(income - expenses))
        metric_cols[3].metric("Gast promig diari", format_eur_catalan(ocio / current_date.day))

        left, right = st.columns(2)
        monthly_ocio = (current.loc[current["Tipus"].eq("Oci")].set_index("Categoria")
                        .reindex(categories, fill_value=0).reset_index())
        left.plotly_chart(monthly_ocio_chart(monthly_ocio), width="stretch", key="monthly_ocio")
        if categories:
            limits = {name: st.session_state.get(f"app_next_limit_{name}", 0) for name in categories}
            rows = (current.groupby("Categoria")["Import"].sum().reindex(categories, fill_value=0)
                    .sort_values(ascending=False).to_frame())
            monthly_category_total = rows["Import"].sum()
            rows["Percentatge"] = rows["Import"].map(lambda amount: _ratio(amount, monthly_category_total))
            rows["Limit"] = pd.Series(limits)
            rows["Diff"] = rows["Limit"] - rows["Import"]
            economic = economic_movements(prepared)
            earlier = economic.loc[economic["Date"].lt(pd.Timestamp(current_date)) &
                                   economic["Categoria"].isin(categories)].copy()
            earlier["Mes"] = earlier["Date"].dt.to_period("M")
            trends = (earlier.groupby(["Categoria", "Mes"])["Import"].sum()
                      .groupby(level=0).agg(lambda values: values.tail(6).tolist()))
            trend_values = [trends.get(category, []) for category in rows.index]
            rows["Trend"] = [[None] * (6 - len(values)) + values for values in trend_values]
            styled = (rows.style.format(format_eur_catalan, subset=["Import", "Limit", "Diff"])
                      .format(_percentage, subset=["Percentatge"]).map(_difference_color, subset=["Diff"])
                      .background_gradient(cmap="RdYlGn_r", subset=["Percentatge"], vmin=0, vmax=100))
            right.dataframe(styled, width="stretch",
                            column_config={"Trend": st.column_config.LineChartColumn("Últims 6 mesos", y_min=0)})

        with st.expander("Veure despeses"):
            detail_cols = st.columns(2)
            types = sorted(prepared["Tipus"].dropna().unique())
            selected_type = detail_cols[0].selectbox("Tipus", types, index=None, key="app_next_month_type",
                                                      placeholder="Filtrar per tipus")
            source = prepared if selected_type is None else prepared.loc[prepared["Tipus"].eq(selected_type)]
            cats = categories if selected_type is None else sorted(source["Categoria"].dropna().unique())
            selected_category = detail_cols[1].selectbox("Categoria", cats, index=None, key="app_next_month_category",
                                                          placeholder="Filtrar per categoria")
            detail = filter_transactions(source, year=year, month=month)
            columns = ["Date", "Import", "Tipus", "Categoria", "Concepte"]
            if selected_category is not None:
                detail = detail.loc[detail["Categoria"].eq(selected_category)]
                columns = ["Date", "Import", "Concepte"]
            st.dataframe(detail[columns].style.format(format_eur_catalan, subset=["Import"]),
                         hide_index=True, width="stretch",
                         column_config={"Date": st.column_config.DateColumn("Data", format="DD/MM/YYYY")})

    with original_annual:
        st.subheader(f"Balanç anual {year}")
        prior = grid.loc[grid["Any"].eq(year - 1)]
        income, ocio, fixe = (_sum_for(annual, kind) for kind in ("Income", "Oci", "Fixe"))
        prev_ocio, prev_fixe = (_sum_for(prior, kind) for kind in ("Oci", "Fixe"))
        expenses = ocio + fixe
        cols = st.columns(4)
        for col, label, amount, prior_amount in zip(cols, ["Oci", "Fixe"], [ocio, fixe], [prev_ocio, prev_fixe]):
            col.metric(label, format_eur_catalan(amount), delta=format_eur_catalan(amount - prior_amount),
                       delta_color="inverse")
            col.metric(f"Percentatge {label}", _percentage(_ratio(amount, expenses)), label_visibility="hidden")
        cols[2].metric("Despesa anual", format_eur_catalan(expenses),
                       delta=format_eur_catalan(expenses - prev_ocio - prev_fixe), delta_color="inverse")
        cols[2].metric("Esforç econòmic", _percentage(_ratio(expenses, income)))
        cols[3].metric("Balanç anual", format_eur_catalan(income - expenses))
        cols[3].metric("Gast promig mensual", format_eur_catalan(expenses / current_date.month))

        last_month = current_date.month if year == current_date.year else 12
        types = annual.groupby(["Mes", "Tipus"], as_index=False)["Import"].sum()
        st.plotly_chart(period_chart(types, period="Mes", level="Tipus", spacing=1000,
                                     overlay_end=last_month), width="stretch", key="annual_types")
        st.dataframe(_balance_display(balance_table(annual, period="Mes", periods=range(1, last_month + 1))),
                     width="stretch")
        st.header("Fixe", divider="gray")
        fixed = annual.loc[annual["Tipus"].eq("Fixe")]
        st.plotly_chart(period_chart(fixed, period="Mes", level="Categoria", spacing=200, kind="Fixe"),
                        width="stretch", key="annual_fixed")
        fixed_totals = fixed.groupby("Mes")["Import"].sum()
        st.write(f"El gast promig fixe l'últim any ha estat de **{title_eur(fixed_totals[fixed_totals.ne(0)].mean())}**.")

        for col, category, spacing in zip(st.columns(2), ["Lloguer", "Serveis"], [200, 20]):
            with col:
                st.markdown(f"### {category}")
                observed = concept_data[category].loc[concept_data[category]["Any"].eq(year)]
                values = complete_concepts(observed) if year == current_date.year else observed
                st.plotly_chart(period_chart(values, period="Mes", level="Concepte", spacing=spacing, kind=category),
                                width="stretch", key=f"annual_{category}")
                mean = title_eur(observed.groupby("Mes")["Import"].sum().mean())
                if category == "Lloguer":
                    st.write(f"El gast promig en lloguer l'últim any ha estat de **{mean}**.")
                else:
                    means = observed.groupby("Concepte")["Import"].mean()
                    electricitat, aigua, gas, wifi = (
                        title_eur(means.get(service, float("nan")))
                        for service in ["Electricitat", "Aigua", "Gas", "WiFi"]
                    )
                    st.write(f"El gast promig durant l'últim any en serveis ha estat de **{mean}**; "
                             f"dels quals **{electricitat}** han estat de l'*electricitat*, "
                             f"**{aigua}** de l'*aigua*, **{gas}** del *gas* i **{wifi}** del WiFi.")

        st.header("Oci", divider="gray")
        leisure = annual.loc[annual["Tipus"].eq("Oci")]
        st.plotly_chart(period_chart(leisure, period="Mes", level="Categoria", spacing=500), width="stretch", key="annual_ocio")
        leisure_totals = leisure.groupby("Mes")["Import"].sum()
        st.write(f"El gast promig en oci l'últim any ha estat de **{title_eur(leisure_totals[leisure_totals.ne(0)].mean())}**.")
        expense_month_limit = last_month - int(year == current_date.year and current_date.day == 1)
        elapsed_periods = annual.loc[annual["Mes"].le(expense_month_limit), "Mes"].unique()
        expenses_by_month = expense_table(annual, period="Mes", periods=elapsed_periods, categories=categories)
        styled = expenses_by_month.style.format(format_eur_catalan)
        if not expenses_by_month.empty and len(elapsed_periods):
            styled = styled.background_gradient(cmap="RdYlGn_r", axis=0)
        st.dataframe(styled, width="stretch")

        st.header("Ingressos", divider="gray")
        payroll = concept_data["Nomina"]
        payroll_year = payroll.loc[payroll["Any"].eq(year)]
        values = complete_concepts(payroll_year) if year == current_date.year else payroll_year
        st.plotly_chart(period_chart(values, period="Mes", level="Concepte", spacing=1000), width="stretch", key="annual_income")
        st.columns(3)[1].write(f"L'ingrés promig els últims 12 mesos ha estat de **{title_eur(payroll['Import'].tail(12).mean())}**.")

    with original_history:
        st.subheader("Balanç històric")
        income, ocio, fixe = (_sum_for(grid, kind) for kind in ("Income", "Oci", "Fixe"))
        expenses = ocio + fixe
        _, _, _, divisor = historic_duration(prepared)
        cols = st.columns(4)
        for col, label, amount in zip(cols, ["Oci", "Fixe"], [ocio, fixe]):
            col.metric(label, format_eur_catalan(amount))
            col.metric(f"Percentatge {label}", _percentage(_ratio(amount, expenses)), label_visibility="hidden")
        cols[2].metric("Despesa total", format_eur_catalan(expenses))
        cols[2].metric("Esforç econòmic", _percentage(_ratio(expenses, income)))
        cols[3].metric("Balanç", format_eur_catalan(income - expenses))
        cols[3].metric("Gast promig anual", format_eur_catalan(expenses / divisor if divisor else pd.NA))

        yearly = grid.groupby(["Any", "Tipus", "Categoria"], as_index=False)["Import"].sum()
        types = yearly.groupby(["Any", "Tipus"], as_index=False)["Import"].sum()
        st.plotly_chart(period_chart(types, period="Any", level="Tipus", spacing=5000), width="stretch", key="history_types")
        years = yearly["Any"].unique()
        st.dataframe(_balance_display(balance_table(yearly, period="Any", periods=years)), width="stretch")
        st.header("Fixe", divider="gray")
        fixed = yearly.loc[yearly["Tipus"].eq("Fixe")]
        st.plotly_chart(period_chart(fixed, period="Any", level="Categoria", spacing=2000, kind="Fixe"),
                        width="stretch", key="history_fixed")
        for col, category, spacing in zip(st.columns(2), ["Lloguer", "Serveis"], [200, 50]):
            with col:
                st.markdown(f"### {category}")
                st.plotly_chart(historical_concept_chart(concept_data[category], spacing=spacing),
                                width="stretch", key=f"history_{category}")
        st.header("Oci", divider="gray")
        leisure = yearly.loc[yearly["Tipus"].eq("Oci")]
        st.plotly_chart(period_chart(leisure, period="Any", level="Categoria", spacing=5000), width="stretch", key="history_ocio")
        direction = st.radio("Gradient direction", ["Per categoria", "Per any"], horizontal=True,
                             key="app_next_history_gradient")
        history_table = expense_table(yearly, period="Any", periods=years, categories=categories)
        styled = history_table.style.format(format_eur_catalan)
        if not history_table.empty:
            styled = styled.background_gradient(cmap="OrRd", axis=1 if direction == "Per categoria" else 0)
        st.dataframe(styled, width="stretch")

    with original_models:
        st.markdown("### Models")

    with original_config:
        st.subheader("Configuració")
        st.markdown("Límits")
        st.caption("Els límits originals es llegien/desaven al full extern `limits`. Aquí només es poden configurar a la sessió actual; no es llegeix ni s'escriu cap servei.")
        all_ocio_categories = categories
        limit_cols = st.columns(4)
        for index, category in enumerate(all_ocio_categories):
            key = f"app_next_limit_{category}"
            if key not in st.session_state:
                st.session_state[key] = 0.0
            with limit_cols[index % 4]:
                st.number_input(category, min_value=0.0, step=1.0, key=key,
                                help="Límit mensual local; es perd en tancar la sessió.")
        total_limits = sum(st.session_state.get(f"app_next_limit_{category}", 0) for category in all_ocio_categories)
        st.write(f"La quantitat total considerada pels límits és de {format_eur_catalan(total_limits)}.")

    with predictions_tab:
        st.subheader("Baseline de moviments registrats")
        if payment_movements is None or payment_movements.empty:
            st.info("No hi ha moviments complets carregats. No es genera cap predicció.")
        else:
            movement_dates = pd.to_datetime(
                payment_movements[["Any", "Mes", "Dia"]].rename(columns={"Any": "year", "Mes": "month", "Dia": "day"}),
                errors="coerce",
            ).dropna()
            default_origin = movement_dates.max().date() if not movement_dates.empty else pd.Timestamp.today().date()
            if snapshot is not None and snapshot.period_start is not None:
                available_history = f"{snapshot.period_start:%Y-%m} a {snapshot.period_end:%Y-%m}"
            else:
                available_history = "rang observat als moviments seleccionats"
            st.caption(f"Històric disponible: {available_history}. El baseline aplica la mostra prioritària des de 2023-07 i el seu retard de completitud d'1 mes; les finestres internes del model no es canvien aquí.")
            st.caption("Període de visualització, període d'entrenament, data d'origen i horitzó són controls/conceptes separats; el filtre visual no retalla l'històric del model.")
            origin = st.date_input("Data d'origen del model", value=default_origin, key="app_next_forecast_origin")
            horizon = st.slider("Horitzó predictiu (mesos)", min_value=1, max_value=12, value=6,
                                key="app_next_forecast_horizon")
            if st.button("Calcular baseline amb aquesta font", key="app_next_run_forecast"):
                forecast = preveure_baseline_pagaments(
                    payment_movements.copy(deep=True), data_referencia=origin,
                    horitzo_meses=horizon, retard_mesos_complets=1,
                )
                forecast["font_versio"] = source_version
                st.session_state["_app_next_result_baseline"] = {
                    "source_version": source_version,
                    "data": forecast.copy(deep=True),
                }
            stored = st.session_state.get("_app_next_result_baseline")
            if isinstance(stored, dict) and stored.get("source_version") == source_version:
                forecast = stored["data"]
                st.dataframe(forecast, hide_index=True, width="stretch")
                if not forecast.empty:
                    monthly = forecast.pivot_table(index="mes_objectiu", columns="servei",
                                                   values="import_prediccio_eur", aggfunc="sum")
                    st.line_chart(monthly)
            st.caption("Només s'aplica el baseline consolidat. Els valors són prediccions de moviments registrats, no pagaments bancaris confirmats; no s'integra el candidat explicatiu provisional.")

    with invoices_tab:
        st.subheader("Factures i consums")
        if snapshot is None or snapshot.invoices_df.empty:
            st.info("Per veure aquest resum, tria Fitxers locals i carrega un CSV de factures. No es llegeixen PDFs ni serveis externs.")
        else:
            invoices = snapshot.invoices_df.copy(deep=True)
            service_col = "servei" if "servei" in invoices else None
            company_col = "companyia" if "companyia" in invoices else None
            group_cols = [col for col in (service_col, company_col) if col]
            if group_cols:
                amount_summary = invoices.groupby(group_cols, dropna=False)["import_total"].agg(
                    documents="size", import_documental=lambda values: values.sum(min_count=1)
                ).reset_index()
                st.write(amount_summary)
            else:
                st.write({"documents": len(invoices),
                          "import_documental": invoices["import_total"].sum(min_count=1)})
            date_fields = [c for c in ("data_inici", "data_fi", "data_emissio", "data_carrec_prevista") if c in invoices]
            coverage_rows = [{"camp": field, "documents_informats": int(invoices[field].notna().sum())}
                             for field in ["factura_id", "fitxer_id", "hash_pdf", "numero_factura", *date_fields,
                                           "classificacio_document", "causa_ajust_documental"] if field in invoices]
            st.write(pd.DataFrame(coverage_rows))
            st.caption("Import documental no equival a import pagat. Aquesta pantalla no activa el candidat explicatiu ni concilia documents.")

    st.divider()
    st.caption("Prototip per revisar arquitectura i navegació. No substitueix visavis_v8.py ni està aprovat per desplegar.")
