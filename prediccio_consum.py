"""
prediccio_consum.py
Predicció mensual de consums amb disponibilitat temporal i backtesting.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from normalitzacio import construir_historic_mensual_df

COBERTURA_MINIMA_MODEL = 0.90
MINIM_MESOS_RECENTS = 3
# Tres anys/observacions del mateix mes com a mínim per activar
# una predicció estacional. Amb dues observacions la mediana és massa fràgil.
MINIM_OBSERVACIONS_ESTACIONALS = 3

# Llindars orientatius per interpretar el backtesting.
LLINDARS_MOSTRA_BACKTEST = (
    (10, "exploratoria"),
    (20, "provisional"),
    (30, "raonable"),
    (50, "amplia"),
)


def construir_base_prediccio_consum(
    historic_consum_df, cobertura_minima=COBERTURA_MINIMA_MODEL, *, unitat_gas="kwh",
):
    """Sèrie mensual. Agbar en m3, Endesa en kWh i Naturgy en la unitat sol·licitada."""
    if unitat_gas not in {"kwh", "m3"}:
        raise ValueError("unitat_gas ha de ser kwh o m3")
    if historic_consum_df is None or historic_consum_df.empty:
        return pd.DataFrame()
    mensual = construir_historic_mensual_df(historic_consum_df)
    if mensual.empty:
        return pd.DataFrame()
    registres = []
    for _, f in mensual.iterrows():
        companyia = f["companyia_normalitzada"]
        servei = f["servei"]
        if companyia == "Agbar":
            unitat = "m3"
        elif companyia == "Endesa":
            unitat = "kwh"
        elif companyia == "Naturgy":
            unitat = unitat_gas
        else:
            continue
        consum, dies = f[f"consum_{unitat}_historic_mes"], f[f"dies_coberts_{unitat}"]
        cobertura = f[f"cobertura_{unitat}_pct"] / 100
        dies_solapats = f[f"dies_solapats_{unitat}"]
        dies_descoberts = f[f"dies_descoberts_{unitat}"]
        dies_mes = int(f["dies_mes"])
        consum = pd.to_numeric(consum, errors="coerce")
        dies = float(dies)
        cobertura = float(cobertura)
        dies_solapats = int(dies_solapats)
        dies_descoberts = int(dies_descoberts)
        consum_dia = float(consum) / dies if pd.notna(consum) and dies > 0 else np.nan
        data_disponible = pd.to_datetime(f.get("data_disponible"), errors="coerce")
        valor_sense_dates = f.get("factures_sense_data_emissio", 0)
        sense_dates = int(valor_sense_dates) if pd.notna(valor_sense_dates) else 0
        # Diagnòstic explícit: els motius poden coincidir en un mateix mes.
        motius = []
        if not pd.notna(consum_dia) or dies <= 0:
            motius.append("consum_diari_invalid")
        if cobertura < cobertura_minima:
            motius.append("cobertura_insuficient")
        if dies > dies_mes:
            motius.append("dies_coberts_superiors_al_mes")
        if dies_solapats > 0:
            motius.append("dies_solapats")
        if sense_dates > 0:
            motius.append("factures_sense_data_emissio")
        if pd.isna(data_disponible):
            motius.append("data_disponible_absent")

        registres.append({
            "companyia": companyia, "servei": servei, "unitat": unitat,
            "mes": pd.Timestamp(f["mes"]),
            "dies_mes": dies_mes, "dies_coberts": dies,
            "dies_solapats": dies_solapats,
            "dies_descoberts": dies_descoberts, "cobertura": cobertura,
            "consum_observat": float(consum) if pd.notna(consum) else np.nan,
            "consum_dia": consum_dia,
            "consum_mes_equivalent": consum_dia * dies_mes if pd.notna(consum_dia) else np.nan,
            "factures_contribuents": int(f.get("factures_contribuents", 0) or 0),
            "factures_sense_data_emissio": sense_dates,
            "data_disponible": data_disponible,
            "motius_no_apte": "; ".join(motius),
            "mes_apte": len(motius) == 0,
        })
    return pd.DataFrame(registres).sort_values(
        ["companyia", "servei", "unitat", "mes"]
    ).reset_index(drop=True) if registres else pd.DataFrame()


def _preveure_des_de_historic(historic, mes_objectiu):
    dies_mes = int(mes_objectiu.days_in_month)
    historic = historic.sort_values("mes")
    recents = historic.tail(MINIM_MESOS_RECENTS)
    recent = float(recents["consum_dia"].median()) * dies_mes if len(recents) >= MINIM_MESOS_RECENTS else np.nan
    mateix_mes = historic[historic["mes"].dt.month.eq(mes_objectiu.month)]
    seasonal = float(mateix_mes["consum_dia"].median()) * dies_mes if len(mateix_mes) >= MINIM_OBSERVACIONS_ESTACIONALS else np.nan
    return {
        "prediccio_recent": recent, "prediccio_estacional": seasonal,
        "observacions_entrenament": len(historic),
        "observacions_mateix_mes": len(mateix_mes),
        "ultim_mes_entrenament": historic["mes"].max() if not historic.empty else pd.NaT,
        "ultima_data_disponible": historic["data_disponible"].max() if not historic.empty else pd.NaT,
    }


def preveure_consum_mensual(base_prediccio_df, mes_objectiu, data_origen=None):
    """Només entrena amb mesos anteriors ja disponibles a data_origen."""
    if base_prediccio_df is None or base_prediccio_df.empty:
        return pd.DataFrame()
    target = pd.Timestamp(mes_objectiu).to_period("M").to_timestamp()
    origen = pd.Timestamp(data_origen) if data_origen is not None else target
    df = base_prediccio_df.copy()
    df["mes"] = pd.to_datetime(df["mes"], errors="coerce")
    df["data_disponible"] = pd.to_datetime(df["data_disponible"], errors="coerce")
    resultats = []
    if "servei" not in df.columns:
        df["servei"] = ""
    for (companyia, servei, unitat), grup in df.groupby(
        ["companyia", "servei", "unitat"], dropna=False
    ):
        historic = grup[grup["mes"].lt(target) & grup["mes_apte"].fillna(False) & grup["data_disponible"].le(origen)].copy()
        resultats.append({
            "companyia": companyia, "servei": servei, "unitat": unitat,
            "mes_objectiu": target, "data_origen": origen,
            **_preveure_des_de_historic(historic, target),
        })
    return pd.DataFrame(resultats)


def executar_backtesting_consum(base_prediccio_df, data_inici=None, data_fi=None, cobertura_minima=COBERTURA_MINIMA_MODEL):
    """Backtesting rolling-origin mensual; cada mes s'entrena amb allò conegut al seu inici."""
    if base_prediccio_df is None or base_prediccio_df.empty:
        return pd.DataFrame(), pd.DataFrame()
    df = base_prediccio_df.copy()
    if "servei" not in df.columns:
        df["servei"] = ""
    df["mes"] = pd.to_datetime(df["mes"], errors="coerce")
    objectius = df[df["mes_apte"].fillna(False) & df["cobertura"].ge(cobertura_minima)]["mes"].dropna().drop_duplicates().sort_values()
    if data_inici is not None:
        objectius = objectius[objectius.ge(pd.Timestamp(data_inici).to_period("M").to_timestamp())]
    if data_fi is not None:
        objectius = objectius[objectius.le(pd.Timestamp(data_fi).to_period("M").to_timestamp())]
    registres = []
    for mes in objectius:
        pred = preveure_consum_mensual(df, mes, mes)
        real = df[
            df["mes"].eq(mes)
            & df["mes_apte"].fillna(False)
            & df["cobertura"].ge(cobertura_minima)
        ][[
            "companyia", "servei", "unitat", "consum_mes_equivalent"
        ]].copy()
        real["consum_mes_equivalent"] = pd.to_numeric(
            real["consum_mes_equivalent"], errors="coerce"
        )
        valors_reals = real["consum_mes_equivalent"].astype(float)
        real = real.loc[np.isfinite(valors_reals)].copy()
        if pred.empty or real.empty:
            continue
        comp = pred.merge(
            real,
            on=["companyia", "servei", "unitat"],
            how="inner",
        )
        for _, f in comp.iterrows():
            for model, col in [("nivell_recent", "prediccio_recent"), ("estacional_mateix_mes", "prediccio_estacional")]:
                try:
                    estimat = float(pd.to_numeric(f[col], errors="coerce"))
                except (TypeError, ValueError):
                    estimat = np.nan
                prediccio_disponible = bool(np.isfinite(estimat))
                valor_real = float(f["consum_mes_equivalent"])
                with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                    error_calculat = (
                        float(np.float64(estimat) - np.float64(valor_real))
                        if prediccio_disponible else np.nan
                    )
                error_finit = bool(prediccio_disponible and np.isfinite(error_calculat))
                error = error_calculat if error_finit else np.nan
                if error_finit and valor_real != 0:
                    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                        error_pct_calculat = float(
                            np.float64(error) / np.float64(valor_real) * 100
                        )
                    error_pct = (
                        error_pct_calculat
                        if np.isfinite(error_pct_calculat)
                        else np.nan
                    )
                else:
                    error_pct = np.nan
                registres.append({
                    "companyia": f["companyia"], "servei": f["servei"],
                    "unitat": f["unitat"], "mes": mes, "model": model,
                    "consum_real": valor_real,
                    "consum_predicte": estimat if prediccio_disponible else np.nan,
                    "prediccio_disponible": prediccio_disponible,
                    "mes_aparellat": False,
                    "error": error,
                    "error_absolut": abs(error) if error_finit else np.nan,
                    "error_pct": error_pct,
                    "observacions_entrenament": f["observacions_entrenament"],
                    "ultima_data_disponible": f["ultima_data_disponible"],
                })
    detall = pd.DataFrame(registres)
    if detall.empty:
        return detall, pd.DataFrame()

    def calcular_rmse_estable(errors):
        valors = errors.to_numpy(dtype=float)
        if valors.size == 0:
            return np.nan
        escala = float(np.max(np.abs(valors)))
        if escala == 0:
            return 0.0
        return float(escala * np.sqrt(np.mean(np.square(valors / escala))))

    claus_serie_mes = ["companyia", "servei", "unitat", "mes"]
    models_requerits = {"nivell_recent", "estacional_mateix_mes"}
    for _, grup in detall.groupby(claus_serie_mes, dropna=False, sort=False):
        error_finit = np.isfinite(grup["error"].astype(float))
        avaluables = grup["prediccio_disponible"] & error_finit
        disponibles = grup.loc[avaluables, "model"].value_counts()
        aparellat = all(disponibles.get(model, 0) == 1 for model in models_requerits)
        if aparellat:
            files_aparellables = grup.index[avaluables]
            detall.loc[files_aparellables, "mes_aparellat"] = True

    claus_resum = ["companyia", "servei", "unitat", "model"]
    registres_resum = []
    for clau, grup in detall.groupby(claus_resum, dropna=False, sort=True):
        error_finit = np.isfinite(grup["error"].astype(float))
        error_pct_finit = np.isfinite(grup["error_pct"].astype(float))
        errors = grup.loc[error_finit, "error"].astype(float)
        errors_pct = grup.loc[error_pct_finit, "error_pct"].astype(float)
        errors_aparellats = grup.loc[
            grup["mes_aparellat"] & error_finit, "error"
        ].astype(float)
        errors_pct_aparellats = grup.loc[
            grup["mes_aparellat"] & error_pct_finit, "error_pct"
        ].astype(float)

        n_prediccions = int(len(errors))
        n_mape = int(len(errors_pct))
        n_aparellades = int(len(errors_aparellats))
        n_mape_aparellades = int(len(errors_pct_aparellats))
        registres_resum.append({
            **dict(zip(claus_resum, clau)),
            "prediccions": n_prediccions,
            "error_absolut_mitja": float(errors.abs().mean()) if n_prediccions else np.nan,
            "rmse": calcular_rmse_estable(errors) if n_prediccions else np.nan,
            "biaix": float(errors.mean()) if n_prediccions else np.nan,
            "prediccions_mape": n_mape,
            "error_percentual_absolut_mitja": float(errors_pct.abs().mean()) if n_mape else np.nan,
            "n_paired": n_aparellades,
            "prediccions_aparellades": n_aparellades,
            "error_absolut_mitja_aparellat": (
                float(errors_aparellats.abs().mean()) if n_aparellades else np.nan
            ),
            "rmse_aparellat": (
                calcular_rmse_estable(errors_aparellats)
                if n_aparellades else np.nan
            ),
            "biaix_aparellat": (
                float(errors_aparellats.mean()) if n_aparellades else np.nan
            ),
            "n_paired_mape": n_mape_aparellades,
            "prediccions_mape_aparellades": n_mape_aparellades,
            "error_percentual_absolut_mitja_aparellat": (
                float(errors_pct_aparellats.abs().mean())
                if n_mape_aparellades else np.nan
            ),
        })
    resum = pd.DataFrame(registres_resum)

    def classificar_mostra(n):
        nivell = "insuficient"
        for minim, etiqueta in LLINDARS_MOSTRA_BACKTEST:
            if n >= minim:
                nivell = etiqueta
        return nivell

    resum["qualitat_mostra"] = resum["prediccions"].apply(classificar_mostra)
    resum["interpretacio_mostra"] = resum["qualitat_mostra"].map({
        "insuficient": "Menys de 10 prediccions: no comparar models",
        "exploratoria": "10-19: indicis preliminars",
        "provisional": "20-29: comparació provisional",
        "raonable": "30-49: comparació útil, pendent de validar estabilitat",
        "amplia": "50 o més: mostra més àmplia; comprovar dependència temporal i estabilitat",
    })
    resum = resum.sort_values(
        ["companyia", "servei", "unitat", "error_absolut_mitja"]
    ).reset_index(drop=True)
    return detall, resum
