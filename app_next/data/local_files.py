"""Lectures explícites, locals i sense efectes externs per al prototip."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from io import BytesIO

import pandas as pd

from app_next.data.contracts import FinanceDataSnapshot
from app_next.data.csv_imports import SCHEMAS, integer_component, parse_source
from models_explicatius import carregar_factures_csv_estructurat


SCHEMA_VERSION = "finance-local-v1"


def fingerprint_local_files(movements_csv: bytes, invoices_csv: bytes | None = None) -> str:
    """Empremta estable del contingut per invalidar resultats dependents."""
    digest = hashlib.sha256()
    for payload in (movements_csv, invoices_csv or b""):
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def movement_frame(rows):
    fields = [*SCHEMAS["DATA"], "Obs", "period", "amount", "amount_state", "date_state"]
    frame = pd.DataFrame.from_records(rows)
    frame = frame.reindex(columns=list(dict.fromkeys([*fields, *frame.columns])))
    for field in ("Any", "Mes", "Dia"):
        parts = frame[field].map(integer_component)
        frame[f"csv_invalid_{field}"] = frame[field].str.strip().ne("") & parts.isna()
        frame[field] = pd.array(parts, dtype="Int64")
    frame["Date"] = pd.to_datetime(frame.pop("period"), errors="coerce")
    frame["Import"] = frame.pop("amount").map(lambda value: float(value) if value is not None else float("nan"))
    frame["csv_invalid_Import"] = frame.pop("amount_state").eq("invalid")
    date_state = frame.pop("date_state")
    frame["csv_invalid_Date"] = date_state.eq("invalid") | (date_state.eq("valid") & frame["Date"].isna())
    return frame


def movement_transactions(frame):
    return frame[["Date", "Tipus", "Categoria", "Concepte", "Import", "Obs"]].copy(deep=True)


def load_local_limits(payload, categories):
    source = parse_source(payload, "limits")
    allowed = set(categories)
    result = {}
    if not source.rows:
        raise ValueError("CSV de límits buit")
    for row in source.rows:
        category, amount = row["Categoria"], row["amount"]
        if not category or category not in allowed:
            raise ValueError("El CSV conté una categoria Oci buida o desconeguda")
        if category in result:
            raise ValueError("El CSV conté categories duplicades")
        if amount is None or amount < 0:
            raise ValueError("Els límits han de ser imports vàlids i no negatius")
        result[category] = float(amount)
    return result


def load_local_snapshot(
    movements_csv: bytes,
    invoices_csv: bytes | None = None,
    *,
    now_utc: datetime | None = None,
    accounting_dash_zero: bool = False,
    null_token: str | None = None,
) -> FinanceDataSnapshot:
    """Importa els CSV existents sense connectar-se a Google ni persistir dades.

    DATA manté els camps originals. Dates/imports invàlids són reportats,
    mantenint-se com a nuls; la cobertura temporal és només el rang observat.
    """
    if not isinstance(movements_csv, (bytes, bytearray)) or not movements_csv:
        raise ValueError("Cal carregar un CSV local de moviments no buit")
    source = parse_source(bytes(movements_csv), "DATA", accounting_dash_zero=accounting_dash_zero,
                          null_category_token=null_token)
    raw_movements = movement_frame(source.rows)
    transactions = movement_transactions(raw_movements)

    invoices = pd.DataFrame()
    invoice_bytes = None if invoices_csv is None else bytes(invoices_csv)
    if invoice_bytes:
        invoices = carregar_factures_csv_estructurat(BytesIO(invoice_bytes)).copy(deep=True)
        if "import_total" not in invoices:
            raise ValueError("El CSV de factures no conté la columna import_total")

    content_version = fingerprint_local_files(bytes(movements_csv), invoice_bytes)
    if accounting_dash_zero or null_token is not None:
        content_version = hashlib.sha256(repr((content_version, accounting_dash_zero, null_token)).encode()).hexdigest()
    valid_dates = raw_movements["Date"].dropna()
    validation: dict[str, object] = {
        "documents_moviments": len(raw_movements),
        "dates_moviments_invalides": int(raw_movements["csv_invalid_Date"].sum()),
        "dates_moviments_absents": int((
            raw_movements[["Any", "Mes", "Dia"]].isna().any(axis=1)
            & ~raw_movements["csv_invalid_Date"]
        ).sum()),
        "imports_moviments_zero": source.metadata["qualitat"].get("Import_zero", 0),
        "guions_comptables_zero": source.metadata["qualitat"].get("guio_comptable_zero", 0),
        "imports_moviments_invalides": int(raw_movements.get(
            "csv_invalid_Import", pd.Series(False, index=raw_movements.index)
        ).fillna(False).sum()),
        "imports_moviments_absents": int((
            raw_movements["Import"].isna()
            & ~raw_movements.get("csv_invalid_Import", pd.Series(False, index=raw_movements.index)).fillna(False)
        ).sum()),
        "documents_factura": len(invoices),
        "imports_factura_invalids": int(invoices.get(
            "csv_invalid_import_total", pd.Series(False, index=invoices.index)
        ).fillna(False).sum()),
        "imports_factura_absents": int((
            invoices.get("import_total", pd.Series(index=invoices.index, dtype="object")).isna()
            & ~invoices.get("csv_invalid_import_total", pd.Series(False, index=invoices.index)).fillna(False)
        ).sum()),
        "dates_factura_invalides": int(sum(
            invoices.get(f"csv_invalid_{field}", pd.Series(False, index=invoices.index)).fillna(False).sum()
            for field in ("data_emissio", "data_inici", "data_fi", "data_carrec_prevista")
        )),
        "camps_factura_absents": sorted({"import_total", "data_emissio", "data_inici", "data_fi",
                                          "companyia", "servei"} - set(invoices.columns))
        if not invoices.empty else ["export_de_factures_no_carregat"],
    }
    return FinanceDataSnapshot(
        source_kind="local_csv",
        source_name="Fitxers locals seleccionats explícitament",
        source_version=content_version,
        schema_version=SCHEMA_VERSION,
        loaded_at_utc=now_utc or datetime.now(timezone.utc),
        period_start=pd.Timestamp(valid_dates.min()) if not valid_dates.empty else None,
        period_end=pd.Timestamp(valid_dates.max()) if not valid_dates.empty else None,
        transactions_df=transactions,
        movements_raw_df=raw_movements,
        invoices_df=invoices,
        validation=validation,
    )


def invalidate_dependent_results(session_state, source_version: str) -> bool:
    """Descarta només resultats del prototip quan canvia el contingut font.

    Avui els càlculs són síncrons i no es memoritzen. La funció protegeix futurs
    resultats de sessió i retorna si la font ha canviat.
    """
    state_key = "_app_next_source_version"
    previous = session_state.get(state_key)
    changed = previous is not None and previous != source_version
    if changed:
        for key in list(session_state):
            if str(key).startswith("_app_next_result_"):
                session_state.pop(key, None)
    session_state[state_key] = source_version
    return changed
