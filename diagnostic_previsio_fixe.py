"""Emissió local de Fixe amb els motors operatius de Lloguer i Serveis."""

import argparse
import csv
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

import pandas as pd

from configuracio_obligacions import clau_etiqueta, configurar_obligacions, data_iso, llegir_files_csv, mes_iso
from diagnostic_lloguer import _manifest_export, _projectar_export
from diagnostic_previsio_operativa import _read_invoices, _read_t09
from exportacio_diagnostics import comprovar_destinacio_zip, escriure_zip
from historic_lloguer import finestra_cobertura
from normalitzacio_moviments import preparar_moviments_economics
from previsio_fixe import CATEGORIES, _import, compondre_fixe
from previsio_lloguer import predir_lloguer
from previsio_serveis import CAMPS_MOVIMENTS, CompletesaMoviments, EvidenciaCorreccio, predir_serveis
from temporalitat_registre import ContradiccioTemporal, limit_captura, validar_cobertura, validar_dates_captura


ROOT = Path(__file__).resolve().parent
IMPORT_REGISTRE = re.compile(r"[+-]?[0-9]+(?:[.,][0-9]{1,2})?")
TAULES_CONTRAST = {
    "lloguer": {
        "LL-02_previsio_concepte": "concepte",
        "LL-03_totals_mensuals": None,
    },
    "serveis": {
        "OP-01_prediccions_servei": "servei",
        "OP-02_conjunt_mensual": None,
    },
}


def _llegir_moviments(contingut):
    with StringIO(contingut.decode("utf-8-sig"), newline="") as flux:
        for separador in (",", ";"):
            flux.seek(0)
            lector = csv.reader(flux, delimiter=separador, strict=True)
            try:
                capcalera = next(lector, [])
            except csv.Error:
                continue
            if CAMPS_MOVIMENTS <= set(capcalera):
                break
        else:
            raise ValueError("Cal la capçalera del registre original de DATA")
        if len(capcalera) != len(set(capcalera)):
            raise ValueError("Cal una capçalera sense duplicitats")
        files = [fila for fila in lector if fila]
        if any(len(fila) != len(capcalera) for fila in files):
            raise ValueError("Longitud incorrecta en una fila del registre")
        return pd.DataFrame(files, columns=capcalera)


def _moviments_serveis(registre):
    imports = registre["Import"].str.strip()
    admissibles = imports.str.fullmatch(IMPORT_REGISTRE) | imports.eq("")
    # El normalitzador de Serveis distingeix text invàlid de cel·la buida.
    imports = imports.where(admissibles, "import_invalid").str.replace(",", ".", regex=False)
    return registre.rename(columns={"disponible_des_de": "data_disponibilitat"}).assign(Import=imports)


def _inventari(moviments, configuracio, origen, captura, disponible):
    """Comprova la còpia sencera i descobreix categories visibles per a l'abast."""
    dates = preparar_moviments_economics(moviments[["Any", "Mes", "Dia"]])["data_registre_economic"]
    camps = {"disponible_des_de", "data_disponibilitat"} & set(moviments)
    if len(camps) > 1:
        raise ValueError("Cal una sola columna de disponibilitat individual")
    disponibilitats = (
        pd.to_datetime(moviments[next(iter(camps))], errors="coerce", format="mixed")
        if camps else pd.Series(pd.NaT, index=moviments.index)
    )
    any_ = pd.to_numeric(moviments["Any"], errors="coerce")
    mes = pd.to_numeric(moviments["Mes"], errors="coerce")
    mes_registre = (any_ * 12 + mes).where(mes.between(1, 12))
    limit = limit_captura(captura, disponible)
    if limit is not None:
        limit = pd.Timestamp(limit)
        # Any i mes vàlids encara poden provar una contradicció si el dia és invàlid.
        posterior = mes_registre.gt(limit.year * 12 + limit.month).any()
        validar_dates_captura(
            limit, registre_posterior=posterior or dates.gt(limit).any(),
            disponibilitat_posterior=disponibilitats.gt(limit).any(),
        )
    categories = [fila.categoria for fila in configuracio.visibles(origen) if clau_etiqueta(fila.tipus) == "fixe"]
    font_visible = disponible is None or disponible <= origen
    if font_visible:
        tall = pd.Timestamp(origen)
        admissibles = (
            (dates.isna() | dates.le(tall)) & ~mes_registre.gt(tall.year * 12 + tall.month).fillna(False)
            & (disponibilitats.isna() | (disponibilitats.le(tall) & (dates.isna() | disponibilitats.ge(dates))))
        )
        fixe = moviments["Tipus"].map(clau_etiqueta).eq("fixe")
        categories.extend(moviments.loc[fixe & admissibles, "Categoria"])
    return categories, font_visible


def _contrastar(categoria, contingut, taules, origen):
    resum = {"sha256_zip": sha256(contingut).hexdigest()}
    files = []
    with ZipFile(BytesIO(contingut)) as arxiu:
        manifest = json.loads(arxiu.read("manifest.json"))
        if categoria == "lloguer":
            origen_anterior, politica = manifest["origen"], manifest["politica_moviments"]
            if manifest["moneda"] != "EUR" or manifest["objectiu"] != "mes_previst_sortida_bancaria":
                raise ValueError("Referència de Lloguer incompatible")
            captura = data_iso(manifest.get("snapshot_moviments_data_captura"))
            disponible = data_iso(manifest.get("snapshot_moviments_disponible_des_de"))
            cobertura = manifest.get("cobertura_declarada", [None, None])[1]
            validar_cobertura(mes_iso(cobertura), limit_captura(captura, disponible))
        else:
            config = manifest["configuracio"]
            origen_anterior, politica = config["data_origen"], config["politica_completesa"]
        resum.update(origen=origen_anterior, politica=politica)
        if data_iso(origen_anterior) != origen or politica != "R1":
            return files, {**resum, "estat": "origen_o_politica_diferents"}
        camps = (["import_eur", "subtotal_conegut_eur"] if categoria == "lloguer"
                 else ["prediccio_eur", "import_parcial_conegut_eur"])
        for nom, dimensio in TAULES_CONTRAST[categoria].items():
            claus = ["mes_objectiu", "horitzo" if categoria == "lloguer" else "horitzo_meses"]
            if dimensio:
                claus.append(dimensio)
            anterior = pd.read_csv(BytesIO(arxiu.read(f"{nom}.csv")), dtype=str, keep_default_na=False)
            actual = taules[nom]
            alineades = []
            for taula in (anterior, actual):
                taula = taula.assign(mes_objectiu=pd.PeriodIndex(taula["mes_objectiu"], freq="M"),
                                     **{claus[1]: pd.to_numeric(taula[claus[1]])})
                if any(mes != pd.Period(origen, freq="M") + h or not 1 <= h <= 12
                       for mes, h in zip(taula["mes_objectiu"], taula[claus[1]])):
                    raise ValueError("Mes o horitzó incompatible al contrast")
                taula = taula.set_index(claus)
                if not taula.index.is_unique:
                    raise ValueError("Claus duplicades al contrast")
                alineades.append(taula)
            vell, nou = alineades
            for clau in vell.index.union(nou.index):
                for camp in camps[:1] if nom == "OP-01_prediccions_servei" else camps:
                    arxivat = _import(vell.at[clau, camp] or None) if clau in vell.index else None
                    vigent = _import(nou.at[clau, camp]) if clau in nou.index else None
                    delta = vigent - arxivat if vigent is not None and arxivat is not None else None
                    if clau not in vell.index or clau not in nou.index:
                        estat = "clau_no_compartida"
                    elif (arxivat is None) != (vigent is None):
                        estat = "disponibilitat_diferent"
                    elif delta is not None and abs(delta) >= Decimal("0.01"):
                        estat = "diferencia_material"
                    else:
                        estat = "coincident_a_centims"
                    files.append(dict(categoria=CATEGORIES[categoria], taula=nom, mes_objectiu=clau[0],
                                      horitzo=clau[1], serie=clau[2] if dimensio else "total", camp=camp,
                                      arxivat_eur=arxivat, actual_eur=vigent, diferencia_eur=delta, estat=estat))
    recompte = pd.Series([fila["estat"] for fila in files]).value_counts().to_dict()
    estat = "cal_revisio" if recompte.keys() - {"coincident_a_centims"} else "coincident"
    return files, {**resum, "estat": estat, "recompte": recompte}


def _emetre(args, destinacio):
    origen = data_iso(args.origen)
    if origen is None:
        raise ValueError("Cal un origen")
    fonts = {}

    def llegir(cami, nom):
        contingut = cami.read_bytes()
        fonts[nom] = sha256(contingut).hexdigest()
        return contingut

    registre = _llegir_moviments(llegir(args.moviments, "moviments"))
    obligacions = llegir(args.obligacions, "obligacions")
    with StringIO(obligacions.decode("utf-8-sig"), newline="") as flux:
        configuracio = configurar_obligacions(llegir_files_csv(flux), id_snapshot="obligacions_csv",
                                               data_snapshot=args.data_snapshot)
    dades = json.loads(llegir(args.disponibilitat, "disponibilitat")) if args.disponibilitat else {}
    if not isinstance(dades, dict) or dades.keys() - {
        "snapshot_data_captura", "snapshot_disponible_des_de", "completesa", "correccions",
    }:
        raise ValueError("Camps desconeguts al JSON de disponibilitat")
    captura = data_iso(dades.get("snapshot_data_captura"))
    disponible = data_iso(dades.get("snapshot_disponible_des_de"))
    limit = limit_captura(captura, disponible)
    cobertura = finestra_cobertura(args.cobertura_des_de, args.cobertura_fins)
    complet = CompletesaMoviments(**dades["completesa"]) if dades.get("completesa") is not None else None
    validar_cobertura(cobertura[1], limit)
    if complet is not None:
        validar_cobertura(mes_iso(complet.fins_mes), limit)
    categories, verificat = _inventari(registre, configuracio, origen, captura, disponible)
    mostra, exp36 = _read_t09(args.calibratge_t09) if args.calibratge_t09 else (None, None)
    if args.factures:
        fonts["factures"] = sha256(args.factures.read_bytes()).hexdigest()
    factures = _read_invoices(args.factures)
    if args.factures and fonts["factures"] != sha256(args.factures.read_bytes()).hexdigest():
        raise ValueError("El CSV de factures ha canviat durant la lectura")
    comuns = dict(origen=origen, horitzo=args.horitzo)
    lloguer = predir_lloguer(
        registre.rename(columns={"data_disponibilitat": "disponible_des_de"}), configuracio, **comuns,
        snapshot_moviments_data_captura=captura, snapshot_moviments_disponible_des_de=disponible,
        mesos_moviments_exclosos=args.excloure_mes, cobertura_des_de=args.cobertura_des_de,
        cobertura_fins=args.cobertura_fins, signe_sortida=args.signe_registre_lloguer,
    )
    serveis = predir_serveis(
        _moviments_serveis(registre), **comuns,
        snapshot_data_captura=captura, snapshot_disponible_des_de=disponible, completesa=complet,
        correccions=tuple(EvidenciaCorreccio(**fila) for fila in dades.get("correccions", [])),
        font_moviments="moviments_csv", mostra_t09=mostra, factures=factures,
        font_factures="factures_estructurades", mesos_exclosos=args.excloure_mes,
    )
    fixe = compondre_fixe(lloguer, serveis, categories_fixe=categories, inventari_verificat=verificat)
    taules = {
        "FXP-01_mensual": fixe.mensual, "FXP-02_acumulats": fixe.acumulats,
        "FXP-03_categories_no_cobertes": pd.DataFrame(
            [cat or "(categoria sense etiqueta)" for cat in fixe.categories_no_cobertes], columns=["categoria"]),
        **_projectar_export(lloguer),
        "OP-01_prediccions_servei": serveis.mensual, "OP-02_conjunt_mensual": serveis.conjunt,
        "OP-03_acumulats": serveis.acumulats, "OP-04_incertesa": serveis.intervals,
        "OP-05_cobertura": serveis.cobertura, "OP-06_fonts": serveis.fonts, "OP-07_correccions": serveis.correccions,
    }
    contrasts = {}
    files_contrast = []
    for categoria, cami in (("lloguer", args.referencia_lloguer), ("serveis", args.referencia_serveis)):
        if cami:
            files, contrasts[categoria] = _contrastar(categoria, cami.read_bytes(), taules, origen)
            files_contrast.extend(files)
    if files_contrast:
        taules["FXP-04_contrast_emissions"] = pd.DataFrame(files_contrast)
    manifest_lloguer = _manifest_export(lloguer.configuracio, fonts, None)
    codi = {**manifest_lloguer["sha256_codi"], **{
        nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in (
            "previsio_fixe.py", "diagnostic_previsio_fixe.py", "diagnostic_previsio_operativa.py",
            "previsio_serveis.py", "historic_pagaments.py", "prediccio_pagaments.py", "models_explicatius.py",
            "calibratge_operatiu_serveis.py", "incertesa_serveis.py", "incertesa_predictiva.py",
            "incertesa_pagaments.py", "conciliacio_economica.py", "normalitzacio.py",
        )
    }}
    manifest = {
        "tasca": "FIN-B06-T24", "versio_export": 1, "origen": origen.isoformat(), "horitzo": args.horitzo,
        "inventari_verificat": fixe.inventari_verificat,
        "n_categories_no_cobertes": len(fixe.categories_no_cobertes),
        "sha256_fonts": fonts, "sha256_codi": codi, "versions_entorn": manifest_lloguer["versions_entorn"],
        "lloguer": manifest_lloguer,
        "serveis": {"configuracio": serveis.configuracio, "sha256_exp36": exp36,
                    "completesa_declarada": {"fins_mes": complet.fins_mes,
                                            "disponible_des_de": complet.disponible_des_de,
                                            "mesos_exclosos": complet.mesos_exclosos} if complet else None},
        "contrast": contrasts,
    }
    # El ZIP es publica complet i amb creació exclusiva, fins i tot si hi ha dues emissions concurrents.
    with NamedTemporaryFile(dir=destinacio.parent, prefix=".fixe-", suffix=".zip", delete=False) as temporal:
        preparat = Path(temporal.name)
    try:
        escriure_zip(preparat, taules, manifest, reproduible=True)
        os.link(preparat, destinacio)
    finally:
        preparat.unlink(missing_ok=True)
    return fixe, contrasts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for nom in ("moviments", "obligacions", "sortida"):
        parser.add_argument(f"--{nom}", type=Path, required=True)
    for nom in ("disponibilitat", "calibratge-t09", "factures", "referencia-lloguer", "referencia-serveis"):
        parser.add_argument(f"--{nom}", type=Path)
    parser.add_argument("--origen", required=True)
    parser.add_argument("--data-snapshot", required=True, help="Data de captura de les obligacions")
    parser.add_argument("--horitzo", type=int, default=12)
    parser.add_argument("--signe-registre-lloguer", type=int, choices=(-1, 1), default=1)
    parser.add_argument("--cobertura-des-de")
    parser.add_argument("--cobertura-fins")
    parser.add_argument("--excloure-mes", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        destinacio = comprovar_destinacio_zip(args.sortida, ROOT)
        if destinacio.exists():
            raise FileExistsError("La destinació ja existeix")
        for mes in args.excloure_mes:
            if mes_iso(mes) is None:
                raise ValueError("Cal un mes d'exclusió")
        fixe, contrast = _emetre(args, destinacio)
    except ContradiccioTemporal as error:
        parser.exit(2, f"Diagnòstic aturat. Contradicció temporal: {error}.\n")
    except FileExistsError:
        parser.exit(2, "Diagnòstic aturat. Trieu un ZIP de sortida nou.\n")
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError, BadZipFile, csv.Error) as error:
        parser.exit(2, f"Diagnòstic aturat. Reviseu fitxers i paràmetres ({type(error).__name__}).\n")
    print(f"Fixe R1. Mesos complets: {fixe.mensual['estat'].eq('complet').sum()}/{len(fixe.mensual)}.")
    print(f"Categories sense motor: {len(fixe.categories_no_cobertes)}.")
    for categoria, resum in contrast.items():
        print(f"Contrast {CATEGORIES[categoria]}: {resum['estat']}.")


if __name__ == "__main__":
    main()
