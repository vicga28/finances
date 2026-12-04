"""Backtesting rolling-origin dels models mensuals de sortides registrades.

La política temporal i els estimadors es reutilitzen de historic_pagaments i
prediccio_pagaments. Les dates de DATA no acrediten càrrecs bancaris.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

import pandas as pd

from historic_pagaments import DATA_INICI_PRIORITARI, _data_referencia
from normalitzacio_moviments import SERVEIS_CANONICS
from prediccio_pagaments import (
    MODEL_BIMENSUAL,
    MODEL_FREQ_RECENT,
    MODEL_MEDIANA_3,
    MODEL_MEDIANA_6,
    MODEL_MENSUAL,
    MODEL_ULTIM,
    predecir_pagaments,
)


HORITZONS_PER_DEFECTE = (1, 3, 6, 12)
VERSIO_ESQUEMA_BACKTEST = 2
VERSIO_VALIDACIO_RESERVADA = 1
RETARDS_VALIDACIO_RESERVADA = (0, 1)
ORIGENS_VALIDACIO_MENSUAL = tuple(pd.date_range("2026-04-01", "2026-09-01", freq="MS"))
ORIGEN_PLANIFICACIO_FIX = pd.Timestamp("2026-04-01")
MESOS_VALIDACIO_RESERVADA = tuple(pd.date_range("2026-05-01", "2026-10-01", freq="MS"))
CONFIGURACIO_MODELS_RESERVATS = {
    "Aigua": {"model_ocurrencia": MODEL_BIMENSUAL, "model_import": MODEL_MEDIANA_6},
    "Electricitat": {"model_ocurrencia": MODEL_MENSUAL, "model_import": MODEL_MEDIANA_3},
    "Gas": {"model_ocurrencia": MODEL_BIMENSUAL, "model_import": MODEL_MEDIANA_3},
    "WiFi": {"model_ocurrencia": MODEL_MENSUAL, "model_import": MODEL_ULTIM},
}


def generar_origenes_potencials(
    historic: dict[str, object],
    *,
    data_objectiu_final,
    horitzons: Iterable[int] = HORITZONS_PER_DEFECTE,
    minim_mesos_entrenament: int = 8,
) -> dict[str, object]:
    """Genera orígens mensuals comparables a partir de l'històric prioritari.

    El primer origen exigeix almenys ``minim_mesos_entrenament`` mesos
    prioritaris complets al final del retard. Per a cada horitzó, l'últim
    origen és el que pot predir l'últim mes de desenvolupament.
    """
    if not isinstance(historic, dict) or not isinstance(historic.get("historic_mensual"), pd.DataFrame):
        raise TypeError("historic ha de ser el resultat de construir_historic_pagaments()")
    if isinstance(minim_mesos_entrenament, bool) or not isinstance(minim_mesos_entrenament, int) or minim_mesos_entrenament < 1:
        raise ValueError("minim_mesos_entrenament ha de ser un enter positiu")
    horizons = tuple(horitzons)
    if not horizons or any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in horizons):
        raise ValueError("horitzons ha de contenir enters positius")
    source = historic["historic_mensual"]
    required = {"mes_clau", "estat_completesa"}
    missing = required.difference(source.columns)
    if missing:
        raise ValueError(f"Falten columnes a historic_mensual: {sorted(missing)}")
    reference = _data_referencia(data_objectiu_final).to_period("M").to_timestamp()
    months = pd.to_datetime(source["mes_clau"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    complete_months = months.loc[source["estat_completesa"].eq("complet") & months.notna()]
    if complete_months.empty:
        raise ValueError("No hi ha cap mes complet per generar orígens")
    first_priority_month = max(complete_months.min(), DATA_INICI_PRIORITARI)
    delay = historic.get("retard_mesos_complets", 1)
    if isinstance(delay, bool) or not isinstance(delay, int) or delay < 0:
        raise ValueError("La política d'històric conté un retard invàlid")
    first_origin = first_priority_month + pd.DateOffset(months=minim_mesos_entrenament + delay)
    last_origin = reference - pd.DateOffset(months=1)
    if first_origin > last_origin:
        all_origins = ()
    else:
        all_origins = tuple(pd.date_range(first_origin, last_origin, freq="MS"))
    by_horizon = {}
    for horizon in horizons:
        horizon_last_origin = reference - pd.DateOffset(months=horizon)
        by_horizon[horizon] = tuple(origin for origin in all_origins if origin <= horizon_last_origin)
    return {
        "data_objectiu_final": reference,
        "inici_mostra_prioritaria": first_priority_month,
        "minim_mesos_entrenament": minim_mesos_entrenament,
        "retard_mesos_complets": delay,
        "primer_origen": all_origins[0] if all_origins else None,
        "origenes_per_horitzo": by_horizon,
        "origenes": all_origins,
        "n_origenes_per_horitzo": {horizon: len(dates) for horizon, dates in by_horizon.items()},
    }


def filtrar_detall_backtesting(
    detall: pd.DataFrame,
    *,
    serveis: Iterable[str] | None = None,
    horitzo_puntual: int | Iterable[int] | None = None,
    finestra_ocurrencia: int | Iterable[int] | None = None,
) -> pd.DataFrame:
    """Retorna una còpia filtrada del detall sense tocar la mostra base."""
    required = {"servei", "horitzo_referencia_meses", "finestra_ocurrencia_meses"}
    missing = required.difference(detall.columns)
    if missing:
        raise ValueError(f"Falten columnes al detall: {sorted(missing)}")
    mask = pd.Series(True, index=detall.index)
    if serveis is not None:
        mask &= detall["servei"].isin(tuple(serveis))
    if horitzo_puntual is not None:
        horizons = (horitzo_puntual,) if isinstance(horitzo_puntual, int) else tuple(horitzo_puntual)
        mask &= pd.to_numeric(detall["horitzo_referencia_meses"], errors="coerce").isin(horizons)
    if finestra_ocurrencia is not None:
        windows = (finestra_ocurrencia,) if isinstance(finestra_ocurrencia, int) else tuple(finestra_ocurrencia)
        mask &= detall["finestra_ocurrencia_meses"].isin(windows)
    return detall.loc[mask].copy(deep=True)


def _finite(value) -> bool:
    try:
        return pd.notna(value) and math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _metrics(actual: pd.Series, predicted: pd.Series) -> dict[str, float | int | None]:
    pairs = pd.DataFrame({"actual": actual, "predicted": predicted}).apply(pd.to_numeric, errors="coerce")
    valid = pairs["actual"].map(_finite) & pairs["predicted"].map(_finite)
    pairs = pairs.loc[valid]
    if pairs.empty:
        return {"n_prediccions_valides": 0, "mae": None, "rmse": None, "biaix": None, "wape": None}
    error = pairs["predicted"] - pairs["actual"]
    denominator = float(pairs["actual"].abs().sum())
    return {
        "n_prediccions_valides": int(len(pairs)),
        "mae": float(error.abs().mean()),
        "rmse": float((error.pow(2).mean()) ** 0.5),
        "biaix": float(error.mean()),
        "wape": float(error.abs().sum() / denominator) if denominator > 0 else None,
    }


def _grouped_metrics(frame: pd.DataFrame, *, group_columns: list[str], actual_col: str, predicted_col: str,
                     metric_name: str, minimum_cases: int) -> pd.DataFrame:
    rows = []
    if frame.empty:
        return pd.DataFrame()
    for key, group in frame.groupby(group_columns, dropna=False, sort=True):
        key = key if isinstance(key, tuple) else (key,)
        valid_mask = group[actual_col].map(_finite) & group[predicted_col].map(_finite)
        stats = _metrics(group[actual_col], group[predicted_col])
        n_potential = int(group[actual_col].map(_finite).sum())
        result = dict(zip(group_columns, key))
        result.update({
            "metrica": metric_name,
            "n_casos_potencialment_avaluables": n_potential,
            "n_prediccions_disponibles": int(valid_mask.sum()),
            "n_casos_sense_prediccio": int(n_potential - valid_mask.sum()),
            "cobertura_prediccio": float(valid_mask.sum() / n_potential) if n_potential else None,
            "n_observacions_entrenament_min": int(group["n_observacions_model_import"].min()) if "n_observacions_model_import" in group else None,
            "n_observacions_entrenament_max": int(group["n_observacions_model_import"].max()) if "n_observacions_model_import" in group else None,
            "n_origens": int(group.loc[valid_mask, "data_origen"].nunique()) if "data_origen" in group else None,
            "data_origen_inici": group["data_origen"].min() if "data_origen" in group else None,
            "data_origen_fi": group["data_origen"].max() if "data_origen" in group else None,
            "mes_objectiu_inici": group["mes_objectiu"].min() if "mes_objectiu" in group else None,
            "mes_objectiu_fi": group["mes_objectiu"].max() if "mes_objectiu" in group else None,
            **stats,
            "estat_mostra": "mostra_suficient_segons_llindar_configurat" if stats["n_prediccions_valides"] >= minimum_cases else "mostra_insuficient_per_conclusio",
        })
        rows.append(result)
    return pd.DataFrame(rows)


def _paired_table(frame: pd.DataFrame, *, base_columns: list[str], model_column: str,
                  actual_col: str, predicted_col: str, metric_name: str) -> pd.DataFrame:
    """Compara parelles de models només sobre claus origen/mes coincidents."""
    rows = []
    if frame.empty:
        return pd.DataFrame()
    for base_key, base in frame.groupby(base_columns, dropna=False, sort=True):
        base_key = base_key if isinstance(base_key, tuple) else (base_key,)
        model_ids = sorted(base[model_column].dropna().unique().tolist())
        indexed = {}
        for model in model_ids:
            sample = base.loc[base[model_column].eq(model)].copy()
            sample = sample.loc[sample[actual_col].map(_finite) & sample[predicted_col].map(_finite)]
            indexed[model] = sample.set_index(["data_origen", "mes_objectiu"])
        for i, left_model in enumerate(model_ids):
            for right_model in model_ids[i + 1:]:
                left, right = indexed[left_model], indexed[right_model]
                common = left.index.intersection(right.index)
                if common.empty:
                    continue
                left_stats = _metrics(left.loc[common, actual_col], left.loc[common, predicted_col])
                right_stats = _metrics(right.loc[common, actual_col], right.loc[common, predicted_col])
                potential_index = base.loc[base[actual_col].map(_finite)].set_index(
                    ["data_origen", "mes_objectiu"]
                ).index.unique()
                row = dict(zip(base_columns, base_key))
                row.update({
                    "metrica": metric_name,
                    "model_esquerra": left_model,
                    "model_dreta": right_model,
                    "n_mostra_comuna": len(common),
                    "n_casos_potencials": len(potential_index),
                    "n_casos_sense_parella_disponible": int(len(potential_index) - len(common)),
                    "cobertura_conjunta": float(len(common) / len(potential_index)) if len(potential_index) else None,
                    "mae_esquerra": left_stats["mae"], "mae_dreta": right_stats["mae"],
                    "diferencia_mae_esquerra_menys_dreta": (
                        left_stats["mae"] - right_stats["mae"]
                        if left_stats["mae"] is not None and right_stats["mae"] is not None else None
                    ),
                    "rmse_esquerra": left_stats["rmse"], "rmse_dreta": right_stats["rmse"],
                    "biaix_esquerra": left_stats["biaix"], "biaix_dreta": right_stats["biaix"],
                    "wape_esquerra": left_stats["wape"], "wape_dreta": right_stats["wape"],
                })
                rows.append(row)
    return pd.DataFrame(rows)


def backtest_pagaments(
    historic: dict[str, object],
    *,
    dates_origen: Iterable[object],
    horitzons: Iterable[int] = HORITZONS_PER_DEFECTE,
    incloure_transicio: Iterable[bool] = (False,),
    finestres_ocurrencia_meses: Iterable[int] = (12,),
    data_avaluacio=None,
    minim_casos_metriques: int = 6,
    minim_mesos_entrenament: int = 8,
    opcions_model: dict[str, object] | None = None,
) -> dict[str, object]:
    """Avalua models per rolling-origin sobre mesos ara coneguts com a complets.

    ``dates_origen`` són explícites. Per a cada origen es crida de nou
    ``predecir_pagaments`` amb la data històrica, de manera que cada model
    s'ajusta només amb les files temporals disponibles fins a aquell origen.
    La política de retard és una aproximació i les correccions acceptades
    posteriorment ja són presents a l'històric actual.
    """
    if not isinstance(historic, dict) or not isinstance(historic.get("historic_mensual"), pd.DataFrame):
        raise TypeError("historic ha de ser el resultat de construir_historic_pagaments()")
    source = historic["historic_mensual"].copy(deep=True)
    required = {"servei", "mes_clau", "estat_completesa", "import_sortides_observades_eur", "ocurrencia_pagament"}
    missing = required.difference(source.columns)
    if missing:
        raise ValueError(f"Falten columnes a historic_mensual: {sorted(missing)}")
    if isinstance(minim_casos_metriques, bool) or not isinstance(minim_casos_metriques, int) or minim_casos_metriques < 1:
        raise ValueError("minim_casos_metriques ha de ser un enter positiu")
    if isinstance(minim_mesos_entrenament, bool) or not isinstance(minim_mesos_entrenament, int) or minim_mesos_entrenament < 1:
        raise ValueError("minim_mesos_entrenament ha de ser un enter positiu")
    horizons = tuple(horitzons)
    if not horizons or any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in horizons):
        raise ValueError("horitzons ha de contenir enters positius")
    if len(set(horizons)) != len(horizons):
        raise ValueError("Els horitzons no es poden repetir")
    transitions = tuple(incloure_transicio)
    windows = tuple(finestres_ocurrencia_meses)
    if not transitions or any(not isinstance(value, bool) for value in transitions):
        raise ValueError("incloure_transicio ha de contenir booleans")
    if not windows or any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in windows):
        raise ValueError("finestres_ocurrencia_meses ha de contenir enters positius")
    if len(set(transitions)) != len(transitions) or len(set(windows)) != len(windows):
        raise ValueError("No es poden repetir configuracions")

    reference_eval = _data_referencia(data_avaluacio if data_avaluacio is not None else historic.get("data_referencia"))
    source["_month"] = pd.to_datetime(source["mes_clau"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    actual_rows = source.loc[
        source["estat_completesa"].eq("complet")
        & source["_month"].notna()
        & source["_month"].le(reference_eval.to_period("M").to_timestamp())
    ].copy()
    if actual_rows.duplicated(["servei", "_month"]).any():
        raise ValueError("L'històric mensual ha de tenir una fila per servei i mes")
    actual_map = {
        (row["servei"], row["_month"]): row
        for _, row in actual_rows.iterrows()
    }
    origins = tuple(_data_referencia(value) for value in dates_origen)
    if not origins:
        raise ValueError("Cal indicar almenys una data d'origen explícita")
    if len(set(origins)) != len(origins):
        raise ValueError("Les dates d'origen no es poden repetir")
    if max(origins) > reference_eval:
        raise ValueError("Cap origen pot ser posterior a la data d'avaluació")
    origins = tuple(sorted(origins))
    options = dict(opcions_model or {})
    detail_rows = []
    training_audit_rows = []
    horizon_max = max(horizons)
    minimum_monthly = options.get("minim_observacions_mensual", 8)
    minimum_training_months = minim_mesos_entrenament

    for origin in origins:
        origin_month = origin.to_period("M").to_timestamp()
        months_until_evaluation = int(
            (reference_eval.to_period("M") - origin_month.to_period("M")).n
        )
        effective_horizon = min(horizon_max, months_until_evaluation)
        if effective_horizon < 1:
            continue
        for include_transition in transitions:
            for window in windows:
                result = predecir_pagaments(
                    historic,
                    data_referencia=origin,
                    incloure_transicio=include_transition,
                    horitzo_meses=effective_horizon,
                    finestra_ocurrencia_meses=window,
                    **options,
                )
                training_frame = result["observacions_entrenament"].copy(deep=True)
                training_frame["_month"] = pd.to_datetime(
                    training_frame["mes_clau"], errors="coerce"
                ).dt.to_period("M").dt.to_timestamp()
                available_periods = {"prioritari_des_de_2023_07"}
                if include_transition:
                    available_periods.add("transicio_2022_2023_06")
                cutoff = pd.Timestamp(result["ultim_mes_complet"]).to_period("M").to_timestamp()
                for service in SERVEIS_CANONICS:
                    available = source.loc[
                        source["servei"].eq(service)
                        & source["periode_historic"].isin(available_periods)
                        & source["estat_completesa"].ne("exclos")
                        & source["_month"].notna()
                        & source["_month"].le(cutoff)
                    ]
                    used = training_frame.loc[training_frame["servei"].eq(service)]
                    used_months = sorted(used["_month"].dropna().unique())
                    available_months = sorted(available["_month"].dropna().unique())
                    service_models = result["models_ocurrencia"].loc[
                        result["models_ocurrencia"]["servei"].eq(service)
                    ]
                    for _, model_row in service_models.iterrows():
                        model_name = model_row["model_ocurrencia"]
                        status = model_row["estat_model_ocurrencia"]
                        if model_name == "periodicitat_mensual" and window < minimum_monthly:
                            applicability = "no aplicable: finestra inferior al mínim mensual"
                        elif status == "observacions_insuficients":
                            applicability = "no aplicable: observacions insuficients"
                        else:
                            applicability = "avaluable segons les regles del model"
                        training_audit_rows.append({
                            "data_origen": origin_month,
                            "ultim_mes_complet": cutoff,
                            "servei": service,
                            "periode_entrenament": result["periode_entrenament"],
                            "finestra_ocurrencia_meses": window,
                            "model_ocurrencia": model_name,
                            "mesos_disponibles": ", ".join(pd.Timestamp(value).strftime("%Y-%m") for value in available_months),
                            "n_mesos_disponibles": len(available_months),
                            "mesos_base_utilitzats": ", ".join(pd.Timestamp(value).strftime("%Y-%m") for value in used_months),
                            "n_mesos_base_utilitzats": len(used_months),
                            "n_observacions_model_ocurrencia": int(model_row["n_observacions"]),
                            "minim_observacions_mensual": minimum_monthly,
                            "minim_mesos_entrenament": minimum_training_months,
                            "estat_model_ocurrencia": status,
                            "aplicabilitat": applicability,
                        })
                forecasts = result["prediccions_mensuals"]
                if forecasts.empty:
                    continue
                for _, prediction in forecasts.iterrows():
                    target = pd.Timestamp(prediction["mes_objectiu"]).to_period("M").to_timestamp()
                    target_offset = int((target.to_period("M") - origin_month.to_period("M")).n)
                    if target_offset > effective_horizon:
                        continue
                    complete_actual = actual_map.get((prediction["servei"], target))
                    is_evaluable = complete_actual is not None
                    actual_outflow = complete_actual["import_sortides_observades_eur"] if is_evaluable else None
                    actual_occurrence = complete_actual["ocurrencia_pagament"] if is_evaluable else pd.NA
                    distance = int((target.to_period("M") - pd.Timestamp(result["ultim_mes_complet"]).to_period("M")).n)
                    detail_rows.append({
                            "data_origen": origin,
                            "mes_objectiu": target,
                            "horitzo_referencia_meses": target_offset,
                            "horitzo_puntual_meses": target_offset if target_offset in horizons else pd.NA,
                            "distancia_darrer_mes_complet_meses": distance,
                            "servei": prediction["servei"],
                            "periode_entrenament": result["periode_entrenament"],
                            "inclou_transicio": include_transition,
                            "finestra_ocurrencia_meses": window,
                            "model_ocurrencia": prediction["model_ocurrencia"],
                            "model_import": prediction["model_import"],
                            "n_observacions_model_ocurrencia": prediction["n_observacions_entrenament_ocurrencia"],
                            "n_observacions_model_import": prediction["n_observacions_entrenament_import"],
                            "estat_suficiencia_ocurrencia": prediction["estat_model_ocurrencia"],
                            "estat_suficiencia_import": prediction["estat_suficiencia_import"],
                            "probabilitat_ocurrencia": prediction["probabilitat_ocurrencia_sortida"],
                            "ocurrencia_prevista": prediction["ocurrencia_prevista"],
                            "import_condicional_prediccio_eur": prediction["import_condicional_pagament_eur"],
                            "import_ponderat_prediccio_eur": prediction["import_ponderat_per_probabilitat_eur"],
                            "import_calendari_modal_prediccio_eur": prediction["import_calendari_mes_probable_eur"],
                            "estat_actual_complet": bool(is_evaluable),
                            "ocurrencia_real": actual_occurrence,
                            "import_real_sortides_eur": actual_outflow,
                    })

    detail = pd.DataFrame(detail_rows)
    if detail.empty:
        empty = pd.DataFrame()
        return {
            "prediccions_detallades": detail,
            "metriques_ocurrencia": empty,
            "metriques_import_condicional": empty,
            "metriques_combinacio": empty,
            "metriques_aparellades": empty,
            "errors_acumulats": empty,
            "errors_acumulats_detall": empty,
            "candidats_preliminars": empty,
            "auditoria_entrenament": pd.DataFrame(training_audit_rows),
            "notes_metodologiques": _notes(),
            "minim_observacions_mensual": minimum_monthly,
            "minim_mesos_entrenament": minimum_training_months,
        }

    detail["cohort_avaluacio"] = "global"
    detail["ocurrencia_real_num"] = detail["ocurrencia_real"].map(
        lambda value: float(bool(value)) if value is not pd.NA and pd.notna(value) else float("nan")
    )
    detail["probabilitat_num"] = pd.to_numeric(detail["probabilitat_ocurrencia"], errors="coerce")
    detail["import_condicional_num"] = pd.to_numeric(detail["import_condicional_prediccio_eur"], errors="coerce")
    detail["import_ponderat_num"] = pd.to_numeric(detail["import_ponderat_prediccio_eur"], errors="coerce")
    detail["import_modal_num"] = pd.to_numeric(detail["import_calendari_modal_prediccio_eur"], errors="coerce")
    max_complete_month = actual_rows["_month"].max()
    point_detail = detail.loc[detail["horitzo_referencia_meses"].isin(horizons)].copy()
    if pd.notna(max_complete_month):
        recent_start = max_complete_month - pd.DateOffset(months=11)
        recent_rows = point_detail.loc[
            point_detail["estat_actual_complet"] & point_detail["mes_objectiu"].ge(recent_start)
        ].copy()
        recent_rows["cohort_avaluacio"] = "recent_12_mesos"
        metric_detail = pd.concat([point_detail, recent_rows], ignore_index=True)
    else:
        metric_detail = point_detail.copy(deep=True)
    metric_detail["cohort_avaluacio"] = metric_detail["cohort_avaluacio"].astype("string")
    group_base = ["servei", "periode_entrenament", "finestra_ocurrencia_meses", "horitzo_puntual_meses", "cohort_avaluacio"]

    occurrence_rows = []
    occurrence_detail = metric_detail.drop_duplicates(
        ["data_origen", "mes_objectiu", *group_base, "model_ocurrencia"]
    )
    occurrence_base = group_base + ["model_ocurrencia"]
    for key, group in occurrence_detail.groupby(occurrence_base, dropna=False, sort=True):
        key = key if isinstance(key, tuple) else (key,)
        probability_mask = (
            group["estat_actual_complet"]
            & group["probabilitat_num"].map(_finite)
            & group["ocurrencia_real_num"].map(_finite)
        )
        classified_mask = probability_mask & group["ocurrencia_prevista"].notna()
        class_group = group.loc[classified_mask]
        tp = int((class_group["ocurrencia_real"].map(bool) & class_group["ocurrencia_prevista"].map(bool)).sum())
        fp = int((~class_group["ocurrencia_real"].map(bool) & class_group["ocurrencia_prevista"].map(bool)).sum())
        fn = int((class_group["ocurrencia_real"].map(bool) & ~class_group["ocurrencia_prevista"].map(bool)).sum())
        name = dict(zip(occurrence_base, key))
        n_potential = int(group["estat_actual_complet"].sum())
        n_prob = int(probability_mask.sum())
        brier = None
        if name["model_ocurrencia"] == MODEL_FREQ_RECENT and n_prob:
            valid = group.loc[probability_mask]
            brier = float(((valid["probabilitat_num"] - valid["ocurrencia_real_num"]) ** 2).mean())
        occurrence_rows.append({
            **name,
            "n_casos_potencialment_avaluables": n_potential,
            "n_prediccions_disponibles": n_prob,
            "n_casos_sense_prediccio": int(n_potential - n_prob),
            "cobertura_prediccio": n_prob / n_potential if n_potential else None,
            "n_observacions_entrenament_min": int(group["n_observacions_model_ocurrencia"].min()),
            "n_observacions_entrenament_max": int(group["n_observacions_model_ocurrencia"].max()),
            "data_origen_inici": group["data_origen"].min(),
            "data_origen_fi": group["data_origen"].max(),
            "mes_objectiu_inici": group["mes_objectiu"].min(),
            "mes_objectiu_fi": group["mes_objectiu"].max(),
            "n_classificables": int(classified_mask.sum()),
            "encerts": int((class_group["ocurrencia_real"].map(bool) == class_group["ocurrencia_prevista"].map(bool)).sum()),
            "falsos_positius": fp, "falsos_negatius": fn,
            "exactitud": float(((class_group["ocurrencia_real"].map(bool) == class_group["ocurrencia_prevista"].map(bool)).mean())) if len(class_group) else None,
            "brier_score": brier if name["model_ocurrencia"] == MODEL_FREQ_RECENT else None,
            "n_origens": int(group.loc[probability_mask, "data_origen"].nunique()),
            "estat_mostra": "mostra_suficient_segons_llindar_configurat" if n_prob >= minim_casos_metriques else "mostra_insuficient_per_conclusio",
        })
    occurrence_metrics = pd.DataFrame(occurrence_rows)

    amount_rows = metric_detail.loc[metric_detail["estat_actual_complet"] & metric_detail["import_real_sortides_eur"].map(_finite) & pd.to_numeric(metric_detail["import_real_sortides_eur"], errors="coerce").gt(0)].copy()
    amount_rows = amount_rows.drop_duplicates(
        ["data_origen", "mes_objectiu", *group_base, "model_import"]
    )
    amount_metrics = _grouped_metrics(
        amount_rows, group_columns=group_base + ["model_import"],
        actual_col="import_real_sortides_eur", predicted_col="import_condicional_num",
        metric_name="import_condicional_positiu", minimum_cases=minim_casos_metriques,
    )

    combination_parts = []
    for metric, column in (("ponderat_per_probabilitat", "import_ponderat_num"), ("calendari_modal", "import_modal_num")):
        metric_frame = metric_detail.loc[metric_detail["estat_actual_complet"]].copy()
        measured = _grouped_metrics(
            metric_frame,
            group_columns=group_base + ["model_ocurrencia", "model_import"],
            actual_col="import_real_sortides_eur", predicted_col=column,
            metric_name=metric, minimum_cases=minim_casos_metriques,
        )
        combination_parts.append(measured)
    combination_metrics = pd.concat(combination_parts, ignore_index=True) if combination_parts else pd.DataFrame()

    paired_parts = []
    common_base = ["servei", "periode_entrenament", "finestra_ocurrencia_meses", "horitzo_puntual_meses", "cohort_avaluacio"]
    for metric, frame, model_col, actual_col, pred_col, base_cols in (
        ("import_condicional_positiu", amount_rows, "model_import", "import_real_sortides_eur", "import_condicional_num", common_base),
        ("ponderat_per_probabilitat", metric_detail.loc[metric_detail["estat_actual_complet"]], "model_ocurrencia", "import_real_sortides_eur", "import_ponderat_num", common_base + ["model_import"]),
        ("calendari_modal", metric_detail.loc[metric_detail["estat_actual_complet"]], "model_ocurrencia", "import_real_sortides_eur", "import_modal_num", common_base + ["model_import"]),
    ):
        paired = _paired_table(frame, base_columns=base_cols, model_column=model_col,
                               actual_col=actual_col, predicted_col=pred_col, metric_name=metric)
        if not paired.empty:
            paired_parts.append(paired)
    # Ocurrència: aparellament de mètriques probabilístiques sense tractar els
    # calendaris mensual/bimestral com probabilitats calibrades.
    occ_frame = occurrence_detail.loc[
        occurrence_detail["estat_actual_complet"]
        & occurrence_detail["ocurrencia_real_num"].map(_finite)
    ].copy()
    paired_occ_rows = []
    for base_key, base in occ_frame.groupby(common_base, dropna=False, sort=True):
        base_key = base_key if isinstance(base_key, tuple) else (base_key,)
        models = sorted(base["model_ocurrencia"].unique())
        for i, left_model in enumerate(models):
            for right_model in models[i + 1:]:
                left = base.loc[base["model_ocurrencia"].eq(left_model)].set_index(["data_origen", "mes_objectiu"])
                right = base.loc[base["model_ocurrencia"].eq(right_model)].set_index(["data_origen", "mes_objectiu"])
                left = left.loc[left["probabilitat_num"].map(_finite)]
                right = right.loc[right["probabilitat_num"].map(_finite)]
                common = left.index.intersection(right.index)
                if common.empty:
                    continue
                l, r = left.loc[common], right.loc[common]
                classifiable = l["ocurrencia_prevista"].notna() & r["ocurrencia_prevista"].notna()
                l_class, r_class = l.loc[classifiable], r.loc[classifiable]
                paired_occ_rows.append({
                    **dict(zip(common_base, base_key)), "metrica": "ocurrencia_classificacio_aparellada",
                    "model_esquerra": left_model, "model_dreta": right_model,
                    "n_mostra_comuna": len(common),
                    "n_classificable_comuna": int(classifiable.sum()),
                    "n_casos_potencials": int(base["ocurrencia_real_num"].map(_finite).sum() / max(1, len(models))),
                    "cobertura_conjunta": float(len(common) / (base["ocurrencia_real_num"].map(_finite).sum() / max(1, len(models)))) if base["ocurrencia_real_num"].map(_finite).sum() else None,
                    "encerts_esquerra": int((l_class["ocurrencia_prevista"].eq(l_class["ocurrencia_real"])).sum()),
                    "encerts_dreta": int((r_class["ocurrencia_prevista"].eq(r_class["ocurrencia_real"])).sum()),
                    "brier_esquerra": float(((l["probabilitat_num"] - l["ocurrencia_real_num"]) ** 2).mean()) if left_model == MODEL_FREQ_RECENT else None,
                    "brier_dreta": float(((r["probabilitat_num"] - r["ocurrencia_real_num"]) ** 2).mean()) if right_model == MODEL_FREQ_RECENT else None,
                })
    if paired_occ_rows:
        paired_parts.append(pd.DataFrame(paired_occ_rows))
    paired_metrics = pd.concat(paired_parts, ignore_index=True, sort=False) if paired_parts else pd.DataFrame()

    cumulative_rows = []
    for horizon in (3, 6, 12):
        if horizon not in horizons:
            continue
        subset = detail.loc[
            detail["horitzo_referencia_meses"].le(horizon)
            & detail["estat_actual_complet"]
        ]
        cumulative_group = ["data_origen", "servei", "periode_entrenament", "finestra_ocurrencia_meses", "model_ocurrencia", "model_import"]
        for key, group in subset.groupby(cumulative_group, dropna=False, sort=True):
            offsets = set(group["horitzo_referencia_meses"].astype(int))
            if offsets != set(range(1, horizon + 1)):
                continue
            key = key if isinstance(key, tuple) else (key,)
            name = dict(zip(cumulative_group, key))
            for metric, column in (("ponderat_per_probabilitat", "import_ponderat_num"), ("calendari_modal", "import_modal_num")):
                values = pd.to_numeric(group[column], errors="coerce")
                actual = pd.to_numeric(group["import_real_sortides_eur"], errors="coerce")
                if len(values) != horizon or not actual.map(_finite).all():
                    continue
                prediction_available = bool(values.map(_finite).all())
                predicted_total = float(values.sum()) if prediction_available else None
                actual_total = float(actual.sum())
                cumulative_rows.append({
                    **name, "horitzo_acumulat_meses": horizon, "metrica": metric,
                    "prediccio_acumulada_eur": predicted_total, "real_acumulat_eur": actual_total,
                    "real_acumulat_absolut_eur": float(actual.abs().sum()),
                    "real_absolut_per_wape_eur": float(actual.abs().sum()) if prediction_available else 0.0,
                    "error_acumulat_eur": float(predicted_total - actual_total) if prediction_available else None,
                    "dades_reals_horitzo_complet": True,
                    "prediccio_acumulada_disponible": prediction_available,
                })
    cumulative_detail = pd.DataFrame(cumulative_rows)
    cumulative = cumulative_detail.copy(deep=True)
    if not cumulative.empty:
        cumulative = cumulative.groupby(
            ["servei", "periode_entrenament", "finestra_ocurrencia_meses", "model_ocurrencia", "model_import", "horitzo_acumulat_meses", "metrica"],
            dropna=False, sort=True,
        ).agg(
            n_horitzo_complet_avaluable=("dades_reals_horitzo_complet", "sum"),
            n_prediccions_acumulades_disponibles=("prediccio_acumulada_disponible", "sum"),
            n_origens=("data_origen", "nunique"),
            n_acumulats_valids=("error_acumulat_eur", "count"),
            mae_acumulat=("error_acumulat_eur", lambda x: float(x.abs().mean())),
            rmse_acumulat=("error_acumulat_eur", lambda x: float((x.pow(2).mean()) ** 0.5)),
            biaix_acumulat=("error_acumulat_eur", "mean"),
            denominador_wape=("real_absolut_per_wape_eur", "sum"),
        ).reset_index()
        cumulative["cobertura_prediccio_acumulada"] = cumulative.apply(
            lambda row: row["n_prediccions_acumulades_disponibles"] / row["n_horitzo_complet_avaluable"]
            if row["n_horitzo_complet_avaluable"] else None,
            axis=1,
        )
        cumulative["wape_acumulat"] = cumulative.apply(
            lambda row: row["mae_acumulat"] * row["n_acumulats_valids"] / row["denominador_wape"]
            if row["denominador_wape"] > 0 and pd.notna(row["mae_acumulat"]) else None,
            axis=1,
        )

    # Aquesta taula és descriptiva: no selecciona ni declara cap guanyador.
    candidates = combination_metrics.loc[combination_metrics["metrica"].eq("ponderat_per_probabilitat")].copy() if not combination_metrics.empty else pd.DataFrame()
    if not candidates.empty:
        candidates["candidat_preliminar"] = False

    return {
        "prediccions_detallades": detail.drop(columns=["ocurrencia_real_num", "probabilitat_num", "import_condicional_num", "import_ponderat_num", "import_modal_num"]),
        "metriques_ocurrencia": occurrence_metrics,
        "metriques_import_condicional": amount_metrics,
        "metriques_combinacio": combination_metrics,
        "metriques_aparellades": paired_metrics,
        "errors_acumulats": cumulative,
        "errors_acumulats_detall": cumulative_detail,
        "candidats_preliminars": candidates,
        "auditoria_entrenament": pd.DataFrame(training_audit_rows),
        "notes_metodologiques": _notes(),
        "data_avaluacio": reference_eval,
        "origenes": origins,
        "horitzons": horizons,
        "minim_casos_metriques": minim_casos_metriques,
        "minim_observacions_mensual": minimum_monthly,
        "minim_mesos_entrenament": minimum_training_months,
    }


def construir_comparacio_compacta(result: dict[str, object]) -> pd.DataFrame:
    """Combina mètriques ja calculades en una fila descriptiva per candidat/configuració."""
    required = {"metriques_combinacio", "metriques_import_condicional", "metriques_aparellades", "errors_acumulats"}
    if not isinstance(result, dict) or not required.issubset(result):
        raise ValueError("result no conté totes les taules de backtesting necessàries")
    combination = result["metriques_combinacio"]
    if not isinstance(combination, pd.DataFrame) or combination.empty:
        return pd.DataFrame()
    keys = ["servei", "model_ocurrencia", "model_import", "periode_entrenament", "finestra_ocurrencia_meses", "horitzo_puntual_meses"]
    base = combination.loc[
        combination["metrica"].eq("ponderat_per_probabilitat")
        & combination["cohort_avaluacio"].eq("global")
    ].copy()
    if base.empty:
        return base
    base = base.rename(columns={
        "n_casos_potencialment_avaluables": "casos_potencials",
        "n_prediccions_valides": "casos_valids",
        "cobertura_prediccio": "cobertura",
        "mae": "MAE", "rmse": "RMSE", "biaix": "biaix", "wape": "WAPE",
    })
    keep = keys + ["casos_potencials", "casos_valids", "cobertura", "MAE", "RMSE", "biaix", "WAPE"]
    compact = base[[column for column in keep if column in base]].copy()

    recent = combination.loc[
        combination["metrica"].eq("ponderat_per_probabilitat")
        & combination["cohort_avaluacio"].eq("recent_12_mesos"),
        keys + ["mae"],
    ].rename(columns={"mae": "MAE_recent"})
    compact = compact.merge(recent, on=keys, how="left", validate="one_to_one")

    amounts = result["metriques_import_condicional"]
    if isinstance(amounts, pd.DataFrame) and not amounts.empty:
        amount_keys = ["servei", "model_import", "periode_entrenament", "finestra_ocurrencia_meses", "horitzo_puntual_meses"]
        amount_valid = amounts.loc[
            amounts["metrica"].eq("import_condicional_positiu")
            & amounts["cohort_avaluacio"].eq("global"),
            amount_keys + ["n_prediccions_valides"],
        ].rename(columns={"n_prediccions_valides": "mesos_pagats_estimables"})
        compact = compact.merge(amount_valid, on=amount_keys, how="left", validate="many_to_one")
    else:
        compact["mesos_pagats_estimables"] = 0
    compact["mesos_pagats_estimables"] = compact["mesos_pagats_estimables"].fillna(0).astype(int)
    compact["apte_candidat_complet"] = compact["mesos_pagats_estimables"].gt(0)

    occurrence = result.get("metriques_ocurrencia")
    minimum = int(result.get("minim_observacions_mensual", 8))
    compact["estat_configuracio_ocurrencia"] = "avaluar amb cobertura i mètriques aparellades"
    monthly_mask = compact["model_ocurrencia"].eq("periodicitat_mensual")
    compact.loc[monthly_mask & compact["finestra_ocurrencia_meses"].lt(minimum), "estat_configuracio_ocurrencia"] = (
        f"no aplicable: finestra inferior al mínim de {minimum} observacions"
    )
    if isinstance(occurrence, pd.DataFrame) and not occurrence.empty:
        occ_keys = ["servei", "model_ocurrencia", "periode_entrenament", "finestra_ocurrencia_meses", "horitzo_puntual_meses"]
        insufficient = occurrence.loc[
            occurrence["cohort_avaluacio"].eq("global")
            & occurrence["n_prediccions_disponibles"].eq(0), occ_keys
        ].drop_duplicates()
        for _, row in insufficient.iterrows():
            mask = pd.Series(True, index=compact.index)
            for key in occ_keys:
                mask &= compact[key].eq(row[key])
            mask &= compact["estat_configuracio_ocurrencia"].eq("avaluar amb cobertura i mètriques aparellades")
            compact.loc[mask, "estat_configuracio_ocurrencia"] = "sense prediccions d'ocurrència disponibles"

    paired = result["metriques_aparellades"]
    compact["resultats_aparellats"] = ""
    if isinstance(paired, pd.DataFrame) and not paired.empty:
        paired = paired.loc[
            paired["metrica"].eq("ponderat_per_probabilitat")
            & paired["cohort_avaluacio"].eq("global")
        ]
        for index, row in compact.iterrows():
            mask = (
                paired["servei"].eq(row["servei"])
                & paired["periode_entrenament"].eq(row["periode_entrenament"])
                & paired["finestra_ocurrencia_meses"].eq(row["finestra_ocurrencia_meses"])
                & paired["horitzo_puntual_meses"].eq(row["horitzo_puntual_meses"])
                & paired["model_import"].eq(row["model_import"])
                & (paired["model_esquerra"].eq(row["model_ocurrencia"]) | paired["model_dreta"].eq(row["model_ocurrencia"]))
            )
            pairs = paired.loc[mask]
            compact.at[index, "resultats_aparellats"] = "; ".join(
                f"{item['model_esquerra']} vs {item['model_dreta']}: n={item['n_mostra_comuna']}, MAE={item['mae_esquerra']:.2f}/{item['mae_dreta']:.2f}"
                for _, item in pairs.iterrows()
                if _finite(item.get("mae_esquerra")) and _finite(item.get("mae_dreta"))
            )

    cumulative = result["errors_acumulats"]
    if isinstance(cumulative, pd.DataFrame) and not cumulative.empty:
        cumulative = cumulative.loc[cumulative["metrica"].eq("ponderat_per_probabilitat")]
        for horizon in (3, 6, 12):
            values = cumulative.loc[cumulative["horitzo_acumulat_meses"].eq(horizon), [
                "servei", "model_ocurrencia", "model_import", "periode_entrenament", "finestra_ocurrencia_meses", "mae_acumulat"
            ]].rename(columns={"mae_acumulat": f"MAE_acumulat_{horizon}m"})
            join_keys = ["servei", "model_ocurrencia", "model_import", "periode_entrenament", "finestra_ocurrencia_meses"]
            compact = compact.merge(values, on=join_keys, how="left", validate="many_to_one")
    for horizon in (3, 6, 12):
        column = f"MAE_acumulat_{horizon}m"
        if column not in compact:
            compact[column] = pd.NA
    return compact.sort_values(
        ["servei", "finestra_ocurrencia_meses", "periode_entrenament", "horitzo_puntual_meses", "model_ocurrencia", "model_import"]
    ).reset_index(drop=True)


def _mapa_reals_reserva(historic: dict[str, object]) -> dict[tuple[str, pd.Timestamp], dict[str, object]]:
    frame = historic["historic_mensual"]
    months = pd.to_datetime(frame["mes_clau"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    dated = frame.assign(_month=months)
    if dated.duplicated(["servei", "_month"]).any():
        raise ValueError("L'històric mensual ha de tenir una fila per servei i mes")
    result = {}
    for _, row in dated.iterrows():
        if row["estat_completesa"] != "complet":
            continue
        amount = row["import_sortides_observades_eur"]
        occurrence = row["ocurrencia_pagament"]
        result[(row["servei"], row["_month"])] = {
            "import_real_sortides_eur": float(amount) if _finite(amount) else None,
            "ocurrencia_real": bool(occurrence) if pd.notna(occurrence) else None,
        }
    return result


def _fila_validacio_reservada(
    *, historic: dict[str, object], retard: int, data_origen: pd.Timestamp,
    mes_objectiu: pd.Timestamp, estrategia: str, predictions: pd.DataFrame,
    real_map: dict[tuple[str, pd.Timestamp], dict[str, object]],
) -> list[dict[str, object]]:
    rows = []
    for service, model_config in CONFIGURACIO_MODELS_RESERVATS.items():
        chosen = predictions.loc[
            predictions["servei"].eq(service)
            & predictions["mes_objectiu"].eq(mes_objectiu)
            & predictions["model_ocurrencia"].eq(model_config["model_ocurrencia"])
            & predictions["model_import"].eq(model_config["model_import"])
        ]
        if len(chosen) > 1:
            raise ValueError("La selecció fixada ha produït més d'una predicció per servei i mes")
        prediction = chosen.iloc[0].to_dict() if len(chosen) else {}
        actual = real_map.get((service, mes_objectiu), {})
        rows.append({
            "tipus_validacio": estrategia,
            "retard_mesos_complets": retard,
            "data_origen": data_origen,
            "ultim_mes_complet_entrenament": prediction.get(
                "ultim_mes_complet", data_origen - pd.DateOffset(months=retard + 1)
            ),
            "mes_objectiu": mes_objectiu,
            "servei": service,
            "model_ocurrencia": model_config["model_ocurrencia"],
            "model_import": model_config["model_import"],
            "n_observacions_entrenament_ocurrencia": prediction.get("n_observacions_entrenament_ocurrencia"),
            "estat_model_ocurrencia": prediction.get("estat_model_ocurrencia"),
            "probabilitat_ocurrencia_prevista": prediction.get("probabilitat_ocurrencia_sortida"),
            "ocurrencia_prevista": prediction.get("ocurrencia_prevista"),
            "import_condicional_previst_eur": prediction.get("import_condicional_pagament_eur"),
            "import_ponderat_previst_eur": prediction.get("import_ponderat_per_probabilitat_eur"),
            "import_calendari_probable_previst_eur": prediction.get("import_calendari_mes_probable_eur"),
            "import_real_sortides_eur": actual.get("import_real_sortides_eur"),
            "ocurrencia_real": actual.get("ocurrencia_real"),
            "estat_actual_complet": bool(actual),
            "prediccio_disponible": _finite(prediction.get("import_ponderat_per_probabilitat_eur")) is not None,
        })
    return rows


def _resum_mensual_reservat(detail: pd.DataFrame) -> pd.DataFrame:
    rows = []
    if detail.empty:
        return pd.DataFrame()
    for (service, delay), group in detail.groupby(["servei", "retard_mesos_complets"], sort=True):
        actual_known = group["estat_actual_complet"] & group["ocurrencia_real"].notna()
        classified = actual_known & group["ocurrencia_prevista"].notna()
        actual_occ = group.loc[classified, "ocurrencia_real"].astype(bool)
        predicted_occ = group.loc[classified, "ocurrencia_prevista"].astype(bool)
        tp = int((actual_occ & predicted_occ).sum())
        fp = int((~actual_occ & predicted_occ).sum())
        fn = int((actual_occ & ~predicted_occ).sum())
        row = {
            "servei": service,
            "retard_mesos_complets": delay,
            "model_ocurrencia": group["model_ocurrencia"].iloc[0],
            "model_import": group["model_import"].iloc[0],
            "objectius_reservats": len(MESOS_VALIDACIO_RESERVADA),
            "casos_potencials_ocurrencia": int(actual_known.sum()),
            "prediccions_ocurrencia_disponibles": int(classified.sum()),
            "cobertura_ocurrencia": float(classified.sum() / actual_known.sum()) if actual_known.sum() else None,
            "encerts_ocurrencia": tp + int((~actual_occ & ~predicted_occ).sum()),
            "veritables_positius": tp,
            "falsos_positius": fp,
            "falsos_negatius": fn,
            "exactitud_ocurrencia": float((actual_occ == predicted_occ).mean()) if len(classified) else None,
        }
        actual_amount = pd.to_numeric(group["import_real_sortides_eur"], errors="coerce")
        paid = actual_known & group["ocurrencia_real"].eq(True)
        conditional = _metrics(
            group.loc[paid, "import_real_sortides_eur"],
            group.loc[paid, "import_condicional_previst_eur"],
        )
        row.update({
            "mesos_pagats_reals": int(paid.sum()),
            "prediccions_import_condicional_disponibles": conditional["n_prediccions_valides"],
            "cobertura_import_condicional": conditional["n_prediccions_valides"] / int(paid.sum()) if paid.sum() else None,
            "MAE_import_condicional": conditional["mae"],
            "RMSE_import_condicional": conditional["rmse"],
            "biaix_import_condicional": conditional["biaix"],
            "WAPE_import_condicional": conditional["wape"],
        })
        for label, column in (
            ("ponderat", "import_ponderat_previst_eur"),
            ("calendari_probable", "import_calendari_probable_previst_eur"),
        ):
            stats = _metrics(actual_amount, group[column])
            potential = int((group["estat_actual_complet"] & actual_amount.map(_finite)).sum())
            row.update({
                f"casos_potencials_{label}": potential,
                f"prediccions_disponibles_{label}": stats["n_prediccions_valides"],
                f"cobertura_{label}": stats["n_prediccions_valides"] / potential if potential else None,
                f"MAE_{label}": stats["mae"], f"RMSE_{label}": stats["rmse"],
                f"biaix_{label}": stats["biaix"], f"WAPE_{label}": stats["wape"],
            })
        rows.append(row)
    return pd.DataFrame(rows)


def _resum_acumulat_planificacio(detail: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for delay in RETARDS_VALIDACIO_RESERVADA:
        for service in (*CONFIGURACIO_MODELS_RESERVATS, "Tots els serveis"):
            group = detail.loc[detail["retard_mesos_complets"].eq(delay)]
            if service != "Tots els serveis":
                group = group.loc[group["servei"].eq(service)]
            else:
                summed_rows = []
                for month, month_group in group.groupby("mes_objectiu", sort=True):
                    row = {"mes_objectiu": month, "servei": service}
                    for column in (
                        "import_real_sortides_eur", "import_ponderat_previst_eur",
                        "import_calendari_probable_previst_eur",
                    ):
                        values = pd.to_numeric(month_group[column], errors="coerce")
                        valid = values.map(_finite)
                        row[column] = (
                            float(values.sum())
                            if len(month_group) == len(CONFIGURACIO_MODELS_RESERVATS) and valid.all()
                            else None
                        )
                    row["estat_actual_complet"] = (
                        month_group["estat_actual_complet"].all()
                        and row["import_real_sortides_eur"] is not None
                    )
                    summed_rows.append(row)
                group = pd.DataFrame(summed_rows)
            if group.empty:
                continue
            group = group.sort_values("mes_objectiu")
            for horizon in (3, 6):
                subset = group.loc[group["mes_objectiu"].isin(MESOS_VALIDACIO_RESERVADA[:horizon])]
                for kind, column in (
                    ("ponderat", "import_ponderat_previst_eur"),
                    ("calendari_probable", "import_calendari_probable_previst_eur"),
                ):
                    actual = pd.to_numeric(subset["import_real_sortides_eur"], errors="coerce")
                    predicted = pd.to_numeric(subset[column], errors="coerce")
                    actual_valid = actual.map(_finite)
                    predicted_valid = predicted.map(_finite)
                    both = actual_valid & predicted_valid
                    actual_sum = float(actual[both].sum()) if len(subset) == horizon and bool(both.all()) else None
                    predicted_sum = float(predicted[both].sum()) if len(subset) == horizon and bool(both.all()) else None
                    difference = predicted_sum - actual_sum if actual_sum is not None and predicted_sum is not None else None
                    rows.append({
                        "servei": service,
                        "retard_mesos_complets": delay,
                        "tipus_import": kind,
                        "horitzo_acumulat_meses": horizon,
                        "mesos_objectiu_requerits": horizon,
                        "mesos_reals_valids": int(actual_valid.sum()),
                        "prediccions_valides": int(predicted_valid.sum()),
                        "cobertura_conjunta": float(both.sum() / horizon),
                        "despesa_real_acumulada_eur": actual_sum,
                        "despesa_prevista_acumulada_eur": predicted_sum,
                        "diferencia_eur": difference,
                        "diferencia_absoluta_eur": abs(difference) if difference is not None else None,
                    "diferencia_percentual": 100 * abs(difference) / abs(actual_sum) if difference is not None and actual_sum else None,
                    })
    return pd.DataFrame(rows)


def _resum_despesa_conjunta(details: pd.DataFrame) -> pd.DataFrame:
    rows = []
    if details.empty:
        return pd.DataFrame()
    for (strategy, delay, month), group in details.groupby(
        ["tipus_validacio", "retard_mesos_complets", "mes_objectiu"], sort=True
    ):
        for kind, column in (
            ("ponderat", "import_ponderat_previst_eur"),
            ("calendari_probable", "import_calendari_probable_previst_eur"),
        ):
            actual = pd.to_numeric(group["import_real_sortides_eur"], errors="coerce")
            predicted = pd.to_numeric(group[column], errors="coerce")
            valid = actual.map(_finite) & predicted.map(_finite)
            joint = len(group) == len(CONFIGURACIO_MODELS_RESERVATS) and bool(valid.all())
            rows.append({
                "tipus_resultat": "despesa_conjunta_mensual",
                "tipus_validacio": strategy,
                "retard_mesos_complets": delay,
                "mes_objectiu": month,
                "tipus_import": kind,
                "serveis_requerits": len(CONFIGURACIO_MODELS_RESERVATS),
                "serveis_amb_prediccio_i_real_valids": int(valid.sum()),
                "despesa_real_eur": float(actual.sum()) if joint else None,
                "despesa_prevista_eur": float(predicted.sum()) if joint else None,
                "MAE": abs(float(predicted.sum() - actual.sum())) if joint else None,
                "cobertura": float(valid.sum() / len(CONFIGURACIO_MODELS_RESERVATS)),
            })
    monthly = pd.DataFrame(rows)
    summary_rows = []
    if not monthly.empty:
        for (strategy, delay, kind), group in monthly.groupby(
            ["tipus_validacio", "retard_mesos_complets", "tipus_import"], sort=True
        ):
            stats = _metrics(group["despesa_real_eur"], group["despesa_prevista_eur"])
            summary_rows.append({
                "tipus_resultat": "resum_error_conjunt_mensual",
                "tipus_validacio": strategy,
                "retard_mesos_complets": delay,
                "tipus_import": kind,
                "mesos_objectiu": len(MESOS_VALIDACIO_RESERVADA),
                "casos_potencials": int(group["despesa_real_eur"].map(_finite).sum()),
                "casos_valids": stats["n_prediccions_valides"],
                "cobertura": stats["n_prediccions_valides"] / len(MESOS_VALIDACIO_RESERVADA),
                "MAE": stats["mae"], "RMSE": stats["rmse"], "biaix": stats["biaix"], "WAPE": stats["wape"],
            })
    return pd.concat([monthly, pd.DataFrame(summary_rows)], ignore_index=True, sort=False)


def _comparar_retards_aparellats(details: pd.DataFrame) -> pd.DataFrame:
    rows = []
    if details.empty or not details["retard_mesos_complets"].isin((0, 1)).all():
        return pd.DataFrame()
    for strategy in ("reentrenament_mensual", "origen_fix_abril_2026"):
        source = details.loc[details["tipus_validacio"].eq(strategy)]
        if source.empty:
            continue
        for service in (*CONFIGURACIO_MODELS_RESERVATS, "Tots els serveis"):
            if service == "Tots els serveis":
                continue
            for kind, column in (
                ("condicional", "import_condicional_previst_eur"),
                ("ponderat", "import_ponderat_previst_eur"),
                ("calendari_probable", "import_calendari_probable_previst_eur"),
            ):
                service_rows = source.loc[source["servei"].eq(service)]
                wide = service_rows.pivot(
                    index="mes_objectiu", columns="retard_mesos_complets",
                    values=[column, "import_real_sortides_eur", "ocurrencia_real"],
                )
                if not {0, 1}.issubset(set(wide[column].columns)):
                    continue
                pred0, pred1 = wide[(column, 0)], wide[(column, 1)]
                real0, real1 = wide[("import_real_sortides_eur", 0)], wide[("import_real_sortides_eur", 1)]
                actual_common = real0.map(_finite) & real1.map(_finite)
                common = pred0.map(_finite) & pred1.map(_finite) & actual_common
                if kind == "condicional":
                    paid_common = wide[("ocurrencia_real", 0)].eq(True) & wide[("ocurrencia_real", 1)].eq(True)
                    actual_common &= paid_common
                    common &= paid_common
                stats0 = _metrics(real0[common], pred0[common])
                stats1 = _metrics(real1[common], pred1[common])
                rows.append({
                    "tipus_resultat": "comparacio_retards_aparellada",
                    "tipus_validacio": strategy,
                    "servei": service,
                    "tipus_import": kind,
                    "casos_potencials_comuns": int(actual_common.sum()),
                    "casos_comuns": int(common.sum()),
                    "cobertura_comuna": float(common.sum() / actual_common.sum()) if actual_common.sum() else None,
                    "MAE_retard_0": stats0["mae"], "MAE_retard_1": stats1["mae"],
                    "diferencia_MAE_0_menys_1": stats0["mae"] - stats1["mae"] if stats0["mae"] is not None and stats1["mae"] is not None else None,
                    "RMSE_retard_0": stats0["rmse"], "RMSE_retard_1": stats1["rmse"],
                    "biaix_retard_0": stats0["biaix"], "biaix_retard_1": stats1["biaix"],
                    "WAPE_retard_0": stats0["wape"], "WAPE_retard_1": stats1["wape"],
                })
            service_rows = source.loc[source["servei"].eq(service)]
            wide_occ = service_rows.pivot(
                index="mes_objectiu", columns="retard_mesos_complets",
                values=["ocurrencia_prevista", "ocurrencia_real"],
            )
            if {0, 1}.issubset(set(wide_occ["ocurrencia_prevista"].columns)):
                pred0 = wide_occ[("ocurrencia_prevista", 0)]
                pred1 = wide_occ[("ocurrencia_prevista", 1)]
                actual0 = wide_occ[("ocurrencia_real", 0)]
                actual1 = wide_occ[("ocurrencia_real", 1)]
                actual_common = actual0.notna() & actual1.notna()
                common = pred0.notna() & pred1.notna() & actual_common
                accuracy0 = float(pred0[common].eq(actual0[common]).mean()) if common.any() else None
                accuracy1 = float(pred1[common].eq(actual1[common]).mean()) if common.any() else None
                rows.append({
                    "tipus_resultat": "comparacio_retards_aparellada",
                    "tipus_validacio": strategy,
                    "servei": service,
                    "tipus_import": "ocurrencia",
                    "casos_potencials_comuns": int(actual_common.sum()),
                    "casos_comuns": int(common.sum()),
                    "cobertura_comuna": float(common.sum() / actual_common.sum()) if actual_common.sum() else None,
                    "exactitud_retard_0": accuracy0,
                    "exactitud_retard_1": accuracy1,
                    "diferencia_exactitud_0_menys_1": accuracy0 - accuracy1 if accuracy0 is not None and accuracy1 is not None else None,
                })
        # La comparació conjunta es calcula sobre les sumes directes dels
        # quatre serveis, i només quan cada component és vàlid a tots dos retards.
        for kind, column in (
            ("ponderat", "import_ponderat_previst_eur"),
            ("calendari_probable", "import_calendari_probable_previst_eur"),
        ):
            joint_rows = []
            for (delay, month), group in source.groupby(["retard_mesos_complets", "mes_objectiu"], sort=True):
                actual = pd.to_numeric(group["import_real_sortides_eur"], errors="coerce")
                predicted = pd.to_numeric(group[column], errors="coerce")
                valid = actual.map(_finite) & predicted.map(_finite)
                joint_rows.append({
                    "mes_objectiu": month,
                    "retard_mesos_complets": delay,
                    "real": float(actual.sum()) if len(group) == len(CONFIGURACIO_MODELS_RESERVATS) and valid.all() else None,
                    "pred": float(predicted.sum()) if len(group) == len(CONFIGURACIO_MODELS_RESERVATS) and valid.all() else None,
                })
            joint = pd.DataFrame(joint_rows)
            if joint.empty:
                continue
            wide_joint = joint.pivot(index="mes_objectiu", columns="retard_mesos_complets", values=["real", "pred"])
            if not {0, 1}.issubset(set(wide_joint["pred"].columns)):
                continue
            pred0, pred1 = wide_joint[("pred", 0)], wide_joint[("pred", 1)]
            real0, real1 = wide_joint[("real", 0)], wide_joint[("real", 1)]
            actual_common = real0.map(_finite) & real1.map(_finite)
            common = pred0.map(_finite) & pred1.map(_finite) & actual_common
            stats0 = _metrics(real0[common], pred0[common])
            stats1 = _metrics(real1[common], pred1[common])
            rows.append({
                "tipus_resultat": "comparacio_retards_aparellada",
                "tipus_validacio": strategy,
                "servei": "Tots els serveis",
                "tipus_import": kind,
                "casos_potencials_comuns": int(actual_common.sum()),
                "casos_comuns": int(common.sum()),
                "cobertura_comuna": float(common.sum() / actual_common.sum()) if actual_common.sum() else None,
                "MAE_retard_0": stats0["mae"], "MAE_retard_1": stats1["mae"],
                "diferencia_MAE_0_menys_1": stats0["mae"] - stats1["mae"] if stats0["mae"] is not None and stats1["mae"] is not None else None,
                "RMSE_retard_0": stats0["rmse"], "RMSE_retard_1": stats1["rmse"],
                "biaix_retard_0": stats0["biaix"], "biaix_retard_1": stats1["biaix"],
                "WAPE_retard_0": stats0["wape"], "WAPE_retard_1": stats1["wape"],
            })
    return pd.DataFrame(rows)


def validar_mostra_reservada(
    historics_per_retard: dict[int, dict[str, object]],
) -> dict[str, pd.DataFrame | object]:
    """Executa validació mensual i planificació fixa amb seleccions congelades.

    No modifica els històrics rebuts ni les especificacions dels models. Els
    objectius avaluats són exclusivament maig-octubre de 2026.
    """
    if not isinstance(historics_per_retard, dict) or set(historics_per_retard) != set(RETARDS_VALIDACIO_RESERVADA):
        raise ValueError("Cal proporcionar els històrics separats per als retards 0 i 1")
    details = []
    for delay in RETARDS_VALIDACIO_RESERVADA:
        historic = historics_per_retard[delay]
        if not isinstance(historic, dict) or not isinstance(historic.get("historic_mensual"), pd.DataFrame):
            raise TypeError("Cada element ha de ser un històric mensual vàlid")
        if historic.get("retard_mesos_complets") != delay:
            raise ValueError("El retard de l'històric no coincideix amb la clau de configuració")
        frame = historic["historic_mensual"]
        required = {"servei", "mes_clau", "estat_completesa", "import_sortides_observades_eur", "ocurrencia_pagament"}
        missing = required.difference(frame.columns)
        if missing:
            raise ValueError(f"Falten columnes a historic_mensual: {sorted(missing)}")
        real_map = _mapa_reals_reserva(historic)

        for origin, target in zip(ORIGENS_VALIDACIO_MENSUAL, MESOS_VALIDACIO_RESERVADA):
            predicted = predecir_pagaments(
                historic, data_referencia=origin, incloure_transicio=False,
                horitzo_meses=1, finestra_ocurrencia_meses=12,
            )["prediccions_mensuals"]
            details.extend(_fila_validacio_reservada(
                historic=historic, retard=delay, data_origen=origin,
                mes_objectiu=target, estrategia="reentrenament_mensual",
                predictions=predicted, real_map=real_map,
            ))

        fixed_predictions = predecir_pagaments(
            historic, data_referencia=ORIGEN_PLANIFICACIO_FIX,
            incloure_transicio=False, horitzo_meses=6,
            finestra_ocurrencia_meses=12,
        )["prediccions_mensuals"]
        for target in MESOS_VALIDACIO_RESERVADA:
            details.extend(_fila_validacio_reservada(
                historic=historic, retard=delay, data_origen=ORIGEN_PLANIFICACIO_FIX,
                mes_objectiu=target, estrategia="origen_fix_abril_2026",
                predictions=fixed_predictions, real_map=real_map,
            ))

    monthly_detail = pd.DataFrame(details)
    monthly_validation = monthly_detail.loc[monthly_detail["tipus_validacio"].eq("reentrenament_mensual")].copy()
    planning_detail = monthly_detail.loc[monthly_detail["tipus_validacio"].eq("origen_fix_abril_2026")].copy()
    joint = _resum_despesa_conjunta(monthly_detail)
    paired = _comparar_retards_aparellats(monthly_detail)
    if not paired.empty:
        joint = pd.concat([joint, paired], ignore_index=True, sort=False)
    return {
        "resum_validacio_mensual": _resum_mensual_reservat(monthly_validation),
        "detall_mensual": monthly_detail,
        "detall_planificacio_fixa": planning_detail,
        "resum_acumulat_planificacio": _resum_acumulat_planificacio(planning_detail),
        "despesa_conjunta_i_retards": joint,
        "configuracio_models": pd.DataFrame([
            {"servei": service, **model_config} for service, model_config in CONFIGURACIO_MODELS_RESERVATS.items()
        ]),
        "retards": RETARDS_VALIDACIO_RESERVADA,
        "origen_mensual_inici": ORIGENS_VALIDACIO_MENSUAL[0],
        "origen_mensual_fi": ORIGENS_VALIDACIO_MENSUAL[-1],
        "origen_planificacio_fix": ORIGEN_PLANIFICACIO_FIX,
        "mesos_objectiu_reservats": MESOS_VALIDACIO_RESERVADA,
        "versio": VERSIO_VALIDACIO_RESERVADA,
    }


def _notes() -> list[str]:
    return [
        "Cada origen es reentrena cridant predecir_pagaments amb la data històrica; el retard de completesa aproxima la disponibilitat, no la data real d'introducció a DATA.",
        "L'històric actual incorpora correccions acceptades posteriorment; no hi ha snapshots històrics de DATA.",
        "Només són avaluables els mesos objectiu que avui consten complets. Els horitzons són respecte del mes d'origen; la distància a l'últim mes complet es mostra separadament.",
        "Les mètriques globals i recents reutilitzen orígens mòbils superposats; els parells origen-mes no són observacions independents. No es combinen horitzons diferents com si fossin una sola mostra.",
        "El Brier score només s'aplica a la freqüència empírica recent. Les regles mensual i bimestral són classificadors deterministes, no probabilitats calibrades; els empats modals no s'assignen arbitràriament.",
        "La mediana condicional ponderada per la probabilitat no és necessàriament una esperança matemàtica. Els imports extraordinaris reals es conserven; no s'aplica MAPE.",
        "Els candidats preliminars són diagnòstics dins la mostra de backtesting i no una selecció independent ni definitiva. Cal validació temporal reservada abans d'adoptar un model.",
    ]
