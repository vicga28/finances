"""Serialització local i compacta de taules de validació ja calculades."""
from __future__ import annotations

from datetime import date
from collections.abc import Mapping

import pandas as pd


def _markdown_cell(value: object) -> str:
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, (pd.Timestamp, date)):
        return value.strftime("%Y-%m-%d")
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def construir_informe_validacio_markdown(tables: Mapping[str, dict[str, object]]) -> str:
    """Construeix un informe sense executar càlculs ni accedir a dades externes."""
    lines = [
        "# Informe de validació de models explicatius", "",
        "Generat amb els resultats ja calculats a la sessió. No inicia lectures externes ni repeteix el backtest.", "",
    ]
    identifiers = sorted(tables, key=lambda value: int(value.split("-")[1]) if value.startswith("EXP-") else 999)
    for identifier in identifiers:
        table = tables[identifier]
        frame = table.get("frame")
        if not isinstance(frame, pd.DataFrame):
            frame = pd.DataFrame()
        frame = frame.drop(columns=[column for column in table.get("export_exclude", ()) if column in frame], errors="ignore")
        total = int(table.get("total", len(frame)))
        lines.extend([
            f"## {identifier} — {table['title']}", "",
            f"Estat: {table['status']}. Files totals: {total}; files exportades: {len(frame)}; detall truncat: {'sí' if table['truncated'] else 'no'}.", "",
        ])
        if frame.empty:
            lines.extend(["Taula absent o buida.", ""])
            continue
        headers = [str(column) for column in frame.columns]
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join("---" for _ in headers) + " |")
        for _, row in frame.iterrows():
            lines.append("| " + " | ".join(_markdown_cell(row[column]) for column in frame.columns) + " |")
        lines.append("")
    return "\n".join(lines)
