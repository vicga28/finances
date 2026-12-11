"""Marge i evidència de cobertura de T09 en una data de sol·licitud."""

from dataclasses import dataclass
import re

import pandas as pd

from incertesa_predictiva import (
    CAMPS_CAS, CLAU_CAS, HORITZONS_ACUMULATS, POLITICA_INTERVALS, avaluar_intervals,
)
from incertesa_serveis import JOINT, PROTOCOL
from normalitzacio_moviments import SERVEIS_CANONICS


@dataclass(frozen=True)
class MostraT09:
    """EXP-36 d'una execució T09 completa i autoritzada de la via original."""

    casos: pd.DataFrame
    experiment_id: str
    tall: object


COVERAGE_KEYS = ["serie", "retard", "tipus_finestra", "durada_acumulada", "nivell_solicitat_pct", "estat_interval"]
COVERAGE_FIELDS = [*COVERAGE_KEYS, "avaluables", "dins", "mesos_fi_diferents",
                   "cobertura_observada", "ultim_real_disponible_des_de", "estat_cobertura"]
INTERVAL_FIELDS = [
    *CLAU_CAS, "regim_asof", "canvi_estructural_asof", "nivell_solicitat_pct",
    "estat_interval", "estat_calibratge", "metode", "cohort_calibratge", "residus_elegibles",
    "unitats_sense_solapament", "ultim_real_disponible_des_de", "claus_calibratge",
    "inferior_eur", "superior_eur",
]
TALL_T09 = pd.Timestamp("2026-02-28")


def _casos_admissibles(sample, origin, delay):
    fields = [*CAMPS_CAS, "residu_eur"]
    cases = sample.casos[fields].copy()
    cutoff = pd.Timestamp(sample.tall)
    if pd.isna(cutoff) or cutoff > TALL_T09 or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", sample.experiment_id):
        raise ValueError("Identificador o tall de desenvolupament T09 invàlid")
    for field in ("origen", "inici", "fi", "disponible_des_de"):
        cases[field] = pd.to_datetime(cases[field], format="ISO8601")
    if cases["fi"].isna().any() or cases["fi"].gt(cutoff).any() or cases.duplicated(CLAU_CAS).any():
        raise ValueError("Claus duplicades o objectius fora del tall d'EXP-36")
    cases = cases.loc[cases["retard"].eq(delay) & cases["origen"].lt(origin)
                      & cases["disponible_des_de"].le(origin)].copy()
    monthly = cases["tipus_finestra"].eq("mensual")
    length = cases["horitzo"].where(~monthly, 1)
    lead = (cases["fi"].dt.year - cases["origen"].dt.year) * 12 + cases["fi"].dt.month - cases["origen"].dt.month
    support = (cases["fi"].dt.year - cases["inici"].dt.year) * 12 + cases["fi"].dt.month - cases["inici"].dt.month + 1
    if not (
        cases["serie"].isin([*SERVEIS_CANONICS, JOINT])
        & (monthly | (cases["tipus_finestra"].eq("acumulada") & length.isin(HORITZONS_ACUMULATS)))
        & lead.eq(cases["horitzo"]) & lead.between(1, 12) & support.eq(length)
        & cases[["origen", "inici", "fi"]].apply(lambda col: col.dt.is_month_start & col.eq(col.dt.normalize())).all(axis=1)
        & cases["disponible_des_de"].eq(cases["fi"] + pd.offsets.MonthBegin(delay + 1))
    ).all():
        raise ValueError("Suport temporal inconsistent amb T09 a EXP-36")
    for field in ("prediccio_eur", "real_eur"):
        cases[field] = pd.to_numeric(cases[field])
    # Els CSV poden arrodonir l'últim bit del residual. Recuperem el signe
    # i el valor directament de la parella original.
    cases["residu_eur"] = cases["real_eur"] - cases["prediccio_eur"]
    if cases[["real_eur", "prediccio_eur", "residu_eur"]].isin([float("inf"), float("-inf")]).any().any():
        raise ValueError("Imports no finits a EXP-36")
    return cases


def _cobertura(cases):
    if not cases.empty:
        history = avaluar_intervals(cases, terra_import=PROTOCOL["terra_import_eur"])
        scored = history.loc[history["avaluable"]].copy()
        scored["durada_acumulada"] = scored["horitzo"].where(scored["tipus_finestra"].eq("acumulada"), 0)
    else:
        scored = pd.DataFrame(columns=COVERAGE_KEYS)
    rows = []
    for key, group in scored.groupby(COVERAGE_KEYS, sort=False):
        level = key[-2]
        months = group["fi"].nunique()
        inside = float(group["dins"].mean())
        state = "mostra_cobertura_limitada"
        if months >= POLITICA_INTERVALS[level]["minim_orientatiu"]:
            state = "cobertura_desfavorable" if inside < level / 100 else "cobertura_observada_almenys_nominal"
        rows.append({
            **dict(zip(COVERAGE_KEYS, key)), "avaluables": len(group), "dins": int(group["dins"].sum()),
            "mesos_fi_diferents": months, "cobertura_observada": inside,
            "ultim_real_disponible_des_de": group["disponible_des_de"].max(), "estat_cobertura": state,
        })
    return pd.DataFrame(rows, columns=COVERAGE_FIELDS)


def incertesa_operativa(requests, *, mostra, origen, retard, motiu_incompatibilitat):
    """Recalibra amb els casos disponibles i avalua la cobertura prèvia a l'origen."""
    reason = motiu_incompatibilitat or ("sense_mostra_t09" if mostra is None else None)
    if reason is None:
        cases = _casos_admissibles(mostra, origen, retard)
        coverage = _cobertura(cases)
        intervals = avaluar_intervals(cases, sol_licituds=requests, terra_import=PROTOCOL["terra_import_eur"])
        intervals = intervals[INTERVAL_FIELDS].copy()
    else:
        coverage = pd.DataFrame(columns=COVERAGE_FIELDS)
        intervals = pd.concat([
            requests.assign(nivell_solicitat_pct=level,
                            estat_interval=requests["prediccio_eur"].notna().map(
                                {True: "informacio_insuficient", False: "prediccio_absent"}
                            ), estat_calibratge="informacio_insuficient",
                            residus_elegibles=0, unitats_sense_solapament=0)
            for level in POLITICA_INTERVALS
        ], ignore_index=True).reindex(columns=INTERVAL_FIELDS)

    evidence_groups = dict(tuple(coverage.groupby(COVERAGE_KEYS[:-1], sort=False)))
    reliability = []
    for row in intervals.itertuples(index=False):
        length = row.horitzo if row.tipus_finestra == "acumulada" else 0
        key = (row.serie, row.retard, row.tipus_finestra, length, row.nivell_solicitat_pct)
        evidence = evidence_groups.get(key, coverage.iloc[:0])
        same = evidence.loc[evidence["estat_interval"].eq(row.estat_interval)]
        bad = evidence.loc[evidence["estat_cobertura"].eq("cobertura_desfavorable")]
        # Una alerta observada no desapareix si el rang nou canvia d'estat.
        selected = bad.sort_values("cobertura_observada").head(1) if not bad.empty else same
        state = "sense_evidencia_cobertura" if selected.empty else selected["estat_cobertura"].iat[0]
        reliability.append({
            "fiabilitat": "interval_absent" if pd.isna(row.inferior_eur) else state,
            "estat_evidencia_cobertura": state,
            **{field: selected[field].iat[0] if not selected.empty else None
               for field in ("avaluables", "dins", "mesos_fi_diferents", "cobertura_observada")},
            "estat_interval_evidencia": selected["estat_interval"].iat[0] if not selected.empty else None,
            "motiu_absencia_interval": (
                "prediccio_absent" if row.estat_interval == "prediccio_absent" else
                reason or "suport_t09_insuficient" if pd.isna(row.inferior_eur) else None
            ),
            "limitacions": (
                "Desenvolupament preqüencial amb dependència temporal possible. "
                "Els rangs orientatius descriuen els extrems observats i la cobertura és descriptiva."
                if reason is None else reason
            ),
        })
    return pd.concat([intervals, pd.DataFrame(reliability)], axis=1), coverage
