"""Control d'execució i checkpoints locals per als backtests explicatius.

El format és JSON tipat, sense pickle. La persistència només s'activa quan
qui crida proporciona explícitament un directori fora del repositori.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any, Mapping

import numpy as np
import pandas as pd

CHECKPOINT_SCHEMA_VERSION = 1
DEFAULT_MAX_CHECKPOINT_BYTES = 512 * 1024 * 1024
MIN_FREE_BYTES_FOR_CHECKPOINT = 15 * 1024 * 1024 * 1024
EXECUTION_MODES = {
    "rapid": {"default_budget_seconds": 120, "maximum_budget_seconds": 120},
    "intermediate": {"default_budget_seconds": 900, "maximum_budget_seconds": 900},
    "complete": {"default_budget_seconds": 1800, "maximum_budget_seconds": None},
}


def new_experiment_id() -> str:
    return f"fin-b06-{uuid.uuid4().hex[:16]}"


def default_checkpoint_root() -> Path:
    """Ubicació local proposada; no crea el directori fins que es desa."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "finances-codex" / "backtesting_checkpoints"


def select_mode_origins(origins, *, mode: str, max_origins: int | None = None) -> list[pd.Timestamp]:
    """Mostreig determinista d'orígens; només redueix l'abast, mai el tall as-of."""
    if mode not in EXECUTION_MODES:
        raise ValueError("mode d'execució desconegut")
    ordered = sorted({pd.Timestamp(value) for value in origins})
    if not ordered:
        raise ValueError("cal almenys un origen")
    limit = 1 if mode == "rapid" and max_origins is None else max_origins
    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
        raise ValueError("max_origins ha de ser un enter positiu")
    if limit is None or limit >= len(ordered):
        return ordered
    if limit == 1:
        return [ordered[(len(ordered) - 1) // 2]]
    positions = np.linspace(0, len(ordered) - 1, num=limit, dtype=int)
    return [ordered[index] for index in dict.fromkeys(positions.tolist())]


def execution_budget(mode: str, budget_seconds: float | None = None) -> float:
    """Valida els pressupostos provisionals del mode seleccionat."""
    if mode not in EXECUTION_MODES:
        raise ValueError("mode d'execució desconegut")
    limits = EXECUTION_MODES[mode]
    budget = limits["default_budget_seconds"] if budget_seconds is None else budget_seconds
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or not math.isfinite(float(budget)) or budget <= 0:
        raise ValueError("el pressupost temporal ha de ser positiu i finit")
    maximum = limits["maximum_budget_seconds"]
    if maximum is not None and budget > maximum:
        raise ValueError("el pressupost excedeix el màxim provisional del mode")
    return float(budget)


def _encode(value: Any) -> Any:
    if value is pd.NA:
        return {"$type": "pd.NA"}
    if value is pd.NaT:
        return {"$type": "pd.NaT"}
    if isinstance(value, pd.Timestamp):
        return {"$type": "timestamp", "value": value.isoformat()}
    if isinstance(value, pd.Period):
        return {"$type": "period", "value": str(value), "freq": value.freqstr}
    if isinstance(value, np.datetime64):
        return {"$type": "timestamp", "value": pd.Timestamp(value).isoformat()}
    if isinstance(value, datetime):
        return {"$type": "datetime", "value": value.isoformat()}
    if isinstance(value, date):
        return {"$type": "date", "value": value.isoformat()}
    if isinstance(value, Decimal):
        return {"$type": "decimal", "value": str(value)}
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        if math.isnan(number):
            return {"$type": "float", "value": "nan"}
        if math.isinf(number):
            return {"$type": "float", "value": "inf" if number > 0 else "-inf"}
        return number
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, bytes):
        return {"$type": "bytes", "value": base64.b64encode(value).decode("ascii")}
    if isinstance(value, tuple):
        return {"$type": "tuple", "items": [_encode(item) for item in value]}
    if isinstance(value, list):
        return [_encode(item) for item in value]
    if isinstance(value, set):
        return {"$type": "set", "items": [_encode(item) for item in sorted(value, key=repr)]}
    if isinstance(value, Mapping):
        return {str(key): _encode(item) for key, item in value.items()}
    raise TypeError(f"valor no compatible amb el checkpoint: {type(value).__name__}")


def _decode(value: Any) -> Any:
    if isinstance(value, list):
        return [_decode(item) for item in value]
    if not isinstance(value, dict):
        return value
    kind = value.get("$type")
    if kind == "pd.NA":
        return pd.NA
    if kind == "pd.NaT":
        return pd.NaT
    if kind == "timestamp":
        return pd.Timestamp(value["value"])
    if kind == "datetime":
        return datetime.fromisoformat(value["value"])
    if kind == "date":
        return date.fromisoformat(value["value"])
    if kind == "period":
        return pd.Period(value["value"], freq=value["freq"])
    if kind == "decimal":
        return Decimal(value["value"])
    if kind == "float":
        return float(value["value"])
    if kind == "bytes":
        return base64.b64decode(value["value"].encode("ascii"))
    if kind == "tuple":
        return tuple(_decode(item) for item in value["items"])
    if kind == "set":
        return set(_decode(item) for item in value["items"])
    return {key: _decode(item) for key, item in value.items()}


def _canonical_json(value: Any) -> bytes:
    return json.dumps(_encode(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def dataframe_fingerprint(frame: pd.DataFrame) -> str:
    """Empremta de contingut, índex, columnes i dtypes sense persistir dades."""
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("les fonts del backtest han de ser DataFrames")
    digest = hashlib.sha256()
    digest.update(_canonical_json({
        "columns": list(frame.columns),
        "dtypes": [str(dtype) for dtype in frame.dtypes],
        "index_name": frame.index.name,
        "index_type": type(frame.index).__name__,
        "shape": frame.shape,
        "pandas_version": pd.__version__,
    }))
    try:
        hashed = pd.util.hash_pandas_object(frame, index=True, categorize=True)
        digest.update(hashed.to_numpy(dtype="uint64").tobytes())
    except (TypeError, ValueError):
        digest.update(_canonical_json([
            [_encode(value) for value in row]
            for row in frame.to_numpy(dtype=object).tolist()
        ]))
        digest.update(_canonical_json([_encode(value) for value in frame.index.tolist()]))
    return digest.hexdigest()


def build_execution_identity(
    sources: Mapping[str, pd.DataFrame], *, parameters: Mapping[str, Any],
    code_files: Mapping[str, str | Path],
) -> dict[str, Any]:
    """Crea un manifest d'identitat amb empremtes, mai amb les fonts en clar."""
    source_hashes = {name: dataframe_fingerprint(frame) for name, frame in sorted(sources.items())}
    code_hashes: dict[str, str] = {}
    for label, path in sorted(code_files.items()):
        source = Path(path)
        code_hashes[label] = hashlib.sha256(source.read_bytes()).hexdigest()
    return {
        "schema_version": CHECKPOINT_SCHEMA_VERSION,
        "python_version": f"{os.sys.version_info.major}.{os.sys.version_info.minor}",
        "numpy_version": np.__version__,
        "pandas_version": pd.__version__,
        "source_fingerprints": source_hashes,
        "code_fingerprints": code_hashes,
        "parameters": dict(parameters),
    }


class ExecutionControl:
    """Control seqüencial amb pressupost, cancel·lació i ETA conservadora."""

    def __init__(
        self, *, mode: str, budget_seconds: float | None = None,
        cancellation_event: threading.Event | None = None,
        progress_callback=None, total_units: int = 0,
        prior_durations: list[float] | None = None,
    ):
        self.mode = mode
        self.budget_seconds = execution_budget(mode, budget_seconds)
        self.started = time.monotonic()
        self.cancellation_event = cancellation_event or threading.Event()
        self.progress_callback = progress_callback
        self.total_units = max(0, int(total_units))
        self.completed_units = len(prior_durations or [])
        self.durations = [float(item) for item in (prior_durations or []) if item >= 0]
        self.stop_reason: str | None = None

    @property
    def elapsed_seconds(self) -> float:
        return max(0.0, time.monotonic() - self.started)

    def should_stop(self) -> bool:
        if self.cancellation_event.is_set():
            self.stop_reason = "cancelled"
        elif self.elapsed_seconds >= self.budget_seconds:
            self.stop_reason = "time_budget_reached"
        return self.stop_reason is not None

    def emit(self, event: Mapping[str, Any], *, duration_seconds: float | None = None) -> None:
        if duration_seconds is not None:
            self.durations.append(max(0.0, float(duration_seconds)))
            self.completed_units += 1
        estimate = None
        if len(self.durations) >= 3 and self.completed_units < self.total_units:
            estimate = median(self.durations) * (self.total_units - self.completed_units)
        payload = {
            **dict(event),
            "mode": self.mode,
            "elapsed_seconds": self.elapsed_seconds,
            "budget_seconds": self.budget_seconds,
            "completed_units": self.completed_units,
            "total_units": self.total_units,
            "estimated_remaining_seconds": estimate,
            "stop_reason": self.stop_reason,
        }
        if self.progress_callback is not None:
            self.progress_callback(payload)


def _process_seconds():
    try:
        return time.process_time()
    except (AttributeError, OSError, NotImplementedError):
        return None


class ExecutionTrace:
    """Mesura una sessió i els escenaris seqüencials, incloses les aturades."""

    def __init__(self):
        self.started_utc = datetime.now(timezone.utc).isoformat()
        self.wall = time.monotonic()
        self.cpu = _process_seconds()
        self.active = None
        self.scenarios = {}

    @staticmethod
    def _elapsed(wall, cpu):
        end_cpu = _process_seconds()
        return {
            "wall_seconds": time.monotonic() - wall,
            "process_cpu_seconds": end_cpu - cpu if cpu is not None and end_cpu is not None else None,
        }

    def scenario(self, name):
        if self.active is not None:
            previous, wall, cpu = self.active
            self.scenarios[previous] = self._elapsed(wall, cpu)
        self.active = (name, time.monotonic(), _process_seconds()) if name is not None else None

    def finish(self):
        self.scenario(None)
        return {
            "started_utc": self.started_utc,
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            **self._elapsed(self.wall, self.cpu),
            "scenarios": self.scenarios,
        }


def execution_metadata(
    *, identity, experiment_id, trace, store, resume, origins, complete, configuration,
):
    """Extreu només metadades públiques del registre de checkpoint."""
    snapshot = store.snapshot() if store else {}
    previous = snapshot.get("execution_sessions", [])
    session = trace.finish()

    def observed_total(field):
        values = [item.get(field) for item in previous]
        if resume and not values:
            return None
        return sum(values) if all(value is not None for value in values) else None

    return {
        "experiment_id": experiment_id,
        "code_sha256": hashlib.sha256(_canonical_json({
            "files": identity["code_fingerprints"],
            "provider": identity["parameters"].get("factory_source_sha256"),
        })).hexdigest(),
        "sources": sorted(identity["source_fingerprints"]),
        "origin_interval": {"from": min(origins, default=None), "to": max(origins, default=None)},
        "origins_planned": len(origins),
        "origins_completed_all_scenarios": sum(
            all(origin in completed for completed in complete.values()) for origin in origins
        ),
        "scenario_origins_planned": len(origins) * len(complete),
        "scenario_origins_completed": sum(map(len, complete.values())),
        "origins_completed_by_scenario": {key: len(value) for key, value in complete.items()},
        **configuration,
        "checkpoint": {"enabled": store is not None, "resumed": bool(resume)},
        "current_session": session,
        "prior_sessions": {
            "measured_count": len(previous),
            "wall_seconds_measured": observed_total("wall_seconds"),
            "process_cpu_seconds_measured": observed_total("process_cpu_seconds"),
            "may_omit_unfinished_sessions": bool(resume),
            "sessions": previous,
        },
    }


class CheckpointStore:
    """Checkpoint atòmic, validat i acotat; requereix un directori explícit."""

    def __init__(
        self, root: str | Path, experiment_id: str, *,
        max_bytes: int = DEFAULT_MAX_CHECKPOINT_BYTES,
        minimum_free_bytes: int = MIN_FREE_BYTES_FOR_CHECKPOINT,
        repository_root: str | Path | None = None,
    ):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", experiment_id):
            raise ValueError("identificador d'experiment invàlid")
        if max_bytes <= 0 or minimum_free_bytes < 0:
            raise ValueError("límits d'emmagatzematge invàlids")
        self.root = Path(root).expanduser().resolve()
        self.directory = self.root / experiment_id
        repo = Path(repository_root or Path(__file__).resolve().parent).resolve()
        try:
            self.root.relative_to(repo)
        except ValueError:
            pass
        else:
            raise ValueError("els checkpoints han d'estar fora del repositori")
        self.max_bytes = int(max_bytes)
        self.minimum_free_bytes = int(minimum_free_bytes)
        self.manifest_path = self.directory / "manifest.json"
        self._manifest: dict[str, Any] | None = None

    def _atomic_bytes(self, path: Path, content: bytes) -> None:
        anchor = self.root
        while not anchor.exists() and anchor != anchor.parent:
            anchor = anchor.parent
        volume_root = self.root.anchor or str(anchor)
        if shutil.disk_usage(volume_root).free < self.minimum_free_bytes:
            raise OSError("espai lliure inferior al llindar de checkpoint")
        path.parent.mkdir(parents=True, exist_ok=True)
        current_bytes = sum(
            item.stat().st_size for item in self.directory.rglob("*") if item.is_file()
        )
        if current_bytes + len(content) > self.max_bytes:
            raise OSError("s'ha assolit el límit d'emmagatzematge del checkpoint")
        fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    def _write_manifest(self) -> None:
        assert self._manifest is not None
        raw = json.dumps(self._manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        self._atomic_bytes(self.manifest_path, raw)

    def initialize(
        self, *, identity: Mapping[str, Any], scenarios: list[str],
        origins: list[str], resume: bool = False,
    ) -> None:
        identity_payload = json.loads(_canonical_json(dict(identity)))
        identity_hash = hashlib.sha256(json.dumps(
            identity_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")).hexdigest()
        expected = {"scenarios": list(scenarios), "origins": list(origins)}
        if self.manifest_path.exists():
            if not resume:
                raise FileExistsError("l'experiment ja té checkpoint; cal demanar-ne la represa")
            existing = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            if existing.get("schema_version") != CHECKPOINT_SCHEMA_VERSION:
                raise ValueError("versió d'esquema de checkpoint incompatible")
            if existing.get("identity_hash") != identity_hash or existing.get("expected") != expected:
                raise ValueError("checkpoint incompatible amb fonts, codi, paràmetres o calendari")
            self._manifest = existing
            self._validate_entries()
            return
        if resume:
            raise FileNotFoundError("no existeix cap checkpoint per reprendre")
        self._manifest = {
            "schema_version": CHECKPOINT_SCHEMA_VERSION,
            "identity_hash": identity_hash,
            "identity": identity_payload,
            "expected": expected,
            "completed": {},
            "state": "partial",
            "created_utc": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        }
        self._write_manifest()

    def _validate_entries(self) -> None:
        assert self._manifest is not None
        root = self.directory.resolve()
        for scenario, origins in self._manifest.get("completed", {}).items():
            for origin, entry in origins.items():
                relative = Path(entry.get("file", ""))
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("ruta de resultat no vàlida al manifest")
                if (
                    scenario not in self._manifest["expected"]["scenarios"]
                    or origin not in self._manifest["expected"]["origins"]
                    or relative != Path(scenario) / f"{hashlib.sha256(origin.encode('utf-8')).hexdigest()}.json"
                ):
                    raise ValueError("ruta o clau d'origen del checkpoint inconsistent")
                path = (self.directory / relative).resolve()
                try:
                    path.relative_to(root)
                except ValueError as exc:
                    raise ValueError("ruta de resultat fora del checkpoint") from exc
                raw = path.read_bytes()
                if len(raw) != entry.get("bytes") or hashlib.sha256(raw).hexdigest() != entry.get("sha256"):
                    raise ValueError(f"integritat del checkpoint incorrecta per {scenario}/{origin}")
                decoded = _decode(json.loads(raw.decode("utf-8")))
                if decoded.get("scenario") != scenario or decoded.get("origin") != origin:
                    raise ValueError("identificadors d'origen del checkpoint inconsistents")

    def completed_origins(self, scenario: str) -> set[str]:
        assert self._manifest is not None
        return set(self._manifest.get("completed", {}).get(scenario, {}))

    def prior_durations(self) -> list[float]:
        assert self._manifest is not None
        entries = [
            entry.get("duration_seconds") for scenario in self._manifest.get("completed", {}).values()
            for entry in scenario.values()
            if isinstance(entry.get("duration_seconds"), (int, float))
        ]
        return [float(value) for value in entries]

    def load_scenario(self, scenario: str) -> dict[str, list[dict[str, Any]]]:
        assert self._manifest is not None
        completed = self._manifest.get("completed", {}).get(scenario, {})
        origins = self._manifest["expected"]["origins"]
        tables: dict[str, list[dict[str, Any]]] = {}
        for origin in origins:
            entry = completed.get(origin)
            if entry is None:
                continue
            decoded = _decode(json.loads((self.directory / entry["file"]).read_text(encoding="utf-8")))
            for table, rows in decoded.get("tables", {}).items():
                tables.setdefault(table, []).extend(rows)
        return tables

    def save_origin(
        self, scenario: str, origin: str, tables: Mapping[str, list[dict[str, Any]]],
        *, duration_seconds: float,
    ) -> None:
        assert self._manifest is not None
        if scenario not in self._manifest["expected"]["scenarios"] or origin not in self._manifest["expected"]["origins"]:
            raise ValueError("escenari o origen fora del manifest")
        if origin in self._manifest["completed"].get(scenario, {}):
            raise ValueError("l'origen ja és complet al checkpoint")
        payload = _canonical_json({
            "scenario": scenario, "origin": origin,
            "duration_seconds": float(duration_seconds),
            "tables": dict(tables),
        })
        origin_digest = hashlib.sha256(origin.encode("utf-8")).hexdigest()
        relative = Path(scenario) / f"{origin_digest}.json"
        path = self.directory / relative
        self._atomic_bytes(path, payload)
        self._manifest.setdefault("completed", {}).setdefault(scenario, {})[origin] = {
            "file": relative.as_posix(),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "bytes": len(payload),
            "duration_seconds": float(duration_seconds),
        }
        self._write_manifest()

    def set_state(self, state: str, *, execution_session=None) -> None:
        if state not in {"partial", "complete", "cancelled", "time_budget_reached"}:
            raise ValueError("estat de checkpoint invàlid")
        assert self._manifest is not None
        expected = self._manifest["expected"]
        all_done = all(
            set(self.completed_origins(scenario)) == set(expected["origins"])
            for scenario in expected["scenarios"]
        )
        self._manifest["state"] = "complete" if all_done and state == "complete" else state
        if execution_session is not None:
            self._manifest.setdefault("execution_sessions", []).append(execution_session)
        self._manifest["updated_utc"] = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
        self._write_manifest()

    def snapshot(self) -> dict[str, Any]:
        assert self._manifest is not None
        return json.loads(json.dumps(self._manifest, ensure_ascii=False))
