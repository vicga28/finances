"""Publica T33 sobre T32, T27 i una exportació local de la fulla limits."""

import argparse
import csv
from decimal import localcontext
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import pandas as pd

from app_next.data.csv_imports import parse_source
from configuracio_obligacions import clau_etiqueta, data_iso, mes_iso
from diagnostic_fixe import _alias
from diagnostic_incertesa_financera import ORIGINALS, TAULA_15, _operatives
from diagnostic_previsio_financera import (
    ROOT, TAULA_01, TAULA_02, TAULA_03, _contracte_arxiu, _index_contrast, _llegir_auxiliar, _llegir_zip, _publicar,
)
from exportacio_diagnostics import comprovar_destinacio_zip
from historic_lloguer import finestra_cobertura
from pressupostos import ObjectiuExcedent, _import, calcular_pressupost
from previsio_financera import HORITZO, FontRegistre, _precisio, _suma
from previsio_oci import agrupar, precisio_oci, preparar_font_oci, resum_mes


TAULES = {
    "PRE-P01_aptitud_limits": "aptitud",
    "PRE-P02_comparacio_mensual": "mensual",
    "PRE-P03_acumulats_pressupostaris": "acumulats",
    "PRE-P04_projeccio_financera_condicionada": "projeccio",
    "PRE-P05_contrast_observat": "retrospectiu",
}
LIMITACIONS = [
    "L'exportació de limits només permet un contrast descriptiu amb el pressupost actual.",
    "L'abast pressupostat és Oci. Fixe conserva el punt base i Estalvi queda exclòs del flux econòmic.",
    "Els límits s'apliquen a la categoria Oci sencera amb el signe net del registre, sense reclassificar fluxos.",
    "La projecció suposa que els punts d'Oci per sobre del límit baixen fins al límit aplicable de cada mes.",
    "Els rangs T32 són del punt base i mantenen les seves qualificacions, el suport limitat i la validació inspeccionada.",
    "El flux net i l'ajust necessari no mesuren saldo bancari ni estalvi efectivament constituït.",
]


def _llegir_t32(cami):
    contingut = cami.read_bytes()
    with ZipFile(BytesIO(contingut)) as arxiu:
        manifest = json.loads(arxiu.read("manifest.json"))
        noms = arxiu.namelist()
        if (len(noms) != len(set(noms)) or manifest["tasca"] != "FIN-B06-T32" or manifest["versio_export"] != 4
                or manifest["politica"] != "R1" or manifest["moneda"] != "EUR" or manifest["horitzo"] != HORITZO
                or manifest["objectiu"] != "flux_net_mes_de_registre"):
            raise ValueError("Cal el ZIP original de T32")
        for nom in ORIGINALS:
            if sha256(arxiu.read(f"{nom}.csv")).hexdigest() != manifest["sha256_csv_T312"][nom]:
                raise ValueError("Un CSV original difereix de l'empremta arxivada a T32")
        taules = {nom: pd.read_csv(BytesIO(arxiu.read(f"{nom}.csv")), dtype=str, keep_default_na=False)
                  for nom in (TAULA_01, TAULA_02, TAULA_03, TAULA_15)}
        if any(len(taula) != manifest["taules"][nom]["files"] for nom, taula in taules.items()):
            raise ValueError("Recompte incompatible amb el manifest T32")
    return manifest, taules, sha256(contingut).hexdigest()


def _llegir_limits(contingut, decimal):
    font = parse_source(contingut, "limits", decimal=decimal)
    return tuple(
        {"Categoria": f["Categoria"], "Limit": f["amount"], "estat_import": f["amount_state"]}
        for f in font.rows if f["Categoria"].strip() or f["Limit"].strip()
    )


def _punts_t27(taules, operatives, aptitud_t32, origen, font, empremta_t27, empremta_data):
    mensual, acumulats = taules
    totals = _index_contrast(mensual, "oci", origen, acumulat=False)
    _index_contrast(acumulats, "oci", origen, acumulat=True)
    ids = {_alias(bytes.fromhex(empremta_t27), c): c for c in font.etiquetes}
    punts = {}
    for fila in mensual.loc[mensual.gra.eq("categoria")].to_dict("records"):
        h = int(fila["horitzo"])
        if h not in totals:
            raise ValueError("Horitzó fora de l'emissió T27")
        mes = operatives["mensual", h]["mes_final"]
        clau = mes, ids[fila["id_categoria"]]
        if (clau in punts or data_iso(fila["origen"]) != origen or mes_iso(fila["mes_objectiu"]) != mes
                or fila["politica"] != "R1" or mes_iso(fila["tall_nominal_r1"]) != pd.Period(origen, freq="M") - 2):
            raise ValueError("Clau mensual incompatible a OCI-OP01")
        punts[clau] = _import(fila["prediccio_eur"])

    emeses = {c for _, c in punts}
    arxivades = aptitud_t32.loc[
        aptitud_t32.motor.eq("oci") & aptitud_t32.ambit.eq("aptitud") & aptitud_t32.gra.eq("categoria"), "id_categoria"
    ]
    if sorted(arxivades) != sorted(_alias(bytes.fromhex(empremta_data), c) for c in emeses):
        raise ValueError("L'abast de les categories T27 difereix de l'emissió financera")
    with localcontext() as decimal:
        decimal.prec = precisio_oci(font.files)
        for h, valors in totals.items():
            fila = operatives["mensual", h]
            mes = fila["mes_final"]
            parts = [punts[mes, c] for c in sorted(emeses)]
            total, subtotal = valors["prediccio_eur"], valors["subtotal_conegut_eur"]
            total_t32 = _import(fila["oci_eur"])
            if (_suma(parts) != total or _suma(parts, completa=False) != subtotal
                    or _import(fila["oci_conegut_eur"]) != subtotal
                    or total_t32 is not None and total_t32 != total):
                raise ValueError("Els punts d'Oci arxivats no quadren amb l'emissió financera")
    with localcontext() as decimal:
        decimal.prec = _precisio([_import(f[c]) for f in operatives.values() for c in ("oci_eur", "oci_conegut_eur")])
        for (finestra, h), fila in operatives.items():
            if finestra == "acumulada":
                for camp, completa in (("oci_eur", True), ("oci_conegut_eur", False)):
                    valors = [_import(operatives["mensual", pas][camp]) for pas in range(1, h + 1)]
                    if _suma(valors, completa=completa) != _import(fila[camp]):
                        raise ValueError("L'acumulat d'Oci no quadra amb els punts base mensuals")
    return punts


def _observats(font, parametres):
    referencia = data_iso(parametres["referencia"])
    inici, final = finestra_cobertura(parametres["cobertura_des_de"], parametres["cobertura_fins"])
    exclosos = {mes_iso(mes) for mes in parametres["excloure_mes"]}
    tall = min(pd.Period(referencia, freq="M") - 2, pd.Period(font.captura, freq="M") - 1)
    agrupats = agrupar(font.files, referencia, tall, puntuacio=True)
    mesos_observats = {mes for grup in agrupats.values() for mes in grup if mes is not None}
    primer = min(mesos_observats | {inici}) if inici is not None else min(mesos_observats, default=tall + 1)
    reals = {}
    with localcontext() as decimal:
        decimal.prec = precisio_oci(font.files)
        for mes in pd.period_range(primer, tall, freq="M"):
            for categoria in font.etiquetes:
                if not categoria:
                    continue
                if font.disponible is not None and font.disponible > referencia:
                    reals[mes, categoria] = None, "font_no_disponible"
                    continue
                grup = agrupats.get(categoria, {})
                cobert = inici is not None and inici <= mes <= final and mes not in exclosos
                valor, estat = resum_mes(grup.get(mes, ()), cobert, bool(grup.get(None)), referencia)
                reals[mes, categoria] = valor, "mes_exclos" if mes in exclosos else estat
    return reals, tall


def _emetre(args, destinacio):
    t32, taules_t32, empremta_t32 = _llegir_t32(args.t32)
    t27, taules_t27, empremta_t27 = _llegir_zip(args.t27, "oci")
    if empremta_t27 != t32["sha256_ZIPs_referencia"]["oci"] or t27["versio_export"] != 3:
        raise ValueError("Cal el T27 original referenciat per T32")
    origen = data_iso(t32["origen"])
    contracte_t27 = _contracte_arxiu("oci", t27)
    if contracte_t27 != (origen.isoformat(), HORITZO, "R1", "EUR", t32["captura"], t32["snapshot_disponible_des_de"]):
        raise ValueError("Contracte temporal d'Oci incompatible amb T32")
    contingut = args.moviments.read_bytes()
    empremta_data = sha256(contingut).hexdigest()
    if empremta_data != t32["sha256_fonts"]["moviments"]:
        raise ValueError("Cal el DATA original de T32")
    font = FontRegistre.des_de_csv(contingut, captura=t32["captura"], disponible=t32["snapshot_disponible_des_de"])
    parametres = t27["parametres"]
    empremta_data_t27 = t27["sha256_fonts"]["moviments"]
    if (t32["sha256_DATA_arxius"]["oci"] != empremta_data_t27
            or t32["referencies"]["oci"]["estat"] not in {"identitat_binaria", "equivalencia_semantica_acreditada"}
            or data_iso(parametres["referencia"]) != data_iso(t32["referencia_puntuacio_oci"])):
        raise ValueError("Registre o referència de reals d'Oci incompatible amb T32")
    empremtes_auxiliars = {}
    if "evidencia" in t27["sha256_fonts"] or args.evidencia is not None:
        if not t27["sha256_fonts"].get("evidencia") or t27["sha256_fonts"]["evidencia"] != t32["sha256_fonts"].get("evidencia"):
            raise ValueError("L'evidència d'Oci ha de ser la que es va arxivar")
    evidencia = _llegir_auxiliar(args.evidencia, t27, "evidencia", empremtes_auxiliars)
    font_oci = preparar_font_oci(font.registre, font.captura, font.disponible, parametres["signe_sortida"],
                                 bytes.fromhex(empremta_data), evidencia)
    operatives = _operatives(taules_t32, origen)
    punts = _punts_t27(taules_t27, operatives, taules_t32[TAULA_03], origen,
                       font_oci, empremta_data_t27, empremta_data)
    observats, tall = _observats(font_oci, parametres)
    limit_bytes = args.limits.read_bytes()
    limits = _llegir_limits(limit_bytes, args.decimal_limits)
    categories = [etiqueta for etiquetes in font_oci.etiquetes.values() for etiqueta in etiquetes]
    fora_oci = font.registre.loc[font.registre["Tipus"].map(clau_etiqueta).ne("oci"), "Categoria"]
    objectiu = (ObjectiuExcedent(args.objectiu_finestra, args.objectiu_horitzo, args.objectiu_eur)
                if args.objectiu_eur is not None else None)
    resultat = calcular_pressupost(
        operatives, punts, categories, origen=origen, limits_actuals=limits, observats=observats,
        categories_no_aplicables=fora_oci, incertesa=taules_t32[TAULA_15].to_dict("records"), objectiu=objectiu,
    )
    manifest = dict(
        tasca="FIN-B06-T33", versio_export=1, origen=origen.isoformat(), moneda="EUR", politica="R1",
        sha256_fonts=dict(t32=empremta_t32, t27=empremta_t27, moviments=empremta_data,
                          limits=sha256(limit_bytes).hexdigest(), **empremtes_auxiliars),
        sha256_csv_T312_verificats=t32["sha256_csv_T312"],
        sha256_codi={nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in (
            "pressupostos.py", "diagnostic_pressupostos.py", "app_next/data/csv_imports.py", "exportacio_diagnostics.py",
            "previsio_oci.py",
        )},
        configuracio="limits_Categoria_Limit_sense_vigencia", decimal_limits_explicit=args.decimal_limits,
        signes=dict(despeses="sortides_netes_positives", desviacio="limit_menys_despesa",
                    diferencia_condicionada="condicionada_menys_base", marge_objectiu="excedent_menys_objectiu"),
        reals_oci=dict(referencia=parametres["referencia"], tall=str(tall), cobertura_declarada=[
            parametres["cobertura_des_de"], parametres["cobertura_fins"]
        ], exclusions=parametres["excloure_mes"]),
        limitacions=LIMITACIONS,
    )
    _publicar(destinacio, {nom: getattr(resultat, camp) for nom, camp in TAULES.items()}, manifest)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for nom in ("t32", "t27", "moviments", "limits", "sortida"):
        parser.add_argument(f"--{nom}", type=Path, required=True)
    parser.add_argument("--evidencia", type=Path)
    parser.add_argument("--decimal-limits", choices=(",", "."))
    parser.add_argument("--objectiu-eur", help="Objectiu d'excedent en EUR, amb punt decimal")
    parser.add_argument("--objectiu-finestra", choices=("mensual", "acumulada"))
    parser.add_argument("--objectiu-horitzo", type=int)
    args = parser.parse_args(argv)
    objectiu = (args.objectiu_eur, args.objectiu_finestra, args.objectiu_horitzo)
    if any(v is not None for v in objectiu) and None in objectiu:
        parser.error("Cal indicar import, finestra i horitzó de l'objectiu")
    try:
        destinacio = comprovar_destinacio_zip(args.sortida, ROOT)
        if destinacio.exists():
            raise FileExistsError
        _emetre(args, destinacio)
    except FileExistsError:
        parser.exit(2, "Diagnòstic aturat. Trieu un ZIP de sortida nou.\n")
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError, BadZipFile, csv.Error) as error:
        parser.exit(2, f"Diagnòstic aturat. Reviseu les fonts arxivades, l'exportació de limits i la sortida ({type(error).__name__}).\n")
    print("ZIP privat FIN-B06-T33 exportat.")


if __name__ == "__main__":
    main()
