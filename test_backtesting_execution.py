import json
import threading
import tempfile
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO

import pandas as pd
import pytest

import backtesting_components_explicatius as components
from backtesting_execution import (
    CheckpointStore,
    ExecutionControl,
    execution_budget,
    select_mode_origins,
)


@pytest.fixture
def task_tmpdir():
    with tempfile.TemporaryDirectory(
        prefix=".fin-b06-t15-test-", dir=Path(__file__).parent
    ) as directory:
        yield Path(directory)


def _identity():
    return {
        "schema_version": 1,
        "source_fingerprints": {"synthetic": "hash-a"},
        "code_fingerprints": {"engine.py": "hash-b"},
        "parameters": {"development_cutoff": "2025-12-01"},
    }


def test_execution_modes_budget_and_representative_origins():
    assert execution_budget("rapid") == 120
    assert execution_budget("intermediate") == 900
    assert execution_budget("complete") == 1800
    assert execution_budget("complete", 2400) == 2400
    with pytest.raises(ValueError):
        execution_budget("rapid", 121)
    with pytest.raises(ValueError):
        execution_budget("intermediate", 901)
    origins = pd.date_range("2024-01-15", periods=12, freq="MS")
    assert select_mode_origins(origins, mode="rapid") == [origins[5]]
    assert select_mode_origins(origins, mode="intermediate", max_origins=3) == [
        origins[0], origins[5], origins[-1],
    ]


def test_dataframe_fingerprint_is_stable_and_content_sensitive():
    from backtesting_execution import dataframe_fingerprint

    frame = pd.DataFrame({"origin": [pd.Timestamp("2025-01-01"), pd.NaT], "amount": [1.25, -2.0]})
    same = frame.copy(deep=True)
    changed = frame.copy(deep=True)
    changed.loc[0, "amount"] = 1.26

    assert dataframe_fingerprint(frame) == dataframe_fingerprint(same)
    assert dataframe_fingerprint(frame) != dataframe_fingerprint(changed)


def test_checkpoint_roundtrip_validates_manifest_and_preserves_typed_values(task_tmpdir):
    root = task_tmpdir / "experiments"
    first = CheckpointStore(
        root, "synthetic-run", minimum_free_bytes=0, repository_root=task_tmpdir / "fake-repo",
    )
    first.initialize(identity=_identity(), scenarios=["acreditada_R0"], origins=["2025-01-01"])
    first.save_origin(
        "acreditada_R0", "2025-01-01",
        {"detall": [{
            "data_origen": pd.Timestamp("2025-01-01"),
            "data_absent": pd.NaT,
            "import": -1.25,
            "valor_absent": pd.NA,
            "nested": {"pair": (1, "x")},
        }]},
        duration_seconds=2.5,
    )
    first.set_state("complete")

    resumed = CheckpointStore(
        root, "synthetic-run", minimum_free_bytes=0, repository_root=task_tmpdir / "fake-repo",
    )
    resumed.initialize(
        identity=_identity(), scenarios=["acreditada_R0"],
        origins=["2025-01-01"], resume=True,
    )
    row = resumed.load_scenario("acreditada_R0")["detall"][0]
    assert row["data_origen"] == pd.Timestamp("2025-01-01")
    assert row["data_absent"] is pd.NaT
    assert row["import"] == -1.25
    assert row["valor_absent"] is pd.NA
    assert row["nested"] == {"pair": (1, "x")}
    assert resumed.completed_origins("acreditada_R0") == {"2025-01-01"}
    assert resumed.prior_durations() == [2.5]

    with pytest.raises(ValueError, match="incompatible"):
        resumed.initialize(
            identity={**_identity(), "source_fingerprints": {"synthetic": "changed"}},
            scenarios=["acreditada_R0"], origins=["2025-01-01"], resume=True,
        )

    manifest_path = root / "synthetic-run" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    result_path = root / "synthetic-run" / manifest["completed"]["acreditada_R0"]["2025-01-01"]["file"]
    result_path.write_bytes(result_path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="integritat"):
        CheckpointStore(
            root, "synthetic-run", minimum_free_bytes=0, repository_root=task_tmpdir / "fake-repo",
        ).initialize(
            identity=_identity(), scenarios=["acreditada_R0"],
            origins=["2025-01-01"], resume=True,
        )


def test_checkpoint_storage_is_bounded_and_outside_repository(task_tmpdir, monkeypatch):
    import backtesting_execution as execution

    with pytest.raises(ValueError, match="fora del repositori"):
        CheckpointStore(
            Path(__file__).parent / ".local-test-checkpoint", "bad",
            minimum_free_bytes=0, repository_root=Path(__file__).parent,
        )
    store = CheckpointStore(
        task_tmpdir / "small", "bounded", max_bytes=8,
        minimum_free_bytes=0, repository_root=task_tmpdir / "fake-repo",
    )
    with pytest.raises(OSError, match="límit d'emmagatzematge"):
        store.initialize(identity=_identity(), scenarios=["s"], origins=["2025-01-01"])

    constrained = CheckpointStore(
        task_tmpdir / "low-space", "low-space",
        minimum_free_bytes=1, repository_root=task_tmpdir / "fake-repo",
    )
    monkeypatch.setattr(execution.shutil, "disk_usage", lambda _path: type("Usage", (), {"free": 0})())
    with pytest.raises(OSError, match="espai lliure"):
        constrained.initialize(identity=_identity(), scenarios=["s"], origins=["2025-01-01"])
    assert not constrained.directory.exists()


def test_eta_is_withheld_until_three_observed_units():
    events = []
    control = ExecutionControl(
        mode="rapid", total_units=5, progress_callback=events.append,
    )
    control.emit({"event": "completed"}, duration_seconds=2)
    control.emit({"event": "completed"}, duration_seconds=4)
    assert events[-1]["estimated_remaining_seconds"] is None
    control.emit({"event": "completed"}, duration_seconds=3)
    assert events[-1]["estimated_remaining_seconds"] == 6


def test_four_scenario_checkpoint_cancel_resume_and_explicit_partial_export(task_tmpdir, monkeypatch):
    source = pd.DataFrame({"synthetic": ["not persisted in plaintext"]})
    cancel = threading.Event()
    run_calls = []

    def run_one(_invoices, _movements, _components, *, dates_origen,
                politica_disponibilitat, retard_mesos_complets,
                progress_callback=None, stop_requested=None,
                initial_partial_rows=None, completed_origin_keys=(), **_kwargs):
        scenario = f"{politica_disponibilitat}_R{retard_mesos_complets}"
        run_calls.append(scenario)
        rows = list((initial_partial_rows or {}).get("detall", []))
        completed = set(completed_origin_keys)
        for index, value in enumerate(dates_origen, start=1):
            origin = pd.Timestamp(value)
            key = origin.isoformat()
            if key in completed:
                continue
            if stop_requested and stop_requested():
                break
            if progress_callback:
                progress_callback({"event": "origin_started", "origin": key,
                                   "origin_index": index, "origin_count": len(dates_origen)})
            row = {"servei": "Gas", "data_origen": origin, "escenari": scenario}
            rows.append(row)
            completed.add(key)
            if progress_callback:
                progress_callback({
                    "event": "origin_completed", "origin": key,
                    "origin_index": index, "origin_count": len(dates_origen),
                    "duration_seconds": 0.1, "tables": {"detall": [row]},
                })
        return {
            "detall": pd.DataFrame(rows),
            "execution_status": "complete" if len(completed) == len(dates_origen) else "partial",
            "origenes_completados": sorted(completed),
            "origenes_totals": len(dates_origen),
        }

    monkeypatch.setattr(components, "executar_backtesting_components_energia_gas", run_one)
    monkeypatch.setattr(components, "_finalize_component_result", lambda result: result)
    original_store_class = components.CheckpointStore

    class InWorkspaceTestStore(original_store_class):
        def __init__(self, root, experiment_id, **kwargs):
            super().__init__(
                root, experiment_id, minimum_free_bytes=0,
                repository_root=task_tmpdir / "fake-repo",
            )

    monkeypatch.setattr(components, "CheckpointStore", InWorkspaceTestStore)

    def provider_factory(_delay):
        return lambda *_args, **_kwargs: {}

    def request_cancel(event):
        if event.get("event") == "origin_completed" and event.get("scenario") == "acreditada_R0":
            cancel.set()

    common = dict(
        factures_raw_df=source,
        moviments_df=pd.DataFrame({"mov": [1]}),
        components_df=pd.DataFrame({"component": ["synthetic"]}),
        driver_provider_factory=provider_factory,
        dates_origen=["2025-01-01"], data_avaluacio="2026-02-28",
        mode="rapid", checkpoint_root=task_tmpdir / "outside-repo",
        experiment_id="resume-test", progress_callback=request_cancel,
        cancellation_event=cancel,
    )
    first = components.executar_quatre_configuracions_components(**common)
    assert first["acreditada_R0"]["execution_status"] == "complete"
    assert first["acreditada_R1"]["execution_status"] == "not_started"
    assert cancel.is_set()
    assert Path(first["acreditada_R0"]["checkpoint_directory"]).exists()
    manifest_text = (Path(first["acreditada_R0"]["checkpoint_directory"]) / "manifest.json").read_text(
        encoding="utf-8"
    )
    assert "not persisted in plaintext" not in manifest_text
    with pytest.raises(ValueError, match="incomplets"):
        components.exportar_quatre_configuracions_zip(first)
    with ZipFile(BytesIO(components.exportar_quatre_configuracions_zip(first, include_partial=True))) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["estat_execucio"] == "partial"
        assert str(task_tmpdir.name) not in json.dumps(manifest)
        assert "not persisted in plaintext" not in json.dumps(manifest)
    execution = manifest["execution"]
    assert execution["experiment_id"] == "resume-test"
    assert len(execution["code_sha256"]) == 64
    assert execution["sources"] == ["components", "factures", "moviments"]
    assert execution["origins_planned"] == 1
    assert execution["scenario_origins_completed"] == 1
    assert execution["budget_seconds"] == 120
    assert execution["origin_interval"] == {"from": "2025-01-01T00:00:00", "to": "2025-01-01T00:00:00"}
    assert execution["development_cutoff"] == "2026-02-28"
    assert set(execution["current_session"]["scenarios"]) == {"acreditada_R0"}

    cancel.clear()
    resumed = components.executar_quatre_configuracions_components(
        **{**common, "progress_callback": None, "cancellation_event": cancel, "resume": True}
    )
    assert all(result["execution_status"] == "complete" for result in resumed.values())
    assert len(run_calls) == 4
    with ZipFile(BytesIO(components.exportar_quatre_configuracions_zip(resumed))) as archive:
        final = json.loads(archive.read("manifest.json"))["execution"]
    assert final["checkpoint"] == {"enabled": True, "resumed": True}
    assert final["prior_sessions"]["wall_seconds_measured"] == execution["current_session"]["wall_seconds"]
    assert final["prior_sessions"]["process_cpu_seconds_measured"] == execution["current_session"]["process_cpu_seconds"]
    assert "acreditada_R0" not in final["current_session"]["scenarios"]
    assert final["origins_completed_all_scenarios"] == 1
    store = CheckpointStore(
        task_tmpdir / "outside-repo", "resume-test", minimum_free_bytes=0,
        repository_root=task_tmpdir / "fake-repo",
    )
    saved_manifest = json.loads(
        (task_tmpdir / "outside-repo" / "resume-test" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    store.initialize(
        identity=saved_manifest["identity"],
        scenarios=["acreditada_R0", "acreditada_R1", "emissio_aproximada_R0", "emissio_aproximada_R1"],
        origins=["2025-01-01T00:00:00"], resume=True,
    )
    assert store.snapshot()["state"] == "complete"


def test_missing_cpu_measurement_remains_null(monkeypatch):
    import backtesting_execution as execution

    def unavailable():
        raise NotImplementedError

    monkeypatch.setattr(execution.time, "process_time", unavailable)
    trace = execution.ExecutionTrace()
    trace.scenario("synthetic")
    session = trace.finish()
    assert session["started_utc"] <= session["finished_utc"]
    assert session["wall_seconds"] >= 0
    assert session["process_cpu_seconds"] is None
    assert session["scenarios"]["synthetic"]["process_cpu_seconds"] is None


def test_legacy_orchestration_rejects_uncontrolled_progress_callback():
    with pytest.raises(ValueError, match="cal indicar un mode"):
        components.executar_quatre_configuracions_components(
            pd.DataFrame(), pd.DataFrame(), pd.DataFrame(),
            driver_provider_factory=lambda _delay: lambda *_args, **_kwargs: {},
            dates_origen=["2025-01-01"], data_avaluacio="2026-02-28",
            progress_callback=lambda _event: None,
        )
