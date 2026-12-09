"""Lectura explícita de fonts locals per al comparador."""

from pathlib import Path

from app_next.data.csv_imports import parse_source


def load_source(path, name, **options):
    try:
        payload = Path(path).read_bytes()
    except OSError:
        raise ValueError(f"{name}: cal una ruta explícita a un fitxer local llegible") from None
    return parse_source(payload, name, **options)
