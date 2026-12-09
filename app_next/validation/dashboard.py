"""Mètriques, taules i diagnòstics del dashboard per a l'informe."""
import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from .reference import ZERO, annual_category_cells, mean, month_start, ratio, sum_values


def split_grid(grid):
    groups = defaultdict(dict)
    for (period, kind, category), value in (grid or {}).items():
        groups[period][kind, category] = value
    return groups


def totals(entries):
    groups = defaultdict(list)
    for (kind, _), value in entries.items():
        groups[kind].append(value)
    income, ocio, fixe = (sum_values(groups[kind]) for kind in ("Income", "Oci", "Fixe"))
    expenses = ocio + fixe
    return income, ocio, fixe, expenses, income - expenses


def summary(entries):
    income, ocio, fixe, expenses, balance = totals(entries)
    return dict(zip(["Income", "Oci", "Fixe", "Expenses", "Balance", "Esforç"],
                    [income, ocio, fixe, expenses, balance, ratio(100 * expenses, income)]))


def metrics(monthly, annual, months, years, today, schedule):
    month_groups, year_groups = split_grid(monthly), split_grid(annual)
    result = {}
    if monthly is None:
        return result
    for period in months:
        prev = month_start(period - timedelta(days=1)) if period > date.min else period
        inc, ocio, fixe, expense, balance = totals(month_groups[period])
        prev_inc, prev_ocio, prev_fixe, prev_exp, _ = totals(month_groups[prev])
        values = {
            "MON-MET-01": {"Import": ocio, "Delta": ocio - prev_ocio},
            "MON-MET-02": {"Percentatge": ratio(100 * ocio, expense)},
            "MON-MET-03": {"Import": fixe, "Delta": fixe - prev_fixe},
            "MON-MET-04": {"Percentatge": ratio(100 * fixe, expense)},
            "MON-MET-05": {"Import": expense, "Delta": expense - prev_exp},
            "MON-MET-06": {"Esforç": ratio(100 * expense, inc or prev_inc)},
            "MON-MET-09": {"Mitja": ocio / today.day},
        }
        if period.month == today.month:
            projected = ocio * calendar.monthrange(today.year, today.month)[1] / today.day + fixe
            values["MON-MET-07"] = {"Previsio": projected, "Delta": prev_inc - projected}
        else:
            values["MON-MET-08"] = {"Balance": balance}
        for item, fields in values.items():
            result.update({(item, period, metric): value for metric, value in fields.items()})
    for year in years:
        period = date(year, 1, 1)
        inc, ocio, fixe, expense, balance = totals(year_groups[period])
        prev = date(year - 1, 1, 1) if year > 1 else period
        _, prev_ocio, prev_fixe, prev_exp, _ = totals(year_groups[prev])
        values = {
            "ANN-MET-01": {"Import": ocio, "Delta": ocio - prev_ocio, "Percentatge": ratio(100 * ocio, expense)},
            "ANN-MET-02": {"Import": fixe, "Delta": fixe - prev_fixe, "Percentatge": ratio(100 * fixe, expense)},
            "ANN-MET-03": {"Import": expense, "Delta": expense - prev_exp, "Esforç": ratio(100 * expense, inc)},
            "ANN-MET-04": {"Balance": balance, "Mitja": expense / today.month},
        }
        for item, kind in [("ANN-MET-05", "Fixe"), ("ANN-MET-07", "Oci")]:
            monthly_values = [sum_values(amount for (typ, _), amount in entries.items() if typ == kind)
                              for month, entries in month_groups.items() if month.year == year]
            values[item] = {"Mitja": mean(value for value in monthly_values if value)}
        for item, fields in values.items():
            result.update({(item, period, metric): value for metric, value in fields.items()})
    inc, ocio, fixe, expense, balance = totals(
        {(kind, (period, cat)): value for (period, kind, cat), value in monthly.items()}
    )
    fields = {
        "HIS-MET-01": {"Oci": ocio, "Fixe": fixe, "Expenses": expense,
                       "Oci_pct": ratio(100 * ocio, expense), "Fixe_pct": ratio(100 * fixe, expense)},
        "HIS-MET-02": {"Esforç": ratio(100 * expense, inc)},
        "HIS-MET-03": dict(zip(["Primera_data", "Darrera_data", "Dies", "Divisor", "Mitja"], schedule))
                      | {"Balance": balance},
    }
    for item, values in fields.items():
        result.update({(item, "historic", key): value for key, value in values.items()})
    return result


def duration(grid, rows, today, *, observed_start=False):
    first = min((period for period, _, _ in grid if period < today), default=None)
    if observed_start:
        first_date = min((row["period"] for row in rows if row["period"] is not None), default=None)
        first = month_start(first_date) if first_date else None
    last = max((row["period"] for row in rows if row["period"] is not None), default=None)
    days = (last - first).days if first and last else None
    divisor = Decimal(days) / Decimal("365.25") if days is not None else None
    expenses = sum_values(value for (_, kind, _), value in grid.items() if kind in {"Oci", "Fixe"})
    return first, last, days, divisor, ratio(expenses, divisor)


def category_groups(grid):
    sums = defaultdict(dict)
    for period, entries in split_grid(grid).items():
        buckets = defaultdict(list)
        for (_, cat), value in entries.items():
            buckets[cat].append(value)
        for cat, values in buckets.items():
            sums[cat][period] = sum_values(values)
    return sums


def reference_matrices(monthly, categories, years, today):
    accumulated = category_groups(monthly)
    result = {}
    for year in years:
        monthly_cells = {cat: {period: value for period, value in accumulated[cat].items()
                               if period.year == year and period < today}
                         for cat in categories}
        months, cells = annual_category_cells(categories, monthly_cells, today)
        if months:
            result[("ANN-TBL-03", str(year), "Divisor")] = len(months)
        for cat, points in cells.items():
            for period, value in points.items():
                result[("ANN-TBL-03", period, cat)] = value
            total = sum_values(points.values())
            result[("ANN-TBL-03", str(year), cat, "Total")] = total
            result[("ANN-TBL-03", str(year), cat, "Mitja")] = ratio(total, len(months))
    periods = sorted({period.year for period, _, _ in monthly})
    for year in periods:
        for cat in categories:
            result[("HIS-TBL-02", date(year, 1, 1), cat)] = sum_values(
                value for period, value in accumulated[cat].items() if period.year == year
            )
    return result


def limit_rows(monthly, categories, periods, limits):
    values = category_groups(monthly)
    result = {}
    for period in periods:
        amounts = {cat: values[cat].get(period, ZERO) for cat in categories}
        total = sum_values(amounts.values())
        for cat, amount in amounts.items():
            limit = limits.get(cat) if limits is not None else None
            result[period, cat, "Import"] = amount
            result[period, cat, "Percentatge"] = ratio(100 * amount, total)
            result[period, cat, "Limit"] = limit
            result[period, cat, "Diff"] = limit - amount if limit is not None else None
    return result


def detail_groups(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["period"] is not None and row["Categoria"] is not None:
            groups[month_start(row["period"]), row["Categoria"]].append(row)
    return {period_cat: (len(group), sum_values(row["amount"] for row in group))
            for period_cat, group in groups.items()}


def trend_groups(rows, today, categories):
    months = category_groups({
        (period, "", cat): value for (period, cat), (_, value) in detail_groups(
            row for row in rows if row["period"] is not None and row["period"] < today
        ).items()
    })
    for cat in categories:
        points = sorted(months[cat].items())[-6:]
        padded = [(None, None)] * (6 - len(points)) + points
        for position, (period, amount) in enumerate(padded, 1):
            yield ("historic", cat, f"Trend_{position}"), amount
            yield ("historic", cat, f"Trend_{position}_mes"), period
