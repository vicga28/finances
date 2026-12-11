"""Avaluació i emissió local d'Oci amb un CSV original de DATA."""

import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import mean
from tempfile import NamedTemporaryFile

import pandas as pd

from configuracio_obligacions import clau_etiqueta, data_iso, mes_iso
from diagnostic_descriptiu import PARAMETRES, proporcio
from diagnostic_previsio_fixe import _llegir_moviments
from exportacio_diagnostics import comprovar_destinacio_zip, escriure_zip
from historic_lloguer import finestra_cobertura
from previsio_oci import (
    ALTERNATIVES_OPERATIVES, BASE, CADENCIES, CALENDARI, COMPLET, CONJUNT, ESPECIFICS, FINESTRES, HORITZO,
    MODELS, SELECCIO_OPERATIVA, SILENCI, ZERO, agrupar, candidats, classificar_transferencies,
    coincidencies, configurar_cobertura_r1, context_origen, identificar_categories, precisio_oci,
    predir_oci, preparar_font_oci, resum_mes, seleccionar_punt_operatiu,
)
from temporalitat_registre import ContradiccioTemporal, validar_cobertura


ROOT = Path(__file__).resolve().parent
FI_DESENVOLUPAMENT = pd.Period("2026-02", freq="M")
INICI_VALIDACIO = pd.Period("2026-05", freq="M")
FI_VALIDACIO = pd.Period("2026-10", freq="M")
COMPOSICIO = "composicio_categories"
COMPOSICIO_OPERATIVA = "composicio_operativa"
TAULA_P01 = "OCI-P01_cobertura_aptitud"
TAULA_P02 = "OCI-P02_metriques_mensuals"
TAULA_P03 = "OCI-P03_acumulats_i_conjunt"
TAULA_P04 = "OCI-P04_prediccions_i_reals"
TAULA_OP01 = "OCI-OP01_prediccions_mensuals"
TAULA_OP02 = "OCI-OP02_acumulats"
TAULA_OP03 = "OCI-OP03_cobertura_aptitud"
CAMPS_METRIQUES = (
    "tipus_finestra", "fase", "gra", "id_categoria", "categoria", "horitzo", "model",
    "n_casos", "n_prediccions", "n_reals", "n_avaluats", "cobertura_prediccio", "cobertura_real",
    "cobertura_sobre_reals", "mae_eur", "rmse_eur", "biaix_eur", "model_referencia", "n_aparellats",
    "mae_aparellat_eur", "rmse_aparellat_eur", "biaix_aparellat_eur",
    "mae_referencia_eur", "rmse_referencia_eur", "biaix_referencia_eur", "delta_mae_eur", "rol_model",
)


@dataclass(frozen=True)
class CasMensual:
    punts: dict = field(default_factory=dict)
    real: Decimal | None = None
    estat_real: str = "sense_observacions"
    abast: bool = True
    coneguda: bool = False
    transferencies: tuple = (None, None, None)
    coincidencies: int = 0
    subtotal_calendari: Decimal | None = None


def _fase(mes):
    if mes <= FI_DESENVOLUPAMENT:
        return "desenvolupament"
    if INICI_VALIDACIO <= mes <= FI_VALIDACIO:
        return "validacio_temporal_inspeccionada"
    return None


def _sumar(valors):
    valors = list(valors)
    return sum(valors, ZERO) if valors and all(valor is not None for valor in valors) else None


def _errors(errors):
    if not errors:
        return None, None, None
    return mean(abs(error) for error in errors), mean(error ** 2 for error in errors).sqrt(), mean(errors)


def _metriques(casos):
    files = []
    for (tipus, fase, categoria, h, model), casos_model in casos.items():
        prediccions, reals, errors, aparellats, base = 0, 0, [], [], []
        for punt, real, referencia, abast in casos_model:
            prediccions += punt is not None
            reals += real is not None
            if abast and punt is not None and real is not None:
                errors.append(punt - real)
                if referencia is not None:
                    aparellats.append(errors[-1])
                    base.append(referencia - real)
        n = len(casos_model)
        mae, rmse, biaix = _errors(errors)
        mae_a, rmse_a, biaix_a = _errors(aparellats)
        mae_b, rmse_b, biaix_b = _errors(base)
        files.append((
            tipus, fase, *categoria, h, model, n, prediccions, reals, len(errors),
            proporcio(prediccions, n), proporcio(reals, n), proporcio(len(errors), reals),
            mae, rmse, biaix, _referencia_model(model), len(base), mae_a, rmse_a, biaix_a, mae_b, rmse_b, biaix_b,
            mae_a - mae_b if base else None, _rol_model(categoria[0], model),
        ))
    return pd.DataFrame(files, columns=CAMPS_METRIQUES)


def _referencia_model(model):
    return "mitjana_historica" if model == "zero_inactiu" else BASE


def _rol_model(gra, model):
    if model == COMPOSICIO_OPERATIVA:
        return model
    if model == COMPOSICIO:
        return "composicio_explicita"
    if gra == "conjunt" and model in ESPECIFICS:
        return "variant_amb_base_fora_categoria"
    return "candidat"


def _seleccio_models(dades, etiquetes):
    if not isinstance(dades, dict) or not dades:
        raise ValueError("cal un mapa de categories i models")
    models = {}
    for etiqueta, model in dades.items():
        categoria = clau_etiqueta(etiqueta)
        if (not categoria or categoria not in etiquetes or categoria in models or model not in MODELS
                or ESPECIFICS.get(model, categoria) != categoria):
            raise ValueError("categoria o model de la composició invàlids")
        models[categoria] = model
    return models


def _calcular(font, clau_alias, args, seleccio, *, conservador=False, operatiu=False, detall_operatiu=None):
    referencia = data_iso(args.referencia)
    if referencia is None:
        raise ValueError("cal la data de referència")
    rang_real = finestra_cobertura(args.cobertura_des_de, args.cobertura_fins)
    validar_cobertura(rang_real[1], min(referencia, font.captura))
    rang_proxy, exclosos_r1, mode = configurar_cobertura_r1(
        font, args.cobertura_r1_des_de, args.cobertura_r1_fins, args.excloure_mes_r1,
    )
    exclosos = {mes_iso(mes) for mes in args.excloure_mes}
    if None in exclosos:
        raise ValueError("cal un mes d'exclusió")

    tall_real = min(pd.Period(referencia, freq="M") - 2, pd.Period(font.captura, freq="M") - 1)
    reals = agrupar(font.files, referencia, tall_real, puntuacio=True)
    inici = mes_iso(args.origen_des_de)
    if inici is None:
        primer = min((fila.mes for fila in font.files if pd.notna(fila.mes)), default=FI_DESENVOLUPAMENT)
        inici = min(primer + 2, FI_DESENVOLUPAMENT)
    final = mes_iso(args.origen_fins)
    if final is None or inici > final or final >= FI_VALIDACIO:
        raise ValueError("rang d'orígens invàlid")

    identificadors = identificar_categories(font.etiquetes, clau_alias, args.anonimitzar_categories)
    conjunt = ("conjunt", CONJUNT, "Oci")
    per_ambit = {} if operatiu else {
        identificador: ((BASE,) if conservador else tuple(m for m in MODELS if ESPECIFICS.get(m, categoria) == categoria))
        for categoria, identificador in identificadors.items()
    }
    per_ambit[conjunt] = ((BASE, COMPOSICIO_OPERATIVA) if operatiu else (BASE,) if conservador
                         else (*MODELS, COMPOSICIO) if seleccio else MODELS)
    fets_reals = [fet for fet in font.fets if fet.disponible <= referencia]
    casos_mensuals, casos_acumulats = defaultdict(list), defaultdict(list)
    cobertura, detall = [], []
    calendaris = pd.period_range(inici, final, freq="M")
    for origen in calendaris:
        data_origen = origen.start_time.date()
        context = context_origen(font, data_origen, rang_proxy, exclosos_r1)
        tall, entrenament, fets_visibles = context.tall, context.entrenament, context.fets_visibles
        objectius = {h: origen + h for h in range(1, HORITZO + 1) if _fase(origen + h)}
        prediccions, subtotals_calendari = {}, {}
        for categoria, per_mes in entrenament.items():
            punts, subtotals, suport, _ = candidats(categoria, per_mes, context.mesos_coberts, tall, objectius.values(),
                                                   fets_visibles, conservador=conservador)
            prediccions[categoria] = punts
            if operatiu:
                continue
            subtotals_calendari[categoria] = subtotals
            cobertura.append(dict(
                zip(("gra", "id_categoria", "categoria"), identificadors[categoria]), origen=data_origen,
                tall_nominal_r1=tall, **suport,
                **{f"punts_{model}": sum(punt[model] is not None for punt in punts.values()) for model in MODELS},
            ))
        if not operatiu:
            cobertura.append({
                "gra": conjunt[0], "id_categoria": conjunt[1], "categoria": conjunt[2], "origen": data_origen,
                "tall_nominal_r1": tall, "font_visible": context.font_visible, "categories_visibles": len(entrenament),
            })

        per_origen = defaultdict(dict)
        for h, mes in objectius.items():
            observades = {c for c, mesos in reals.items() if mesos.get(mes) or mesos.get(None)}
            categories = sorted(entrenament.keys() | observades)
            if font.disponible is not None and font.disponible > referencia:
                estat_cobertura = "font_no_disponible"
            elif mes > tall_real:
                estat_cobertura = "pendent_r1_o_captura"
            elif mes in exclosos:
                estat_cobertura = "mes_exclos"
            elif rang_real[0] is None or not rang_real[0] <= mes <= rang_real[1]:
                estat_cobertura = "cobertura_desconeguda"
            else:
                estat_cobertura = "acreditada"
            cobert = estat_cobertura == "acreditada"
            abast = bool(entrenament) and "" not in categories and observades <= entrenament.keys()
            valors_reals = {}
            for categoria in categories:
                per_mes = reals.get(categoria, {})
                grup = per_mes.get(mes, ())
                valor, estat = resum_mes(grup, cobert, bool(per_mes.get(None)), referencia, conservador=conservador)
                real = valor if estat in COMPLET else None
                valors_reals[categoria] = real
                if operatiu:
                    continue
                punts = prediccions.get(categoria, {}).get(mes, {})
                transferencies = (classificar_transferencies(grup, fets_reals, real, font.captura <= referencia)
                                  if categoria == "transferencies" else (None, None, None))
                per_origen[identificadors[categoria]][h] = (
                    CasMensual(punts, real, estat, coneguda=categoria in entrenament, transferencies=transferencies,
                               coincidencies=coincidencies(grup),
                               subtotal_calendari=subtotals_calendari.get(categoria, {}).get(mes)),
                    estat_cobertura,
                )
            punts_conjunt = {}
            for model in per_ambit[conjunt]:
                if model in {COMPOSICIO, COMPOSICIO_OPERATIVA}:
                    continue
                # La referència fora de categoria és part de la variant conjunta, no un candidat duplicat.
                punts_conjunt[model] = _sumar(
                    prediccions[c][mes][model if ESPECIFICS.get(model, c) == c else BASE]
                    for c in entrenament
                ) if "" not in entrenament and (model not in ESPECIFICS or ESPECIFICS[model] in entrenament) else None
            if COMPOSICIO in per_ambit[conjunt]:
                punts_conjunt[COMPOSICIO] = _sumar(
                    prediccions[c][mes].get(seleccio.get(c)) for c in entrenament
                ) if "" not in entrenament else None
            if operatiu:
                punts_conjunt[COMPOSICIO_OPERATIVA] = _sumar(
                    seleccionar_punt_operatiu(c, prediccions[c][mes]).valor for c in sorted(entrenament)
                )
            total = _sumar(valors_reals.values()) if "" not in categories else None
            if detall_operatiu is not None:
                detall_operatiu.append((data_origen, mes, punts_conjunt[COMPOSICIO_OPERATIVA], total, abast))
            per_origen[conjunt][h] = (
                CasMensual(punts_conjunt, total, "complet_observat" if total is not None else "conjunt_incomplet",
                           abast=abast, coneguda=bool(entrenament)),
                estat_cobertura,
            )

        altres_id = identificadors.get("altres")
        objectius_altres = [fet for fet in fets_visibles if fet.categoria == "altres" and
                           fet.tipus in {"objectiu_pressupostari", "possible_reaparicio"}]
        for identitat, finestra in per_origen.items():
            gra, ident, nom = identitat
            for h, (cas, estat_cobertura) in finestra.items():
                mes = objectius[h]
                plans = {fet.tipus for fet in objectius_altres if identitat == altres_id and fet.des_de <= mes <= fet.fins}
                for model in per_ambit[identitat]:
                    punt = cas.punts.get(model)
                    if punt is not None:
                        estat_prediccio = "disponible"
                    elif gra == "conjunt":
                        estat_prediccio = "conjunt_incomplet"
                    elif cas.coneguda:
                        estat_prediccio = "prediccio_no_disponible"
                    else:
                        estat_prediccio = "categoria_no_visible"
                    if not conservador and not operatiu:
                        detall.append((
                            _fase(mes), gra, ident, nom, data_origen, tall, mes, h, model, punt, cas.real,
                            estat_prediccio, cas.estat_real, estat_cobertura, cas.abast, *cas.transferencies,
                            "objectiu_pressupostari" in plans, "possible_reaparicio" in plans, cas.coincidencies,
                            cas.subtotal_calendari if model == CALENDARI else None, _rol_model(gra, model),
                        ))
                    if not operatiu or h == 1:
                        casos_mensuals["mensual", _fase(mes), identitat, h, model].append(
                            (punt, cas.real, cas.punts.get(_referencia_model(model)), cas.abast)
                        )
            for h in FINESTRES:
                hs = range(1, h + 1)
                if not all(pas in objectius for pas in hs) or len({_fase(objectius[pas]) for pas in hs}) != 1:
                    continue
                valors = [finestra[pas][0] if pas in finestra else CasMensual(abast=gra == "categoria") for pas in hs]
                real = _sumar(cas.real for cas in valors)
                abast = all(cas.abast for cas in valors)
                for model in per_ambit[identitat]:
                    casos_acumulats["acumulada", _fase(objectius[h]), identitat, h, model].append((
                        _sumar(cas.punts.get(model) for cas in valors), real,
                        _sumar(cas.punts.get(_referencia_model(model)) for cas in valors), abast,
                    ))

    mensuals = _metriques(casos_mensuals)
    acumulats = _metriques(casos_acumulats)
    detall = pd.DataFrame(detall, columns=(
        "fase", "gra", "id_categoria", "categoria", "origen", "tall_nominal_r1", "mes_objectiu", "horitzo",
        "model", "prediccio_eur", "real_eur", "estat_prediccio", "estat_real", "cobertura_real", "abast_comparable",
        "moviment_diners_eur", "consum_acreditat_eur", "transferencies_indeterminades_eur",
        "objectiu_pressupostari_vigent", "possible_reaparicio_vigent",
        "coincidencies_no_acreditades", "subtotal_calendari_eur", "rol_model",
    ))
    taules = {
        TAULA_P03: pd.concat([mensuals.loc[mensuals["gra"].eq("conjunt")], acumulats], ignore_index=True),
    }
    if not operatiu:
        taules = {
            TAULA_P01: pd.DataFrame(cobertura),
            TAULA_P02: mensuals.loc[mensuals["gra"].eq("categoria")],
            **taules, TAULA_P04: detall,
        }
    return taules, {
        "origen_des_de_efectiu": str(inici), "tall_real_r1_efectiu": str(tall_real),
        "cobertura_origens_mode": mode,
        "files_oci_sense_mes": sum(pd.isna(fila.mes) for fila in font.files),
        "models_composicio": {identificadors[c][1]: model for c, model in sorted(seleccio.items())},
    }


def detall_avaluacio_oci(font, clau_alias, args):
    detall = []
    with localcontext() as context:
        context.prec = precisio_oci(font.files)
        _calcular(font, clau_alias, args, {}, operatiu=True, detall_operatiu=detall)
    return detall


def _sensibilitat(principal, conservador):
    claus = ["tipus_finestra", "fase", "gra", "id_categoria", "horitzo"]
    camps = ["n_prediccions", "n_reals", "n_avaluats", "mae_eur", "rmse_eur", "biaix_eur"]

    def resum(taules):
        metriques = pd.concat([taules[TAULA_P02], taules[TAULA_P03]], ignore_index=True)
        files = metriques.loc[metriques["model"].eq(BASE) & (
            metriques["horitzo"].eq(1) | metriques["tipus_finestra"].eq("acumulada")
        )]
        valors = files.set_index(claus)[camps].to_dict("index")
        return {
            clau: {k: None if pd.isna(v) else str(v) if isinstance(v, Decimal) else v for k, v in fila.items()}
            for clau, fila in valors.items()
        }

    abans = resum(conservador)
    despres = resum(principal)
    resultat = []
    for clau, valors in despres.items():
        if valors != abans[clau]:
            resultat.append({
                **dict(zip(claus, clau)),
                "principal": valors, "conservador": abans[clau],
            })
    return resultat


def avaluar(moviments, args, clau_alias, evidencia=None, models_categories=None, *, origen_operatiu=None):
    font = preparar_font_oci(moviments, args.data_captura, args.snapshot_disponible_des_de, args.signe_sortida,
                            clau_alias, evidencia)
    duplicats = sum(fila.duplicat_des_de is not None for fila in font.files)
    if origen_operatiu is not None:
        if models_categories is not None:
            raise ValueError("la composició operativa té una selecció fixa")
        previsio = predir_oci(font, origen=origen_operatiu, clau_alias=clau_alias,
                              cobertura_r1_des_de=args.cobertura_r1_des_de, cobertura_r1_fins=args.cobertura_r1_fins,
                              excloure_mes_r1=args.excloure_mes_r1, anonimitzar_categories=args.anonimitzar_categories)
        with localcontext() as context:
            context.prec = precisio_oci(font.files)
            contrast, resum = _calcular(font, clau_alias, args, {}, operatiu=True)
        return {
            TAULA_OP01: previsio.mensual, TAULA_OP02: previsio.acumulats, TAULA_OP03: previsio.cobertura, **contrast,
        }, {**resum, "emissio_operativa": previsio.configuracio, "duplicats_declarats": duplicats,
            "seleccio_operativa": SELECCIO_OPERATIVA, "alternatives_operatives": ALTERNATIVES_OPERATIVES,
            "contrast_referencia": BASE}

    seleccio = _seleccio_models(models_categories, font.etiquetes) if models_categories is not None else {}
    with localcontext() as context:
        context.prec = precisio_oci(font.files)
        params = (font, clau_alias, args, seleccio)
        taules, resum = _calcular(*params)
        sensibilitat = []
        if coincidencies(font.files):
            conservador, _ = _calcular(*params, conservador=True)
            sensibilitat = _sensibilitat(taules, conservador)
        resum["sensibilitat_coincidencies"] = {"model": BASE, "resums_amb_canvis": sensibilitat}
        resum["duplicats_declarats"] = duplicats
        return taules, resum


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for nom in ("moviments", "sortida"):
        parser.add_argument(f"--{nom}", type=Path, required=True)
    for nom in ("data-captura", "referencia"):
        parser.add_argument(f"--{nom}", required=True)
    for nom in ("snapshot-disponible-des-de", "cobertura-des-de", "cobertura-fins",
                "cobertura-r1-des-de", "cobertura-r1-fins", "origen-des-de"):
        parser.add_argument(f"--{nom}")
    parser.add_argument("--origen-fins", default="2026-09")
    for nom in ("excloure-mes", "excloure-mes-r1"):
        parser.add_argument(f"--{nom}", action="append", default=[])
    parser.add_argument("--signe-sortida", type=int, choices=(-1, 1), default=1)
    parser.add_argument("--anonimitzar-categories", action="store_true")
    parser.add_argument("--evidencia", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--models-categories", type=Path)
    mode.add_argument("--origen-operatiu", metavar="AAAA-MM-DD", help="emet H1–H12 i el contrast conjunt compacte")
    args = parser.parse_args(argv)
    try:
        destinacio = comprovar_destinacio_zip(args.sortida, ROOT)
        if destinacio.exists():
            raise FileExistsError
        contingut = args.moviments.read_bytes()
        empremta = sha256(contingut)
        fonts = {"moviments": empremta.hexdigest()}
        evidencia = None
        if args.evidencia is not None:
            privat = args.evidencia.read_bytes()
            fonts["evidencia"] = sha256(privat).hexdigest()
            evidencia = json.loads(privat.decode("utf-8-sig"))
        seleccio = None
        if args.models_categories is not None:
            privat = args.models_categories.read_bytes()
            fonts["models_categories"] = sha256(privat).hexdigest()
            seleccio = json.loads(privat.decode("utf-8-sig"))
            if seleccio is None:
                raise ValueError("cal un mapa de categories i models")
        taules, resum = avaluar(_llegir_moviments(contingut), args, empremta.digest(), evidencia, seleccio,
                              origen_operatiu=args.origen_operatiu)
        operatiu = args.origen_operatiu is not None
        moduls = (
            "diagnostic_oci.py", "previsio_oci.py", "diagnostic_previsio_fixe.py", "diagnostic_fixe.py",
            "exportacio_diagnostics.py", "temporalitat_registre.py", "configuracio_obligacions.py",
            "normalitzacio_moviments.py", "diagnostic_descriptiu.py", "historic_lloguer.py",
        )
        manifest = {
            "tasca": "FIN-B06-T27" if operatiu else "FIN-B06-T26.2",
            "versio_export": 3 if operatiu else 2, "politica": "R1",
            "font": "registre_original_DATA", "unitat": "EUR_sortides_positives_net",
            "parametres": {k: v for k, v in vars(args).items()
                           if k not in {"moviments", "sortida", "evidencia", "models_categories"}
                           and (k != "origen_operatiu" or operatiu)},
            "sha256_fonts": fonts, "sha256_codi": {nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in moduls},
            "versions": {"python": platform.python_version(), "pandas": pd.__version__},
            "desenvolupament_fins": str(FI_DESENVOLUPAMENT),
            "validacio_temporal_inspeccionada": [str(INICI_VALIDACIO), str(FI_VALIDACIO)],
            "disponibilitat_sense_data_individual": "proxy_R1",
            "models": MODELS, "ambit_models_especifics": ESPECIFICS,
            "models_comparacio_aparellada": ({COMPOSICIO_OPERATIVA: BASE} if operatiu
                                            else {model: _referencia_model(model) for model in MODELS}),
            "finestres": FINESTRES,
            "cadencies_subscripcions": CADENCIES, "mesos_zero_inactiu": SILENCI,
            "parametres_extraordinaris": {k: v for k, v in PARAMETRES.items() if "atipic" in k},
            "signe_error": "prediccio_menys_real", **resum,
        }
        with NamedTemporaryFile(dir=destinacio.parent, prefix=".oci-", suffix=".zip", delete=False) as fitxer:
            temporal = Path(fitxer.name)
        try:
            escriure_zip(temporal, taules, manifest, reproduible=True)
            os.link(temporal, destinacio)
        finally:
            temporal.unlink(missing_ok=True)
    except ContradiccioTemporal as error:
        parser.exit(2, f"Diagnòstic aturat. Contradicció temporal: {error}.\n")
    except FileExistsError:
        parser.exit(2, "Diagnòstic aturat. Trieu un ZIP de sortida nou.\n")
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError, csv.Error) as error:
        parser.exit(2, f"Diagnòstic aturat. Reviseu fitxers i paràmetres ({type(error).__name__}).\n")
    print("Emissió i contrast R1 d'Oci exportats al ZIP privat." if operatiu
          else "Avaluació R1 d'Oci exportada al ZIP privat.")


if __name__ == "__main__":
    main()
