"""Models de referència purs per a l'ocurrència i els imports de sortida."""

from __future__ import annotations

import math

import pandas as pd

from normalitzacio_moviments import SERVEIS_CANONICS


MODEL_MENSUAL = "periodicitat_mensual"
MODEL_BIMENSUAL = "periodicitat_bimestral_fase_inferida"
MODEL_FREQ_RECENT = "freq_empirica_recent"
MODELS_OCURRENCIA = [MODEL_MENSUAL, MODEL_BIMENSUAL, MODEL_FREQ_RECENT]
MODEL_MEDIANA_3 = "mediana_ultims_3_pagaments"
MODEL_MEDIANA_6 = "mediana_ultims_6_pagaments"
MODEL_ESTACIONAL = "mediana_mateix_mes_calendari"
MODEL_NIVELL_ESTABLE = "ultim_nivell_estable"
MODEL_ULTIM = "ultim_pagament_valid"
MODELS_IMPORT = [
    MODEL_MEDIANA_3, MODEL_MEDIANA_6, MODEL_ESTACIONAL,
    MODEL_NIVELL_ESTABLE, MODEL_ULTIM,
]
BASELINES_SERVEIS = {
    "Aigua": (MODEL_BIMENSUAL, MODEL_MEDIANA_6),
    "Electricitat": (MODEL_MENSUAL, MODEL_MEDIANA_3),
    "Gas": (MODEL_BIMENSUAL, MODEL_MEDIANA_3),
    "WiFi": (MODEL_MENSUAL, MODEL_ULTIM),
}

_MONTHLY_REQUIRED = {
    "servei", "mes_clau", "periode_historic", "estat_completesa",
    "import_sortides_observades_eur", "import_entrades_observades_eur",
    "despesa_neta_observada_eur", "ocurrencia_pagament",
}


def _date(value) -> pd.Timestamp:
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise ValueError("data_referencia ha de ser una data vàlida")
    result = pd.Timestamp(parsed)
    if result.tzinfo is not None:
        result = result.tz_localize(None)
    return result.normalize()


def _finite(value) -> float | None:
    parsed = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    return float(parsed) if pd.notna(parsed) and math.isfinite(float(parsed)) else None


def _number(value, default=0) -> int:
    parsed = _finite(value)
    return int(parsed) if parsed is not None else default


def _month_series(frame: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(frame["mes_clau"].astype("string") + "-01", errors="coerce")


def _limitations(*items: str) -> str:
    return "; ".join(item for item in items if item)


def _occurrence_specs(
    observations: pd.DataFrame,
    *,
    observation_window: int,
    minimum_frequency_observations: int,
    minimum_monthly_observations: int,
    monthly_minimum_frequency: float,
    minimum_months_per_phase: int,
    bimonthly_minimum_phase_frequency: float,
    bimonthly_maximum_other_frequency: float,
) -> list[dict]:
    recent = observations.tail(observation_window).copy()
    n = len(recent)
    if n:
        month_dates = _month_series(recent)
        occurrence = recent["ocurrencia_pagament"].astype(bool)
        frequency = float(occurrence.mean())
        paid = int(occurrence.sum())
        window_start, window_end = month_dates.min(), month_dates.max()
    else:
        month_dates = pd.Series(dtype="datetime64[ns]")
        occurrence = pd.Series(dtype=bool)
        frequency = None
        paid = 0
        window_start = window_end = pd.NaT

    monthly_ok = n >= minimum_monthly_observations and frequency is not None and frequency >= monthly_minimum_frequency
    monthly_state = (
        "patro_mensual_inferit" if monthly_ok else
        "observacions_insuficients" if n < minimum_monthly_observations else
        "patro_mensual_no_confirmat"
    )

    phase = None
    parity_counts = {"senar": 0, "parell": 0}
    parity_rates = {"senar": None, "parell": None}
    bimonthly_state = "observacions_insuficients"
    if n:
        parity = month_dates.dt.month.mod(2).map({1: "senar", 0: "parell"})
        for label in ("senar", "parell"):
            mask = parity.eq(label)
            parity_counts[label] = int(mask.sum())
            parity_rates[label] = float(occurrence.loc[mask].mean()) if mask.any() else None
        enough_phase = all(parity_counts[label] >= minimum_months_per_phase for label in parity_counts)
        if enough_phase:
            ordered = sorted(
                [(label, parity_rates[label]) for label in ("senar", "parell")],
                key=lambda pair: pair[1], reverse=True,
            )
            top_label, top_rate = ordered[0]
            other_rate = ordered[1][1]
            if top_rate == other_rate:
                bimonthly_state = "fase_ambigua_per_empat"
            elif top_rate >= bimonthly_minimum_phase_frequency and other_rate <= bimonthly_maximum_other_frequency:
                phase = top_label
                bimonthly_state = "fase_bimestral_inferida"
            else:
                bimonthly_state = "patro_bimestral_no_confirmat"

    frequency_state = (
        "referencia_empirica_recent" if n >= minimum_frequency_observations else
        "observacions_insuficients"
    )
    shared = {
        "n_observacions": int(n),
        "ocurrencies_observades": int(paid),
        "frequencia_empirica": frequency,
        "finestra_inici": window_start,
        "finestra_fi": window_end,
        "mesos_senar_observats": parity_counts["senar"],
        "mesos_parells_observats": parity_counts["parell"],
        "freq_senar": parity_rates["senar"],
        "freq_parell": parity_rates["parell"],
    }
    return [
        {
            **shared, "model_ocurrencia": MODEL_MENSUAL,
            "estat_model_ocurrencia": monthly_state,
            "probabilitat_mensual": 1.0 if monthly_ok else None,
            "fase_bimestral": None,
            "limitacions_ocurrencia": "La periodicitat mensual només es declara quan la freqüència observada recent arriba al llindar configurat.",
        },
        {
            **shared, "model_ocurrencia": MODEL_BIMENSUAL,
            "estat_model_ocurrencia": bimonthly_state,
            "probabilitat_mensual": None,
            "fase_bimestral": phase,
            "limitacions_ocurrencia": "La fase senar/parell s'infereix de la finestra recent; no és una regla fixa del servei.",
        },
        {
            **shared, "model_ocurrencia": MODEL_FREQ_RECENT,
            "estat_model_ocurrencia": frequency_state,
            "probabilitat_mensual": frequency if n >= minimum_frequency_observations else None,
            "fase_bimestral": None,
            "limitacions_ocurrencia": "Freqüència de referència, sense modelar calendari ni regularitat.",
        },
    ]


def _amount_specs(
    training: pd.DataFrame,
    *,
    median_windows: tuple[int, ...],
    minimum_seasonal_observations: int,
    stable_observations: int,
    stable_absolute_tolerance_eur: float,
    stable_relative_tolerance: float,
) -> list[dict]:
    valid_amounts = training.loc[
        pd.to_numeric(training["import_sortides_observades_eur"], errors="coerce").gt(0)
    ].copy()
    valid_amounts["_amount"] = pd.to_numeric(valid_amounts["import_sortides_observades_eur"], errors="coerce")
    valid_amounts = valid_amounts.loc[
        valid_amounts["_amount"].map(lambda x: pd.notna(x) and math.isfinite(float(x)))
    ].sort_values("mes_clau")
    values = valid_amounts["_amount"].tolist()
    dates = _month_series(valid_amounts)

    def recent_median(window: int) -> dict:
        selected = valid_amounts.tail(window)
        enough = len(selected) == window
        return {
            "import_condicional_eur": float(selected["_amount"].median()) if enough else None,
            "n_observacions_import": int(len(selected)),
            "finestra_import_inici": _month_series(selected).min() if enough else pd.NaT,
            "finestra_import_fi": _month_series(selected).max() if enough else pd.NaT,
            "estat_suficiencia_import": "suficient" if enough else "observacions_condicionades_insuficients",
            "limitacions_import": f"Mediana de les darreres {window} ocurrències mensuals completes amb sortida positiva; els zeros no hi entren.",
        }

    specs = []
    for window in median_windows:
        model_name = (
            MODEL_MEDIANA_3 if window == 3 else
            MODEL_MEDIANA_6 if window == 6 else
            f"mediana_ultims_{window}_pagaments"
        )
        specs.append({"model_import": model_name, **recent_median(window)})

    # La part estacional es calcula per mes objectiu més endavant.
    specs.append({
        "model_import": MODEL_ESTACIONAL,
        "import_condicional_eur": None,
        "n_observacions_import": 0,
        "finestra_import_inici": pd.NaT,
        "finestra_import_fi": pd.NaT,
        "estat_suficiencia_import": "pendent_mes_objectiu",
        "limitacions_import": f"Mediana d'ocurrències positives del mateix mes en anys anteriors; mínim configurat {minimum_seasonal_observations}.",
    })

    last_stable_amount = None
    stable_n = 0
    stable_start = stable_end = pd.NaT
    stable_state = "darrer_nivell_no_estable"
    # Aquest model demana meses de pagament consecutius; les seqüències
    # bimestrals no s'interpreten com un nivell mensual fix.
    if len(training) >= stable_observations:
        tail = training.sort_values("mes_clau").tail(stable_observations).copy()
        tail_amounts = pd.to_numeric(tail["import_sortides_observades_eur"], errors="coerce")
        tail_dates = _month_series(tail)
        consecutive = (
            len(tail) == stable_observations
            and all(
                (tail_dates.iloc[i].to_period("M") - tail_dates.iloc[i - 1].to_period("M")).n == 1
                for i in range(1, len(tail_dates))
            )
        )
        if consecutive and tail_amounts.notna().all() and tail_amounts.gt(0).all():
            center = float(tail_amounts.median())
            tolerance = max(stable_absolute_tolerance_eur, abs(center) * stable_relative_tolerance)
            if float((tail_amounts - center).abs().max()) <= tolerance:
                last_stable_amount = center
                stable_n = len(tail)
                stable_start, stable_end = tail_dates.min(), tail_dates.max()
                stable_state = "darrer_nivell_estable_inferit"
    specs.append({
        "model_import": MODEL_NIVELL_ESTABLE,
        "import_condicional_eur": last_stable_amount,
        "n_observacions_import": stable_n,
        "finestra_import_inici": stable_start,
        "finestra_import_fi": stable_end,
        "estat_suficiencia_import": stable_state,
        "limitacions_import": "Nivell inferit només si els darrers mesos complets consecutius tenen sortides positives estables; llindar absolut/relatiu configurable.",
    })
    specs.append({
        "model_import": MODEL_ULTIM,
        "import_condicional_eur": float(values[-1]) if values else None,
        "n_observacions_import": 1 if values else 0,
        "finestra_import_inici": dates.iloc[-1] if values else pd.NaT,
        "finestra_import_fi": dates.iloc[-1] if values else pd.NaT,
        "estat_suficiencia_import": "darrer_pagament_valid" if values else "cap_pagament_valid",
        "limitacions_import": "Última sortida mensual positiva observada en un mes complet; referència senzilla, sensible a canvis recents.",
    })
    return specs


def predecir_pagaments(
    historic: dict[str, object],
    *,
    data_referencia=None,
    incloure_transicio: bool = False,
    horitzo_meses: int = 12,
    finestra_ocurrencia_meses: int = 12,
    minim_observacions_freq: int = 6,
    minim_observacions_mensual: int = 8,
    freq_minima_mensual: float = 0.80,
    minim_mesos_per_fase: int = 3,
    freq_minima_fase_bimestral: float = 0.75,
    freq_maxima_altra_fase: float = 0.25,
    minim_observacions_estacionals: int = 2,
    finestres_medianes_import: tuple[int, ...] = (3, 6),
    observacions_nivell_estable: int = 3,
    tolerancia_nivell_absoluta_eur: float = 0.25,
    tolerancia_nivell_relativa: float = 0.03,
) -> dict[str, object]:
    """Genera models de referència per servei i mesos futurs naturals.

    L'objectiu són les sortides mensuals registrades, no els imports de factures
    ni càrrecs bancaris verificats. Només s'entrenen mesos complets fins al
    darrer mes complet calculat des de ``data_referencia`` i el retard de la
    política d'històric. El període prioritari és el predeterminat.
    """
    if not isinstance(historic, dict) or not isinstance(historic.get("historic_mensual"), pd.DataFrame):
        raise TypeError("historic ha de ser el resultat de construir_historic_pagaments()")
    frame = historic["historic_mensual"].copy(deep=True)
    missing = _MONTHLY_REQUIRED.difference(frame.columns)
    if missing:
        raise ValueError(f"Falten columnes a historic_mensual: {sorted(missing)}")
    if isinstance(horitzo_meses, bool) or not isinstance(horitzo_meses, int) or horitzo_meses < 1:
        raise ValueError("horitzo_meses ha de ser un enter positiu")
    if not isinstance(incloure_transicio, bool):
        raise ValueError("incloure_transicio ha de ser booleà")
    if not isinstance(finestres_medianes_import, (tuple, list)) or not finestres_medianes_import:
        raise ValueError("finestres_medianes_import ha de contenir una o més finestres enteres")
    median_windows = tuple(finestres_medianes_import)
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in median_windows):
        raise ValueError("Les finestres de mediana han de ser enters positius")
    if len(set(median_windows)) != len(median_windows):
        raise ValueError("Les finestres de mediana no es poden repetir")
    numeric_options = [
        minim_observacions_freq, minim_observacions_mensual, minim_mesos_per_fase,
        minim_observacions_estacionals, observacions_nivell_estable,
        finestra_ocurrencia_meses,
    ]
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in numeric_options):
        raise ValueError("Els mínims i finestres han de ser enters positius")
    if not 0 <= freq_minima_mensual <= 1 or not 0 <= freq_minima_fase_bimestral <= 1 or not 0 <= freq_maxima_altra_fase <= 1:
        raise ValueError("Les freqüències llindar han d'estar entre 0 i 1")
    if tolerancia_nivell_absoluta_eur < 0 or tolerancia_nivell_relativa < 0:
        raise ValueError("Les toleràncies del nivell estable no poden ser negatives")

    reference_value = data_referencia if data_referencia is not None else historic.get("data_referencia")
    reference = _date(reference_value)
    reference_month = reference.to_period("M").to_timestamp()
    delay = historic.get("retard_mesos_complets", 1)
    if isinstance(delay, bool) or not isinstance(delay, int) or delay < 0:
        raise ValueError("La política d'històric conté un retard invàlid")
    last_complete = reference_month - pd.DateOffset(months=delay + 1)
    training_end = last_complete.to_period("M").to_timestamp()
    allowed_periods = {"prioritari_des_de_2023_07"}
    if incloure_transicio:
        allowed_periods.add("transicio_2022_2023_06")

    frame["_month"] = _month_series(frame)
    in_reference = frame["_month"].notna() & frame["_month"].le(reference_month)
    not_excluded = frame["estat_completesa"].ne("exclos")
    in_period = frame["periode_historic"].isin(allowed_periods)
    complete_by_policy = frame["_month"].le(training_end)
    training = frame.loc[in_reference & not_excluded & in_period & complete_by_policy].copy()
    training = training.loc[training["servei"].isin(SERVEIS_CANONICS)].copy()
    training = training.sort_values(["servei", "_month"]).reset_index(drop=True)

    # Els mesos provisionals/parcials es retornen com a context; no entren en
    # cap estimador d'aquesta versió.
    recent_mask = (
        frame["servei"].isin(SERVEIS_CANONICS)
        & frame["_month"].gt(training_end)
        & frame["_month"].le(reference_month)
        & frame["estat_completesa"].ne("exclos")
    )
    recent_observations = frame.loc[recent_mask].drop(columns=["_month"]).copy().sort_values(
        ["servei", "mes_clau"]
    ).reset_index(drop=True)
    if not recent_observations.empty:
        recent_observations["motiu_exclusio_entrenament"] = "mes_provisional_o_parcial"
        recent_observations["utilitzat_entrenament"] = False

    target_months = pd.date_range(
        reference_month + pd.DateOffset(months=1), periods=horitzo_meses, freq="MS"
    )
    service_quality_notes = {}
    quality_summary = historic.get("resum_per_servei")
    if isinstance(quality_summary, pd.DataFrame) and "servei" in quality_summary.columns:
        for _, quality_row in quality_summary.iterrows():
            quality_notes = []
            if _number(quality_row.get("moviments_data_invalida_o_absent")):
                quality_notes.append(
                    f"{_number(quality_row.get('moviments_data_invalida_o_absent'))} moviment(s) del servei tenen data absent/invàlida i no es poden atribuir a un mes."
                )
            if _number(quality_row.get("moviments_import_invalid_o_absent")):
                quality_notes.append(
                    f"{_number(quality_row.get('moviments_import_invalid_o_absent'))} import(s) absent(s)/invàlid(s) del servei es revisen separadament."
                )
            if _number(quality_row.get("moviments_sentit_indeterminat")):
                quality_notes.append(
                    f"{_number(quality_row.get('moviments_sentit_indeterminat'))} moviment(s) no tenen sentit econòmic determinat."
                )
            service_quality_notes[str(quality_row["servei"])] = _limitations(*quality_notes)
    occurrence_models = []
    amount_models = []
    predictions = []
    limitations_common = [
        "La completesa és declarada pel propietari i no acredita la data real d'introducció de cada fila.",
        "La data de DATA no és una data de càrrec bancari verificada.",
        "Els ingressos no es prediuen ni es tracten com a devolucions confirmades.",
    ]
    for service in SERVEIS_CANONICS:
        service_training = training.loc[training["servei"].eq(service)].copy()
        if "incidencies_import" in service_training:
            amount_clean = pd.to_numeric(service_training["incidencies_import"], errors="coerce").fillna(0).eq(0)
        else:
            amount_clean = pd.Series(True, index=service_training.index)
        if "incidencies_classificacio" in service_training:
            class_clean = pd.to_numeric(service_training["incidencies_classificacio"], errors="coerce").fillna(0).eq(0)
        elif "moviments_sentit_no_determinat" in service_training:
            class_clean = pd.to_numeric(service_training["moviments_sentit_no_determinat"], errors="coerce").fillna(0).eq(0)
        else:
            class_clean = pd.Series(True, index=service_training.index)

        occurrence_training = service_training.loc[
            class_clean & service_training["ocurrencia_pagament"].notna()
        ].copy()
        occurrence_models_service = _occurrence_specs(
            occurrence_training,
            observation_window=finestra_ocurrencia_meses,
            minimum_frequency_observations=minim_observacions_freq,
            minimum_monthly_observations=minim_observacions_mensual,
            monthly_minimum_frequency=freq_minima_mensual,
            minimum_months_per_phase=minim_mesos_per_fase,
            bimonthly_minimum_phase_frequency=freq_minima_fase_bimestral,
            bimonthly_maximum_other_frequency=freq_maxima_altra_fase,
        )
        for occurrence_model in occurrence_models_service:
            occurrence_models.append({
                "servei": service,
                **occurrence_model,
                "limitacions_qualitat_serie": service_quality_notes.get(service, ""),
                "data_referencia": reference,
                "ultim_mes_complet": training_end,
                "periode_entrenament": "transicio_i_prioritari" if incloure_transicio else "prioritari_des_de_2023_07",
                "procedencia": "historic_mensual de sortides registrades a DATA",
            })

        amount_training = service_training.loc[amount_clean & class_clean].copy()
        amount_specs = _amount_specs(
            amount_training,
            median_windows=median_windows,
            minimum_seasonal_observations=minim_observacions_estacionals,
            stable_observations=observacions_nivell_estable,
            stable_absolute_tolerance_eur=tolerancia_nivell_absoluta_eur,
            stable_relative_tolerance=tolerancia_nivell_relativa,
        )
        for amount_spec in amount_specs:
            amount_models.append({
                "servei": service,
                **amount_spec,
                "limitacions_qualitat_serie": service_quality_notes.get(service, ""),
                "n_mesos_complets_entrenament": int(len(amount_training)),
                "data_referencia": reference,
                "ultim_mes_complet": training_end,
                "periode_entrenament": "transicio_i_prioritari" if incloure_transicio else "prioritari_des_de_2023_07",
                "procedencia": "sortides mensuals registrades a DATA, condicionades a ocurrència",
            })

        complete_rows = amount_training.sort_values("_month")
        for occurrence_model in occurrence_models_service:
            for amount_spec in amount_specs:
                for target in target_months:
                    if amount_spec["model_import"] == MODEL_ESTACIONAL:
                        seasonal = complete_rows.loc[
                            complete_rows["_month"].dt.month.eq(target.month)
                            & pd.to_numeric(complete_rows["import_sortides_observades_eur"], errors="coerce").gt(0)
                        ].copy()
                        seasonal_amounts = pd.to_numeric(
                            seasonal["import_sortides_observades_eur"], errors="coerce"
                        )
                        enough = len(seasonal_amounts) >= minim_observacions_estacionals
                        amount = float(seasonal_amounts.median()) if enough else None
                        amount_n = int(len(seasonal_amounts))
                        amount_start = seasonal["_month"].min() if enough else pd.NaT
                        amount_end = seasonal["_month"].max() if enough else pd.NaT
                        amount_state = "suficient" if enough else "historial_estacional_insuficient"
                        amount_limit = amount_spec["limitacions_import"]
                    else:
                        amount = amount_spec["import_condicional_eur"]
                        amount_n = amount_spec["n_observacions_import"]
                        amount_start = amount_spec["finestra_import_inici"]
                        amount_end = amount_spec["finestra_import_fi"]
                        amount_state = amount_spec["estat_suficiencia_import"]
                        amount_limit = amount_spec["limitacions_import"]

                    if occurrence_model["model_ocurrencia"] == MODEL_MENSUAL:
                        probability = occurrence_model["probabilitat_mensual"]
                    elif occurrence_model["model_ocurrencia"] == MODEL_BIMENSUAL:
                        phase = occurrence_model["fase_bimestral"]
                        probability = (
                            float((target.month % 2 == 1) if phase == "senar" else (target.month % 2 == 0))
                            if phase in {"senar", "parell"} else None
                        )
                    else:
                        probability = occurrence_model["probabilitat_mensual"]

                    if probability is None:
                        predicted_occurrence = pd.NA
                        calendar_amount = None
                        expected_amount = None
                        sufficiency = "ocurrencia_insuficient"
                    else:
                        predicted_occurrence = True if probability > 0.5 else False if probability < 0.5 else pd.NA
                        expected_amount = (
                            0.0 if probability == 0 else
                            float(probability * amount) if amount is not None else None
                        )
                        if probability < 0.5:
                            calendar_amount = 0.0
                        elif probability > 0.5 and amount is not None:
                            calendar_amount = float(amount)
                        else:
                            calendar_amount = None
                        sufficiency = (
                            "suficient" if expected_amount is not None else
                            "import_condicional_insuficient" if probability > 0 else
                            "suficient_sense_pagament_previst"
                        )
                    limitations = _limitations(
                        *limitations_common,
                        occurrence_model["limitacions_ocurrencia"],
                        amount_limit,
                        service_quality_notes.get(service, ""),
                        "Calendari modal no definit si P(ocurrència)=0,5." if probability == 0.5 else "",
                    )
                    predictions.append({
                        "servei": service,
                        "mes_objectiu": target,
                        "any_objectiu": int(target.year),
                        "mes_numero_objectiu": int(target.month),
                        "estat_mes_objectiu": "futur_post_referencia",
                        "data_referencia": reference,
                        "ultim_mes_complet": training_end,
                        "model_ocurrencia": occurrence_model["model_ocurrencia"],
                        "estat_model_ocurrencia": occurrence_model["estat_model_ocurrencia"],
                        "probabilitat_ocurrencia_sortida": probability,
                        "ocurrencia_prevista": predicted_occurrence,
                        "model_import": amount_spec["model_import"],
                        "import_condicional_pagament_eur": amount,
                        # P(ocurrència) × mediana condicional és una estimació
                        # ponderada, no necessàriament l'esperança matemàtica.
                        "import_ponderat_per_probabilitat_eur": expected_amount,
                        "import_calendari_mes_probable_eur": calendar_amount,
                        "n_observacions_entrenament_ocurrencia": occurrence_model["n_observacions"],
                        "n_ocurrencies_entrenament": occurrence_model["ocurrencies_observades"],
                        "n_observacions_entrenament_import": amount_n,
                        "finestra_entrenament_ocurrencia_inici": occurrence_model["finestra_inici"],
                        "finestra_entrenament_ocurrencia_fi": occurrence_model["finestra_fi"],
                        "finestra_entrenament_import_inici": amount_start,
                        "finestra_entrenament_import_fi": amount_end,
                        "periode_entrenament": "transicio_i_prioritari" if incloure_transicio else "prioritari_des_de_2023_07",
                        "estat_suficiencia": sufficiency,
                        "estat_suficiencia_import": amount_state,
                        "freq_empirica_recent": occurrence_model["frequencia_empirica"],
                        "fase_bimestral_inferida": occurrence_model["fase_bimestral"],
                        "sentit_prediccio": "sortida_economica_registrada_no_pagament_bancari_verificat",
                        "limitacions": limitations,
                    })

    predictions_df = pd.DataFrame(predictions)
    if predictions_df.empty:
        monthly_totals = pd.DataFrame()
        annual_totals = pd.DataFrame()
    else:
        totals_rows = []
        combo_cols = ["model_ocurrencia", "model_import"]
        for (occurrence_model, amount_model, target), group in predictions_df.groupby(
            combo_cols + ["mes_objectiu"], dropna=False, sort=True
        ):
            expected_values = pd.to_numeric(group["import_ponderat_per_probabilitat_eur"], errors="coerce")
            calendar_values = pd.to_numeric(group["import_calendari_mes_probable_eur"], errors="coerce")
            expected_available = len(group) == len(SERVEIS_CANONICS) and expected_values.notna().all()
            if not expected_available:
                continue
            totals_rows.append({
                "mes_objectiu": target,
                "model_ocurrencia": occurrence_model,
                "model_import": amount_model,
                "serveis_inclosos": len(SERVEIS_CANONICS),
                "total_mensual_ponderat_probabilitat_eur": float(expected_values.sum()),
                "total_calendari_mes_probable_eur": float(calendar_values.sum()) if calendar_values.notna().all() else None,
                "estat_calendari_modal": "definit" if calendar_values.notna().all() else "alguna_modalitat_no_definida",
            })
        monthly_totals = pd.DataFrame(totals_rows)
        annual_rows = []
        if not monthly_totals.empty:
            monthly_totals["_any"] = monthly_totals["mes_objectiu"].dt.year
            for (occurrence_model, amount_model, target_year), group in monthly_totals.groupby(
                combo_cols + ["_any"], sort=True
            ):
                group = group.sort_values("mes_objectiu")
                if len(group) != 12 or set(group["mes_objectiu"].dt.month) != set(range(1, 13)):
                    continue
                annual_rows.append({
                    "any_objectiu": int(target_year),
                    "model_ocurrencia": occurrence_model,
                    "model_import": amount_model,
                    "mesos_disponibles": len(group),
                    "total_anual_ponderat_probabilitat_eur": float(group["total_mensual_ponderat_probabilitat_eur"].sum()),
                    "total_anual_calendari_mes_probable_eur": (
                        float(group["total_calendari_mes_probable_eur"].sum(min_count=horitzo_meses))
                        if group["total_calendari_mes_probable_eur"].notna().all() else None
                    ),
                })
            monthly_totals = monthly_totals.drop(columns="_any")
        annual_totals = pd.DataFrame(annual_rows)

    return {
        "data_referencia": reference,
        "ultim_mes_complet": training_end,
        "periode_entrenament": "transicio_i_prioritari" if incloure_transicio else "prioritari_des_de_2023_07",
        "incloure_transicio": incloure_transicio,
        "horitzo_meses": horitzo_meses,
        "models_ocurrencia": pd.DataFrame(occurrence_models),
        "models_import": pd.DataFrame(amount_models),
        "prediccions_mensuals": predictions_df,
        "totals_mensuals_disponibles": monthly_totals,
        "totals_anuals_disponibles": annual_totals,
        "observacions_provisionals_parcials_no_entrenament": recent_observations,
        "observacions_entrenament": training.drop(columns=["_month"], errors="ignore").copy(deep=True),
        "notes_metodologiques": [
            "La probabilitat d'ocurrència, l'import condicional i l'import ponderat per probabilitat són magnituds diferents.",
            "Quan l'import condicional és una mediana, P(ocurrència) × mediana és un estimador ponderat; no és necessàriament l'esperança matemàtica ni la moda monetària.",
            "L'import del calendari modal és l'import condicional només quan l'ocurrència és l'escenari més probable; zero modal no significa absència de dades.",
            "No es prediuen ingressos excepcionals ni s'interpreten com a zero.",
            "No s'implementa backtesting ni selecció definitiva de models en aquesta fase.",
        ],
    }


def seleccionar_prediccions_baseline(historic, origin, horizon):
    """Selecciona les combinacions de referència del motor compartit."""
    predictions = predecir_pagaments(
        historic, data_referencia=origin, horitzo_meses=horizon,
        incloure_transicio=False, finestra_ocurrencia_meses=12,
    )["prediccions_mensuals"]
    if predictions.empty:
        return predictions
    return pd.concat([
        predictions.loc[predictions["servei"].eq(service)
                        & predictions["model_ocurrencia"].eq(occurrence)
                        & predictions["model_import"].eq(amount)]
        for service, (occurrence, amount) in BASELINES_SERVEIS.items()
    ], ignore_index=True)


def agregar_totals_prediccio_per_servei(
    prediccions: pd.DataFrame,
    seleccions_per_servei: dict[str, dict[str, str]],
) -> dict[str, pd.DataFrame]:
    """Agrega una combinació de models que pot variar entre serveis.

    Cada servei ha de seleccionar un model d'ocurrència i un d'import. Els
    totals mensuals només es retornen quan els quatre serveis tenen predicció
    ponderada vàlida; els totals anuals exigeixen els dotze mesos naturals.
    """
    required = {
        "servei", "mes_objectiu", "model_ocurrencia", "model_import",
        "import_ponderat_per_probabilitat_eur", "import_calendari_mes_probable_eur",
    }
    missing = required.difference(prediccions.columns)
    if missing:
        raise ValueError(f"Falten columnes a les prediccions: {sorted(missing)}")
    if not isinstance(seleccions_per_servei, dict) or set(seleccions_per_servei) != set(SERVEIS_CANONICS):
        raise ValueError("Cal seleccionar una parella de models per a cada servei canònic")
    selected_rows = []
    for service in SERVEIS_CANONICS:
        selection = seleccions_per_servei[service]
        if not isinstance(selection, dict) or not {"model_ocurrencia", "model_import"}.issubset(selection):
            raise ValueError(f"Selecció de models invàlida per a {service}")
        rows = prediccions.loc[
            prediccions["servei"].eq(service)
            & prediccions["model_ocurrencia"].eq(selection["model_ocurrencia"])
            & prediccions["model_import"].eq(selection["model_import"])
        ].copy()
        if rows["mes_objectiu"].duplicated().any():
            raise ValueError(f"Hi ha més d'una predicció seleccionada per mes per a {service}")
        selected_rows.append(rows)
    chosen = pd.concat(selected_rows, ignore_index=True) if selected_rows else pd.DataFrame()
    monthly_rows = []
    if not chosen.empty:
        for target, group in chosen.groupby("mes_objectiu", sort=True):
            weighted = pd.to_numeric(group["import_ponderat_per_probabilitat_eur"], errors="coerce")
            if set(group["servei"]) != set(SERVEIS_CANONICS) or len(group) != len(SERVEIS_CANONICS):
                continue
            if weighted.isna().any() or not weighted.map(lambda value: math.isfinite(float(value))).all():
                continue
            modal = pd.to_numeric(group["import_calendari_mes_probable_eur"], errors="coerce")
            monthly_rows.append({
                "mes_objectiu": target,
                "serveis_inclosos": len(SERVEIS_CANONICS),
                "total_mensual_ponderat_probabilitat_eur": float(weighted.sum()),
                "total_calendari_mes_probable_eur": float(modal.sum()) if modal.notna().all() and modal.map(lambda value: math.isfinite(float(value))).all() else None,
                "estat_calendari_modal": "definit" if modal.notna().all() and modal.map(lambda value: math.isfinite(float(value))).all() else "alguna_modalitat_no_definida",
                "models_per_servei": dict(seleccions_per_servei),
            })
    monthly = pd.DataFrame(monthly_rows)
    annual_rows = []
    if not monthly.empty:
        for year, group in monthly.groupby(monthly["mes_objectiu"].map(lambda value: pd.Timestamp(value).year), sort=True):
            group = group.assign(_month=group["mes_objectiu"].map(lambda value: pd.Timestamp(value).month)).sort_values("_month")
            if len(group) != 12 or set(group["_month"]) != set(range(1, 13)):
                continue
            annual_rows.append({
                "any_objectiu": int(year),
                "mesos_disponibles": 12,
                "total_anual_ponderat_probabilitat_eur": float(group["total_mensual_ponderat_probabilitat_eur"].sum()),
                "total_anual_calendari_mes_probable_eur": float(group["total_calendari_mes_probable_eur"].sum()) if group["total_calendari_mes_probable_eur"].notna().all() else None,
                "models_per_servei": dict(seleccions_per_servei),
            })
    return {"totals_mensuals": monthly, "totals_anuals": pd.DataFrame(annual_rows)}
