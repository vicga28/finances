"""Contractes petits per injectar fonts de dades a l'aplicació."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
from datetime import timezone

import pandas as pd


@dataclass(frozen=True)
class FinanceDataSnapshot:
    """Fotografia de dades en memòria; els DataFrames es copien a l'entrada.

    ``source_version`` és una empremta del contingut, no una versió de negoci.
    Les dates de cobertura indiquen el rang observat i no demostren completesa.
    """

    source_kind: str
    source_name: str
    source_version: str
    schema_version: str
    loaded_at_utc: datetime
    period_start: pd.Timestamp | None
    period_end: pd.Timestamp | None
    transactions_df: pd.DataFrame
    movements_raw_df: pd.DataFrame
    invoices_df: pd.DataFrame
    validation: dict[str, object]


def snapshot_from_frames(
    *, source_kind: str, source_name: str, transactions: pd.DataFrame,
    movements: pd.DataFrame | None = None, invoices: pd.DataFrame | None = None,
    schema_version: str = "finance-local-v1",
    loaded_at_utc: datetime | None = None,
) -> FinanceDataSnapshot:
    """Construeix el mateix contracte per a fonts injectades o sintètiques."""
    tx = transactions.copy(deep=True)
    mv = pd.DataFrame() if movements is None else movements.copy(deep=True)
    inv = pd.DataFrame() if invoices is None else invoices.copy(deep=True)
    digest = hashlib.sha256()
    for frame in (tx, mv, inv):
        digest.update("|".join(map(str, frame.columns)).encode("utf-8"))
        if not frame.empty:
            digest.update(pd.util.hash_pandas_object(frame.astype("string"), index=True).values.tobytes())
    date_values = pd.to_datetime(tx.get("Date", pd.Series(dtype="object")), errors="coerce").dropna()
    return FinanceDataSnapshot(
        source_kind=source_kind, source_name=source_name,
        source_version=digest.hexdigest(), schema_version=schema_version,
        loaded_at_utc=loaded_at_utc or datetime.now(timezone.utc),
        period_start=pd.Timestamp(date_values.min()) if not date_values.empty else None,
        period_end=pd.Timestamp(date_values.max()) if not date_values.empty else None,
        transactions_df=tx, movements_raw_df=mv, invoices_df=inv,
        validation={"documents_moviments": len(mv), "documents_factura": len(inv)},
    )
