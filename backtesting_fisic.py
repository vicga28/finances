"""Avaluació de consum mensual i per interval amb les fonts físiques consolidades."""

import numpy as np
import pandas as pd

from backtesting_explicatiu import _filter_raw_as_of
from calendari_explicatiu import agregar_consum_previst_per_periode, construir_calendari_futur_factures
from models_explicatius import construir_base_explicativa, construir_mostra_entrenament_explicativa
from normalitzacio import construir_historic_consum_df, normalitzar_factures
from prediccio_consum import construir_base_prediccio_consum, preveure_consum_mensual


TALL = pd.Timestamp("2026-02-28")
SERIES = (("Electricitat", "kwh"), ("Gas", "kwh"), ("Gas", "m3"))
REGIMS = {
    "plantilla-endesa-tempo-happy": "Tempo Happy", "tempo happy": "Tempo Happy",
    "plantilla-energia-xxi-pvpc": "PVPC", "pvpc": "PVPC",
}
MODELS = {
    "nivell_recent": "prediccio_recent",
    "estacional_mateix_mes": "prediccio_estacional",
    "estacional_si_disponible": "prediccio_estacional_si_disponible",
}
DIA = pd.Timedelta(days=1)


def _column(frame, field):
    return frame.get(field, pd.Series(index=frame.index, dtype="object"))


def _date(frame, field):
    return pd.to_datetime(_column(frame, field), errors="coerce")


def _regims_documents(frame, components, origin, policy):
    """Etiqueta per evidència explícita de factura o plantilla MAS-09 enllaçada per hash."""
    dates = _date(components, "data_emissio")
    field = "data_disponibilitat" if policy == "acreditada" else "data_emissio"
    eligible = components.loc[
        dates.le(origin) & _date(components, field).le(origin)
        & _column(components, "servei").astype("string").eq("Electricitat").fillna(False)
    ]
    evidence = pd.DataFrame({
        "hash": _column(eligible, "hash_pdf").astype("string").str.strip().str.lower(),
        "regim": _column(eligible, "plantilla_id").astype("string").str.lower().map(REGIMS),
    }).dropna()
    by_hash = evidence.groupby("hash")["regim"].agg(frozenset).to_dict()
    hashes = _column(frame, "hash_pdf").astype("string").str.strip().str.lower()
    labels = [
        _column(frame, name).astype("string").str.strip().str.lower().map(REGIMS)
        for name in ("regim_tarifari", "plantilla_id")
    ]
    result = []
    for service, fingerprint, declared, template in zip(frame["servei_normalitzat"], hashes, *labels):
        regimes = {label for label in (declared, template) if pd.notna(label)}
        if pd.notna(fingerprint) and fingerprint:
            regimes.update(by_hash.get(fingerprint, ()))
        result.append(next(iter(regimes)) if service == "Electricitat" and len(regimes) == 1 else "no_identificat")
    return result


def _overlap_mask(frame):
    """Marca els dos intervals implicats, amb dates normalitzades semiobertes."""
    mask = pd.Series(False, index=frame.index)
    for _, group in frame.groupby("servei_normalitzat"):
        ordered = group.sort_values(["data_inici", "data_fi"])
        ends = ordered["data_fi"]
        starts = ordered["data_inici"]
        mask.loc[ordered.index] = (
            starts.lt(ends.cummax().shift()) | ends.gt(starts.shift(-1))
        )
    return mask


def _invoice_history(raw, components, origin, policy, *, outcomes=False):
    visible, audit = _filter_raw_as_of(raw, origin, policy)
    base = construir_base_explicativa(normalitzar_factures(visible))
    docs = construir_mostra_entrenament_explicativa(
        base, data_origen=origin, politica_disponibilitat=policy,
        camps_requerits=("servei", "data_inici", "data_fi"), camps_numerics=(),
    )["detall"]
    docs = docs.loc[docs["servei_normalitzat"].isin({"Gas", "Electricitat"})].copy()
    docs["data_inici"] = _date(docs, "data_inici")
    docs["data_fi_document"] = _date(docs, "data_fi")
    duration = pd.to_numeric(_column(docs, "dies_facturats"), errors="coerce").astype(float)
    difference = (docs["data_fi_document"] - docs["data_inici"]).dt.days
    inclusive = duration.eq(difference + 1)
    incompatible_duration = duration.notna() & ~inclusive & ~duration.eq(difference)
    docs["convencio_interval"] = np.select(
        [incompatible_duration, inclusive, duration.isna()],
        ["durada_incoherent", "fi_inclusiva_export", "semiobert_historic"], default="fi_exclusiva_export",
    )
    docs["data_fi"] = docs["data_fi_document"] + pd.to_timedelta(inclusive.astype(int), unit="D")
    in_time = docs["data_fi"].le(origin + DIA if outcomes else origin)
    eligible = (
        docs["apte_entrenament"] & docs["data_fi"].gt(docs["data_inici"])
        & ~incompatible_duration & in_time
    )
    docs["regim_fisic"] = _regims_documents(docs, components, origin, policy)
    electric = docs["servei_normalitzat"].eq("Electricitat")
    compatible = ~electric | _column(docs, "unitat_consum").astype("string").str.strip().str.lower().eq("kwh").fillna(False).astype(bool)
    physically_fit = docs["aptitud_fisica"].fillna(False).astype(bool)
    usable = eligible & physically_fit & compatible
    calendar_docs = docs.loc[eligible].copy()
    calendar_docs = calendar_docs.loc[~_overlap_mask(calendar_docs)]
    overlapping = _overlap_mask(docs.loc[usable]).reindex(docs.index, fill_value=False)
    docs["estat_fisic"] = np.select(
        [incompatible_duration, ~in_time, ~eligible, ~physically_fit, ~compatible, overlapping],
        ["durada_incoherent", "interval_encara_en_curs", "document_no_ordinari_o_interval_invalid",
         "aptitud_fisica_insuficient", "unitat_incompatible", "solapament"],
        default="apte",
    )
    return docs, calendar_docs, audit


def _monthly_base(docs, unit):
    usage = pd.to_numeric(_column(docs, f"consum_{unit}_normalitzat"), errors="coerce")
    docs = docs.loc[np.isfinite(usage) & usage.ge(0)]
    if docs.empty:
        return pd.DataFrame()
    # L'agregador mensual pren el màxim d'aquesta columna per mes. En la
    # còpia de càlcul hi viatja la data de la política, sense tocar l'emissió original.
    history = construir_historic_consum_df(docs.assign(
        data_emissio=docs["data_disponibilitat_model"],
        numero_factura=_column(docs, "numero_factura"),
        servei=docs["servei_normalitzat"],
    ))
    return construir_base_prediccio_consum(history, unitat_gas="m3" if unit == "m3" else "kwh")


def _on_support(docs, start, end, unit):
    """Consum en el suport semiobert donat. L'assignació parcial és lineal per factura."""
    touching = docs.loc[docs["data_inici"].lt(end) & docs["data_fi"].gt(start)]
    days, total = 0, 0.0
    prorated = False
    for row in touching.itertuples():
        length = (row.data_fi - row.data_inici).days
        covered = (min(end, row.data_fi) - max(start, row.data_inici)).days
        value = getattr(row, f"consum_{unit}_normalitzat")
        if pd.notna(value) and np.isfinite(value) and value >= 0:
            days += covered
            total += value * covered / length
            prorated |= covered != length
    complete = days == (end - start).days
    return {
        "consum_real": total if complete else None, "dies_coberts_real": days,
        "metode_real": (
            "repartiment_diari_uniforme" if prorated else "suma_intervals_documentats"
        ) if complete else "cobertura_incompleta",
        "regim_real": _cohort(touching),
    }


def _cohort(touching):
    regimes = set(touching["regim_fisic"])
    if len(regimes) == 1:
        return next(iter(regimes))
    return "mixt" if regimes and "no_identificat" not in regimes else "no_identificat"


def _forecasts(monthly, same_regime, months, origin):
    rows = []
    for month in months:
        prediction = preveure_consum_mensual(monthly, month, data_origen=origin)
        restricted = preveure_consum_mensual(same_regime, month, data_origen=origin)
        row = prediction.iloc[0].to_dict() if len(prediction) == 1 else {}
        same = restricted.iloc[0].to_dict() if len(restricted) == 1 else {}
        recent, seasonal = row.get("prediccio_recent"), row.get("prediccio_estacional")
        rows.append({
            "mes_objectiu": month, "prediccio_recent": recent, "prediccio_estacional": seasonal,
            "prediccio_estacional_si_disponible": seasonal if pd.notna(seasonal) else recent,
            "prediccio_recent_regim_vigent": same.get("prediccio_recent"),
            "observacions_entrenament": row.get("observacions_entrenament", 0),
            "observacions_mateix_mes": row.get("observacions_mateix_mes", 0),
            "observacions_entrenament_regim_vigent": same.get("observacions_entrenament", 0),
            "ultima_data_disponible": row.get("ultima_data_disponible", pd.NaT),
            "ultima_data_disponible_regim_vigent": same.get("ultima_data_disponible", pd.NaT),
        })
    return pd.DataFrame(rows)


def _match_calendar(projected, actual):
    """Vincula intervals si el solapament és majoritari per a tots dos i recíproc."""
    pairs = {}
    for i, (start, end) in enumerate(projected):
        for j, (left, right) in enumerate(actual):
            overlap = (min(end, right) - max(start, left)).days
            if 2 * overlap > max((end - start).days, (right - left).days):
                pairs[i, j] = overlap
    by_projected = {i: [j for k, j in pairs if k == i] for i in range(len(projected))}
    return {
        i: js[0] for i, js in by_projected.items()
        if len(js) == 1 and sum(j == js[0] for _, j in pairs) == 1
    }


def construir_avaluador_fisic(factures, components=None):
    """Prepara els resultats coneguts al tall i retorna un avaluador per origen."""
    # Bons objectius: document emès en desenvolupament i període ja tancat.
    # Els mateixos resultats observats s'usen amb les dues polítiques d'entrenament.
    issue = _date(factures, "data_emissio")
    raw = factures.loc[_date(factures, "data_fi").le(TALL) & (issue.isna() | issue.le(TALL))]
    components = components if components is not None else pd.DataFrame()
    outcomes, actual_calendar, _ = _invoice_history(raw, components, TALL, "emissio_aproximada", outcomes=True)
    actual_fit = outcomes.loc[outcomes["estat_fisic"].eq("apte")]

    def series_docs(docs, service):
        return docs.loc[docs["servei_normalitzat"].eq(service)]

    actual_by_series = {(s, u): _monthly_base(series_docs(actual_fit, s), u) for s, u in SERIES}
    invoice_rows = []
    for service, unit in SERIES:
        for row in series_docs(outcomes, service).itertuples():
            value = getattr(row, f"consum_{unit}_normalitzat", None)
            usable = row.estat_fisic == "apte" and pd.notna(value) and np.isfinite(value) and value >= 0
            invoice_rows.append({
                "servei": service, "unitat": unit, "regim_real": row.regim_fisic,
                "data_inici": row.data_inici, "data_fi_exclusiva": row.data_fi,
                "data_fi_document": row.data_fi_document, "convencio_interval": row.convencio_interval,
                "data_emissio_real": row.data_emissio,
                "estat_fisic": "magnitud_invalid" if row.estat_fisic == "apte" and not usable else row.estat_fisic,
                "motiu_aptitud_fisica": row.motiu_aptitud_fisica,
                "motiu_no_apte_entrenament": row.motiu_no_apte_entrenament,
                "consum_facturat": value if usable else None,
            })

    def evaluate(origin, policy, horizon):
        if origin > TALL or origin != origin.to_period("M").start_time or not 1 <= horizon <= 12:
            raise ValueError("Cal un origen mensual de desenvolupament i un horitzó 1–12")
        docs, calendar_docs, audit = _invoice_history(raw, components, origin, policy)
        fit = docs.loc[docs["estat_fisic"].eq("apte")]
        limit = min(TALL, (origin.to_period("M") + horizon - 1).end_time.normalize())
        months = pd.date_range(origin, limit, freq="MS")
        monthly, periods, calendar, coverage = [], [], [], []
        for service, unit in SERIES:
            training = series_docs(fit, service)
            actual = series_docs(actual_fit, service)
            base = _monthly_base(training, unit)
            # Si l'últim període tenia un règim desconegut, no avancem cap etiqueta.
            recent = training.loc[training["data_fi"].eq(training["data_fi"].max())]
            regime = _cohort(recent)
            restricted = _monthly_base(training.loc[training["regim_fisic"].eq(regime)], unit) if regime in {"PVPC", "Tempo Happy"} else pd.DataFrame()
            models = dict(MODELS)
            if service == "Electricitat":
                models["nivell_recent_regim_vigent"] = "prediccio_recent_regim_vigent"
            keys = {
                "servei": service, "unitat": unit, "data_origen": origin,
                "politica_disponibilitat": policy, "regim_asof": regime,
            }
            coverage.append({
                **keys, **audit, "documents_auditoria_abast": "tots_els_serveis",
                "documents_visibles_servei": len(series_docs(docs, service)),
                "documents_fisics_aptes_servei": len(training),
                "documents_calendari_servei": len(series_docs(calendar_docs, service)),
                "ultima_disponibilitat_fisica": training["data_disponibilitat_model"].max(),
                "ultima_emissio_fisica": _date(training, "data_emissio").max(),
                "ultim_fi_exclusiu_fisic": training["data_fi"].max(),
                "documents_tempo_happy": int(training["regim_fisic"].eq("Tempo Happy").sum()),
                "documents_pvpc": int(training["regim_fisic"].eq("PVPC").sum()),
            })
            calendar_source = series_docs(calendar_docs, service).copy()
            # El calendari compartit rep i retorna l'últim dia inclusiu.
            calendar_source["data_fi"] -= DIA
            projection = construir_calendari_futur_factures(
                calendar_source, servei=service, data_origen=origin, horitzo_meses=horizon,
                politica_disponibilitat=policy,
            )
            predicted_intervals = [
                (r.periode_facturacio_inici_previst, r.periode_facturacio_fi_previst + DIA)
                for r in projection["calendari"].itertuples()
                if origin < r.periode_facturacio_fi_previst + DIA <= limit + DIA
            ]
            observed_intervals = [
                (r.data_inici, r.data_fi)
                for r in series_docs(actual_calendar, service).itertuples()
                if origin < r.data_fi <= limit + DIA
            ]
            pairs = _match_calendar(predicted_intervals, observed_intervals)
            if unit == "kwh":
                calendar.extend(_calendar_rows(keys, predicted_intervals, observed_intervals, pairs, projection))

            first = min((start for start, _ in predicted_intervals), default=origin)
            forecast = _forecasts(base, restricted, pd.date_range(first.to_period("M").start_time, limit, freq="MS"), origin)
            realised = actual_by_series[service, unit]
            for lead, month in enumerate(months, 1):
                target = realised.loc[realised["mes"].eq(month)] if not realised.empty else realised
                observed = target.iloc[0] if len(target) == 1 else {}
                end = month + pd.offsets.MonthBegin(1)
                common = {
                    **keys, "horitzo_meses": lead, "mes_objectiu": month,
                    "regim_real": _cohort(actual.loc[actual["data_inici"].lt(end) & actual["data_fi"].gt(month)]),
                    "consum_real": observed.get("consum_mes_equivalent") if observed.get("mes_apte") else None,
                    "dies_coberts_real": observed.get("dies_coberts", 0),
                    "cobertura_real": observed.get("cobertura", 0),
                }
                predictions = forecast.loc[forecast["mes_objectiu"].eq(month)].iloc[0].to_dict()
                monthly.extend(_model_rows(common, models, predictions))

            # En períodes iniciats abans de l'origen, reutilitza mesos aptes
            # coneguts, igual que el predictor físic de factures.
            period_forecast = forecast.copy()
            for values, fields in (
                (base, list(MODELS.values())),
                (restricted, ["prediccio_recent_regim_vigent"]),
            ):
                if values.empty:
                    continue
                for row in values.loc[values["mes"].lt(origin) & values["mes_apte"]].itertuples():
                    period_forecast.loc[period_forecast["mes_objectiu"].eq(row.mes), fields] = row.consum_mes_equivalent
            for i, (start, end) in enumerate(predicted_intervals):
                aggregates = {
                    col: agregar_consum_previst_per_periode(period_forecast, start, end - DIA, camp_consum=col)
                    for col in models.values()
                }
                month = (end - DIA).to_period("M")
                common = {
                    **keys, **_on_support(actual, start, end, unit),
                    "horitzo_meses": (month - origin.to_period("M")).n + 1,
                    "mes_objectiu": month.start_time,
                    "data_inici": start, "data_fi_exclusiva": end,
                    "dies_projectats": (end - start).days,
                    "interval_documental_aparellat": i in pairs,
                    "ultima_disponibilitat_fisica": training["data_disponibilitat_model"].max(),
                }
                estimates = {col: value["consum_previst"] for col, value in aggregates.items()}
                for row in _model_rows(common, models, estimates):
                    aggregation = aggregates[models[row["model"]]]
                    row["estat_prediccio"] = aggregation["estat"]
                    row["mesos_prediccio_absents"] = "|".join(aggregation["mesos_absents"])
                    periods.append(row)
        return {"mensual": monthly, "periode": periods, "calendari": calendar, "cobertura": coverage}

    return evaluate, invoice_rows


def _model_rows(common, models, predictions):
    """Calcula errors aparellats per model contra la referència de nivell recent."""
    actual = common["consum_real"]
    reference = predictions.get("prediccio_recent")
    audit = {k: v for k, v in predictions.items() if not k.startswith("prediccio_") and k != "mes_objectiu"}
    rows = []
    for model, column in models.items():
        prediction = predictions.get(column)
        error = prediction - actual if pd.notna(prediction) and pd.notna(actual) else None
        paired = pd.notna(error) and pd.notna(reference)
        rows.append({
            **common, **audit, "model": model, "consum_previst": prediction, "error": error,
            "prediccio_disponible": bool(pd.notna(prediction)), "real_disponible": bool(pd.notna(actual)),
            "error_referencia_aparellada": reference - actual if paired else None,
        })
    return rows


def _calendar_rows(keys, projected, actual, pairs, result):
    diagnostic = result["diagnostic"].iloc[0]
    fields = {
        "estat_calendari": diagnostic["estat"], "documents_calendari": diagnostic["documents_aptes"],
        "data_ultima_factura_emesa_asof": diagnostic["data_ultima_factura_emesa"],
    }
    rows = []
    for i, (start, end) in enumerate(projected):
        left, right = actual[pairs[i]] if i in pairs else (pd.NaT, pd.NaT)
        rows.append({
            **keys, **fields, "unitat": None,
            "estat_comparacio": "aparellat" if i in pairs else "projectat_sense_parella",
            "inici_projectat": start, "fi_exclusiva_projectada": end,
            "inici_real": left, "fi_exclusiva_real": right,
            "error_inici_dies": (start - left).days if i in pairs else None,
            "error_fi_dies": (end - right).days if i in pairs else None,
        })
    for j in sorted(set(range(len(actual))) - set(pairs.values())):
        left, right = actual[j]
        rows.append({
            **keys, **fields, "unitat": None, "estat_comparacio": "real_sense_parella",
            "inici_real": left, "fi_exclusiva_real": right,
        })
    return rows or [{**keys, **fields, "unitat": None, "estat_comparacio": "sense_intervals_avaluables"}]


def resumir_errors_fisics(rows, *, estacionalitat=False, per_regim=False):
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    keys = ["servei", "unitat", "politica_disponibilitat", "model", "horitzo_meses"]
    if per_regim:
        keys += ["regim_asof", "regim_real"]
    if estacionalitat:
        frame["mes_any"] = pd.to_datetime(frame["mes_objectiu"]).dt.month
        keys.append("mes_any")
    output = []
    for key, group in frame.groupby(keys, dropna=False):
        errors = pd.to_numeric(group["error"], errors="coerce")
        reference = pd.to_numeric(group["error_referencia_aparellada"], errors="coerce")
        paired = reference.notna()
        real = group["consum_real"].notna().sum()
        output.append({
            **dict(zip(keys, key)), "casos": len(group), "reals_disponibles": real,
            "prediccions_disponibles": group["consum_previst"].notna().sum(),
            "casos_avaluats": errors.count(), "cobertura_sobre_reals": errors.count() / real if real else None,
            "casos_aparellats_referencia_recent": paired.sum(),
            "mae": errors.abs().mean(), "rmse": np.sqrt(errors.pow(2).mean()), "biaix": errors.mean(),
            "mae_aparellat": errors[paired].abs().mean(), "mae_referencia_aparellada": reference.abs().mean(),
            "rmse_aparellat": np.sqrt(errors[paired].pow(2).mean()), "rmse_referencia_aparellada": np.sqrt(reference.pow(2).mean()),
            "biaix_aparellat": errors[paired].mean(), "biaix_referencia_aparellada": reference.mean(),
        })
    return pd.DataFrame(output)
