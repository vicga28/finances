"""Inferència conservadora de períodes de factura i calendaris de pagament.

No consulta serveis externs. Els calendaris documentals (factura/emissió) i
els retards de registre econòmic s'infereixen per separat i no confirmen càrrecs.
"""
from __future__ import annotations

import math

import pandas as pd

from models_explicatius import (
    POLITIQUES_DISPONIBILITAT,
    construir_mostra_entrenament_explicativa,
)


def _date(value):
    result = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(result) else pd.Timestamp(result)


def _add_months_preserving_day(value: pd.Timestamp, months: int) -> pd.Timestamp:
    """Avança mesos conservant el dia de fase i retallant només si cal."""
    period = value.to_period("M") + int(months)
    day = min(value.day, period.days_in_month)
    return period.to_timestamp() + pd.Timedelta(days=day - 1)


def _inferred_period_end(start: pd.Timestamp, cadence_months: int, duration_days: int) -> pd.Timestamp:
    """Usa límits de mes quan concorden amb la durada documental observada."""
    calendar_end = _add_months_preserving_day(start, cadence_months) - pd.Timedelta(days=1)
    calendar_days = (calendar_end - start).days + 1
    if abs(calendar_days - duration_days) <= 3:
        return calendar_end
    return start + pd.Timedelta(days=duration_days - 1)


def agregar_consum_previst_per_periode(
    monthly_df: pd.DataFrame | None, data_inici, data_fi, *, camp_consum: str = "prediccio_recent",
) -> dict[str, object]:
    """Suma una previsió mensual amb repartiment diari només dins el període.

    Si falta qualsevol mes cobert, el consum de període queda absent i es
    retornen els mesos mancats; no s'interpreten absències com a zero.
    """
    start, end = _date(data_inici), _date(data_fi)
    if start is None or end is None or end < start:
        return {"consum_previst": None, "mesos_absents": [], "estat": "periode_invalid"}
    if not isinstance(monthly_df, pd.DataFrame) or monthly_df.empty or not {"mes_objectiu", camp_consum}.issubset(monthly_df.columns):
        return {"consum_previst": None, "mesos_absents": [], "estat": "previsio_mensual_no_disponible"}
    frame = monthly_df.copy(deep=True)
    frame["mes_objectiu"] = pd.to_datetime(frame["mes_objectiu"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    frame[camp_consum] = pd.to_numeric(frame[camp_consum], errors="coerce")
    months = pd.date_range(start.to_period("M").to_timestamp(), end.to_period("M").to_timestamp(), freq="MS")
    by_month = frame.dropna(subset=["mes_objectiu"]).drop_duplicates("mes_objectiu", keep=False).set_index("mes_objectiu")
    missing, total, used = [], 0.0, []
    for month in months:
        left, right = max(start.normalize(), month), min(end.normalize(), month + pd.offsets.MonthEnd(0))
        days = (right - left).days + 1
        if month not in by_month.index or pd.isna(by_month.loc[month, camp_consum]):
            missing.append(month.strftime("%Y-%m"))
            continue
        monthly = float(by_month.loc[month, camp_consum])
        if not math.isfinite(monthly) or monthly < 0:
            missing.append(month.strftime("%Y-%m"))
            continue
        total += monthly * days / month.days_in_month
        used.append(month.strftime("%Y-%m"))
    return {"consum_previst": total if not missing else None,
            "mesos_utilitzats": used, "mesos_absents": missing,
            "estat": "disponible" if not missing else "previsio_mensual_incompleta"}


def construir_calendari_futur_factures(
    factures_df: pd.DataFrame | None, *, servei: str, data_origen,
    horitzo_meses: int = 12, politica_disponibilitat: str = "acreditada",
    correspondencies_df: pd.DataFrame | None = None,
    imports_prevists_df: pd.DataFrame | None = None,
    minim_documents: int = 3,
) -> dict[str, pd.DataFrame]:
    """Infereix una graella de períodes, emissió i registre sense hardcoding.

    La periodicitat/durada es deriva de documents aptes per origen. La data
    d'emissió es deriva de la seva distribució històrica respecte del final del
    període. El registre econòmic requereix correspondències explícites amb
    data d'emissió i data del moviment. Cap mes buit es crea com a zero.
    """
    if politica_disponibilitat not in POLITIQUES_DISPONIBILITAT:
        raise ValueError(f"politica_disponibilitat ha de ser una de {POLITIQUES_DISPONIBILITAT}")
    if isinstance(horitzo_meses, bool) or not isinstance(horitzo_meses, int) or horitzo_meses < 1:
        raise ValueError("horitzo_meses ha de ser enter positiu")
    if isinstance(minim_documents, bool) or not isinstance(minim_documents, int) or minim_documents < 3:
        raise ValueError("minim_documents ha de ser enter com a mínim 3")
    origin = _date(data_origen)
    if origin is None:
        raise ValueError("data_origen absent o invàlida")
    audit = construir_mostra_entrenament_explicativa(
        factures_df, data_origen=origin, politica_disponibilitat=politica_disponibilitat,
        camps_requerits=("servei", "data_inici", "data_fi"), camps_numerics=(),
    )
    eligible = audit["detall"].loc[audit["detall"]["apte_entrenament"]].copy()
    eligible = eligible[eligible["servei_normalitzat"].astype(str).str.casefold().eq(str(servei).casefold())].copy()
    for field in ("data_inici", "data_fi"):
        if field not in eligible:
            eligible[field] = pd.Series(pd.NaT, index=eligible.index, dtype="datetime64[ns]")
    eligible["_start"] = pd.to_datetime(eligible["data_inici"], errors="coerce")
    eligible["_end"] = pd.to_datetime(eligible["data_fi"], errors="coerce")
    eligible = eligible.dropna(subset=["_start", "_end"]).sort_values(["_start", "_end"])
    columns = ["servei", "data_origen", "periode_facturacio_inici_previst", "periode_facturacio_fi_previst",
               "dies_periode_estimats", "data_emissio_probable", "mes_emissio_probable",
               "data_registre_economic_probable", "mes_registre_economic_probable",
               "import_factura_estimat_eur", "estat_import", "politica_disponibilitat",
               "origen_calendari_documental", "origen_patro_registre", "estat_calendari",
               "pagament_confirmat"]
    empty = pd.DataFrame(columns=columns)
    physically_fit = eligible.get("aptitud_fisica", pd.Series(False, index=eligible.index)).map(
        lambda value: str(value).strip().casefold() in {"true", "1", "sí", "si", "yes"}
    )
    diag_rows = [{"servei": servei, "politica_disponibilitat": politica_disponibilitat,
                  "documents_aptes": len(eligible), "estat": "insuficient_documents",
                  "documents_aptes_fisicament": int(physically_fit.sum()),
                  "cadencia_dies_mediana": None, "durada_dies_mediana": None,
                  "cadencia_mesos_mediana": None, "mostra_desfasament_emissio": 0,
                  "mostra_retard_registre": 0, "factures_emeses_sense_registre_observat": 0,
                  "periodes_iniciats_abans_de_l_origen": 0,
                  "data_ultim_periode_fi_conegut": pd.NaT,
                  "data_ultima_factura_emesa": pd.NaT,
                  "data_ultim_registre_economic_observat": pd.NaT,
                  "primer_inici_periodicitat_previst": pd.NaT}]
    diag_rows[0]["data_origen"] = origin

    # Registrem les factures visibles temporalment encara que el període encara
    # no hagi acabat. No són entrenament, però ajuden a identificar períodes en curs.
    detail = audit["detall"].copy(deep=True)
    detail_service = detail.get(
        "servei_normalitzat", pd.Series(index=detail.index, dtype="object")
    ).astype("string").str.casefold().eq(str(servei).casefold())
    availability_field = "data_disponibilitat" if politica_disponibilitat == "acreditada" else "data_emissio"
    availability = pd.to_datetime(detail.get(availability_field, pd.Series(pd.NaT, index=detail.index)), errors="coerce")
    issue_all = pd.to_datetime(detail.get("data_emissio", pd.Series(pd.NaT, index=detail.index)), errors="coerce")
    starts_all = pd.to_datetime(detail.get("data_inici", pd.Series(pd.NaT, index=detail.index)), errors="coerce")
    ends_all = pd.to_datetime(detail.get("data_fi", pd.Series(pd.NaT, index=detail.index)), errors="coerce")
    visible = detail_service & availability.notna() & availability.le(origin)
    visible &= (issue_all.isna() | issue_all.le(origin))
    if "duplicat_exclos" in detail:
        visible &= ~detail["duplicat_exclos"].map(lambda value: str(value).strip().casefold() in {"true", "1", "sí", "si", "yes"})
    in_progress = visible & starts_all.notna() & ends_all.notna() & starts_all.le(origin) & ends_all.gt(origin)
    has_register_observation_field = "data_registre_economic_observada" in detail
    register_dates_all = pd.to_datetime(detail.get(
        "data_registre_economic_observada", pd.Series(pd.NaT, index=detail.index)
    ), errors="coerce")
    no_observed_register = visible & issue_all.notna() & register_dates_all.isna()
    if not has_register_observation_field:
        no_observed_register &= False
    diag_rows[0]["periodes_iniciats_abans_de_l_origen"] = int(in_progress.sum())
    diag_rows[0]["factures_emeses_sense_registre_observat"] = int(no_observed_register.sum())
    if len(eligible) < minim_documents:
        return {"calendari": empty, "diagnostic": pd.DataFrame(diag_rows), "patro_registre": pd.DataFrame()}

    unique_starts = eligible["_start"].drop_duplicates().sort_values()
    month_ordinals = unique_starts.dt.year * 12 + unique_starts.dt.month
    gaps = month_ordinals.diff().dropna()
    gaps = gaps[gaps.gt(0)]
    durations = (eligible["_end"] - eligible["_start"]).dt.days + 1
    cadence_months = float(gaps.median()) if len(gaps) >= 2 else None
    cadence = float(unique_starts.diff().dt.days.dropna().median()) if len(unique_starts) >= 3 else None
    duration = float(durations.median()) if len(durations) >= minim_documents else None
    if (cadence_months is None or duration is None or cadence_months <= 0
            or duration <= 0 or not math.isclose(cadence_months, round(cadence_months), abs_tol=0.25)):
        diag_rows[0].update({"estat": "cadencia_o_durada_no_estimable"})
        return {"calendari": empty, "diagnostic": pd.DataFrame(diag_rows), "patro_registre": pd.DataFrame()}

    emissions = pd.to_datetime(eligible.get("data_emissio", pd.Series(pd.NaT, index=eligible.index)), errors="coerce")
    emission_lags = (emissions - eligible["_end"]).dt.days.dropna()
    emission_lags = emission_lags[emission_lags.index.isin(eligible.index)]
    emission_lag = float(emission_lags.median()) if len(emission_lags) >= minim_documents else None
    issue_evidence = eligible.loc[emissions.notna()].copy()

    pay_pattern = pd.DataFrame()
    payment_lag = None
    pay_count = 0
    if isinstance(correspondencies_df, pd.DataFrame) and {"servei", "data_emissio", "data_registre_economic"}.issubset(correspondencies_df.columns):
        pairs = correspondencies_df.copy(deep=True)
        pairs = pairs[pairs["servei"].astype(str).str.casefold().eq(str(servei).casefold())]
        pairs["_issue"] = pd.to_datetime(pairs["data_emissio"], errors="coerce")
        pairs["_registered"] = pd.to_datetime(pairs["data_registre_economic"], errors="coerce")
        pairs = pairs.dropna(subset=["_issue", "_registered"])
        pairs = pairs[pairs["_issue"].le(origin) & pairs["_registered"].le(origin)]
        offsets = (pairs["_registered"] - pairs["_issue"]).dt.days
        pay_pattern = pd.DataFrame({"desfasament_registre_des_de_emissio_dies": offsets})
        pay_count = len(offsets)
        if pay_count >= minim_documents:
            payment_lag = float(offsets.median())
    payment_rows = []
    if payment_lag is not None:
        pay_pattern["servei"] = servei
        pay_pattern["politica_disponibilitat"] = politica_disponibilitat
        pay_pattern["mostra"] = pay_count

    # Una factura coneguda i emesa sense moviment seleccionat pot ser pendent,
    # però l'absència de correspondència no confirma que no s'hagi pagat.
    # Només projectem la seva data probable quan hi ha evidència d'un retard.
    if "data_registre_economic_observada" in eligible and emissions.notna().any():
        observed_register = pd.to_datetime(
            eligible["data_registre_economic_observada"], errors="coerce"
        )
        known_issued = emissions.notna() & emissions.le(origin)
        possible_pending = eligible.loc[known_issued & observed_register.isna()]
        for idx, invoice in possible_pending.iterrows():
            issue_date = pd.to_datetime(invoice.get("data_emissio"), errors="coerce")
            register_date = issue_date + pd.Timedelta(days=int(round(payment_lag))) if payment_lag is not None else pd.NaT
            payment_rows.append({
                "servei": servei, "data_origen": origin,
                "periode_facturacio_inici_previst": pd.to_datetime(invoice.get("data_inici"), errors="coerce"),
                "periode_facturacio_fi_previst": pd.to_datetime(invoice.get("data_fi"), errors="coerce"),
                "dies_periode_estimats": int((pd.to_datetime(invoice.get("data_fi")) - pd.to_datetime(invoice.get("data_inici"))).days + 1),
                "data_emissio_probable": issue_date,
                "mes_emissio_probable": issue_date.to_period("M").strftime("%Y-%m"),
                "data_registre_economic_probable": register_date,
                "mes_registre_economic_probable": register_date.to_period("M").strftime("%Y-%m") if pd.notna(register_date) else pd.NA,
                "import_factura_estimat_eur": invoice.get("import_total", pd.NA),
                "estat_import": "import_documental_conegut",
                "politica_disponibilitat": politica_disponibilitat,
                "origen_calendari_documental": "factura_coneguda_emesa_sense_registre_observat",
                "origen_patro_registre": "retard_empiric_de_correspondencies" if payment_lag is not None else "sense_evidencia_suficient",
                "estat_calendari": "possible_pendent_no_confirmat",
                "pagament_confirmat": False,
            })

    last_start, last_end = eligible["_start"].max(), eligible["_end"].max()
    cadence_month_count, duration_days = max(1, int(round(cadence_months))), max(1, int(round(duration)))
    next_start = _add_months_preserving_day(last_start, cadence_month_count)
    # Avança per la fase observada, no per origin + 1 dia. Així els orígens
    # consecutius no desplacen el calendari bimestral al seu propi dia.
    origin_day = origin.normalize()
    # Els dos extrems documentals són inclusius. Si la fase mensual inferida
    # cau dins l'últim dia conegut, inicia l'interval l'endemà; no avancis una
    # cadència sencera, perquè això omet el primer horitzó.
    if next_start <= last_end:
        next_start = last_end + pd.Timedelta(days=1)
    while next_start < last_end or _inferred_period_end(next_start, cadence_month_count, duration_days) < origin_day:
        next_start = _add_months_preserving_day(next_start, cadence_month_count)
    diag_rows[0].update({
        "data_ultim_periode_fi_conegut": last_end,
        "data_ultima_factura_emesa": emissions.max() if emissions.notna().any() else pd.NaT,
        "data_ultim_registre_economic_observat": register_dates_all.loc[visible & register_dates_all.notna()].max()
            if (visible & register_dates_all.notna()).any() else pd.NaT,
        "primer_inici_periodicitat_previst": next_start,
    })
    horizon_end = (origin.to_period("M") + horitzo_meses).end_time.normalize()
    import_map = {}
    if isinstance(imports_prevists_df, pd.DataFrame) and {"data_inici", "data_fi", "import_factura_estimat_eur"}.issubset(imports_prevists_df.columns):
        for _, row in imports_prevists_df.iterrows():
            start_key, end_key = _date(row["data_inici"]), _date(row["data_fi"])
            if start_key is not None and end_key is not None:
                import_map[(start_key.normalize(), end_key.normalize())] = row.get("import_factura_estimat_eur")
    while next_start <= horizon_end:
        next_end = _inferred_period_end(next_start, cadence_month_count, duration_days)
        issue_date = next_end + pd.Timedelta(days=int(round(emission_lag))) if emission_lag is not None else pd.NaT
        register_date = issue_date + pd.Timedelta(days=int(round(payment_lag))) if payment_lag is not None and pd.notna(issue_date) else pd.NaT
        amount = import_map.get((next_start.normalize(), next_end.normalize()), pd.NA)
        payment_rows.append({
            "servei": servei, "data_origen": origin,
            "periode_facturacio_inici_previst": next_start,
            "periode_facturacio_fi_previst": next_end,
            "dies_periode_estimats": (next_end - next_start).days + 1,
            "data_emissio_probable": issue_date,
            "mes_emissio_probable": issue_date.to_period("M").strftime("%Y-%m") if pd.notna(issue_date) else pd.NA,
            "data_registre_economic_probable": register_date,
            "mes_registre_economic_probable": register_date.to_period("M").strftime("%Y-%m") if pd.notna(register_date) else pd.NA,
            "import_factura_estimat_eur": amount,
            "estat_import": "disponible" if pd.notna(amount) else "no_disponible",
            "politica_disponibilitat": politica_disponibilitat,
            "origen_calendari_documental": "periodicitat_i_durada_mediana_historica",
            "origen_patro_registre": "correspondencies_explicites" if payment_lag is not None else "sense_evidencia_suficient",
            "estat_calendari": "periòdic_estimatiu_no_confirmat",
            "pagament_confirmat": False,
        })
        next_start = _add_months_preserving_day(next_start, cadence_month_count)
    diagnostic_state = "disponible" if payment_rows else "sense_periodes_futurs_estimables"
    diag_rows[0].update({"estat": diagnostic_state, "cadencia_dies_mediana": cadence,
                         "cadencia_mesos_mediana": cadence_months,
                         "durada_dies_mediana": duration,
                         "mostra_desfasament_emissio": len(emission_lags),
                         "mostra_retard_registre": pay_count,
                         "retard_registre_dies_median": payment_lag})
    return {"calendari": pd.DataFrame(payment_rows, columns=columns),
            "diagnostic": pd.DataFrame(diag_rows), "patro_registre": pay_pattern}


def agregar_factures_per_mes_registre(calendari_df: pd.DataFrame | None) -> pd.DataFrame:
    """Agrega imports previstos per mes probable de registre sense zeros ficticis."""
    columns = ["servei", "mes_registre_economic_probable", "factures_previstes",
               "imports_disponibles", "import_factures_previstes_eur", "politica_disponibilitat",
               "pagaments_confirmats"]
    if not isinstance(calendari_df, pd.DataFrame) or calendari_df.empty:
        return pd.DataFrame(columns=columns)
    df = calendari_df.dropna(subset=["mes_registre_economic_probable"]).copy()
    if df.empty:
        return pd.DataFrame(columns=columns)
    df["import_factura_estimat_eur"] = pd.to_numeric(df["import_factura_estimat_eur"], errors="coerce")
    grouped = df.groupby(["servei", "mes_registre_economic_probable", "politica_disponibilitat"], dropna=False).agg(
        factures_previstes=("import_factura_estimat_eur", "size"),
        imports_disponibles=("import_factura_estimat_eur", "count"),
        import_factures_previstes_eur=("import_factura_estimat_eur", lambda s: s.sum(min_count=1)),
        pagaments_confirmats=("pagament_confirmat", "sum"),
    ).reset_index()
    return grouped[columns]
