"""Històric mensual de moviments econòmics amb cobertura explícita.

La data és la data registrada a DATA, no una confirmació bancària. La
completesa és una política declarada pel propietari i no una mesura de
representativitat ni d'aptitud predictiva.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

import pandas as pd

from conciliacio_economica import aplicar_correccions_manuals_moviments
from normalitzacio_moviments import SERVEIS_CANONICS, preparar_moviments_economics


DATA_INICI_HISTORIC = pd.Timestamp("2022-01-01")
DATA_INICI_PRIORITARI = pd.Timestamp("2023-07-01")
VERSIO_HISTORIC_PAGAMENTS = 1
TOLERANCIA_RECONCILIACIO_EUR = 0.005


def _data_referencia(value) -> pd.Timestamp:
    result = pd.to_datetime(value, errors="coerce")
    if pd.isna(result):
        raise ValueError("data_referencia ha de ser una data vàlida")
    result = pd.Timestamp(result)
    if result.tzinfo is not None:
        result = result.tz_localize(None)
    return result.normalize()


def _mes_clau(value) -> str | None:
    date = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(date) else pd.Timestamp(date).strftime("%Y-%m")


def _sum_finite(values) -> float | None:
    nums = pd.to_numeric(pd.Series(list(values), dtype="object"), errors="coerce")
    nums = nums.map(lambda x: float(x) if pd.notna(x) and math.isfinite(float(x)) else float("nan"))
    return float(nums.sum(min_count=1)) if nums.notna().any() else None


def _estat_mes(month: pd.Timestamp, reference_month: pd.Timestamp, delay: int) -> str:
    if month > reference_month:
        return "sense_observacions"
    if month == reference_month:
        return "parcial"
    complete_through = reference_month - pd.DateOffset(months=delay + 1)
    return "complet" if month <= complete_through else "provisional"


def _normalitzar_mes_exclos(value) -> str:
    if isinstance(value, tuple) and len(value) == 2:
        return f"{int(value[0]):04d}-{int(value[1]):02d}"
    key = _mes_clau(value)
    if key is None:
        raise ValueError(f"Mes exclòs invàlid: {value!r}")
    return key


def _fila_mes_buit(service: str, month: pd.Timestamp, completeness: str) -> dict:
    period = "transicio_2022_2023_06" if month < DATA_INICI_PRIORITARI else "prioritari_des_de_2023_07"
    complete = completeness == "complet"
    zeros_or_null = 0 if complete else None
    false_or_null = False if complete else pd.NA
    return {
        "servei": service,
        "any": int(month.year),
        "mes": int(month.month),
        "mes_clau": month.strftime("%Y-%m"),
        "periode_historic": period,
        "estat_completesa": completeness,
        "completesa_declarada_propietari": complete,
        "origen_completesa": "declaracio_propietari" if complete else "politica_temporal",
        "mesos_retard_configurats": None,
        "moviments": 0,
        "moviments_sortida": zeros_or_null,
        "moviments_entrada": zeros_or_null,
        "moviments_sentit_no_determinat": zeros_or_null,
        "import_sortides_observades_eur": zeros_or_null,
        "import_entrades_observades_eur": zeros_or_null,
        "despesa_neta_observada_eur": zeros_or_null,
        "ocurrencia_pagament": false_or_null,
        "indicador_aptitud_temporal": complete,
        "representativitat": "no_avaluada",
        "aptitud_predictiva": "pendent_validacio_qualitat_i_representativitat" if complete else "no_apta_per_incompletesa_temporal",
        "incidencies_import": 0,
        "incidencies_classificacio": 0,
        "moviments_regularitzacio": 0,
        "import_regularitzacions_observades_eur": zeros_or_null,
    }


def construir_historic_pagaments(
    moviments_df: pd.DataFrame | None,
    *,
    data_referencia,
    retard_mesos_complets: int = 1,
    mesos_exclosos: Iterable = (),
    serveis_exclosos: Iterable[str] = (),
    aplicar_correccions: bool = True,
) -> dict[str, object]:
    """Construeix les files individuals i una graella mensual per servei.

    ``data_referencia`` és obligatòria per fer la política de completesa
    determinista. Els mesos complets absents equivalen a zero registres; els
    provisionals/parcials sense files mantenen els totals nuls. Els moviments
    originals i les correccions aplicades queden traçables.
    Els experiments as-of poden usar el registre original quan la data de
    coneixement de les correccions no està acreditada.
    """
    reference = _data_referencia(data_referencia)
    if isinstance(retard_mesos_complets, bool) or not isinstance(retard_mesos_complets, int) or retard_mesos_complets < 0:
        raise ValueError("retard_mesos_complets ha de ser un enter no negatiu")

    originals = moviments_df.copy(deep=True) if isinstance(moviments_df, pd.DataFrame) else pd.DataFrame()
    corrected, correction_audit = (
        aplicar_correccions_manuals_moviments(originals) if aplicar_correccions else (originals, pd.DataFrame())
    )
    prepared = preparar_moviments_economics(corrected)
    fields = prepared.attrs["columnes_diagnostiques"]
    n = len(prepared)

    def series(field, default=pd.NA):
        if field in prepared.columns:
            return prepared[field].reset_index(drop=True).copy()
        return pd.Series([default] * n)

    def original_date(row_position):
        if "_fase24_data_registre_original" in corrected.columns:
            value = corrected.iloc[row_position]["_fase24_data_registre_original"]
            if pd.notna(value):
                return pd.Timestamp(value).normalize()
        return prepared.iloc[row_position][fields["data"]]

    individual = prepared.reset_index(drop=True).copy()
    individual["data_registre_original"] = [original_date(pos) for pos in range(n)]
    correction_ids = series("_fase24_id_correccio")
    original_dates = pd.to_datetime(individual["data_registre_original"], errors="coerce")
    corrected_dates = pd.to_datetime(individual[fields["data"]], errors="coerce")
    has_date_change = correction_ids.notna() & corrected_dates.ne(original_dates)
    individual["data_registre_corregida"] = corrected_dates.where(has_date_change, pd.NaT)
    individual["data_registre_efectiva"] = individual[fields["data"]]
    individual["import_original"] = series("Import")
    individual["import_amb_signe_economic"] = individual[fields["import_signe"]]
    individual["servei"] = individual[fields["servei"]]
    individual["estat_classificacio"] = individual[fields["prioritat_servei"]]
    individual["procedencia_moviment"] = "Google Sheets DATA"
    individual["id_correccio_manual"] = correction_ids
    individual["motiu_correccio_manual"] = series("_fase24_motiu_correccio")
    individual["estat_correccio_manual"] = series("_fase24_estat_correccio")
    individual["referencia_moviment"] = individual[fields["referencia"]]
    individual["mes_clau_efectiu"] = individual["data_registre_efectiva"].map(_mes_clau)

    # Només serveis identificats canònicament entren a la seva sèrie; la base
    # individual conserva també els altres moviments sense assignar-los servei.
    known_service = individual["servei"].isin(SERVEIS_CANONICS)
    valid_date = individual[fields["estat_data"]].eq("valid") & individual["data_registre_efectiva"].notna()
    month_values = individual["data_registre_efectiva"].dt.to_period("M")
    within_scope = (
        individual["data_registre_efectiva"].ge(DATA_INICI_HISTORIC)
        & month_values.le(reference.to_period("M"))
    )
    in_series = known_service & valid_date & within_scope
    individual["inclòs_historic_mensual"] = in_series
    individual["motiu_forade_historic"] = pd.NA
    individual.loc[~known_service, "motiu_forade_historic"] = "servei_no_identificat"
    individual.loc[known_service & ~valid_date, "motiu_forade_historic"] = "data_absent_o_invalida"
    individual.loc[known_service & valid_date & individual["data_registre_efectiva"].lt(DATA_INICI_HISTORIC), "motiu_forade_historic"] = "anterior_a_2022"
    individual.loc[known_service & valid_date & month_values.gt(reference.to_period("M")), "motiu_forade_historic"] = "data_futura_respecte_referencia"

    excluded_months = {_normalitzar_mes_exclos(value) for value in mesos_exclosos}
    excluded_services = {str(value).strip().casefold() for value in serveis_exclosos}
    reference_month = reference.to_period("M").to_timestamp()
    months = pd.date_range(DATA_INICI_HISTORIC, reference_month, freq="MS")
    monthly_rows = []
    for service in SERVEIS_CANONICS:
        service_rows = individual.loc[in_series & individual["servei"].eq(service)].copy()
        for month in months:
            key = month.strftime("%Y-%m")
            completeness = _estat_mes(month, reference_month, retard_mesos_complets)
            excluded = key in excluded_months or service.casefold() in excluded_services
            if excluded:
                completeness = "exclos"
            result = _fila_mes_buit(service, month, completeness)
            result["mesos_retard_configurats"] = retard_mesos_complets
            if excluded:
                result["origen_completesa"] = "exclusio_explicita"
                result["indicador_aptitud_temporal"] = False
                result["aptitud_predictiva"] = "exclos_explicitament"
            group = service_rows.loc[service_rows["mes_clau_efectiu"].eq(key)]
            if not group.empty:
                out_mask = group[fields["sentit"]].eq("sortida")
                in_mask = group[fields["sentit"]].eq("entrada")
                unknown_mask = group[fields["sentit"]].eq("no_determinat")
                valid_amount = group[fields["estat_import"]].eq("valid")
                regularization_mask = group[fields["concepte"]].astype("string").str.contains(
                    r"regul(?:ar|er)itz|regul(?:ar|er)iz", case=False, na=False
                )
                outgoing_sum = _sum_finite(group.loc[out_mask & valid_amount, fields["import"]].abs())
                incoming_sum = _sum_finite(group.loc[in_mask & valid_amount, fields["import"]].abs())
                if completeness == "complet" and not unknown_mask.any():
                    if not out_mask.any():
                        outgoing_sum = 0.0
                    if not in_mask.any():
                        incoming_sum = 0.0
                regularization_sum = _sum_finite(
                    group.loc[regularization_mask & valid_amount, fields["import"]].abs()
                )
                if completeness == "complet" and not excluded and not regularization_mask.any():
                    regularization_sum = 0.0
                result.update({
                    "moviments": int(len(group)),
                    "moviments_sortida": int(out_mask.sum()),
                    "moviments_entrada": int(in_mask.sum()),
                    "moviments_sentit_no_determinat": int(unknown_mask.sum()),
                    "import_sortides_observades_eur": outgoing_sum,
                    "import_entrades_observades_eur": incoming_sum,
                    "despesa_neta_observada_eur": _sum_finite(group[fields["import_signe"]]),
                    "incidencies_import": int((~valid_amount).sum()),
                    "incidencies_classificacio": int(unknown_mask.sum()),
                    "moviments_regularitzacio": int(regularization_mask.sum()),
                    "import_regularitzacions_observades_eur": regularization_sum,
                })
                if completeness == "complet" and not excluded:
                    occurrence = True if out_mask.any() else False if not unknown_mask.any() else pd.NA
                else:
                    occurrence = True if out_mask.any() else pd.NA
                result["ocurrencia_pagament"] = occurrence
                if result["incidencies_import"] or result["incidencies_classificacio"]:
                    result["aptitud_predictiva"] = "revisar_qualitat_dades"
            monthly_rows.append(result)
    monthly = pd.DataFrame(monthly_rows)

    # Exclusions retain observed values and counts for audit, but never declare
    # zero occurrence nor become eligible as complete model targets.
    if not monthly.empty:
        excluded_mask = monthly["estat_completesa"].eq("exclos")
        monthly.loc[excluded_mask, "ocurrencia_pagament"] = pd.NA

    quality_mask = known_service & (
        ~valid_date
        | (individual["inclòs_historic_mensual"]
           & (individual[fields["estat_import"]].ne("valid")
              | individual[fields["sentit"]].eq("no_determinat")))
    )
    quality_columns = [
        "referencia_moviment", "data_registre_original", "data_registre_corregida",
        "data_registre_efectiva", "Import", "Tipus", "Categoria", "Concepte",
        fields["estat_import"], fields["estat_data"], fields["sentit"],
        "servei", "id_correccio_manual", "motiu_correccio_manual",
    ]
    quality = individual.loc[quality_mask, [column for column in quality_columns if column in individual]].copy()
    quality = quality.rename(columns={
        fields["estat_import"]: "estat_import", fields["estat_data"]: "estat_data",
        fields["sentit"]: "sentit_economic",
    }).reset_index(drop=True)

    complete_mask = monthly["estat_completesa"].eq("complet")
    summaries = []
    for service in SERVEIS_CANONICS:
        service_months = monthly.loc[monthly["servei"].eq(service)]
        complete_months = service_months.loc[complete_mask & service_months["servei"].eq(service)]
        paid = complete_months["ocurrencia_pagament"].eq(True).fillna(False)
        no_paid = complete_months["ocurrencia_pagament"].eq(False).fillna(False)
        known_occurrence = int(paid.sum() + no_paid.sum())
        paid_amounts = pd.to_numeric(
            complete_months.loc[paid, "import_sortides_observades_eur"], errors="coerce"
        ).dropna()
        all_complete_outflows = pd.to_numeric(
            complete_months["import_sortides_observades_eur"], errors="coerce"
        ).dropna()
        service_individual = individual.loc[in_series & individual["servei"].eq(service)]
        service_rows_all = individual.loc[known_service & individual["servei"].eq(service)]
        date_errors = int(service_rows_all[fields["estat_data"]].ne("valid").sum())
        import_errors = int(service_individual[fields["estat_import"]].ne("valid").sum())
        unknown_sense = int(service_individual[fields["sentit"]].eq("no_determinat").sum())
        has_series_quality_issue = date_errors > 0 or import_errors > 0 or unknown_sense > 0
        summaries.append({
            "servei": service,
            "mesos_complets": int(len(complete_months)),
            "mesos_complets_amb_pagament": int(paid.sum()),
            "mesos_complets_sense_pagament": int(no_paid.sum()),
            "mesos_complets_ocurrencia_indeterminada": int(len(complete_months) - known_occurrence),
            "percentatge_ocurrencia_mesos_evaluables": (100.0 * int(paid.sum()) / known_occurrence) if known_occurrence else None,
            "moviments": int(len(service_individual)),
            "import_total_sortides_observades_eur": _sum_finite(service_individual.loc[service_individual[fields["sentit"]].eq("sortida"), fields["import_signe"]].abs()),
            "import_total_entrades_observades_eur": _sum_finite(service_individual.loc[service_individual[fields["sentit"]].eq("entrada"), fields["import_signe"]].abs()),
            "despesa_neta_observada_eur": _sum_finite(service_individual[fields["import_signe"]]),
            "import_total_sortides_mesos_complets_eur": _sum_finite(complete_months["import_sortides_observades_eur"]),
            "import_total_entrades_mesos_complets_eur": _sum_finite(complete_months["import_entrades_observades_eur"]),
            "despesa_neta_mesos_complets_eur": _sum_finite(complete_months["despesa_neta_observada_eur"]),
            "mitjana_pagament_mes_complet_amb_pagament_eur": float(paid_amounts.mean()) if not paid_amounts.empty else None,
            "mediana_pagament_mes_complet_amb_pagament_eur": float(paid_amounts.median()) if not paid_amounts.empty else None,
            "mitjana_mensual_sortides_inclosos_zeros_eur": float(all_complete_outflows.mean()) if not all_complete_outflows.empty else None,
            "mesos_provisionals": int(service_months["estat_completesa"].eq("provisional").sum()),
            "mesos_parcials": int(service_months["estat_completesa"].eq("parcial").sum()),
            "sortides_provisionals_parcials_observades_eur": _sum_finite(service_months.loc[service_months["estat_completesa"].isin(["provisional", "parcial"]), "import_sortides_observades_eur"]),
            "entrades_provisionals_parcials_observades_eur": _sum_finite(service_months.loc[service_months["estat_completesa"].isin(["provisional", "parcial"]), "import_entrades_observades_eur"]),
            "moviments_data_invalida_o_absent": date_errors,
            "moviments_import_invalid_o_absent": import_errors,
            "moviments_sentit_indeterminat": unknown_sense,
            "aptitud_predictiva_serie": "revisar_qualitat_dades" if has_series_quality_issue else "pendent_validacio_representativitat",
            "representativitat": "no_avaluada",
        })
    summary = pd.DataFrame(summaries)

    period_summaries = []
    periods = ["transicio_2022_2023_06", "prioritari_des_de_2023_07"]
    for service in SERVEIS_CANONICS:
        for period in periods:
            period_rows = monthly.loc[
                monthly["servei"].eq(service) & monthly["periode_historic"].eq(period)
            ]
            complete_rows = period_rows.loc[period_rows["estat_completesa"].eq("complet")]
            period_paid = complete_rows["ocurrencia_pagament"].eq(True).fillna(False)
            period_no_paid = complete_rows["ocurrencia_pagament"].eq(False).fillna(False)
            period_known = int(period_paid.sum() + period_no_paid.sum())
            period_summaries.append({
                "servei": service,
                "periode_historic": period,
                "mesos_totals": int(len(period_rows)),
                "mesos_complets": int(len(complete_rows)),
                "mesos_complets_amb_pagament": int(period_paid.sum()),
                "mesos_complets_sense_pagament": int(period_no_paid.sum()),
                "mesos_complets_ocurrencia_indeterminada": int(len(complete_rows) - period_known),
                "percentatge_ocurrencia_mesos_evaluables": (100.0 * int(period_paid.sum()) / period_known) if period_known else None,
                "moviments_observats": int(period_rows["moviments"].sum()),
                "sortides_observades_eur": _sum_finite(period_rows["import_sortides_observades_eur"]),
                "entrades_observades_eur": _sum_finite(period_rows["import_entrades_observades_eur"]),
                "despesa_neta_observada_eur": _sum_finite(period_rows["despesa_neta_observada_eur"]),
                "sortides_només_mesos_complets_eur": _sum_finite(complete_rows["import_sortides_observades_eur"]),
                "entrades_només_mesos_complets_eur": _sum_finite(complete_rows["import_entrades_observades_eur"]),
                "despesa_neta_només_mesos_complets_eur": _sum_finite(complete_rows["despesa_neta_observada_eur"]),
            })
    summary_by_period = pd.DataFrame(period_summaries)

    classified = individual.loc[in_series & individual[fields["estat_import"]].eq("valid") & individual[fields["sentit"]].isin(["sortida", "entrada"])]
    observed_original = _sum_finite(classified["import_original"])
    observed_gross = _sum_finite(classified[fields["import"]].abs())
    classified_gross = _sum_finite(
        pd.concat([
            individual.loc[in_series & individual[fields["estat_import"]].eq("valid") & individual[fields["sentit"]].eq("sortida"), fields["import"]].abs(),
            individual.loc[in_series & individual[fields["estat_import"]].eq("valid") & individual[fields["sentit"]].eq("entrada"), fields["import"]].abs(),
        ], ignore_index=True)
    )
    reconciliation = pd.DataFrame([{
        "moviments_originals_abast": int(in_series.sum()),
        "imports_originals_valids_signe_font_eur": observed_original,
        "imports_originals_valids_magnitud_eur": observed_gross,
        "imports_classificats_agregables_bruts_eur": classified_gross,
        "diferencia_bruta_eur": (observed_gross - classified_gross) if observed_gross is not None and classified_gross is not None else None,
        "tolerancia_absoluta_eur": TOLERANCIA_RECONCILIACIO_EUR,
        "reconciliat": (abs(observed_gross - classified_gross) <= TOLERANCIA_RECONCILIACIO_EUR) if observed_gross is not None and classified_gross is not None else pd.NA,
        "moviments_import_invalid_absent_o_sentit_indeterminat": int((in_series & (individual[fields["estat_import"]].ne("valid") | individual[fields["sentit"]].eq("no_determinat"))).sum()),
    }])

    return {
        "versio_esquema": VERSIO_HISTORIC_PAGAMENTS,
        "data_referencia": reference,
        "retard_mesos_complets": retard_mesos_complets,
        "moviments_individuals": individual,
        "historic_mensual": monthly,
        "resum_per_servei": summary,
        "resum_per_servei_i_periode": summary_by_period,
        "incidencies_qualitat": quality,
        "correccions_aplicades_i_auditoria": correction_audit,
        "reconciliacio_imports": reconciliation,
        "mes_complet_mes_recent": (reference_month - pd.DateOffset(months=retard_mesos_complets + 1)).to_period("M").to_timestamp(),
        "mesos_exclosos": sorted(excluded_months),
        "serveis_exclosos": sorted(excluded_services),
    }
