"""Emissió i avaluació R1 d'Income amb un CSV local de DATA."""

import argparse
from collections import defaultdict
import csv
from decimal import localcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from tempfile import NamedTemporaryFile

import pandas as pd

from configuracio_obligacions import data_iso, mes_iso
from diagnostic_descriptiu import proporcio
from diagnostic_fixe import _alias
from diagnostic_oci import _errors
from diagnostic_previsio_fixe import _llegir_moviments
from exportacio_diagnostics import comprovar_destinacio_zip, escriure_zip
from historic_lloguer import finestra_cobertura
from previsio_ingressos import (
    BASE, FINESTRES, HIBRID, MODELS, NOMINA, SELECCIO_INICIAL, SELECCIO_OPERATIVA, TOTAL, ZERO_RESIDUAL,
    _etiqueta, _fonts_positives, _resum_real, _sumar, agrupar_ingressos, calcular_origen,
    comprovar_origen, emetre, llegir_canvis, preparar_font_ingressos,
)
from temporalitat_registre import validar_cobertura


ROOT = Path(__file__).resolve().parent
FI_DESENVOLUPAMENT = pd.Period("2026-02", freq="M")
INICI_VALIDACIO = pd.Period("2026-05", freq="M")
FI_VALIDACIO = pd.Period("2026-10", freq="M")
TAULA_METRIQUES = "INC-P01_avaluacio_temporal"
TAULA_MENSUAL = "INC-P02_emissio_mensual"
TAULA_ACUMULATS = "INC-P03_emissio_acumulada"
TAULA_APTITUD = "INC-P04_cobertura_i_aptitud"
CAMPS_METRIQUES = (
    "finestra", "fase", "gra", "id_categoria", "categoria", "inici_regim_salarial", "horitzo", "model",
    "n_casos", "n_prediccions", "n_reals", "n_abast_comparable", "n_avaluats", "cobertura_prediccio",
    "cobertura_real", "cobertura_puntuacio_sobre_reals", "mae_eur", "rmse_eur", "biaix_eur",
    "model_referencia", "n_aparellats", "mae_aparellat_eur", "rmse_aparellat_eur", "biaix_aparellat_eur",
    "mae_referencia_eur", "rmse_referencia_eur", "biaix_referencia_eur", "delta_mae_eur",
    "suport_recurrencia_origen", "n_aparellats_amb_estacional_provisional", "delta_biaix_eur",
)


def _fase(mes):
    if mes <= FI_DESENVOLUPAMENT:
        return "desenvolupament"
    if INICI_VALIDACIO <= mes <= FI_VALIDACIO:
        return "validacio_temporal_inspeccionada"
    return None


def _metriques(casos, empremta):
    files = []
    for (finestra, fase, gra, cat, regim, h, model, referencia, suport), mostres in casos.items():
        prediccions = sum(punt is not None for punt, _, _, _, _ in mostres)
        reals = sum(real is not None for _, real, _, _, _ in mostres)
        avaluats = [(punt - real, None if base is None else base - real, provisional)
                    for punt, real, base, comparable, provisional in mostres
                    if comparable and punt is not None and real is not None]
        aparellats = [(error, base, provisional) for error, base, provisional in avaluats if base is not None]
        mae, rmse, biaix = _errors([error for error, _, _ in avaluats])
        mae_a, rmse_a, biaix_a = _errors([error for error, _, _ in aparellats])
        mae_b, rmse_b, biaix_b = _errors([base for _, base, _ in aparellats])
        files.append((
            finestra, fase, gra, _alias(empremta, cat) if gra == "categoria" else TOTAL,
            _etiqueta(cat) if gra == "categoria" else "Income",
            regim, h, model, len(mostres), prediccions, reals, sum(m[3] for m in mostres), len(avaluats),
            proporcio(prediccions, len(mostres)), proporcio(reals, len(mostres)), proporcio(len(avaluats), reals),
            mae, rmse, biaix, referencia, len(aparellats), mae_a, rmse_a, biaix_a, mae_b, rmse_b, biaix_b,
            mae_a - mae_b if aparellats else None,
            suport, sum(provisional for _, _, provisional in aparellats),
            biaix_a - biaix_b if aparellats else None,
        ))
    return pd.DataFrame(files, columns=CAMPS_METRIQUES)


def _reals_mes(grups, categories, mes, cobert, referencia):
    observades = {cat for cat, serie in grups.items() if serie.get(mes) or serie.get(None)}
    reals = {}
    for cat in sorted(categories | observades):
        serie = grups.get(cat, {})
        reals[cat] = _resum_real(serie.get(mes, ()), cobert, bool(serie.get(None)), referencia)
    return reals, observades


def _font_comparable(perfil, files, real):
    if real is None or perfil.font is None:
        return False
    totals = _fonts_positives(files)
    explicites = {fila.font for fila in files if fila.explicita and fila.font in totals}
    return perfil.font in totals and (
        not explicites or max(explicites, key=lambda font: (totals[font], font)) == perfil.font)


def _suport_recurrencia(perfil):
    return "amb_recurrencia_inferida" if perfil.recurrents else "sense_recurrencia_inferida"


def _recollir_casos(casos, context, grups_reals, referencia, real_cobert, detall_operatiu=None):
    categories = context.categories.keys()
    per_serie = defaultdict(dict)
    periode = pd.Period(context.origen, freq="M")
    regim = context.perfil.inici
    for h, mes in enumerate(context.detall_nomina, 1):
        fase = _fase(mes)
        if fase is None:
            continue
        reals, observades = _reals_mes(grups_reals, categories, mes, real_cobert(mes), referencia)
        real_nomina = reals[NOMINA]
        comparable = _font_comparable(context.perfil, grups_reals.get(NOMINA, {}).get(mes, ()), real_nomina)
        conjunt = {}
        for cat, real in reals.items():
            residual = cat != NOMINA
            candidats = context.punts.get(cat, {}).get(mes, {})
            abast = bool(cat) and (residual or comparable)
            for model in (BASE, ZERO_RESIDUAL) if residual else MODELS:
                clau = "categoria", cat, None if residual else regim, model
                per_serie[clau][h] = candidats.get(model), real, candidats.get(BASE), abast
            conjunt[cat] = candidats
        total = _sumar(reals.values()) if "" not in reals else None
        abast = "" not in reals and observades <= categories and comparable
        residuals = [conjunt[cat].get(ZERO_RESIDUAL) for cat in categories if cat != NOMINA]
        base = _sumar([conjunt[NOMINA].get(BASE), *residuals])
        for model in MODELS:
            punt = _sumar([conjunt[NOMINA].get(model), *residuals])
            per_serie["conjunt", TOTAL, regim, model][h] = punt, total, base, abast
            if detall_operatiu is not None and model == SELECCIO_OPERATIVA:
                detall_operatiu.append((context.origen, mes, punt, total, abast))

    if casos is None:
        return

    suport = _suport_recurrencia(context.perfil)
    for (gra, cat, regim, model), mesos in per_serie.items():
        hibrid = model == HIBRID
        referencies = (BASE, SELECCIO_INICIAL) if hibrid else (BASE,)
        cohorts = ("tots", suport) if hibrid else ("tots",)
        for referencia in referencies:
            mostres = {}
            for h, (punt, real, base, abast) in mesos.items():
                if referencia == SELECCIO_INICIAL:
                    base = per_serie[gra, cat, regim, referencia][h][0]
                provisional = hibrid and periode + h in context.mesos_amb_estacional_provisional
                mostres[h] = punt, real, base, abast, provisional
                for cohort in cohorts:
                    casos["mensual", _fase(periode + h), gra, cat, regim, h, model, referencia, cohort].append(mostres[h])
            for h in FINESTRES:
                fases = {_fase(periode + pas) for pas in range(1, h + 1)}
                if len(fases) != 1 or None in fases:
                    continue
                finestra = [mostres.get(pas, (None, None, None, False, False)) for pas in range(1, h + 1)]
                punts, reals, bases, abast, provisionals = zip(*finestra)
                acumulat = _sumar(punts), _sumar(reals), _sumar(bases), all(abast), any(provisionals)
                for cohort in cohorts:
                    casos["acumulada", _fase(periode + h), gra, cat, regim, h, model, referencia, cohort].append(acumulat)


def _aptitud(context, empremta, tipus):
    perfil = context.perfil
    files = []
    for cat, aptitud in context.aptitud.items():
        fila = {
            "tipus_origen": tipus, "origen": context.origen, "tall_nominal_r1": context.tall,
            "id_categoria": _alias(empremta, cat), "categoria": _etiqueta(cat), **aptitud,
        }
        if cat == NOMINA:
            fila.update(
                inici_regim_salarial=perfil.inici, inici_darrer_canvi_sostingut=perfil.canvi,
                mesos_ordinaris=len(perfil.ordinaris),
                mesos_amb_exces_candidat=perfil.mesos_amb_exces, mesos_puntuals=perfil.n_puntuals,
                mesos_calendari_amb_paga=sum(c == "paga" for _, c in perfil.recurrents),
                mesos_calendari_amb_complement=sum(c == "complement" for _, c in perfil.recurrents),
                suport_recurrencia_origen=_suport_recurrencia(perfil),
                punts_hibrids_amb_estacional_provisional=len(context.mesos_amb_estacional_provisional),
                font_salarial_declarada=any(
                    fila.valida and fila.explicita and fila.font == perfil.font
                    for grup in context.categories[cat].values() for fila in grup),
            )
        files.append(fila)
    return files


def _avaluar_origens(font, args, canvis, casos, aptitud=None, empremta=None, detall_operatiu=None):
    origen, rang, exclosos = comprovar_origen(
        font, args.origen, args.cobertura_r1_des_de, args.cobertura_r1_fins, args.excloure_mes_r1, args.model_nomina)
    referencia = data_iso(args.referencia)
    if referencia is None:
        raise ValueError("cal la data de referència de puntuació")
    rang_real = finestra_cobertura(args.cobertura_des_de, args.cobertura_fins)
    validar_cobertura(rang_real[1], min(referencia, font.captura))
    exclosos_reals = {mes_iso(mes) for mes in args.excloure_mes}
    if None in exclosos_reals:
        raise ValueError("cal un mes d'exclusió")
    tall_real = min(pd.Period(referencia, freq="M") - 2, pd.Period(font.captura, freq="M") - 1)
    disponible = font.disponible is None or font.disponible <= referencia
    grups_reals = agrupar_ingressos(font, referencia, tall_real, puntuacio=True)

    def real_cobert(mes):
        return (disponible and rang_real[0] is not None and rang_real[0] <= mes <= min(rang_real[1], tall_real)
                and mes not in exclosos_reals)

    final = mes_iso(args.origen_fins)
    if final is None or final >= FI_VALIDACIO:
        raise ValueError("el darrer origen ha de ser anterior al final de la validació")
    primer = min((f.mes for f in font.files if f.mes is not None), default=final - 2)
    inici = mes_iso(args.origen_des_de) or min(primer + 2, final)
    if inici > final:
        raise ValueError("rang d'orígens invàlid")

    with localcontext() as ctx:
        ctx.prec = font.precisio
        for mes in pd.period_range(inici, final, freq="M"):
            context = calcular_origen(font, mes.start_time.date(), rang, exclosos, canvis, args.model_nomina)
            if aptitud is not None:
                aptitud.extend(_aptitud(context, empremta, "avaluacio"))
            _recollir_casos(casos, context, grups_reals, referencia, real_cobert, detall_operatiu)
    return origen, rang, exclosos


def detall_avaluacio_ingressos(font, args, canvis):
    detall = []
    _avaluar_origens(font, args, canvis, None, detall_operatiu=detall)
    return detall


def avaluar_i_emetre(font, args, empremta, canvis=()):
    casos, aptitud = defaultdict(list), []
    origen, rang, exclosos = _avaluar_origens(font, args, canvis, casos, aptitud, empremta)
    with localcontext() as ctx:
        ctx.prec = font.precisio
        context = calcular_origen(font, origen, rang, exclosos, canvis, args.model_nomina)
        aptitud.extend(_aptitud(context, empremta, "emissio"))
        mensual, acumulats = emetre(context, args.model_nomina)
        ids = [_alias(empremta, cat) if gra == "categoria" else TOTAL for gra, cat in zip(mensual.gra, mensual.clau)]
        mensual = mensual.drop(columns="clau").assign(id_categoria=ids)
        return {
            TAULA_METRIQUES: _metriques(casos, empremta), TAULA_MENSUAL: mensual,
            TAULA_ACUMULATS: acumulats, TAULA_APTITUD: pd.DataFrame(aptitud),
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for nom in ("moviments", "sortida"):
        parser.add_argument(f"--{nom}", type=Path, required=True)
    for nom in ("data-captura", "referencia", "origen"):
        parser.add_argument(f"--{nom}", required=True)
    for nom in ("snapshot-disponible-des-de", "cobertura-des-de", "cobertura-fins", "cobertura-r1-des-de",
                "cobertura-r1-fins", "origen-des-de"):
        parser.add_argument(f"--{nom}")
    parser.add_argument("--origen-fins", default="2026-09")
    for nom in ("excloure-mes", "excloure-mes-r1"):
        parser.add_argument(f"--{nom}", action="append", default=[])
    parser.add_argument("--signe-ingres", type=int, choices=(-1, 1), default=1)
    parser.add_argument("--canvis-retributius", type=Path)
    parser.add_argument("--model-nomina", choices=MODELS, default=SELECCIO_OPERATIVA)
    args = parser.parse_args(argv)
    try:
        destinacio = comprovar_destinacio_zip(args.sortida, ROOT)
        if destinacio.exists():
            raise FileExistsError
        contingut = args.moviments.read_bytes()
        empremta = sha256(contingut)
        fonts = {"moviments": empremta.hexdigest()}
        canvis = ()
        if args.canvis_retributius is not None:
            privat = args.canvis_retributius.read_bytes()
            fonts["canvis_retributius"] = sha256(privat).hexdigest()
            canvis = llegir_canvis(json.loads(privat.decode("utf-8-sig"), parse_float=str))
        font = preparar_font_ingressos(
            _llegir_moviments(contingut), data_captura=args.data_captura,
            snapshot_disponible_des_de=args.snapshot_disponible_des_de, signe_ingres=args.signe_ingres)
        taules = avaluar_i_emetre(font, args, empremta.digest(), canvis)
        moduls = (
            "diagnostic_ingressos.py", "previsio_ingressos.py", "diagnostic_oci.py", "diagnostic_previsio_fixe.py",
            "diagnostic_fixe.py", "exportacio_diagnostics.py", "temporalitat_registre.py",
            "configuracio_obligacions.py", "normalitzacio_moviments.py", "diagnostic_descriptiu.py", "historic_lloguer.py",
        )
        manifest = {
            "tasca": "FIN-B06-T30", "versio_export": 3, "politica": "R1", "font": "registre_original_DATA",
            "unitat": "EUR_ingressos_positius_net", "desenvolupament_fins": str(FI_DESENVOLUPAMENT),
            "validacio_temporal_inspeccionada": [str(INICI_VALIDACIO), str(FI_VALIDACIO)],
            "disponibilitat_sense_data_individual": "proxy_R1",
            "cobertura_entrenament": "proxy_R1" if args.cobertura_r1_des_de else "sense_declaracio",
            "parametres": {k: v for k, v in vars(args).items()
                           if k not in {"moviments", "sortida", "canvis_retributius"}},
            "sha256_fonts": fonts, "sha256_codi": {nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in moduls},
            "versions": {"python": platform.python_version(), "pandas": pd.__version__},
            "models_nomina": MODELS, "model_nomina_inicial_provisional": SELECCIO_INICIAL,
            "model_nomina_operatiu": SELECCIO_OPERATIVA,
            "comparadors_hibrid": (BASE, SELECCIO_INICIAL),
            "finestres": FINESTRES, "signe_error": "prediccio_menys_real",
        }
        with NamedTemporaryFile(dir=destinacio.parent, prefix=".ingressos-", suffix=".zip", delete=False) as fitxer:
            temporal = Path(fitxer.name)
        try:
            escriure_zip(temporal, taules, manifest, reproduible=True)
            os.link(temporal, destinacio)
        finally:
            temporal.unlink(missing_ok=True)
    except FileExistsError:
        parser.exit(2, "Diagnòstic aturat. Trieu un ZIP de sortida nou.\n")
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError, csv.Error) as error:
        parser.exit(2, f"Diagnòstic aturat. Reviseu fitxers i paràmetres ({type(error).__name__}).\n")
    print("Emissió i avaluació R1 d'Income exportades al ZIP privat.")


if __name__ == "__main__":
    main()
