"""Comparació rolling-origin per als candidats explicatius d'electricitat/gas.

Reutilitza el motor consolidat de ``backtesting_explicatiu`` i no llança
ingestes ni accedeix a fonts externes. Els orígens solapats es reporten com a
casos de backtest, no com a observacions estadísticament independents.
"""
from __future__ import annotations

import math
import json
import inspect
import traceback
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Iterable
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

from backtesting_explicatiu import executar_backtesting_rolling_origin_explicatiu
from models_components_energia_gas import construir_predictor_rolling_origin_components
from backtesting_execution import (
    CheckpointStore,
    ExecutionControl,
    ExecutionTrace,
    execution_metadata,
    new_experiment_id,
    build_execution_identity,
    execution_budget,
    select_mode_origins,
)


_PROJECT_ROOT = Path(__file__).resolve().parent
_SERVICES = {"Aigua", "Electricitat", "Gas", "WiFi"}

_EXP22_TRACE_SCHEMA = {
    "escenari_id": "string", "servei": "string", "data_origen": "datetime64[ns]",
    "mes_objectiu": "datetime64[ns]",
    "periode_facturacio_inici_previst": "datetime64[ns]",
    "periode_facturacio_fi_previst": "datetime64[ns]",
    "mes_registre_economic_probable": "string", "regim_tarifari": "string",
    "escenari_disponibilitat": "string", "retard_completesa_moviments": "Int64",
    "horitzo_meses": "Int64",
    "consum_previst": "Float64", "unitat_consum": "string",
    "procedencia_consum": "string", "data_maxima_predictor": "datetime64[ns]",
    "estat_consum_fisic": "string", "data_maxima_consum_asof": "datetime64[ns]",
    "data_maxima_factura_asof": "datetime64[ns]",
    "data_maxima_component_asof": "datetime64[ns]",
    "data_maxima_moviment_complet": "datetime64[ns]",
    "data_maxima_font_predictors": "datetime64[ns]",
    "documents_exclosos_asof": "Int64", "components_exclosos_asof": "Int64",
    "moviments_exclosos_asof": "Int64", "font_calendari": "string",
    "components_disponibles_asof": "Int64", "components_enllacats_asof": "Int64",
    "components_seleccionats_contracte": "Int64", "components_descartats_asof": "Int64",
    "font_consum": "string", "font_components": "string", "font_moviments": "string",
    "estat_import": "string", "motiu_import_no_disponible": "string",
    "causa_bloqueig_economic": "string", "motius_components_descartats_asof": "string",
    "estat_calendari": "string", "estat_regim": "string",
    "canvi_regim_acreditat": "boolean", "data_regim_asof": "datetime64[ns]",
    "companyia_asof": "string", "estat_contracte": "string",
    "components_requerits": "object", "components_estimats": "object",
    "parametres_seleccionats": "object", "bases_fiscals_previstes": "object",
    "bases_fiscals_calculades": "object",
    "import_components_parcials_eur": "Float64", "import_factura_estimat_eur": "Float64",
    "import_mensual_previst_eur": "Float64",
    "import_factura_mensual_complet_eur": "Float64",
    "estat_prediccio": "string", "motiu_no_disponibilitat": "string",
    "dies_prevists": "Int64", "informacio_futura_exclosa": "boolean",
    "pagament_confirmat": "boolean", "origen_calendari": "string",
}


def assegurar_esquema_exp22_trace(frame: pd.DataFrame | None) -> pd.DataFrame:
    """Retorna EXP-22 amb camps i dtypes estables; els valors absents no són zeros."""
    result = frame.copy(deep=True) if isinstance(frame, pd.DataFrame) else pd.DataFrame()
    for field, dtype in _EXP22_TRACE_SCHEMA.items():
        if field not in result:
            if dtype.startswith("datetime"):
                result[field] = pd.Series(pd.NaT, index=result.index, dtype=dtype)
            else:
                result[field] = pd.Series(pd.NA, index=result.index, dtype=dtype)
            continue
        if dtype == "Float64":
            result[field] = pd.to_numeric(result[field], errors="coerce").astype(dtype)
        elif dtype == "Int64":
            result[field] = pd.to_numeric(result[field], errors="coerce").astype(dtype)
        elif dtype.startswith("datetime"):
            result[field] = pd.to_datetime(result[field], errors="coerce")
        elif dtype == "boolean":
            if not pd.api.types.is_bool_dtype(result[field].dtype):
                values = result[field].map({
                    True: True, False: False, "true": True, "True": True,
                    "false": False, "False": False, 1: True, 0: False,
                })
                result[field] = values.astype("boolean")
            else:
                result[field] = result[field].astype("boolean")
        else:
            result[field] = result[field].astype(dtype)
    return result


def resumir_aptitud_exp22(frame: pd.DataFrame | None) -> pd.DataFrame:
    """Compta files i valors estimats EXP-22 sense imputar imports absents."""
    trace = assegurar_esquema_exp22_trace(frame)
    columns = ["escenari_id", "servei", "escenari_disponibilitat", "retard_completesa_moviments",
               "periodes", "consums_disponibles", "imports_complets"]
    if trace.empty:
        return pd.DataFrame({
            "escenari_id": pd.Series(dtype="string"),
            "servei": pd.Series(dtype="string"),
            "escenari_disponibilitat": pd.Series(dtype="string"),
            "retard_completesa_moviments": pd.Series(dtype="Int64"),
            "periodes": pd.Series(dtype="Int64"),
            "consums_disponibles": pd.Series(dtype="Int64"),
            "imports_complets": pd.Series(dtype="Int64"),
        }, columns=columns)
    summary = trace.groupby(
        ["escenari_id", "servei", "escenari_disponibilitat", "retard_completesa_moviments"],
        dropna=False,
    ).agg(
        periodes=("mes_objectiu", "size"),
        consums_disponibles=("consum_previst", lambda values: int(values.notna().sum())),
        imports_complets=("import_factura_estimat_eur", lambda values: int(values.notna().sum())),
    ).reset_index()
    return summary[columns].astype({
        "escenari_id": "string",
        "servei": "string", "escenari_disponibilitat": "string",
        "retard_completesa_moviments": "Int64", "periodes": "Int64",
        "consums_disponibles": "Int64", "imports_complets": "Int64",
    })


def _safe_frame_phase(module: str, function: str) -> str:
    name = function.casefold()
    if "executar_quatre_configuracions" in name or name.startswith("executar_backtesting"):
        return "backtesting"
    if "metric" in name or "resum_comparatiu" in name:
        return "metriques"
    if "fiscal" in name or "impost" in name or "iva" in name:
        return "fiscalitat"
    if "calendari" in name:
        return "calendari"
    if "consum" in name or "predictor_rolling_origin_components" in name:
        return "prediccio_fisica"
    if "component" in name or "import_documental" in name:
        return "components_economics"
    if "context_asof" in name or "asof" in name:
        return "construccio_context_asof"
    if "historic_pagaments" in name or "agreg" in name and "mes" in name:
        return "agregacio_mensual"
    if "export" in name:
        return "exportacio"
    if module == "backtesting_explicatiu.py" or "backtesting" in name or "rolling_origin" in name:
        return "backtesting"
    return "fase_analitica_no_classificada"


def _safe_error_diagnostic(
    exc: Exception, *, scenario: str, policy: str, delay: int,
) -> dict[str, Any]:
    """Retorna context de traceback categòric, sense missatges ni rutes locals."""
    project_frames = []
    dependency_module = None
    error_service = None
    predictive_origin = None
    traceback_node = exc.__traceback__
    while traceback_node is not None:
        frame = traceback_node.tb_frame
        filename = Path(frame.f_code.co_filename)
        try:
            is_project = filename.resolve().is_relative_to(_PROJECT_ROOT)
        except (OSError, ValueError):
            is_project = False
        module = filename.name
        if is_project and not module.startswith("test_"):
            project_frames.append({
                "modul": module,
                "funcio": frame.f_code.co_name,
                "linia": traceback_node.tb_lineno,
            })
            local_values = frame.f_locals
            if error_service is None:
                for key in ("servei", "service", "servei_normalitzat"):
                    value = local_values.get(key)
                    if isinstance(value, str) and value in _SERVICES:
                        error_service = value
                        break
            if predictive_origin is None:
                for key in ("data_origen", "origin", "origen"):
                    value = local_values.get(key)
                    if isinstance(value, (pd.Timestamp, datetime, date)):
                        stamp = pd.Timestamp(value)
                        if not pd.isna(stamp):
                            predictive_origin = stamp.isoformat()
                            break
                    if isinstance(value, str) and len(value) >= 10:
                        try:
                            stamp = pd.Timestamp(value)
                        except (TypeError, ValueError, OverflowError):
                            continue
                        if not pd.isna(stamp) and stamp.isoformat()[:10] == value[:10]:
                            predictive_origin = stamp.isoformat()
                            break
        elif not is_project:
            dependency_module = module
        traceback_node = traceback_node.tb_next

    origin_frame = project_frames[-1] if project_frames else None
    phase = (
        _safe_frame_phase(origin_frame["modul"], origin_frame["funcio"])
        if origin_frame else "fase_projecte_no_identificada"
    )
    return {
        "escenari_id": scenario,
        "fase": phase,
        "tipus_error": type(exc).__name__,
        "modul_projecte": origin_frame["modul"] if origin_frame else "desconegut",
        "funcio_projecte": origin_frame["funcio"] if origin_frame else "desconeguda",
        "linia_projecte": origin_frame["linia"] if origin_frame else None,
        "modul_intern_dependencia": dependency_module,
        "servei": error_service,
        "origen_predictiu": predictive_origin,
        "frames_projecte": project_frames[-8:],
        "codi_causa": {
            "TypeError": "tipus_incompatible_en_calcul_o_contracte",
            "ValueError": "valor_o_contracte_invalid",
            "KeyError": "camp_requerit_absent",
        }.get(type(exc).__name__, "error_inesperat_de_processament"),
        "politica_disponibilitat": policy,
        "retard_completesa_moviments": delay,
    }


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def arrow_compatible_presentation_copy(frame: pd.DataFrame) -> pd.DataFrame:
    """Homogeneïtza columnes objecte mixtes només en una còpia per a la UI."""
    shown = frame.copy(deep=True)
    for column, dtype in shown.dtypes.items():
        if str(dtype) != "object":
            continue
        values = shown[column].dropna()
        if len({type(value) for value in values}) <= 1:
            continue
        if all(isinstance(value, (pd.Timestamp,)) or isinstance(value, str) for value in values):
            parsed = pd.to_datetime(shown[column], errors="coerce")
            if int(parsed.notna().sum()) == len(values):
                shown[column] = parsed
                continue
        shown[column] = shown[column].astype("string")
    return shown


def _metrics(frame: pd.DataFrame, prediction: str) -> dict[str, Any]:
    valid = frame[["actual_eur", prediction]].apply(pd.to_numeric, errors="coerce")
    valid = valid.loc[valid.notna().all(axis=1)]
    if valid.empty:
        return {"casos_valids": 0, "mae_eur": None, "rmse_eur": None,
                "biaix_eur": None, "mape_pct": None, "wape_pct": None}
    error = valid[prediction] - valid["actual_eur"]
    nonzero = valid["actual_eur"].ne(0)
    denominator = valid["actual_eur"].abs().sum()
    return {
        "casos_valids": int(len(valid)),
        "mae_eur": float(error.abs().mean()),
        "rmse_eur": float((error.pow(2).mean()) ** 0.5),
        "biaix_eur": float(error.mean()),
        "mape_pct": float((error.loc[nonzero].abs() / valid.loc[nonzero, "actual_eur"].abs()).mean() * 100) if nonzero.any() else None,
        "wape_pct": float(error.abs().sum() / denominator * 100) if denominator else None,
    }


def _metric_table(details: pd.DataFrame) -> pd.DataFrame:
    columns = ["servei", "regim_tarifari", "politica_disponibilitat",
               "retard_completesa_moviments", "model", "horitzo_meses",
               "casos_potencials", "casos_reals_disponibles", "casos_prediccions_disponibles",
               "casos_real_i_prediccio", "casos_sense_real", "casos_sense_prediccio",
               "casos_sense_real_ni_prediccio", "casos_valids", "casos_no_disponibles",
               "motius_no_disponibilitat", "parelles_baseline", "cobertura_pct",
               "fallbacks", "proporcio_fallback_pct", "zeros_estructurals",
               "prediccions_completes_sense_fallback", "nomes_zeros_estructurals",
               "mae_eur", "rmse_eur", "biaix_eur", "mape_pct", "wape_pct"]
    if details.empty:
        return pd.DataFrame(columns=columns)
    data = details.loc[~details.get("mostra_reservada_exclosa", pd.Series(False, index=details.index)).fillna(False)].copy()
    data["prediccio_pur_eur"] = pd.to_numeric(data.get("prediccio_candidat_eur"), errors="coerce")
    data.loc[~data.get("estat_prediccio_candidat", pd.Series(index=data.index, dtype="object")).isin(
        {"explicativa_completa", "zero_estructural_calendari"}), "prediccio_pur_eur"] = pd.NA
    data["prediccio_amb_fallback_eur"] = pd.to_numeric(data.get("prediccio_candidat_eur"), errors="coerce")
    rows = []
    group_fields = ["servei", "regim_tarifari_candidat", "politica_disponibilitat",
                    "politica_completesa_moviments", "horitzo_meses"]
    for field in group_fields:
        if field not in data:
            data[field] = pd.NA
    for keys, group in data.groupby(group_fields, dropna=False, sort=True):
        service, regime, availability, delay, horizon = keys
        potential_mask = group.get("cas_potencial", pd.Series(False, index=group.index)).fillna(False)
        potential_group = group.loc[potential_mask].copy()
        potential = int(len(potential_group))
        state = group.get("estat_prediccio_candidat", pd.Series(index=group.index, dtype="object"))
        fallback_count = int((potential_mask & state.eq("fallback_baseline")).sum())
        unavailable = potential_mask & state.eq("no_disponible")
        unavailable_reasons = group.loc[unavailable, "motiu_no_disponibilitat_candidat"].dropna().astype(str) if "motiu_no_disponibilitat_candidat" in group else pd.Series(dtype=str)
        structural_zero_count = int((potential_mask & state.eq("zero_estructural_calendari")).sum())
        for label, prediction in (("explicatiu_pur", "prediccio_pur_eur"),
                                  ("explicatiu_amb_fallback", "prediccio_amb_fallback_eur"),
                                  ("baseline", "prediccio_baseline_eur")):
            candidate_states = group.get("estat_prediccio_candidat", pd.Series(index=group.index, dtype="object"))
            prediction_available_mask = pd.to_numeric(group[prediction], errors="coerce").notna()
            if label == "explicatiu_pur":
                prediction_available_mask &= candidate_states.isin({"explicativa_completa", "zero_estructural_calendari"})
            elif label == "explicatiu_amb_fallback":
                prediction_available_mask &= candidate_states.isin({"explicativa_completa", "zero_estructural_calendari", "fallback_baseline"})
            prediction_available = int((potential_mask & prediction_available_mask).sum())
            actual_available = int((potential_mask & group["actual_eur"].notna()).sum())
            both_available_mask = potential_mask & group["actual_eur"].notna() & prediction_available_mask
            valid = group.loc[both_available_mask].copy()
            metrics = _metrics(valid, prediction)
            paired = valid.loc[pd.to_numeric(valid.get("prediccio_baseline_eur"), errors="coerce").notna()]
            monetary_count = int((
                potential_mask
                & candidate_states.eq("explicativa_completa")
                & pd.to_numeric(group.get("import_factura_estimat_eur", pd.Series(index=group.index, dtype="float64")), errors="coerce").notna()
            ).sum()) if label != "baseline" else None
            no_real = max(0, potential - actual_available)
            no_prediction = max(0, potential - prediction_available)
            no_either = int((potential_mask & ~group["actual_eur"].notna() & ~prediction_available_mask).sum())
            rows.append({"servei": service, "regim_tarifari": regime,
                         "politica_disponibilitat": availability,
                         "retard_completesa_moviments": delay,
                         "model": label, "horitzo_meses": horizon,
                         "casos_potencials": potential,
                         "casos_reals_disponibles": actual_available,
                         "casos_prediccions_disponibles": prediction_available,
                         "casos_real_i_prediccio": int(both_available_mask.sum()),
                         "casos_sense_real": no_real,
                         "casos_sense_prediccio": no_prediction,
                         "casos_sense_real_ni_prediccio": no_either,
                         "casos_valids": metrics["casos_valids"],
                         "casos_no_disponibles": int(unavailable.sum()) if label != "baseline" else None,
                         "motius_no_disponibilitat": "; ".join(sorted(set(unavailable_reasons))) if label != "baseline" else "",
                         "parelles_baseline": int(len(paired)),
                         "cobertura_pct": 100 * metrics["casos_valids"] / potential if potential else None,
                         "fallbacks": fallback_count if label == "explicatiu_amb_fallback" else 0,
                         "proporcio_fallback_pct": (100 * fallback_count / potential
                                                    if potential and label == "explicatiu_amb_fallback" else 0.0),
                         "zeros_estructurals": structural_zero_count if label != "baseline" else None,
                         "prediccions_completes_sense_fallback": monetary_count,
                         "nomes_zeros_estructurals": bool(
                             label == "explicatiu_pur" and structural_zero_count > 0 and not monetary_count
                         ) if label != "baseline" else None,
                         **{key: metrics[key] for key in ("mae_eur", "rmse_eur", "biaix_eur", "mape_pct", "wape_pct")}})
    return pd.DataFrame(rows, columns=columns)


def _paired_tables(details: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    detail_columns = ["model", "servei", "regim_tarifari", "politica_disponibilitat",
                      "politica_completesa_moviments", "data_origen", "mes_objectiu", "horitzo_meses",
                      "actual_eur", "prediccio_candidat_eur", "prediccio_baseline_eur",
                      "error_candidat_eur", "error_baseline_eur"]
    metric_columns = ["model", "servei", "regim_tarifari", "politica_disponibilitat",
                      "politica_completesa_moviments", "horitzo_meses", "casos_aparellats",
                      "mae_candidat_eur", "mae_baseline_eur", "rmse_candidat_eur",
                      "rmse_baseline_eur", "biaix_candidat_eur", "biaix_baseline_eur",
                      "wape_candidat_pct", "wape_baseline_pct"]
    if details.empty:
        return pd.DataFrame(columns=detail_columns), pd.DataFrame(columns=metric_columns)
    work = details.copy(deep=True)
    for field in ("regim_tarifari_candidat", "politica_disponibilitat", "politica_completesa_moviments"):
        if field not in work:
            work[field] = pd.NA
    keys = ["servei", "data_origen", "mes_objectiu", "horitzo_meses"]
    baseline = work.loc[
        work.get("prediccio_baseline_eur", pd.Series(index=work.index, dtype="float64")).notna(),
        [*keys, "actual_eur", "prediccio_baseline_eur"],
    ].copy()
    if baseline.duplicated(keys).any():
        raise ValueError("Claus rolling-origin del baseline no unívoques")
    state = work.get("estat_prediccio_candidat", pd.Series(index=work.index, dtype="object"))
    amount = pd.to_numeric(work.get("prediccio_candidat_eur"), errors="coerce")
    candidate_parts = []
    for model, accepted in (
        ("explicatiu_pur", {"explicativa_completa", "zero_estructural_calendari"}),
        ("explicatiu_amb_fallback", {"explicativa_completa", "zero_estructural_calendari", "fallback_baseline"}),
    ):
        mask = state.isin(accepted) & amount.notna()
        if mask.any():
            part = work.loc[mask, [*keys, "actual_eur", "regim_tarifari_candidat",
                                   "politica_disponibilitat", "politica_completesa_moviments"]].copy()
            part["model"] = model
            part["prediccio_candidat_eur"] = amount.loc[mask]
            candidate_parts.append(part)
    if not candidate_parts or baseline.empty:
        return pd.DataFrame(columns=detail_columns), pd.DataFrame(columns=metric_columns)
    candidates = pd.concat(candidate_parts, ignore_index=True)
    if candidates.duplicated(["model", *keys]).any():
        raise ValueError("Claus rolling-origin del candidat no unívoques")
    models = candidates[["model"]].drop_duplicates()
    baseline_by_model = baseline.merge(models, how="cross")
    paired = candidates.merge(baseline_by_model, on=["model", *keys], suffixes=("_candidat", "_baseline"),
                              how="inner", validate="one_to_one")
    paired = paired.loc[
        paired["actual_eur_candidat"].notna()
        & paired["actual_eur_baseline"].notna()
        & paired["prediccio_candidat_eur"].notna()
        & paired["prediccio_baseline_eur"].notna()
    ].copy()
    if not paired.empty and not paired["actual_eur_candidat"].eq(paired["actual_eur_baseline"]).all():
        raise ValueError("Els outcomes aparellats no són idèntics entre candidat i baseline")
    paired["actual_eur"] = paired["actual_eur_candidat"]
    paired["error_candidat_eur"] = paired["prediccio_candidat_eur"] - paired["actual_eur"]
    paired["error_baseline_eur"] = paired["prediccio_baseline_eur"] - paired["actual_eur"]
    summary = []
    paired["regim_tarifari"] = paired["regim_tarifari_candidat"]
    pair_group_fields = ["model", "servei", "regim_tarifari", "politica_disponibilitat",
                         "politica_completesa_moviments", "horitzo_meses"]
    for keys, group in paired.groupby(pair_group_fields, dropna=False, sort=True):
        model, service, regime, availability, delay, horizon = keys
        candidate_metrics = _metrics(
            group.rename(columns={"actual_eur": "actual_eur", "prediccio_candidat_eur": "candidate"}), "candidate"
        )
        baseline_metrics = _metrics(
            group.rename(columns={"actual_eur": "actual_eur", "prediccio_baseline_eur": "baseline"}), "baseline"
        )
        summary.append({
            "model": model, "servei": service, "regim_tarifari": regime,
            "politica_disponibilitat": availability,
            "politica_completesa_moviments": delay, "horitzo_meses": horizon,
            "casos_aparellats": len(group),
            "mae_candidat_eur": candidate_metrics["mae_eur"],
            "mae_baseline_eur": baseline_metrics["mae_eur"],
            "rmse_candidat_eur": candidate_metrics["rmse_eur"],
            "rmse_baseline_eur": baseline_metrics["rmse_eur"],
            "biaix_candidat_eur": candidate_metrics["biaix_eur"],
            "biaix_baseline_eur": baseline_metrics["biaix_eur"],
            "wape_candidat_pct": candidate_metrics["wape_pct"],
            "wape_baseline_pct": baseline_metrics["wape_pct"],
        })
    return paired.reindex(columns=detail_columns), pd.DataFrame(summary, columns=metric_columns)


def _accumulated_table(details: pd.DataFrame) -> pd.DataFrame:
    columns = ["servei", "regim_tarifari", "politica_disponibilitat",
               "retard_completesa_moviments", "model", "data_origen",
               "horitzo_acumulat", "mesos_requerits",
               "mesos_amb_real", "mesos_amb_prediccio", "real_acumulat_eur", "previst_acumulat_eur",
               "error_acumulat_eur", "estat"]
    if details.empty:
        return pd.DataFrame(columns=columns)
    work = details.copy(deep=True)
    for field in ("regim_tarifari_candidat", "politica_disponibilitat", "politica_completesa_moviments"):
        if field not in work:
            work[field] = pd.NA
    rows = []
    allowed = {
        "explicatiu_pur": {"explicativa_completa", "zero_estructural_calendari"},
        "explicatiu_amb_fallback": {"explicativa_completa", "zero_estructural_calendari", "fallback_baseline"},
        "baseline": None,
    }
    for keys, group in work.groupby(
        ["servei", "regim_tarifari_candidat", "politica_disponibilitat",
         "politica_completesa_moviments", "data_origen"], dropna=False, sort=True
    ):
        service, regime, availability, delay, origin = keys
        group = group.sort_values("horitzo_meses")
        for horizon in (3, 6, 12):
            window = group.loc[pd.to_numeric(group["horitzo_meses"], errors="coerce").le(horizon)].head(horizon)
            for model, eligible_states in allowed.items():
                pred_col = "prediccio_baseline_eur" if model == "baseline" else "prediccio_candidat_eur"
                selected = window.copy()
                if eligible_states is not None:
                    selected = selected.loc[selected.get("estat_prediccio_candidat", pd.Series(index=selected.index, dtype="object")).isin(eligible_states)]
                valid_real = selected["actual_eur"].notna()
                valid_pred = pd.to_numeric(selected.get(pred_col), errors="coerce").notna()
                complete = len(window) == horizon and int(valid_real.sum()) == horizon and int(valid_pred.sum()) == horizon
                actual_total = float(pd.to_numeric(selected.loc[valid_real, "actual_eur"], errors="coerce").sum()) if valid_real.any() else None
                forecast_total = float(pd.to_numeric(selected.loc[valid_pred, pred_col], errors="coerce").sum()) if valid_pred.any() else None
                rows.append({"servei": service, "regim_tarifari": regime,
                             "politica_disponibilitat": availability,
                             "retard_completesa_moviments": delay,
                             "model": model, "data_origen": origin,
                             "horitzo_acumulat": horizon, "mesos_requerits": horizon,
                             "mesos_amb_real": int(valid_real.sum()), "mesos_amb_prediccio": int(valid_pred.sum()),
                             "real_acumulat_eur": actual_total if complete else None,
                             "previst_acumulat_eur": forecast_total if complete else None,
                             "error_acumulat_eur": forecast_total - actual_total if complete else None,
                             "estat": "complet" if complete else "acumulat_incomplet"})
    return pd.DataFrame(rows, columns=columns)


def executar_backtesting_components_energia_gas(
    factures_raw_df: pd.DataFrame, moviments_df: pd.DataFrame, components_df: pd.DataFrame,
    *, driver_provider: Callable[..., dict[str, Any]], dates_origen: Iterable[object],
    data_avaluacio, politica_disponibilitat: str = "acreditada",
    retard_mesos_complets: int = 1, horitzo_maxim: int = 12,
    incloure_candidat_ordinari: bool = False,
    fi_mostra_desenvolupament="2026-02-01",
    initial_partial_rows: dict[str, list[dict]] | None = None,
    completed_origin_keys: Iterable[str] = (),
    progress_callback=None,
    stop_requested=None,
) -> dict[str, pd.DataFrame]:
    """Executa una sola passada del motor per al candidat i el baseline.

    El provider de drivers rep només dades d'entrenament filtrades a cada
    origen. El motor existent gestiona R0/R1, els objectius, el tall de
    desenvolupament i l'exclusió de maig–octubre de 2026.
    """
    predictor = construir_predictor_rolling_origin_components(components_df, driver_provider)
    result = executar_backtesting_rolling_origin_explicatiu(
        factures_raw_df, moviments_df, dates_origen=dates_origen,
        data_avaluacio=data_avaluacio, predictor_candidat=predictor,
        politica_disponibilitat=politica_disponibilitat,
        retard_mesos_complets=retard_mesos_complets,
        horitzo_maxim=horitzo_maxim,
        incloure_candidat_ordinari=incloure_candidat_ordinari,
        fi_mostra_desenvolupament=fi_mostra_desenvolupament,
        initial_partial_rows=initial_partial_rows,
        completed_origin_keys=completed_origin_keys,
        progress_callback=progress_callback,
        stop_requested=stop_requested,
    )
    return _finalize_component_result(result)


def _finalize_component_result(result: dict[str, Any]) -> dict[str, Any]:
    details = result.get("detall", pd.DataFrame()).copy(deep=True)
    if not details.empty:
        details = details.loc[details["servei"].isin({"Electricitat", "Gas"})].copy()
    result["detall"] = details
    result["aparellades"] = details.loc[
        details.get("cas_aparellat", pd.Series(False, index=details.index)).fillna(False)
    ].copy() if not details.empty else details.copy()
    result["metriques_candidates"] = _metric_table(details)
    result["errors_acumulats_candidates"] = _accumulated_table(details)
    paired, paired_metrics = _paired_tables(details)
    result["comparacio_aparellada_candidates"] = paired
    result["metriques_aparellades_candidates"] = paired_metrics
    result["traçabilitat_candidat"] = assegurar_esquema_exp22_trace(
        result.get("traçabilitat_candidat")
    )
    return result


def _restaurar_resultat_components(rows: dict[str, list[dict]]) -> dict[str, Any]:
    tables = ("detall", "auditoria_entrenament", "auditoria_calendari",
              "calendari_projectat", "traçabilitat_candidat")
    result = {key: pd.DataFrame(rows.get(key, [])) for key in tables}
    if "traçabilitat_cost_ordinari" in rows:
        result["traçabilitat_cost_ordinari"] = pd.DataFrame(rows["traçabilitat_cost_ordinari"])
    return _finalize_component_result(result)


def executar_quatre_configuracions_components(
    factures_raw_df: pd.DataFrame, moviments_df: pd.DataFrame,
    components_df: pd.DataFrame, *,
    dates_origen: Iterable[object], data_avaluacio,
    driver_provider_factory: Callable[[int], Callable[..., dict[str, Any]]] | None = None,
    horitzo_maxim: int = 12, fi_mostra_desenvolupament="2026-02-01",
    incloure_candidat_ordinari: bool = False,
    mode: str | None = None, budget_seconds: float | None = None,
    max_origins: int | None = None, selected_scenarios: Iterable[str] | None = None,
    cancellation_event=None, progress_callback=None,
    checkpoint_root: str | Path | None = None,
    experiment_id: str | None = None, resume: bool = False,
) -> dict[str, dict[str, Any]]:
    """Executa combinacions en seqüència, opcionalment amb progrés i represa.

    El mode controlat requereix un directori de checkpoint explícit, fora del
    repositori. Cada origen complet es desa abans de comunicar-ne el progrés.
    """
    if driver_provider_factory is None:
        from integracio_models_explicatius import construir_driver_provider_diagnostic

        def driver_provider_factory(delay):
            return construir_driver_provider_diagnostic(
                moviments_df, components_df, retard_mesos_complets=delay,
                factures_raw_df=factures_raw_df, incloure_candidat_ordinari=incloure_candidat_ordinari,
            )

    trace = ExecutionTrace()
    all_scenarios = [
        f"{policy}_R{delay}"
        for policy in ("acreditada", "emissio_aproximada")
        for delay in (0, 1)
    ]
    if mode is None:
        if any(value is not None for value in (budget_seconds, max_origins, selected_scenarios,
                                                cancellation_event, progress_callback,
                                                checkpoint_root, experiment_id)) or resume:
            raise ValueError("cal indicar un mode per activar el control d'execució")
        origins = sorted({pd.Timestamp(value) for value in dates_origen})
        scenarios = all_scenarios
    else:
        if checkpoint_root is None:
            raise ValueError("el mode controlat requereix un directori local de checkpoint explícit")
        execution_budget(mode, budget_seconds)
        origins = select_mode_origins(dates_origen, mode=mode, max_origins=max_origins)
        scenarios = list(selected_scenarios) if selected_scenarios is not None else all_scenarios
        if not scenarios or len(set(scenarios)) != len(scenarios) or any(item not in all_scenarios for item in scenarios):
            raise ValueError("la selecció d'escenaris és buida o conté valors no vàlids")
        if resume and not experiment_id:
            raise ValueError("cal l'identificador de l'experiment per reprendre")

    store = None
    control = None
    effective_experiment_id = experiment_id or new_experiment_id()
    origin_keys = [origin.isoformat() for origin in origins]
    try:
        factory_source = inspect.getsource(driver_provider_factory)
    except (OSError, TypeError):
        factory_source = f"{getattr(driver_provider_factory, '__module__', '')}.{getattr(driver_provider_factory, '__qualname__', type(driver_provider_factory).__name__)}"
    factory_source_hash = __import__("hashlib").sha256(factory_source.encode("utf-8")).hexdigest()
    code_paths = {
        "backtesting_components_explicatius.py": Path(__file__),
        "backtesting_explicatiu.py": _PROJECT_ROOT / "backtesting_explicatiu.py",
        "backtesting_execution.py": _PROJECT_ROOT / "backtesting_execution.py",
        "integracio_models_explicatius.py": _PROJECT_ROOT / "integracio_models_explicatius.py",
        "models_components_energia_gas.py": _PROJECT_ROOT / "models_components_energia_gas.py",
        "normalitzacio_moviments.py": _PROJECT_ROOT / "normalitzacio_moviments.py",
        "conciliacio_economica.py": _PROJECT_ROOT / "conciliacio_economica.py",
        "historic_pagaments.py": _PROJECT_ROOT / "historic_pagaments.py",
        "normalitzacio.py": _PROJECT_ROOT / "normalitzacio.py",
        "models_explicatius.py": _PROJECT_ROOT / "models_explicatius.py",
        "prediccio_pagaments.py": _PROJECT_ROOT / "prediccio_pagaments.py",
        "prediccio_consum.py": _PROJECT_ROOT / "prediccio_consum.py",
        "calendari_explicatiu.py": _PROJECT_ROOT / "calendari_explicatiu.py",
    }
    if incloure_candidat_ordinari:
        for name in ("models_cost_ordinari.py", "evidencia_components_economics.py"):
            code_paths[name] = _PROJECT_ROOT / name
    identity = build_execution_identity(
        {
            "factures": factures_raw_df,
            "moviments": moviments_df,
            "components": components_df,
        },
        parameters={
            "mode": mode,
            "escenaris": scenarios,
            "origenes": origin_keys,
            "data_avaluacio": pd.Timestamp(data_avaluacio).isoformat(),
            "horitzo_maxim": int(horitzo_maxim),
            "incloure_candidat_ordinari": bool(incloure_candidat_ordinari),
            "fi_mostra_desenvolupament": pd.Timestamp(fi_mostra_desenvolupament).isoformat(),
            "factory_source_sha256": factory_source_hash,
        },
        code_files=code_paths,
    )
    if mode is not None:
        store = CheckpointStore(checkpoint_root, effective_experiment_id, repository_root=_PROJECT_ROOT)
        store.initialize(
            identity=identity, scenarios=scenarios, origins=origin_keys, resume=resume,
        )
        control = ExecutionControl(
            mode=mode, budget_seconds=budget_seconds,
            cancellation_event=cancellation_event, progress_callback=progress_callback,
            total_units=len(scenarios) * len(origins),
            prior_durations=store.prior_durations(),
        )
        control.started = trace.wall

    results: dict[str, dict[str, Any]] = {}
    for scenario in scenarios:
        policy, delay_token = scenario.rsplit("_R", 1)
        delay = int(delay_token)
        completed_keys = store.completed_origins(scenario) if store is not None else set()
        prior_rows = store.load_scenario(scenario) if store is not None else {}
        if store is not None and len(completed_keys) == len(origin_keys):
            result = _restaurar_resultat_components(prior_rows)
            result.update({
                "execution_status": "complete",
                "origenes_completados": sorted(completed_keys),
                "origenes_totals": len(origin_keys),
            })
        elif control is not None and control.should_stop():
            result = _restaurar_resultat_components(prior_rows)
            result.update({
                "execution_status": "partial" if completed_keys else "not_started",
                "origenes_completados": sorted(completed_keys),
                "origenes_totals": len(origin_keys),
            })
        else:
            trace.scenario(scenario)
            try:
                provider = driver_provider_factory(delay)

                def on_progress(event):
                    if event.get("event") == "origin_completed":
                        store.save_origin(
                            scenario, event["origin"], event.get("tables", {}),
                            duration_seconds=event["duration_seconds"],
                        )
                        control.emit({
                            **event, "scenario": scenario,
                            "checkpoint_id": effective_experiment_id,
                        }, duration_seconds=event["duration_seconds"])
                    elif control is not None:
                        control.emit({**event, "scenario": scenario})

                result = executar_backtesting_components_energia_gas(
                    factures_raw_df, moviments_df, components_df,
                    driver_provider=provider, dates_origen=origins,
                    data_avaluacio=data_avaluacio,
                    politica_disponibilitat=policy,
                    retard_mesos_complets=delay,
                    horitzo_maxim=horitzo_maxim,
                    incloure_candidat_ordinari=incloure_candidat_ordinari,
                    fi_mostra_desenvolupament=fi_mostra_desenvolupament,
                    initial_partial_rows=prior_rows,
                    completed_origin_keys=completed_keys,
                    progress_callback=on_progress if control is not None else None,
                    stop_requested=control.should_stop if control is not None else None,
                )
            except KeyboardInterrupt:
                if control is None:
                    raise
                control.cancellation_event.set()
                control.should_stop()
                completed_keys = store.completed_origins(scenario)
                result = _restaurar_resultat_components(store.load_scenario(scenario))
                result["origenes_completados"] = sorted(completed_keys)
                result["origenes_totals"] = len(origin_keys)
                result["execution_status"] = "partial" if completed_keys else "not_started"
                result["execution_stop_reason"] = "cancelled"
            except Exception as exc:
                saved_rows = store.load_scenario(scenario) if store is not None else prior_rows
                if store is not None:
                    completed_keys = store.completed_origins(scenario)
                partial_result = _restaurar_resultat_components(saved_rows)
                partial_result.update({
                    "escenari_id": scenario,
                    "politica_disponibilitat": policy,
                    "retard_completesa_moviments": delay,
                    "incloure_candidat_ordinari": bool(incloure_candidat_ordinari),
                    "origenes_completados": sorted(completed_keys),
                    "origenes_totals": len(origin_keys),
                    "execution_status": "error_partial" if any(saved_rows.values()) else "error",
                    "error_execucio": _safe_error_diagnostic(
                        exc, scenario=scenario, policy=policy, delay=delay,
                    ),
                    "experiment_id": effective_experiment_id,
                    "checkpoint_directory": str(store.directory) if store is not None else None,
                })
                result = partial_result
                results[scenario] = result
                if control is not None:
                    control.emit({"event": "scenario_error", "scenario": scenario,
                                  "error": result["error_execucio"]})
                continue
            finally:
                trace.scenario(None)
        result["execution_status"] = result.get("execution_status", "complete")
        result["execution_stop_reason"] = (
            control.stop_reason if control is not None else result.get("execution_stop_reason")
        )
        if effective_experiment_id is not None:
            result["experiment_id"] = effective_experiment_id
        if store is not None:
            result["checkpoint_directory"] = str(store.directory)
        for key in (
            "detall", "metriques_candidates", "metriques_aparellades_candidates",
            "errors_acumulats_candidates", "traçabilitat_candidat",
            "calendari_projectat", "auditoria_calendari", "traçabilitat_cost_ordinari",
        ):
            frame = result.get(key)
            if isinstance(frame, pd.DataFrame):
                frame = frame.copy(deep=True)
                if "escenari_id" in frame:
                    frame["escenari_id"] = scenario
                else:
                    frame.insert(0, "escenari_id", scenario)
                result[key] = frame
        result["traçabilitat_candidat"] = assegurar_esquema_exp22_trace(
            result.get("traçabilitat_candidat")
        )
        result["escenari_id"] = scenario
        result["politica_disponibilitat"] = policy
        result["retard_completesa_moviments"] = delay
        result["incloure_candidat_ordinari"] = bool(incloure_candidat_ordinari)
        results[scenario] = result
        if control is not None and control.should_stop():
            for remaining in scenarios[scenarios.index(scenario) + 1:]:
                remaining_policy, remaining_delay = remaining.rsplit("_R", 1)
                remaining_keys = store.completed_origins(remaining)
                remaining_rows = store.load_scenario(remaining)
                results[remaining] = _restaurar_resultat_components(remaining_rows)
                results[remaining].update({
                    "escenari_id": remaining,
                    "politica_disponibilitat": remaining_policy,
                    "retard_completesa_moviments": int(remaining_delay),
                    "incloure_candidat_ordinari": bool(incloure_candidat_ordinari),
                    "origenes_completados": sorted(remaining_keys),
                    "origenes_totals": len(origin_keys),
                    "execution_status": "partial" if remaining_keys else "not_started",
                    "execution_stop_reason": control.stop_reason,
                    "experiment_id": effective_experiment_id,
                    "checkpoint_directory": str(store.directory),
                })
            break
    complete = {scenario: result.get("origenes_completados", []) for scenario, result in results.items()}
    final_status = "complete" if all(result["execution_status"] == "complete" for result in results.values()) else "partial"
    metadata = execution_metadata(
        identity=identity, experiment_id=effective_experiment_id, trace=trace, store=store,
        resume=resume, origins=origin_keys, complete=complete,
        configuration={
            "mode": mode, "budget_seconds": control.budget_seconds if control else None,
            "horizon_months": horitzo_maxim, "status": final_status,
            "stop_reason": control.stop_reason if control else None,
            "development_cutoff": (pd.Timestamp(fi_mostra_desenvolupament) + pd.offsets.MonthEnd(0)).date().isoformat(),
            "models": ["baseline", "explicatiu_estricte"] + (["ordinari"] if incloure_candidat_ordinari else []),
            "scenario_configuration": {
                name: {"policy": name.rsplit("_R", 1)[0], "delay_months": int(name[-1]),
                       "status": result["execution_status"]}
                for name, result in results.items()
            },
        },
    )
    if store is not None:
        state = "complete" if final_status == "complete" else (control.stop_reason or "partial")
        store.set_state(state, execution_session=metadata["current_session"])
    for result in results.values():
        result["execution_metadata"] = metadata
    return results


def resum_comparatiu_quatre_configuracions(
    results: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    """Taula compacta amb denominadors explícits, sense ordenar per MAE."""
    parts = []
    for scenario, result in results.items():
        if result.get("error_execucio"):
            continue
        frame = result.get("metriques_candidates")
        if not isinstance(frame, pd.DataFrame) or frame.empty:
            continue
        part = frame.copy(deep=True)
        if "escenari_id" not in part:
            part.insert(0, "escenari_id", scenario)
        parts.append(part)
    return pd.concat(parts, ignore_index=True, sort=False) if parts else pd.DataFrame()


def resumir_aptitud_cost_ordinari(results: dict[str, dict[str, Any]]) -> pd.DataFrame:
    """Compta mesos objectiu i períodes projectats per origen, servei i règim."""
    rows = []
    for scenario, result in results.items():
        trace = result.get("traçabilitat_cost_ordinari")
        if not isinstance(trace, pd.DataFrame) or trace.empty:
            continue
        keys = ["servei", "regim_cost_ordinari", "data_origen"]
        for (service, regime, origin), group in trace.groupby(keys, dropna=False, sort=True):
            projected = group["periode_projectat"].eq(True)
            complete = (
                projected & group["estat_cost_ordinari"].eq("ordinari_complet")
                & group["import_ordinari_estimat_eur"].notna()
            )
            reasons = group.loc[~complete, "motiu_cost_ordinari"].replace("", pd.NA).dropna().value_counts()
            contractual = group.get("motiu_contractual_cost_ordinari", pd.Series(dtype=str))
            rows.append({
                "escenari_id": scenario, "servei": service, "regim_cost_ordinari": regime,
                "data_origen": origin, "mesos_objectiu": group["mes_objectiu"].nunique(),
                "mesos_sense_periode_projectat": group.loc[~projected, "mes_objectiu"].nunique(),
                "periodes_projectats": int(projected.sum()),
                "periodes_amb_import_ordinari": int(complete.sum()),
                "periodes_bloquejats": int((projected & ~complete).sum()),
                "motius_i_casos": " | ".join(f"{reason} ({count})" for reason, count in reasons.items()),
                "motius_contractuals_sense_periode": " | ".join(sorted(set(contractual.dropna()) - {""})),
            })
    return pd.DataFrame(rows)


def exportar_quatre_configuracions_zip(
    results: dict[str, dict[str, Any]], *, manifest: dict[str, Any] | None = None,
    include_partial: bool = False,
) -> bytes:
    """Empaqueta EXP-22/23; els parcials requereixen opt-in i queden marcats."""
    statuses = {
        scenario: result.get(
            "execution_status", "error" if result.get("error_execucio") else "complete"
        )
        for scenario, result in results.items()
    }
    incomplete = {key: value for key, value in statuses.items() if value != "complete"}
    if incomplete and not include_partial:
        raise ValueError("l'exportació conté escenaris incomplets; indiqueu include_partial=True")
    payload = BytesIO()
    excluded = {"document_id", "hash_pdf", "factura_id", "fitxer_id", "numero_factura"}
    tables = {
        "EXP22_periode": "traçabilitat_candidat",
        "EXP22_cost_ordinari": "traçabilitat_cost_ordinari",
        "EXP22_cobertura_cost_ordinari": "cobertura_cost_ordinari",
        "EXP22_calendari": "calendari_projectat",
        "EXP22_diagnostic_calendari": "auditoria_calendari",
        "EXP23_individuals": "metriques_candidates",
        "EXP23_aparellades": "metriques_aparellades_candidates",
        "EXP23_acumulats_3_6_12": "errors_acumulats_candidates",
        "EXP23_detall": "detall",
    }
    metadata = {
        **{key: manifest[key] for key in ("tall_desenvolupament", "mostra_reservada",
                                          "fonts_reutilitzades", "horitzo_maxim")
           if manifest and key in manifest},
        "execution": next((result["execution_metadata"] for result in results.values()
                           if "execution_metadata" in result), None),
        "escenaris": [],
        "estat_execucio": "partial" if incomplete else "complete",
        "escenaris_incomplets": incomplete,
    }
    with ZipFile(payload, "w", compression=ZIP_DEFLATED) as archive:
        for scenario, result in results.items():
            metadata["escenaris"].append({
                "escenari_id": scenario,
                "politica_disponibilitat": result.get("politica_disponibilitat"),
                "retard_completesa_moviments": result.get("retard_completesa_moviments"),
                "incloure_candidat_ordinari": result.get("incloure_candidat_ordinari", False),
                "estat": statuses[scenario],
                "error_execucio": result.get("error_execucio"),
            })
            for label, key in tables.items():
                frame = (
                    resumir_aptitud_cost_ordinari({scenario: result}) if key == "cobertura_cost_ordinari"
                    else result.get(key)
                )
                if key == "traçabilitat_candidat":
                    if not isinstance(frame, pd.DataFrame):
                        continue
                    frame = assegurar_esquema_exp22_trace(frame)
                if not isinstance(frame, pd.DataFrame) or (frame.empty and key != "traçabilitat_candidat"):
                    continue
                if statuses[scenario] in {"error", "error_partial"} and frame.empty:
                    continue
                safe = frame[[column for column in frame.columns if column not in excluded]].copy(deep=True)
                if key == "traçabilitat_cost_ordinari":
                    for column in (
                        "documents_contracte_ordinari_asof", "documents_parametres_ordinaris_asof",
                        "documents_drivers_ordinaris_asof",
                    ):
                        if column in safe:
                            safe[f"nombre_{column}"] = safe.pop(column).map(
                                lambda ids: len(ids) if isinstance(ids, (tuple, list)) else None
                            )
                    column = "ajustos_extraordinaris_documentats_asof"
                    if column in safe:
                        safe[column] = safe[column].map(
                            lambda items: tuple({k: v for k, v in item.items() if k not in excluded} for item in items)
                            if isinstance(items, (tuple, list)) else None
                        )
                if "escenari_id" in safe:
                    safe["escenari_id"] = scenario
                else:
                    safe.insert(0, "escenari_id", scenario)
                content = safe.to_csv(index=False).encode("utf-8-sig")
                archive.writestr(f"{scenario}/{label}.csv", content)
        archive.writestr("manifest.json", json.dumps(metadata, ensure_ascii=False, default=str, indent=2))
    return payload.getvalue()
