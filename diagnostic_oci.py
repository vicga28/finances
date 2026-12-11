"""Avaluació local dels candidats d'Oci amb un CSV original de DATA."""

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

from configuracio_obligacions import data_iso, mes_iso
from diagnostic_descriptiu import PARAMETRES, proporcio
from diagnostic_fixe import _alias, _categoria
from diagnostic_previsio_fixe import _llegir_moviments
from exportacio_diagnostics import comprovar_destinacio_zip, escriure_zip
from historic_lloguer import finestra_cobertura
from previsio_oci import (
    BASE, CADENCIES, FINESTRES, MODELS, SILENCI, ZERO, agrupar, candidats,
    classificar_transferencies, llegir_evidencia, preparar, resum_mes,
)
from temporalitat_registre import ContradiccioTemporal, limit_captura, validar_cobertura


ROOT = Path(__file__).resolve().parent
FI_DESENVOLUPAMENT = pd.Period("2026-02", freq="M")
INICI_VALIDACIO = pd.Period("2026-05", freq="M")
FI_VALIDACIO = pd.Period("2026-10", freq="M")
CONJUNT = "conjunt_oci"
COMPLET = {"complet_observat", "zero_acreditat"}
TAULA_P01 = "OCI-P01_cobertura_aptitud"
TAULA_P02 = "OCI-P02_metriques_mensuals"
TAULA_P03 = "OCI-P03_acumulats_i_conjunt"
TAULA_P04 = "OCI-P04_prediccions_i_reals"
CAMPS_METRIQUES = (
    "tipus_finestra", "fase", "gra", "id_categoria", "categoria", "horitzo", "model",
    "n_casos", "n_prediccions", "n_reals", "n_avaluats", "cobertura_prediccio", "cobertura_real",
    "cobertura_sobre_reals", "mae_eur", "rmse_eur", "biaix_eur", "model_referencia", "n_aparellats",
    "mae_aparellat_eur", "rmse_aparellat_eur", "biaix_aparellat_eur",
    "mae_referencia_eur", "rmse_referencia_eur", "biaix_referencia_eur", "delta_mae_eur",
)


@dataclass(frozen=True)
class CasMensual:
    punts: dict = field(default_factory=dict)
    real: Decimal | None = None
    estat_real: str = "sense_observacions"
    abast: bool = True
    coneguda: bool = False
    transferencies: tuple = (None, None, None)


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
            mae_a - mae_b if base else None,
        ))
    return pd.DataFrame(files, columns=CAMPS_METRIQUES)


def _referencia_model(model):
    return "mitjana_historica" if model == "zero_inactiu" else BASE


def _calcular(files, etiquetes, clau_alias, args, limit, disponible, fets, cobertures):
    referencia = data_iso(args.referencia)
    if referencia is None:
        raise ValueError("cal la data de referència")
    rang_real = finestra_cobertura(args.cobertura_des_de, args.cobertura_fins)
    validar_cobertura(rang_real[1], min(referencia, limit))
    rang_proxy = finestra_cobertura(args.cobertura_r1_des_de, args.cobertura_r1_fins)
    validar_cobertura(rang_proxy[1], limit)
    exclosos = {mes_iso(mes) for mes in args.excloure_mes}
    exclosos_r1 = {mes_iso(mes) for mes in args.excloure_mes_r1}
    if None in exclosos | exclosos_r1:
        raise ValueError("cal un mes d'exclusió")
    if rang_proxy[0] is not None and cobertures:
        raise ValueError("trieu cobertura R1 reconstruïda o declaracions acreditades")

    tall_real = min(pd.Period(referencia, freq="M") - 2, pd.Period(limit, freq="M") - 1)
    reals = agrupar(files, referencia, tall_real, puntuacio=True)
    inici = mes_iso(args.origen_des_de)
    if inici is None:
        primer = min((fila.mes for fila in files if pd.notna(fila.mes)), default=FI_DESENVOLUPAMENT)
        inici = min(primer + 2, FI_DESENVOLUPAMENT)
    final = mes_iso(args.origen_fins)
    if final is None or inici > final or final >= FI_VALIDACIO:
        raise ValueError("rang d'orígens invàlid")

    identificadors = {
        clau: ("categoria", _alias(clau_alias, clau),
               _categoria(valors, _alias(clau_alias, clau), args.anonimitzar_categories))
        for clau, valors in etiquetes.items()
    }
    conjunt = ("conjunt", CONJUNT, "Oci")
    fets_reals = [fet for fet in fets if fet.disponible <= referencia]
    casos_mensuals, casos_acumulats = defaultdict(list), defaultdict(list)
    cobertura, detall = [], []
    calendaris = pd.period_range(inici, final, freq="M")
    for origen in calendaris:
        data_origen = origen.start_time.date()
        tall = origen - 2
        font_visible = disponible is None or disponible <= data_origen
        entrenament = agrupar(files, data_origen, tall) if font_visible else {}
        declaracions = [(a, b) for a, b, d in cobertures if d <= data_origen]
        if rang_proxy[0] is not None:
            declaracions.append(rang_proxy)
        mesos_coberts = {
            mes for a, b in declaracions for mes in pd.period_range(a, min(b, tall), freq="M")
        } - exclosos_r1
        fets_visibles = [fet for fet in fets if fet.disponible <= data_origen]
        objectius = {h: origen + h for h in range(1, 13) if _fase(origen + h)}
        prediccions = {}
        for categoria, per_mes in entrenament.items():
            entrenables = {mes: fs for mes, fs in per_mes.items() if mes not in exclosos_r1}
            punts, suport = candidats(categoria, entrenables, mesos_coberts, tall, objectius.values(), fets_visibles)
            prediccions[categoria] = punts
            cobertura.append(dict(
                zip(("gra", "id_categoria", "categoria"), identificadors[categoria]), origen=data_origen,
                tall_nominal_r1=tall, **suport,
                **{f"punts_{model}": sum(punt[model] is not None for punt in punts.values()) for model in MODELS},
            ))
        cobertura.append({
            "gra": conjunt[0], "id_categoria": conjunt[1], "categoria": conjunt[2], "origen": data_origen,
            "tall_nominal_r1": tall, "font_visible": font_visible, "categories_visibles": len(entrenament),
        })

        per_origen = defaultdict(dict)
        for h, mes in objectius.items():
            observades = {c for c, mesos in reals.items() if mesos.get(mes) or mesos.get(None)}
            categories = sorted(entrenament.keys() | observades)
            if disponible is not None and disponible > referencia:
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
                valor, estat = resum_mes(grup, cobert, bool(per_mes.get(None)), referencia)
                real = valor if estat in COMPLET else None
                valors_reals[categoria] = real
                punts = prediccions.get(categoria, {}).get(mes, {})
                transferencies = (classificar_transferencies(grup, fets_reals, real, limit <= referencia)
                                  if categoria == "transferencies" else (None, None, None))
                per_origen[identificadors[categoria]][h] = (
                    CasMensual(punts, real, estat, coneguda=categoria in entrenament, transferencies=transferencies),
                    estat_cobertura,
                )
            punts_conjunt = {
                model: _sumar(prediccions[c][mes][model] for c in entrenament) if "" not in entrenament else None
                for model in MODELS
            }
            total = _sumar(valors_reals.values()) if "" not in categories else None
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
                for model in MODELS:
                    punt = cas.punts.get(model)
                    if punt is not None:
                        estat_prediccio = "disponible"
                    elif gra == "conjunt":
                        estat_prediccio = "conjunt_incomplet"
                    elif cas.coneguda:
                        estat_prediccio = "prediccio_no_disponible"
                    else:
                        estat_prediccio = "categoria_no_visible"
                    detall.append((
                        _fase(mes), gra, ident, nom, data_origen, tall, mes, h, model, punt, cas.real,
                        estat_prediccio, cas.estat_real, estat_cobertura, cas.abast, *cas.transferencies,
                        "objectiu_pressupostari" in plans, "possible_reaparicio" in plans,
                    ))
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
                for model in MODELS:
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
    ))
    return {
        TAULA_P01: pd.DataFrame(cobertura),
        TAULA_P02: mensuals.loc[mensuals["gra"].eq("categoria")],
        TAULA_P03: pd.concat([mensuals.loc[mensuals["gra"].eq("conjunt")], acumulats], ignore_index=True),
        TAULA_P04: detall,
    }, {
        "origen_des_de_efectiu": str(inici), "tall_real_r1_efectiu": str(tall_real),
        "cobertura_origens_mode": "proxy_R1" if rang_proxy[0] is not None else "acreditada_per_data"
        if cobertures else "sense_declaracio",
        "files_oci_sense_mes": sum(pd.isna(fila.mes) for fila in files),
    }


def avaluar(moviments, args, clau_alias, evidencia=None):
    captura = data_iso(args.data_captura)
    disponible = data_iso(args.snapshot_disponible_des_de)
    limit = limit_captura(captura, disponible)
    if limit is None:
        raise ValueError("cal la data de captura")
    files, etiquetes = preparar(moviments, limit, args.signe_sortida)
    fets, cobertures = llegir_evidencia(evidencia if evidencia is not None else {}, limit)
    # Manté exactes les sumes de les cel·les amb escales diferents i reserva marge per a divisions.
    imports = [fila.import_eur for fila in files if fila.import_eur is not None]
    enters = max((valor.adjusted() + 1 for valor in imports if valor), default=0)
    decimals = max((-valor.as_tuple().exponent for valor in imports), default=0)
    with localcontext() as context:
        context.prec = max(34, enters + decimals + len(str(len(files))) + 24)
        return _calcular(files, etiquetes, clau_alias, args, limit, disponible, fets, cobertures)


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
        taules, resum = avaluar(_llegir_moviments(contingut), args, empremta.digest(), evidencia)
        moduls = (
            "diagnostic_oci.py", "previsio_oci.py", "diagnostic_previsio_fixe.py", "diagnostic_fixe.py",
            "exportacio_diagnostics.py", "temporalitat_registre.py", "configuracio_obligacions.py",
            "normalitzacio_moviments.py", "diagnostic_descriptiu.py", "historic_lloguer.py",
        )
        manifest = {
            "tasca": "FIN-B06-T26", "versio_export": 1, "politica": "R1",
            "font": "registre_original_DATA", "unitat": "EUR_sortides_positives_net",
            "parametres": {k: v for k, v in vars(args).items() if k not in {"moviments", "sortida", "evidencia"}},
            "sha256_fonts": fonts, "sha256_codi": {nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in moduls},
            "versions": {"python": platform.python_version(), "pandas": pd.__version__},
            "desenvolupament_fins": str(FI_DESENVOLUPAMENT),
            "validacio_temporal_inspeccionada": [str(INICI_VALIDACIO), str(FI_VALIDACIO)],
            "disponibilitat_sense_data_individual": "proxy_R1",
            "models": MODELS, "models_comparacio_aparellada": {model: _referencia_model(model) for model in MODELS},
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
    print("Avaluació R1 d'Oci exportada al ZIP privat.")


if __name__ == "__main__":
    main()
