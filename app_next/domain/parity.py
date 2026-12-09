"""Agregats de presentació de visavis_v8 sobre una font offline."""
import pandas as pd

from app_next.domain.finance import month_label_ca, prepare_transactions


def monthly_grid(frame, *, today):
    data = prepare_transactions(frame).dropna(subset=["Date", "Tipus"])
    # The original grid assigns the blank category to types such as Estalvi.
    data.loc[~data["Tipus"].isin(["Income", "Oci", "Fixe"]), "Categoria"] = ""
    data = data.dropna(subset=["Categoria"])
    keys = ["Mes", "Tipus", "Categoria"]
    if data.empty:
        return pd.DataFrame(columns=["Any", *keys, "Import"])
    data["Mes"] = data["Date"].dt.to_period("M")
    end = pd.Period(year=today.year, month=12, freq="M")
    months = pd.DataFrame({"Mes": pd.period_range(data["Mes"].min(), end, freq="M")})
    pairs = data[["Tipus", "Categoria"]].drop_duplicates()
    grid = months.merge(pairs, how="cross").set_index(keys).index
    totals = data.loc[data["Mes"].le(end)].groupby(keys)["Import"].sum().reindex(grid, fill_value=0).reset_index()
    totals["Any"] = totals["Mes"].dt.year
    totals["Mes"] = totals["Mes"].dt.month
    return totals.sort_values(keys, ignore_index=True)


def economic_movements(frame):
    """Exclou traspassos entre comptes propis de les vistes econòmiques."""
    return frame.loc[~frame["Tipus"].eq("Estalvi").fillna(False)]


def economic_grid(frame, *, today):
    return monthly_grid(economic_movements(frame), today=today)


def balance_table(frame, *, period, periods):
    totals = (frame.groupby([period, "Tipus"])["Import"].sum().unstack()
              .reindex(index=periods, columns=["Income", "Oci", "Fixe"]).fillna(0))
    totals["Expenses"] = totals["Oci"] + totals["Fixe"]
    totals["Balance"] = totals["Income"] - totals["Expenses"]
    totals["Esforç"] = totals["Expenses"] * 100 / totals["Income"].where(totals["Income"].ne(0))
    result = totals.T.rename_axis(index=None, columns=None)
    return result.rename(columns=month_label_ca) if period == "Mes" else result


def expense_table(frame, *, period, periods, categories):
    amounts = economic_movements(frame)
    amounts = amounts.loc[amounts["Categoria"].isin(categories)]
    totals = (amounts.groupby(["Categoria", period])["Import"].sum().unstack()
              .reindex(index=categories, columns=periods).fillna(0))
    totals = totals.rename_axis(columns=None)
    if period == "Any":
        return totals
    totals = totals.rename(columns=month_label_ca)
    totals["Total"] = totals.sum(axis=1)
    totals["Mitja"] = totals["Total"] / len(periods) if len(periods) else float("nan")
    return totals.sort_values("Total", ascending=False, kind="stable")


def profit_series(frame, *, period):
    """Acumula renda menys cost; un període amb un sol costat usa zero a l’altre."""
    frame = economic_movements(frame)
    is_income = frame["Tipus"].eq("Income")
    income = frame.loc[is_income].groupby(period)["Import"].sum()
    costs = frame.loc[~is_income].groupby(period)["Import"].sum()
    return income, costs, income.subtract(costs, fill_value=0).sort_index().cumsum()


def monthly_concepts(frame, *, tipus, category):
    data = frame.loc[frame["Tipus"].eq(tipus) & frame["Categoria"].eq(category)]
    data = data.assign(Any=data["Date"].dt.year, Mes=data["Date"].dt.month)
    if category == "Nomina":
        return data.groupby(["Any", "Mes"], as_index=False).agg(
            Import=("Import", "sum"), Concepte=("Concepte", lambda labels: "".join(labels.dropna()))
        )
    return data.groupby(["Any", "Mes", "Concepte"], as_index=False, dropna=False)["Import"].sum()


def complete_concepts(frame):
    grid = pd.MultiIndex.from_product(
        [range(1, 13), frame["Concepte"].unique()], names=["Mes", "Concepte"]
    )
    return frame.set_index(["Mes", "Concepte"])["Import"].reindex(grid, fill_value=0).reset_index()

def historic_duration(frame):
    """Durada observada de DATA, amb origen al primer dia del primer mes."""
    dates = frame["Date"].dropna()
    if dates.empty:
        return None, None, None, None
    first = dates.min().date().replace(day=1)
    last = dates.max().date()
    days = (last - first).days
    return first, last, days, days / 365.25
