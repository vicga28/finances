"""Benchmark sintètic del rolling-origin explicatiu; no llegeix dades locals.

Execució ràpida (un origen, un horitzó, un escenari):
    python -B benchmarks/benchmark_fin_b06_t15.py --profile

Els fixtures de base provenen dels helpers sintètics de test_* i s'escala el
nombre de files sense introduir dades personals ni escriure perfils al repo.
"""

from __future__ import annotations

import argparse
import ast
import cProfile
import io
import json
import pstats
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtesting_components_explicatius import executar_backtesting_components_energia_gas
from integracio_models_explicatius import construir_driver_provider_diagnostic
from test_backtesting_explicatiu import _invoices, _movements
from test_integracio_models_explicatius import _full_candidate_fixture
from backtesting_execution import ExecutionControl, execution_budget


def _sources(n_invoices: int, n_movements: int, n_components: int, schema: str):
    invoices = _invoices().iloc[:n_invoices].copy(deep=True).reset_index(drop=True)
    if invoices.empty:
        raise ValueError("El benchmark necessita almenys una factura sintètica")
    invoices["hash_pdf"] = [f"SYNTH-HASH-{index:04d}" for index in range(len(invoices))]

    movement_base = _movements()
    movement_parts = []
    repeat = 0
    while sum(len(part) for part in movement_parts) < n_movements:
        part = movement_base.copy(deep=True)
        part["Dia"] = ((pd.to_numeric(part["Dia"], errors="coerce").fillna(1) - 1 + repeat) % 28) + 1
        part["Import"] = pd.to_numeric(part["Import"], errors="coerce") + repeat * 0.003
        part["Obs"] = f"sintetic-{repeat:04d}"
        movement_parts.append(part)
        repeat += 1
    movements = pd.concat(movement_parts, ignore_index=True).iloc[:n_movements].copy(deep=True)

    _, electric_tempo, *_ = _full_candidate_fixture("Electricitat", "Tempo Happy")
    _, electric_pvpc, *_ = _full_candidate_fixture("Electricitat", "PVPC")
    _, gas_components, *_ = _full_candidate_fixture("Gas", "no_identificat", cadence_months=2)
    templates = {
        "Electricitat": [
            (str(group.iloc[0].get("regim_tarifari", "")), group.copy(deep=True))
            for frame in (electric_tempo, electric_pvpc)
            for _document, group in frame.groupby("document_id", sort=False)
        ],
        "Gas": [
            (str(group.iloc[0].get("regim_tarifari", "")), group.copy(deep=True))
            for _document, group in gas_components.groupby("document_id", sort=False)
        ],
    }
    rows: list[dict[str, Any]] = []

    for doc_index, invoice in enumerate(invoices.to_dict(orient="records")):
        service = str(invoice.get("servei", ""))
        company = str(invoice.get("companyia", ""))
        if service in templates:
            regime, source = templates[service][doc_index % len(templates[service])]
            req = str(source.iloc[0].get("components_obligatoris_contracte", "()"))
        else:
            source = pd.DataFrame([{
                "component": "component_informatiu", "valor_numeric": 1.0,
                "unitat": "EUR", "estat_extraccio": "extret", "rol_valor": "observacio",
                "nivell_agregacio": "component", "grup_agregacio": "base",
            }])
            req = "()"
            regime = "no_identificat"

        issue = pd.to_datetime(invoice.get("data_emissio"), errors="coerce")
        available = pd.to_datetime(invoice.get("data_disponibilitat"), errors="coerce")
        try:
            required_components = set(ast.literal_eval(req)) if req.strip() else set()
        except (SyntaxError, TypeError, ValueError):
            required_components = set()

        # 34 structured rows/document approximates the observed MAS-09 density.
        for component_index in range(34):
            template = source.iloc[component_index % len(source)].to_dict()
            component_name = str(template.get("component", "component_informatiu"))
            missing_required = doc_index % 7 == 0 and bool(required_components)
            if missing_required and component_name == sorted(required_components)[0]:
                continue
            template.update({
                "document_id": f"SYN-DOC-{doc_index:04d}",
                "hash_pdf": invoice["hash_pdf"],
                "factura_id": invoice.get("factura_id"),
                "servei": service,
                "companyia": company,
                "regim_tarifari": regime,
                "data_emissio": issue,
                "data_disponibilitat": available,
                "duplicat_exclos": False,
                "tram_id": f"SYN-TRAM-{doc_index:04d}-{component_index:02d}",
                "components_obligatoris_contracte": req,
                "components_condicionals_contracte": "('descompte',)" if doc_index % 5 == 0 and service in templates else "()",
                "estat_extraccio": "extret",
                "estat_valor": "disponible",
                "rol_valor": template.get("rol_valor", "component"),
                "nivell_agregacio": template.get("nivell_agregacio", "component"),
                "grup_agregacio": template.get("grup_agregacio", "base"),
            })
            rows.append(template)

    if len(rows) < n_components:
        originals = rows.copy()
        for index in range(len(rows), n_components):
            row = originals[index % len(originals)].copy()
            row["tram_id"] = f"SYN-FILL-{index:05d}"
            rows.append(row)
    components = pd.DataFrame(rows[:n_components])
    if schema == "legacy":
        components = components.drop(columns=[
            "components_obligatoris_contracte",
            "components_condicionals_contracte",
            "estat_valor",
        ], errors="ignore")
    return invoices, movements, components


def _run(args, invoices, movements, components):
    factory_seconds: list[float] = []
    call_seconds: dict[str, float] = {}

    def factory(delay: int):
        started = time.perf_counter()
        provider = construir_driver_provider_diagnostic(
            movements, components, retard_mesos_complets=delay,
            factures_raw_df=invoices,
        )
        factory_seconds.append(time.perf_counter() - started)

        def timed_provider(training, *, servei, **kwargs):
            key = f"{service_label(args)}:{servei}"
            t0 = time.perf_counter()
            try:
                return provider(training, servei=servei, **kwargs)
            finally:
                call_seconds[key] = call_seconds.get(key, 0.0) + time.perf_counter() - t0

        return timed_provider

    scenario = args.scenario
    policy, delay_token = scenario.rsplit("_R", 1)
    delay = int(delay_token)
    provider = factory(delay)
    origins = pd.date_range(args.first_origin, periods=args.origins, freq="MS")
    kwargs = dict(
        driver_provider=provider,
        dates_origen=origins,
        data_avaluacio=args.evaluation_date,
        politica_disponibilitat=policy,
        retard_mesos_complets=delay,
        horitzo_maxim=args.horizon,
        fi_mostra_desenvolupament=args.development_end,
    )
    def report_progress(event):
        execution_control.emit(
            event,
            duration_seconds=event.get("duration_seconds")
            if event.get("event") == "origin_completed" else None,
        )

    execution_control = ExecutionControl(
        mode=args.mode,
        budget_seconds=args.budget_seconds,
        total_units=args.origins,
        progress_callback=lambda event: print(
            json.dumps({
                "event": event.get("event"),
                "scenario": args.scenario,
                "origin": event.get("origin"),
                "completed_units": event.get("completed_units"),
                "total_units": event.get("total_units"),
                "elapsed_seconds": round(event.get("elapsed_seconds", 0), 3),
            }, ensure_ascii=False),
            file=sys.stderr, flush=True,
        ),
    )
    profiler = cProfile.Profile() if args.profile else None
    clock0, cpu0 = time.perf_counter(), time.process_time()
    if profiler:
        profiler.enable()
    result = executar_backtesting_components_energia_gas(
        invoices, movements, components,
        progress_callback=report_progress,
        stop_requested=execution_control.should_stop,
        **kwargs,
    )
    if profiler:
        profiler.disable()
    elapsed, cpu = time.perf_counter() - clock0, time.process_time() - cpu0

    profile_rows = []
    if profiler:
        stats = pstats.Stats(profiler, stream=io.StringIO()).strip_dirs().sort_stats("cumulative")
        for (filename, line, function), values in list(stats.stats.items()):
            cc, nc, tt, ct, _callers = values
            profile_rows.append({
                "function": f"{filename}:{line}:{function}",
                "calls_primitive": cc,
                "calls_total": nc,
                "self_seconds": round(tt, 6),
                "cumulative_seconds": round(ct, 6),
            })
        profile_rows.sort(key=lambda row: row["cumulative_seconds"], reverse=True)

    contract_counts = {
        "documents_with_profile": 0,
        "documents_missing_required_component": 0,
        "documents_with_indeterminate_conditionals": 0,
        "legacy_schema": args.schema == "legacy",
    }
    if "components_obligatoris_contracte" in components:
        for _document, group in components.groupby("document_id", sort=False):
            raw_required = group["components_obligatoris_contracte"].dropna()
            if raw_required.empty:
                continue
            try:
                required = set(ast.literal_eval(str(raw_required.iloc[0])))
            except (SyntaxError, TypeError, ValueError):
                required = set()
            if not required:
                continue
            contract_counts["documents_with_profile"] += 1
            available = set(group.loc[
                group.get("estat_extraccio", pd.Series(index=group.index, dtype="object")).eq("extret"),
                "component",
            ].dropna().astype(str))
            if not required.issubset(available):
                contract_counts["documents_missing_required_component"] += 1
            conditional = group.get(
                "components_condicionals_contracte", pd.Series(index=group.index, dtype="object")
            ).astype("string")
            if conditional.notna().any() and conditional.ne("()").any():
                contract_counts["documents_with_indeterminate_conditionals"] += 1
    else:
        contract_counts["documents_missing_contract_profile"] = int(
            components.get("document_id", pd.Series(dtype="object")).nunique()
        )

    return {
        "benchmark_id": "FIN-B06-T15-SYNTHETIC-V1",
        "schema": args.schema,
        "scenario": scenario,
        "mode": args.mode,
        "budget_seconds": execution_control.budget_seconds,
        "n_origins": len(origins),
        "horizon": args.horizon,
        "rows": {"invoices": len(invoices), "movements": len(movements), "components": len(components)},
        "elapsed_seconds": round(elapsed, 6),
        "cpu_seconds": round(cpu, 6),
        "rss_peak_mb": None,
        "provider_factory_seconds": [round(value, 6) for value in factory_seconds],
        "provider_seconds_by_service": {key: round(value, 6) for key, value in call_seconds.items()},
        "contract_fixture_counts": contract_counts,
        "counts": {
            "detail_rows": len(result.get("detall", pd.DataFrame())),
            "trace_rows": len(result.get("traçabilitat_candidat", pd.DataFrame())),
            "pure_predictions": int(result.get("detall", pd.DataFrame()).get(
                "estat_prediccio_candidat", pd.Series(dtype="object")
            ).eq("explicativa_completa").sum()),
        },
        "execution_status": result.get("execution_status"),
        "origins_completed": result.get("origenes_completats_aquesta_crida", 0),
        "origin_seconds": result.get("temps_per_origen_segons", []),
        "child_processes_spawned": 0,
        "profile_top_cumulative": profile_rows[:30],
    }


def service_label(args) -> str:
    return f"{args.scenario}/origin-{args.first_origin}"


def _sampled_peak_rss(run) -> float | None:
    try:
        import psutil
    except ImportError:
        return None
    process = psutil.Process()
    peak = [process.memory_info().rss]
    stop = threading.Event()

    def sample():
        while not stop.wait(0.1):
            try:
                peak[0] = max(peak[0], process.memory_info().rss)
            except psutil.Error:
                return

    thread = threading.Thread(target=sample, daemon=True)
    thread.start()
    try:
        run()
    finally:
        stop.set()
        thread.join(timeout=1)
    return round(peak[0] / (1024 * 1024), 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("rapid", "intermediate", "complete"), default="rapid")
    parser.add_argument("--budget-seconds", type=float)
    parser.add_argument("--schema", choices=("current", "legacy"), default="current")
    parser.add_argument("--scenario", choices=("acreditada_R0", "acreditada_R1", "emissio_aproximada_R0", "emissio_aproximada_R1"), default="emissio_aproximada_R1")
    parser.add_argument("--invoices", type=int, default=94)
    parser.add_argument("--movements", type=int, default=5137)
    parser.add_argument("--components", type=int, default=3243)
    parser.add_argument("--origins", type=int)
    parser.add_argument("--horizon", type=int)
    parser.add_argument("--first-origin", default="2025-01-01")
    parser.add_argument("--evaluation-date", default="2026-12-10")
    parser.add_argument("--development-end", default="2025-12-01")
    parser.add_argument("--profile", action="store_true")
    args = parser.parse_args()
    defaults = {
        "rapid": (1, 1),
        "intermediate": (4, 6),
        "complete": (24, 12),
    }
    default_origins, default_horizon = defaults[args.mode]
    args.origins = args.origins if args.origins is not None else default_origins
    args.horizon = args.horizon if args.horizon is not None else default_horizon
    args.budget_seconds = execution_budget(args.mode, args.budget_seconds)
    if args.profile and (args.origins != 1 or args.horizon != 1):
        parser.error("--profile només s'admet amb un origen i horitzó 1 per controlar el sobrecost")
    if min(args.invoices, args.movements, args.components, args.origins, args.horizon) < 1:
        parser.error("tots els volums, orígens i horitzons han de ser positius")
    started = time.perf_counter()
    invoices, movements, components = _sources(
        args.invoices, args.movements, args.components, args.schema,
    )
    build_seconds = time.perf_counter() - started
    def run():
        if not args.profile:
            return _run(args, invoices, movements, components)
        ordinary_args = argparse.Namespace(**vars(args))
        ordinary_args.profile = False
        ordinary = _run(ordinary_args, invoices, movements, components)
        remaining_budget = args.budget_seconds - ordinary["elapsed_seconds"]
        report = dict(ordinary)
        report["ordinary_elapsed_seconds"] = ordinary["elapsed_seconds"]
        report["profile_run_skipped_budget_seconds"] = None
        if remaining_budget <= 0:
            report["profile_run_skipped_budget_seconds"] = remaining_budget
            report["profiler_overhead_included"] = False
            return report
        profile_args = argparse.Namespace(**vars(args))
        profile_args.budget_seconds = remaining_budget
        profile_args.profile = True
        profiled = _run(profile_args, invoices, movements, components)
        report["profiled_elapsed_seconds"] = profiled["elapsed_seconds"]
        report["profiler_overhead_ratio"] = (
            profiled["elapsed_seconds"] / ordinary["elapsed_seconds"]
            if ordinary["elapsed_seconds"] > 0 else None
        )
        report["profile_top_cumulative"] = profiled["profile_top_cumulative"]
        report["profiler_overhead_included"] = True
        report["profile_budget_exceeded"] = profiled["elapsed_seconds"] > remaining_budget
        report["total_wall_seconds_including_profile"] = (
            ordinary["elapsed_seconds"] + profiled["elapsed_seconds"]
        )
        report["total_cpu_seconds_including_profile"] = (
            ordinary["cpu_seconds"] + profiled["cpu_seconds"]
        )
        return report
    holder: dict[str, Any] = {}
    output = _sampled_peak_rss(lambda: holder.update(result=run()))
    report = holder["result"]
    report["build_seconds"] = round(build_seconds, 6)
    report["rss_peak_mb"] = output
    total_wall = report.get("total_wall_seconds_including_profile", report["elapsed_seconds"])
    report["budget_exceeded"] = total_wall > report["budget_seconds"]
    if args.profile:
        report["profiler_overhead_included"] = True
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str), flush=True)


if __name__ == "__main__":
    main()
