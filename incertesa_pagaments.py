"""Caracterització empírica dels residus dels models de pagaments.

Els marges descriuen errors de sortides registrades a DATA. No són intervals
de confiança ni garanteixen cobertura de pagaments bancaris futurs.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

import pandas as pd

from backtesting_pagaments import CONFIGURACIO_MODELS_RESERVATS
from normalitzacio_moviments import SERVEIS_CANONICS
from prediccio_pagaments import predecir_pagaments


REPRESENTACIONS = {
    "import_ponderat": "import_ponderat_prediccio_eur",
    "calendari_probable": "import_calendari_modal_prediccio_eur",
}
VERSIO_CALCUL_INCERTESA = 1
HORITZONS_MENSUALS = tuple(range(1, 13))
HORITZONS_ACUMULATS = (3, 6, 12)


def _finite(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _month(value) -> pd.Timestamp | None:
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        return None
    return pd.Timestamp(parsed).to_period("M").to_timestamp()


def _baseline_mask(frame: pd.DataFrame) -> pd.Series:
    mask = pd.Series(False, index=frame.index)
    for service, config in CONFIGURACIO_MODELS_RESERVATS.items():
        mask |= (
            frame["servei"].eq(service)
            & frame["model_ocurrencia"].eq(config["model_ocurrencia"])
            & frame["model_import"].eq(config["model_import"])
        )
    return mask


def construir_mostra_residus(
    backtests_per_retard: Mapping[int, dict[str, object]],
    *,
    ultim_mes_desenvolupament="2026-02-01",
) -> pd.DataFrame:
    """Construeix errors fora de mostra, preservant claus de temps i model.

    ``residu_eur`` segueix real menys predicció. Cada mes complet és un cas
    potencial encara que la predicció no estigui disponible; no s'imputa cap
    valor absent.
    """
    cutoff = _month(ultim_mes_desenvolupament)
    if cutoff is None:
        raise ValueError("ultim_mes_desenvolupament ha de ser una data vàlida")
    rows: list[dict[str, object]] = []
    for delay, result in backtests_per_retard.items():
        if delay not in (0, 1):
            raise ValueError("La caracterització només admet retards 0 i 1")
        if not isinstance(result, dict) or not isinstance(result.get("prediccions_detallades"), pd.DataFrame):
            raise TypeError("Cada backtest ha de contenir prediccions_detallades")
        origin_config = result.get("configuracio_origenes")
        if isinstance(origin_config, dict) and origin_config.get("retard_mesos_complets") not in (None, delay):
            raise ValueError("El retard del backtest no coincideix amb la seva clau")
        detail = result["prediccions_detallades"]
        required = {
            "servei", "model_ocurrencia", "model_import", "periode_entrenament",
            "inclou_transicio", "finestra_ocurrencia_meses", "data_origen",
            "mes_objectiu", "horitzo_referencia_meses", "estat_actual_complet",
            "import_real_sortides_eur", *REPRESENTACIONS.values(),
        }
        missing = required.difference(detail.columns)
        if missing:
            raise ValueError(f"Falten columnes a prediccions_detallades: {sorted(missing)}")
        selected = detail.loc[
            _baseline_mask(detail)
            & detail["periode_entrenament"].eq("prioritari_des_de_2023_07")
            & detail["inclou_transicio"].eq(False)
            & detail["finestra_ocurrencia_meses"].eq(12)
        ].copy()
        for _, row in selected.iterrows():
            origin = _month(row["data_origen"])
            target = _month(row["mes_objectiu"])
            lead = int(row["horitzo_referencia_meses"])
            if origin is None or target is None or target > cutoff or lead not in HORITZONS_MENSUALS:
                continue
            last_complete = origin - pd.DateOffset(months=int(delay) + 1)
            actual = _finite(row["import_real_sortides_eur"]) if bool(row["estat_actual_complet"]) else None
            for name, prediction_column in REPRESENTACIONS.items():
                predicted = _finite(row[prediction_column])
                residual = actual - predicted if actual is not None and predicted is not None else None
                rows.append({
                    "servei": row["servei"],
                    "retard_mesos_complets": int(delay),
                    "data_origen": origin,
                    "ultim_mes_complet_disponible": last_complete,
                    "mes_objectiu": target,
                    "horitzo_mensual_des_de_origen": lead,
                    "distancia_ultim_mes_complet_meses": int((target.to_period("M") - last_complete.to_period("M")).n),
                    "model_ocurrencia": row["model_ocurrencia"],
                    "model_import": row["model_import"],
                    "periode_entrenament": row["periode_entrenament"],
                    "finestra_ocurrencia_meses": int(row["finestra_ocurrencia_meses"]),
                    "tipus_prediccio": name,
                    "import_real_eur": actual,
                    "import_prediccio_eur": predicted,
                    "residu_eur": residual,
                    "cas_potencial": actual is not None,
                    "residu_disponible": residual is not None,
                })
    sample = pd.DataFrame(rows)
    keys = ["servei", "retard_mesos_complets", "data_origen", "mes_objectiu", "tipus_prediccio"]
    if not sample.empty and sample.duplicated(keys).any():
        raise ValueError("Hi ha més d'una predicció baseline per clau temporal i servei")
    return _afegir_conjunts(sample)


def _afegir_conjunts(sample: pd.DataFrame) -> pd.DataFrame:
    if sample.empty:
        return sample.copy(deep=True)
    keys = ["retard_mesos_complets", "data_origen", "ultim_mes_complet_disponible", "mes_objectiu",
            "horitzo_mensual_des_de_origen", "distancia_ultim_mes_complet_meses", "tipus_prediccio"]
    rows = []
    for key, group in sample.groupby(keys, dropna=False, sort=False):
        if group["servei"].nunique() != len(SERVEIS_CANONICS) or set(group["servei"]) != set(SERVEIS_CANONICS):
            continue
        actuals = [_finite(value) for value in group["import_real_eur"]]
        predictions = [_finite(value) for value in group["import_prediccio_eur"]]
        actual = sum(actuals) if all(value is not None for value in actuals) else None
        predicted = sum(predictions) if all(value is not None for value in predictions) else None
        residual = actual - predicted if actual is not None and predicted is not None else None
        record = dict(zip(keys, key if isinstance(key, tuple) else (key,)))
        rows.append({
            **record, "servei": "Total conjunt", "model_ocurrencia": "baseline_per_servei",
            "model_import": "baseline_per_servei", "periode_entrenament": "prioritari_des_de_2023_07",
            "finestra_ocurrencia_meses": 12, "import_real_eur": actual,
            "import_prediccio_eur": predicted, "residu_eur": residual,
            "cas_potencial": actual is not None, "residu_disponible": residual is not None,
        })
    return pd.concat([sample.copy(deep=True), pd.DataFrame(rows)], ignore_index=True, sort=False)


def _summary(group: pd.DataFrame, *, min_central: int, min_wide: int, keys: dict[str, object]) -> dict[str, object]:
    values = pd.to_numeric(group["residu_eur"], errors="coerce")
    values = values.loc[values.map(_finite).notna()]
    n = len(values)
    potential = int(group["cas_potencial"].fillna(False).sum())
    quantiles = values.quantile([.10, .25, .50, .75, .90], interpolation="linear") if n else pd.Series(dtype=float)
    return {
        **keys,
        "casos_potencials": potential,
        "residus_disponibles": n,
        "cobertura": n / potential if potential else None,
        "mesos_objectiu_diferents": int(group.loc[values.index, "mes_objectiu"].nunique()) if n else 0,
        "primer_mes_objectiu_residu": group.loc[values.index, "mes_objectiu"].min() if n else None,
        "darrer_mes_objectiu_residu": group.loc[values.index, "mes_objectiu"].max() if n else None,
        "mitjana_residu_eur": float(values.mean()) if n else None,
        "mediana_residu_eur": float(values.median()) if n else None,
        "MAE_eur": float(values.abs().mean()) if n else None,
        "RMSE_eur": float(math.sqrt((values.pow(2)).mean())) if n else None,
        "desviacio_estandard_eur": float(values.std(ddof=1)) if n >= 2 else None,
        "rang_interquartilic_eur": float(quantiles.loc[.75] - quantiles.loc[.25]) if n else None,
        "minim_residu_eur": float(values.min()) if n else None,
        "maxim_residu_eur": float(values.max()) if n else None,
        "P10_residu_eur": float(quantiles.loc[.10]) if n else None,
        "P25_residu_eur": float(quantiles.loc[.25]) if n else None,
        "P50_residu_eur": float(quantiles.loc[.50]) if n else None,
        "P75_residu_eur": float(quantiles.loc[.75]) if n else None,
        "P90_residu_eur": float(quantiles.loc[.90]) if n else None,
        "marge_central_operativa": n >= min_central,
        "marge_ampli_operativa": n >= min_wide,
        "estat_variabilitat": "sense_variabilitat_observada" if n and values.eq(0).all() else "variabilitat_observada" if n else "sense_residus",
        "metode_percentils": "empíric amb interpolació lineal (pandas quantile, interpolation='linear')",
        "limitacio_mostra": "Mostres rolling superposades; els llindars són heurístics i no garanteixen cobertura.",
    }


def resumir_residus(
    sample: pd.DataFrame,
    *,
    minim_marge_central: int = 12,
    minim_marge_ampli: int = 20,
    mesos_recents: int = 12,
) -> pd.DataFrame:
    """Resumeix mostres globals i recents per servei, lead, retard i sortida."""
    if minim_marge_central < 1 or minim_marge_ampli < minim_marge_central or mesos_recents < 1:
        raise ValueError("Llindars o finestra recent invàlids")
    if sample.empty:
        return pd.DataFrame()
    required = {"servei", "retard_mesos_complets", "horitzo_mensual_des_de_origen", "tipus_prediccio",
                "residu_eur", "cas_potencial", "mes_objectiu"}
    missing = required.difference(sample.columns)
    if missing:
        raise ValueError(f"Falten columnes a la mostra: {sorted(missing)}")
    frame = sample.copy(deep=True)
    frame["mes_objectiu"] = pd.to_datetime(frame["mes_objectiu"], errors="coerce")
    max_month = frame.loc[pd.to_numeric(frame["residu_eur"], errors="coerce").map(_finite).notna(), "mes_objectiu"].max()
    frame["cohort"] = "global"
    if pd.notna(max_month):
        recent_start = pd.Timestamp(max_month) - pd.DateOffset(months=mesos_recents - 1)
        recent = frame.loc[frame["mes_objectiu"].between(recent_start, max_month)].copy()
        recent["cohort"] = "recent_12_mesos"
        frame = pd.concat([frame, recent], ignore_index=True)
    group_keys = ["servei", "retard_mesos_complets", "horitzo_mensual_des_de_origen", "tipus_prediccio", "cohort"]
    rows = []
    for key, group in frame.groupby(group_keys, dropna=False, sort=True):
        rows.append(_summary(group, min_central=minim_marge_central, min_wide=minim_marge_ampli,
                             keys=dict(zip(group_keys, key if isinstance(key, tuple) else (key,)))))
    return pd.DataFrame(rows)


def construir_residus_acumulats(
    sample: pd.DataFrame,
    *,
    horitzons: tuple[int, ...] = HORITZONS_ACUMULATS,
) -> pd.DataFrame:
    """Agrega residus consecutius 3/6/12 des del mateix origen.

    Una finestra només entra si inclou tots els leads 1..H amb real i
    predicció finits. No suma percentils ni marges mensuals.
    """
    rows = []
    if sample.empty:
        return pd.DataFrame()
    keys = ["servei", "retard_mesos_complets", "data_origen", "tipus_prediccio"]
    for key, group in sample.groupby(keys, dropna=False, sort=False):
        by_lead = {int(row["horitzo_mensual_des_de_origen"]): row for _, row in group.iterrows()}
        for horizon in horitzons:
            leads = [by_lead.get(lead) for lead in range(1, horizon + 1)]
            values = key if isinstance(key, tuple) else (key,)
            record = dict(zip(keys, values))
            present = [row for row in leads if row is not None]
            actuals = [_finite(row["import_real_eur"]) for row in leads] if len(present) == horizon else []
            predictions = [_finite(row["import_prediccio_eur"]) for row in leads] if len(present) == horizon else []
            actual_complete = len(actuals) == horizon and all(value is not None for value in actuals)
            prediction_complete = len(predictions) == horizon and all(value is not None for value in predictions)
            actual_total = sum(actuals) if actual_complete else None
            prediction_total = sum(predictions) if prediction_complete else None
            last = leads[-1] if leads[-1] is not None else (present[-1] if present else None)
            rows.append({
                **record, "horitzo_acumulat_meses": horizon,
                "mes_objectiu_inici": leads[0]["mes_objectiu"] if leads[0] is not None else None,
                "mes_objectiu_fi": last["mes_objectiu"] if last is not None else None,
                "import_real_acumulat_eur": actual_total,
                "import_prediccio_acumulada_eur": prediction_total,
                "residu_acumulat_eur": actual_total - prediction_total if actual_total is not None and prediction_total is not None else None,
                "cas_potencial": actual_complete,
                "residu_disponible": actual_complete and prediction_complete,
                "horitzo_complet": len(present) == horizon and actual_complete,
                "prediccio_acumulada_disponible": prediction_complete,
            })
    return pd.DataFrame(rows)


def resumir_residus_acumulats(
    cumulative: pd.DataFrame,
    *,
    minim_marge_central: int = 12,
    minim_marge_ampli: int = 20,
) -> pd.DataFrame:
    if cumulative.empty:
        return pd.DataFrame()
    keys = ["servei", "retard_mesos_complets", "horitzo_acumulat_meses", "tipus_prediccio"]
    rows = []
    for key, group in cumulative.groupby(keys, dropna=False, sort=True):
        summary = _summary(
            group.rename(columns={"residu_acumulat_eur": "residu_eur", "mes_objectiu_fi": "mes_objectiu"}),
            min_central=minim_marge_central, min_wide=minim_marge_ampli,
            keys=dict(zip(keys, key if isinstance(key, tuple) else (key,))),
        )
        summary["casos_horitzo_incomplet"] = int((~group["horitzo_complet"]).sum())
        summary["casos_sense_prediccio_acumulada"] = int(
            (group["horitzo_complet"] & group["cas_potencial"] & ~group["prediccio_acumulada_disponible"]).sum()
        )
        rows.append(summary)
    return pd.DataFrame(rows)


def aplicar_marge(
    prediccio_central,
    resum: pd.Series | Mapping[str, object] | None,
) -> dict[str, object]:
    """Desplaça els quantils de residu sobre la predicció i limita sortides >=0."""
    central = _finite(prediccio_central)
    values = resum if resum is not None else {}
    get = values.get if hasattr(values, "get") else lambda _: None
    if central is None:
        raw_quantiles = {
            name: _finite(get(name))
            for name in ("P10_residu_eur", "P25_residu_eur", "P50_residu_eur", "P75_residu_eur", "P90_residu_eur")
        }
        return {"prediccio_central_eur": None, "inferior_central_eur": None, "superior_central_eur": None,
                "inferior_ampli_eur": None, "superior_ampli_eur": None, "referencia_prudent_eur": None,
                "superior_central_inferior_a_prediccio": False,
                "superior_ampli_inferior_a_prediccio": False,
                "marge_central_totalment_sota_prediccio": False,
                "marge_ampli_totalment_sota_prediccio": False,
                **raw_quantiles,
                "residus_calibratge_disponibles": int(get("residus_disponibles") or 0),
                "procedencia_calibratge": "Errors rolling-origin fora de mostra; mostra de desenvolupament fins a febrer de 2026.",
                "estat_marge": "prediccio_absent_o_no_finita"}
    p25, p75 = _finite(get("P25_residu_eur")), _finite(get("P75_residu_eur"))
    p10, p90 = _finite(get("P10_residu_eur")), _finite(get("P90_residu_eur"))
    central_ready = bool(get("marge_central_operativa"))
    wide_ready = bool(get("marge_ampli_operativa"))
    lower_central = max(0.0, central + p25) if central_ready and p25 is not None else None
    upper_central = max(0.0, central + p75) if central_ready and p75 is not None else None
    lower_wide = max(0.0, central + p10) if wide_ready and p10 is not None else None
    upper_wide = max(0.0, central + p90) if wide_ready and p90 is not None else None
    if lower_central is not None and upper_central is not None:
        lower_central, upper_central = min(lower_central, upper_central), max(lower_central, upper_central)
    if lower_wide is not None and upper_wide is not None:
        lower_wide, upper_wide = min(lower_wide, upper_wide), max(lower_wide, upper_wide)
    prudent = max(central, central + p90) if wide_ready and p90 is not None else None
    state = get("estat_variabilitat") or "marge_no_disponible_mostra_insuficient"
    return {
        "prediccio_central_eur": central,
        "inferior_central_eur": lower_central, "superior_central_eur": upper_central,
        "inferior_ampli_eur": lower_wide, "superior_ampli_eur": upper_wide,
        "referencia_prudent_eur": prudent,
        "superior_central_inferior_a_prediccio": upper_central is not None and upper_central < central,
        "superior_ampli_inferior_a_prediccio": upper_wide is not None and upper_wide < central,
        "marge_central_totalment_sota_prediccio": upper_central is not None and upper_central < central,
        "marge_ampli_totalment_sota_prediccio": upper_wide is not None and upper_wide < central,
        "P10_residu_eur": p10, "P25_residu_eur": p25, "P75_residu_eur": p75, "P90_residu_eur": p90,
        "residus_calibratge_disponibles": int(get("residus_disponibles") or 0),
        "procedencia_calibratge": "Errors rolling-origin fora de mostra; mostra de desenvolupament fins a febrer de 2026.",
        "estat_marge": state if (central_ready or wide_ready) else "marge_no_operatiu_mostra_insuficient",
    }


def avaluar_marges_reservats(
    reserved_detail: pd.DataFrame,
    monthly_summary: pd.DataFrame,
) -> pd.DataFrame:
    """Avalua marges congelats de desenvolupament en l'escenari reservat."""
    if reserved_detail.empty or monthly_summary.empty:
        return pd.DataFrame()
    detail_source = reserved_detail.copy(deep=True)
    joint_rows = []
    group_keys = ["tipus_validacio", "retard_mesos_complets", "data_origen", "mes_objectiu"]
    for key, group in detail_source.groupby(group_keys, sort=False):
        if set(group["servei"]) != set(SERVEIS_CANONICS) or len(group) != len(SERVEIS_CANONICS):
            continue
        record = dict(zip(group_keys, key))
        record.update({
            "servei": "Total conjunt",
            "import_real_sortides_eur": _sum_if_all_finite(group["import_real_sortides_eur"]),
            "import_ponderat_previst_eur": _sum_if_all_finite(group["import_ponderat_previst_eur"]),
            "import_calendari_probable_previst_eur": _sum_if_all_finite(group["import_calendari_probable_previst_eur"]),
            "estat_actual_complet": bool(group["estat_actual_complet"].all()),
        })
        joint_rows.append(record)
    if joint_rows:
        detail_source = pd.concat([detail_source, pd.DataFrame(joint_rows)], ignore_index=True, sort=False)

    rows = []
    for _, row in detail_source.iterrows():
        delay = int(row["retard_mesos_complets"])
        origin = _month(row["data_origen"])
        target = _month(row["mes_objectiu"])
        if origin is None or target is None:
            continue
        strategy = row["tipus_validacio"]
        lead = 1 if strategy == "reentrenament_mensual" else int((target.to_period("M") - origin.to_period("M")).n)
        predicted_cols = {"import_ponderat": "import_ponderat_previst_eur", "calendari_probable": "import_calendari_probable_previst_eur"}
        for representation, pred_column in predicted_cols.items():
            stats = monthly_summary.loc[
                monthly_summary["servei"].eq(row["servei"])
                & monthly_summary["retard_mesos_complets"].eq(delay)
                & monthly_summary["horitzo_mensual_des_de_origen"].eq(lead)
                & monthly_summary["tipus_prediccio"].eq(representation)
                & monthly_summary["cohort"].eq("global")
            ]
            summary = stats.iloc[0] if len(stats) == 1 else None
            bounds = aplicar_marge(row.get(pred_column), summary)
            actual = _finite(row.get("import_real_sortides_eur"))
            central = bounds["prediccio_central_eur"]
            lo, hi = bounds["inferior_central_eur"], bounds["superior_central_eur"]
            evaluated = actual is not None and central is not None and lo is not None and hi is not None
            wide_lo, wide_hi = bounds["inferior_ampli_eur"], bounds["superior_ampli_eur"]
            wide_evaluated = actual is not None and central is not None and wide_lo is not None and wide_hi is not None
            last_complete = origin - pd.DateOffset(months=delay + 1)
            last_calibration_target = _month(summary.get("darrer_mes_objectiu_residu")) if summary is not None else None
            calibration_available = last_calibration_target is None or last_calibration_target <= last_complete
            rows.append({
                "tipus_validacio": strategy, "retard_mesos_complets": delay, "servei": row["servei"],
                "mes_objectiu": target, "horitzo_mensual_des_de_origen": lead, "tipus_prediccio": representation,
                "real_eur": actual, **bounds, "avaluable_marge_central": evaluated,
                "ultim_mes_complet_origen": last_complete,
                "darrer_objectiu_calibratge": last_calibration_target,
                "calibratge_disponible_a_origen": calibration_available,
                "dins_marge_central": bool(lo <= actual <= hi) if evaluated else None,
                "per_sota_marge_central": bool(actual < lo) if evaluated else None,
                "per_sobre_marge_central": bool(actual > hi) if evaluated else None,
                "amplada_marge_central_eur": hi - lo if evaluated else None,
                "avaluable_marge_ampli": wide_evaluated,
                "dins_marge_ampli": bool(wide_lo <= actual <= wide_hi) if wide_evaluated else None,
                "per_sota_marge_ampli": bool(actual < wide_lo) if wide_evaluated else None,
                "per_sobre_marge_ampli": bool(actual > wide_hi) if wide_evaluated else None,
                "amplada_marge_ampli_eur": wide_hi - wide_lo if wide_evaluated else None,
                "supera_referencia_prudent": bool(actual > bounds["referencia_prudent_eur"]) if actual is not None and bounds["referencia_prudent_eur"] is not None else None,
            })
    detail = pd.DataFrame(rows)
    if detail.empty:
        return detail
    summary_rows = []
    keys = ["tipus_validacio", "retard_mesos_complets", "servei", "tipus_prediccio"]
    for key, group in detail.groupby(keys, sort=True):
        evaluated = group.loc[group["avaluable_marge_central"]]
        evaluated_wide = group.loc[group["avaluable_marge_ampli"]]
        prudent = group.loc[group["referencia_prudent_eur"].notna()]
        paired = group.loc[
            group["real_eur"].map(_finite).notna()
            & group["prediccio_central_eur"].map(_finite).notna()
        ]
        n = len(evaluated)
        n_wide = len(evaluated_wide)
        n_prudent = len(prudent)
        summary_rows.append({
            **dict(zip(keys, key)), "casos_avaluables": n, "casos_total": len(group),
            "casos_reals_i_prediccions_valids": len(paired),
            "suma_reals_aparellats_eur": _sum_if_all_finite(paired["real_eur"]) if not paired.empty else None,
            "suma_prediccions_centrals_aparellades_eur": _sum_if_all_finite(paired["prediccio_central_eur"]) if not paired.empty else None,
            "disponibilitat_marge_central": n / len(group) if len(group) else None,
            "dins": int(evaluated["dins_marge_central"].sum()),
            "per_sota": int(evaluated["per_sota_marge_central"].sum()),
            "per_sobre": int(evaluated["per_sobre_marge_central"].sum()),
            "cobertura_observada": float(evaluated["dins_marge_central"].mean()) if n else None,
            "amplada_mitjana_marge_central_eur": float(evaluated["amplada_marge_central_eur"].mean()) if n else None,
            "casos_avaluables_marge_ampli": n_wide,
            "disponibilitat_marge_ampli": n_wide / len(group) if len(group) else None,
            "dins_marge_ampli": int(evaluated_wide["dins_marge_ampli"].sum()),
            "per_sota_marge_ampli": int(evaluated_wide["per_sota_marge_ampli"].sum()),
            "per_sobre_marge_ampli": int(evaluated_wide["per_sobre_marge_ampli"].sum()),
            "cobertura_observada_marge_ampli": float(evaluated_wide["dins_marge_ampli"].mean()) if n_wide else None,
            "amplada_mitjana_marge_ampli_eur": float(evaluated_wide["amplada_marge_ampli_eur"].mean()) if n_wide else None,
            "casos_avaluables_referencia_prudent": n_prudent,
            "disponibilitat_referencia_prudent": n_prudent / len(group) if len(group) else None,
            "superacions_referencia_prudent": int(prudent["supera_referencia_prudent"].fillna(False).sum()),
            "calibratge_ja_disponible_a_origen": bool(group["calibratge_disponible_a_origen"].all()),
        })
    return pd.DataFrame(summary_rows)


def _sum_if_all_finite(values) -> float | None:
    numbers = [_finite(value) for value in values]
    return float(sum(numbers)) if numbers and all(value is not None for value in numbers) else None


def avaluar_acumulats_reservats(
    reserved_accumulated: pd.DataFrame,
    cumulative_summary: pd.DataFrame,
) -> pd.DataFrame:
    """Aplica marges acumulats ja calibrats a origen fix, per servei i conjunt."""
    if reserved_accumulated.empty or cumulative_summary.empty:
        return pd.DataFrame()
    rows = []
    service_map = {"Tots els serveis": "Total conjunt"}
    representation_map = {"ponderat": "import_ponderat", "calendari_probable": "calendari_probable"}
    for _, row in reserved_accumulated.iterrows():
        service = service_map.get(row.get("servei"), row.get("servei"))
        representation = representation_map.get(row.get("tipus_import"))
        if representation is None:
            continue
        delay = int(row["retard_mesos_complets"])
        horizon = int(row["horitzo_acumulat_meses"])
        stats = cumulative_summary.loc[
            cumulative_summary["servei"].eq(service)
            & cumulative_summary["retard_mesos_complets"].eq(delay)
            & cumulative_summary["horitzo_acumulat_meses"].eq(horizon)
            & cumulative_summary["tipus_prediccio"].eq(representation)
        ]
        summary = stats.iloc[0] if len(stats) == 1 else None
        bounds = aplicar_marge(row.get("despesa_prevista_acumulada_eur"), summary)
        actual = _finite(row.get("despesa_real_acumulada_eur"))
        central = bounds["prediccio_central_eur"]
        lower, upper = bounds["inferior_central_eur"], bounds["superior_central_eur"]
        wide_lower, wide_upper = bounds["inferior_ampli_eur"], bounds["superior_ampli_eur"]
        central_available = actual is not None and lower is not None and upper is not None
        wide_available = actual is not None and wide_lower is not None and wide_upper is not None
        prudent_available = actual is not None and bounds["referencia_prudent_eur"] is not None
        rows.append({
            "servei": service, "retard_mesos_complets": delay, "horitzo_acumulat_meses": horizon,
            "tipus_prediccio": representation, "prediccio_acumulada_eur": central,
            "real_acumulat_eur": actual, **bounds,
            "cas_avaluable_marge_central": central_available,
            "dins_marge_central": bool(lower <= actual <= upper) if central_available else None,
            "per_sota_marge_central": bool(actual < lower) if central_available else None,
            "per_sobre_marge_central": bool(actual > upper) if central_available else None,
            "cas_avaluable_marge_ampli": wide_available,
            "dins_marge_ampli": bool(wide_lower <= actual <= wide_upper) if wide_available else None,
            "per_sota_marge_ampli": bool(actual < wide_lower) if wide_available else None,
            "per_sobre_marge_ampli": bool(actual > wide_upper) if wide_available else None,
            "cas_avaluable_referencia_prudent": prudent_available,
            "supera_referencia_prudent": bool(actual > bounds["referencia_prudent_eur"]) if prudent_available else None,
            "cobertura_disponibilitat_marge_central": int(central_available),
            "cobertura_disponibilitat_marge_ampli": int(wide_available),
            "cobertura_disponibilitat_referencia_prudent": int(prudent_available),
            "limitacio_mostra_reservada": "Una sola finestra acumulada per origen no és una estimació robusta de cobertura.",
        })
    return pd.DataFrame(rows)


def avaluar_prequential(sample: pd.DataFrame, *, minim_marge_central: int = 12, minim_marge_ampli: int = 20) -> pd.DataFrame:
    """Comprovació seqüencial: només calibra amb objectius anteriors a l'origen."""
    if sample.empty:
        return pd.DataFrame()
    rows = []
    keys = ["servei", "retard_mesos_complets", "horitzo_mensual_des_de_origen", "tipus_prediccio"]
    for key, group in sample.groupby(keys, sort=False):
        for _, case in group.iterrows():
            if not case["cas_potencial"]:
                continue
            earlier = group.loc[
                group["mes_objectiu"].le(case["ultim_mes_complet_disponible"])
                & group["residu_disponible"]
            ]
            stats = _summary(earlier, min_central=minim_marge_central, min_wide=minim_marge_ampli, keys={})
            bounds = aplicar_marge(case["import_prediccio_eur"], stats)
            actual = _finite(case["import_real_eur"])
            lo, hi = bounds["inferior_central_eur"], bounds["superior_central_eur"]
            evaluable = actual is not None and lo is not None and hi is not None
            rows.append({
                **dict(zip(keys, key)), "data_origen": case["data_origen"], "mes_objectiu": case["mes_objectiu"],
                "residus_previs_disponibles": len(earlier), "marge_disponible": evaluable,
                "filtracio_temporal_correcta": (
                    earlier.empty or earlier["mes_objectiu"].max() <= case["ultim_mes_complet_disponible"]
                ),
                "dins_marge": bool(lo <= actual <= hi) if evaluable else None,
                "per_sota": bool(actual < lo) if evaluable else None, "per_sobre": bool(actual > hi) if evaluable else None,
                "referencia_prudent_superada": bool(actual > bounds["referencia_prudent_eur"]) if actual is not None and bounds["referencia_prudent_eur"] is not None else None,
            })
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    grouped = []
    summary_keys = ["servei", "retard_mesos_complets", "horitzo_mensual_des_de_origen", "tipus_prediccio"]
    for key, group in frame.groupby(summary_keys, sort=True):
        evaluated = group.loc[group["marge_disponible"]]
        grouped.append({
            **dict(zip(summary_keys, key)), "casos_avaluables": len(evaluated),
            "casos_sense_marge_suficient": int((~group["marge_disponible"]).sum()),
            "dins": int(evaluated["dins_marge"].sum()), "per_sota": int(evaluated["per_sota"].sum()),
            "per_sobre": int(evaluated["per_sobre"].sum()),
            "cobertura_observada": float(evaluated["dins_marge"].mean()) if len(evaluated) else None,
            "maxim_residus_calibratge_previs": int(group["residus_previs_disponibles"].max()) if len(group) else 0,
            "filtracio_temporal_correcta": bool(group["filtracio_temporal_correcta"].all()),
        })
    return pd.DataFrame(grouped)


def construir_prediccio_actual(
    historics_per_retard: Mapping[int, dict[str, object]],
    *,
    data_referencia,
    retard: int,
    resum_mensual: pd.DataFrame,
    resum_acumulat: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Aplica marges al baseline vigent sense recalibrar-lo amb la reserva."""
    if retard not in (0, 1) or retard not in historics_per_retard:
        raise ValueError("Cal un històric carregat per al retard 0 o 1 seleccionat")
    history = historics_per_retard[retard]
    prediction = predecir_pagaments(
        history, data_referencia=data_referencia, incloure_transicio=False,
        horitzo_meses=12, finestra_ocurrencia_meses=12,
    )["prediccions_mensuals"].copy(deep=True)
    rows = []
    for _, row in prediction.iterrows():
        config = CONFIGURACIO_MODELS_RESERVATS.get(row["servei"])
        if not config or row["model_ocurrencia"] != config["model_ocurrencia"] or row["model_import"] != config["model_import"]:
            continue
        lead = int((pd.Timestamp(row["mes_objectiu"]).to_period("M") - pd.Timestamp(data_referencia).to_period("M")).n)
        for representation, column in (("import_ponderat", "import_ponderat_per_probabilitat_eur"), ("calendari_probable", "import_calendari_mes_probable_eur")):
            stats = resum_mensual.loc[
                resum_mensual["servei"].eq(row["servei"])
                & resum_mensual["retard_mesos_complets"].eq(retard)
                & resum_mensual["horitzo_mensual_des_de_origen"].eq(lead)
                & resum_mensual["tipus_prediccio"].eq(representation)
                & resum_mensual["cohort"].eq("global")
            ]
            bounds = aplicar_marge(row[column], stats.iloc[0] if len(stats) == 1 else None)
            rows.append({
                "servei": row["servei"], "mes_objectiu": row["mes_objectiu"],
                "horitzo_mensual_des_de_origen": lead, "retard_mesos_complets": retard,
                "tipus_prediccio": representation, "probabilitat_ocurrencia": row["probabilitat_ocurrencia_sortida"],
                "import_condicional_eur": row["import_condicional_pagament_eur"], **bounds,
                "estat_suficiencia_model": row["estat_suficiencia"],
            })
    monthly = pd.DataFrame(rows)
    joint_rows = []
    for (target, representation), group in monthly.groupby(["mes_objectiu", "tipus_prediccio"], sort=True):
        if len(group) != len(SERVEIS_CANONICS) or set(group["servei"]) != set(SERVEIS_CANONICS):
            continue
        central = [_finite(value) for value in group["prediccio_central_eur"]]
        if not all(value is not None for value in central):
            total = None
        else:
            total = sum(central)
        lead = int(group["horitzo_mensual_des_de_origen"].iloc[0])
        stats = resum_mensual.loc[
            resum_mensual["servei"].eq("Total conjunt")
            & resum_mensual["retard_mesos_complets"].eq(retard)
            & resum_mensual["horitzo_mensual_des_de_origen"].eq(lead)
            & resum_mensual["tipus_prediccio"].eq(representation)
            & resum_mensual["cohort"].eq("global")
        ]
        bounds = aplicar_marge(total, stats.iloc[0] if len(stats) == 1 else None)
        joint_rows.append({"servei": "Total conjunt", "mes_objectiu": target,
                           "horitzo_mensual_des_de_origen": lead, "retard_mesos_complets": retard,
                           "tipus_prediccio": representation, **bounds})
    monthly = pd.concat([monthly, pd.DataFrame(joint_rows)], ignore_index=True, sort=False)

    cumulative_rows = []
    for service in [*SERVEIS_CANONICS, "Total conjunt"]:
        for representation in REPRESENTACIONS:
            for horizon in HORITZONS_ACUMULATS:
                subset = monthly.loc[
                    monthly["servei"].eq(service) & monthly["tipus_prediccio"].eq(representation)
                    & monthly["horitzo_mensual_des_de_origen"].le(horizon)
                ]
                subset = subset.sort_values("mes_objectiu").head(horizon)
                if len(subset) != horizon or not subset["prediccio_central_eur"].map(_finite).notna().all():
                    continue
                total = float(subset["prediccio_central_eur"].sum())
                stats = resum_acumulat.loc[
                    resum_acumulat["servei"].eq(service)
                    & resum_acumulat["retard_mesos_complets"].eq(retard)
                    & resum_acumulat["horitzo_acumulat_meses"].eq(horizon)
                    & resum_acumulat["tipus_prediccio"].eq(representation)
                ]
                bounds = aplicar_marge(total, stats.iloc[0] if len(stats) == 1 else None)
                cumulative_rows.append({
                    "servei": service, "retard_mesos_complets": retard, "horitzo_acumulat_meses": horizon,
                    "tipus_prediccio": representation, "mes_objectiu_inici": subset["mes_objectiu"].min(),
                    "mes_objectiu_fi": subset["mes_objectiu"].max(), **bounds,
                })
    return {"prediccions_mensuals": monthly, "prediccions_acumulades": pd.DataFrame(cumulative_rows)}

