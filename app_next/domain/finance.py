"""Agregacions pures del prototip, sobre l'esquema de DATA."""
import pandas as pd


REQUIRED = {"Date", "Tipus", "Categoria", "Concepte", "Import"}
MONTH_NAMES_CA = ("Gener", "Febrer", "Març", "Abril", "Maig", "Juny",
                  "Juliol", "Agost", "Setembre", "Octubre", "Novembre", "Desembre")
CATEGORY_LABELS_CA = {
    "serveis": "Serveis de la llar", "internet": "Internet i telefonia",
    "llar": "Llar", "feina": "Feina", "cultura": "Cultura",
    "ocio": "Oci", "oci": "Oci", "altres": "Altres",
}


def format_eur_catalan(value) -> str:
    """Format monetari local sense alterar el valor numèric d'origen."""
    number = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    if pd.isna(number):
        return "—"
    formatted = f"{float(number):,.2f}"
    formatted = formatted.replace(",", "\u0000").replace(".", ",").replace("\u0000", ".")
    return f"{formatted} €"


def month_label_ca(month) -> str:
    return "Tots" if month is None else MONTH_NAMES_CA[int(month) - 1]


def category_label_ca(value) -> str:
    if pd.isna(value) or not str(value).strip():
        return "Sense categoria"
    text = str(value).strip()
    return CATEGORY_LABELS_CA.get(text.casefold(), text.replace("_", " ").strip().capitalize())


def prepare_transactions(frame: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("S'espera un DataFrame")
    missing = REQUIRED - set(frame.columns)
    if missing:
        raise ValueError(f"Manquen columnes: {sorted(missing)}")
    result = frame.copy(deep=True)
    result["Date"] = pd.to_datetime(result["Date"], errors="coerce")
    result["Import"] = pd.to_numeric(result["Import"], errors="coerce")
    result["Mes"] = result["Date"].dt.to_period("M").astype("string")
    result["Any"] = result["Date"].dt.year.astype("Int64")
    return result


def filter_transactions(frame: pd.DataFrame, *, year=None, month=None) -> pd.DataFrame:
    """Aplica els mateixos filtres temporals, sense tocar la font original."""
    data = prepare_transactions(frame)
    if year is not None:
        data = data[data["Any"].eq(int(year))]
    if month is not None:
        data = data[data["Date"].dt.month.eq(int(month))]
    return data.copy()


def monthly_summary(frame: pd.DataFrame) -> pd.DataFrame:
    data = prepare_transactions(frame).dropna(subset=["Mes", "Import"])
    return data.groupby(["Mes", "Tipus"], dropna=False, as_index=False)["Import"].agg(
        lambda values: values.sum(min_count=1)
    )


def annual_summary(frame: pd.DataFrame) -> pd.DataFrame:
    data = prepare_transactions(frame).dropna(subset=["Any", "Import"])
    return data.groupby(["Any", "Tipus"], dropna=False, as_index=False)["Import"].agg(
        lambda values: values.sum(min_count=1)
    )


def category_summary(frame: pd.DataFrame, *, year=None, month=None) -> pd.DataFrame:
    data = filter_transactions(frame, year=year, month=month).dropna(subset=["Import"])
    result = data.groupby(["Tipus", "Categoria"], dropna=False, as_index=False)["Import"].sum().sort_values(
        "Import", ascending=False
    ).reset_index(drop=True)
    result["Categoria_etiqueta"] = result["Categoria"].map(category_label_ca)
    return result


def fixed_expenses(frame: pd.DataFrame) -> pd.DataFrame:
    data = prepare_transactions(frame)
    return data[data["Tipus"].astype("string").str.casefold().eq("fixe")].copy()


def _observed_sum(frame: pd.DataFrame, *, tipus: str | None = None,
                  year=None, month=None, categoria=None, concepte=None):
    data = filter_transactions(frame, year=year, month=month)
    if tipus is not None:
        data = data.loc[data["Tipus"].eq(tipus)]
    if categoria is not None:
        data = data.loc[data["Categoria"].eq(categoria)]
    if concepte is not None:
        data = data.loc[data["Concepte"].eq(concepte)]
    values = data["Import"].dropna()
    return values.sum(min_count=1)


def legacy_metric_reference(frame: pd.DataFrame, *, period: str,
                            year: int | None = None, month: int | None = None,
                            tipus: str | None = None, categoria=None):
    """Referència pura de ``gast_mes``, ``gast_any`` i ``gast_cat``.

    Conserva els imports amb signe d'origen. A diferència de les sumes buides
    de pandas usades pel monòlit, una selecció sense files és NA per no afirmar
    que una absència de dades és zero.
    """
    if period == "month":
        if year is None or month is None:
            raise ValueError("month requereix year i month")
    elif period == "year":
        if year is None:
            raise ValueError("year requereix year")
    elif period != "all":
        raise ValueError("period ha de ser month, year o all")
    return _observed_sum(
        frame, tipus=tipus, year=year, month=month,
        categoria=categoria,
    )


def legacy_period_summary(frame: pd.DataFrame) -> pd.DataFrame:
    """Alternativa segura a ``create_summary_yearly`` per mesos observats.

    Columnes de despesa segueixen la fórmula del dashboard (Oci + Fixe,
    sense invertir signes). No omple mesos absents amb zero; percentatges amb
    denominador absent o zero queden NA.
    """
    data = prepare_transactions(frame).dropna(subset=["Date"])
    if data.empty:
        return pd.DataFrame(columns=["Mes", "Ingressos", "Oci", "Fixe", "Despeses", "Balanç", "Esforç_pct"])
    data["Mes"] = data["Date"].dt.to_period("M").astype("string")
    grouped = data.groupby(["Mes", "Tipus"], dropna=False)["Import"].agg(
        lambda values: values.sum(min_count=1)
    ).unstack("Tipus")
    result = pd.DataFrame(index=grouped.index)
    for kind, column in (("Income", "Ingressos"), ("Oci", "Oci"), ("Fixe", "Fixe")):
        result[column] = grouped[kind] if kind in grouped else pd.Series(pd.NA, index=grouped.index)
    result["Despeses"] = result["Oci"] + result["Fixe"]
    result["Balanç"] = result["Ingressos"] - result["Despeses"]
    denominator = pd.to_numeric(result["Ingressos"], errors="coerce").replace(0, pd.NA)
    result["Esforç_pct"] = result["Despeses"] * 100 / denominator
    result.index.name = "Mes"
    return result.reset_index()


def legacy_annual_summary(frame: pd.DataFrame) -> pd.DataFrame:
    """Equivalència de les fórmules de ``create_summary_table`` sobre anys observats."""
    data = prepare_transactions(frame).dropna(subset=["Any", "Import"])
    if data.empty:
        return pd.DataFrame(columns=["Any", "Ingressos", "Oci", "Fixe", "Despeses", "Balanç", "Esforç_pct"])
    grouped = data.groupby(["Any", "Tipus"], dropna=False)["Import"].agg(
        lambda values: values.sum(min_count=1)
    ).unstack("Tipus")
    result = pd.DataFrame(index=grouped.index)
    for kind, column in (("Income", "Ingressos"), ("Oci", "Oci"), ("Fixe", "Fixe")):
        result[column] = grouped[kind] if kind in grouped else pd.Series(pd.NA, index=grouped.index)
    result["Despeses"] = result["Oci"] + result["Fixe"]
    result["Balanç"] = result["Ingressos"] - result["Despeses"]
    denominator = pd.to_numeric(result["Ingressos"], errors="coerce").replace(0, pd.NA)
    result["Esforç_pct"] = result["Despeses"] * 100 / denominator
    result.index.name = "Any"
    return result.reset_index()


def concept_summary(frame: pd.DataFrame, *, year=None, month=None) -> pd.DataFrame:
    """Desglossament observable per tipus, categoria i concepte."""
    data = filter_transactions(frame, year=year, month=month).dropna(subset=["Import"])
    keys = ["Tipus", "Categoria", "Concepte"]
    return data.groupby(keys, dropna=False, as_index=False)["Import"].agg(
        lambda values: values.sum(min_count=1)
    ).sort_values("Import", ascending=False, na_position="last").reset_index(drop=True)


def annual_category_matrix(frame: pd.DataFrame, *, year: int) -> pd.DataFrame:
    """Matriu categoria × mes amb totals; els mesos no observats queden NA."""
    data = filter_transactions(frame, year=year).dropna(subset=["Import", "Date"])
    if data.empty:
        return pd.DataFrame(columns=["Categoria", *MONTH_NAMES_CA, "Total observat", "Mitjana per mes observat"])
    result = data.pivot_table(index="Categoria", columns=data["Date"].dt.month,
                              values="Import", aggfunc=lambda x: x.sum(min_count=1),
                              dropna=False)
    result = result.rename(columns={i: MONTH_NAMES_CA[i - 1] for i in range(1, 13)})
    for name in MONTH_NAMES_CA:
        if name not in result:
            result[name] = pd.NA
    result["Total observat"] = result[list(MONTH_NAMES_CA)].sum(axis=1, min_count=1)
    counts = data.groupby("Categoria", dropna=False)["Date"].apply(lambda s: s.dt.to_period("M").nunique())
    result["Mitjana per mes observat"] = result["Total observat"] / counts.replace(0, pd.NA)
    result.index.name = "Categoria"
    return result[[*MONTH_NAMES_CA, "Total observat", "Mitjana per mes observat"]].sort_values(
        "Total observat", ascending=False, na_position="last"
    ).reset_index()


def historical_accumulation(frame: pd.DataFrame) -> pd.DataFrame:
    """Acumulat només sobre mesos observats; no inventa períodes intermedis."""
    monthly = monthly_summary(frame)
    if monthly.empty:
        return monthly.assign(Acumulat=pd.Series(dtype="float64"))
    monthly = monthly.sort_values(["Mes", "Tipus"]).reset_index(drop=True)
    monthly["Acumulat"] = monthly.groupby("Tipus", dropna=False)["Import"].cumsum()
    return monthly


def fixed_concept_breakdown(frame: pd.DataFrame, *, year: int | None = None) -> pd.DataFrame:
    """Desglossament local de Fixe per categoria/concepte, inclòs lloguer/serveis."""
    data = fixed_expenses(frame)
    if year is not None:
        data = data.loc[data["Any"].eq(int(year))]
    return data.groupby(["Categoria", "Concepte"], dropna=False, as_index=False)["Import"].agg(
        lambda values: values.sum(min_count=1)
    ).sort_values("Import", ascending=False, na_position="last").reset_index(drop=True)


def monthly_limit_table(frame: pd.DataFrame, *, year: int, month: int,
                        limits: dict[str, float] | None = None,
                        categories: list[str] | None = None,
                        trend_months: int = 6) -> pd.DataFrame:
    """Taula mensual d'Oci amb límit, diferència i fins a sis mesos observats.

    No completa mesos absents amb zero. Els límits només són valors locals que
    proporciona la interfície i no s'escriuen a cap servei.
    """
    data = prepare_transactions(frame)
    ocio = data.loc[data["Tipus"].eq("Oci") & data["Import"].notna() & data["Date"].notna()].copy()
    if categories is None:
        categories = sorted(ocio["Categoria"].dropna().astype(str).unique().tolist())
    limits = limits or {}
    current_period = pd.Period(year=int(year), month=int(month), freq="M")
    current = ocio.loc[ocio["Date"].dt.to_period("M").eq(current_period)]
    current_sums = current.groupby("Categoria", dropna=False)["Import"].sum(min_count=1)
    ocio["Període"] = ocio["Date"].dt.to_period("M")
    monthly_by_category = ocio.groupby(["Categoria", "Període"], dropna=False)["Import"].sum(min_count=1)
    rows = []
    for category in categories:
        amount = current_sums.get(category, pd.NA)
        limit = limits.get(category, 0)
        category_months = monthly_by_category.loc[category] if category in monthly_by_category.index.get_level_values(0) else pd.Series(dtype="float64")
        trend_values = category_months.sort_index().tail(int(trend_months)).tolist()
        trend_values = [pd.NA] * (int(trend_months) - len(trend_values)) + trend_values
        row = {"Categoria": category, "Import": amount, "Percentatge": pd.NA,
               "Límit": limit, "Diferència": (limit - amount) if pd.notna(amount) else pd.NA,
               "Trend": trend_values}
        rows.append(row)
    result = pd.DataFrame(rows)
    if result.empty:
        return result
    observed_total = result["Import"].sum(min_count=1)
    if pd.notna(observed_total) and observed_total != 0:
        result["Percentatge"] = result["Import"] * 100 / observed_total
    return result.sort_values("Import", ascending=False, na_position="last").reset_index(drop=True)


def period_category_series(frame: pd.DataFrame, *, year: int, tipus: str) -> pd.DataFrame:
    """Sèrie mensual per categoria d'un tipus, només en períodes observats."""
    data = filter_transactions(frame, year=year).dropna(subset=["Date", "Import"])
    data = data.loc[data["Tipus"].eq(tipus)]
    if data.empty:
        return pd.DataFrame(columns=["Mes", "Categoria", "Import"])
    return (data.assign(Mes=data["Date"].dt.to_period("M").astype(str))
            .groupby(["Mes", "Categoria"], dropna=False, as_index=False)["Import"]
            .sum(min_count=1).sort_values("Mes").reset_index(drop=True))


def period_concept_series(frame: pd.DataFrame, *, year: int,
                          categoria: str | None = None,
                          tipus: str | None = None) -> pd.DataFrame:
    """Sèrie mensual per concepte, sense introduir valors als mesos absents."""
    data = filter_transactions(frame, year=year).dropna(subset=["Date", "Import"])
    if categoria is not None:
        data = data.loc[data["Categoria"].eq(categoria)]
    if tipus is not None:
        data = data.loc[data["Tipus"].eq(tipus)]
    if data.empty:
        return pd.DataFrame(columns=["Mes", "Concepte", "Import"])
    return (data.assign(Mes=data["Date"].dt.to_period("M").astype(str))
            .groupby(["Mes", "Concepte"], dropna=False, as_index=False)["Import"]
            .sum(min_count=1).sort_values("Mes").reset_index(drop=True))


def historical_category_matrix(frame: pd.DataFrame, *, tipus: str = "Oci") -> pd.DataFrame:
    """Matriu categoria × any per als anys observats, sense emplenar absències."""
    data = prepare_transactions(frame).dropna(subset=["Date", "Import"])
    data = data.loc[data["Tipus"].eq(tipus)].copy()
    if data.empty:
        return pd.DataFrame(columns=["Categoria"])
    data["Any"] = data["Date"].dt.year
    result = data.pivot_table(index="Categoria", columns="Any", values="Import",
                              aggfunc=lambda values: values.sum(min_count=1), dropna=False)
    result.columns = [str(column) for column in result.columns]
    result.index.name = "Categoria"
    return result.reset_index().sort_values("Categoria").reset_index(drop=True)


def type_plot_overlays(frame: pd.DataFrame, *, period: str) -> pd.DataFrame:
    """Sèries de renda/despesa/benefici que superposa ``generate_plot``.

    Els períodes sense ingressos o sense cap sortida observada no entren al
    càlcul acumulat; l'aplicació local no interpreta una absència com zero.
    """
    if period not in {"month", "year"}:
        raise ValueError("period ha de ser month o year")
    data = prepare_transactions(frame).dropna(subset=["Date", "Import"])
    key = "Mes" if period == "month" else "Any"
    if period == "month":
        data[key] = data["Date"].dt.to_period("M").astype(str)
    else:
        data[key] = data["Date"].dt.year.astype("Int64")
    income = data.loc[data["Tipus"].eq("Income")].groupby(key)["Import"].sum(min_count=1)
    expenses = data.loc[~data["Tipus"].eq("Income")].groupby(key)["Import"].sum(min_count=1)
    aligned = pd.concat([income.rename("Income"), expenses.rename("Despeses")], axis=1).dropna()
    if aligned.empty:
        return pd.DataFrame(columns=[key, "Income", "Despeses", "Benefici acumulat"])
    aligned["Benefici acumulat"] = (aligned["Income"] - aligned["Despeses"]).cumsum()
    aligned.index.name = key
    return aligned.reset_index()
