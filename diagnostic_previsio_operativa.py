"""Avaluació i predicció operatives sobre fitxers seleccionats explícitament."""

import argparse
import hashlib
from importlib.metadata import version
from io import BytesIO
import json
import os
import platform
import shutil
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

from backtesting_execution import (
    EXECUTION_MODES,
    MIN_FREE_BYTES_FOR_CHECKPOINT,
    CheckpointStore,
    ExecutionControl,
    ExecutionTrace,
    build_execution_identity,
    execution_metadata,
    new_experiment_id,
    select_mode_origins,
)
from backtesting_explicatiu import (
    _accumulated_rows,
    _accumulated_summary,
    _metric_rows,
    executar_backtesting_rolling_origin_explicatiu,
    generar_origens_desenvolupament,
)
from backtesting_fisic import TALL, construir_avaluador_fisic, resumir_errors_fisics
from calibratge_operatiu_serveis import MostraT09
from candidats_economics_operatius import CANDIDATS, avaluar_candidats_origen
from incertesa_serveis import PROTOCOL, auditar_origen, taules_incertesa
from models_components_energia_gas import carregar_components_mas09_zip
from models_explicatius import (
    POLITIQUES_DISPONIBILITAT,
    carregar_factures_csv_estructurat,
    carregar_factures_json_estructurat,
    carregar_moviments_csv_estructurat,
)
from normalitzacio_moviments import preparar_moviments_economics
from previsio_serveis import CompletesaMoviments, EvidenciaCorreccio, predir_serveis


ROOT = Path(__file__).resolve().parent
INICI = pd.Timestamp("2023-07-01")
CODI = (
    "diagnostic_previsio_operativa.py", "backtesting_fisic.py", "backtesting_execution.py",
    "backtesting_explicatiu.py", "calendari_explicatiu.py", "normalitzacio.py",
    "normalitzacio_moviments.py", "models_explicatius.py", "prediccio_consum.py",
    "prediccio_pagaments.py", "historic_pagaments.py", "conciliacio_economica.py",
    "models_components_energia_gas.py",
)
DETAIL_BASELINE = (
    "servei", "data_origen", "mes_objectiu", "horitzo_meses", "cas_potencial", "actual_eur",
    "prediccio_baseline_eur", "model_ocurrencia_baseline", "model_import_baseline",
    "politica_completesa_moviments",
)
DETAIL_ECONOMIC = (*DETAIL_BASELINE, "politica_disponibilitat")
DETAIL_CANDIDATES = (
    *DETAIL_ECONOMIC, "candidat", "regim_asof", "fase_bimestral", "grup_estacional", "estat_candidat_pur",
    "observacions_import_candidat", "ultim_mes_import_candidat", "prediccio_pura_eur",
    "prediccio_amb_fallback_eur", "estat_amb_fallback",
)
STARTUP_FIELDS = (
    "servei", "ultim_mes_complet", "estat_model_ocurrencia", "estat_suficiencia_import",
    "n_observacions_entrenament_ocurrencia", "n_observacions_entrenament_import",
)
CLAU_MENSUAL = ["servei", "data_origen", "mes_objectiu", "horitzo_meses"]
VARIANTS = {"pur": "prediccio_pura_eur", "amb_fallback": "prediccio_amb_fallback_eur"}


def _baseline_tables(rows, horizon):
    detail = pd.DataFrame(rows)
    if detail.empty:
        return detail, pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    detail = detail[list(DETAIL_ECONOMIC)]
    detail["error_baseline_eur"] = detail["prediccio_baseline_eur"] - detail["actual_eur"]
    # Els resumidors compartits esperen el camp del candidat, absent en aquesta via.
    metrics_input = detail.assign(prediccio_candidat_eur=float("nan"))
    metrics, accum_detail, accum_summary = [], [], []
    for delay, group in metrics_input.groupby("politica_completesa_moviments"):
        metric = _metric_rows(group)
        accumulated = _accumulated_rows(group, development_end=TALL)
        accumulated = accumulated.loc[accumulated["horitzo_acumulat_meses"].le(horizon)]
        summary = _accumulated_summary(accumulated)
        for output, rows_frame in ((metrics, metric), (accum_detail, accumulated), (accum_summary, summary)):
            baseline = rows_frame.loc[rows_frame["model"].eq("baseline")]
            relevant = [c for c in baseline if "aparellat" not in c and "candidat" not in c]
            output.append(baseline[relevant].assign(politica_completesa_moviments=delay))
    return detail, pd.concat(metrics), pd.concat(accum_detail), pd.concat(accum_summary)


def _compare_delays(detail):
    if detail.empty:
        return pd.DataFrame()
    errors = detail.pivot(
        index=["servei", "horitzo_meses", "data_origen", "mes_objectiu"],
        columns="politica_completesa_moviments", values="error_baseline_eur",
    ).reindex(columns=[0, 1]).apply(pd.to_numeric)
    rows = []
    for (service, horizon), group in errors.groupby(level=["servei", "horitzo_meses"]):
        paired = group.dropna()
        for delay in (0, 1):
            error = paired[delay]
            rows.append({
                "servei": service, "horitzo_meses": horizon, "politica_completesa_moviments": delay,
                "casos_aparellats_R0_R1": len(paired), "mae_eur": error.abs().mean(),
                "rmse_eur": (error.pow(2).mean()) ** 0.5, "biaix_eur": error.mean(),
            })
    return pd.DataFrame(rows)


def _common_service_totals(frame):
    """Agrega únicament mesos amb els quatre serveis al mateix suport."""
    keys = [field for field in CLAU_MENSUAL if field != "servei"]
    grouped = frame.groupby(keys)
    amounts = ["actual_eur", "prediccio_baseline_eur", "prediccio_candidat_eur"]
    totals = grouped[amounts].sum(min_count=4)
    potential = grouped["servei"].nunique().eq(4) & grouped["cas_potencial"].all()
    return totals.where(potential, axis=0).assign(
        cas_potencial=potential, servei="Conjunt quatre serveis", politica_disponibilitat="no_aplica",
    ).reset_index()


def _candidate_tables(rows, baseline, startup, horizon):
    detail = pd.DataFrame(rows, columns=DETAIL_CANDIDATES)
    startup_fields = (*STARTUP_FIELDS, "casos_potencials", "objectius_amb_sortida", "prediccions_baseline",
                      "data_origen", "politica_completesa_moviments")
    tables = {
        "EXP-31_detall_candidats": detail, "EXP-31_metriques": pd.DataFrame(),
        "EXP-32_acumulats": pd.DataFrame(), "EXP-32_resum": pd.DataFrame(),
        "EXP-33_conjunt": pd.DataFrame(), "EXP-33_resum": pd.DataFrame(),
        "EXP-34_arrencada_2023": pd.DataFrame(startup, columns=startup_fields),
    }
    if detail.empty:
        return tables
    detail["any_origen"] = detail["data_origen"].dt.year
    for column in VARIANTS.values():
        detail[column] = pd.to_numeric(detail[column], errors="coerce")
        detail[column.replace("prediccio_", "error_")] = detail[column] - detail["actual_eur"]
    detail["error_baseline_eur"] = detail["prediccio_baseline_eur"] - detail["actual_eur"]

    reports = defaultdict(list)
    for (model, delay), selection in detail.groupby(["candidat", "politica_completesa_moviments"]):
        reference = baseline.loc[baseline["politica_completesa_moviments"].eq(delay)]
        other_services = reference.loc[reference["servei"].ne(CANDIDATS[model])]
        for variant, column in VARIANTS.items():
            paired_input = selection.assign(prediccio_candidat_eur=selection[column])
            labels = {"candidat_comparat": model, "variant": variant, "politica_completesa_moviments": delay}
            breakdowns = [("global", "tots", paired_input)]
            breakdowns.extend(("any_origen", str(year), group) for year, group in paired_input.groupby("any_origen"))
            if CANDIDATS[model] == "Electricitat":
                breakdowns.extend(("regim_asof", regime, group) for regime, group in paired_input.groupby("regim_asof"))
            for dimension, value, group in breakdowns:
                metrics = pd.concat([_metric_rows(group), _metric_rows(group.assign(horitzo_meses=pd.NA))])
                reports["EXP-31_metriques"].append(metrics.drop(columns=[
                    "casos_import_documental_estimats", "import_documental_candidat_estimat_eur",
                ]).assign(desglossament=dimension, valor_desglossament=value, **labels))

            portfolio = _common_service_totals(pd.concat([
                paired_input, other_services.assign(prediccio_candidat_eur=other_services["prediccio_baseline_eur"]),
            ], ignore_index=True))
            for prefix, frame in (("EXP-32", paired_input), ("EXP-33", portfolio)):
                accumulated = _accumulated_rows(frame, development_end=TALL)
                accumulated = accumulated.loc[accumulated["horitzo_acumulat_meses"].le(horizon)]
                name = "EXP-32_acumulats" if prefix == "EXP-32" else "EXP-33_conjunt"
                reports[name].append(accumulated.assign(**labels))
                reports[f"{prefix}_resum"].append(_accumulated_summary(accumulated).assign(**labels))
    tables.update({name: pd.concat(frames, ignore_index=True) for name, frames in reports.items()})
    return tables


def _startup_baseline(baseline, rows, origin, delay):
    if origin.year != 2023 or baseline.empty:
        return []
    observed = pd.DataFrame(rows).groupby("servei").agg(
        casos_potencials=("cas_potencial", "sum"),
        objectius_amb_sortida=("actual_eur", lambda values: values.gt(0).sum()),
        prediccions_baseline=("prediccio_baseline_eur", "count"),
    )
    return baseline[list(STARTUP_FIELDS)].drop_duplicates("servei").join(observed, on="servei").assign(
        data_origen=origin, politica_completesa_moviments=delay,
    ).to_dict("records")


def _calendar_summary(rows):
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    result = []
    for (service, policy), group in frame.groupby(["servei", "politica_disponibilitat"]):
        state = group["estat_comparacio"]
        paired = state.eq("aparellat").sum()
        projected = paired + state.eq("projectat_sense_parella").sum()
        observed = paired + state.eq("real_sense_parella").sum()
        result.append({
            "servei": service, "politica_disponibilitat": policy,
            "origenes_avaluats": group["data_origen"].nunique(),
            "intervals_projectats": projected, "intervals_documentats": observed, "intervals_aparellats": paired,
            "fraccio_projectats_aparellats": paired / projected if projected else None,
            "fraccio_documentats_aparellats": paired / observed if observed else None,
            "mae_inici_dies": pd.to_numeric(group.get("error_inici_dies", pd.Series(dtype=float))).abs().mean(),
            "mae_fi_dies": pd.to_numeric(group.get("error_fi_dies", pd.Series(dtype=float))).abs().mean(),
        })
    return pd.DataFrame(result)


def executar_avaluacio_operativa(
    *, factures=None, moviments=None, components=None, origins, horizon=12, mode="complete",
    budget_seconds=None, checkpoint_root=None, resume_id=None, progress_callback=None,
    candidats_economics=False, incertesa=False,
):
    """Calcula només els escenaris demanats i conserva una unitat T15 per origen."""
    trace = ExecutionTrace()
    origins = tuple(sorted(pd.Timestamp(value) for value in origins))
    if (not origins or len(set(origins)) != len(origins)
            or any(o != o.to_period("M").start_time or not INICI <= o <= TALL for o in origins)):
        raise ValueError("Calen orígens mensuals únics dins del desenvolupament")
    if not isinstance(horizon, int) or isinstance(horizon, bool) or not 1 <= horizon <= 12:
        raise ValueError("Cal un horitzó d'1 a 12 mesos")
    if resume_id and checkpoint_root is None:
        raise ValueError("Cal indicar el directori de checkpoints també en reprendre")
    if candidats_economics and moviments is None:
        raise ValueError("Els candidats econòmics necessiten moviments")
    if incertesa and (moviments is None or components is not None or candidats_economics):
        raise ValueError("T09 requereix moviments i admet factures només com a evidència contractual")
    if incertesa:
        # Per delimitar la font es miren només les dates, abans del fingerprint
        # i abans de normalitzar imports, categories o documents.
        dates = preparar_moviments_economics(moviments.reindex(columns=["Any", "Mes", "Dia"]))
        moviments = moviments.loc[dates["data_registre_economic"].le(TALL)].copy()
        if factures is not None:
            emission = pd.to_datetime(factures.get("data_emissio", pd.Series(pd.NaT, index=factures.index)),
                                      format="mixed", errors="coerce")
            factures = factures.loc[emission.le(TALL)].copy()
    sources = {
        key: frame for key, frame in (("factures", factures), ("moviments", moviments), ("mas09", components))
        if frame is not None
    }
    physical = factures is not None and not incertesa
    scenarios = [f"fisic_{p}" for p in POLITIQUES_DISPONIBILITAT] if physical else []
    if moviments is not None:
        scenarios.extend(("baseline_R0", "baseline_R1"))
    if not scenarios:
        raise ValueError("Cal indicar factures, moviments o tots dos")
    origin_keys = [o.isoformat() for o in origins]
    experiment_id = resume_id or new_experiment_id()
    store = None
    code = (*CODI, "candidats_economics_operatius.py") if candidats_economics or incertesa else CODI
    if incertesa:
        code = (*code, "incertesa_serveis.py", "incertesa_predictiva.py", "incertesa_pagaments.py")
    identity = build_execution_identity(
        sources, parameters={
            "origenes": origin_keys, "horitzo_meses": horizon, "escenaris": scenarios,
            **({"candidats_economics": list(CANDIDATS)} if candidats_economics else {}),
            **({"incertesa": PROTOCOL} if incertesa else {}),
        },
        code_files={name: ROOT / name for name in code},
    )
    if checkpoint_root is not None:
        store = CheckpointStore(checkpoint_root, experiment_id)
        store.initialize(identity=identity, scenarios=scenarios, origins=origin_keys, resume=bool(resume_id))

    control = ExecutionControl(
        mode=mode, budget_seconds=budget_seconds, progress_callback=progress_callback,
        total_units=len(scenarios) * len(origins), prior_durations=store.prior_durations() if store else None,
    )
    control.emit({"event": "experiment_started", "experiment_id": experiment_id})
    saved = {scenario: store.load_scenario(scenario) if store else {} for scenario in scenarios}
    complete = {scenario: store.completed_origins(scenario) if store else set() for scenario in scenarios}
    all_rows = defaultdict(list)

    def save_origin(scenario, origin, tables, duration):
        if store:
            store.save_origin(scenario, origin, tables, duration_seconds=duration)
        for name, rows in tables.items():
            saved[scenario].setdefault(name, []).extend(rows)
        complete[scenario].add(origin)
        control.emit({
            "event": "origin_completed", "scenario": scenario, "origin": origin,
        }, duration_seconds=duration)

    invoice_rows = []
    try:
        if physical and not control.should_stop():
            evaluate, invoice_rows = construir_avaluador_fisic(factures, components)
            for policy in POLITIQUES_DISPONIBILITAT:
                scenario = f"fisic_{policy}"
                if control.should_stop() or len(complete[scenario]) == len(origins):
                    continue
                trace.scenario(scenario)
                for origin in origins:
                    if control.should_stop():
                        break
                    if origin.isoformat() in complete[scenario]:
                        continue
                    start = time.perf_counter()
                    control.emit({"event": "origin_started", "scenario": scenario, "origin": origin.isoformat()})
                    tables = evaluate(origin, policy, horizon)
                    save_origin(scenario, origin.isoformat(), tables, time.perf_counter() - start)
                trace.scenario(None)
        for delay in (0, 1):
            scenario = f"baseline_R{delay}"
            if scenario not in complete or control.should_stop() or len(complete[scenario]) == len(origins):
                continue
            trace.scenario(scenario)

            def on_progress(event):
                if event["event"] == "origin_started":
                    control.emit({**event, "scenario": scenario})
                    return
                start = time.perf_counter()
                origin = pd.Timestamp(event["origin"])
                rows = [
                    {**{field: row[field] for field in DETAIL_BASELINE}, "politica_disponibilitat": "no_aplica"}
                    for row in event["tables"]["detall"] if row["mes_objectiu"] <= TALL
                ]
                origin_tables = {"baseline": rows}
                if candidats_economics:
                    reference, occurrence, monthly, movements = event["context_economic"]
                    origin_tables["candidats"] = avaluar_candidats_origen(
                        occurrence, monthly, movements, factures, rows, origin,
                    )
                    origin_tables["arrencada"] = _startup_baseline(reference, rows, origin, delay)
                if incertesa:
                    origin_tables["incertesa"], origin_tables["correccions"] = auditar_origen(
                        rows, event["auditoria_correccions"], factures, origin, delay,
                    )
                save_origin(scenario, event["origin"], origin_tables,
                            event["duration_seconds"] + time.perf_counter() - start)

            # El motor T15 calcula les referències de registre consolidades.
            # T17 consumeix el seu context as-of en el mateix checkpoint d'origen.
            executar_backtesting_rolling_origin_explicatiu(
                pd.DataFrame(), moviments, dates_origen=origins, data_avaluacio=TALL + pd.offsets.MonthBegin(2),
                predictor_candidat=None, retard_mesos_complets=delay, horitzo_maxim=horizon,
                completed_origin_keys=complete[scenario], progress_callback=on_progress,
                stop_requested=control.should_stop,
                incloure_context_economic=candidats_economics,
                incloure_auditoria_correccions=incertesa,
            )
            trace.scenario(None)
    except KeyboardInterrupt:
        trace.scenario(None)
        control.cancellation_event.set()
        control.should_stop()
        if store:
            saved = {scenario: store.load_scenario(scenario) for scenario in scenarios}
            complete = {scenario: store.completed_origins(scenario) for scenario in scenarios}

    for scenario in scenarios:
        for name, rows in saved[scenario].items():
            all_rows[name].extend(rows)
    tables = {}
    if physical:
        tables.update({
            "EXP-24_mensual": pd.DataFrame(all_rows["mensual"]),
            "EXP-24_metriques": resumir_errors_fisics(all_rows["mensual"]),
            "EXP-24_estacionalitat": resumir_errors_fisics(all_rows["mensual"], estacionalitat=True),
            "EXP-24_regims": resumir_errors_fisics(all_rows["mensual"], per_regim=True),
            "EXP-25_periode_projectat": pd.DataFrame(all_rows["periode"]),
            "EXP-25_metriques": resumir_errors_fisics(all_rows["periode"]),
            "EXP-25_regims": resumir_errors_fisics(all_rows["periode"], per_regim=True),
            "EXP-26_calendari": pd.DataFrame(all_rows["calendari"]),
            "EXP-26_metriques": _calendar_summary(all_rows["calendari"]),
            "EXP-27_cobertura_fisica_temporal": pd.DataFrame(all_rows["cobertura"]),
            "EXP-27_intervals_observats": pd.DataFrame(invoice_rows),
        })
    if moviments is not None:
        detail, metrics, accumulated, summary = _baseline_tables(all_rows["baseline"], horizon)
        tables.update({
            "EXP-28_detall_baseline": detail, "EXP-28_metriques": metrics,
            "EXP-28_aparellades_R0_R1": _compare_delays(detail),
            "EXP-29_acumulats": accumulated, "EXP-29_resum": summary,
        })
        if candidats_economics:
            tables.update(_candidate_tables(all_rows["candidats"], detail, all_rows["arrencada"], horizon))
        if incertesa:
            tables.update(taules_incertesa(all_rows["incertesa"], all_rows["correccions"], tall=TALL, horitzo=horizon))
    status = "complete" if all(len(keys) == len(origins) for keys in complete.values()) else "partial"
    execution = execution_metadata(
        identity=identity, experiment_id=experiment_id, trace=trace, store=store,
        resume=bool(resume_id), origins=origin_keys, complete=complete,
        configuration={
            "mode": mode, "budget_seconds": control.budget_seconds, "horizon_months": horizon,
            "status": status, "stop_reason": control.stop_reason, "development_cutoff": TALL.date().isoformat(),
            "models": (["nivell_recent", "estacional_mateix_mes", "estacional_si_disponible",
                        "nivell_recent_regim_vigent"] if physical else [])
            + (["baseline"] if moviments is not None else [])
            + (list(CANDIDATS) if candidats_economics else []),
            "scenario_configuration": {
                name: {"policy": name.removeprefix("fisic_"), "delay_months": None}
                if name.startswith("fisic_") else {
                    "policy": None, "delay_months": int(name[-1]),
                    **({"electricitat_disponibilitat_contractual": "acreditada"} if candidats_economics else {}),
                }
                for name in scenarios
            },
        },
    )
    if store:
        store.set_state(status, execution_session=execution["current_session"])
    metadata = {
        "tasca": "FIN-B06-T09" if incertesa else "FIN-B06-T17" if candidats_economics else "FIN-B06-T16",
        "estat": status, "motiu_aturada": control.stop_reason,
        "experiment_id": experiment_id, "tall_desenvolupament": TALL.date().isoformat(),
        "horitzo_maxim": horizon, "origenes_configurats": origin_keys,
        "origenes_completats": {scenario: sorted(keys) for scenario, keys in complete.items()},
        "lead_fisic": "1 = mes de l'origen", "lead_economic": "1 = mes següent a l'origen",
        "execution": execution,
    }
    if incertesa:
        audit = tables["EXP-35_correccions"]
        comparison = tables["EXP-35_comparacio"]
        metadata["incertesa"] = {
            **PROTOCOL,
            "correccions_serveis_diferents": audit["id_correccio"].nunique(),
            "casos_canvi_material_prediccio": int(comparison.get("canvi_material_prediccio", pd.Series(dtype=bool)).sum()),
            "casos_canvi_material_objectiu": int(comparison.get("canvi_material_objectiu", pd.Series(dtype=bool)).sum()),
            "empremtes_fonts": identity["source_fingerprints"],
            "abast_empremtes_fonts": "files amb data de registre o emissió dins del desenvolupament",
        }
    return tables, metadata


def _check_destination(destination):
    destination = destination.resolve()
    if destination.is_relative_to(ROOT) or destination.suffix.lower() != ".zip":
        raise ValueError("La sortida ha de ser un ZIP fora del repositori")
    if shutil.disk_usage(destination.parent).free < MIN_FREE_BYTES_FOR_CHECKPOINT:
        raise OSError("Espai lliure inferior a 15 GiB")
    return destination


def _write_zip(destination, tables, metadata):
    destination = _check_destination(destination)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            inventory = {}
            for name, frame in tables.items():
                filename = f"{name}.csv" if len(frame.columns) else None
                inventory[name] = {"files": len(frame), "csv": filename}
                if filename is not None:
                    archive.writestr(filename, frame.to_csv(index=False).encode("utf-8-sig"))
            contents = {**metadata, "taules": inventory}
            archive.writestr("manifest.json", json.dumps(contents, ensure_ascii=False, indent=2))
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _diagnose_gas(paths, manual_dates):
    from diagnostic_components_batch import processar_lot_documents

    report = processar_lot_documents(
        [{"pdf_bytes": path.read_bytes(), "companyia": "Naturgy"} for path in paths],
        manual_issue_dates=manual_dates, auditar_linies_gas=True,
    )
    inventory = report["inventari"][["document_id", "estat_processament", "mostra_temporal"]].copy()
    inventory.insert(0, "fitxer_seleccionat", range(1, len(inventory) + 1))
    docs = report["documents"]
    if not docs.empty:
        fields = ["document_id", "linies_economiques_no_assignades", "motius_abast_detall_economic"]
        inventory = inventory.merge(docs[fields], on="document_id", how="left", validate="m:1")
    return {
        "EXP-30_linies_gas": report["auditoria_linies_gas"],
        "EXP-30_estat_seleccio": inventory.drop(columns="document_id"),
    }


def _check_economic_reference(path, detail):
    """Comprova la referència arxivada sobre cada clau de desenvolupament reproduïda."""
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        if (manifest.get("tasca") not in {"FIN-B06-T16", "FIN-B06-T17"} or manifest.get("estat") != "complete"
                or manifest.get("tall_desenvolupament") != TALL.date().isoformat()):
            raise ValueError("Cal un ZIP complet de desenvolupament T16/T17 amb el mateix tall")
        payload = archive.read("EXP-28_detall_baseline.csv")
    keys = [*CLAU_MENSUAL, "politica_completesa_moviments"]
    reference = pd.read_csv(BytesIO(payload), parse_dates=["data_origen", "mes_objectiu"], float_precision="round_trip")
    if reference["mes_objectiu"].isna().any() or reference["mes_objectiu"].gt(TALL).any():
        raise ValueError("El ZIP de referència conté objectius fora del tall o desconeguts")
    archived = reference.set_index(keys)
    if not archived.index.is_unique:
        raise ValueError("El ZIP de referència conté claus EXP-28 duplicades")
    observed = detail.set_index(keys) if not detail.empty else None
    if observed is not None:
        archived = archived.reindex(observed.index) if observed.index.isin(archived.index).all() else None
        fields = ["prediccio_baseline_eur", "actual_eur", "cas_potencial",
                  "model_ocurrencia_baseline", "model_import_baseline"]
        if archived is None or not all(
            (observed[field].eq(archived[field])
             | (observed[field].isna() & archived[field].isna())).fillna(False).all()
            for field in fields
        ):
            raise ValueError("La referència EXP-28 arxivada difereix del suport o dels valors reproduïts")
    return {"experiment_id": manifest.get("experiment_id"), "files_comprovades": len(detail),
            "sha256_exp28": hashlib.sha256(payload).hexdigest()}


def _read_t09(path, *, protocol_complet=False):
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        protocol = manifest.get("incertesa", {})
        if (manifest.get("tasca") != "FIN-B06-T09" or manifest.get("estat") != "complete"
                or manifest.get("tall_desenvolupament") != TALL.date().isoformat()
                or protocol.get("via_calibratge") != PROTOCOL["via_calibratge"]
                or protocol.get("versio") != PROTOCOL["versio"]):
            raise ValueError("Cal un ZIP complet de desenvolupament T09 de la via original")
        if protocol_complet:
            expected = json.loads(json.dumps(PROTOCOL))
            if any(protocol.get(key) != value for key, value in expected.items()):
                raise ValueError("El manifest T09 difereix del protocol de calibratge congelat")
        payload = archive.read("EXP-36_residuals.csv")
    cases = pd.read_csv(BytesIO(payload), float_precision="round_trip")
    return MostraT09(cases, manifest["experiment_id"], TALL), hashlib.sha256(payload).hexdigest()


def _predir(opts):
    origin = pd.Timestamp(opts.origen)
    if opts.desenvolupament and (
        origin < INICI or origin.to_period("M") + opts.horitzo > TALL.to_period("M")
    ):
        raise ValueError("L'origen i els mesos objectiu han de quedar dins del desenvolupament")
    movements = _read_movements(opts.moviments)
    invoices = _read_invoices(opts.factures)
    sample, fingerprint = _read_t09(opts.calibratge_t09) if opts.calibratge_t09 else (None, None)
    availability = (json.loads(opts.disponibilitat.read_text(encoding="utf-8-sig"))
                    if opts.disponibilitat else {})
    if not isinstance(availability, dict) or availability.keys() - {
        "snapshot_disponible_des_de", "completesa", "correccions",
    }:
        raise ValueError("Camps desconeguts al JSON de disponibilitat")
    completeness = availability.get("completesa")
    forecast = predir_serveis(
        movements, origen=origin, horitzo=opts.horitzo, politica=opts.politica,
        font_moviments="moviments_csv", factures=invoices, font_factures="factures_estructurades",
        snapshot_disponible_des_de=availability.get("snapshot_disponible_des_de"),
        completesa=CompletesaMoviments(**completeness) if completeness is not None else None,
        correccions=tuple(EvidenciaCorreccio(**row) for row in availability.get("correccions", [])),
        mostra_t09=sample,
    )
    return {
        "OP-01_prediccions_servei": forecast.mensual, "OP-02_conjunt_mensual": forecast.conjunt,
        "OP-03_acumulats": forecast.acumulats, "OP-04_incertesa": forecast.intervals,
        "OP-05_cobertura": forecast.cobertura, "OP-06_fonts": forecast.fonts,
        "OP-07_correccions": forecast.correccions,
    }, {
        "tasca": "FIN-B06-T10", "diagnostic": "prediccio_serveis",
        "mode": "desenvolupament" if opts.desenvolupament else "operatiu",
        "configuracio": forecast.configuracio,
        "sha256_exp36": fingerprint if forecast.configuracio["t09_utilitzable"] else None,
    }


def _avaluar_reserva(opts):
    from avaluacio_reserva_serveis import EXPERIMENT_T09, generar_previsions, puntuar_previsions

    sample, fingerprint = _read_t09(opts.calibratge_t09, protocol_complet=True)
    if sample.experiment_id != EXPERIMENT_T09 or fingerprint != opts.sha256_exp36.lower():
        raise ValueError("EXP-36 no coincideix amb l'experiment i el SHA-256 congelats de T09.1/T10.1")
    coverage = json.loads(opts.cobertura.read_text(encoding="utf-8-sig"))
    if not isinstance(coverage, dict) or coverage.keys() != {"entrenament", "puntuacio"}:
        raise ValueError("Cal separar les declaracions d'entrenament i de puntuació")

    movements = _read_movements(opts.moviments)
    tables, configuration = generar_previsions(movements, sample, coverage["entrenament"])
    actual = _read_movements(opts.reals)
    if any(str(column).startswith("_fase24_") for column in actual):
        raise ValueError("La font de puntuació ha de ser el registre original")
    tables.update(puntuar_previsions(tables, actual, coverage["puntuacio"]))

    base = Path(__file__).resolve().parent
    code = (
        "avaluacio_reserva_serveis.py", "diagnostic_previsio_operativa.py", "previsio_serveis.py",
        "prediccio_pagaments.py", "historic_pagaments.py", "normalitzacio_moviments.py", "normalitzacio.py",
        "models_explicatius.py", "calibratge_operatiu_serveis.py", "incertesa_serveis.py", "incertesa_predictiva.py",
        "incertesa_pagaments.py",
        "conciliacio_economica.py", "candidats_economics_operatius.py", "backtesting_pagaments.py",
    )
    return tables, {
        "tasca": "FIN-B06-T11.2", "diagnostic": "avaluacio_reserva_serveis", "configuracio": configuration,
        "sha256_exp36": fingerprint, "tall_desenvolupament": TALL.date().isoformat(),
        "data_referencia_reals": coverage["puntuacio"]["data_referencia"],
        "mesos_reals_declarats_complets": sorted(coverage["puntuacio"]["mesos_complets"]),
        "versions": {"python": platform.python_version(), "pandas": pd.__version__, "numpy": version("numpy")},
        "sha256_codi": {name: hashlib.sha256((base / name).read_bytes()).hexdigest() for name in code},
    }


def _read_invoices(path):
    if path is None:
        return None
    loaders = {".json": carregar_factures_json_estructurat, ".csv": carregar_factures_csv_estructurat}
    if path.suffix.lower() not in loaders:
        raise ValueError("Les factures s'han d'indicar com a JSON o CSV estructurat")
    invoices = loaders[path.suffix.lower()](path.read_bytes())
    if not {"servei", "companyia", "data_inici", "data_fi", "data_emissio", "unitat_consum"}.issubset(invoices):
        raise ValueError("El fitxer de factures ha de tenir l'esquema estructurat de diagnòstic")
    return invoices


def _read_movements(path):
    if path is None:
        return None
    if path.suffix.lower() != ".csv":
        raise ValueError("Els moviments s'han d'indicar com a CSV")
    movements = carregar_moviments_csv_estructurat(path.read_bytes())
    if not {"Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Import"}.issubset(movements):
        raise ValueError("El fitxer de moviments ha de tenir l'esquema original del CSV local")
    return movements


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("avaluar")
    run.add_argument("--factures", type=Path)
    run.add_argument("--moviments", type=Path)
    run.add_argument("--mas09", type=Path)
    run.add_argument("--origen-inici", default="2023-07-01")
    run.add_argument("--origen-fi", default="2026-02-01")
    run.add_argument("--horitzo", type=int, default=12)
    run.add_argument("--mode", choices=EXECUTION_MODES, default="complete")
    run.add_argument("--max-origens", type=int)
    run.add_argument("--segons", type=float)
    run.add_argument("--checkpoints", type=Path)
    run.add_argument("--repren")
    run.add_argument("--candidats-economics", action="store_true", help="avalua els candidats de desenvolupament T17")
    run.add_argument("--incertesa", action="store_true", help="calibra T09 amb moviments, sense recalcular la física")
    run.add_argument("--referencia-economica", type=Path, help="ZIP T16/T17 opcional per comprovar EXP-28 en T09")
    run.add_argument("--sortida", required=True, type=Path)
    predict = commands.add_parser("predir", help="previsió dels baselines econòmics en un origen")
    predict.add_argument("--moviments", required=True, type=Path)
    predict.add_argument("--factures", type=Path)
    predict.add_argument("--calibratge-t09", type=Path)
    predict.add_argument("--disponibilitat", type=Path)
    predict.add_argument("--origen", required=True)
    predict.add_argument("--horitzo", type=int, default=12)
    predict.add_argument("--politica", choices=("R0", "R1"), default="R1")
    predict.add_argument("--desenvolupament", action="store_true")
    predict.add_argument("--sortida", required=True, type=Path)
    reserve = commands.add_parser("avaluar-reserva", help="executa el protocol congelat de Serveis de T11.1")
    reserve.add_argument("--moviments", required=True, type=Path, help="CSV original per a entrenament as-of")
    reserve.add_argument("--reals", required=True, type=Path, help="CSV original separat per a puntuació")
    reserve.add_argument("--calibratge-t09", required=True, type=Path)
    reserve.add_argument("--sha256-exp36", required=True, help="SHA-256 del manifest validat de T10.1")
    reserve.add_argument("--cobertura", required=True, type=Path, help="JSON privat de cobertura")
    reserve.add_argument("--sortida", required=True, type=Path)
    gas = commands.add_parser("diagnosticar-gas")
    gas.add_argument("--pdf", type=Path, action="append", required=True)
    gas.add_argument("--emissions-manuals", type=Path)
    gas.add_argument("--sortida", required=True, type=Path)
    opts = parser.parse_args(argv)
    destination = _check_destination(opts.sortida)
    if opts.command == "diagnosticar-gas":
        inputs = [*opts.pdf, opts.emissions_manuals]
    elif opts.command == "predir":
        inputs = [opts.moviments, opts.factures, opts.calibratge_t09, opts.disponibilitat]
    elif opts.command == "avaluar-reserva":
        inputs = [opts.moviments, opts.reals, opts.calibratge_t09, opts.cobertura]
        if opts.moviments.resolve() == opts.reals.resolve():
            parser.error("L'entrenament i la puntuació requereixen CSV separats")
    else:
        inputs = [opts.factures, opts.moviments, opts.mas09, opts.referencia_economica]
    if any(source is not None and source.resolve() == destination for source in inputs):
        parser.error("El ZIP de sortida ha de tenir una ruta diferent de les fonts")
    if opts.command == "diagnosticar-gas":
        if len(opts.pdf) > 5:
            parser.error("Selecciona com a màxim les cinc factures del diagnòstic focal")
        if any(path.suffix.lower() != ".pdf" for path in opts.pdf):
            parser.error("El diagnòstic focal necessita fitxers PDF")
        known = json.loads(opts.emissions_manuals.read_text(encoding="utf-8-sig")) if opts.emissions_manuals else None
        tables = _diagnose_gas(opts.pdf, known)
        metadata = {"tasca": "FIN-B06-T16", "diagnostic": "gas", "tall_desenvolupament": TALL.date().isoformat()}
    elif opts.command == "predir":
        tables, metadata = _predir(opts)
    elif opts.command == "avaluar-reserva":
        tables, metadata = _avaluar_reserva(opts)
    else:
        if opts.incertesa and (not opts.moviments or opts.mas09 or opts.candidats_economics):
            parser.error("--incertesa requereix --moviments i admet --factures per al context contractual")
        if opts.referencia_economica and not opts.incertesa:
            parser.error("--referencia-economica requereix --incertesa")
        if opts.candidats_economics and not opts.moviments:
            parser.error("Els candidats econòmics necessiten --moviments")
        if opts.mas09 and not opts.factures:
            parser.error("MAS-09 necessita les factures per enllaçar plantilles")
        try:
            invoices = _read_invoices(opts.factures)
            movements = _read_movements(opts.moviments)
        except ValueError as exc:
            parser.error(str(exc))
        if opts.mas09 and opts.mas09.suffix.lower() != ".zip":
            parser.error("MAS-09 s'ha d'indicar com a ZIP")
        components = carregar_components_mas09_zip(opts.mas09.read_bytes()) if opts.mas09 else None
        origins = select_mode_origins(
            generar_origens_desenvolupament(opts.origen_inici, opts.origen_fi),
            mode=opts.mode, max_origins=opts.max_origens,
        )

        def display(event):
            if event["event"] == "experiment_started":
                print(f"experiment_id={event['experiment_id'] or 'sense_checkpoint'}", flush=True)
                return
            print(f"{event['scenario']} {event['origin'][:10]} {event['event']} "
                  f"({event['completed_units']}/{event['total_units']})", flush=True)

        tables, metadata = executar_avaluacio_operativa(
            factures=invoices, moviments=movements, components=components, origins=origins,
            horizon=opts.horitzo, mode=opts.mode, budget_seconds=opts.segons,
            checkpoint_root=opts.checkpoints, resume_id=opts.repren, progress_callback=display,
            candidats_economics=opts.candidats_economics, incertesa=opts.incertesa,
        )
        if opts.referencia_economica:
            metadata["incertesa"]["referencia_arxivada"] = _check_economic_reference(
                opts.referencia_economica, tables["EXP-28_detall_baseline"],
            )
    _write_zip(opts.sortida, tables, metadata)
    print(json.dumps(metadata, ensure_ascii=False), flush=True)
    return 2 if metadata.get("estat") == "partial" else 0


if __name__ == "__main__":
    raise SystemExit(main())
