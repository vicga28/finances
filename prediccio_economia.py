"""
prediccio_economia.py

Construcció de l'històric econòmic mensual a partir de economia_df.

Les factures ordinàries es distribueixen entre mesos segons els dies
del període [data_inici, data_fi). Les regularitzacions es mantenen
com a esdeveniments separats i s'assignen al mes d'emissió.

No extrapola imports a dies sense cobertura ni modifica economia_df.
"""

from __future__ import annotations

import pandas as pd


COLUMNES_MENSUALS = [
    "companyia",
    "concepte",
    "mes",
    "dies_calendari",
    "dies_coberts",
    "cobertura",
    "factures_contribuents",
    "factures_sense_data_emissio",
    "import_ordinari_eur",
    "data_disponible",
    "solapament",
    "mes_apte_model",
]

COLUMNES_DETALL = [
    "factura_id",
    "companyia",
    "numero_factura",
    "concepte",
    "tipus_factura",
    "data_inici",
    "data_fi",
    "data_emissio",
    "mes",
    "dies_periode",
    "dies_mes_facturats",
    "import_factura_eur",
    "import_ordinari_mes_eur",
]

COLUMNES_REGULARITZACIONS = [
    "factura_id",
    "companyia",
    "numero_factura",
    "concepte",
    "data_inici",
    "data_fi",
    "data_emissio",
    "data_carrec",
    "mes_emissio",
    "import_regularitzacio_eur",
]

COLUMNES_EXCLUSIONS = [
    "factura_id",
    "companyia",
    "numero_factura",
    "concepte",
    "tipus_factura",
    "fase_ocupacio",
    "motiu_exclusio",
    "import_eur",
]


def _bool_series(series: pd.Series) -> pd.Series:
    """Converteix booleans i valors textuals habituals sense errors."""
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)

    return (
        series.astype(str)
        .str.strip()
        .str.lower()
        .isin({"true", "1", "sí", "si", "yes"})
    )


def construir_historic_mensual_economia_df(
    economia_df: pd.DataFrame,
    cobertura_minima: float = 0.90,
) -> dict[str, pd.DataFrame]:
    """
    Retorna quatre taules:
      - detall_mensual: import ordinari per factura, concepte i mes.
      - mensual: agregació per companyia, concepte i mes.
      - regularitzacions: moviments separats, datats per emissió.
      - exclosos: registres que no entren a cap sèrie anterior.

    Només inclou períodes íntegrament posteriors a l'ocupació
    (fase_ocupacio == 'ocupacio') i documents no duplicats.

    Un mes és apte per al model quan:
      - cobertura >= cobertura_minima;
      - totes les factures contribuents tenen data d'emissió;
      - no hi ha solapament de dies facturats.

    La cobertura no es limita a 1: valors superiors indiquen solapaments
    i queden explícitament marcats.
    """
    if not 0 < cobertura_minima <= 1:
        raise ValueError("cobertura_minima ha d'estar entre 0 i 1.")

    requerides = {
        "factura_id",
        "companyia",
        "numero_factura",
        "concepte",
        "data_inici",
        "data_fi",
        "data_emissio",
        "data_carrec",
        "fase_ocupacio",
        "tipus_factura",
        "duplicat_exclos",
        "import_eur",
    }

    if economia_df is None or economia_df.empty:
        return {
            "detall_mensual": pd.DataFrame(columns=COLUMNES_DETALL),
            "mensual": pd.DataFrame(columns=COLUMNES_MENSUALS),
            "regularitzacions": pd.DataFrame(
                columns=COLUMNES_REGULARITZACIONS
            ),
            "exclosos": pd.DataFrame(columns=COLUMNES_EXCLUSIONS),
        }

    falten = sorted(requerides - set(economia_df.columns))
    if falten:
        raise ValueError(
            f"Falten columnes a economia_df: {falten}"
        )

    df = economia_df.copy()

    for columna in ["data_inici", "data_fi", "data_emissio", "data_carrec"]:
        df[columna] = pd.to_datetime(df[columna], errors="coerce")

    df["import_eur"] = pd.to_numeric(df["import_eur"], errors="coerce")
    df["duplicat_exclos"] = _bool_series(df["duplicat_exclos"])
    df["tipus_factura"] = (
        df["tipus_factura"].fillna("no_identificada").astype(str)
        .str.strip().str.lower()
    )

    exclusions = []
    elegibles = []

    for _, row in df.iterrows():
        motiu = None

        if row["duplicat_exclos"]:
            motiu = "Duplicat exclòs"
        elif row["fase_ocupacio"] != "ocupacio":
            motiu = "Període anterior, de transició o no classificat com a ocupació"
        elif pd.isna(row["import_eur"]):
            motiu = "Import absent o no numèric"
        elif row["tipus_factura"] not in {"ordinaria", "regularitzacio"}:
            motiu = "Tipus de factura no identificat"

        if motiu:
            exclusions.append({
                **{c: row.get(c) for c in [
                    "factura_id", "companyia", "numero_factura",
                    "concepte", "tipus_factura", "fase_ocupacio",
                    "import_eur",
                ]},
                "motiu_exclusio": motiu,
            })
        else:
            elegibles.append(row)

    base = pd.DataFrame(elegibles)

    if base.empty:
        return {
            "detall_mensual": pd.DataFrame(columns=COLUMNES_DETALL),
            "mensual": pd.DataFrame(columns=COLUMNES_MENSUALS),
            "regularitzacions": pd.DataFrame(
                columns=COLUMNES_REGULARITZACIONS
            ),
            "exclosos": pd.DataFrame(exclusions, columns=COLUMNES_EXCLUSIONS),
        }

    # Les regularitzacions són esdeveniments econòmics, no despesa
    # ordinària recurrent. No es reparteixen pel període de servei.
    reg = base[base["tipus_factura"].eq("regularitzacio")].copy()
    regularitzacions = pd.DataFrame([
        {
            "factura_id": row["factura_id"],
            "companyia": row["companyia"],
            "numero_factura": row["numero_factura"],
            "concepte": row["concepte"],
            "data_inici": row["data_inici"],
            "data_fi": row["data_fi"],
            "data_emissio": row["data_emissio"],
            "data_carrec": row["data_carrec"],
            "mes_emissio": (
                row["data_emissio"].to_period("M").to_timestamp()
                if pd.notna(row["data_emissio"]) else pd.NaT
            ),
            "import_regularitzacio_eur": float(row["import_eur"]),
        }
        for _, row in reg.iterrows()
    ], columns=COLUMNES_REGULARITZACIONS)

    ordinaries = base[base["tipus_factura"].eq("ordinaria")].copy()
    detall = []
    exclusions_dates = []

    for _, row in ordinaries.iterrows():
        inici = row["data_inici"]
        fi = row["data_fi"]

        if pd.isna(inici) or pd.isna(fi) or fi <= inici:
            exclusions_dates.append({
                **{c: row.get(c) for c in [
                    "factura_id", "companyia", "numero_factura",
                    "concepte", "tipus_factura", "fase_ocupacio",
                    "import_eur",
                ]},
                "motiu_exclusio": "Període de facturació absent o invàlid",
            })
            continue

        inici = inici.normalize()
        fi = fi.normalize()
        dies_periode = (fi - inici).days

        if dies_periode <= 0:
            exclusions_dates.append({
                **{c: row.get(c) for c in [
                    "factura_id", "companyia", "numero_factura",
                    "concepte", "tipus_factura", "fase_ocupacio",
                    "import_eur",
                ]},
                "motiu_exclusio": "Durada del període no positiva",
            })
            continue

        import_dia = float(row["import_eur"]) / dies_periode
        mes = inici.to_period("M").to_timestamp()

        while mes < fi:
            inici_mes = mes
            fi_mes = inici_mes + pd.offsets.MonthBegin(1)
            inici_tram = max(inici, inici_mes)
            fi_tram = min(fi, fi_mes)
            dies_tram = (fi_tram - inici_tram).days

            if dies_tram > 0:
                detall.append({
                    "factura_id": row["factura_id"],
                    "companyia": row["companyia"],
                    "numero_factura": row["numero_factura"],
                    "concepte": row["concepte"],
                    "tipus_factura": row["tipus_factura"],
                    "data_inici": row["data_inici"],
                    "data_fi": row["data_fi"],
                    "data_emissio": row["data_emissio"],
                    "mes": inici_mes,
                    "dies_periode": dies_periode,
                    "dies_mes_facturats": dies_tram,
                    "import_factura_eur": float(row["import_eur"]),
                    "import_ordinari_mes_eur": import_dia * dies_tram,
                })

            mes = fi_mes

    detall_df = pd.DataFrame(detall, columns=COLUMNES_DETALL)

    if not detall_df.empty:
        agregats = []

        for (companyia, concepte, mes), grup in detall_df.groupby(
            ["companyia", "concepte", "mes"],
            dropna=False,
            sort=True,
        ):
            dies_calendari = mes.days_in_month
            ocupacio_dies = [0] * dies_calendari

            for _, tram in grup.iterrows():
                inici_tram = max(
                    pd.Timestamp(tram["data_inici"]).normalize(),
                    mes,
                )
                fi_tram = min(
                    pd.Timestamp(tram["data_fi"]).normalize(),
                    mes + pd.offsets.MonthBegin(1),
                )
                for dia in pd.date_range(
                    inici_tram,
                    fi_tram - pd.Timedelta(days=1),
                    freq="D",
                ):
                    ocupacio_dies[dia.day - 1] += 1

            dies_coberts = sum(valor > 0 for valor in ocupacio_dies)
            solapament = any(valor > 1 for valor in ocupacio_dies)
            sense_data = int(grup["data_emissio"].isna().sum())
            data_disponible = (
                grup["data_emissio"].max()
                if sense_data == 0 else pd.NaT
            )

            agregats.append({
                "companyia": companyia,
                "concepte": concepte,
                "mes": mes,
                "dies_calendari": dies_calendari,
                "dies_coberts": dies_coberts,
                "cobertura": dies_coberts / dies_calendari,
                "factures_contribuents": grup["factura_id"].nunique(),
                "factures_sense_data_emissio": sense_data,
                "import_ordinari_eur": grup[
                    "import_ordinari_mes_eur"
                ].sum(),
                "data_disponible": data_disponible,
                "solapament": solapament,
                "mes_apte_model": (
                    dies_coberts / dies_calendari >= cobertura_minima
                    and not solapament
                    and sense_data == 0
                ),
            })

        mensual = pd.DataFrame(agregats, columns=COLUMNES_MENSUALS)
        mensual = mensual.sort_values(
            ["companyia", "concepte", "mes"]
        ).reset_index(drop=True)
    else:
        mensual = pd.DataFrame(columns=COLUMNES_MENSUALS)

    exclosos = pd.DataFrame(
        exclusions + exclusions_dates,
        columns=COLUMNES_EXCLUSIONS,
    )

    return {
        "detall_mensual": detall_df,
        "mensual": mensual,
        "regularitzacions": regularitzacions,
        "exclosos": exclosos,
    }
