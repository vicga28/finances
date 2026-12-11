"""Servei de predicció econòmica de Serveis sobre fonts injectades."""

from dataclasses import dataclass
import re

import pandas as pd

from calibratge_operatiu_serveis import MostraT09, incertesa_operativa
from conciliacio_economica import aplicar_correccions_manuals_moviments
from historic_pagaments import DATA_INICI_PRIORITARI, construir_historic_pagaments
from incertesa_predictiva import CAMPS_CAS, CONTEXT, HORITZONS_ACUMULATS
from incertesa_serveis import JOINT, PROTOCOL, context_contractual_serveis
from normalitzacio_moviments import preparar_moviments_economics
from prediccio_pagaments import BASELINES_SERVEIS, seleccionar_prediccions_baseline
from temporalitat_registre import limit_captura, validar_cobertura, validar_dates_captura


@dataclass(frozen=True)
class CompletesaMoviments:
    """Evidència de cobertura de l'històric prioritari fins a un mes inclòs."""

    fins_mes: str
    disponible_des_de: str
    evidencia: str
    mesos_exclosos: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvidenciaCorreccio:
    id_correccio: str
    disponible_des_de: str
    font: str
    justificacio: str


@dataclass(frozen=True)
class PrevisioServeis:
    mensual: pd.DataFrame
    conjunt: pd.DataFrame
    acumulats: pd.DataFrame
    intervals: pd.DataFrame
    cobertura: pd.DataFrame
    fonts: pd.DataFrame
    correccions: pd.DataFrame
    configuracio: dict


CAMPS_MOVIMENTS = {"Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Import"}
CORRECTION_FIELDS = [
    "id_correccio", "estat_consolidat", "estat_operatiu", "servei_original", "servei_corregit",
    "font", "disponible_des_de",
]
SOURCE_FIELDS = [
    "font", "ús", "estat", "criteri_disponibilitat", "disponible_des_de", "darrera_disponibilitat_admesa",
    "darrer_mes_admes", "darrer_registre_admes", "data_captura", "files_disponibilitat_anterior_registre",
]
DETAIL_FIELDS = [
    "mes_objectiu", "model_ocurrencia", "model_import", "estat_model_ocurrencia", "fase_bimestral_inferida",
    "n_observacions_entrenament_ocurrencia", "n_observacions_entrenament_import", "periode_entrenament",
    "finestra_entrenament_ocurrencia_inici", "finestra_entrenament_ocurrencia_fi",
    "finestra_entrenament_import_inici", "finestra_entrenament_import_fi", "estat_suficiencia_import",
]


def _data(value):
    date = pd.Timestamp(value)
    if pd.isna(date) or date.tz is not None:
        raise ValueError("Cal una data local vàlida sense zona horària")
    return date.normalize()


def _mes(value):
    return _data(value).to_period("M").start_time


def _alias(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", value):
        raise ValueError("Cal un identificador de font curt, sense ruta ni dades personals")
    return value


def _servei_correccio(frame, positions):
    if not positions:
        return None
    prepared = preparar_moviments_economics(frame.iloc[positions])
    service = prepared[prepared.attrs["columnes_diagnostiques"]["servei"]].iat[0]
    return service if pd.notna(service) else None


def _correccions(movements, declarations, origin):
    known = {}
    for item in declarations:
        available = _data(item.disponible_des_de)
        if available > origin:
            continue
        if not item.justificacio.strip() or item.id_correccio in known:
            raise ValueError("Cada correcció necessita una única justificació de disponibilitat")
        known[item.id_correccio] = (_alias(item.font), available)
    corrected, audit = aplicar_correccions_manuals_moviments(movements, ids_autoritzats=known.keys())
    if known.keys() - set(audit["id_correccio"]):
        raise ValueError("Hi ha un identificador de correcció desconegut")
    rows = []
    for item in audit.itertuples(index=False):
        evidence = known.get(item.id_correccio)
        if evidence is None and not item.files_coincidents:
            continue
        alias, available = evidence if evidence is not None else (None, pd.NaT)
        rows.append({
            "id_correccio": item.id_correccio,
            "estat_consolidat": "consolidable_dins_tall" if item.consolidable else item.estat_aplicacio,
            "estat_operatiu": item.estat_aplicacio,
            "servei_original": _servei_correccio(movements, item.referencies_fila_execucio),
            "servei_corregit": _servei_correccio(corrected, item.referencies_fila_execucio),
            "font": alias, "disponible_des_de": available,
        })
    return corrected, pd.DataFrame(rows, columns=CORRECTION_FIELDS)


def _agregar(series, expected, reason):
    known = int(series.count())
    total = float(series.sum()) if known else None
    return {
        "prediccio_eur": total if known == expected else None,
        "import_parcial_conegut_eur": total if 0 < known < expected else None,
        "estat": "complet" if known == expected else "parcial" if known else "absent",
        "components_disponibles": known, "components_esperats": expected,
        "motiu_absencia": None if known == expected else reason,
    }


def _peticions(mensual, conjunt, acumulats, origin, delay):
    def cases(frame, kind):
        return frame.rename(columns={"servei": "serie", "horitzo_meses": "horitzo"}).assign(
            origen=origin, retard=delay, tipus_finestra=kind, disponible_des_de=pd.NaT, real_eur=None,
        )

    months = pd.concat([mensual, conjunt], ignore_index=True)
    months = months.assign(inici=months["mes_objectiu"], fi=months["mes_objectiu"])
    return pd.concat([cases(months, "mensual"), cases(acumulats, "acumulada")],
                     ignore_index=True)[CAMPS_CAS]


def predir_serveis(
    moviments: pd.DataFrame, *, origen, horitzo=12, politica="R1", font_moviments="moviments",
    snapshot_disponible_des_de=None, snapshot_data_captura=None, completesa: CompletesaMoviments | None = None,
    correccions: tuple[EvidenciaCorreccio, ...] = (), mostra_t09: MostraT09 | None = None,
    factures: pd.DataFrame | None = None, font_factures="factures", mesos_exclosos=(),
) -> PrevisioServeis:
    """Calcula imports de registre futurs. Les fonts passades són les autoritzades.

    Si els moviments tenen data_disponibilitat, només s'admeten les files amb
    data acreditada a l'origen. Altrament s'usa la completesa mensual com a proxy.
    `mesos_exclosos` permet retirar suport conegut sense acreditar-ne la completesa.
    """
    origin = _data(origen)
    origin_month = _mes(origin)
    if isinstance(horitzo, bool) or not isinstance(horitzo, int) or not 1 <= horitzo <= 12:
        raise ValueError("Cal un horitzó enter d'1 a 12 mesos")
    if politica not in ("R0", "R1"):
        raise ValueError("La política ha de ser R0 o R1")
    if not CAMPS_MOVIMENTS.issubset(moviments) or any(str(col).startswith("_fase24_") for col in moviments):
        raise ValueError("Cal l'esquema estructurat del registre original de moviments")
    movement_alias = _alias(font_moviments)
    delay = int(politica[-1])
    nominal_end = origin_month - pd.DateOffset(months=delay + 1)
    history_end = nominal_end
    snapshot = _data(snapshot_disponible_des_de) if snapshot_disponible_des_de is not None else pd.NaT
    capture = _data(snapshot_data_captura) if snapshot_data_captura is not None else None
    limit = limit_captura(capture, snapshot if pd.notna(snapshot) else None)
    completeness_date = pd.NaT
    gaps = {_mes(month) for month in mesos_exclosos}
    if completesa is not None:
        evidence_date = _data(completesa.disponible_des_de)
        covered = _mes(completesa.fins_mes)
        if not completesa.evidencia.strip() or evidence_date < covered + pd.offsets.MonthBegin():
            raise ValueError("La completesa d'un mes exigeix evidència posterior al seu tancament")
        validar_cobertura(covered.to_period("M"), limit)
        if evidence_date <= origin:
            completeness_date = evidence_date
            history_end = min(history_end, covered)
            gaps.update(_mes(month) for month in completesa.mesos_exclosos)
    if limit is not None and limit <= origin:
        history_end = min(history_end, _mes(limit) - pd.offsets.MonthBegin())
    gaps = {month for month in gaps if DATA_INICI_PRIORITARI <= month <= nominal_end}
    while history_end in gaps:
        history_end -= pd.offsets.MonthBegin()
    excluded = gaps | set(pd.date_range(history_end + pd.offsets.MonthBegin(), nominal_end, freq="MS"))

    block = None
    if pd.notna(snapshot) and snapshot > origin:
        block = "snapshot_no_disponible_a_origen"
    elif politica == "R0" and (pd.isna(completeness_date) or history_end < nominal_end or nominal_end in gaps):
        block = "completesa_r0_no_acreditada"
    row_availability = "data_disponibilitat" in moviments
    visible = moviments.iloc[:0]
    latest_availability = latest_register = pd.NaT
    availability_before_register = 0
    if block is None:
        dates = preparar_moviments_economics(moviments[["Any", "Mes", "Dia"]])["data_registre_economic"]
        allowed = dates.le(history_end + pd.offsets.MonthEnd(0)) & ~dates.dt.to_period("M").dt.start_time.isin(gaps)
        available = pd.Series(pd.NaT, index=moviments.index)
        if row_availability:
            available = pd.to_datetime(moviments["data_disponibilitat"], errors="coerce", format="mixed")
            availability_before_register = int(available.lt(dates).sum())
            allowed &= available.le(origin) & available.ge(dates)
            latest_availability = available.loc[allowed].max()
        if limit is not None:
            validar_dates_captura(
                limit, registre_posterior=dates.gt(limit).any(), disponibilitat_posterior=available.gt(limit).any(),
            )
        latest_register = dates.loc[allowed].max()
        if not row_availability and pd.notna(latest_register):
            latest_availability = _mes(latest_register) + pd.offsets.MonthBegin(delay + 1)
        visible = moviments.loc[allowed]

    corrected, corrections = _correccions(visible, correccions, origin)
    uses_corrections = corrections["estat_operatiu"].eq("aplicada").any()
    correction_ids = {
        service: "|".join(corrections.loc[corrections["servei_original"].eq(service)
                                         | corrections["servei_corregit"].eq(service), "id_correccio"])
        for service in BASELINES_SERVEIS
    }
    route = "correccions_conegudes_a_origen" if uses_corrections else "registre_original"
    incompatibility = block
    if incompatibility is None and uses_corrections:
        incompatibility = "via_amb_correccions_incompatible_t09"
    if incompatibility is None and (excluded or row_availability):
        incompatibility = "suport_temporal_diferent_t09"

    selected = {}
    if block is None and history_end >= DATA_INICI_PRIORITARI:
        historic = construir_historic_pagaments(
            corrected, data_referencia=origin, retard_mesos_complets=delay,
            mesos_exclosos=excluded, aplicar_correccions=False,
        )
        baseline = seleccionar_prediccions_baseline(historic, origin, horitzo)
        selected = baseline.set_index(["servei", "mes_objectiu"], drop=False).to_dict("index")
    context, latest_invoice = context_contractual_serveis(factures, origin)
    fields = {"data_origen": origin, "politica_completesa": politica, "via_predictor": route}
    targets = pd.date_range(origin_month + pd.offsets.MonthBegin(), periods=horitzo, freq="MS")
    rows, joint = [], []
    for lead, target in enumerate(targets, 1):
        prediction_rows = []
        for service, (occurrence, amount) in BASELINES_SERVEIS.items():
            point = selected.get((service, target), {})
            value = point.get("import_calendari_mes_probable_eur")
            reason = None
            if pd.isna(value):
                reason = block or (
                    "observacions_historiques_insuficients" if not point else
                    point["estat_model_ocurrencia"] if pd.isna(point["probabilitat_ocurrencia_sortida"])
                    else point["estat_suficiencia_import"]
                )
            latest = max((point[key] for key in ("finestra_entrenament_ocurrencia_fi",
                          "finestra_entrenament_import_fi") if key in point and pd.notna(point[key])), default=pd.NaT)
            prediction_rows.append({
                **fields, **{key: point.get(key) for key in DETAIL_FIELDS}, "servei": service,
                "model_ocurrencia": occurrence, "model_import": amount, "mes_objectiu": target,
                "horitzo_meses": lead, "prediccio_eur": value, "disponible": reason is None,
                "tipus_prediccio": "absent" if reason else "zero_estructural" if value == 0 else "import_positiu",
                "motiu_absencia": reason, "darrera_observacio_admissible": latest,
                "darrer_mes_admes_politica": history_end if block is None else pd.NaT,
                "font_moviments": movement_alias, "correccions_aplicades": correction_ids[service],
                **dict(zip(CONTEXT, context(service, target))),
            })
        rows.extend(prediction_rows)
        joint.append({
            **fields, "servei": JOINT, "mes_objectiu": target, "horitzo_meses": lead,
            **_agregar(pd.Series([row["prediccio_eur"] for row in prediction_rows]), len(BASELINES_SERVEIS),
                       block or "serveis_amb_prediccio_absent"),
            **dict.fromkeys(CONTEXT, "no_aplica"),
        })
    monthly, ensemble = pd.DataFrame(rows), pd.DataFrame(joint)

    windows = []
    for service, group in pd.concat([monthly, ensemble]).groupby("servei", sort=False):
        for length in HORITZONS_ACUMULATS:
            work = group.loc[group["horitzo_meses"].le(length)]
            is_joint = service == JOINT
            def window_context(field):
                if is_joint:
                    return "no_aplica"
                return (work[field].iat[0] if len(work) == length and work[field].nunique() == 1
                        else "mixt_o_no_acreditat")

            expected = length * len(BASELINES_SERVEIS) if is_joint else length
            if is_joint:
                # Inclou els serveis coneguts dels mesos amb total conjunt parcial.
                component_values = monthly.loc[monthly["horitzo_meses"].le(length), "prediccio_eur"]
            else:
                component_values = work["prediccio_eur"]
            reason = block or ("horitzo_solicitat_inferior" if length > horitzo else
                               "algun_mes_o_servei_amb_prediccio_absent")
            windows.append({
                **fields, "servei": service, "horitzo_meses": length, "inici": targets[0],
                "fi": origin_month + pd.DateOffset(months=length),
                **_agregar(component_values, expected, reason),
                **{field: window_context(field) for field in CONTEXT},
            })
    accumulated = pd.DataFrame(windows)
    intervals, coverage = incertesa_operativa(
        _peticions(monthly, ensemble, accumulated, origin, delay), mostra=mostra_t09, origen=origin,
        retard=delay, motiu_incompatibilitat=incompatibility,
    )
    sources = [{
        "font": movement_alias, "ús": "prediccio_puntual", "estat": block or "autoritzada",
        "criteri_disponibilitat": "data_per_fila" if row_availability else f"mesos_complets_{politica}",
        "disponible_des_de": snapshot if pd.notna(snapshot) and snapshot <= origin else pd.NaT,
        "darrera_disponibilitat_admesa": latest_availability, "darrer_registre_admes": latest_register,
        "darrer_mes_admes": history_end if block is None else pd.NaT,
        "data_captura": capture, "files_disponibilitat_anterior_registre": availability_before_register,
    }]
    if completesa is not None:
        sources.append({"font": movement_alias, "ús": "completesa", "disponible_des_de": completeness_date,
                        "estat": "acreditada" if pd.notna(completeness_date) else "no_acreditada_a_origen"})
    if factures is not None:
        sources.append({"font": _alias(font_factures), "ús": "context_calibratge",
                        "criteri_disponibilitat": "emissio_i_disponibilitat_acreditada",
                        "estat": "evidencia_admesa" if pd.notna(latest_invoice) else "sense_evidencia_a_origen",
                        "darrera_disponibilitat_admesa": latest_invoice})
    sources.append({
        "font": "exp36_t09", "ús": "incertesa_i_cobertura",
        "estat": incompatibility or ("autoritzada" if mostra_t09 is not None else "sense_mostra_t09"),
        "criteri_disponibilitat": PROTOCOL["disponibilitat_real"],
        "darrera_disponibilitat_admesa": intervals["ultim_real_disponible_des_de"].max(),
    })
    configuration = {
        "versio_contracte": 1, "data_origen": origin.date().isoformat(), "horitzo_meses": horitzo,
        "politica_completesa": politica, "via_predictor": route, "protocol_t09": PROTOCOL,
        "models": BASELINES_SERVEIS, "t09_utilitzable": mostra_t09 is not None and incompatibility is None,
        "experiment_t09": mostra_t09.experiment_id if mostra_t09 is not None and incompatibility is None else None,
        "mesos_exclosos": sorted(month.strftime("%Y-%m") for month in excluded),
    }
    return PrevisioServeis(monthly, ensemble, accumulated, intervals, coverage,
                           pd.DataFrame(sources, columns=SOURCE_FIELDS), corrections, configuration)
