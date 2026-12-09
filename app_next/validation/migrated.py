"""Adaptador de lectura dels càlculs actuals d'app_next."""
from datetime import date
from decimal import Decimal

import pandas as pd

from app_next.data.local_files import movement_frame, movement_transactions
from app_next.domain.finance import MONTH_NAMES_CA, filter_transactions
from app_next.domain.parity import (
    balance_table, complete_concepts, economic_grid, expense_table, historic_duration, monthly_concepts, monthly_grid, profit_series,
)
from app_next.parity_charts import concept_display_names, historical_concept_chart, title_eur


def number(value):
    return None if pd.isna(value) else Decimal(str(value))


def grid_values(frame, yearly=False):
    return {
        (date(int(year), int(month), 1), kind, cat): number(amount)
        for year, month, kind, cat, amount in frame[
            ["Any", "Mes", "Tipus", "Categoria", "Import"]
        ].itertuples(index=False, name=None)
    } if not yearly else {
        (date(int(year), 1, 1), kind, cat): number(amount)
        for year, kind, cat, amount in frame.itertuples(index=False, name=None)
    }


class Migrated:
    def __init__(self, rows, today):
        self.today = today
        self.frame = movement_transactions(movement_frame(rows))
        self.register = monthly_grid(self.frame, today=today)
        self.register_yearly = self.register.groupby(["Any", "Tipus", "Categoria"], as_index=False)["Import"].sum()
        self.grid = economic_grid(self.frame, today=today)
        self.yearly = self.grid.groupby(["Any", "Tipus", "Categoria"], as_index=False)["Import"].sum()
        self.ocio = sorted(self.grid.loc[self.grid["Tipus"].eq("Oci"), "Categoria"].unique())
        self.concepts = {cat: monthly_concepts(self.frame, tipus=kind, category=cat)
                         for cat, kind in [("Lloguer", "Fixe"), ("Serveis", "Fixe"), ("Nomina", "Income")]}

    def profits(self, *, yearly):
        grid = self.grid
        result = {}
        if yearly:
            segments = [(None, grid, "Any")]
        else:
            segments = [(int(year), frame, "Mes") for year, frame in grid.groupby("Any")]
        for year, frame, field in segments:
            if year == self.today.year:
                frame = frame.loc[frame["Mes"].le(self.today.month)]
            series = profit_series(frame, period=field)
            for name, points in zip(["Income", "Cost", "Benefici"], series):
                for key, amount in points.items():
                    period = date(int(key), 1, 1) if yearly else date(year, int(key), 1)
                    result.setdefault(period, {})[name] = number(amount)
        return result

    def balance(self, *, year=None):
        if year is None:
            periods = self.yearly["Any"].unique()
            table = balance_table(self.yearly, period="Any", periods=periods)
            keys = [date(int(n), 1, 1) for n in periods]
        else:
            periods = range(1, (self.today.month if year == self.today.year else 12) + 1)
            table = balance_table(self.grid.loc[self.grid["Any"].eq(year)], period="Mes", periods=periods)
            keys = [date(year, n, 1) for n in periods]
        return {key: {metric: number(amount) for metric, amount in column.items()}
                for key, (_, column) in zip(keys, table.items())}

    def categories(self, *, year=None):
        if year is None:
            periods = self.yearly["Any"].unique()
            table = expense_table(self.yearly, period="Any", periods=periods, categories=self.ocio)
            return {(date(int(period), 1, 1), cat): number(table.at[cat, period])
                    for period in periods for cat in self.ocio}
        cap = self.today.month - int(self.today.day == 1) if year == self.today.year else 12
        annual = self.grid.loc[self.grid["Any"].eq(year)]
        periods = annual.loc[annual["Mes"].le(cap), "Mes"].unique()
        table = expense_table(annual, period="Mes", periods=periods, categories=self.ocio)
        result = {(date(year, int(period), 1), cat): number(table.at[cat, MONTH_NAMES_CA[int(period) - 1]])
                  for period in periods for cat in self.ocio}
        result.update({(str(year), cat, label): number(table.at[cat, label])
                       for cat in self.ocio for label in ("Total", "Mitja")})
        if self.ocio:
            result[(str(year), "Divisor")] = Decimal(len(periods))
        return result

    def historic_traces(self, category):
        frame = self.concepts[category]
        names = {label: key for key, label in concept_display_names(frame["Concepte"]).items()}
        fig = historical_concept_chart(frame, spacing=200 if category == "Lloguer" else 50)
        return {names.get(trace.name, trace.name): [(date.fromisoformat(x), number(y), str(data[0]))
                                                   for x, y, data in zip(trace.x, trace.y, trace.customdata)]
                for trace in fig.data}

    def annual_concepts(self, category, year):
        frame = self.concepts[category]
        frame = frame.loc[frame["Any"].eq(year)]
        if year == self.today.year:
            frame = complete_concepts(frame)
        return {(date(year, int(month), 1), None if pd.isna(label) else label): number(amount)
                for month, label, amount in frame[["Mes", "Concepte", "Import"]].itertuples(index=False, name=None)}

    def details(self, period):
        frame = filter_transactions(self.frame, year=period.year, month=period.month)
        return {(kind, cat): (len(group), number(group["Import"].sum()))
                for (kind, cat), group in frame.groupby(["Tipus", "Categoria"])}

    def historic_duration(self):
        first, last, days, divisor = historic_duration(self.frame)
        total = self.grid.loc[self.grid["Tipus"].isin(["Oci", "Fixe"]), "Import"].sum()
        return first, last, days, number(divisor), number(total / divisor) if divisor else None
