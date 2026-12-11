"""Intervals empírics temporals sobre prediccions fora de mostra, per categoria.

El caller fixa la semàntica de l'objectiu i acredita quan es pot observar.
Cada fila descriu una categoria, una política i una finestra mensual inclusiva.
"""

from collections import Counter
import math

import pandas as pd

from incertesa_pagaments import HORITZONS_ACUMULATS


POLITICA_INTERVALS = {
    80: {"minim_empiric": 20, "minim_orientatiu": 8},
    95: {"minim_empiric": 80, "minim_orientatiu": 40},
}
GRUPS_HORITZO = ((1, 3), (4, 6), (7, 12))
CLAU_GRUP = ["serie", "retard", "tipus_finestra", "horitzo"]
CLAU_CAS = [*CLAU_GRUP, "origen", "inici", "fi"]
CONTEXT = ["regim_asof", "canvi_estructural_asof"]
CAMPS_CAS = [*CLAU_CAS, "disponible_des_de", "real_eur", "prediccio_eur", *CONTEXT]


def _finite(values):
    numeric = pd.to_numeric(values, errors="coerce").astype(float)
    return numeric.where(numeric.map(math.isfinite))


def preparar_mostra(mensual, *, tall, serveis_conjunt=(), nom_conjunt="Conjunt", acumulats=HORITZONS_ACUMULATS):
    """Construeix mensuals i finestres conjuntes/acumulades sobre el mateix suport."""
    end = pd.Timestamp(tall).to_period("M").start_time
    cases = mensual.reindex(columns=CAMPS_CAS).copy()
    for column in ("origen", "inici", "fi", "disponible_des_de"):
        cases[column] = pd.to_datetime(cases[column])
    cases = cases.loc[cases["fi"].le(end)].copy()
    for column in CONTEXT:
        cases[column] = cases[column].fillna("no_acreditat")
    for column in ("real_eur", "prediccio_eur"):
        cases[column] = _finite(cases[column])
    if cases.empty:
        return cases.assign(residu_eur=pd.Series(dtype=float))
    lead = (cases["fi"].dt.year - cases["origen"].dt.year) * 12 + cases["fi"].dt.month - cases["origen"].dt.month
    if (cases["origen"].ne(cases["origen"].dt.to_period("M").dt.start_time).any()
            or cases["fi"].ne(cases["fi"].dt.to_period("M").dt.start_time).any()
            or not (cases["inici"].eq(cases["fi"]) & lead.eq(cases["horitzo"]) & lead.gt(0)
                    & cases["tipus_finestra"].eq("mensual")).all()
            or cases.duplicated(CLAU_CAS).any()):
        raise ValueError("Clau temporal mensual incoherent o duplicada")
    month_complete = cases["fi"] + pd.offsets.MonthBegin()
    if (cases["disponible_des_de"].notna() & cases["disponible_des_de"].lt(month_complete)).any():
        raise ValueError("La disponibilitat no pot precedir el final del mes")

    if serveis_conjunt:
        joint_rows = []
        portfolio = cases.loc[cases["serie"].isin(serveis_conjunt)]
        for key, group in portfolio.groupby(CLAU_CAS[1:], sort=False):
            joint_rows.append({
                **dict(zip(CLAU_CAS[1:], key)), "serie": nom_conjunt,
                **_sum_complete(group, len(serveis_conjunt)),
                **{column: "no_aplica" for column in CONTEXT},
            })
        cases = pd.concat([cases, pd.DataFrame(joint_rows, columns=CAMPS_CAS)], ignore_index=True)

    windows = []
    for (series, delay, origin), group in cases.groupby(["serie", "retard", "origen"], sort=False):
        for length in acumulats:
            last = origin + pd.DateOffset(months=length)
            if last > end:
                continue
            window = group.loc[group["horitzo"].le(length)]
            windows.append({
                "serie": series, "retard": delay, "origen": origin, "tipus_finestra": "acumulada",
                "horitzo": length, "inici": origin + pd.offsets.MonthBegin(), "fi": last,
                **_sum_complete(window, length),
                **{column: window[column].iat[0] if window[column].nunique() == 1 and len(window) == length
                   else "mixt_o_no_acreditat" for column in CONTEXT},
            })
    cases = pd.concat([cases, pd.DataFrame(windows, columns=CAMPS_CAS)], ignore_index=True) if windows else cases
    return cases.assign(residu_eur=cases["real_eur"] - cases["prediccio_eur"])


def _sum_complete(group, expected):
    full = len(group) == expected
    return {
        "real_eur": group["real_eur"].sum(min_count=expected) if full else float("nan"),
        "prediccio_eur": group["prediccio_eur"].sum(min_count=expected) if full else float("nan"),
        "disponible_des_de": group["disponible_des_de"].max()
        if full and group["disponible_des_de"].notna().all() and group["real_eur"].notna().all() else pd.NaT,
    }


def _solapament(rows):
    starts = [month.to_period("M").ordinal for month in rows["inici"]]
    ends = [month.to_period("M").ordinal for month in rows["fi"]]
    frequencies = Counter(month for start, end in zip(starts, ends) for month in range(start, end + 1))
    overlaps = sum(
        start <= end2 and start2 <= end
        for index, (start, end) in enumerate(zip(starts, ends))
        for start2, end2 in zip(starts[index + 1:], ends[index + 1:])
    )
    return {
        "mesos_coberts_diferents": len(frequencies),
        "max_finestres_al_mateix_mes": max(frequencies.values(), default=0),
        "parelles_finestres_solapades": overlaps,
    }


def resumir_residus_predictius(cases):
    """Descripció de desenvolupament, inclosos tots els solapaments i absències."""
    if cases.empty:
        return pd.DataFrame()
    breakdowns = {
        "global": "tots",
        "any_objectiu": cases["fi"].dt.year,
        "periodes_objectiu": _bloc_historic(cases["fi"]),
        "regim_asof": cases["regim_asof"],
        "canvi_estructural_asof": cases["canvi_estructural_asof"],
        "ocurrencia_real": cases["real_eur"].gt(0).map({True: "amb_sortida", False: "sense_sortida"})
        .where(cases["real_eur"].notna(), "real_absent").where(cases["tipus_finestra"].eq("mensual")),
    }
    rows = []
    for dimension, labels in breakdowns.items():
        for key, group in cases.assign(cohort=labels).groupby([*CLAU_GRUP, "cohort"], sort=False):
            scored = group.loc[group["residu_eur"].notna()]
            residuals = scored["residu_eur"]
            quantiles = residuals.quantile([.025, .10, .25, .50, .75, .90, .975])
            rows.append({
                **dict(zip([*CLAU_GRUP, "cohort"], key)), "desglossament": dimension,
                "casos": len(group), "objectius_disponibles": int(group["real_eur"].count()),
                "prediccions_disponibles": int(group["prediccio_eur"].count()), "residus": len(scored),
                "zeros_estructurals": int(group["prediccio_eur"].eq(0).sum()),
                "falsos_positius_ocurrencia": int((scored["real_eur"].eq(0) & scored["prediccio_eur"].gt(0)).sum()),
                "falsos_negatius_ocurrencia": int((scored["real_eur"].gt(0) & scored["prediccio_eur"].eq(0)).sum()),
                "origenes_diferents": scored["origen"].nunique(), "mesos_objectiu_diferents": scored["fi"].nunique(),
                **_solapament(scored),
                "biaix_residu_eur": residuals.mean(), "mae_eur": residuals.abs().mean(),
                "rmse_eur": residuals.pow(2).mean() ** .5, "desviacio_estandard_eur": residuals.std(),
                "rang_interquartilic_eur": quantiles.loc[.75] - quantiles.loc[.25], "asimetria": residuals.skew(),
                **{name: value for name, value in zip(
                    ("p025", "p10", "p25", "p50", "p75", "p90", "p975"), quantiles,
                )},
            })
    return pd.DataFrame(rows)


def _bloc_historic(months):
    """Blocs semestrals fixos. L'any natural s'exporta també per separat."""
    return months.dt.year.astype(str) + "-S" + months.dt.month.gt(6).map({True: "2", False: "1"})


def _suport_sense_solapament(sample, lead):
    sample = sample.assign(distancia=(sample["horitzo"] - lead).abs()).sort_values(
        ["fi", "distancia", "origen"], kind="stable",
    )
    selected, origins = [], set()
    last_end = pd.Timestamp.min
    for row in sample.itertuples():
        if row.inici > last_end and row.origen not in origins:
            selected.append(row.Index)
            last_end = row.fi
            origins.add(row.origen)
    return sample.loc[selected]


def _interval(candidates, level):
    policy = POLITICA_INTERVALS[level]
    for scope, suitable, eligible, support in candidates:
        values = sorted(support["residu_eur"])
        n = len(values)
        if n < policy["minim_orientatiu"]:
            continue
        if suitable and n >= policy["minim_empiric"] and values[0] != values[-1]:
            tail = (100 - level) / 200
            lower_rank = max(1, math.floor((n + 1) * tail))
            upper_rank = min(n, math.ceil((n + 1) * (1 - tail)))
            return (scope, "empiric_calibrat", "ordres_cues_exteriors", eligible, support,
                    values[lower_rank - 1], values[upper_rank - 1])
        return scope, "orientatiu", "minim_maxim_observats", eligible, support, values[0], values[-1]
    scope, _, eligible, support = max(candidates, key=lambda group: len(group[3]))
    return scope, "informacio_insuficient", None, eligible, support, None, None


def avaluar_intervals(cases, *, sol_licituds=None, terra_import=None):
    """Ajust preqüencial per defecte. Una sol·licitud pot ser una previsió futura.

    ``disponible_des_de`` és el primer instant admissible del real. La data
    d'origen del residu ha de ser estrictament anterior a la de la sol·licitud.
    Només la previsió i el context as-of de la sol·licitud determinen els límits.
    """
    rows = []
    if cases.empty and sol_licituds is None:
        return pd.DataFrame()
    requests = cases if sol_licituds is None else sol_licituds
    available = cases.loc[cases["residu_eur"].notna() & cases["disponible_des_de"].notna()].reset_index(drop=True)
    groups = dict(tuple(available.groupby(CLAU_GRUP[:3], sort=False)))
    for case in requests.itertuples(index=False):
        key = (case.serie, case.retard, case.tipus_finestra)
        pool = groups.get(key, available.iloc[0:0])
        pool = pool.loc[pool["origen"].lt(case.origen) & pool["disponible_des_de"].le(case.origen)
                        & (pool["fi"] + pd.offsets.MonthBegin()).le(case.origen)]
        exact = pool.loc[pool["horitzo"].eq(case.horitzo)]
        certified = case.regim_asof not in {"no_acreditat", "no_aplica", "mixt_o_no_acreditat"}
        cohorts = [("horitzo_exacte", not certified, exact)]
        if certified:
            same = exact.loc[exact["regim_asof"].eq(case.regim_asof)
                             & exact["canvi_estructural_asof"].eq(case.canvi_estructural_asof)]
            cohorts.insert(0, ("horitzo_i_context_acreditat", True, same))
        if case.tipus_finestra == "mensual":
            for first, last in GRUPS_HORITZO:
                if first <= case.horitzo <= last:
                    cohorts.append((f"franja_h{first}_h{last}", False, pool.loc[pool["horitzo"].between(first, last)]))
                    break
        candidates = [(scope, suitable, sample, _suport_sense_solapament(sample, case.horitzo))
                      for scope, suitable, sample in cohorts]
        for level in POLITICA_INTERVALS:
            scope, fit_state, method, eligible, support, low, high = _interval(candidates, level)
            state = fit_state if pd.notna(case.prediccio_eur) else "prediccio_absent"
            lower = upper = None
            if low is not None and pd.notna(case.prediccio_eur):
                lower, upper = case.prediccio_eur + low, case.prediccio_eur + high
                if terra_import is not None:
                    lower, upper = max(terra_import, lower), max(terra_import, upper)
            scored = lower is not None and pd.notna(case.real_eur)
            rows.append({
                **{field: getattr(case, field) for field in CAMPS_CAS},
                "nivell_solicitat_pct": level, "estat_interval": state, "estat_calibratge": fit_state,
                "metode": method, "cohort_calibratge": scope,
                "residus_elegibles": len(eligible), "unitats_sense_solapament": len(support),
                "ultim_real_disponible_des_de": support["disponible_des_de"].max(),
                "claus_calibratge": "|".join(f"{row.origen:%Y-%m}/{row.fi:%Y-%m}" for row in support.itertuples()),
                "limit_residu_inferior_eur": low, "limit_residu_superior_eur": high,
                "inferior_eur": lower, "superior_eur": upper,
                "amplada_eur": upper - lower if lower is not None else None,
                "avaluable": scored, "dins": lower <= case.real_eur <= upper if scored else None,
                "per_sota": case.real_eur < lower if scored else None,
                "per_sobre": case.real_eur > upper if scored else None,
            })
    return pd.DataFrame(rows)


def resumir_intervals(intervals):
    """Conserva els denominadors per horitzó i tipus d'interval."""
    if intervals.empty:
        return pd.DataFrame()
    keys = [*CLAU_GRUP, "nivell_solicitat_pct", "estat_interval"]
    rows = []
    for key, group in intervals.groupby(keys, sort=False):
        evaluated = group.loc[group["avaluable"]]
        rows.append({
            **dict(zip(keys, key)), "casos": len(group), "prediccions_disponibles": group["prediccio_eur"].count(),
            "reals_disponibles": group["real_eur"].count(), "casos_sense_interval": group["inferior_eur"].isna().sum(),
            "avaluables": len(evaluated), "mesos_avaluats_diferents": evaluated["fi"].nunique(),
            "origenes_avaluats_diferents": evaluated["origen"].nunique(), "dins": evaluated["dins"].sum(),
            "per_sota": evaluated["per_sota"].sum(), "per_sobre": evaluated["per_sobre"].sum(),
            "cobertura_observada": evaluated["dins"].mean(),
            "amplada_mitjana_eur": group["amplada_eur"].mean(), "amplada_mediana_eur": group["amplada_eur"].median(),
        })
    return pd.DataFrame(rows)
