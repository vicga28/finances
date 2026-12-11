"""Comparació temporal dels candidats de Lloguer amb registre original i R1."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from itertools import combinations
from math import sqrt

import pandas as pd

from temporalitat_registre import limit_captura, validar_cobertura

from conciliacio_lloguer import normalitzar_lloguer
from configuracio_obligacions import clau_etiqueta, data_iso
from historic_lloguer import CONCEPTES, INTERVALS, MODELS, ZERO, HistoricLloguer, finestra_cobertura
from previsio_lloguer import HORITZONS_ACUMULATS, predir_lloguer


ESCENARIS = ("configuracio_asof", "periodicitat_actual_retrospectiva")
CLAU = ("escenari", "concepte", "origen", "horitzo", "mes_objectiu")
CAMPS_DETALL = (
    *CLAU, "darrer_mes_entrenament_R1", "darrer_mes_real_R1", "model",
    "regim_real_observat", "interval_configurat", "fase_mes", "origen_calendari",
    "prediccio_eur", "real_eur", "error_eur", "residual_eur", "motiu_prediccio", "motiu_real",
    "ocurrencia_predita", "ocurrencia_real", "error_ocurrencia", "motiu_ocurrencia_real",
    "import_ordinari_predit_eur", "import_ordinari_real_eur", "error_import_condicional_eur",
    "mes_cobrament_aparellat", "desplacament_mesos",
)
CAMPS_ACUMULATS = (
    *CLAU, "model", "regim_real_observat", "mes_inici", "n_mesos_predits", "n_mesos_reals",
    "prediccio_eur", "real_eur", "error_eur", "residual_eur",
)
GRUPS = ("escenari", "concepte", "horitzo", "regim_real_observat")
CAMPS_METRIQUES = (
    "n_potencial", "n_prediccio", "n_real", "n_aparellat", "MAE_eur", "RMSE_eur", "biaix_eur",
    "n_prediccio_ocurrencia", "n_real_ocurrencia", "n_aparellat_ocurrencia",
    "n_errors_ocurrencia", "n_falsos_positius", "n_falsos_negatius",
    "n_desplacaments_aparellats", "MAE_desplacament_mesos", "desplacament_mitja_mesos",
    "n_import_condicional", "MAE_import_condicional_eur", "RMSE_import_condicional_eur",
    "biaix_import_condicional_eur",
)


def _configuracio_retrospectiva(config, referencia, primera_data):
    mes_actual = pd.Period(referencia, freq="M")
    quotes = {}
    for fila in config.visibles(referencia):
        concepte = CONCEPTES.get(clau_etiqueta(fila.concepte))
        if (fila.accio == "quota" and concepte and clau_etiqueta(fila.tipus) == "fixe"
                and clau_etiqueta(fila.categoria) == "lloguer" and fila.vigent_des_de <= mes_actual
                and (fila.ultim_mes is None or fila.ultim_mes >= mes_actual)):
            anterior = quotes.get(fila.id_obligacio)
            if anterior is None or fila.vigent_des_de > anterior.vigent_des_de:
                quotes[fila.id_obligacio] = fila
    files = [
        replace(
            fila, disponible_des_de=primera_data, vigent_des_de=pd.Period(primera_data, freq="M"),
            mes_ancora=None, primer_mes=None, ultim_mes=None, import_eur=None,
            estat_venciment="desconegut", revisa="",
        )
        for fila in quotes.values()
    ]
    return replace(config, files=tuple(files))


def _suma_completa(valors):
    return sum(valors, ZERO) if valors and all(valor is not None for valor in valors) else None


def _prediccio_mensual(resultat, models):
    """Reutilitza els càrrecs emesos i permuta exclusivament els imports candidats."""
    candidats = {} if resultat.candidats is None else {
        (fila.id_carrec, fila.model): (fila.import_estimat_eur, fila.motiu)
        for fila in resultat.candidats.itertuples(index=False) if fila.aplicable
    }
    per_mes, pendents = defaultdict(list), defaultdict(list)
    for carrec in resultat.carrecs.itertuples(index=False):
        if pd.isna(carrec.mes_objectiu):
            pendents[carrec.concepte].append(carrec)
        else:
            per_mes[carrec.concepte, carrec.mes_objectiu].append(carrec)
    per_versio = {} if resultat.fases is None else {
        fila.id_versio: fila for fila in resultat.fases.itertuples(index=False)
    }
    for mensual in resultat.mensual.itertuples(index=False):
        concepte, mes = mensual.concepte, mensual.mes_objectiu
        if concepte not in INTERVALS:
            continue
        grup = per_mes[concepte, mes] + pendents[concepte]
        ordinaris = [carrec for carrec in grup if carrec.naturalesa == "ordinari"]
        ocurrencies = [
            False if carrec.estat == "zero_estructural" or
            (carrec.import_eur is not None and carrec.import_eur <= 0) else
            True if carrec.origen_calendari != "absent" else None
            for carrec in ordinaris
        ]
        ocurrencia = True if True in ocurrencies else False if ocurrencies and None not in ocurrencies else None
        versio = per_versio.get(ordinaris[0].id_versio) if len(ordinaris) == 1 else None
        for model in models[concepte]:
            imports, imports_ordinaris, motius = [], [], set()
            for carrec in grup:
                valor, motiu = candidats.get((carrec.id_carrec, model), (carrec.import_eur, carrec.motiu))
                imports.append(valor)
                if carrec.naturalesa == "ordinari":
                    imports_ordinaris.append(valor)
                if valor is None and motiu:
                    motius.add(motiu)
            total = _suma_completa(imports) if ordinaris else None
            if not ordinaris:
                motius.add("sense_quota_configurada")
            yield mes, mensual.horitzo, concepte, model, {
                "prediccio_eur": total, "motiu_prediccio": "|".join(sorted(motius)),
                "ocurrencia_predita": ocurrencia, "import_ordinari_predit_eur": _suma_completa(imports_ordinaris),
                "origen_calendari": "|".join(mensual.origens_calendari),
                "interval_configurat": versio.interval_configurat if versio else None,
                "fase_mes": versio.fase_mes if versio else None,
            }


def _real(historic, concepte, mes, font_visible):
    fila = historic.mesos.get((concepte, mes))
    cicle = historic.cicle_mes(concepte, mes)
    sortida = {
        "real_eur": None, "ocurrencia_real": None, "import_ordinari_real_eur": None,
        "regim_real_observat": cicle.regim if cicle else "indeterminat",
    }
    if mes > historic.tall:
        return {**sortida, "motiu_real": "fora_del_tall_R1_real", "motiu_ocurrencia_real": "fora_del_tall_R1_real"}
    if not font_visible:
        motiu = "snapshot_no_disponible_a_avaluacio"
        return {**sortida, "motiu_real": motiu, "motiu_ocurrencia_real": motiu}
    if fila is None:
        return {**sortida, "motiu_real": "fora_de_cobertura", "motiu_ocurrencia_real": "fora_de_cobertura"}
    motiu = "" if fila.sortida_neta is not None else fila.estat_cobertura
    sortida.update(real_eur=fila.sortida_neta, motiu_real=motiu, motiu_ocurrencia_real=motiu)
    if fila.sortida_neta is not None:
        aptitud = historic.aptitud(concepte, fila)
        if aptitud in {"ordinari_inferit", "ordinari_declarat"}:
            sortida.update(ocurrencia_real=True, import_ordinari_real_eur=fila.candidat)
        elif aptitud in {"sense_moviment", "extraordinari", "ajust_o_devolucio"}:
            sortida.update(ocurrencia_real=False)
        else:
            sortida.update(motiu_ocurrencia_real=aptitud)
    return sortida


def _diferencia(prediccio, real):
    return prediccio - real if prediccio is not None and real is not None else None


def _desplacaments(files):
    """Aparella els errors d'ocurrència veïns dins una emissió, si són unívocs."""
    anticipats, falten = {}, {}
    for fila in files:
        previst, real = fila["ocurrencia_predita"], fila["ocurrencia_real"]
        if previst is True and real is False:
            anticipats[fila["mes_objectiu"]] = fila
        elif previst is False and real is True:
            falten[fila["mes_objectiu"]] = fila
        elif previst is True and real is True:
            fila.update(mes_cobrament_aparellat=fila["mes_objectiu"], desplacament_mesos=0)
    for mes, fila in anticipats.items():
        veines = [objectiu for objectiu in (mes - 1, mes + 1) if objectiu in falten]
        if len(veines) == 1:
            real = veines[0]
            if sum(objectiu in anticipats for objectiu in (real - 1, real + 1)) == 1:
                fila.update(mes_cobrament_aparellat=real, desplacament_mesos=real.ordinal - mes.ordinal)


def _acumular(files):
    for h in HORITZONS_ACUMULATS:
        if len(files) < h:
            break
        finestra = files[:h]
        prediccions = [fila["prediccio_eur"] for fila in finestra]
        reals = [fila["real_eur"] for fila in finestra]
        prediccio, real = _suma_completa(prediccions), _suma_completa(reals)
        darrer = finestra[-1]
        regims = {fila["regim_real_observat"] for fila in finestra}
        yield {
            **{camp: darrer[camp] for camp in (*CLAU, "model")}, "mes_inici": finestra[0]["mes_objectiu"],
            "regim_real_observat": next(iter(regims)) if len(regims) == 1 else "mixt",
            "n_mesos_predits": sum(valor is not None for valor in prediccions),
            "n_mesos_reals": sum(valor is not None for valor in reals),
            "prediccio_eur": prediccio, "real_eur": real,
            "error_eur": _diferencia(prediccio, real), "residual_eur": _diferencia(real, prediccio),
        }


def _errors(valors):
    n = len(valors)
    if not n:
        return None, None, None
    valors = [float(valor) for valor in valors]
    return sum(map(abs, valors)) / n, sqrt(sum(valor ** 2 for valor in valors) / n), sum(valors) / n


def _presents(files, camp):
    return [fila[camp] for fila in files if fila.get(camp) is not None]


def _metriques(files):
    errors = _presents(files, "error_eur")
    mae, rmse, biaix = _errors(errors)
    errors_occ = _presents(files, "error_ocurrencia")
    desplacaments = _presents(files, "desplacament_mesos")
    mae_mes, _, mitja_mes = _errors(desplacaments)
    cond = _presents(files, "error_import_condicional_eur")
    mae_cond, rmse_cond, biaix_cond = _errors(cond)
    return dict(zip(CAMPS_METRIQUES, (
        len(files), len(_presents(files, "prediccio_eur")), len(_presents(files, "real_eur")),
        len(errors), mae, rmse, biaix,
        len(_presents(files, "ocurrencia_predita")), len(_presents(files, "ocurrencia_real")),
        len(errors_occ), sum(error != 0 for error in errors_occ),
        errors_occ.count(1), errors_occ.count(-1), len(desplacaments), mae_mes, mitja_mes,
        len(cond), mae_cond, rmse_cond, biaix_cond,
    )))


def _metriques_models(mensuals, acumulats):
    individuals, parelles = [], []
    camps_error = {
        "import_eur": "error_eur", "ocurrencia": "error_ocurrencia",
        "import_condicional_eur": "error_import_condicional_eur",
    }
    for gra, files in (("mensual", mensuals), ("acumulat", acumulats)):
        per_grup = defaultdict(lambda: defaultdict(dict))
        for fila in files:
            clau = tuple(fila[camp] for camp in CLAU)
            grup = tuple(fila[camp] for camp in GRUPS)
            for estrat in dict.fromkeys((grup, (*grup[:-1], "tots"))):
                per_grup[estrat][fila["model"]][clau] = fila
        for estrat, models in sorted(per_grup.items()):
            grup = dict(gra=gra, **dict(zip(GRUPS, estrat)))
            for model, prediccions in models.items():
                individuals.append({**grup, "model": model, **_metriques(list(prediccions.values()))})
            for model_a, model_b in combinations(sorted(models), 2):
                a, b = models[model_a], models[model_b]
                claus = sorted(a.keys() & b.keys())
                for mesura, camp in camps_error.items():
                    if gra == "acumulat" and camp != "error_eur":
                        continue
                    pares = [(a[k][camp], b[k][camp]) for k in claus
                             if a[k][camp] is not None and b[k][camp] is not None]
                    mae_a, rmse_a, biaix_a = _errors([x for x, _ in pares])
                    mae_b, rmse_b, biaix_b = _errors([y for _, y in pares])
                    parelles.append({
                        **grup, "mesura": mesura, "model_a": model_a, "model_b": model_b,
                        "n_potencial": len(claus), "n_aparellat": len(pares),
                        "MAE_a": mae_a, "MAE_b": mae_b, "RMSE_a": rmse_a, "RMSE_b": rmse_b,
                        "biaix_a": biaix_a, "biaix_b": biaix_b,
                    })
    return individuals, parelles


CAMPS_PARELLES = (
    "gra", *GRUPS, "mesura", "model_a", "model_b", "n_potencial", "n_aparellat",
    "MAE_a", "MAE_b", "RMSE_a", "RMSE_b", "biaix_a", "biaix_b",
)
ESQUEMES_AVALUACIO = {
    "LL-12_avaluacio_mensual": CAMPS_DETALL,
    "LL-13_metriques_models": ("gra", *GRUPS, "model", *CAMPS_METRIQUES),
    "LL-14_comparacions_aparellades": CAMPS_PARELLES,
    "LL-15_acumulats_avaluacio": CAMPS_ACUMULATS,
}


def avaluar_lloguer(
    moviments, configuracio, *, origens, data_avaluacio, cobertura_des_de=None, cobertura_fins=None,
    horitzo=12, escenari="configuracio_asof", referencia_periodicitat=None,
    snapshot_moviments_disponible_des_de=None, snapshot_moviments_data_captura=None,
    mesos_moviments_exclosos=(), signe_sortida=1,
):
    """Emet mes a mes i avalua només contra mesos del real acreditats al tall R1."""
    dates = sorted({data for data in map(data_iso, origens) if data is not None})
    data_avaluacio = data_iso(data_avaluacio)
    referencia = data_iso(referencia_periodicitat)
    if not dates or data_avaluacio is None or dates[-1] > data_avaluacio or escenari not in ESCENARIS:
        raise ValueError("calen orígens vàlids, una data d'avaluació i un escenari admès")
    if escenari == ESCENARIS[1]:
        if referencia is None or referencia > data_avaluacio:
            raise ValueError("cal una data de referència de la periodicitat no posterior a l'avaluació")
        configuracio = _configuracio_retrospectiva(configuracio, referencia, dates[0])
    cobertura = finestra_cobertura(cobertura_des_de, cobertura_fins)
    captura = data_iso(snapshot_moviments_data_captura)
    snapshot = data_iso(snapshot_moviments_disponible_des_de)
    validar_cobertura(cobertura[1], limit_captura(captura, snapshot))
    font_visible = snapshot is None or snapshot <= data_avaluacio
    mesos_moviments_exclosos = tuple(mesos_moviments_exclosos)
    tall = pd.Period(data_avaluacio, freq="M") - 2
    registres = normalitzar_lloguer(
        moviments, data_avaluacio, tall, snapshot_moviments_disponible_des_de, mesos_moviments_exclosos, signe_sortida,
        captura_snapshot=captura, auditar_tardans=True,
    )
    if not font_visible:
        cobertura = (None, None)
    historic = HistoricLloguer(registres, tall, mesos_moviments_exclosos, signe_sortida, cobertura)
    reals = {}
    detall, acumulats = [], []
    for origen in dates:
        grups = defaultdict(list)
        for estimar in (False, True):
            resultat = predir_lloguer(
                moviments, configuracio, origen=origen, horitzo=horitzo, estimar=estimar,
                snapshot_moviments_disponible_des_de=snapshot_moviments_disponible_des_de,
                snapshot_moviments_data_captura=captura,
                mesos_moviments_exclosos=mesos_moviments_exclosos, signe_sortida=signe_sortida,
            )
            models = MODELS if estimar else {concepte: ("sense_estimacions",) for concepte in INTERVALS}
            for mes, h, concepte, model, prediccio in _prediccio_mensual(resultat, models):
                if (concepte, mes) not in reals:
                    reals[concepte, mes] = _real(historic, concepte, mes, font_visible)
                real = reals[concepte, mes]
                prev_occ, real_occ = prediccio["ocurrencia_predita"], real["ocurrencia_real"]
                import_prev, import_real = prediccio["prediccio_eur"], real["real_eur"]
                grups[concepte, model].append({
                    "escenari": escenari, "concepte": concepte, "origen": origen,
                    "horitzo": h, "mes_objectiu": mes, "model": model,
                    "darrer_mes_entrenament_R1": resultat.configuracio["darrer_mes_admes"],
                    "darrer_mes_real_R1": tall, **prediccio, **real,
                    "error_eur": _diferencia(import_prev, import_real), "residual_eur": _diferencia(import_real, import_prev),
                    "error_ocurrencia": _diferencia(prev_occ, real_occ),
                    "error_import_condicional_eur": _diferencia(
                        prediccio["import_ordinari_predit_eur"], real["import_ordinari_real_eur"],
                    ) if prev_occ is True and real_occ is True else None,
                })
        for files in grups.values():
            _desplacaments(files)
            detall.extend(files)
            acumulats.extend(_acumular(files))
    metriques, parelles = _metriques_models(detall, acumulats)
    return {
        nom: pd.DataFrame(files, columns=camps)
        for (nom, camps), files in zip(ESQUEMES_AVALUACIO.items(), (detall, metriques, parelles, acumulats))
    }
