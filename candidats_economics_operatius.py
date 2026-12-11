"""Candidats de desenvolupament per a sortides mensuals registrades (T17)."""

import math

import pandas as pd

from backtesting_explicatiu import _finite
from backtesting_fisic import REGIMS
from models_explicatius import _ORDINARY
from prediccio_pagaments import MODEL_MEDIANA_3, _amount_specs


ELECTRICITAT = "electricitat_mediana_3_regim_vigent"
GAS_SEMESTRES = "gas_mediana_semestre_estacional"
GAS_TRIMESTRES = "gas_mediana_trimestre_natural"
CANDIDATS = {ELECTRICITAT: "Electricitat", GAS_SEMESTRES: "Gas", GAS_TRIMESTRES: "Gas"}
FINESTRA_GAS_MESOS = 24
MINIM_PAGAMENTS_GAS = 2
REGIM_DESCONEGUT = "no_identificat"


def _column(frame, name):
    return frame.get(name, pd.Series(index=frame.index, dtype="object"))


def _date(frame, name):
    return pd.to_datetime(_column(frame, name), format="mixed", errors="coerce")


def _clean_payments(monthly, service):
    """Mateixos criteris de qualitat dels imports positius del baseline."""
    amounts = pd.to_numeric(monthly["import_sortides_observades_eur"], errors="coerce").astype(float)
    good = (
        monthly["servei"].eq(service) & monthly["incidencies_import"].eq(0)
        & monthly["incidencies_classificacio"].eq(0)
        & amounts.gt(0) & amounts.map(math.isfinite)
    )
    result = monthly.loc[good].copy()
    result["mes"] = pd.to_datetime(result["mes_clau"] + "-01")
    return result


def _electric_evidence(invoices, origin):
    """Vigència explícita de contracte. La disponibilitat sempre és acreditada."""
    if invoices is None:
        invoices = pd.DataFrame()
    the_date = _date(invoices, "data_emissio")
    visible = invoices.loc[
        _column(invoices, "servei").astype("string").str.strip().str.casefold().eq("electricitat")
        & the_date.le(origin) & _date(invoices, "data_disponibilitat").le(origin)
        & ~_column(invoices, "duplicat_exclos").eq(True)
    ].copy()
    declared = _column(visible, "regim_tarifari").astype("string").str.strip()
    templates = _column(visible, "plantilla_id").astype("string").str.strip().str.lower().map(REGIMS)
    labels = declared.str.lower().map(REGIMS).fillna(declared.where(
        ~declared.str.lower().isin({"", REGIM_DESCONEGUT, "indeterminat", "desconegut"}),
    ))
    conflict = labels.notna() & templates.notna() & labels.ne(templates)
    visible["regim"] = labels.fillna(templates).mask(conflict)
    visible["inici_contracte"] = _date(visible, "vigencia_contracte_des_de")
    visible["fi_contracte"] = _date(visible, "vigencia_contracte_fins_a")
    end_text = _column(visible, "vigencia_contracte_fins_a").astype("string").str.strip()
    visible["fi_invalid"] = end_text.notna() & end_text.ne("") & visible["fi_contracte"].isna()
    return visible


def _electric_contract(evidence, origin):
    contracts = evidence.loc[evidence["inici_contracte"].notna()]
    started = contracts.loc[contracts["inici_contracte"].le(origin)]
    if started.empty:
        return REGIM_DESCONEGUT, pd.NaT, pd.NaT, None, "vigencia_contractual_no_acreditada"
    start = started["inici_contracte"].max()
    latest = started.loc[started["inici_contracte"].eq(start)]
    regimes = latest["regim"].unique()
    ends = latest["fi_contracte"].dropna().unique()
    # Un inici posterior explícit acaba la projecció d'un contracte obert.
    # Un final explícit anterior d'un altre contracte també pot revelar solapament.
    overlapping = started["inici_contracte"].lt(start) & started["fi_contracte"].gt(start)
    if (len(regimes) != 1 or pd.isna(regimes[0]) or len(ends) > 1
            or latest["fi_invalid"].any() or overlapping.any()):
        return REGIM_DESCONEGUT, pd.NaT, pd.NaT, None, "vigencia_contractual_ambigua"
    end = pd.Timestamp(ends[0]) if len(ends) else pd.NaT
    if pd.notna(end) and end <= origin:
        return REGIM_DESCONEGUT, pd.NaT, pd.NaT, None, "vigencia_contractual_finalitzada"
    future_start = contracts.loc[contracts["inici_contracte"].gt(origin), "inici_contracte"].min()
    projection_end = min((date for date in (end, future_start) if pd.notna(date)), default=pd.NaT)
    earlier = started.loc[started["inici_contracte"].lt(start)]
    previous = earlier.loc[earlier["inici_contracte"].eq(earlier["inici_contracte"].max()), "regim"].unique()
    previous_regime = previous[0] if len(previous) == 1 and pd.notna(previous[0]) else None
    return regimes[0], start, projection_end, previous_regime, None


def _electric_model(invoices, monthly, movements, origin):
    evidence = _electric_evidence(invoices, origin)
    regime, start, projection_end, _, contract_state = _electric_contract(evidence, origin)
    if contract_state is not None:
        return REGIM_DESCONEGUT, None, None, None, 0, contract_state
    payments = _clean_payments(monthly, "Electricitat")
    doc_ids = _column(evidence, "hash_pdf").astype("string").str.strip().str.lower()
    invoice_start, invoice_end = _date(evidence, "data_inici"), _date(evidence, "data_fi")
    nature = _column(evidence, "tipus_factura").astype("string").str.strip().str.casefold()
    in_contract = (
        nature.isin(_ORDINARY) & invoice_start.ge(start)
        & invoice_end.gt(invoice_start) & invoice_end.le(origin)
    )
    if (in_contract & evidence["regim"].notna() & evidence["regim"].ne(regime)).any():
        return REGIM_DESCONEGUT, None, None, None, 0, "regim_documental_en_conflicte"
    matches = (
        doc_ids.notna() & doc_ids.ne("") & ~doc_ids.duplicated(keep=False)
        & evidence["regim"].eq(regime) & in_contract
    )
    if pd.notna(projection_end):
        matches &= invoice_end.lt(projection_end)
    sense_field = movements.attrs["columnes_diagnostiques"]["sentit"]
    outgoing = movements.loc[movements[sense_field].eq("sortida")].copy()
    outgoing["document"] = _column(outgoing, "hash_pdf").astype("string").str.strip().str.lower()
    fits = outgoing["document"].isin(doc_ids.loc[matches]) & ~outgoing["document"].duplicated(keep=False)
    linked_counts = outgoing.loc[fits].groupby("mes_clau_efectiu").size()
    covered = payments["mes_clau"].map(linked_counts).eq(payments["moviments_sortida"])
    eligible = payments.loc[covered]
    spec = next(spec for spec in _amount_specs(
        eligible, median_windows=(3,), minimum_seasonal_observations=2,
        stable_observations=3, stable_absolute_tolerance_eur=0.25, stable_relative_tolerance=0.03,
    ) if spec["model_import"] == MODEL_MEDIANA_3)
    amount = spec["import_condicional_eur"]
    return (regime, projection_end, amount, eligible["mes"].max(), spec["n_observacions_import"],
            "import_disponible" if amount is not None else "pagaments_vinculats_insuficients")


def _gas_group(model, months):
    if model == GAS_SEMESTRES:
        return months.isin([10, 11, 12, 1, 2, 3]).map({True: "octubre_marc", False: "abril_setembre"})
    return ((months - 1) // 3 + 1).map({1: "T1", 2: "T2", 3: "T3", 4: "T4"})


def avaluar_candidats_origen(occurrence, monthly, movements, invoices, rows, origin):
    """Calcula els candidats amb la mostra econòmica del mateix origen i retard."""
    if occurrence.empty:
        return []
    indexed = occurrence.set_index("servei")
    regime, expiry, electric_amount, electric_month, electric_n, electric_state = _electric_model(
        invoices, monthly, movements, origin,
    )
    last_complete = indexed.at["Gas", "ultim_mes_complet"]
    gas = _clean_payments(monthly, "Gas")
    first_month = last_complete - pd.DateOffset(months=FINESTRA_GAS_MESOS - 1)
    phase = indexed.at["Gas", "fase_bimestral_inferida"]
    parity = {"parell": 0, "senar": 1}.get(phase)
    electric_monthly = _finite(indexed.at["Electricitat", "probabilitat_ocurrencia_sortida"]) == 1
    gas = gas.loc[gas["mes"].between(first_month, last_complete) & gas["mes"].dt.month.mod(2).eq(parity)]
    gas_stats = {}
    for model in (GAS_SEMESTRES, GAS_TRIMESTRES):
        grouped = gas.groupby(_gas_group(model, gas["mes"].dt.month))
        gas_stats[model] = grouped.agg(
            mostres=("mes", "size"), ultim_mes=("mes", "max"), mediana=("import_sortides_observades_eur", "median"),
        ).to_dict("index")

    result = []
    for row in rows:
        service, target = row["servei"], row["mes_objectiu"]
        if service not in {"Electricitat", "Gas"}:
            continue
        for model in (ELECTRICITAT,) if service == "Electricitat" else (GAS_SEMESTRES, GAS_TRIMESTRES):
            group, group_n, sample_end = None, 0, pd.NaT
            amount, state = None, "ocurrencia_no_inferida"
            if service == "Electricitat":
                group_n, sample_end = electric_n, electric_month
                if electric_monthly:
                    state = electric_state
                    if pd.notna(expiry) and target + pd.offsets.MonthBegin() > expiry:
                        state = "objectiu_fora_vigencia_coneguda"
                    else:
                        amount = electric_amount
            elif parity is not None:
                group = _gas_group(model, pd.Series([target.month])).iat[0]
                if target.month % 2 != parity:
                    amount, state = 0.0, "zero_estructural"
                else:
                    sample = gas_stats[model].get(group, {})
                    group_n, sample_end = sample.get("mostres", 0), sample.get("ultim_mes", pd.NaT)
                    if group_n >= MINIM_PAGAMENTS_GAS:
                        amount, state = sample["mediana"], "import_disponible"
                    else:
                        state = "mostra_estacional_insuficient"
            baseline_amount = _finite(row["prediccio_baseline_eur"])
            result.append({
                **row, "candidat": model, "regim_asof": regime if service == "Electricitat" else "no_aplica",
                "fase_bimestral": phase if service == "Gas" else None, "grup_estacional": group,
                "estat_candidat_pur": state,
                "observacions_import_candidat": group_n, "ultim_mes_import_candidat": sample_end,
                "prediccio_pura_eur": amount,
                "prediccio_amb_fallback_eur": amount if amount is not None else baseline_amount,
                "estat_amb_fallback": "pur" if amount is not None else "baseline" if baseline_amount is not None else "absent",
            })
    return result
