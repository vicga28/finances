"""Adapta el backtest econòmic de Serveis al diagnòstic d'incertesa T09."""

import pandas as pd

from candidats_economics_operatius import _electric_contract, _electric_evidence
from historic_pagaments import DATA_INICI_PRIORITARI
from incertesa_predictiva import (
    CAMPS_CAS, GRUPS_HORITZO, HORITZONS_ACUMULATS, POLITICA_INTERVALS,
    avaluar_intervals, preparar_mostra, resumir_intervals, resumir_residus_predictius,
)
from normalitzacio_moviments import SERVEIS_CANONICS


JOINT = "Conjunt quatre serveis"
VIES = {
    "consolidada": ("prediccio_baseline_eur", "actual_eur"),
    "original_amb_real_corregit": ("prediccio_original_eur", "actual_eur"),
    "registre_original": ("prediccio_original_eur", "real_original_eur"),
}
PROTOCOL = {
    "versio": 1,
    "via_calibratge": "registre_original",
    "signe_residu": "real_menys_prediccio",
    "via_referencia": "consolidada",
    "nivells_solicitats": {str(level): policy for level, policy in POLITICA_INTERVALS.items()},
    "franges_mensuals_orientatives": GRUPS_HORITZO,
    "acumulats": HORITZONS_ACUMULATS,
    "terra_import_eur": 0,
    "materialitat_diferencia_eur": 0.005,
    "disponibilitat_real": "primer dia del mes fi + 1 + retard R0/R1; proxy del registre original",
    "mostra": "desenvolupament; selecció de finestres disjuntes sense garantia d'independència",
}


def context_contractual_serveis(invoices, origin):
    evidence = _electric_evidence(invoices, origin)
    regime, start, end, previous, _ = _electric_contract(evidence, origin)
    structural = f"{previous} a {regime} des de {start:%Y-%m-%d}" if previous and previous != regime else None
    latest = pd.to_datetime(evidence.get("data_disponibilitat"), format="mixed").max() if not evidence.empty else pd.NaT

    def context(service, target):
        known = service == "Electricitat" and pd.notna(start) and (
            pd.isna(end) or target + pd.offsets.MonthBegin() <= end
        )
        return (regime if known else "no_acreditat",
                structural if known and structural else "no_acreditat")

    return context, latest


def auditar_origen(rows, context, invoices, origin, delay):
    prediction, original_actual, originals, corrected = context
    by_key = {(row.servei, row.mes_objectiu): row.prediccio_baseline_eur
              for row in prediction.itertuples(index=False)}
    contractual_context, _ = context_contractual_serveis(invoices, origin)
    last_complete = origin - pd.DateOffset(months=delay + 1)
    audit = []
    for before, after in zip(originals.itertuples(index=False), corrected.itertuples(index=False)):
        before_service = before.servei if isinstance(before.servei, str) and before.servei in SERVEIS_CANONICS else None
        after_service = after.servei if isinstance(after.servei, str) and after.servei in SERVEIS_CANONICS else None
        if before_service is None and after_service is None:
            continue
        before_month = before.data_registre_efectiva.to_period("M").start_time
        after_month = after.data_registre_efectiva.to_period("M").start_time
        original_visible = before_service is not None and DATA_INICI_PRIORITARI <= before_month <= last_complete
        corrected_visible = after_service is not None and DATA_INICI_PRIORITARI <= after_month <= last_complete
        audit.append({
            "id_correccio": after.id_correccio_manual, "data_origen": origin, "retard": delay,
            "servei_original": before_service, "servei_corregit": after_service,
            "mes_original": before_month, "mes_corregit": after_month,
            "import_signat_original_eur": before.import_amb_signe_economic,
            "import_signat_corregit_eur": after.import_amb_signe_economic,
            "registre_original_admissible": original_visible,
            "registre_corregit_dins_tall_entrenament": corrected_visible,
            "registre_corregit_avanca_moviment": corrected_visible and before_month > last_complete,
        })

    detail = []
    for row in rows:
        service, target = row["servei"], row["mes_objectiu"]
        # Règim contractual conegut a l'origen per al mes complet, sense
        # atribuir el moviment de registre a cap factura o tarifa.
        regime, structural = contractual_context(service, target)
        detail.append({
            **row, "prediccio_original_eur": by_key.get((service, target)),
            "real_original_eur": original_actual.get((service, target)),
            "regim_asof": regime,
            "canvi_estructural_asof": structural,
        })
    return detail, audit


def _diferencia(a, b):
    return a.notna().ne(b.notna()) | (a - b).abs().ge(PROTOCOL["materialitat_diferencia_eur"])


def _audit_summary(detail):
    rows = []
    for key, group in detail.groupby(["servei", "politica_completesa_moviments", "horitzo_meses"], sort=False):
        paired = group[["residu_" + name for name in VIES]].notna().all(axis=1)
        for name, (prediction, actual) in VIES.items():
            residual = group["residu_" + name]
            eligible = group[actual].notna()
            rows.append({
                **dict(zip(("servei", "retard", "horitzo"), key)), "via": name,
                "objectius": eligible.sum(), "prediccions": group[prediction].count(),
                "residus": residual.count(), "cobertura_prediccio": residual.count() / eligible.sum() if eligible.any() else None,
                "casos_canvi_prediccio": group["canvi_material_prediccio"].sum(),
                "casos_canvi_objectiu": group["canvi_material_objectiu"].sum(),
                "mesos_canvi_objectiu": group.loc[group["canvi_material_objectiu"], "mes_objectiu"].nunique(),
                "origenes_canvi_prediccio": group.loc[group["canvi_material_prediccio"], "data_origen"].nunique(),
                "origenes_canvi_objectiu": group.loc[group["canvi_material_objectiu"], "data_origen"].nunique(),
                "biaix_eur": residual.mean(), "mae_eur": residual.abs().mean(), "rmse_eur": residual.pow(2).mean() ** .5,
                "casos_aparellats_tres_vies": paired.sum(), "biaix_aparellat_eur": residual.loc[paired].mean(),
                "mae_aparellat_eur": residual.loc[paired].abs().mean(),
                "rmse_aparellat_eur": residual.loc[paired].pow(2).mean() ** .5,
            })
    return pd.DataFrame(rows)


def taules_incertesa(rows, correction_rows, *, tall, horitzo):
    detail = pd.DataFrame(rows)
    tables = {
        "EXP-35_correccions": pd.DataFrame(correction_rows, columns=[
            "id_correccio", "data_origen", "retard", "servei_original", "servei_corregit", "mes_original",
            "mes_corregit", "import_signat_original_eur", "import_signat_corregit_eur", "registre_original_admissible",
            "registre_corregit_dins_tall_entrenament", "registre_corregit_avanca_moviment",
        ]),
        "EXP-35_comparacio": detail, "EXP-35_resum": pd.DataFrame(),
        "EXP-36_residuals": pd.DataFrame(columns=[*CAMPS_CAS, "residu_eur"]), "EXP-37_descriptiu": pd.DataFrame(),
        "EXP-38_intervals": pd.DataFrame(), "EXP-38_cobertura": pd.DataFrame(),
    }
    if detail.empty:
        return tables
    for name in {field for fields in VIES.values() for field in fields}:
        detail[name] = pd.to_numeric(detail[name], errors="coerce").astype(float)
    for name, (prediction, actual) in VIES.items():
        detail["residu_" + name] = detail[actual] - detail[prediction]
    detail["canvi_material_prediccio"] = _diferencia(detail["prediccio_baseline_eur"], detail["prediccio_original_eur"])
    detail["canvi_material_objectiu"] = _diferencia(detail["actual_eur"], detail["real_original_eur"])
    detail["delta_prediccio_original_menys_consolidada_eur"] = detail["prediccio_original_eur"] - detail["prediccio_baseline_eur"]
    detail["delta_real_original_menys_corregit_eur"] = detail["real_original_eur"] - detail["actual_eur"]
    tables["EXP-35_resum"] = _audit_summary(detail)
    monthly = detail.rename(columns={
        "servei": "serie", "politica_completesa_moviments": "retard", "horitzo_meses": "horitzo",
        "data_origen": "origen", "mes_objectiu": "fi", "real_original_eur": "real_eur",
        "prediccio_original_eur": "prediccio_eur",
    })
    monthly["disponible_des_de"] = pd.NaT
    for delay, group in monthly.groupby("retard"):
        monthly.loc[group.index, "disponible_des_de"] = (
            group["fi"] + pd.offsets.MonthBegin(int(delay) + 1)
        ).where(group["real_eur"].notna())
    cases = preparar_mostra(
        monthly.assign(inici=monthly["fi"], tipus_finestra="mensual"), tall=tall,
        serveis_conjunt=tuple(SERVEIS_CANONICS), nom_conjunt=JOINT,
        acumulats=tuple(length for length in HORITZONS_ACUMULATS if length <= horitzo),
    )
    intervals = avaluar_intervals(cases, terra_import=PROTOCOL["terra_import_eur"])
    tables.update({
        "EXP-36_residuals": cases, "EXP-37_descriptiu": resumir_residus_predictius(cases),
        "EXP-38_intervals": intervals, "EXP-38_cobertura": resumir_intervals(intervals),
    })
    return tables
