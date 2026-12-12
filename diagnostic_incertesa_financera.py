"""Exporta T32 en un únic ZIP local a partir de T31.2 i el seu DATA original."""

import argparse
import csv
from decimal import localcontext
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import pandas as pd

from configuracio_obligacions import data_iso, mes_iso
from diagnostic_previsio_financera import (
    ROOT, TAULA_01, TAULA_02, TAULA_03, TAULA_04, TAULA_05, TAULA_06, TAULA_07, TAULA_08,
    _progres_t312, _publicar,
)
from exportacio_diagnostics import comprovar_destinacio_zip
from incertesa_financera import (
    ALTERNATIU, DESENVOLUPAMENT, HORITZONS, MINIM_DEPENDENCIA, PARTIDES_AVALUACIO, POLITICA_INTERVALS, QUANTILS,
    calibratge_i_validacio, emetre_incertesa, errors_aparellats, llegir_mostra, referencies_lloguer,
    resum_dependencia, resum_errors,
)
from previsio_financera import HORITZO, FontRegistre, _precisio
from previsio_fixe import _import


ORIGINALS = (TAULA_01, TAULA_02, TAULA_03, TAULA_04, TAULA_05, TAULA_06, TAULA_07, TAULA_08)
TAULA_09 = "FIN-P09_lloguer_referencia_R1"
TAULA_10 = "FIN-P10_errors_conjunts"
TAULA_11 = "FIN-P11_distribucions_errors"
TAULA_12 = "FIN-P12_dependencia_aparellada"
TAULA_13 = "FIN-P13_calibratge_desenvolupament"
TAULA_14 = "FIN-P14_cobertura_validacio_inspeccionada"
TAULA_15 = "FIN-P15_incertesa_emissio"


def _llegir_t312(cami):
    contingut = cami.read_bytes()
    with ZipFile(BytesIO(contingut)) as arxiu:
        manifest = json.loads(arxiu.read("manifest.json"))
        if (len(arxiu.namelist()) != len(set(arxiu.namelist())) or manifest["tasca"] != "FIN-B06-T31.2"
                or manifest["versio_export"] != 3 or manifest["politica"] != "R1" or manifest["moneda"] != "EUR"
                or manifest["horitzo"] != HORITZO or manifest["signe_error"] != "prediccio_menys_real"
                or manifest["objectiu"] != "flux_net_mes_de_registre"
                or manifest["cobertura_retrospectiva_fixe"]["qualificacio"] != "proxy_R1"
                or manifest["fases"] != {"desenvolupament_fins": "2026-02",
                                         "validacio_temporal_inspeccionada": ["2026-05", "2026-10"]}):
            raise ValueError("Cal el ZIP original de T31.2 amb el contracte de puntuació comú")
        csvs = {nom: (arxiu.read(f"{nom}.csv"), manifest["taules"][nom]["files"]) for nom in ORIGINALS}
    taules = {}
    for nom in (TAULA_01, TAULA_02, TAULA_05, TAULA_06, TAULA_08):
        blob, files = csvs[nom]
        taules[nom] = pd.read_csv(BytesIO(blob), dtype=str, keep_default_na=False)
        if len(taules[nom]) != files:
            raise ValueError("Recompte T31.2 incompatible amb el manifest")
    return manifest, taules, csvs, sha256(contingut).hexdigest()


def _operatives(taules, origen):
    base = pd.Period(origen, freq="M")
    resultat = {}
    for finestra, nom in (("mensual", TAULA_01), ("acumulada", TAULA_02)):
        for fila in taules[nom].to_dict("records"):
            h = int(fila["horitzo"])
            clau = finestra, h
            inici = mes_iso(fila["mes_objectiu"] if finestra == "mensual" else fila["mes_inici"])
            final = mes_iso(fila["mes_objectiu"] if finestra == "mensual" else fila["mes_final"])
            if (clau in resultat or clau not in HORITZONS or data_iso(fila["origen"]) != origen
                    or fila["moneda"] != "EUR" or fila["politica"] != "R1" or final != base + h
                    or inici != (final if finestra == "mensual" else base + 1)):
                raise ValueError("Clau operativa incompatible a T31.2")
            resultat[clau] = dict(fila, mes_inici=inici, mes_final=final)
    if set(resultat) != set(HORITZONS):
        raise ValueError("Falten claus operatives de T31.2")
    return resultat


def _emetre(t312, moviments, destinacio):
    progres, durades = _progres_t312()
    progres("validacio_fonts")
    manifest, taules, csvs, empremta = _llegir_t312(t312)
    origen, referencia = (data_iso(manifest[c]) for c in ("origen", "referencia_puntuacio_ingressos"))
    if origen is None or referencia is None or referencia != data_iso(manifest["referencia_puntuacio_oci"]):
        raise ValueError("Origen o referència de puntuació incompatibles")
    contingut = moviments.read_bytes()
    if sha256(contingut).hexdigest() != manifest["sha256_fonts"]["moviments"]:
        raise ValueError("L'empremta del DATA difereix de T31.2")
    font = FontRegistre.des_de_csv(
        contingut, captura=manifest["captura"], disponible=manifest["snapshot_disponible_des_de"]
    )
    if font.captura is None:
        raise ValueError("Falta la captura de DATA a T31.2")
    operatives = _operatives(taules, origen)
    finestres, mensuals, mesures, particio = llegir_mostra(taules[TAULA_05], taules[TAULA_06], taules[TAULA_08], referencia)

    progres("preparacio_lloguer")
    alternativa, lloguer = referencies_lloguer(
        font, mensuals, manifest["cobertura_retrospectiva_fixe"], manifest["cobertura_i_exclusions"]["fixe"], progres
    )
    imports = [f[f"{p}_error_eur"] for f in finestres for p in PARTIDES_AVALUACIO]
    imports.extend(v for parell in lloguer.values() for v in parell)
    imports.extend(_import(f[f"{p}_eur"] or None) for f in operatives.values() for p in PARTIDES_AVALUACIO)
    with localcontext() as decimal:
        decimal.prec = _precisio(imports)
        progres("aparellament_i_dependencia")
        detall, mostres, panells = errors_aparellats(finestres, particio, lloguer)
        distribucions = resum_errors(mostres, mesures)
        dependencia = resum_dependencia(panells)

        progres("calibratge_validacio_i_emissio")
        calibratge, validacio = calibratge_i_validacio(mostres, origen)
        emissio = emetre_incertesa(operatives, calibratge, origen)

    progres("preparacio_exportacio")
    noves = {
        TAULA_09: alternativa, TAULA_10: detall, TAULA_11: distribucions, TAULA_12: dependencia,
        TAULA_13: pd.DataFrame(calibratge.values()), TAULA_14: validacio, TAULA_15: emissio,
    }
    manifest.update(
        tasca="FIN-B06-T32", versio_export=4, sha256_ZIP_T312_original=empremta,
        sha256_csv_T312={nom: sha256(blob).hexdigest() for nom, (blob, _) in csvs.items()},
        sha256_codi_T32={nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in (
            "diagnostic_incertesa_financera.py", "incertesa_financera.py", "incertesa_predictiva.py",
            "avaluacio_fixe_financer.py", "avaluacio_financera.py", "conciliacio_lloguer.py",
            "diagnostic_previsio_financera.py", "exportacio_diagnostics.py",
        )},
        incertesa_T32=dict(
            horitzons_mensuals=list(range(1, HORITZO + 1)), horitzons_acumulats=[h for f, h in HORITZONS if f == "acumulada"],
            lloguer=dict(protocol=ALTERNATIU, mesos_consecutius=12, tall="origen_menys_dos_mesos",
                         reals="FIN-P08_admissibles", contracte_actual="fora_del_protocol"),
            signes=dict(error="prediccio_menys_real", ajust="real_menys_prediccio"),
            quantils=dict(metode="interpolacio_lineal", probabilitats=list(QUANTILS)),
            dependencia=dict(metode="covariancia_mostral_i_Pearson_sobre_finestres_disjuntes",
                              minim_finestres=MINIM_DEPENDENCIA),
            calibratge=dict(fase=DESENVOLUPAMENT, metodologia_base="DEC-051_i_DEC-052",
                            politica=POLITICA_INTERVALS, cohort="mateix_protocol_qualificacio_i_horitzo",
                            suport="origen_anterior_tall_nominal_R1_finestres_disjuntes_i_origens_unics",
                            metode="extrems_observats_en_el_suport", correccio_biaix=False),
            limitacions=[
                "FIN-P05/08 no acrediten la data d'admissibilitat efectiva dels reals per calibrar cobertura nominal.",
                "El Lloguer agregat i les cadències R1 no representen el motor contractual vigent.",
                "El calendari salarial inferit només aproxima l'emissió amb informació retributiva actual.",
                "Serveis reutilitza el motor R1 i els errors T31.2. El calibratge EXP-36 té un protocol propi.",
                "La validació temporal està inspeccionada i només se'n calcula cobertura observada.",
                "Els ajustos de protocols alternatius traslladats al punt operatiu són sensibilitats.",
            ],
        ),
    )
    progres("publicacio")
    manifest["temps_T32_segons_abans_publicacio"] = durades.copy()
    _publicar(destinacio, noves, manifest, csv_arxivats=csvs)
    progres(None)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for nom in ("t312", "moviments", "sortida"):
        parser.add_argument(f"--{nom}", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        destinacio = comprovar_destinacio_zip(args.sortida, ROOT)
        if destinacio.exists():
            raise FileExistsError
        manifest = _emetre(args.t312, args.moviments, destinacio)
    except FileExistsError:
        parser.exit(2, "Diagnòstic aturat. Trieu un ZIP de sortida nou.\n")
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError, BadZipFile, csv.Error) as error:
        parser.exit(2, f"Diagnòstic aturat. Reviseu el ZIP T31.2, el DATA original i la sortida ({type(error).__name__}).\n")
    print(f"ZIP privat {manifest['tasca']}. Mesos complets arxivats: {manifest['mesos_complets']}/{HORITZO}.")


if __name__ == "__main__":
    main()
