"""Preparació i diagnòstic pur dels moviments econòmics originals."""

from __future__ import annotations

import math
import re
import unicodedata

import pandas as pd


COLUMNES_FONT_ESPERADES = [
    "Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Obs", "Import",
]
SERVEIS_CANONICS = ["Aigua", "Gas", "Electricitat", "WiFi"]
VERSIO_ESQUEMA_DIAGNOSTIC = 2
_ALIES_SERVEI = {
    "Aigua": [("aigua",), ("agua",), ("water",)],
    "Gas": [("gas",), ("gas", "natural")],
    "Electricitat": [
        ("electricitat",), ("electricidad",), ("electric",),
        ("llum",), ("luz",),
    ],
    "WiFi": [("wifi",), ("wi", "fi"), ("internet",), ("fibra",)],
}
_CAMPS_DERIVATS = {
    "referencia": "referencia_fila_lectura",
    "data": "data_registre_economic",
    "estat_data": "estat_data_registre_economic",
    "import": "import_normalitzat",
    "estat_import": "estat_import",
    "signe": "signe_import",
    "tipus": "tipus_normalitzat",
    "categoria": "categoria_normalitzada",
    "concepte": "concepte_normalitzat",
    "serveis": "serveis_candidats",
    "servei": "servei_candidat",
    "prioritat_servei": "tipus_candidat_servei",
    "sentit": "sentit_economic",
    "import_signe": "import_amb_signe_economic",
    "dia_1": "es_dia_1",
}


def _valor_absent(valor) -> bool:
    if valor is None:
        return True
    try:
        absent = pd.isna(valor)
        if isinstance(absent, bool):
            return absent
        return bool(absent)
    except (TypeError, ValueError):
        return False


def _text_normalitzat(valor):
    if _valor_absent(valor):
        return pd.NA
    text = unicodedata.normalize("NFKC", str(valor))
    return " ".join(text.strip().casefold().split())


def _clau_comparacio(text) -> str:
    if _valor_absent(text):
        return ""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _columnes_derivades_uniques(columnes_originals) -> dict[str, str]:
    ocupades = set(columnes_originals)
    resultat = {}
    for clau, nom_base in _CAMPS_DERIVATS.items():
        nom = nom_base
        sufix = 2
        while nom in ocupades:
            nom = f"{nom_base}_diagnostic_{sufix}"
            sufix += 1
        resultat[clau] = nom
        ocupades.add(nom)
    return resultat


def _classificar_concepte(concepte_normalitzat, categoria_normalitzada=None):
    clau = _clau_comparacio(concepte_normalitzat)
    clau_categoria = _clau_comparacio(categoria_normalitzada)
    tokens = f"{clau} {clau_categoria}".split()
    trobats = []
    for servei, alies in _ALIES_SERVEI.items():
        coincideix = any(
            any(tokens[i:i + len(alias)] == list(alias)
                for i in range(len(tokens) - len(alias) + 1))
            for alias in alies
        )
        if coincideix:
            trobats.append(servei)
    canonica = {
        "aigua": "Aigua",
        "gas": "Gas",
        "electricitat": "Electricitat",
        "wifi": "WiFi",
    }.get(clau)
    if len(trobats) != 1:
        return trobats, pd.NA, ("ambigui" if trobats else "no_detectat")
    servei = trobats[0]
    return trobats, servei, ("concepte_canonical" if canonica == servei else "possible_relacionat")


def preparar_moviments_economics(moviments_df: pd.DataFrame | None) -> pd.DataFrame:
    """Retorna una còpia amb columnes diagnòstiques, sense agrupar ni corregir.

    Les columnes originals i l'ordre de les files es conserven. Les referències
    de fila són ordinals d'aquesta lectura i no identificadors persistents.
    Les dates sempre s'anomenen ``data_registre_economic``; no s'interpreten
    com a dates de pagament bancari ni es reassignen al mes següent.
    """
    originals = (
        moviments_df.copy(deep=True)
        if isinstance(moviments_df, pd.DataFrame)
        else pd.DataFrame()
    )
    preparats = originals.copy(deep=True)
    camps = _columnes_derivades_uniques(preparats.columns)
    index = preparats.index

    def obtenir_columna(nom):
        if nom in originals.columns:
            return originals[nom].copy()
        return pd.Series(pd.NA, index=index, dtype="object")

    def afegir(clau, valors):
        if isinstance(valors, pd.Series) and valors.index.equals(index):
            preparats[camps[clau]] = valors.copy()
        else:
            preparats[camps[clau]] = pd.Series(list(valors), index=index)

    afegir("referencia", pd.Series(range(1, len(preparats) + 1), index=index, dtype="int64"))

    for original, clau in [
        ("Tipus", "tipus"), ("Categoria", "categoria"), ("Concepte", "concepte"),
    ]:
        afegir(clau, obtenir_columna(original).map(_text_normalitzat))

    date_parts = ["Any", "Mes", "Dia"]
    missing_date_columns = [column for column in date_parts if column not in originals.columns]
    dates = []
    date_status = []
    if missing_date_columns:
        dates = [pd.NaT] * len(preparats)
        date_status = ["esquema_incomplet"] * len(preparats)
    else:
        year_series, month_series, day_series = [obtenir_columna(c) for c in date_parts]
        for year_raw, month_raw, day_raw in zip(
            year_series.tolist(), month_series.tolist(), day_series.tolist()
        ):
            raw_parts = [year_raw, month_raw, day_raw]
            if any(_valor_absent(value) or str(value).strip() == "" for value in raw_parts):
                dates.append(pd.NaT)
                date_status.append("absent")
                continue
            numeric_parts = [pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
                             for value in raw_parts]
            if any(
                _valor_absent(value)
                or isinstance(value, bool)
                or not math.isfinite(float(value))
                or not float(value).is_integer()
                for value in numeric_parts
            ):
                dates.append(pd.NaT)
                date_status.append("invalid")
                continue
            try:
                date_value = pd.Timestamp(
                    year=int(numeric_parts[0]),
                    month=int(numeric_parts[1]),
                    day=int(numeric_parts[2]),
                )
            except (TypeError, ValueError, OverflowError):
                dates.append(pd.NaT)
                date_status.append("invalid")
            else:
                dates.append(date_value)
                date_status.append("valid")
    parsed_dates = pd.Series(pd.to_datetime(dates, errors="coerce"), index=index)
    afegir("data", parsed_dates)
    afegir("estat_data", date_status)
    afegir("dia_1", parsed_dates.notna() & parsed_dates.dt.day.eq(1).fillna(False))

    import_column_present = "Import" in originals.columns
    import_raw = obtenir_columna("Import")
    import_numeric = pd.to_numeric(import_raw, errors="coerce")
    import_values = []
    import_status = []
    signs = []
    for raw, numeric in zip(import_raw.tolist(), import_numeric.tolist()):
        if not import_column_present:
            status = "esquema_incomplet"
            value = float("nan")
        elif _valor_absent(raw) or str(raw).strip() == "":
            status = "absent"
            value = float("nan")
        elif isinstance(raw, bool) or _valor_absent(numeric) or not math.isfinite(float(numeric)):
            status = "invalid"
            value = float("nan")
        else:
            status = "valid"
            value = float(numeric)
        import_values.append(value)
        import_status.append(status)
        signs.append(
            "absent" if status in {"absent", "esquema_incomplet"} else
            "invalid" if status == "invalid" else
            "positive" if value > 0 else "negative" if value < 0 else "zero"
        )
    afegir("import", pd.Series(import_values, index=index, dtype="float64"))
    afegir("estat_import", import_status)
    afegir("signe", signs)

    type_norm = obtenir_columna("Tipus").map(_text_normalitzat)
    category_norm = obtenir_columna("Categoria").map(_text_normalitzat)
    concept_norm = obtenir_columna("Concepte").map(_text_normalitzat)
    service_values = []
    service_candidates = []
    service_priority = []
    economic_sense = []
    for type_value, category_value, concept_value in zip(
        type_norm.tolist(), category_norm.tolist(), concept_norm.tolist()
    ):
        type_key = "" if _valor_absent(type_value) else str(type_value)
        category_key = "" if _valor_absent(category_value) else str(category_value)
        candidates, service, status = _classificar_concepte(
            concept_value, category_value
        )
        service_values.append(service)
        service_candidates.append(", ".join(candidates) if candidates else pd.NA)
        is_priority = (
            status == "concepte_canonical"
            and type_key == "fixe"
            and category_key == "serveis"
        )
        is_service_income = type_key == "income" and not _valor_absent(service)
        service_priority.append(
            "prioritari" if is_priority else
            "ingres_associat" if is_service_income else status
        )
        economic_sense.append(
            "entrada" if type_key == "income" else
            "sortida" if type_key == "fixe" else
            "no_determinat"
        )
    afegir("serveis", service_candidates)
    afegir("servei", service_values)
    afegir("prioritat_servei", service_priority)
    afegir("sentit", economic_sense)
    signed_imports = [
        abs(value) if sense == "sortida" else
        -abs(value) if sense == "entrada" else float("nan")
        for value, status, sense in zip(import_values, import_status, economic_sense)
        if status == "valid"
    ]
    signed_imports_by_row = []
    signed_iterator = iter(signed_imports)
    for status in import_status:
        signed_imports_by_row.append(
            next(signed_iterator) if status == "valid" else float("nan")
        )
    afegir("import_signe", pd.Series(signed_imports_by_row, index=index, dtype="float64"))
    preparats.attrs["columnes_esquema_absents"] = [
        column for column in COLUMNES_FONT_ESPERADES
        if column not in originals.columns
    ]
    preparats.attrs["columnes_diagnostiques"] = camps
    return preparats


def diagnosticar_moviments_economics(
    moviments_df: pd.DataFrame | None,
) -> dict[str, object]:
    """Retorna taules de qualitat i inventari; mai no modifica ni agrega la font."""
    preparats = preparar_moviments_economics(moviments_df)
    camps = preparats.attrs["columnes_diagnostiques"]
    absent_schema = preparats.attrs["columnes_esquema_absents"]
    index = preparats.index
    n = len(preparats)

    def col(clau):
        return preparats[camps[clau]]

    def original(nom):
        if nom in preparats.columns:
            return preparats[nom]
        return pd.Series(pd.NA, index=index, dtype="object")

    def suma_valids(series):
        valids = pd.to_numeric(series, errors="coerce")
        valids = valids.map(
            lambda value: value if pd.notna(value) and math.isfinite(float(value)) else float("nan")
        )
        return float(valids.sum(min_count=1)) if valids.notna().any() else None

    def aggregate(frame, group_columns):
        columnes_sortida = group_columns + [
            "moviments", "imports_valids", "imports_absents", "imports_invalids",
            "import_total_valid", "total_parcial", "positius", "negatius", "zeros",
            "moviments_sortida", "import_total_sortides",
            "moviments_entrada", "import_total_entrades",
            "saldo_net_registrat", "moviments_sentit_no_determinat",
            "saldo_net_parcial",
        ]
        if frame.empty:
            return pd.DataFrame(columns=columnes_sortida)
        resultats = []
        for key, group in frame.groupby(group_columns, dropna=False, sort=True):
            key_values = key if isinstance(key, tuple) else (key,)
            valid_mask = group["_estat_import"].eq("valid")
            absent_mask = group["_estat_import"].eq("absent")
            invalid_mask = group["_estat_import"].isin(["invalid", "esquema_incomplet"])
            sortida_mask = group["_sentit"].eq("sortida")
            entrada_mask = group["_sentit"].eq("entrada")
            sentit_valid_mask = group["_import_amb_signe"].notna()
            result = dict(zip(group_columns, key_values))
            result.update({
                "moviments": len(group),
                "imports_valids": int(valid_mask.sum()),
                "imports_absents": int(absent_mask.sum()),
                "imports_invalids": int(invalid_mask.sum()),
                "import_total_valid": suma_valids(group.loc[valid_mask, "_import"]),
                "total_parcial": bool(absent_mask.any() or invalid_mask.any()),
                "positius": int(group["_signe"].eq("positive").sum()),
                "negatius": int(group["_signe"].eq("negative").sum()),
                "zeros": int(group["_signe"].eq("zero").sum()),
                "moviments_sortida": int(sortida_mask.sum()),
                "import_total_sortides": suma_valids(
                    group.loc[sortida_mask & valid_mask, "_import"].abs()
                ),
                "moviments_entrada": int(entrada_mask.sum()),
                "import_total_entrades": suma_valids(
                    group.loc[entrada_mask & valid_mask, "_import"].abs()
                ),
                "saldo_net_registrat": suma_valids(
                    group.loc[sentit_valid_mask, "_import_amb_signe"]
                ),
                "moviments_sentit_no_determinat": int(
                    group["_sentit"].eq("no_determinat").sum()
                ),
                "saldo_net_parcial": bool(
                    group["_sentit"].eq("no_determinat").any()
                    or absent_mask.any() or invalid_mask.any()
                ),
            })
            resultats.append(result)
        return pd.DataFrame(resultats, columns=columnes_sortida)

    # Una taula posicional interna evita canviar l'índex o duplicar files quan
    # el DataFrame original té índexs repetits.
    work = pd.DataFrame({
        "_referencia": col("referencia").tolist(),
        "_data": col("data").tolist(),
        "_estat_data": col("estat_data").tolist(),
        "_import": col("import").tolist(),
        "_estat_import": col("estat_import").tolist(),
        "_signe": col("signe").tolist(),
        "_sentit": col("sentit").tolist(),
        "_import_amb_signe": col("import_signe").tolist(),
        "_servei": col("servei").tolist(),
        "_prioritat": col("prioritat_servei").tolist(),
        "_tipus_norm": col("tipus").tolist(),
        "_categoria_norm": col("categoria").tolist(),
        "_concepte_norm": col("concepte").tolist(),
        "_tipus_raw": original("Tipus").tolist(),
        "_categoria_raw": original("Categoria").tolist(),
        "_concepte_raw": original("Concepte").tolist(),
    })
    work["_any"] = work["_data"].map(lambda value: value.year if pd.notna(value) else pd.NA)
    work["_mes"] = work["_data"].map(lambda value: value.month if pd.notna(value) else pd.NA)
    work["_dia"] = work["_data"].map(lambda value: value.day if pd.notna(value) else pd.NA)
    work["_candidat"] = work["_prioritat"].isin(
        ["prioritari", "possible_relacionat", "ambigui", "ingres_associat"]
    )

    valid_dates = col("data").dropna()
    imports_valids = col("import").where(col("estat_import").eq("valid"))
    date_status = col("estat_data")
    import_status = col("estat_import")
    obs = original("Obs")
    obs_present = obs.notna() & obs.astype("string").str.strip().ne("").fillna(False)
    summary = pd.DataFrame([{
        "moviments_originals": n,
        "data_minima": valid_dates.min() if not valid_dates.empty else pd.NaT,
        "data_maxima": valid_dates.max() if not valid_dates.empty else pd.NaT,
        "dates_valides": int(date_status.eq("valid").sum()),
        "dates_absents": int(date_status.eq("absent").sum()),
        "dates_invalides": int(date_status.eq("invalid").sum()),
        "dates_esquema_incomplet": int(date_status.eq("esquema_incomplet").sum()),
        "imports_valids": int(import_status.eq("valid").sum()),
        "imports_absents": int(import_status.eq("absent").sum()),
        "imports_invalids": int(import_status.eq("invalid").sum()),
        "imports_esquema_incomplet": int(import_status.eq("esquema_incomplet").sum()),
        "import_total_valid": suma_valids(imports_valids),
        "total_imports_parcial": bool(import_status.ne("valid").any()),
        "camps_esquema_absents": ", ".join(absent_schema),
        "obs_amb_valor": int(obs_present.sum()),
        "obs_sense_valor": n - int(obs_present.sum()),
    }])

    coverage_rows = []
    for field in COLUMNES_FONT_ESPERADES:
        field_values = original(field)
        present = field_values.notna() & field_values.astype("string").str.strip().ne("").fillna(False)
        coverage_rows.append({
            "camp": field,
            "columna_present": field in preparats.columns,
            "moviments_amb_valor": int(present.sum()),
            "moviments_sense_valor": n - int(present.sum()),
            "cobertura_percent": 100 * int(present.sum()) / n if n else None,
        })
    coverage_rows.extend([
        {
            "camp": "data_registre_economic",
            "columna_present": True,
            "moviments_amb_valor": int(date_status.eq("valid").sum()),
            "moviments_sense_valor": n - int(date_status.eq("valid").sum()),
            "cobertura_percent": 100 * int(date_status.eq("valid").sum()) / n if n else None,
        },
        {
            "camp": "import_normalitzat",
            "columna_present": True,
            "moviments_amb_valor": int(import_status.eq("valid").sum()),
            "moviments_sense_valor": n - int(import_status.eq("valid").sum()),
            "cobertura_percent": 100 * int(import_status.eq("valid").sum()) / n if n else None,
        },
    ])
    coverage = pd.DataFrame(coverage_rows)

    type_distribution = aggregate(work, ["_tipus_raw"])
    type_distribution = type_distribution.rename(columns={"_tipus_raw": "Tipus"})
    inventory = aggregate(work, ["_tipus_raw", "_categoria_raw", "_concepte_raw"])
    inventory = inventory.rename(columns={
        "_tipus_raw": "Tipus", "_categoria_raw": "Categoria",
        "_concepte_raw": "Concepte",
    })

    candidates = preparats.loc[work["_candidat"].to_numpy()].copy()
    candidate_work = work.loc[work["_candidat"]].copy()
    candidate_dated = candidate_work.loc[candidate_work["_data"].notna()].copy()
    service_history = aggregate(candidate_dated, ["_servei", "_any", "_mes"])
    service_history = service_history.rename(columns={
        "_servei": "servei_candidat", "_any": "any", "_mes": "mes",
    }).sort_values(["any", "mes", "servei_candidat"], na_position="last") if not service_history.empty else service_history.rename(columns={
        "_servei": "servei_candidat", "_any": "any", "_mes": "mes",
    })

    day_distribution = aggregate(candidate_work.loc[candidate_work["_dia"].notna()], ["_servei", "_dia"])
    day_distribution = day_distribution.rename(columns={"_servei": "servei_candidat", "_dia": "dia_mes"})
    day1_work = candidate_work.loc[candidate_work["_dia"].eq(1)].copy()
    day1_year = aggregate(day1_work, ["_any", "_servei"]).rename(columns={
        "_any": "any", "_servei": "servei_candidat",
    }).sort_values(["any", "servei_candidat"], na_position="last") if not day1_work.empty else aggregate(day1_work, ["_any", "_servei"]).rename(columns={
        "_any": "any", "_servei": "servei_candidat",
    })

    quality_rows = []
    for pos in range(n):
        d_status = date_status.iloc[pos]
        i_status = import_status.iloc[pos]
        if d_status != "valid" or i_status != "valid":
            quality_rows.append({
                "referencia_fila_lectura": col("referencia").iloc[pos],
                "estat_data_registre_economic": d_status,
                "estat_import": i_status,
                "tipus": original("Tipus").iloc[pos],
                "categoria": original("Categoria").iloc[pos],
                "concepte": original("Concepte").iloc[pos],
            })
    data_import_quality = pd.DataFrame(quality_rows, columns=[
        "referencia_fila_lectura", "estat_data_registre_economic", "estat_import",
        "tipus", "categoria", "concepte",
    ])

    signature_mask = date_status.eq("valid") & import_status.eq("valid")
    signature = work.loc[signature_mask, [
        "_data", "_import", "_tipus_norm", "_categoria_norm", "_concepte_norm",
    ]].copy()
    signature["_referencia"] = work.loc[signature_mask, "_referencia"]
    repetitions = []
    if not signature.empty:
        signature_cols = ["_data", "_import", "_tipus_norm", "_categoria_norm", "_concepte_norm"]
        for keys, group in signature.groupby(signature_cols, dropna=False, sort=True):
            if len(group) < 2:
                continue
            key_values = keys if isinstance(keys, tuple) else (keys,)
            repetitions.append({
                "data_registre_economic": key_values[0],
                "import_normalitzat": key_values[1],
                "tipus_normalitzat": key_values[2],
                "categoria_normalitzada": key_values[3],
                "concepte_normalitzat": key_values[4],
                "moviments": len(group),
                "referencies_lectura": ", ".join(map(str, group["_referencia"].tolist())),
            })
    potential_repetitions = pd.DataFrame(repetitions, columns=[
        "data_registre_economic", "import_normalitzat", "tipus_normalitzat",
        "categoria_normalitzada", "concepte_normalitzat", "moviments",
        "referencies_lectura",
    ])

    variant_work = work.loc[
        work["_candidat"] & work["_prioritat"].ne("prioritari")
    ]
    variant_summary = aggregate(
        variant_work, ["_servei", "_tipus_raw", "_categoria_raw", "_concepte_raw"]
    ).rename(columns={
        "_servei": "servei_candidat", "_tipus_raw": "Tipus",
        "_categoria_raw": "Categoria", "_concepte_raw": "Concepte",
    })

    def detailed(frame):
        fields = [
            camps["referencia"], camps["data"], "Import", "Tipus", "Categoria",
            "Concepte", "Obs", camps["import"], camps["estat_import"],
            camps["signe"], camps["serveis"], camps["servei"],
            camps["prioritat_servei"], camps["sentit"],
            camps["import_signe"], camps["dia_1"],
        ]
        result = frame[[field for field in fields if field in frame.columns]].copy()
        rename = {
            camps["referencia"]: "referencia_fila_lectura",
            camps["data"]: "data_registre_economic",
            camps["import"]: "import_normalitzat",
            camps["estat_import"]: "estat_import",
            camps["signe"]: "signe_import",
            camps["serveis"]: "serveis_candidats",
            camps["servei"]: "servei_candidat",
            camps["prioritat_servei"]: "tipus_candidat_servei",
            camps["sentit"]: "sentit_economic",
            camps["import_signe"]: "import_amb_signe_economic",
            camps["dia_1"]: "es_dia_1",
        }
        return result.rename(columns=rename)

    return {
        "moviments_preparats": preparats,
        "columnes_derivades": camps,
        "columnes_esquema_absents": absent_schema,
        "resum_general": summary,
        "cobertura_camps": coverage,
        "distribucio_tipus": type_distribution,
        "inventari_tipus_categoria_concepte": inventory,
        "variants_serveis": variant_summary,
        "moviments_candidats": detailed(candidates),
        "historics_serveis": service_history,
        "distribucio_dia_mes_servei": day_distribution,
        "resum_dia_1_per_any_servei": day1_year,
        "moviments_serveis_dia_1": detailed(preparats.loc[
            col("dia_1").to_numpy() & work["_candidat"].to_numpy()
        ]),
        "qualitat_dates_imports": data_import_quality,
        "repeticions_potencials": potential_repetitions,
    }
