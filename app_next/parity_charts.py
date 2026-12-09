"""Gràfics de les pestanyes originals."""
import math

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from app_next.domain.finance import MONTH_NAMES_CA
from app_next.domain.parity import economic_movements, profit_series


_VIVID = px.colors.qualitative.Vivid
_CATEGORY_COLORS = {
    "Transport": _VIVID[10], "Tabac": _VIVID[0], "Beguda": _VIVID[7],
    "Restaurant": _VIVID[9], "Entrades": _VIVID[2], "Subscripcions": _VIVID[3],
    "Supermercat": _VIVID[5], "Compres": _VIVID[6], "Altres": _VIVID[1],
}
_FIXED_COLORS = {"Lloguer": _VIVID[10], "Serveis": _VIVID[1]}
_T10 = px.colors.qualitative.T10
_TYPE_COLORS = {"Income": _T10[4], "Oci": _T10[2], "Fixe": _T10[1], "Estalvi": _T10[9]}
_CONCEPT_ORDER = {
    "Serveis": ["WiFi", "Electricitat", "Aigua", "Gas"],
    "Lloguer": ["EVO Banc", "Reformes", "Comunitat veïns", "Ajuntament de Barcelona", "Seguro hogar"],
}


def title_eur(value):
    return f"{value:,.0f} €".replace(",", ".") if not math.isnan(value) else "—"


def monthly_ocio_chart(frame):
    fig = px.bar(frame.sort_values("Import", ascending=False), x="Import", y="Categoria",
                 orientation="h", color="Categoria", color_discrete_map=_CATEGORY_COLORS)
    fig.update_traces(hovertemplate="%{value:,.02f} €")
    fig.update_xaxes(title="", ticksuffix="€", tickformat=",")
    fig.update_layout(showlegend=False, separators=".,")
    return fig


def concept_display_names(values):
    used = set(values.dropna()) - {""}
    names = {}
    for key, label in [("", "(Concepte buit)"), (None, "(Concepte nul)")]:
        while label in used:
            label += "·"
        names[key] = label
        used.add(label)
    return names


def historical_concept_chart(frame, *, spacing):
    data = frame.assign(Data=pd.to_datetime({
        "year": frame["Any"], "month": frame["Mes"], "day": 1,
    }).dt.strftime("%Y-%m-%d"))
    return period_chart(data.sort_values("Data", kind="stable"), period="Any", level="Concepte",
                        spacing=spacing, axis="Data")


def period_chart(frame, *, period, level, spacing, kind="", overlay_end=None, axis=None):
    grouped = level == "Tipus"
    if grouped:
        frame = economic_movements(frame)
    colors = {"Tipus": _TYPE_COLORS,
              "Categoria": _FIXED_COLORS if kind == "Fixe" else _CATEGORY_COLORS}
    order = {"Concepte": _CONCEPT_ORDER[kind]} if kind in _CONCEPT_ORDER else {}
    data = frame.assign(Import_format=frame["Import"].map(title_eur))
    if level == "Concepte":
        names = concept_display_names(data["Concepte"])
        data["Concepte"] = data["Concepte"].map(lambda v: names.get(None if pd.isna(v) else v, v))
    x_field = axis or period
    fig = px.bar(data, x=x_field, y="Import", color=level, custom_data=["Import_format"],
                 barmode="group" if grouped else "relative",
                 color_discrete_map=colors.get(level), category_orders=order)
    for trace in fig.data:
        trace.hovertemplate = f"{trace.name}<br>%{{customdata[0]}}<extra></extra>"
    if grouped:
        overlay_data = frame if overlay_end is None else frame.loc[frame[period].le(overlay_end)]
        income, costs, profit = profit_series(overlay_data, period=period)
        for series, name, color in [(income, "Income mean", "green"),
                                    (costs, "Despeses mean", "red"),
                                    (profit, "Benefici acumulat", "gold")]:
            fig.add_trace(go.Scatter(x=series.index, y=series, name=name, mode="lines",
                                     line={"shape": "spline", "dash": "dot", "color": color},
                                     showlegend=name == "Benefici acumulat",
                                     hoverinfo="none" if color != "gold" else None,
                                     hoveron="fills" if color == "red" else None,
                                     hovertemplate=("%{y:,.0f} €<extra>%{fullData.name}</extra>"
                                                    if color == "gold" else None)))
    if not frame.empty:
        amounts = frame["Import"] if grouped else frame.groupby(period)["Import"].sum()
        # Keep the original upper tick and include signed values below zero.
        low = 0 if axis else min(0, math.floor(frame["Import"].min() / spacing) * spacing)
        high = max(0, math.ceil(amounts.max() / spacing) * spacing)
        ticks = range(low, high + spacing, spacing)
        if (high - low) // spacing < 500:
            fig.update_yaxes(tickmode="array", tickvals=list(ticks), ticktext=list(map(title_eur, ticks)))
        else:
            fig.update_yaxes(ticksuffix=" €")
    fig.update_xaxes(type="category", title="", categoryorder="array",
                     categoryarray=sorted(frame[x_field].unique()))
    if period == "Mes":
        fig.update_xaxes(labelalias=dict(enumerate(MONTH_NAMES_CA, 1)), tickangle=-30)
    elif level != "Concepte":
        fig.update_xaxes(tickangle=-30)
    fig.update_layout(legend={"title": None, "orientation": "h", "yanchor": "bottom", "y": 1,
                              "xanchor": "left", "x": 0})
    return fig
