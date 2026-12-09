"""Rèplica estàtica independent de les parts numèriques del dashboard."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal


ZERO = Decimal(0)
STANDARD_TYPES = {"Income", "Oci", "Fixe"}


def month_start(value):
    return value.replace(day=1)


def next_month(value):
    return date(value.year + (value.month == 12), value.month % 12 + 1, 1)


def sum_values(values):
    return sum((value for value in values if value is not None), ZERO)


def ratio(num, denom):
    return num / denom if denom else None


def mean(values):
    valid = [value for value in values if value is not None]
    return ratio(sum_values(valid), len(valid))


def accumulate(pairs):
    """Agrupa claus sense perdre un import desconegut si la clau existeix."""
    totals = {}
    counts = Counter()
    for key, amount in pairs:
        counts[key] += 1
        if amount is not None:
            totals[key] = (totals.get(key) or ZERO) + amount
        else:
            totals.setdefault(key, None)
    return totals, counts


def captured(rows, yearly=False):
    return accumulate(
        ((date(row["period"].year, 1, 1) if yearly else month_start(row["period"]),
          row["Tipus"], row["Categoria"]), row["amount"])
        for row in rows if row["period"] is not None
    )


def reconstruct(rows, today):
    """Equivalent mensual de la unió diària del procés complet regulat per DATA."""
    pairs = dict.fromkeys(
        (row["Tipus"], row["Categoria"] if row["Tipus"] in STANDARD_TYPES else "")
        for row in rows
    )
    pairs = [pair for pair in pairs if pair[1] is not None]
    groupable = [row for row in rows if row["Categoria"] is not None and row["period"] is not None]
    if not groupable:
        return {}
    first = month_start(min(row["period"] for row in groupable))
    actual, _ = captured(groupable)
    grid = {}
    while first.year <= today.year:
        for kind, category in pairs:
            key = first, kind, category
            grid[key] = actual.get(key) or ZERO
        if first.month == 12 and first.year == today.year:
            break
        first = next_month(first)
    return grid


def annualize(grid):
    return accumulate(((date(month.year, 1, 1), kind, category), value)
                      for (month, kind, category), value in grid.items())[0]


def economic_reference(rows, today):
    """Reconstrueix el resultat econòmic amb decimals, sense dependre d'app_next."""
    return reconstruct([
        row if row["Tipus"] in STANDARD_TYPES else {**row, "Categoria": ""}
        for row in rows if row["Tipus"] != "Estalvi" and row["period"] is not None
    ], today)


def profit_points(grid, today, *, yearly, economic=False):
    income, cost = {}, {}
    for (period, kind, _), value in grid.items():
        if not yearly and period.year == today.year and period.month > today.month:
            continue
        bucket = income if kind == "Income" else cost
        bucket[period] = bucket.get(period, ZERO) + (value or ZERO)
    points = {}
    running = ZERO
    year = None
    for period in sorted(income.keys() | cost.keys()):
        if not yearly and period.year != year:
            year = period.year
            running = ZERO
        point = {}
        if period in income:
            point["Income"] = income[period]
        if period in cost:
            point["Cost"] = cost[period]
        if economic or (period in income and period in cost):
            running += income.get(period, ZERO) - cost.get(period, ZERO)
            point["Benefici"] = running
        points[period] = point
    return points


def concept_points(rows, category):
    grouped = defaultdict(list)
    for row in rows:
        kind = "Income" if category == "Nomina" else "Fixe"
        if row["period"] is not None and row["Tipus"] == kind and row["Categoria"] == category:
            grouped[month_start(row["period"])].append(row)
    result = {}
    for period, group in sorted(grouped.items()):
        if category == "Nomina":
            label = "".join(row["Concepte"] or "" for row in group)
            result[(period, label)] = sum_values(row["amount"] for row in group)
        else:
            amounts, _ = accumulate((row["Concepte"], row["amount"]) for row in group)
            result.update({(period, label): amount or ZERO for label, amount in sorted(amounts.items(), key=lambda pair: (pair[0] is None, pair[0] or ""))})
    return result


def annual_category_cells(categories, monthly, today):
    """La primera categoria que fixa un índex a l'original determina les columnes."""
    first_months = next((points.keys() for cat in categories if (points := monthly.get(cat))), ())
    months = sorted(period for period in first_months if period < today)
    return months, {
        cat: {period: monthly.get(cat, {}).get(period) for period in months}
        for cat in categories
    }
