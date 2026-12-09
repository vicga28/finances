"""Adaptadors purs als models baseline i marges existents.

No llegeix dades: els DataFrames s'injecten a les funcions. La visualització ha
de continuar etiquetant les sortides com a prediccions registrades, no pagaments
bancaris confirmats.
"""
import pandas as pd


_BASELINE = {
    "Aigua": ("periodicitat_bimestral_fase_inferida", "mediana_ultims_6_pagaments"),
    "Electricitat": ("periodicitat_mensual", "mediana_ultims_3_pagaments"),
    "Gas": ("periodicitat_bimestral_fase_inferida", "mediana_ultims_3_pagaments"),
    "WiFi": ("periodicitat_mensual", "ultim_pagament_valid"),
}


def preveure_baseline_pagaments(
    moviments_df: pd.DataFrame, *, data_referencia, horitzo_meses: int = 12,
    retard_mesos_complets: int = 1,
) -> pd.DataFrame:
    """Crida el baseline de pagaments consolidat i en selecciona la configuració vigent."""
    from historic_pagaments import construir_historic_pagaments
    from prediccio_pagaments import predecir_pagaments

    historic = construir_historic_pagaments(
        moviments_df, data_referencia=data_referencia,
        retard_mesos_complets=retard_mesos_complets,
    )
    result = predecir_pagaments(historic, data_referencia=data_referencia,
                                horitzo_meses=horitzo_meses)
    predictions = result.get("prediccions_mensuals", pd.DataFrame()).copy(deep=True)
    if predictions.empty:
        return pd.DataFrame(columns=["servei", "data_origen", "mes_objectiu", "horitzo_meses",
                                     "model_ocurrencia", "model_import", "import_prediccio_eur",
                                     "pagament_confirmat", "procedencia"])
    rows = []
    for service, (occurrence_model, amount_model) in _BASELINE.items():
        group = predictions.loc[
            predictions["servei"].eq(service)
            & predictions["model_ocurrencia"].eq(occurrence_model)
            & predictions["model_import"].eq(amount_model)
        ]
        for _, row in group.iterrows():
            target = pd.Timestamp(row["mes_objectiu"])
            origin = pd.Timestamp(row["data_referencia"])
            rows.append({
                "servei": service, "data_origen": origin, "mes_objectiu": target,
                "horitzo_meses": (target.to_period("M") - origin.to_period("M")).n,
                "model_ocurrencia": occurrence_model, "model_import": amount_model,
                "probabilitat_ocurrencia": row.get("probabilitat_ocurrencia_sortida"),
                "import_prediccio_eur": row.get("import_calendari_mes_probable_eur"),
                "pagament_confirmat": False,
                "procedencia": "baseline existent sobre moviments econòmics normalitzats",
                "limitacions": row.get("limitacions"),
            })
    return pd.DataFrame(rows)


def preveure_consum_amb_model_existent(
    base_prediccio_df: pd.DataFrame, *, mes_objectiu, data_origen,
    politica_disponibilitat: str,
    origen_camp_data_disponible: str,
) -> pd.DataFrame:
    """Adapta el predictor mensual existent després d'un filtratge explícit as-of.

    La procedència del camp ``data_disponible`` s'ha de declarar. Aquest
    adaptador rebutja una etiqueta estricta si la base utilitza data d'emissió.
    """
    from prediccio_consum import preveure_consum_mensual

    allowed = {"acreditada": "data_disponibilitat", "emissio_aproximada": "data_emissio"}
    if politica_disponibilitat not in allowed:
        raise ValueError("política temporal desconeguda")
    if origen_camp_data_disponible != allowed[politica_disponibilitat]:
        raise ValueError("la procedència declarada no correspon a la política temporal")
    required = {"mes", "mes_apte", "data_disponible"}
    if not isinstance(base_prediccio_df, pd.DataFrame) or not required.issubset(base_prediccio_df.columns):
        raise ValueError(f"base de consum ha de contenir {sorted(required)}")
    origin = pd.Timestamp(data_origen)
    target = pd.Timestamp(mes_objectiu).to_period("M").to_timestamp()
    frame = base_prediccio_df.copy(deep=True)
    frame["mes"] = pd.to_datetime(frame["mes"], errors="coerce")
    frame["data_disponible"] = pd.to_datetime(frame["data_disponible"], errors="coerce")
    frame = frame.loc[
        frame["mes"].lt(target)
        & frame["mes_apte"].fillna(False)
        & frame["data_disponible"].notna()
        & frame["data_disponible"].le(origin)
    ].copy()
    result = preveure_consum_mensual(frame, target, data_origen=origin)
    result["politica_disponibilitat"] = politica_disponibilitat
    result["origen_camp_data_disponible"] = origen_camp_data_disponible
    result["estat_model_explicatiu"] = "baseline_consum_reutilitzat_no_model_economic"
    return result


def afegir_marges_incertesa(
    predictions_df: pd.DataFrame, residus_resum_df: pd.DataFrame | None, *,
    columna_central: str = "import_prediccio_eur",
    columna_representacio: str = "import_calendari_modal",
    retard_mesos_complets: int = 1,
) -> pd.DataFrame:
    """Aplica marges existents només quan el resum de residus compatible existeix."""
    from incertesa_pagaments import aplicar_marge

    if not isinstance(predictions_df, pd.DataFrame):
        return pd.DataFrame()
    result = predictions_df.copy(deep=True)
    if "marge_central_inferior_eur" not in result:
        result["marge_central_inferior_eur"] = pd.NA
        result["marge_central_superior_eur"] = pd.NA
        result["marge_ampli_inferior_eur"] = pd.NA
        result["marge_ampli_superior_eur"] = pd.NA
        result["estat_marge"] = "marge_no_disponible"
    if not isinstance(residus_resum_df, pd.DataFrame) or residus_resum_df.empty:
        return result
    required = {"servei", "lead_mensual", "retard_mesos_complets", "representacio"}
    if not required.issubset(residus_resum_df.columns):
        raise ValueError(f"resums de residus han de contenir {sorted(required)}")
    if not {"servei", "horitzo_meses", columna_central}.issubset(result.columns):
        raise ValueError("prediccions no tenen servei, horitzó i valor central")
    for index, row in result.iterrows():
        match = residus_resum_df.loc[
            residus_resum_df["servei"].eq(row["servei"])
            & pd.to_numeric(residus_resum_df["lead_mensual"], errors="coerce").eq(row["horitzo_meses"])
            & pd.to_numeric(residus_resum_df["retard_mesos_complets"], errors="coerce").eq(retard_mesos_complets)
            & residus_resum_df["representacio"].eq(columna_representacio)
        ]
        if len(match) > 1:
            raise ValueError("resum d'incertesa ambigu per la clau de predicció")
        summary = match.iloc[0] if len(match) else None
        margin = aplicar_marge(row.get(columna_central), summary)
        result.at[index, "marge_central_inferior_eur"] = margin["inferior_central_eur"]
        result.at[index, "marge_central_superior_eur"] = margin["superior_central_eur"]
        result.at[index, "marge_ampli_inferior_eur"] = margin["inferior_ampli_eur"]
        result.at[index, "marge_ampli_superior_eur"] = margin["superior_ampli_eur"]
        result.at[index, "estat_marge"] = margin["estat_marge"]
    result["procedencia_marges"] = "residus empírics; no garantia de cobertura"
    return result
