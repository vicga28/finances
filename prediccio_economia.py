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



def auditar_integritat_economia(
    factures_norm_df: pd.DataFrame,
    economia_df: pd.DataFrame,
    tolerancia_eur: float = 0.02,
) -> dict[str, pd.DataFrame]:
    """
    Comprovacions estructurals abans de modelar la despesa.

    Retorna:
      - resum: comptadors generals de les comprovacions.
      - duplicats_factures: mateix número de factura per companyia
        associat a més d'un registre documental.
      - duplicats_conceptes: més d'una fila del mateix concepte
        per factura a economia_df.
      - reconciliacio_agbar: suma dels sis conceptes d'Agbar
        comparada amb l'import_total de la factura.

    No modifica cap DataFrame d'entrada. La conciliació només es
    considera verificable quan els sis conceptes i import_total
    estan disponibles.
    """
    if tolerancia_eur < 0:
        raise ValueError("tolerancia_eur no pot ser negativa.")

    factures = (
        factures_norm_df.copy()
        if factures_norm_df is not None
        else pd.DataFrame()
    )
    economia = (
        economia_df.copy()
        if economia_df is not None
        else pd.DataFrame()
    )

    columnes_agbar = [
        "import_subministrament_aigua",
        "import_canon_aigua",
        "import_iva_aigua",
        "import_clavegueram",
        "import_residus",
        "import_tmtr",
    ]

    # ------------------------------------------------------------
    # 1. Unicitat documental per companyia i número de factura
    # ------------------------------------------------------------

    duplicats_factures = pd.DataFrame()

    if not factures.empty:
        companyia_col = (
            "companyia_normalitzada"
            if "companyia_normalitzada" in factures.columns
            else "companyia"
        )

        for columna in [companyia_col, "numero_factura", "factura_id"]:
            if columna not in factures.columns:
                factures[columna] = pd.NA

        claus_valides = (
            factures[companyia_col].notna()
            & factures["numero_factura"].notna()
            & factures["numero_factura"].astype(str).str.strip().ne("")
        )

        claus = factures.loc[claus_valides].copy()
        if not claus.empty:
            per_clau = (
                claus.groupby(
                    [companyia_col, "numero_factura"],
                    dropna=False,
                    as_index=False,
                )
                .agg(
                    registres=("factura_id", "size"),
                    factura_ids=(
                        "factura_id",
                        lambda s: tuple(sorted(set(s.dropna().astype(str)))),
                    ),
                )
            )
            duplicats_factures = per_clau[
                per_clau["registres"] > 1
            ].reset_index(drop=True)

    # ------------------------------------------------------------
    # 2. Unicitat de cada concepte dins de cada factura
    # ------------------------------------------------------------

    duplicats_conceptes = pd.DataFrame()

    if not economia.empty:
        for columna in ["factura_id", "concepte"]:
            if columna not in economia.columns:
                economia[columna] = pd.NA

        claus_valides = (
            economia["factura_id"].notna()
            & economia["concepte"].notna()
        )

        per_concepte = (
            economia.loc[claus_valides]
            .groupby(
                ["factura_id", "concepte"],
                as_index=False,
                dropna=False,
            )
            .size()
            .rename(columns={"size": "registres"})
        )

        duplicats_conceptes = per_concepte[
            per_concepte["registres"] > 1
        ].reset_index(drop=True)

    # ------------------------------------------------------------
    # 3. Conciliació dels imports d'Agbar
    # ------------------------------------------------------------

    reconciliacio_agbar = pd.DataFrame()

    if not factures.empty:
        companyia_col = (
            "companyia_normalitzada"
            if "companyia_normalitzada" in factures.columns
            else "companyia"
        )

        if companyia_col in factures.columns:
            agbar = factures[
                factures[companyia_col]
                .astype(str)
                .str.strip()
                .str.lower()
                .str.contains("agbar|aigues|aigües", regex=True)
            ].copy()

            if not agbar.empty:
                for columna in [
                    "factura_id",
                    "numero_factura",
                    "import_total",
                    *columnes_agbar,
                ]:
                    if columna not in agbar.columns:
                        agbar[columna] = pd.NA

                for columna in ["import_total", *columnes_agbar]:
                    agbar[columna] = pd.to_numeric(
                        agbar[columna],
                        errors="coerce",
                    )

                agbar["conceptes_complets"] = (
                    agbar[columnes_agbar].notna().all(axis=1)
                )
                agbar["suma_conceptes_eur"] = agbar[
                    columnes_agbar
                ].sum(axis=1, min_count=1)

                agbar["diferencia_eur"] = (
                    agbar["suma_conceptes_eur"]
                    - agbar["import_total"]
                )

                agbar["conciliable"] = (
                    agbar["conceptes_complets"]
                    & agbar["import_total"].notna()
                )

                agbar["conciliacio_correcta"] = (
                    agbar["conciliable"]
                    & (agbar["diferencia_eur"].abs() <= tolerancia_eur)
                )

                agbar["estat_conciliacio"] = "incompleta"
                agbar.loc[
                    agbar["conciliable"]
                    & agbar["conciliacio_correcta"],
                    "estat_conciliacio",
                ] = "correcta"
                agbar.loc[
                    agbar["conciliable"]
                    & ~agbar["conciliacio_correcta"],
                    "estat_conciliacio",
                ] = "diferencia"

                reconciliacio_agbar = agbar[
                    [
                        "factura_id",
                        "numero_factura",
                        "import_total",
                        "suma_conceptes_eur",
                        "diferencia_eur",
                        "conceptes_complets",
                        "conciliable",
                        "conciliacio_correcta",
                        "estat_conciliacio",
                    ]
                ].reset_index(drop=True)

    # ------------------------------------------------------------
    # 4. Resum
    # ------------------------------------------------------------

    n_factures = len(factures)
    n_docs_amb_numero = (
        factures["numero_factura"].notna().sum()
        if "numero_factura" in factures.columns
        else 0
    )

    n_agbar = len(reconciliacio_agbar)
    n_agbar_conciliables = (
        int(reconciliacio_agbar["conciliable"].sum())
        if n_agbar
        else 0
    )
    n_agbar_correctes = (
        int(reconciliacio_agbar["conciliacio_correcta"].sum())
        if n_agbar
        else 0
    )

    resum = pd.DataFrame([{
        "factures_normalitzades": int(n_factures),
        "factures_amb_numero": int(n_docs_amb_numero),
        "claus_factura_duplicades": int(len(duplicats_factures)),
        "parelles_factura_concepte_duplicades": int(len(duplicats_conceptes)),
        "factures_agbar_revisades": int(n_agbar),
        "factures_agbar_conciliables": n_agbar_conciliables,
        "factures_agbar_conciliades": n_agbar_correctes,
        "factures_agbar_amb_diferencia": (
            n_agbar_conciliables - n_agbar_correctes
        ),
        "factures_agbar_incompletes": (
            n_agbar - n_agbar_conciliables
        ),
        "tolerancia_eur": float(tolerancia_eur),
    }])

    return {
        "resum": resum,
        "duplicats_factures": duplicats_factures,
        "duplicats_conceptes": duplicats_conceptes,
        "reconciliacio_agbar": reconciliacio_agbar,
    }



# ================================================================
# 1B. BASE MENSUAL PER COMPONENTS D'AGBAR
# ================================================================

CONCEPTES_AGBAR_MODEL = [
    "import_subministrament_aigua",
    "import_canon_aigua",
    "import_iva_aigua",
    "import_clavegueram",
    "import_residus",
    "import_tmtr",
]


def construir_base_components_agbar(
    factures_norm_df: pd.DataFrame,
    cobertura_minima: float = 0.90,
    tolerancia_eur: float = 0.02,
) -> dict[str, pd.DataFrame]:
    """
    Construeix històric mensual dels sis conceptes d'Agbar.

    Només imputa 0 € al clavegueram quan aquest és l'únic concepte
    absent i la suma dels altres cinc conceptes concilia amb import_total.
    La resta de dades incompletes no s'imputen.
    """
    columnes_diag = [
        "factura_id", "numero_factura", "import_total",
        "conceptes_absents", "suma_disponible_eur",
        "diferencia_eur", "tractament",
    ]
    if factures_norm_df is None or factures_norm_df.empty:
        buit = pd.DataFrame()
        return {"mensual": buit, "detall_mensual": buit,
                "diagnostic": pd.DataFrame(columns=columnes_diag),
                "exclosos": buit}

    df = factures_norm_df.copy()
    companyia_col = (
        "companyia_normalitzada"
        if "companyia_normalitzada" in df.columns else "companyia"
    )
    if companyia_col not in df.columns:
        raise ValueError("Falta la columna de companyia.")
    agbar = df[
        df[companyia_col].astype(str).str.strip().str.lower()
        .str.contains("agbar|aigues|aigües", regex=True)
    ].copy()

    registres = []
    diagnostic = []
    for _, row in agbar.iterrows():
        valors = {
            c: pd.to_numeric(pd.Series([row.get(c)]), errors="coerce").iloc[0]
            for c in CONCEPTES_AGBAR_MODEL
        }
        total = pd.to_numeric(
            pd.Series([row.get("import_total")]), errors="coerce"
        ).iloc[0]
        absents = [c for c, v in valors.items() if pd.isna(v)]
        suma = sum(v for v in valors.values() if pd.notna(v))
        diferencia = suma - total if pd.notna(total) else float("nan")
        tractament = "completa"
        if absents == ["import_clavegueram"] and pd.notna(total) and abs(diferencia) <= tolerancia_eur:
            valors["import_clavegueram"] = 0.0
            tractament = "clavegueram_zero_conciliat"
        elif absents:
            tractament = "incompleta_exclosa"
        elif pd.isna(total) or abs(diferencia) > tolerancia_eur:
            tractament = "no_concilia_exclosa"

        diagnostic.append({
            "factura_id": row.get("factura_id"),
            "numero_factura": row.get("numero_factura"),
            "import_total": total,
            "conceptes_absents": ", ".join(absents),
            "suma_disponible_eur": suma,
            "diferencia_eur": diferencia,
            "tractament": tractament,
        })
        if tractament not in {"completa", "clavegueram_zero_conciliat"}:
            continue

        base = {
            "factura_id": row.get("factura_id"),
            "companyia": "Agbar",
            "numero_factura": row.get("numero_factura"),
            "data_inici": row.get("data_inici"),
            "data_fi": row.get("data_fi"),
            "data_emissio": row.get("data_emissio"),
            "data_carrec": row.get("data_carrec"),
            "fase_ocupacio": row.get("fase_ocupacio"),
            "tipus_factura": row.get("tipus_factura_normalitzat", row.get("tipus_factura")),
            "duplicat_exclos": row.get("duplicat_exclos", False),
        }
        for concepte, valor in valors.items():
            registres.append({
                **base, "concepte": concepte, "import_eur": float(valor)
            })

    economia_components = pd.DataFrame(registres)
    if economia_components.empty:
        historic = {
            "mensual": pd.DataFrame(columns=COLUMNES_MENSUALS),
            "detall_mensual": pd.DataFrame(columns=COLUMNES_DETALL),
            "regularitzacions": pd.DataFrame(columns=COLUMNES_REGULARITZACIONS),
            "exclosos": pd.DataFrame(columns=COLUMNES_EXCLUSIONS),
        }
    else:
        historic = construir_historic_mensual_economia_df(
            economia_components, cobertura_minima=cobertura_minima
        )
    return {
        "mensual": historic["mensual"],
        "detall_mensual": historic["detall_mensual"],
        "diagnostic": pd.DataFrame(diagnostic, columns=columnes_diag),
        "exclosos": historic["exclosos"],
    }


def executar_backtesting_components_agbar(
    mensual_components_df: pd.DataFrame,
    base_imports_df: pd.DataFrame,
    cobertura_minima: float = 0.90,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Compara la predicció per suma de components d'Agbar amb la predicció
    directa de l'import total, només sobre els mateixos mesos objectiu.

    Cada component es prediu amb la mediana dels tres últims mesos aptes,
    consecutius i disponibles el primer dia del mes objectiu. Un objectiu
    només entra a la comparació si els sis components i el total tenen
    observació apta, i si es poden generar totes les prediccions.
    """
    columnes_detall = [
        "component", "mes", "model", "import_real_eur",
        "import_predicte_eur", "error_eur", "error_absolut_eur",
        "error_pct", "observacions_entrenament",
        "ultima_data_disponible",
    ]
    if (
        mensual_components_df is None
        or mensual_components_df.empty
        or base_imports_df is None
        or base_imports_df.empty
    ):
        return pd.DataFrame(columns=columnes_detall), pd.DataFrame()

    components = mensual_components_df.copy()
    totals = base_imports_df.copy()
    for df in (components, totals):
        df["mes"] = pd.to_datetime(df["mes"], errors="coerce")
        df["data_disponible"] = pd.to_datetime(
            df["data_disponible"], errors="coerce"
        )
        df["import_ordinari_eur" if "import_ordinari_eur" in df.columns
            else "import_observat_eur"] = pd.to_numeric(
                df["import_ordinari_eur" if "import_ordinari_eur" in df.columns
                   else "import_observat_eur"],
                errors="coerce",
            )

    # La sèrie total es limita a Agbar, encara que la base contingui
    # també Endesa i Naturgy.
    totals = totals[
        totals["companyia"].astype(str).str.strip().str.lower().str.contains(
            "agbar|aigues|aigües", regex=True
        )
    ].copy()
    if totals.empty:
        return pd.DataFrame(columns=columnes_detall), pd.DataFrame()

    components = components[
        components["concepte"].isin(CONCEPTES_AGBAR_MODEL)
    ].copy()
    if set(components["concepte"].dropna().unique()) != set(CONCEPTES_AGBAR_MODEL):
        return pd.DataFrame(columns=columnes_detall), pd.DataFrame()

    components["mes_apte_model"] = _bool_series(
        components["mes_apte_model"]
    )
    totals["mes_apte"] = _bool_series(totals["mes_apte"])

    totals_valids = totals[
        totals["mes_apte"]
        & totals["cobertura"].ge(cobertura_minima)
        & totals["import_observat_eur"].notna()
    ].copy()

    components_valids = components[
        components["mes_apte_model"]
        & components["cobertura"].ge(cobertura_minima)
        & components["import_ordinari_eur"].notna()
    ].copy()

    # Només objectius amb els sis components aptes i total apte.
    objectius_total = set(totals_valids["mes"].dropna())
    mesos_per_concepte = {
        concepte: set(
            components_valids.loc[
                components_valids["concepte"].eq(concepte), "mes"
            ].dropna()
        )
        for concepte in CONCEPTES_AGBAR_MODEL
    }
    objectius = sorted(
        objectius_total.intersection(
            *[mesos_per_concepte[c] for c in CONCEPTES_AGBAR_MODEL]
        )
    )

    registres = []
    for mes in objectius:
        origen = mes
        prediccions_components = {}
        prediccio_directa = None
        valid = True

        for concepte in CONCEPTES_AGBAR_MODEL:
            serie = components[
                components["concepte"].eq(concepte)
            ].copy()
            historic = serie[
                serie["mes"].lt(mes)
                & serie["mes_apte_model"]
                & serie["cobertura"].ge(cobertura_minima)
                & serie["data_disponible"].notna()
                & serie["data_disponible"].le(origen)
                & serie["import_ordinari_eur"].notna()
            ].sort_values("mes")

            recents = historic.tail(3)
            consecutius = (
                len(recents) == 3
                and recents["mes"].dt.to_period("M").astype("int64")
                .diff().dropna().eq(1).all()
            )
            if not consecutius:
                valid = False
                break

            prediccions_components[concepte] = {
                "prediccio": float(recents["import_ordinari_eur"].median()),
                "observacions": len(historic),
                "disponible": historic["data_disponible"].max(),
            }

        if not valid:
            continue

        historic_total = totals[
            totals["mes"].lt(mes)
            & totals["mes_apte"]
            & totals["cobertura"].ge(cobertura_minima)
            & totals["data_disponible"].notna()
            & totals["data_disponible"].le(origen)
            & totals["import_observat_eur"].notna()
        ].sort_values("mes")
        recents_total = historic_total.tail(3)
        consecutius_total = (
            len(recents_total) == 3
            and recents_total["mes"].dt.to_period("M").astype("int64")
            .diff().dropna().eq(1).all()
        )
        if not consecutius_total:
            continue

        real_components = components_valids[
            components_valids["mes"].eq(mes)
        ].set_index("concepte")["import_ordinari_eur"]
        if not set(CONCEPTES_AGBAR_MODEL).issubset(real_components.index):
            continue
        real_total = float(
            totals_valids.loc[totals_valids["mes"].eq(mes),
                              "import_observat_eur"].iloc[0]
        )
        prediccio_components = sum(
            item["prediccio"] for item in prediccions_components.values()
        )
        prediccio_directa = float(
            recents_total["import_observat_eur"].median()
        )

        for concepte, item in prediccions_components.items():
            real = float(real_components.loc[concepte])
            estimat = item["prediccio"]
            error = estimat - real
            registres.append({
                "component": concepte,
                "mes": mes,
                "model": "component_nivell_recent",
                "import_real_eur": real,
                "import_predicte_eur": estimat,
                "error_eur": error,
                "error_absolut_eur": abs(error),
                "error_pct": error / real * 100 if real != 0 else float("nan"),
                "observacions_entrenament": item["observacions"],
                "ultima_data_disponible": item["disponible"],
            })

        for component, estimat, model in [
            ("total_agregat_components", prediccio_components,
             "suma_components"),
            ("total_directe", prediccio_directa, "total_directe_nivell_recent"),
        ]:
            error = estimat - real_total
            registres.append({
                "component": component,
                "mes": mes,
                "model": model,
                "import_real_eur": real_total,
                "import_predicte_eur": estimat,
                "error_eur": error,
                "error_absolut_eur": abs(error),
                "error_pct": error / real_total * 100 if real_total != 0 else float("nan"),
                "observacions_entrenament": (
                    sum(x["observacions"] for x in prediccions_components.values())
                    if model == "suma_components" else len(historic_total)
                ),
                "ultima_data_disponible": (
                    max(x["disponible"] for x in prediccions_components.values())
                    if model == "suma_components"
                    else historic_total["data_disponible"].max()
                ),
            })

    detall = pd.DataFrame(registres, columns=columnes_detall)
    if detall.empty:
        return detall, pd.DataFrame()

    resum = detall.groupby(
        ["component", "model"], as_index=False
    ).agg(
        prediccions=("error_absolut_eur", "count"),
        error_absolut_mitja_eur=("error_absolut_eur", "mean"),
        error_absolut_mitja_pct=("error_pct", lambda s: s.abs().mean()),
        biaix_eur=("error_eur", "mean"),
        import_real_total_eur=("import_real_eur", "sum"),
        error_absolut_total_eur=("error_absolut_eur", "sum"),
    )
    resum["error_absolut_ponderat_pct"] = (
        resum["error_absolut_total_eur"]
        / resum["import_real_total_eur"].replace(0, float("nan"))
        * 100
    )
    resum = resum.sort_values(
        ["component", "error_absolut_ponderat_pct"]
    ).reset_index(drop=True)
    return detall, resum


# ================================================================
# 1C. AUDITORIA I HISTÒRIC DE CONSUM ELÈCTRIC P1/P2/P3
# ================================================================

def construir_base_consum_endesa(
    factures_norm_df: pd.DataFrame,
    cobertura_minima: float = 0.90,
) -> dict[str, pd.DataFrame]:
    """
    Audita la continuïtat de les factures Endesa i construeix un
    històric mensual de consum P1/P2/P3.

    Només entren a la base mensual factures ordinàries, posteriors
    a l'ocupació, no duplicades, amb els tres períodes complets i
    conciliats amb el consum total. El consum es reparteix per dies
    del període [data_inici, data_fi), no és una lectura mensual real.
    """
    buit = pd.DataFrame()
    if factures_norm_df is None or factures_norm_df.empty:
        return {
            "mensual": buit, "detall_mensual": buit,
            "factures_auditoria": buit, "buits": buit,
            "solapaments": buit, "resum": buit,
        }

    df = factures_norm_df.copy()
    companyia_col = (
        "companyia_normalitzada"
        if "companyia_normalitzada" in df.columns else "companyia"
    )
    endesa = df[
        df[companyia_col].astype(str).str.strip().str.lower().eq("endesa")
    ].copy()
    if endesa.empty:
        return {
            "mensual": buit, "detall_mensual": buit,
            "factures_auditoria": buit, "buits": buit,
            "solapaments": buit, "resum": buit,
        }

    for c in ["data_inici", "data_fi", "data_emissio", "data_carrec"]:
        if c in endesa.columns:
            endesa[c] = pd.to_datetime(endesa[c], errors="coerce")
        else:
            endesa[c] = pd.NaT
    camps = ["consum", "consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh"]
    for c in camps:
        endesa[c] = pd.to_numeric(
            endesa[c] if c in endesa.columns else pd.Series(index=endesa.index, dtype=float),
            errors="coerce",
        )

    endesa["suma_p123_kwh"] = endesa[
        ["consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh"]
    ].sum(axis=1, min_count=3)
    endesa["diferencia_p123_kwh"] = (
        endesa["suma_p123_kwh"] - endesa["consum"]
    )
    # El format recent conserva decimals: tolerància fixa de 0,02 kWh.
    # Les factures antigues arrodonides a kWh sencers queden fora per fase
    # d'ocupació, no cal relaxar el control de conciliació.
    endesa["tolerancia_p123_kwh"] = 0.02
    endesa["p123_complets"] = endesa[
        ["consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh"]
    ].notna().all(axis=1)
    endesa["p123_consistent"] = (
        endesa["p123_complets"]
        & endesa["consum"].notna()
        & endesa["diferencia_p123_kwh"].abs().le(
            endesa["tolerancia_p123_kwh"]
        )
    )
    endesa["dies_periode"] = (
        endesa["data_fi"] - endesa["data_inici"]
    ).dt.days

    tipus = (
        endesa.get("tipus_factura_normalitzat",
                   endesa.get("tipus_factura", pd.Series("", index=endesa.index)))
        .astype(str).str.strip().str.lower()
    )
    duplicat = _bool_series(
        endesa.get("duplicat_exclos", pd.Series(False, index=endesa.index))
    )
    endesa["apte_consum_p123"] = (
        tipus.eq("ordinaria")
        & endesa.get("fase_ocupacio", pd.Series("", index=endesa.index)).eq("ocupacio")
        & ~duplicat
        & endesa["data_inici"].notna()
        & endesa["data_fi"].notna()
        & endesa["dies_periode"].gt(0)
        & endesa["p123_consistent"]
        & endesa[["consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh"]].ge(0).all(axis=1)
    )

    # Continuïtat: només factures ordinàries no duplicades de l'etapa
    # d'ocupació. Es conserva el detall per identificar exactament els buits.
    seq = endesa[
        tipus.eq("ordinaria")
        & endesa.get("fase_ocupacio", pd.Series("", index=endesa.index)).eq("ocupacio")
        & ~duplicat
        & endesa["data_inici"].notna()
        & endesa["data_fi"].notna()
        & endesa["dies_periode"].gt(0)
    ].sort_values(["data_inici", "data_fi"]).copy()
    seq["inici_seguent"] = seq["data_inici"].shift(-1)
    seq["diferencia_dies"] = (
        seq["inici_seguent"] - seq["data_fi"]
    ).dt.days
    transicions = seq.dropna(subset=["inici_seguent"]).copy()
    buits = transicions[transicions["diferencia_dies"] > 0].copy()
    solapaments = transicions[transicions["diferencia_dies"] < 0].copy()

    # Construcció d'una economia fictícia en kWh perquè es pugui
    # reutilitzar exactament el repartiment diari i el control de cobertura.
    registres = []
    for _, row in endesa[endesa["apte_consum_p123"]].iterrows():
        for concepte, camp in [
            ("P1", "consum_p1_kwh"),
            ("P2", "consum_p2_kwh"),
            ("P3", "consum_p3_kwh"),
        ]:
            registres.append({
                "factura_id": row.get("factura_id"),
                "companyia": "Endesa",
                "numero_factura": row.get("numero_factura"),
                "concepte": concepte,
                "data_inici": row["data_inici"],
                "data_fi": row["data_fi"],
                "data_emissio": row["data_emissio"],
                "data_carrec": row["data_carrec"],
                "fase_ocupacio": "ocupacio",
                "tipus_factura": "ordinaria",
                "duplicat_exclos": False,
                "import_eur": float(row[camp]),
            })

    historic = construir_historic_mensual_economia_df(
        pd.DataFrame(registres), cobertura_minima=cobertura_minima
    ) if registres else {
        "mensual": buit, "detall_mensual": buit
    }
    mensual = historic["mensual"].rename(
        columns={"import_ordinari_eur": "consum_kwh"}
    )
    resum = pd.DataFrame([{
        "factures_endesa": len(endesa),
        "factures_ocupacio_ordinàries_no_duplicades": len(seq),
        "factures_amb_p123_complet": int(endesa["p123_complets"].sum()),
        "factures_p123_conciliades": int(endesa["p123_consistent"].sum()),
        "factures_aptes_base_p123": int(endesa["apte_consum_p123"].sum()),
        "buits_temporals": len(buits),
        "solapaments_temporals": len(solapaments),
        "tolerancia_p123": "max(0,5 kWh; 0,5%)",
    }])
    columnes_auditoria = [
        "numero_factura", "data_inici", "data_fi", "data_emissio",
        "tipus_factura_normalitzat", "fase_ocupacio", "duplicat_exclos",
        "consum", "consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh",
        "suma_p123_kwh", "diferencia_p123_kwh", "p123_consistent",
        "apte_consum_p123",
    ]
    columnes_auditoria = [c for c in columnes_auditoria if c in endesa.columns]
    return {
        "mensual": mensual,
        "detall_mensual": historic["detall_mensual"],
        "factures_auditoria": endesa[columnes_auditoria].sort_values(
            ["data_inici", "numero_factura"]
        ).reset_index(drop=True),
        "buits": buits[[
            "numero_factura", "data_inici", "data_fi",
            "inici_seguent", "diferencia_dies",
        ]].reset_index(drop=True),
        "solapaments": solapaments[[
            "numero_factura", "data_inici", "data_fi",
            "inici_seguent", "diferencia_dies",
        ]].reset_index(drop=True),
        "resum": resum,
    }


# ================================================================
# 2. PREDICCIÓ DE L'IMPORT TOTAL DE FACTURA
# ================================================================


def construir_base_subministrament_agbar(
    factures_norm_df: pd.DataFrame,
    cobertura_minima: float = 0.90,
) -> pd.DataFrame:
    """
    Construeix una sèrie mensual de quota fixa, cost variable i consum
    d'Agbar a partir del desglossament verificat de les factures.

    Només utilitza factures ordinàries, no duplicades, posteriors a
    l'ocupació i amb lectura real. Els tres valors es distribueixen
    proporcionalment als dies del període amb el mateix criteri que
    la resta de l'històric econòmic.
    """
    columnes = [
        "companyia", "concepte", "mes", "dies_calendari", "dies_coberts",
        "cobertura", "factures_contribuents", "factures_sense_data_emissio",
        "import_ordinari_eur", "data_disponible", "solapament",
        "mes_apte_model",
    ]
    if factures_norm_df is None or factures_norm_df.empty:
        return pd.DataFrame()

    df = factures_norm_df.copy()
    companyia_col = (
        "companyia_normalitzada"
        if "companyia_normalitzada" in df.columns else "companyia"
    )
    df = df[
        df[companyia_col].astype(str).str.strip().str.lower()
        .str.contains("agbar|aigues|aigües", regex=True)
    ].copy()

    if "tipus_factura_normalitzat" in df.columns:
        df = df[df["tipus_factura_normalitzat"].eq("ordinaria")].copy()
    elif "tipus_factura" in df.columns:
        df = df[df["tipus_factura"].astype(str).str.lower().eq("ordinaria")].copy()
    if "fase_ocupacio" in df.columns:
        df = df[df["fase_ocupacio"].eq("ocupacio")].copy()
    if "duplicat_exclos" in df.columns:
        df = df[~_bool_series(df["duplicat_exclos"])].copy()
    if "tipus_lectura_normalitzat" in df.columns:
        df = df[df["tipus_lectura_normalitzat"].eq("real")].copy()
    elif "tipus_lectura" in df.columns:
        df = df[df["tipus_lectura"].astype(str).str.lower().eq("real")].copy()

    registres = []
    camps = {
        "quota_fixa": "import_quota_servei_aigua",
        "import_variable": "import_consum_variable_aigua",
        "consum_m3": "consum_m3_detall_subministrament",
    }
    for _, row in df.iterrows():
        for concepte, camp in camps.items():
            valor = pd.to_numeric(pd.Series([row.get(camp)]), errors="coerce").iloc[0]
            if pd.isna(valor) or valor < 0:
                continue
            registres.append({
                "factura_id": row.get("factura_id"),
                "companyia": "Agbar",
                "numero_factura": row.get("numero_factura"),
                "concepte": concepte,
                "data_inici": row.get("data_inici"),
                "data_fi": row.get("data_fi"),
                "data_emissio": row.get("data_emissio"),
                "data_carrec": row.get("data_carrec"),
                "fase_ocupacio": row.get("fase_ocupacio", "ocupacio"),
                "tipus_factura": "ordinaria",
                "duplicat_exclos": row.get("duplicat_exclos", False),
                "import_eur": float(valor),
            })

    if not registres:
        return pd.DataFrame()
    mensual = construir_historic_mensual_economia_df(
        pd.DataFrame(registres), cobertura_minima=cobertura_minima
    )["mensual"]
    if mensual.empty:
        return pd.DataFrame()

    valors = mensual.pivot(
        index="mes", columns="concepte", values="import_ordinari_eur"
    )
    metadades = mensual.groupby("mes", as_index=True).agg(
        cobertura=("cobertura", "min"),
        mes_apte_model=("mes_apte_model", "all"),
        data_disponible=("data_disponible", "max"),
        solapament=("solapament", "any"),
    )
    resultat = valors.join(metadades, how="inner").reset_index()
    requerides = ["quota_fixa", "import_variable", "consum_m3"]
    if not set(requerides).issubset(resultat.columns):
        return pd.DataFrame()
    resultat["preu_variable_eur_m3"] = (
        resultat["import_variable"]
        / resultat["consum_m3"].replace(0, float("nan"))
    )
    resultat["import_subministrament_eur"] = (
        resultat["quota_fixa"] + resultat["import_variable"]
    )
    resultat["companyia"] = "Agbar"
    return resultat.sort_values("mes").reset_index(drop=True)


def executar_backtesting_subministrament_agbar(
    base_subministrament_df: pd.DataFrame,
    mesos_objectiu=None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Compara, sobre els mateixos mesos objectiu:
      1) nivell recent directe: mediana dels tres últims imports mensuals;
      2) descomposició: última quota coneguda + consum recent (mediana de
         tres mesos) multiplicat per l'últim preu variable conegut.

    Només utilitza informació disponible el primer dia del mes objectiu.
    """
    columnes = [
        "mes", "model", "import_real_eur", "import_predicte_eur",
        "error_eur", "error_absolut_eur", "error_pct",
        "quota_utilitzada_eur", "consum_previst_m3",
        "preu_variable_utilitzat_eur_m3", "mesos_entrenament",
        "ultima_data_disponible",
    ]
    if base_subministrament_df is None or base_subministrament_df.empty:
        return pd.DataFrame(columns=columnes), pd.DataFrame()

    df = base_subministrament_df.copy()
    df["mes"] = pd.to_datetime(df["mes"], errors="coerce")
    df["data_disponible"] = pd.to_datetime(df["data_disponible"], errors="coerce")
    for c in ["quota_fixa", "import_variable", "consum_m3",
              "preu_variable_eur_m3", "import_subministrament_eur",
              "cobertura"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["mes_apte_model"] = _bool_series(df["mes_apte_model"])
    valid = df[
        df["mes_apte_model"] & df["cobertura"].ge(0.90)
        & df["data_disponible"].notna()
        & df["import_subministrament_eur"].notna()
    ].copy()

    objectius = sorted(valid["mes"].dropna().unique())
    if mesos_objectiu is not None:
        objectius = sorted(set(objectius).intersection(
            pd.to_datetime(pd.Series(list(mesos_objectiu)), errors="coerce").dropna()
        ))

    registres = []
    for mes in objectius:
        origen = pd.Timestamp(mes)
        historic = valid[
            valid["mes"].lt(origen)
            & valid["data_disponible"].le(origen)
        ].sort_values("mes")
        recents = historic.tail(3)
        consecutius = (
            len(recents) == 3
            and recents["mes"].dt.to_period("M").astype("int64")
            .diff().dropna().eq(1).all()
        )
        if not consecutius:
            continue
        objectiu = valid[valid["mes"].eq(origen)]
        if objectiu.empty:
            continue
        real = float(objectiu["import_subministrament_eur"].iloc[0])

        pred_directa = float(recents["import_subministrament_eur"].median())
        quota_row = historic.dropna(subset=["quota_fixa"]).tail(1)
        tarifa_row = historic.dropna(subset=["preu_variable_eur_m3"]).tail(1)
        consums = historic.dropna(subset=["consum_m3"]).tail(3)
        if quota_row.empty or tarifa_row.empty or len(consums) != 3:
            continue
        mesos_cons = consums["mes"].dt.to_period("M").astype("int64")
        if not mesos_cons.diff().dropna().eq(1).all():
            continue

        quota = float(quota_row["quota_fixa"].iloc[0])
        preu = float(tarifa_row["preu_variable_eur_m3"].iloc[0])
        consum = float(consums["consum_m3"].median())
        pred_formula = quota + consum * preu
        disponible = max(
            quota_row["data_disponible"].iloc[0],
            tarifa_row["data_disponible"].iloc[0],
            consums["data_disponible"].max(),
        )

        for model, estimat in [
            ("subministrament_directe_nivell_recent", pred_directa),
            ("quota_mes_consum_per_tarifa", pred_formula),
        ]:
            error = estimat - real
            registres.append({
                "mes": origen,
                "model": model,
                "import_real_eur": real,
                "import_predicte_eur": estimat,
                "error_eur": error,
                "error_absolut_eur": abs(error),
                "error_pct": error / real * 100 if real else float("nan"),
                "quota_utilitzada_eur": quota if model == "quota_mes_consum_per_tarifa" else float("nan"),
                "consum_previst_m3": consum if model == "quota_mes_consum_per_tarifa" else float("nan"),
                "preu_variable_utilitzat_eur_m3": preu if model == "quota_mes_consum_per_tarifa" else float("nan"),
                "mesos_entrenament": len(historic),
                "ultima_data_disponible": disponible,
            })

    detall = pd.DataFrame(registres, columns=columnes)
    if detall.empty:
        return detall, pd.DataFrame()
    resum = detall.groupby("model", as_index=False).agg(
        prediccions=("error_absolut_eur", "count"),
        mae_eur=("error_absolut_eur", "mean"),
        mape_pct=("error_pct", lambda s: s.abs().mean()),
        biaix_eur=("error_eur", "mean"),
        error_absolut_total_eur=("error_absolut_eur", "sum"),
        import_real_total_eur=("import_real_eur", "sum"),
    )
    resum["wape_pct"] = (
        100 * resum["error_absolut_total_eur"]
        / resum["import_real_total_eur"].replace(0, float("nan"))
    )
    return detall, resum.sort_values("wape_pct").reset_index(drop=True)


def construir_base_prediccio_imports(
    factures_norm_df: pd.DataFrame,
    cobertura_minima: float = 0.90,
) -> pd.DataFrame:
    """
    Construeix una sèrie mensual d'import total per companyia.

    A diferència de economia_df, que desglossa Agbar per conceptes,
    aquesta base utilitza import_total per a totes les companyies.
    Això permet comparar una primera predicció homogènia de l'import
    total de factura abans d'afegir models per components.
    """
    if factures_norm_df is None or factures_norm_df.empty:
        return pd.DataFrame()

    columnes = [
        "factura_id", "companyia", "numero_factura",
        "data_inici", "data_fi", "data_emissio", "data_carrec",
        "fase_ocupacio", "tipus_factura", "duplicat_exclos",
        "import_eur",
    ]
    df = factures_norm_df.copy()

    if "companyia_normalitzada" in df.columns:
        df["companyia"] = df["companyia_normalitzada"]
    elif "companyia" not in df.columns:
        raise ValueError("Falta companyia_normalitzada o companyia.")

    if "tipus_factura_normalitzat" in df.columns:
        df["tipus_factura"] = df["tipus_factura_normalitzat"]
    elif "tipus_factura" not in df.columns:
        df["tipus_factura"] = "no_identificada"

    if "import_total" not in df.columns:
        raise ValueError("Falta la columna import_total.")

    df["import_eur"] = pd.to_numeric(df["import_total"], errors="coerce")
    for columna in columnes:
        if columna not in df.columns:
            df[columna] = pd.NA

    df["concepte"] = "import_total"
    return construir_historic_mensual_economia_df(
        df[columnes + ["concepte"]],
        cobertura_minima=cobertura_minima,
    )["mensual"].rename(columns={
        "import_ordinari_eur": "import_observat_eur",
        "mes_apte_model": "mes_apte",
    })


def _preveure_import_des_de_historic(
    historic: pd.DataFrame,
    mes_objectiu: pd.Timestamp,
) -> dict:
    """Calcula dues referències simples sense extrapolar tendències."""
    historic = historic.sort_values("mes").copy()
    recents = historic.tail(3)
    mesos_recents_consecutius = (
        len(recents) == 3
        and recents["mes"].dt.to_period("M").astype("int64").diff().dropna().eq(1).all()
    )
    prediccio_recent = (
        float(recents["import_observat_eur"].median())
        if mesos_recents_consecutius else float("nan")
    )

    mateix_mes = historic[
        historic["mes"].dt.month.eq(mes_objectiu.month)
    ]
    prediccio_estacional = (
        float(mateix_mes["import_observat_eur"].median())
        if len(mateix_mes) >= 3 else float("nan")
    )

    return {
        "prediccio_recent_eur": prediccio_recent,
        "prediccio_estacional_eur": prediccio_estacional,
        "observacions_entrenament": len(historic),
        "observacions_mateix_mes": len(mateix_mes),
        "mesos_recents_utilitzats": tuple(
            recents["mes"].dt.strftime("%Y-%m").tolist()
        ),
        "ultim_mes_entrenament": (
            historic["mes"].max() if not historic.empty else pd.NaT
        ),
        "ultima_data_disponible": (
            historic["data_disponible"].max()
            if not historic.empty else pd.NaT
        ),
    }


def preveure_import_mensual(
    base_prediccio_df: pd.DataFrame,
    mes_objectiu,
    data_origen=None,
) -> pd.DataFrame:
    """
    Prediu l'import total per companyia per al mes objectiu.

    Només utilitza mesos anteriors al mes objectiu que ja fossin
    disponibles en la data_origen. Per defecte, l'origen és el primer
    dia del mes objectiu.
    """
    if base_prediccio_df is None or base_prediccio_df.empty:
        return pd.DataFrame()

    target = pd.Timestamp(mes_objectiu).to_period("M").to_timestamp()
    origen = (
        pd.Timestamp(data_origen)
        if data_origen is not None
        else target
    )

    df = base_prediccio_df.copy()
    df["mes"] = pd.to_datetime(df["mes"], errors="coerce")
    df["data_disponible"] = pd.to_datetime(
        df["data_disponible"], errors="coerce"
    )
    df["import_observat_eur"] = pd.to_numeric(
        df["import_observat_eur"], errors="coerce"
    )

    resultats = []
    for companyia, grup in df.groupby("companyia", dropna=False):
        historic = grup[
            grup["mes"].lt(target)
            & grup["mes_apte"].fillna(False)
            & grup["data_disponible"].notna()
            & grup["data_disponible"].le(origen)
            & grup["import_observat_eur"].notna()
        ].copy()

        resultats.append({
            "companyia": companyia,
            "mes_objectiu": target,
            "data_origen": origen,
            **_preveure_import_des_de_historic(historic, target),
        })

    return pd.DataFrame(resultats)


def executar_backtesting_imports(
    base_prediccio_df: pd.DataFrame,
    data_inici=None,
    data_fi=None,
    cobertura_minima: float = 0.90,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Backtesting rolling-origin mensual.

    Per a cada mes objectiu, el model només veu imports de mesos
    anteriors que ja tenien data_disponible <= primer dia del target.
    """
    if base_prediccio_df is None or base_prediccio_df.empty:
        return pd.DataFrame(), pd.DataFrame()

    df = base_prediccio_df.copy()
    df["mes"] = pd.to_datetime(df["mes"], errors="coerce")
    df["import_observat_eur"] = pd.to_numeric(
        df["import_observat_eur"], errors="coerce"
    )

    objectius = (
        df[
            df["mes_apte"].fillna(False)
            & df["cobertura"].ge(cobertura_minima)
            & df["import_observat_eur"].notna()
        ]["mes"]
        .dropna()
        .drop_duplicates()
        .sort_values()
    )
    if data_inici is not None:
        inici = pd.Timestamp(data_inici).to_period("M").to_timestamp()
        objectius = objectius[objectius.ge(inici)]
    if data_fi is not None:
        fi = pd.Timestamp(data_fi).to_period("M").to_timestamp()
        objectius = objectius[objectius.le(fi)]

    registres = []
    for mes in objectius:
        prediccions = preveure_import_mensual(
            df, mes, data_origen=mes
        )
        # El mes objectiu també ha de ser una observació apta.
        # Una altra companyia pot fer que el mes entri al conjunt global
        # d'objectius, però això no valida necessàriament totes les sèries.
        mascara_reals = (
            df["mes"].eq(mes)
            & df["mes_apte"].fillna(False)
            & df["cobertura"].ge(cobertura_minima)
            & df["import_observat_eur"].notna()
        )
        reals = df.loc[
            mascara_reals,
            ["companyia", "import_observat_eur"],
        ]
        if prediccions.empty or reals.empty:
            continue

        comparacio = prediccions.merge(
            reals, on="companyia", how="inner"
        )
        for _, fila in comparacio.iterrows():
            for model, columna in [
                ("nivell_recent", "prediccio_recent_eur"),
                ("estacional_mateix_mes", "prediccio_estacional_eur"),
            ]:
                estimat = fila[columna]
                real = fila["import_observat_eur"]
                valid = pd.notna(estimat) and pd.notna(real)
                error = float(estimat - real) if valid else float("nan")
                registres.append({
                    "companyia": fila["companyia"],
                    "mes": mes,
                    "model": model,
                    "import_real_eur": real,
                    "import_predicte_eur": estimat,
                    "error_eur": error,
                    "error_absolut_eur": abs(error) if valid else float("nan"),
                    "error_pct": (
                        error / real * 100
                        if valid and real != 0 else float("nan")
                    ),
                    "observacions_entrenament": fila[
                        "observacions_entrenament"
                    ],
                    "ultima_data_disponible": fila[
                        "ultima_data_disponible"
                    ],
                })

    detall = pd.DataFrame(registres)
    if detall.empty:
        return detall, pd.DataFrame()

    valid = detall.dropna(subset=["error_absolut_eur"]).copy()
    if valid.empty:
        return detall, pd.DataFrame()

    resum = valid.groupby(
        ["companyia", "model"], as_index=False
    ).agg(
        prediccions=("error_absolut_eur", "count"),
        error_absolut_mitja_eur=("error_absolut_eur", "mean"),
        error_absolut_mitja_pct=("error_pct", lambda s: s.abs().mean()),
        biaix_eur=("error_eur", "mean"),
        import_real_total_eur=("import_real_eur", "sum"),
        error_absolut_total_eur=("error_absolut_eur", "sum"),
    )
    resum["error_absolut_ponderat_pct"] = (
        resum["error_absolut_total_eur"]
        / resum["import_real_total_eur"].replace(0, float("nan"))
        * 100
    )

    def qualitat_mostra(n):
        if n < 10:
            return "insuficient"
        if n < 20:
            return "exploratoria"
        if n < 30:
            return "provisional"
        if n < 50:
            return "raonable"
        return "amplia"

    resum["qualitat_mostra"] = resum["prediccions"].apply(
        qualitat_mostra
    )
    return detall, resum.sort_values(
        ["companyia", "error_absolut_mitja_eur"]
    ).reset_index(drop=True)
