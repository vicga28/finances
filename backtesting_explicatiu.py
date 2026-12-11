"""Infraestructura rolling-origin de models explicatius amb fonts injectades.

El predictor candidat és un callback pur que rep només la seva mostra d'entrenament
as-of. Les dades reals i la mostra reservada maig-octubre de 2026 no s'utilitzen.
"""
from __future__ import annotations

import math
import inspect
import time
from collections.abc import Callable, Iterable

import pandas as pd

from historic_pagaments import construir_historic_pagaments
from models_explicatius import (
    construir_base_explicativa,
    construir_mostra_entrenament_explicativa,
)
from normalitzacio import construir_esdeveniments_factura_df, normalitzar_factures
from normalitzacio_moviments import preparar_moviments_economics
from prediccio_pagaments import predecir_pagaments
from conciliacio_economica import (
    aplicar_correccions_manuals_moviments,
    generar_candidats_conciliacio,
    seleccionar_correspondencies_plausibles,
)


_BASELINE = {
    "Aigua": ("periodicitat_bimestral_fase_inferida", "mediana_ultims_6_pagaments"),
    "Electricitat": ("periodicitat_mensual", "mediana_ultims_3_pagaments"),
    "Gas": ("periodicitat_bimestral_fase_inferida", "mediana_ultims_3_pagaments"),
    "WiFi": ("periodicitat_mensual", "ultim_pagament_valid"),
}
_RESERVA_INICI = pd.Timestamp("2026-05-01")
_RESERVA_FI = pd.Timestamp("2026-10-01")
_DEV_FINAL_PER_DEFECTE = pd.Timestamp("2026-02-01")


def generar_origens_desenvolupament(
    inici="2023-07-01", fi=_DEV_FINAL_PER_DEFECTE,
) -> pd.DatetimeIndex:
    """Retorna tots els orígens mensuals prioritaris dins del desenvolupament."""
    start = pd.Timestamp(inici).to_period("M").to_timestamp()
    end = pd.Timestamp(fi).to_period("M").to_timestamp()
    if end < start:
        raise ValueError("el final del desenvolupament no pot precedir l'inici")
    return pd.date_range(start, end, freq="MS")


def _finite(value):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def fusionar_traçabilitat_calendari(
    calendari_df: pd.DataFrame | None, traçabilitat_df: pd.DataFrame | None,
) -> pd.DataFrame:
    """Enriqueix el calendari amb el detall ja produït pel candidat.

    No recalcula prediccions. Les claus de període han de ser inequívoces;
    una traça duplicada es reporta com a error en lloc de multiplicar files.
    """
    calendar = calendari_df.copy(deep=True) if isinstance(calendari_df, pd.DataFrame) else pd.DataFrame()
    trace = traçabilitat_df.copy(deep=True) if isinstance(traçabilitat_df, pd.DataFrame) else pd.DataFrame()
    keys = ["servei", "data_origen", "periode_facturacio_inici_previst",
            "periode_facturacio_fi_previst", "mes_registre_economic_probable"]
    if calendar.empty:
        return trace
    if trace.empty or not set(keys).issubset(calendar.columns) or not set(keys).issubset(trace.columns):
        return calendar
    left, right = calendar.copy(), trace.copy()
    for frame in (left, right):
        for field in ("data_origen", "periode_facturacio_inici_previst", "periode_facturacio_fi_previst"):
            frame[field] = pd.to_datetime(frame[field], errors="coerce").dt.strftime("%Y-%m-%d")
        frame["mes_registre_economic_probable"] = frame["mes_registre_economic_probable"].astype("string")
    if right.duplicated(keys).any():
        raise ValueError("La traçabilitat del candidat no és unívoca per període i origen")
    fields = [field for field in right.columns if field not in keys]
    left = left.drop(columns=[field for field in fields if field in left])
    return left.merge(right[keys + fields], on=keys, how="outer", validate="one_to_one")


def _filter_raw_as_of(raw: pd.DataFrame, origin: pd.Timestamp, policy: str) -> tuple[pd.DataFrame, dict[str, int]]:
    """Filtra primer, abans de normalitzar, per evitar exclusions basades en documents futurs."""
    availability_field = "data_disponibilitat" if policy == "acreditada" else "data_emissio"
    counts = {"documents_originals": len(raw), "disponibilitat_absent": 0,
              "disponible_despres_origen": 0, "periode_incomplet_o_futur": 0,
              "emissio_futura": 0, "documents_preseleccionats": 0}
    rows = []
    for _, row in raw.iterrows():
        availability = pd.to_datetime(row.get(availability_field), errors="coerce")
        if pd.isna(availability):
            counts["disponibilitat_absent"] += 1
            continue
        if availability > origin:
            counts["disponible_despres_origen"] += 1
            continue
        start = pd.to_datetime(row.get("data_inici"), errors="coerce")
        end = pd.to_datetime(row.get("data_fi"), errors="coerce")
        if pd.isna(start) or pd.isna(end) or end < start or end > origin:
            counts["periode_incomplet_o_futur"] += 1
            continue
        issue = pd.to_datetime(row.get("data_emissio"), errors="coerce")
        if pd.notna(issue) and issue > origin:
            counts["emissio_futura"] += 1
            continue
        rows.append(row.to_dict())
    selected = pd.DataFrame(rows, columns=raw.columns)
    counts["documents_preseleccionats"] = len(selected)
    return selected, counts


def _selected_baseline_predictions(
    historic: dict, origin: pd.Timestamp, horizon: int, *, include_diagnostics=False,
) -> pd.DataFrame:
    result = predecir_pagaments(
        historic, data_referencia=origin, horitzo_meses=horizon,
        incloure_transicio=False, finestra_ocurrencia_meses=12,
    )
    predictions = result.get("prediccions_mensuals", pd.DataFrame())
    if predictions.empty:
        return pd.DataFrame()
    rows = []
    for service, (occurrence, amount) in _BASELINE.items():
        group = predictions.loc[
            predictions["servei"].eq(service)
            & predictions["model_ocurrencia"].eq(occurrence)
            & predictions["model_import"].eq(amount)
        ]
        for _, row in group.iterrows():
            rows.append({
                "servei": service,
                "data_origen": origin,
                "mes_objectiu": pd.Timestamp(row["mes_objectiu"]).to_period("M").to_timestamp(),
                "horitzo_meses": int((pd.Timestamp(row["mes_objectiu"]).to_period("M") - origin.to_period("M")).n),
                "prediccio_baseline_eur": _finite(row.get("import_calendari_mes_probable_eur")),
                "model_ocurrencia_baseline": occurrence,
                "model_import_baseline": amount,
                **({field: row[field] for field in (
                    "ultim_mes_complet", "probabilitat_ocurrencia_sortida", "fase_bimestral_inferida",
                    "estat_model_ocurrencia", "estat_suficiencia_import",
                    "n_observacions_entrenament_ocurrencia", "n_observacions_entrenament_import",
                )} if include_diagnostics else {}),
            })
    return pd.DataFrame(rows)


def _actual_payment_map(historic):
    monthly = historic["historic_mensual"]
    complete = monthly.loc[monthly["estat_completesa"].eq("complet")]
    return {
        (row.servei, pd.Timestamp(row.mes_clau)): _finite(row.import_sortides_observades_eur)
        for row in complete.itertuples(index=False)
    }


def _metric_rows(details: pd.DataFrame) -> pd.DataFrame:
    columns = ["servei", "politica_disponibilitat", "horitzo_meses", "model",
               "casos_potencials", "casos_disponibles", "cobertura", "casos_aparellats",
               "mae_eur", "rmse_eur", "biaix_eur", "wape_pct",
               "casos_ocurrencia", "exactitud_ocurrencia_pct", "precisio_ocurrencia_pct",
               "recall_ocurrencia_pct", "casos_import_documental_estimats",
               "import_documental_candidat_estimat_eur",
               "mae_aparellada_eur", "rmse_aparellada_eur",
               "biaix_aparellat_eur", "wape_aparellada_pct"]
    rows = []
    if details.empty:
        return pd.DataFrame(columns=columns)
    for (service, policy, horizon), group in details.groupby(
        ["servei", "politica_disponibilitat", "horitzo_meses"], dropna=False
    ):
        potential = int(group["cas_potencial"].sum())
        paired_mask = group["actual_eur"].notna() & group["prediccio_candidat_eur"].notna() & group["prediccio_baseline_eur"].notna()
        for model, column in (("candidat", "prediccio_candidat_eur"), ("baseline", "prediccio_baseline_eur")):
            available = group["actual_eur"].notna() & group[column].notna()
            error = group.loc[available, column] - group.loc[available, "actual_eur"]
            denominator = group.loc[available, "actual_eur"].abs().sum()
            paired_error = group.loc[paired_mask, column] - group.loc[paired_mask, "actual_eur"]
            paired_denominator = group.loc[paired_mask, "actual_eur"].abs().sum()
            occurrence_mask = group["actual_eur"].notna() & group[column].notna()
            actual_occurrence = group.loc[occurrence_mask, "actual_eur"].gt(0)
            predicted_occurrence = group.loc[occurrence_mask, column].gt(0)
            true_positive = int((actual_occurrence & predicted_occurrence).sum())
            false_positive = int((~actual_occurrence & predicted_occurrence).sum())
            false_negative = int((actual_occurrence & ~predicted_occurrence).sum())
            document_amounts = pd.to_numeric(
                group.get("import_factura_estimat_eur", pd.Series(index=group.index, dtype="float64")),
                errors="coerce",
            )
            rows.append({
                "servei": service, "politica_disponibilitat": policy, "horitzo_meses": horizon,
                "model": model, "casos_potencials": potential,
                "casos_disponibles": int(available.sum()),
                "cobertura": float(available.sum() / potential) if potential else pd.NA,
                "casos_aparellats": int(paired_mask.sum()),
                "mae_eur": float(error.abs().mean()) if len(error) else pd.NA,
                "rmse_eur": float((error.pow(2).mean()) ** 0.5) if len(error) else pd.NA,
                "biaix_eur": float(error.mean()) if len(error) else pd.NA,
                "wape_pct": float(100 * error.abs().sum() / denominator) if denominator else pd.NA,
                "casos_ocurrencia": int(occurrence_mask.sum()),
                "exactitud_ocurrencia_pct": float(100 * (actual_occurrence == predicted_occurrence).mean()) if occurrence_mask.any() else pd.NA,
                "precisio_ocurrencia_pct": float(100 * true_positive / (true_positive + false_positive)) if true_positive + false_positive else pd.NA,
                "recall_ocurrencia_pct": float(100 * true_positive / (true_positive + false_negative)) if true_positive + false_negative else pd.NA,
                "casos_import_documental_estimats": int(document_amounts.notna().sum()) if model == "candidat" else 0,
                "import_documental_candidat_estimat_eur": document_amounts.sum(min_count=1) if model == "candidat" else pd.NA,
                "mae_aparellada_eur": float(paired_error.abs().mean()) if len(paired_error) else pd.NA,
                "rmse_aparellada_eur": float((paired_error.pow(2).mean()) ** 0.5) if len(paired_error) else pd.NA,
                "biaix_aparellat_eur": float(paired_error.mean()) if len(paired_error) else pd.NA,
                "wape_aparellada_pct": float(100 * paired_error.abs().sum() / paired_denominator) if paired_denominator else pd.NA,
            })
    return pd.DataFrame(rows, columns=columns)


def _accumulated_rows(details: pd.DataFrame, development_end=None) -> pd.DataFrame:
    """Compara totals 3/6/12 només amb tots els mesos i models disponibles."""
    columns = ["servei", "politica_disponibilitat", "data_origen", "horitzo_acumulat_meses",
               "model", "estat", "casos", "casos_aparellats", "origen_temporalment_elegible", "real_acumulat_eur",
               "prediccio_acumulada_eur", "error_acumulat_eur"]
    rows = []
    if details.empty:
        return pd.DataFrame(columns=columns)
    development_limit = pd.Timestamp(development_end) if development_end is not None else _DEV_FINAL_PER_DEFECTE
    for (service, policy, origin), group in details.groupby(
        ["servei", "politica_disponibilitat", "data_origen"], dropna=False
    ):
        for horizon in (3, 6, 12):
            window = group[group["horitzo_meses"].le(horizon)].sort_values("horitzo_meses")
            expected_leads = list(range(1, horizon + 1))
            valid_actual = (
                len(window) == horizon
                and window["horitzo_meses"].astype(int).tolist() == expected_leads
                and window["cas_potencial"].fillna(False).all()
                and window["actual_eur"].notna().all()
            )
            temporal_eligible = (
                len(window) == horizon
                and window["horitzo_meses"].astype(int).tolist() == expected_leads
                and pd.to_datetime(window["mes_objectiu"], errors="coerce").notna().all()
                and pd.to_datetime(window["mes_objectiu"], errors="coerce").max()
                    <= development_limit
            )
            paired = valid_actual and window[["prediccio_candidat_eur", "prediccio_baseline_eur"]].notna().all().all()
            actual_total = float(window["actual_eur"].sum()) if valid_actual else pd.NA
            for model, column in (("candidat", "prediccio_candidat_eur"), ("baseline", "prediccio_baseline_eur")):
                available = valid_actual and window[column].notna().all()
                prediction = float(window[column].sum()) if available else pd.NA
                rows.append({
                    "servei": service, "politica_disponibilitat": policy, "data_origen": origin,
                    "horitzo_acumulat_meses": horizon, "model": model,
                    "estat": "disponible" if available else "horitzo_incomplet_o_prediccio_absent",
                    "casos": horizon if available else int(window["actual_eur"].notna().sum()),
                    "casos_aparellats": horizon if paired else 0,
                    "origen_temporalment_elegible": bool(temporal_eligible),
                    "real_acumulat_eur": actual_total,
                    "prediccio_acumulada_eur": prediction,
                    "error_acumulat_eur": prediction - actual_total if available else pd.NA,
                })
    return pd.DataFrame(rows, columns=columns)


def _accumulated_summary(rows: pd.DataFrame) -> pd.DataFrame:
    columns = ["servei", "politica_disponibilitat", "horitzo_acumulat_meses", "model",
               "orígens_configurats", "orígens_temporalment_elegibles", "orígens_potencials",
               "orígens_disponibles", "cobertura_pct", "cobertura_temporalment_elegible_pct", "orígens_aparellats",
               "mae_acumulada_eur", "rmse_acumulada_eur", "biaix_acumulat_eur", "wape_acumulat_pct",
               "mae_aparellada_acumulada_eur", "rmse_aparellada_acumulada_eur",
               "biaix_aparellat_acumulat_eur", "wape_aparellat_acumulat_pct"]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    output = []
    keys = ["servei", "politica_disponibilitat", "horitzo_acumulat_meses"]
    for (service, policy, horizon), group in rows.groupby(keys, dropna=False):
        pivot = group.pivot(index="data_origen", columns="model", values="error_acumulat_eur")
        paired = pivot.dropna(subset=["candidat", "baseline"]) if {"candidat", "baseline"}.issubset(pivot.columns) else pd.DataFrame()
        for model in ("candidat", "baseline"):
            model_rows = group[group["model"].eq(model)]
            valid = model_rows[model_rows["estat"].eq("disponible")]
            error = pd.to_numeric(valid["error_acumulat_eur"], errors="coerce").dropna()
            real = pd.to_numeric(valid["real_acumulat_eur"], errors="coerce")
            paired_error = paired[model] if not paired.empty and model in paired else pd.Series(dtype="float64")
            paired_real = (
                valid.set_index("data_origen").reindex(paired.index)["real_acumulat_eur"]
                if len(paired_error) else pd.Series(dtype="float64")
            )
            denominator = real.abs().sum()
            paired_denominator = pd.to_numeric(paired_real, errors="coerce").abs().sum()
            output.append({
                "servei": service, "politica_disponibilitat": policy,
                "horitzo_acumulat_meses": horizon, "model": model,
                "orígens_configurats": int(len(model_rows)),
                "orígens_temporalment_elegibles": int(model_rows.get(
                    "origen_temporalment_elegible", pd.Series(False, index=model_rows.index)
                ).fillna(False).sum()),
                "orígens_potencials": int(len(model_rows)),
                "orígens_disponibles": int(len(valid)),
                "cobertura_pct": 100 * len(valid) / len(model_rows) if len(model_rows) else pd.NA,
                "cobertura_temporalment_elegible_pct": 100 * len(valid) / int(model_rows.get(
                    "origen_temporalment_elegible", pd.Series(False, index=model_rows.index)
                ).fillna(False).sum()) if int(model_rows.get(
                    "origen_temporalment_elegible", pd.Series(False, index=model_rows.index)
                ).fillna(False).sum()) else pd.NA,
                "orígens_aparellats": int(len(paired)),
                "mae_acumulada_eur": float(error.abs().mean()) if len(error) else pd.NA,
                "rmse_acumulada_eur": float((error.pow(2).mean()) ** 0.5) if len(error) else pd.NA,
                "biaix_acumulat_eur": float(error.mean()) if len(error) else pd.NA,
                "wape_acumulat_pct": float(100 * error.abs().sum() / denominator) if denominator else pd.NA,
                "mae_aparellada_acumulada_eur": float(paired_error.abs().mean()) if len(paired_error) else pd.NA,
                "rmse_aparellada_acumulada_eur": float((paired_error.pow(2).mean()) ** 0.5) if len(paired_error) else pd.NA,
                "biaix_aparellat_acumulat_eur": float(paired_error.mean()) if len(paired_error) else pd.NA,
                "wape_aparellat_acumulat_pct": float(100 * paired_error.abs().sum() / paired_denominator)
                    if len(paired_error) and paired_denominator else pd.NA,
            })
    return pd.DataFrame(output, columns=columns)


def preparar_detall_exp12(details: pd.DataFrame | None, limit: int = 100) -> pd.DataFrame:
    """Prioritza els casos que expliquen la cobertura baixa del primer lead.

    És una ordenació de presentació posterior al backtest: no participa en
    aptitud, entrenament, selecció de candidats ni mètriques.
    """
    if not isinstance(details, pd.DataFrame) or details.empty:
        return pd.DataFrame() if not isinstance(details, pd.DataFrame) else details.copy()
    result = details.copy(deep=True)
    lead = pd.to_numeric(result.get("horitzo_meses", pd.Series(pd.NA, index=result.index)), errors="coerce")
    prediction = pd.to_numeric(result.get("prediccio_candidat_eur", pd.Series(pd.NA, index=result.index)), errors="coerce")
    paired = result.get("cas_aparellat", pd.Series(False, index=result.index)).fillna(False).astype(bool)
    unavailable_first = lead.eq(1) & prediction.isna()
    result["_prioritat_informe"] = 0
    result.loc[paired, "_prioritat_informe"] = 1
    result.loc[unavailable_first, "_prioritat_informe"] = 2
    result["_origen_ordre"] = pd.to_datetime(result.get("data_origen", pd.Series(pd.NaT, index=result.index)), errors="coerce")
    result["_lead_ordre"] = lead
    result = result.sort_values(
        ["_prioritat_informe", "_origen_ordre", "_lead_ordre"],
        ascending=[False, False, True], kind="stable", na_position="last",
    ).drop(columns=["_prioritat_informe", "_origen_ordre", "_lead_ordre"])
    return result.head(limit).reset_index(drop=True) if limit else result.reset_index(drop=True)


def resumir_disponibilitat_lead(details: pd.DataFrame | None,
                                 calendar_audit: pd.DataFrame | None = None) -> pd.DataFrame:
    """Resumeix la disponibilitat per servei, lead, cadència i motiu.

    Els outcomes només descriuen retrospectivament cobertura/error; no
    determinen l'aptitud d'una predicció.
    """
    columns = ["servei", "horitzo_meses", "cadencia_mesos_mediana", "primer_inici_periodicitat_previst",
               "estat_prediccio_candidat",
               "motiu_no_disponibilitat_candidat", "casos", "casos_potencials", "disponibles",
               "cobertura_potencial_pct", "prediccions_positives",
               "zeros_estructurals", "no_disponibles", "aparellats", "mae_eur",
               "interpretacio_mae"]
    if not isinstance(details, pd.DataFrame) or details.empty:
        return pd.DataFrame(columns=columns)
    data = details.copy(deep=True)
    keys = ["servei", "data_origen"]
    calendar_fields = keys + [field for field in ("cadencia_mesos_mediana", "primer_inici_periodicitat_previst")
                              if isinstance(calendar_audit, pd.DataFrame) and field in calendar_audit]
    if isinstance(calendar_audit, pd.DataFrame) and not calendar_audit.empty and "cadencia_mesos_mediana" in calendar_fields:
        cadence = calendar_audit[calendar_fields].drop_duplicates(keys, keep="first")
        data = data.merge(cadence, on=keys, how="left", validate="many_to_one")
    else:
        data["cadencia_mesos_mediana"] = pd.NA
        data["primer_inici_periodicitat_previst"] = pd.NaT
    if "primer_inici_periodicitat_previst" not in data:
        data["primer_inici_periodicitat_previst"] = pd.NaT
    for field in ("horitzo_meses", "prediccio_candidat_eur", "actual_eur", "error_candidat_eur"):
        if field not in data:
            data[field] = pd.NA
    if "estat_prediccio_candidat" not in data:
        data["estat_prediccio_candidat"] = "no_informat"
    if "motiu_no_disponibilitat_candidat" not in data:
        data["motiu_no_disponibilitat_candidat"] = ""
    if "cas_aparellat" not in data:
        data["cas_aparellat"] = False
    if "cas_potencial" not in data:
        data["cas_potencial"] = False
    data["_prediction"] = pd.to_numeric(data["prediccio_candidat_eur"], errors="coerce")
    data["_actual"] = pd.to_numeric(data["actual_eur"], errors="coerce")
    data["_error"] = pd.to_numeric(data["error_candidat_eur"], errors="coerce")
    group_fields = ["servei", "horitzo_meses", "cadencia_mesos_mediana", "primer_inici_periodicitat_previst",
                    "estat_prediccio_candidat", "motiu_no_disponibilitat_candidat"]
    rows = []
    for key, group in data.groupby(group_fields, dropna=False, sort=True):
        service, lead, cadence_value, phase_start, state, reason = key
        prediction = group["_prediction"]
        actual = group["_actual"]
        errors = group.loc[group.get("cas_aparellat", False).fillna(False).astype(bool), "_error"].dropna()
        structural_zero = prediction.eq(0) & group["estat_prediccio_candidat"].astype("string").eq("no_pagament_previst_per_calendari")
        mae = float(errors.abs().mean()) if len(errors) else pd.NA
        only_zeros = bool(len(errors)) and bool((prediction.loc[errors.index].eq(0) & actual.loc[errors.index].eq(0)).all())
        rows.append({"servei": service, "horitzo_meses": lead,
                     "cadencia_mesos_mediana": cadence_value,
                     "primer_inici_periodicitat_previst": phase_start,
                     "estat_prediccio_candidat": state,
                     "motiu_no_disponibilitat_candidat": reason,
                     "casos": len(group),
                     "casos_potencials": int(group["cas_potencial"].fillna(False).astype(bool).sum()),
                     "disponibles": int(prediction.notna().sum()),
                     "cobertura_potencial_pct": (
                         100 * int(prediction.notna().sum()) / int(group["cas_potencial"].fillna(False).astype(bool).sum())
                         if int(group["cas_potencial"].fillna(False).astype(bool).sum()) else pd.NA
                     ),
                     "prediccions_positives": int(prediction.gt(0).sum()),
                     "zeros_estructurals": int(structural_zero.sum()),
                     "no_disponibles": int(prediction.isna().sum()),
                     "aparellats": int(group.get("cas_aparellat", False).fillna(False).astype(bool).sum()),
                     "mae_eur": mae,
                     "interpretacio_mae": "només mesos sense pagament" if only_zeros else "casos aparellats" if len(errors) else "sense mostra aparellada"})
    return pd.DataFrame(rows, columns=columns)


def executar_backtesting_rolling_origin_explicatiu(
    factures_raw_df: pd.DataFrame, moviments_df: pd.DataFrame, *,
    dates_origen: Iterable[object], data_avaluacio,
    predictor_candidat: Callable[..., dict] | None,
    politica_disponibilitat: str = "acreditada",
    retard_mesos_complets: int = 1,
    horitzo_maxim: int = 12,
    camps_requerits: tuple[str, ...] = ("servei", "data_inici", "data_fi", "consum", "import_total"),
    camps_numerics: tuple[str, ...] = ("consum", "import_total"),
    incloure_transicio: bool = False,
    incloure_candidat_ordinari: bool = False,
    fi_mostra_desenvolupament="2026-02-01",
    initial_partial_rows: dict[str, list[dict]] | None = None,
    completed_origin_keys: Iterable[str] = (),
    progress_callback: Callable[[dict], None] | None = None,
    stop_requested: Callable[[], bool] | None = None,
    incloure_context_economic: bool = False,
    incloure_auditoria_correccions: bool = False,
) -> dict[str, pd.DataFrame]:
    """Avalua un callback candidat contra el baseline sobre origins/mesos iguals.

    La funció selecciona raw invoices abans de normalitzar per origen, construeix
    una mostra reduïda i temporalment validada, i no exposa moviments ni files
    objectiu al predictor candidat. Retorna detalls, mètriques i auditoria.

    ``predictor_candidat`` rep ``(mostra, moviments_entrenament, servei,
    data_origen, mes_objectiu, horitzo_meses, politica_disponibilitat)`` i retorna els camps prediccions:
    ``consum_previst``, ``import_factura_estimat_eur``,
    ``import_pagament_previst_eur`` i ``mes_pagament_previst``. El callback ha
    de ser pur i no ha d'accedir a fora de ``mostra``.

    Si es demana, el callback de progrés també rep el context econòmic de
    l'origen completat amb els diagnòstics del baseline i moviments as-of.
    """
    if politica_disponibilitat not in {"acreditada", "emissio_aproximada"}:
        raise ValueError("política temporal desconeguda")
    if not isinstance(retard_mesos_complets, int) or isinstance(retard_mesos_complets, bool) or retard_mesos_complets < 0:
        raise ValueError("retard_mesos_complets ha de ser enter no negatiu")
    if not isinstance(incloure_transicio, bool):
        raise ValueError("incloure_transicio ha de ser booleà")
    if isinstance(horitzo_maxim, bool) or not isinstance(horitzo_maxim, int) or horitzo_maxim < 1:
        raise ValueError("horitzo_maxim ha de ser enter positiu")
    evaluation = pd.Timestamp(data_avaluacio)
    development_end = pd.Timestamp(fi_mostra_desenvolupament).to_period("M").to_timestamp()
    if development_end > _DEV_FINAL_PER_DEFECTE:
        raise ValueError("la mostra de desenvolupament no es pot estendre més enllà de febrer de 2026")
    origins = tuple(pd.Timestamp(value) for value in dates_origen)
    if not origins or len(set(origins)) != len(origins):
        raise ValueError("calen orígens explícits, no buits i únics")
    if any(origin > evaluation for origin in origins):
        raise ValueError("un origen no pot ser posterior a la data d'avaluació")
    if not isinstance(factures_raw_df, pd.DataFrame) or not isinstance(moviments_df, pd.DataFrame):
        raise TypeError("calen DataFrames locals de factures i moviments")

    # Talla les fonts abans de construir l'històric perquè cap resultat ni
    # diagnòstic agregat pugui consumir mesos posteriors al desenvolupament.
    prepared_movements = preparar_moviments_economics(moviments_df)
    movement_date_field = "data_registre_economic"
    development_limit = development_end + pd.offsets.MonthEnd(0)
    if not prepared_movements.empty and movement_date_field in prepared_movements:
        source_mask = (
            pd.to_datetime(prepared_movements[movement_date_field], errors="coerce").notna()
            & pd.to_datetime(prepared_movements[movement_date_field], errors="coerce").le(development_limit)
        )
        movements_for_development = moviments_df.loc[source_mask].copy(deep=True)
    else:
        movements_for_development = moviments_df.iloc[0:0].copy(deep=True)

    corrected_development_movements, _ = aplicar_correccions_manuals_moviments(
        movements_for_development
    )
    prepared_origin_movements = preparar_moviments_economics(corrected_development_movements)
    historic = construir_historic_pagaments(
        movements_for_development, data_referencia=evaluation,
        retard_mesos_complets=retard_mesos_complets,
    )
    candidate_historic = construir_historic_pagaments(
        movements_for_development, data_referencia=evaluation,
        retard_mesos_complets=retard_mesos_complets, aplicar_correccions=False,
    ) if incloure_context_economic or incloure_auditoria_correccions else None
    actual_map = _actual_payment_map(historic)
    if incloure_auditoria_correccions:
        original_actual = _actual_payment_map(candidate_historic)
        corrected_individual = historic["moviments_individuals"]
        corrected_rows = corrected_individual.loc[corrected_individual["id_correccio_manual"].notna()]
        original_rows = candidate_historic["moviments_individuals"].loc[corrected_rows.index]
    initial_partial_rows = initial_partial_rows or {}
    detail_rows = list(initial_partial_rows.get("detall", []))
    audit_rows = list(initial_partial_rows.get("auditoria_entrenament", []))
    calendar_audit_rows = list(initial_partial_rows.get("auditoria_calendari", []))
    calendar_rows = list(initial_partial_rows.get("calendari_projectat", []))
    candidate_trace_rows = list(initial_partial_rows.get("traçabilitat_candidat", []))
    ordinary_trace_rows = list(initial_partial_rows.get("traçabilitat_cost_ordinari", []))
    calendar_audit_keys, calendar_row_keys, candidate_trace_keys = set(), set(), set()
    completed = {str(value) for value in completed_origin_keys}
    origin_durations: list[float] = []
    started_at = time.perf_counter()
    movement_training_source = historic.get("historic_mensual", pd.DataFrame()).copy(deep=True)
    if not movement_training_source.empty:
        movement_training_source["_month"] = pd.to_datetime(
            movement_training_source.get("mes_clau"), errors="coerce"
        ).dt.to_period("M").dt.to_timestamp()
    for origin_index, origin in enumerate(sorted(origins), start=1):
        origin_key = origin.isoformat()
        if origin_key in completed:
            continue
        if stop_requested is not None and stop_requested():
            break
        if progress_callback is not None:
            progress_callback({
                "event": "origin_started", "origin": origin_key,
                "origin_index": origin_index, "origin_count": len(origins),
            })
        origin_started_at = time.perf_counter()
        row_offsets = {
            "detall": len(detail_rows),
            "auditoria_entrenament": len(audit_rows),
            "auditoria_calendari": len(calendar_audit_rows),
            "calendari_projectat": len(calendar_rows),
            "traçabilitat_candidat": len(candidate_trace_rows),
            "traçabilitat_cost_ordinari": len(ordinary_trace_rows),
        }
        origin_month = origin.to_period("M").to_timestamp()
        last_complete_movement_month = origin_month - pd.DateOffset(months=retard_mesos_complets + 1)
        movement_periods = {"prioritari_des_de_2023_07"}
        if incloure_transicio:
            movement_periods.add("transicio_2022_2023_06")
        movement_training_all = movement_training_source
        if not movement_training_all.empty:
            movement_training_all = movement_training_all.loc[
                movement_training_all.get("estat_completesa", pd.Series(index=movement_training_all.index, dtype="object")).eq("complet")
                & movement_training_all["_month"].le(last_complete_movement_month)
                & movement_training_all.get("periode_historic", pd.Series(index=movement_training_all.index, dtype="object")).isin(movement_periods)
                & movement_training_all.get("servei", pd.Series(index=movement_training_all.index, dtype="object")).isin(("Aigua", "Electricitat", "Gas", "WiFi"))
            ].drop(columns="_month").copy()
        else:
            movement_training_all = pd.DataFrame()
        raw_asof, raw_audit = _filter_raw_as_of(factures_raw_df, origin, politica_disponibilitat)
        # La detecció de duplicats i classificacions es calcula només sobre els documents visibles a l'origen.
        normalized = normalitzar_factures(raw_asof) if not raw_asof.empty else raw_asof.copy()
        # L'evidència de calendari també es recalcula per origen. Les tres
        # correccions manuals ja acceptades es reapliquen sobre una còpia i
        # queden assenyalades com a coneixement retrospectiu (no snapshot real).
        last_complete_date = last_complete_movement_month + pd.offsets.MonthEnd(0)
        origin_data = pd.to_datetime(prepared_origin_movements.get(
            "data_registre_economic", pd.Series(pd.NaT, index=prepared_origin_movements.index)
        ), errors="coerce")
        origin_movement_mask = origin_data.notna() & origin_data.le(last_complete_date)
        if not normalized.empty:
            service_column = prepared_origin_movements.attrs.get("columnes_diagnostiques", {}).get("servei")
            hint_column = prepared_origin_movements.attrs.get("columnes_diagnostiques", {}).get("serveis")
            if service_column in prepared_origin_movements:
                relevant_mask = prepared_origin_movements[service_column].eq("Aigua")
                if hint_column in prepared_origin_movements:
                    relevant_mask |= prepared_origin_movements[hint_column].astype("string").str.contains("Aigua", case=False, na=False)
                origin_movement_mask &= relevant_mask
            origin_movements = corrected_development_movements.loc[origin_movement_mask].copy()
            normalized_service = normalized.get("servei_normalitzat", normalized.get("servei", pd.Series(index=normalized.index, dtype="object"))).astype("string").str.casefold()
            water_positions = normalized.index[normalized_service.isin({"aigua", "agua"})].tolist()
            event_rows = construir_esdeveniments_factura_df(normalized.iloc[water_positions].copy()) if water_positions else pd.DataFrame()
            candidates = generar_candidats_conciliacio(event_rows, origin_movements)
            _, selected_pairs = seleccionar_correspondencies_plausibles(candidates.get("candidats_individuals"))
            calendar_pairs_by_service = (
                selected_pairs.groupby("servei", dropna=False).size().to_dict()
                if not selected_pairs.empty and "servei" in selected_pairs else {}
            )
            coverage_frame = candidates.get("cobertura_servei", pd.DataFrame())
            coverage_by_service = (
                coverage_frame.set_index("servei").to_dict(orient="index")
                if not coverage_frame.empty and "servei" in coverage_frame else {}
            )
            coverage_frame = candidates.get("cobertura_servei", pd.DataFrame())
            coverage_by_service = (
                coverage_frame.set_index("servei").to_dict(orient="index")
                if not coverage_frame.empty and "servei" in coverage_frame else {}
            )
            observed_by_event = {}
            for _, pair in selected_pairs.iterrows():
                reference = pair.get("referencia_esdeveniment")
                try:
                    reference = int(reference)
                except (TypeError, ValueError, OverflowError):
                    continue
                if 1 <= reference <= len(water_positions):
                    observed_by_event[water_positions[reference - 1]] = {
                        "data": pd.to_datetime(pair.get("data_registre_economic"), errors="coerce"),
                        "import": _finite(pair.get("import_amb_signe_economic")),
                    }
            normalized = normalized.reset_index(drop=True)
            normalized["data_registre_economic_observada"] = [
                observed_by_event.get(position, {}).get("data", pd.NaT) for position in range(len(normalized))
            ]
            normalized["import_registre_economic_observat"] = [
                observed_by_event.get(position, {}).get("import") for position in range(len(normalized))
            ]
            normalized["evidencia_calendari_retrospectiva"] = True
        else:
            origin_movements = corrected_development_movements.loc[origin_movement_mask].copy()
            calendar_pairs_by_service = {}
            coverage_by_service = {}
            coverage_by_service = {}
        base = construir_base_explicativa(normalized)
        sample_result = construir_mostra_entrenament_explicativa(
            base, data_origen=origin, politica_disponibilitat=politica_disponibilitat,
            camps_requerits=camps_requerits, camps_numerics=camps_numerics,
        )
        training = sample_result["mostra"]
        # Mostra documental independent de l'aptitud física: serveix només
        # per inferir períodes i cadència, no per entrenar el model de consum.
        calendar_sample_result = construir_mostra_entrenament_explicativa(
            base, data_origen=origin, politica_disponibilitat=politica_disponibilitat,
            camps_requerits=("servei", "data_inici", "data_fi"), camps_numerics=(),
        )
        # El baseline també es talla al límit de desenvolupament. No es calcula
        # cap previsió ni mètrica sobre els objectius reservats o posteriors.
        months_to_development_end = int(
            (development_end.to_period("M") - origin.to_period("M")).n
        )
        baseline_horizon = min(horitzo_maxim, months_to_development_end)
        baseline = (
            _selected_baseline_predictions(
                historic, origin, baseline_horizon, include_diagnostics=incloure_context_economic,
            )
            if baseline_horizon > 0 else pd.DataFrame()
        )
        baseline_by_key = {
            (row["servei"], row["mes_objectiu"], row["horitzo_meses"]): row
            for _, row in baseline.iterrows()
        }
        cutoff = origin.to_period("M").to_timestamp()
        target_months = pd.date_range(cutoff + pd.DateOffset(months=1), periods=horitzo_maxim, freq="MS")
        for service in ("Aigua", "Electricitat", "Gas", "WiFi"):
            service_training = training.loc[training.get("servei_normalitzat", pd.Series(index=training.index, dtype="object")).astype(str).str.casefold().eq(service.casefold())].copy()
            calendar_training = calendar_sample_result["mostra"].loc[
                calendar_sample_result["mostra"].get("servei_normalitzat", pd.Series(index=calendar_sample_result["mostra"].index, dtype="object")).astype(str).str.casefold().eq(service.casefold())
            ].copy()
            movement_training = movement_training_all.loc[
                movement_training_all.get("servei", pd.Series(index=movement_training_all.index, dtype="object")).eq(service)
            ].copy()
            service_detail = sample_result["detall"]
            service_mask = service_detail.get(
                "servei_normalitzat", pd.Series(index=service_detail.index, dtype="object")
            ).astype(str).str.casefold().eq(service.casefold())
            reasons = service_detail.loc[service_mask, "motiu_no_apte_entrenament"].dropna()
            audit_rows.append({
                "servei": service, "data_origen": origin,
                "politica_disponibilitat": politica_disponibilitat,
                "documents_originals": raw_audit["documents_originals"],
                "documents_preseleccionats": raw_audit["documents_preseleccionats"],
                "documents_aptes_entrenament": len(service_training),
                "mesos_moviment_entrenament": len(movement_training),
                "correspondencies_calendari_seleccionades": int(calendar_pairs_by_service.get(service, 0)),
                "documents_amb_candidat_calendari": int(coverage_by_service.get(service, {}).get("documents_amb_candidat", 0)),
                "documents_sense_candidat_calendari": int(coverage_by_service.get(service, {}).get("documents_sense_candidat", 0)),
                "moviments_amb_candidat_calendari": int(coverage_by_service.get(service, {}).get("moviments_amb_candidat", 0)),
                "moviments_sense_candidat_calendari": int(coverage_by_service.get(service, {}).get("moviments_sense_candidat", 0)),
                "parelles_candidates_calendari": int(coverage_by_service.get(service, {}).get("parelles_candidates", 0)),
                "parelles_univoces_calendari": int(coverage_by_service.get(service, {}).get("parelles_univoces_dos_costats", 0)),
                "documents_amb_candidat_calendari": int(coverage_by_service.get(service, {}).get("documents_amb_candidat", 0)),
                "documents_sense_candidat_calendari": int(coverage_by_service.get(service, {}).get("documents_sense_candidat", 0)),
                "moviments_amb_candidat_calendari": int(coverage_by_service.get(service, {}).get("moviments_amb_candidat", 0)),
                "moviments_sense_candidat_calendari": int(coverage_by_service.get(service, {}).get("moviments_sense_candidat", 0)),
                "parelles_candidates_calendari": int(coverage_by_service.get(service, {}).get("parelles_candidates", 0)),
                "parelles_univoces_calendari": int(coverage_by_service.get(service, {}).get("parelles_univoces_dos_costats", 0)),
                "correccions_manuals_conegudes_retrospectivament": True,
                "motius_no_apte": "; ".join(sorted(set(reasons))),
                **raw_audit,
            })
            for target_offset, target in enumerate(target_months, 1):
                in_dev = target <= development_end
                reserved = _RESERVA_INICI <= target <= _RESERVA_FI
                actual = actual_map.get((service, target)) if in_dev and not reserved else None
                baseline_row = baseline_by_key.get((service, target, target_offset))
                baseline_value = baseline_row.get("prediccio_baseline_eur") if baseline_row is not None else None
                candidate = None
                if (in_dev and not reserved and predictor_candidat is not None
                        and (not service_training.empty or not movement_training.empty)):
                    # Deep copy per trucada; el candidat només rep camps declarats i files elegibles.
                    candidate_kwargs = dict(
                        moviments_entrenament=movement_training.copy(deep=True),
                        data_origen=origin, mes_objectiu=target,
                        horitzo_meses=target_offset,
                        politica_disponibilitat=politica_disponibilitat,
                    )
                    try:
                        parameters = inspect.signature(predictor_candidat).parameters.values()
                        supports_calendar = any(p.name == "calendar_training_df" or p.kind == inspect.Parameter.VAR_KEYWORD for p in parameters)
                        supports_fallback = any(p.name == "fallback_baseline_eur" or p.kind == inspect.Parameter.VAR_KEYWORD for p in parameters)
                    except (TypeError, ValueError):
                        supports_calendar = supports_fallback = False
                    if supports_calendar:
                        calendar_for_candidate = calendar_training.copy(deep=True)
                        if service in {"Electricitat", "Gas"}:
                            from integracio_models_explicatius import enriquir_calendari_amb_imports_univocs
                            calendar_for_candidate = enriquir_calendari_amb_imports_univocs(
                                calendar_for_candidate, normalized,
                            )
                        candidate_kwargs["calendar_training_df"] = calendar_for_candidate
                    if supports_fallback:
                        candidate_kwargs["fallback_baseline_eur"] = _finite(baseline_value)
                    candidate = predictor_candidat(
                        service_training.copy(deep=True), servei=service,
                        **candidate_kwargs,
                    )
                if isinstance(candidate, dict):
                    calendar_diagnostic = candidate.get("diagnostic_calendari")
                    if isinstance(calendar_diagnostic, pd.DataFrame):
                        for _, calendar_diag in calendar_diagnostic.iterrows():
                            key = (service, origin, str(calendar_diag.get("servei", service)))
                            if key not in calendar_audit_keys:
                                calendar_audit_keys.add(key)
                                calendar_audit_rows.append({**calendar_diag.to_dict(), "servei": service, "data_origen": origin})
                    projected_calendar = candidate.get("calendari_previst")
                    if isinstance(projected_calendar, pd.DataFrame):
                        for _, calendar_row in projected_calendar.iterrows():
                            key = (service, origin, calendar_row.get("periode_facturacio_inici_previst"),
                                   calendar_row.get("periode_facturacio_fi_previst"), calendar_row.get("estat_calendari"))
                            if key not in calendar_row_keys:
                                calendar_row_keys.add(key)
                                calendar_rows.append({**calendar_row.to_dict(), "servei": service, "data_origen": origin})
                    candidate_trace = candidate.get("traçabilitat_periodes")
                    if isinstance(candidate_trace, pd.DataFrame):
                        for _, trace_row in candidate_trace.iterrows():
                            payload = {**trace_row.to_dict(), "servei": service, "data_origen": origin,
                                       "horitzo_meses": target_offset}
                            key = (service, origin, payload.get("periode_facturacio_inici_previst"),
                                   payload.get("periode_facturacio_fi_previst"),
                                   payload.get("mes_registre_economic_probable"))
                            if key not in candidate_trace_keys:
                                candidate_trace_keys.add(key)
                                candidate_trace_rows.append(payload)
                ordinary_trace = candidate.get("traçabilitat_cost_ordinari") if isinstance(candidate, dict) else None
                if isinstance(ordinary_trace, pd.DataFrame) and not ordinary_trace.empty:
                    ordinary_trace_rows.extend(
                        {**row, "servei": service, "data_origen": origin, "mes_objectiu": target,
                         "horitzo_meses": target_offset}
                        for row in ordinary_trace.to_dict("records")
                    )
                elif incloure_candidat_ordinari and in_dev and not reserved and service in {"Electricitat", "Gas"}:
                    ordinary_trace_rows.append({
                        "servei": service, "data_origen": origin, "mes_objectiu": target,
                        "horitzo_meses": target_offset, "periode_projectat": False,
                        "politica_disponibilitat_cost_ordinari": politica_disponibilitat,
                        "retard_mesos_complets": retard_mesos_complets,
                        "regim_cost_ordinari": candidate.get("regim_tarifari") if isinstance(candidate, dict) else None,
                        "estat_cost_ordinari": "no_disponible", "import_ordinari_estimat_eur": None,
                        "motiu_cost_ordinari": (
                            "mostra_entrenament_buida" if candidate is None else "traça_ordinaria_no_proporcionada"
                        ),
                        "pagament_confirmat": False,
                    })
                if reserved:
                    availability_state = "mostra_reservada_no_utilitzada"
                elif not in_dev:
                    availability_state = "fora_mostra_desenvolupament"
                elif predictor_candidat is None:
                    availability_state = "predictor_candidat_absent"
                elif service_training.empty and movement_training.empty:
                    availability_state = "mostra_entrenament_buida"
                else:
                    availability_state = "avaluable_sintetic_o_candidat"
                candidate_month = pd.to_datetime(
                    (candidate or {}).get("mes_pagament_previst"), errors="coerce"
                ) if isinstance(candidate, dict) else pd.NaT
                candidate_value = _finite(candidate.get("import_pagament_previst_eur")) if isinstance(candidate, dict) else None
                candidate_complete = bool(candidate.get("complet", True)) if isinstance(candidate, dict) else False
                # Sense mes no hi ha base per comparar una previsió de pagament
                # mensual amb l'objectiu; no assignem l'import a un mes per defecte.
                if (not candidate_complete or pd.isna(candidate_month)
                        or candidate_month.to_period("M").to_timestamp() != target):
                    candidate_value = None
                detail_rows.append({
                    "servei": service, "data_origen": origin,
                    "mes_objectiu": target, "horitzo_meses": target_offset,
                    "politica_disponibilitat": politica_disponibilitat,
                    "n_documents_entrenament": len(service_training),
                    "n_mesos_moviment_entrenament": len(movement_training),
                    "consum_previst": (candidate or {}).get("consum_previst") if isinstance(candidate, dict) else None,
                    "import_factura_estimat_eur": _finite((candidate or {}).get("import_factura_estimat_eur")) if isinstance(candidate, dict) else None,
                    "estat_prediccio_candidat": (candidate or {}).get("estat_prediccio") if isinstance(candidate, dict) else None,
                    "motiu_no_disponibilitat_candidat": (candidate or {}).get("motiu_no_disponibilitat") if isinstance(candidate, dict) else None,
                    "regim_tarifari_candidat": (candidate or {}).get("regim_tarifari") if isinstance(candidate, dict) else None,
                    "data_maxima_predictor_candidat": (candidate or {}).get("max_data_predictor") if isinstance(candidate, dict) else None,
                    "data_maxima_factura_asof_candidat": (candidate or {}).get("data_maxima_factura_asof") if isinstance(candidate, dict) else None,
                    "data_maxima_component_asof_candidat": (candidate or {}).get("data_maxima_component_asof") if isinstance(candidate, dict) else None,
                    "data_maxima_moviment_complet_candidat": (candidate or {}).get("data_maxima_moviment_complet") if isinstance(candidate, dict) else None,
                    "data_maxima_consum_asof_candidat": (candidate or {}).get("data_maxima_consum_asof") if isinstance(candidate, dict) else None,
                    "font_calendari_candidat": (candidate or {}).get("font_calendari") if isinstance(candidate, dict) else None,
                    "font_consum_candidat": (candidate or {}).get("font_consum") if isinstance(candidate, dict) else None,
                    "font_components_candidat": (candidate or {}).get("font_components") if isinstance(candidate, dict) else None,
                    "font_moviments_candidat": (candidate or {}).get("font_moviments") if isinstance(candidate, dict) else None,
                    "causa_absencia_candidat": (candidate or {}).get("causa_absencia") if isinstance(candidate, dict) else None,
                    "informacio_futura_exclosa": (candidate or {}).get("informacio_futura_exclosa") if isinstance(candidate, dict) else None,
                    "candidat_complet": candidate_complete,
                    "factures_previstes_candidat": (candidate or {}).get("factures_previstes") if isinstance(candidate, dict) else None,
                    "evidencia_calendari_retrospectiva": True,
                    "mes_pagament_previst": candidate_month,
                    "prediccio_candidat_eur": candidate_value,
                    "prediccio_baseline_eur": _finite(baseline_value),
                    "actual_eur": actual,
                    "cas_potencial": bool(in_dev and not reserved and actual is not None),
                    "estat_candidat": availability_state,
                    "model_ocurrencia_baseline": baseline_row.get("model_ocurrencia_baseline") if baseline_row is not None else None,
                    "model_import_baseline": baseline_row.get("model_import_baseline") if baseline_row is not None else None,
                    "politica_completesa_moviments": retard_mesos_complets,
                    "mostra_reservada_exclosa": reserved,
                })
        duration = time.perf_counter() - origin_started_at
        completed.add(origin_key)
        if progress_callback is not None:
            delta_rows = {
                name: rows[row_offsets[name]:]
                for name, rows in (
                    ("detall", detail_rows),
                    ("auditoria_entrenament", audit_rows),
                    ("auditoria_calendari", calendar_audit_rows),
                    ("calendari_projectat", calendar_rows),
                    ("traçabilitat_candidat", candidate_trace_rows),
                )
            }
            if incloure_candidat_ordinari or ordinary_trace_rows:
                delta_rows["traçabilitat_cost_ordinari"] = ordinary_trace_rows[row_offsets["traçabilitat_cost_ordinari"]:]
            event = {
                "event": "origin_completed", "origin": origin_key,
                "origin_index": origin_index, "origin_count": len(origins),
                "tables": delta_rows,
            }
            if incloure_context_economic:
                monthly = candidate_historic["historic_mensual"]
                visible_months = monthly.loc[
                    monthly["mes_clau"].le(last_complete_movement_month.strftime("%Y-%m"))
                    & monthly["estat_completesa"].eq("complet")
                    & monthly["periode_historic"].isin(movement_periods)
                ]
                individual = candidate_historic["moviments_individuals"]
                visible_movements = individual.loc[
                    individual["servei"].eq("Electricitat")
                    & individual["mes_clau_efectiu"].isin(visible_months["mes_clau"])
                ]
                occurrence = _selected_baseline_predictions(
                    {"historic_mensual": visible_months, "retard_mesos_complets": retard_mesos_complets},
                    origin, 1, include_diagnostics=True,
                ) if baseline_horizon > 0 else pd.DataFrame()
                event["context_economic"] = (baseline, occurrence, visible_months, visible_movements)
                duration = time.perf_counter() - origin_started_at
            if incloure_auditoria_correccions:
                original_baseline = _selected_baseline_predictions(
                    candidate_historic, origin, baseline_horizon,
                ) if baseline_horizon > 0 else pd.DataFrame()
                event["auditoria_correccions"] = (original_baseline, original_actual, original_rows, corrected_rows)
                duration = time.perf_counter() - origin_started_at
            progress_callback({
                **event, "duration_seconds": duration, "elapsed_seconds": time.perf_counter() - started_at,
            })
        origin_durations.append(duration)
    details = pd.DataFrame(detail_rows)
    paired_mask = details[["actual_eur", "prediccio_candidat_eur", "prediccio_baseline_eur"]].notna().all(axis=1) if not details.empty else pd.Series(dtype=bool)
    if not details.empty:
        details["error_candidat_eur"] = details["prediccio_candidat_eur"] - details["actual_eur"]
        details["error_baseline_eur"] = details["prediccio_baseline_eur"] - details["actual_eur"]
        details["cas_aparellat"] = paired_mask
    paired = details.loc[paired_mask].copy() if not details.empty else details.copy()
    accumulated = _accumulated_rows(details, development_end=development_end)
    all_origins_completed = all(origin.isoformat() in completed for origin in origins)
    stop_reason = None
    if not all_origins_completed and stop_requested is not None and stop_requested():
        control_owner = getattr(stop_requested, "__self__", None)
        stop_reason = getattr(control_owner, "stop_reason", None)
        if stop_reason is None:
            stop_reason = "interrupted_or_stopped"
    return {
        "execution_status": "complete" if all_origins_completed else "partial",
        "execution_stop_reason": stop_reason,
        "origenes_completados": sorted(completed),
        "origenes_totals": len(origins),
        "origenes_completats_aquesta_crida": len(origin_durations),
        "temps_per_origen_segons": origin_durations,
        "detall": details,
        "aparellades": paired,
        "metriques": _metric_rows(details),
        "acumulades": accumulated,
        "resum_acumulades": _accumulated_summary(accumulated),
        "auditoria_entrenament": pd.DataFrame(audit_rows),
        "auditoria_calendari": pd.DataFrame(calendar_audit_rows),
        "calendari_projectat": pd.DataFrame(calendar_rows),
        "traçabilitat_candidat": pd.DataFrame(candidate_trace_rows),
        **({"traçabilitat_cost_ordinari": pd.DataFrame(ordinary_trace_rows)}
           if incloure_candidat_ordinari or ordinary_trace_rows else {}),
    }
