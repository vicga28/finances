"""Protocol congelat de Serveis i puntuació posterior sobre el registre original."""

from datetime import date

import pandas as pd

from backtesting_pagaments import _metrics
from historic_pagaments import DATA_INICI_PRIORITARI, construir_historic_pagaments
from incertesa_predictiva import CLAU_CAS, resumir_intervals
from incertesa_serveis import JOINT, PROTOCOL
from normalitzacio_moviments import SERVEIS_CANONICS
from previsio_serveis import CompletesaMoviments, predir_serveis
from temporalitat_registre import validar_cobertura, validar_dates_captura


CHECKPOINT_T10 = "b5d0b9b69168c052e1b10aedc8599ec81c841ef4"
EXPERIMENT_T09 = "fin-b06-c96c45489d794247"
ORIGENS = tuple(pd.date_range("2026-04-01", "2026-09-01", freq="MS"))
OBJECTIUS = pd.date_range("2026-05-01", "2026-10-01", freq="MS")
PLA = (("A", ORIGENS[0], 6), *(("B", origin, 1) for origin in ORIGENS))
MODELS = {
    "Aigua": ("periodicitat_bimestral_fase_inferida", "mediana_ultims_6_pagaments"),
    "Electricitat": ("periodicitat_mensual", "mediana_ultims_3_pagaments"),
    "Gas": ("periodicitat_bimestral_fase_inferida", "mediana_ultims_3_pagaments"),
    "WiFi": ("periodicitat_mensual", "ultim_pagament_valid"),
}
CLAU_MES = ["servei", "mes_objectiu"]
CLAU_INTERVAL = ["modalitat", *CLAU_CAS, "nivell_solicitat_pct"]


def _mes(value):
    if not isinstance(value, str) or len(value) != 7:
        raise ValueError("Els mesos han de tenir el format AAAA-MM")
    return pd.Timestamp(date.fromisoformat(f"{value}-01"))


def _mesos(values):
    if not isinstance(values, list):
        raise ValueError("La cobertura mensual ha de ser una llista")
    months = {_mes(value) for value in values}
    if len(months) != len(values):
        raise ValueError("Mes duplicat a la declaració de cobertura")
    return months


def _cobertura_entrenament(coverage):
    required = {"inici_mes", "fi_mes", "mesos_exclosos"}
    if not isinstance(coverage, dict) or not required <= coverage.keys() <= required | {"per_origen"}:
        raise ValueError("Cal declarar el rang i els buits de cobertura de l'entrenament")
    start, end = _mes(coverage["inici_mes"]), _mes(coverage["fi_mes"])
    if start > end:
        raise ValueError("Rang de cobertura d'entrenament invertit")
    gaps = _mesos(coverage["mesos_exclosos"])
    for month in pd.date_range(DATA_INICI_PRIORITARI, ORIGENS[-1] - pd.DateOffset(months=2), freq="MS"):
        if month < start or month > end:
            gaps.add(month)
    options = coverage.get("per_origen", {})
    if not isinstance(options, dict) or options.keys() - {d.date().isoformat() for d in ORIGENS}:
        raise ValueError("Origen desconegut a la declaració d'entrenament")
    return sorted(gaps), options


def generar_previsions(moviments, mostra_t09, cobertura):
    """Genera OP-01/02/04/06 sense accés a les fonts ni als criteris de puntuació."""
    gaps, options = _cobertura_entrenament(cobertura)
    predictions, joint, intervals, sources, schedule = [], [], [], [], []
    for mode, origin, horizon in PLA:
        origin_id = origin.date().isoformat()
        option = options.get(origin_id, {})
        if not isinstance(option, dict) or option.keys() - {
            "completesa", "snapshot_disponible_des_de", "snapshot_data_captura",
        }:
            raise ValueError("Camps desconeguts a la disponibilitat per origen")
        evidence = option.get("completesa")
        forecast = predir_serveis(
            moviments, origen=origin, horitzo=horizon, politica="R1", mostra_t09=mostra_t09,
            font_moviments="registre_entrenament", mesos_exclosos=gaps,
            completesa=CompletesaMoviments(**evidence) if evidence is not None else None,
            snapshot_disponible_des_de=option.get("snapshot_disponible_des_de"),
            snapshot_data_captura=option.get("snapshot_data_captura"),
        )
        config = forecast.configuracio
        if config["models"] != MODELS or config["via_predictor"] != "registre_original":
            raise ValueError("Els models o la via del predictor difereixen de la congelació T11.1")
        predictions.append(forecast.mensual.assign(modalitat=mode).drop(columns=["correccions_aplicades"]))
        joint.append(forecast.conjunt.assign(modalitat=mode))
        fit = forecast.intervals
        selected = fit["tipus_finestra"].eq("mensual") | (
            fit["tipus_finestra"].eq("acumulada") & fit["horitzo"].eq(6) & (mode == "A")
        )
        intervals.append(fit.loc[selected].assign(modalitat=mode))
        sources.append(forecast.fonts.assign(modalitat=mode, data_origen=origin))
        schedule.append({
            "modalitat": mode, "origen": origin_id, "horitzo_maxim": horizon,
            "tall_nominal_r1": (origin - pd.DateOffset(months=2)).strftime("%Y-%m"),
            "mesos_exclosos_efectius": config["mesos_exclosos"], "t09_utilitzable": config["t09_utilitzable"],
        })
    return {
        "OP-01_prediccions_servei": pd.concat(predictions, ignore_index=True),
        "OP-02_conjunt_mensual": pd.concat(joint, ignore_index=True),
        "OP-04_incertesa": pd.concat(intervals, ignore_index=True),
        "OP-06_fonts": pd.concat(sources, ignore_index=True),
    }, {
        "versio": 1, "checkpoint_t10": CHECKPOINT_T10, "politica": "R1", "via": "registre_original",
        "models": MODELS, "finestra_ocurrencia_meses": 12, "inici_prioritari": "2023-07",
        "correccions_aplicades": False, "context_contractual": "sense_font_documental",
        "protocol_t09": PROTOCOL, "experiment_t09": mostra_t09.experiment_id,
        "objectius": [month.strftime("%Y-%m") for month in OBJECTIUS], "execucions": schedule,
        "tipus_avaluacio": "temporal_parcialment_inspeccionada", "signe_error": "prediccio_menys_real",
        "signe_residu": "real_menys_prediccio", "signe_delta_error_absolut": "B_menys_A",
    }


def _reals_mensuals(moviments, coverage):
    required = {"data_referencia", "mesos_complets"}
    if not isinstance(coverage, dict) or not required <= coverage.keys() <= required | {"snapshot_data_captura"}:
        raise ValueError("Cal declarar la data i els mesos complets de la font de puntuació")
    reference = pd.Timestamp(date.fromisoformat(coverage["data_referencia"]))
    confirmed = _mesos(coverage["mesos_complets"])
    capture = coverage.get("snapshot_data_captura")
    capture = pd.Timestamp(date.fromisoformat(capture)) if capture is not None else None
    if confirmed - set(OBJECTIUS):
        raise ValueError("Els mesos de puntuació declarats han de ser dins la reserva")
    if confirmed:
        last = max(confirmed).to_period("M")
        validar_cobertura(last, reference)
        validar_cobertura(last, capture)

    raw_month = pd.to_datetime(moviments[["Any", "Mes"]].rename(columns={"Any": "year", "Mes": "month"})
                               .astype(float).assign(day=1), errors="coerce")
    selected = raw_month.isin(OBJECTIUS) | raw_month.isna()
    history = construir_historic_pagaments(
        moviments.loc[selected].assign(mes_font=raw_month.loc[selected]), data_referencia=reference,
        retard_mesos_complets=1, mesos_exclosos=set(OBJECTIUS) - confirmed, aplicar_correccions=False,
    )
    monthly = history["historic_mensual"].assign(mes_objectiu=lambda f: pd.to_datetime(f["mes_clau"]))
    grid = pd.MultiIndex.from_product([SERVEIS_CANONICS, OBJECTIUS], names=CLAU_MES)
    monthly = monthly.set_index(CLAU_MES).reindex(grid)
    individual = history["moviments_individuals"]
    individual = individual.loc[individual["servei"].isin(SERVEIS_CANONICS)]
    invalid = individual["data_registre_efectiva"].isna()
    available = pd.Series(pd.NaT, index=individual.index)
    if "data_disponibilitat" in individual:
        available = pd.to_datetime(individual["data_disponibilitat"], errors="coerce", format="mixed")
        invalid |= ~(available.le(reference) & available.ge(individual["data_registre_efectiva"]))
    if capture is not None:
        validar_dates_captura(
            capture, registre_posterior=individual["data_registre_efectiva"].gt(capture).any(),
            disponibilitat_posterior=available.gt(capture).any(),
        )
    problematic = individual.loc[invalid, ["servei", "mes_font"]]
    exact = pd.MultiIndex.from_frame(problematic.dropna())
    unplaced = problematic.loc[problematic["mes_font"].isna(), "servei"]
    bad = (grid.isin(exact) | grid.get_level_values("servei").isin(unplaced)
           | monthly["incidencies_import"].gt(0) | monthly["incidencies_classificacio"].gt(0))
    reason = pd.Series("disponible", index=grid)
    reason.loc[bad] = "qualitat_o_disponibilitat_fila_insuficient"
    reason.loc[~monthly["estat_completesa"].eq("complet")] = "mes_no_acreditat_o_pendent_r1"
    value = pd.to_numeric(monthly["import_sortides_observades_eur"], errors="coerce")
    reason.loc[reason.eq("disponible") & (value.isna() | value.isin([float("inf"), -float("inf")]))] = "import_no_finit"
    real = value.where(reason.eq("disponible"))
    detail = real.rename("real_eur").to_frame().assign(
        estat_real=reason, components_reals_disponibles=real.notna().astype(int), components_esperats=1,
    ).reset_index()
    by_month = real.groupby(level="mes_objectiu", sort=False)
    expected = len(SERVEIS_CANONICS)
    total = by_month.sum(min_count=expected)
    joint = total.rename("real_eur").to_frame().assign(
        servei=JOINT, estat_real=total.notna().map({True: "disponible", False: "algun_servei_no_disponible"}),
        components_reals_disponibles=by_month.count(), components_esperats=expected,
    ).reset_index()
    return pd.concat([detail, joint], ignore_index=True)


def _comparacio_i_metriques(monthly):
    base = monthly.loc[monthly["modalitat"].eq("A"), [*CLAU_MES, "real_eur"]].set_index(CLAU_MES)
    wide = monthly.pivot(index=CLAU_MES, columns="modalitat", values="prediccio_eur")
    paired = base.join(wide.rename(columns={"A": "prediccio_a_eur", "B": "prediccio_b_eur"}))
    paired["aparellat"] = paired.notna().all(axis=1)
    for mode in ("a", "b"):
        paired[f"error_{mode}_eur"] = (paired[f"prediccio_{mode}_eur"] - paired["real_eur"]).where(paired["aparellat"])
    paired["delta_error_absolut_b_menys_a_eur"] = paired["error_b_eur"].abs() - paired["error_a_eur"].abs()

    rows = []
    for (mode, service), group in monthly.groupby(["modalitat", "servei"], sort=False):
        is_paired = paired["aparellat"].reindex(group.set_index(CLAU_MES).index).to_numpy()
        for support, eligible in (("propi", group), ("aparellat", group.loc[is_paired])):
            stats = _metrics(eligible["real_eur"], eligible["prediccio_eur"])
            rows.append({
                "modalitat": mode, "servei": service, "suport": support, "mesos_objectiu": len(group),
                "mesos_amb_prediccio": group["prediccio_eur"].count(), "mesos_amb_real": group["real_eur"].count(),
                "mesos_avaluats": stats["n_prediccions_valides"],
                **{f"{name}_eur": stats[name] for name in ("mae", "rmse", "biaix")},
            })
    return paired.reset_index(), pd.DataFrame(rows)


def _semestral(monthly):
    rows = []
    for (mode, service), group in monthly.groupby(["modalitat", "servei"], sort=False):
        months = len(OBJECTIUS)
        points, actual = group["prediccio_eur"], group["real_eur"]
        rows.append({
            "modalitat": mode, "servei": service, "inici": OBJECTIUS[0], "fi": OBJECTIUS[-1],
            "mesos_esperats": months, "mesos_amb_prediccio": points.count(), "mesos_amb_real": actual.count(),
            "prediccio_eur": points.sum(min_count=months), "real_eur": actual.sum(min_count=months),
        })
    result = pd.DataFrame(rows)
    return result.assign(error_eur=result["prediccio_eur"] - result["real_eur"])


def _puntuar_intervals(fit, monthly, semester):
    actual_month = monthly.rename(columns={"servei": "serie", "mes_objectiu": "fi", "data_origen": "origen",
                                           "horitzo_meses": "horitzo"})
    month_key = ["modalitat", "serie", "origen", "fi", "horitzo"]
    by_month = fit.loc[fit["tipus_finestra"].eq("mensual")].merge(
        actual_month[[*month_key, "prediccio_eur", "real_eur"]], on=month_key, validate="m:1",
    )
    actual_semester = semester.rename(columns={"servei": "serie"})
    semester_key = ["modalitat", "serie", "inici", "fi"]
    by_window = fit.loc[fit["tipus_finestra"].eq("acumulada")].merge(
        actual_semester[[*semester_key, "prediccio_eur", "real_eur"]], on=semester_key, validate="m:1",
    )
    scores = pd.concat([by_month, by_window], ignore_index=True)
    if len(scores) != len(fit) or scores.duplicated(CLAU_INTERVAL).any():
        raise ValueError("Claus d'interval duplicades o sense objectiu de puntuació")
    lower = pd.to_numeric(scores["inferior_eur"])
    upper = pd.to_numeric(scores["superior_eur"])
    scores["amplada_eur"] = upper - lower
    scores["avaluable"] = scores["amplada_eur"].notna() & scores["real_eur"].notna()
    scores["per_sota"] = scores["real_eur"].lt(lower).where(scores["avaluable"])
    scores["per_sobre"] = scores["real_eur"].gt(upper).where(scores["avaluable"])
    scores["dins"] = scores["real_eur"].between(lower, upper).where(scores["avaluable"])
    # La implementació de T09 resumeix amb els mateixos denominadors i separa estats i leads.
    pooled = scores.assign(horitzo=scores["horitzo"].where(scores["tipus_finestra"].eq("acumulada"), 0))
    summary = pd.concat([resumir_intervals(group).assign(modalitat=mode)
                         for mode, group in pooled.groupby("modalitat", sort=False)], ignore_index=True)
    return scores, summary


def puntuar_previsions(tables, moviments_reals, cobertura):
    """Compara punts i límits ja generats amb sis mesos del registre original."""
    reals = _reals_mensuals(moviments_reals, cobertura)
    points = pd.concat([tables["OP-01_prediccions_servei"], tables["OP-02_conjunt_mensual"]], ignore_index=True)
    key = ["modalitat", "data_origen", "horitzo_meses", *CLAU_MES]
    fields = [*key, "prediccio_eur"]
    monthly = points[fields].merge(reals, on=CLAU_MES, validate="m:1")
    monthly["prediccio_eur"] = pd.to_numeric(monthly["prediccio_eur"])
    monthly["residu_eur"] = monthly["real_eur"] - monthly["prediccio_eur"]
    paired, metrics = _comparacio_i_metriques(monthly)
    semester = _semestral(monthly)
    scores, summary = _puntuar_intervals(tables["OP-04_incertesa"], monthly, semester)
    return {
        "EF-01_puntuacio_mensual": monthly, "EF-02_metriques_mensuals": metrics,
        "EF-03_acumulat_semestral": semester, "EF-04_comparacio_aparellada": paired,
        "EF-05_puntuacio_intervals": scores[[*CLAU_INTERVAL, "estat_interval", "inferior_eur", "superior_eur",
                                            "real_eur", "amplada_eur", "avaluable", "dins", "per_sota", "per_sobre"]],
        "EF-06_resum_intervals": summary,
    }
