"""Dades exclusivament sintètiques; no corresponen a cap persona."""
import pandas as pd


def load_demo_transactions() -> pd.DataFrame:
    rows = [
        ("2026-01-03", "Fixe", "Lloguer", "Lloguer", 850.0, "Mostra sintètica"),
        ("2026-01-05", "Fixe", "Serveis", "Aigua", 32.4, "Mostra sintètica"),
        ("2026-01-08", "Fixe", "Serveis", "Electricitat", 58.2, "Mostra sintètica"),
        ("2026-01-10", "Fixe", "Serveis", "Gas", 21.8, "Mostra sintètica"),
        ("2026-01-12", "Fixe", "Serveis", "WiFi", 29.0, "Mostra sintètica"),
        ("2026-01-28", "Income", "Nomina", "Nòmina", 2450.0, "Mostra sintètica"),
        ("2026-02-03", "Fixe", "Lloguer", "Lloguer", 850.0, "Mostra sintètica"),
        ("2026-02-05", "Fixe", "Serveis", "Aigua", 0.0, "Cap moviment sintètic"),
        ("2026-02-08", "Fixe", "Serveis", "Electricitat", 62.7, "Mostra sintètica"),
        ("2026-02-10", "Fixe", "Serveis", "Gas", 0.0, "Cap moviment sintètic"),
        ("2026-02-12", "Fixe", "Serveis", "WiFi", 29.0, "Mostra sintètica"),
        ("2026-02-27", "Income", "Nomina", "Nòmina", 2450.0, "Mostra sintètica"),
        ("2026-02-14", "Oci", "Cultura", "Cinema", 24.0, "Mostra sintètica"),
        ("2026-01-16", "Oci", "Cultura", "Llibres", 18.5, "Mostra sintètica"),
    ]
    return pd.DataFrame(rows, columns=["Date", "Tipus", "Categoria", "Concepte", "Import", "Obs"]).assign(
        Date=lambda df: pd.to_datetime(df["Date"])
    )


def load_demo_payment_movements() -> pd.DataFrame:
    """Històric sintètic prou llarg per mostrar el baseline sense dades reals."""
    rows = []
    amounts = {"Aigua": 40.0, "Electricitat": 60.0, "Gas": 25.0, "WiFi": 30.0}
    for month in pd.date_range("2022-01-01", "2026-10-01", freq="MS"):
        for service, amount in amounts.items():
            if service in {"Aigua", "Gas"} and month.month % 2:
                continue
            rows.append({
                "Any": month.year, "Mes": month.month, "Dia": 5,
                "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": service,
                "Obs": "Dada sintètica", "Import": amount,
            })
    return pd.DataFrame(rows)
