"""Compara la captura, la reconstrucció original, app_next i la referència econòmica."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from importlib.metadata import version
import platform

import pandas as pd

from app_next.domain.finance import format_eur_catalan
from app_next.domain.parity import economic_movements

from . import dashboard, reference as ref
from .migrated import Migrated, grid_values, number, title_eur


ABSENT, UNAVAILABLE = object(), object()
DISCREPANCIES = {
    "D-01": ("Estalvi al registre i al resultat econòmic", "política econòmica acordada"),
    "D-02": ("Tall a 31 de desembre", "diferència deliberada"),
    "D-03": ("Categories compartides entre tipus", "error de migració"),
    "D-04": ("Captura incremental i reconstrucció completa", "diferència d'origen"),
    "D-05": ("Clau i ordre dels punts històrics", "error de migració"),
    "D-06": ("Durada i divisor històrics", "diferència parcialment deliberada"),
    "D-07": ("Variable de serveis sense definir a la referència", "defecte preexistent"),
    "D-08": ("Filtres combinats del detall", "defecte preexistent i diferència de detall"),
    "D-09": ("Dates i imports invàlids o absents", "qualitat de dades"),
}
IDS = {
    "MON": ("CTL-01 CTL-02 MET-01 MET-02 MET-03 MET-04 MET-05 MET-06 MET-07 MET-08 MET-09 "
            "CHT-01 TBL-01 FLT-01 FLT-02 TBL-02 EXP-01"),
    "ANN": ("MET-01 MET-02 MET-03 MET-04 MET-05 MET-06 MET-07 MET-08 CHT-01 CHT-02 CHT-03 CHT-04 "
            "CHT-05 CHT-06 TBL-01 TBL-02 TBL-03 EXP-01"),
    "HIS": "MET-01 MET-02 MET-03 CHT-01 CHT-02 CHT-03 CHT-04 CHT-05 CHT-06 TBL-01 TBL-02 CTL-01 EXP-01",
    "MOD": "STATE-01", "CFG": "CTL-01 MET-01 IO-01",
    "NEW": "PRED-01 INV-01", "DOM": "MON-01 ANN-01 ANN-02 HIS-01 PLOT-01 LEG-01",
}
UNCHECKED = {
    "MON-CTL-01": "Selector i any per defecte fora de la comprovació numèrica",
    "MON-CTL-02": "Selector fora de la comprovació numèrica",
    "HIS-CTL-01": "Gradient visual sense canvi d'import",
    "MOD-STATE-01": "Sense càlcul original executable",
    "CFG-IO-01": "Persistència fora de l'auditoria offline",
    "NEW-PRED-01": "Sense equivalent original",
    "NEW-INV-01": "Sense equivalent original",
    "MON-EXP-01": "Retirat", "ANN-EXP-01": "Retirat",
    "HIS-CHT-06": "Retirat", "HIS-EXP-01": "Retirat",
    "DOM-MON-01": "Vegeu MON-TBL-01 i B", "DOM-ANN-01": "Vegeu ANN-TBL-03 i B",
    "DOM-ANN-02": "Vegeu ANN-CHT-03, ANN-CHT-04, ANN-CHT-06",
    "DOM-HIS-01": "Vegeu HIS-TBL-02", "DOM-PLOT-01": "Vegeu E",
    "DOM-LEG-01": "Vegeu ANN-TBL-01 i HIS-TBL-01",
}


def _decimal(value):
    return Decimal(value) if isinstance(value, int) else value if isinstance(value, Decimal) else None


def _encoded(value):
    if value is ABSENT:
        return {"estat": "absent"}
    if value is UNAVAILABLE:
        return {"estat": "font_no_disponible"}
    if value is None:
        return {"estat": "no_disponible"}
    if isinstance(value, Decimal):
        return {"estat": "zero" if value == 0 else "valor", "valor": str(value)}
    if isinstance(value, int):
        return {"estat": "zero" if value == 0 else "valor", "valor": value}
    return {"estat": "valor", "valor": value.isoformat() if isinstance(value, date) else value}


class Report:
    def __init__(self, tolerance):
        self.tolerance = tolerance
        self.labels = {"cat": {}, "con": {}, "tipus": {}}
        self.sections = {key: {"id": key, "titol": title, "files": []} for key, title in [
            ("A", "Metadades i qualitat de les fonts"), ("B", "Conciliació DATA, bf i af"),
            ("C", "Paritat numèrica per ID de la matriu"), ("D", "Impacte de les discrepàncies D-01 a D-09"),
            ("E", "Benefici acumulat anual i històric"), ("F", "Categories, taules i conceptes"),
            ("G", "Limitacions i recomanacions"),
        ]}

    def label(self, kind, value):
        if kind == "tipus" and value in {"Income", "Oci", "Fixe", "Estalvi"}:
            return value
        if value in ("", None):
            return f"{kind}-buit" if value == "" else f"{kind}-nul"
        values = self.labels[kind]
        return values.setdefault(value, f"{kind}-{len(values) + 1:04d}")

    def add(self, section, **row):
        self.sections[section]["files"].append(row)

    def compare(self, section, item, period, key, a, b, c, d=UNAVAILABLE, *, issue=None, formatters=None, dimension=None):
        values = dict(zip("ABC", [a, b, c]))
        order = ("AB", "AC", "BC")
        if d is not UNAVAILABLE:
            values["D"] = d
            order += ("DC",)
        pairs = {}
        for left, right in order:
            x, y = values[left], values[right]
            if x is UNAVAILABLE or y is UNAVAILABLE:
                pairs[f"{right}-{left}"] = {"estat": "no_comparable"}
                continue
            nx, ny = _decimal(x), _decimal(y)
            if nx is not None and ny is not None:
                delta = ny - nx
                pairs[f"{right}-{left}"] = {"estat": "igual" if abs(delta) <= self.tolerance else "diferent",
                                            "delta": str(delta)}
            else:
                pairs[f"{right}-{left}"] = {"estat": "igual" if x == y else "diferent"}
        row = dict(id=item, periode=period.isoformat() if isinstance(period, date) else period,
                   clau=key, valors={name: _encoded(value) for name, value in values.items()},
                   comparacions=pairs,
                   classificacio=DISCREPANCIES[issue][1] if issue else "comparació numèrica")
        if dimension:
            row["dimensio"] = dimension
        if issue:
            row["discrepancia"] = issue
        if formatters:
            formatted = {name: fn(value) for (name, value), fn in zip(values.items(), formatters)
                         if _decimal(value) is not None}
            row["format"] = formatted
            row["comparacio_format"] = {f"{right}-{left}": formatted[left] == formatted[right]
                                       for left, right in order
                                       if left in formatted and right in formatted}
        self.add(section, **row)

    def maps(self, section, item, datasets, decode, *, issue=None, formatters=None, dimension=None):
        keys = set().union(*(dataset for dataset in datasets if dataset is not None))
        for key in sorted(keys, key=repr):
            period, label = decode(key)
            self.compare(section, item, period, label,
                         *(dataset.get(key, ABSENT) if dataset is not None else UNAVAILABLE for dataset in datasets),
                         issue=issue, formatters=formatters, dimension=dimension)

    def finish(self):
        by_id = defaultdict(Counter)
        for section in ("C", "E", "F"):
            for row in self.sections[section]["files"]:
                if "comparacions" in row:
                    by_id[row["id"]].update(f"{pair}:{data['estat']}"
                                           for pair, data in row["comparacions"].items())
        self.sections["C"]["cobertura"] = [
            {"id": item, "comparacions": dict(by_id[item])} if item in by_id else
            {"id": item, "estat": UNCHECKED.get(item, "sense punts amb les entrades disponibles")}
            for prefix, identifiers in IDS.items() for suffix in identifiers.split()
            for item in [f"{prefix}-{suffix}"]
        ]
        return {"esquema": "FIN-B07-T02.4/v2", "tolerancia_absoluta": str(self.tolerance),
                "seccions": self.sections}


def _legacy_eur(value, digits=2):
    text = f"{float(value):,.{digits}f}".translate(str.maketrans(",.", ".,"))
    return text + " €"


def _reconciliation(report, captured, rebuilt, current, counts, name):
    key = lambda row: (row[0], [report.label("tipus", row[1]), report.label("cat", row[2])])
    for savings in (False, True):
        sources = tuple({k: v for k, v in grid.items() if (k[1] == "Estalvi") == savings}
                        if grid is not None else None for grid in (captured, rebuilt, current))
        report.maps("B", name, sources, key, issue="D-01" if savings else "D-04", dimension="registre")
    for item, count in sorted(counts.items(), key=lambda pair: repr(pair[0])):
        if count > 1:
            period, label = key(item)
            report.add("B", id=f"{name}-DUP", periode=period.isoformat(), clau=label,
                       files_A=count, classificacio="clau duplicada a la captura", discrepancia="D-04")


def _profit_rows(report, sets, name, *, issue=None, section="E"):
    for metric in ("Income", "Cost", "Benefici"):
        series = [{period: points[metric] for period, points in data.items() if metric in points}
                  if data is not None else None for data in sets]
        report.maps(section, name, series, lambda period: (period, metric), issue=issue, dimension="econòmica")


def _source_impacts(report, rows, today, grids, economic_grids):
    states = defaultdict(list)
    future = defaultdict(list)
    for row in rows:
        day = row["period"]
        period = ref.month_start(day) if day else "data_no_disponible"
        kind, cat = row["Tipus"], row["Categoria"]
        if kind == "Estalvi":
            state = "nul·la" if cat is None else "buida" if cat == "" else "no buida"
            states[period, state].append(row)
        if day is not None and day.year > today.year:
            future[period, kind].append(row)
    for (period, state), group in sorted(states.items(), key=lambda x: repr(x[0])):
        includes_b = state == "buida" and isinstance(period, date) and period.year <= today.year
        includes_c = isinstance(period, date) and period.year <= today.year
        for label, valid_b, valid_c in [("inclòs", includes_b, includes_c),
                                        ("exclòs", not includes_b, not includes_c)]:
            amount = ref.sum_values(row["amount"] for row in group)
            report.compare("D", "D-01", period, [state, label], UNAVAILABLE,
                           amount if valid_b else ref.ZERO, amount if valid_c else ref.ZERO,
                           issue="D-01", dimension="registre")
    economic_totals = [_chart_bars(grid) for grid in economic_grids]
    for period in sorted({period for period, _ in states if isinstance(period, date)}):
        report.compare("D", "D-01-ECONOMIC", period, "contribució al cost",
                       UNAVAILABLE, UNAVAILABLE,
                       *(totals.get((period, "Estalvi"), ref.ZERO) for totals in economic_totals),
                       issue="D-01", dimension="econòmica")
    future_totals = [_chart_bars(grid) for grid in grids]
    for (period, kind), group in sorted(future.items()):
        amount = ref.sum_values(row["amount"] for row in group)
        key = report.label("tipus", kind)
        report.add("D", id="D-02-DATA", periode=period.isoformat(), clau=key,
                   files=len(group), import_DATA=_encoded(amount), discrepancia="D-02")
        report.compare("D", "D-02", period, [key, "agregat després del tall"],
                       *(totals.get((period, kind), ABSENT) if totals is not None else UNAVAILABLE
                         for totals in future_totals), issue="D-02")


def _balance_rows(grid, today, yearly, years=None):
    if grid is None:
        return None
    groups = dashboard.split_grid(grid)
    if yearly:
        periods = sorted(groups)
    else:
        periods = [date(year, month, 1) for year in (years if years is not None else sorted({p.year for p in groups}))
                   for month in range(1, (today.month if year == today.year else 12) + 1)]
    return {(period, name): value for period in periods
            for name, value in dashboard.summary(groups[period]).items()}


def _chart_bars(grid, kind=None):
    if grid is None:
        return None
    if kind:
        return {(month, cat): amount for (month, typ, cat), amount in grid.items() if typ == kind}
    return ref.accumulate(((month, typ), amount) for (month, typ, _), amount in grid.items())[0]


def _categories_and_concepts(report, rows, migrated, a_month, b_month, c_month, d_month, months, years, limits, today):
    categories = list(dict.fromkeys(row["Categoria"] for row in rows
                                   if row["Tipus"] == "Oci" and row["Categoria"] is not None))
    c_matrices = {("HIS-TBL-02", *key): value for key, value in migrated.categories().items()}
    for year in years:
        c_matrices.update({("ANN-TBL-03", *key): value for key, value in migrated.categories(year=year).items()})
    matrices = [dashboard.reference_matrices(grid, categories, years, today)
                if grid is not None else None for grid in (a_month, b_month)] + [
                    c_matrices, dashboard.reference_matrices(d_month, categories, years, today)
                ]
    kinds = defaultdict(set)
    for row in rows:
        kinds[row["Categoria"]].add(row["Tipus"])
    shared = [cat for cat in categories if len(kinds[cat]) > 1]
    grouped = [dashboard.category_groups(grid) if grid is not None else None for grid in (a_month, b_month, c_month, d_month)]
    for cat in shared:
        report.add("D", id="D-03-CATEGORIA", clau=report.label("cat", cat),
                   tipus=sorted(report.label("tipus", kind) for kind in sorted(kinds[cat])),
                   discrepancia="D-03")
        for period in months:
            report.compare(
                "D", "D-03-MES", period, [report.label("cat", cat), "tots els tipus per categoria"],
                *(values[cat].get(period, ABSENT) if values is not None else UNAVAILABLE for values in grouped),
                issue="D-03", dimension="econòmica",
            )
    for item in ("ANN-TBL-03", "HIS-TBL-02"):
        series = [{key[1:]: value for key, value in matrix.items() if key[0] == item}
                  if matrix is not None else None for matrix in matrices]
        report.maps("F", item, series, lambda key: (key[0], (
            [report.label("cat", key[1]), *key[2:]] if isinstance(key[0], date) or len(key) > 2 else ["Divisor"]
        )), issue="D-03", dimension="econòmica")

    if limits is None:
        report.add("F", id="F-LIMITS-DISPONIBILITAT", estat="Limits i diferències A/B no disponibles")
    limit_series = [dashboard.limit_rows(grid, cats, months, caps) if grid is not None else None
                    for grid, cats, caps in [(a_month, categories, limits), (b_month, categories, limits),
                                             (c_month, migrated.ocio, dict.fromkeys(migrated.ocio, ref.ZERO))]]
    if limits is None:
        for series in limit_series[:2]:
            if series is not None:
                for key in series:
                    if key[2] in {"Limit", "Diff"}:
                        series[key] = UNAVAILABLE
    report.maps("F", "MON-TBL-01", limit_series,
                lambda key: (key[0], [report.label("cat", key[1]), key[2]]))
    trend = dict(dashboard.trend_groups(rows, today, categories))
    migrated_rows = [{"period": row.Date.date() if not pd.isna(row.Date) else None,
                      "Categoria": row.Categoria if not pd.isna(row.Categoria) else None,
                      "amount": number(row.Import)} for row in economic_movements(migrated.frame).itertuples()]
    c_trend = dict(dashboard.trend_groups(migrated_rows, today, migrated.ocio))
    report.maps("F", "MON-TBL-01", (trend, trend, c_trend),
                lambda key: (key[0], [report.label("cat", key[1]), key[2]]))
    config = {"CFG-CTL-01": limits,
              "CFG-MET-01": {"Total": ref.sum_values(limits.values())} if limits is not None else None}
    for item, legacy in config.items():
        current = dict.fromkeys(migrated.ocio, ref.ZERO) if item == "CFG-CTL-01" else {"Total": ref.ZERO}
        report.maps("F", item, (legacy, legacy, current),
                    lambda key: ("config", report.label("cat", key) if item == "CFG-CTL-01" else key))

    all_legacy = dashboard.detail_groups(rows)
    available_filters = defaultdict(set)
    for row in migrated.frame.itertuples():
        if not pd.isna(row.Tipus) and not pd.isna(row.Categoria):
            available_filters[row.Categoria].add(row.Tipus)
    by_month = defaultdict(dict)
    for (period, cat), amounts in all_legacy.items():
        by_month[period][cat] = amounts
    for period in months:
        current = migrated.details(period)
        selectable = current.keys() | {(kind, cat) for cat in by_month[period] for kind in available_filters[cat]}
        for kind, cat in sorted(selectable, key=repr):
            count, value = current.get((kind, cat), (0, ref.ZERO))
            prev_count, prev_value = by_month[period].get(cat, (0, ref.ZERO))
            for metric, legacy, actual in [("Files", prev_count, count), ("Import", prev_value, value)]:
                report.compare("D", "MON-TBL-02", period,
                               [report.label("tipus", kind), report.label("cat", cat), metric],
                               legacy, legacy, actual, issue="D-08")
            report.compare("C", "MON-FLT-01", period, [report.label("tipus", kind), report.label("cat", cat)],
                           prev_count, prev_count, count, issue="D-08")
            report.compare("C", "MON-FLT-02", period, [report.label("tipus", kind), report.label("cat", cat)],
                           prev_count, prev_count, count, issue="D-08")

    for cat, annual_id, mean_id, hist_id in [
        ("Lloguer", "ANN-CHT-03", "ANN-MET-06", "HIS-CHT-03"),
        ("Serveis", "ANN-CHT-04", "ANN-TBL-02", "HIS-CHT-04"),
        ("Nomina", "ANN-CHT-06", "ANN-MET-08", None),
    ]:
        legacy = ref.concept_points(rows, cat)
        observed = migrated.concepts[cat]
        for year in years:
            original = {key: value for key, value in legacy.items() if key[0].year == year}
            if year == today.year:
                for label in {key[1] for key in original}:
                    for month in range(1, 13):
                        original.setdefault((date(year, month, 1), label), ref.ZERO)
            report.maps("F", annual_id, (original, original, migrated.annual_concepts(cat, year)),
                        lambda key: (key[0], report.label("con", key[1])))

            if hist_id:
                observed_year = observed.loc[observed["Any"].eq(year)]
                ref_by_month = defaultdict(list)
                for (period, _), amount in legacy.items():
                    if period.year == year:
                        ref_by_month[period].append(amount)
                a_means = {"Total": ref.mean(ref.sum_values(values) for values in ref_by_month.values())}
                c_means = {"Total": number(observed_year.groupby("Mes")["Import"].sum().mean())}
                if cat == "Serveis":
                    for label in ("Electricitat", "Aigua", "Gas", "WiFi"):
                        a_means[label] = ref.mean(amount for (p, concept), amount in legacy.items()
                                                  if p.year == year and concept == label)
                        c_means[label] = number(observed_year.loc[observed_year["Concepte"].eq(label), "Import"].mean())
                report.maps("F", mean_id, (a_means, a_means, c_means), lambda key: (str(year), key),
                            formatters=(lambda v: _legacy_eur(v, 0), lambda v: _legacy_eur(v, 0),
                                        lambda v: title_eur(float(v))))
        if hist_id:
            ref_traces = defaultdict(list)
            for (period, label), amount in legacy.items():
                ref_traces[label].append((period, amount, _legacy_eur(amount, 0)))
            traces = []
            for source in (ref_traces, migrated.historic_traces(cat)):
                points = {}
                for trace_position, (label, values) in enumerate(source.items(), 1):
                    for position, (x, amount, tooltip) in enumerate(values, 1):
                        for metric, value in [("X", x), ("Import", amount), ("Hover", tooltip),
                                              ("Ordre_traça", trace_position)]:
                            points[(label, position, metric)] = value
                traces.append(points)
            report.maps("F", hist_id, (traces[0], traces[0], traces[1]),
                        lambda key: ("historic", [report.label("con", key[0]), key[1], key[2]]), issue="D-05")
        else:
            amount = ref.mean(list(legacy.values())[-12:])
            report.compare("F", mean_id, "historic", "Últims 12 mesos observats", amount, amount,
                           number(observed["Import"].tail(12).mean()))


def compare(sources, *, today, tolerance):
    if not tolerance.is_finite() or tolerance < 0:
        raise ValueError("La tolerància ha de ser finita i no negativa")
    report = Report(tolerance)
    rows = sources["DATA"].rows
    migrated = Migrated(rows, today)
    b_month = ref.reconstruct(rows, today)
    b_year = ref.annualize(b_month)
    c_register = grid_values(migrated.register)
    c_register_year = grid_values(migrated.register_yearly, yearly=True)
    d_month = ref.economic_reference(rows, today)
    d_year = ref.annualize(d_month)
    c_month = grid_values(migrated.grid)
    c_year = grid_values(migrated.yearly, yearly=True)
    a_month, bf_counts = ref.captured(sources["bf"].rows) if "bf" in sources else (None, {})
    a_year, af_counts = ref.captured(sources["af"].rows, yearly=True) if "af" in sources else (None, {})
    a_rollup = ref.annualize(a_month) if a_month is not None else None
    limits = None
    if "limits" in sources:
        limits, counts = ref.accumulate((row["Categoria"], row["amount"]) for row in sources["limits"].rows)
        for cat, count in counts.items():
            if count > 1:
                report.add("A", id="A-LIMIT-DUP", clau=report.label("cat", cat), files=count)
        # The legacy dict(zip(...)) keeps the last value per category.
        limits = {row["Categoria"]: row["amount"] for row in sources["limits"].rows}

    report.add("A", id="A-00", data_efectiva=today.isoformat(), zona="Europe/Madrid",
               Python=platform.python_version(), pandas=version("pandas"), Plotly=version("plotly"))
    for name in ("DATA", "bf", "af", "limits", "last_row"):
        source = sources.get(name)
        extra = {}
        if name == "last_row" and source:
            extra["marques"] = [row["last_row"] for row in source.rows]
        report.add("A", id=f"A-{name}", disponible=source is not None,
                   **(source.metadata if source else {}), **extra)
        if source:
            for field, count in source.metadata["qualitat"].items():
                if field.startswith(("data_", "Import_", "Limit_")):
                    report.add("D", id="D-09", font=name, estat=field, files=count,
                               classificacio=DISCREPANCIES["D-09"][1])
    for issue, (title, classification) in DISCREPANCIES.items():
        report.add("D", id=issue, titol=title, classificacio=classification)
    for grid, label in [(a_month, "bf"), (a_year, "af")]:
        if grid is None:
            report.add("B", id=f"B-{label}-DISPONIBILITAT", estat="Captura no disponible. B–C disponible.")
    _reconciliation(report, a_month, b_month, c_register, bf_counts, "B-bf")
    _reconciliation(report, a_year, b_year, c_register_year, af_counts, "B-af")
    if a_rollup is not None and a_year is not None:
        report.add("B", id="B-af-vs-bf-FONTS", fonts={"A": "af capturat", "B": "bf capturat reagrupat per any"})
        report.maps("B", "B-af-vs-bf", (a_year, a_rollup, None),
                    lambda key: (key[0], [report.label("tipus", key[1]), report.label("cat", key[2])]),
                    issue="D-04")

    series_a = [(a_month, False, "ANN-CHT-01"), (a_year, True, "HIS-CHT-01")]
    for capture, yearly, item in series_a:
        _profit_rows(report, (ref.profit_points(capture, today, yearly=yearly) if capture is not None else None,
                              ref.profit_points(b_year if yearly else b_month, today, yearly=yearly),
                              migrated.profits(yearly=yearly),
                              ref.profit_points(d_year if yearly else d_month, today, yearly=yearly, economic=True)), item)
    _source_impacts(report, rows, today, (a_month, b_month, c_register), (c_month, d_month))
    unknown = Counter(row["Tipus"] for row in rows
                      if row["Tipus"] not in {"Income", "Oci", "Fixe", "Estalvi"})
    for kind, count in sorted(unknown.items()):
        report.add("G", id="G-TIPUS", tipus=report.label("tipus", kind), files=count,
                   detall="Tipus amb semàntica pendent. Es manté el tractament preexistent.")

    raw_months = {ref.month_start(row["period"]) for row in rows if row["period"] is not None}
    month_keys = sorted(raw_months | {key[0] for grid in (a_month, b_month, c_month) if grid for key in grid}
                        | {ref.month_start(today)})
    years = sorted({period.year for period in month_keys})
    datasets = []
    for grid, rolled in [(a_month, a_rollup), (b_month, b_year), (c_month, c_year), (d_month, d_year)]:
        schedule = (migrated.historic_duration() if grid is c_month else
                    dashboard.duration(grid, rows, today, observed_start=grid is d_month) if grid is not None else ())
        datasets.append(dashboard.metrics(grid, rolled, month_keys, years, today, schedule) if grid is not None else None)
    all_metrics = set().union(*(dataset for dataset in datasets if dataset is not None))
    for item in sorted({metric[0] for metric in all_metrics}):
        section = "D" if item == "HIS-MET-03" else "C"
        series = [{key[1:]: value for key, value in data.items() if key[0] == item}
                  if data is not None else None for data in datasets]
        report.maps("C", item, series, lambda key: (key[0], key[1]), dimension="econòmica",
                    issue="D-06" if section == "D" else None)
        if section == "D":
            report.maps("D", "D-06", series, lambda key: (key[0], key[1]), issue="D-06")

    for yearly, one, two, item in [(False, a_month, b_month, "ANN-TBL-01"),
                                  (True, a_rollup, b_year, "HIS-TBL-01")]:
        c = migrated.balance() if yearly else {period: values for year in years
                                               for period, values in migrated.balance(year=year).items()}
        flat = {(period, name): amount for period, fields in c.items() for name, amount in fields.items()}
        for name in ("Income", "Oci", "Fixe", "Expenses", "Balance", "Esforç"):
            sets = [_balance_rows(one, today, yearly), _balance_rows(two, today, yearly), flat,
                    _balance_rows(d_year if yearly else d_month, today, yearly, years=years)]
            sets = [{key: value for key, value in table.items() if key[1] == name}
                    if table is not None else None for table in sets]
            formatter = (_legacy_eur, _legacy_eur, lambda v: format_eur_catalan(float(v)), _legacy_eur)
            if name == "Esforç":
                formatter = tuple(lambda v, fn=fn: fn(v).replace("€", "%") for fn in formatter)
            report.maps("C", item, sets, lambda key: key, formatters=formatter, dimension="econòmica")

    for item, kind, grids in [
        ("MON-CHT-01", "Oci", (a_month, b_month, c_month, d_month)),
        ("ANN-CHT-01", None, (a_month, b_month, c_month, d_month)),
        ("ANN-CHT-02", "Fixe", (a_month, b_month, c_month, d_month)),
        ("ANN-CHT-05", "Oci", (a_month, b_month, c_month, d_month)),
        ("HIS-CHT-01", None, (a_year, b_year, c_year, d_year)),
        ("HIS-CHT-02", "Fixe", (a_year, b_year, c_year, d_year)),
        ("HIS-CHT-05", "Oci", (a_year, b_year, c_year, d_year)),
    ]:
        series = [_chart_bars(grid, kind) for grid in grids]
        if item == "MON-CHT-01":
            for period in month_keys:
                for cat in migrated.ocio:
                    series[2].setdefault((period, cat), ref.ZERO)
                    series[3].setdefault((period, cat), ref.ZERO)
        report.maps("F", item, series, lambda key: (
            key[0], [report.label("cat" if kind else "tipus", key[1]), "Barra"]
        ), dimension="econòmica")
    _categories_and_concepts(report, rows, migrated, a_month, b_month, c_month, d_month, month_keys, years, limits, today)
    _notes(report)
    return report.finish()


def _notes(report):
    for code, note in {
        "G-01": "A empra bf per a les taules i af per als gràfics anuals històrics. Conceptes, detall i tendències es deriven de DATA a A i B perquè els exports agregats no els contenen. Serveis correspon a la intenció estàtica (D-07).",
        "G-02": "A agrega claus duplicades per conciliar-les i les compta separadament. La causa de les diferències entre la captura i la reconstrucció continua indeterminada.",
        "G-03": "C comparteix la lectura DATA i crida el domini i els gràfics d’app_next. Les operacions incrustades a la UI, com les ràtios de targeta i els límits de sessió, es projecten a partir de les sortides de domini. Els límits C s’avaluen amb el valor inicial zero.",
        "G-04": "C rep dates i imports invàlids com a valors no disponibles. Els indicadors de qualitat en conserven la distinció. A i B apliquen l’agregació sobre les files interpretables. Això no equival a certificar que l’original o el carregador acceptin fitxers amb camps invàlids.",
        "G-05": "D-01 separa el registre monetari i el resultat econòmic. D és una reconstrucció independent que exclou Estalvi i manté el tractament previ dels altres tipus. C-D és el contrast econòmic; A i B conserven les regles originals.",
        "G-09": "A i B conserven l’encreuament de renda i cost de l’original. C i D calculen el benefici també quan només hi ha renda o només cost, amb zero a l’altre costat.",
        "G-06": "Les etiquetes opaques de tipus, categoria i concepte són internes a l’informe. No s’hi inclouen files individuals ni textos de conceptes. Els imports agregats continuen sent dades financeres.",
        "G-07": "La comparació del format cobreix taules de balanç, mitjanes i el text de hover dels conceptes històrics. La representació al navegador requereix revisió visual.",
        "G-08": "Valideu amb exports sincronitzats i decidiu les discrepàncies quantitatives abans d’afirmar paritat.",
    }.items():
        report.add("G", id=code, detall=note)
