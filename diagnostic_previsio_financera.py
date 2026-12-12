"""Diagnòstic privat de previsió i avaluació sobre els arxius i les fonts locals."""

import argparse
import csv
from datetime import date
from hashlib import sha256
from io import BytesIO
from decimal import Decimal, localcontext
import json
import os
from pathlib import Path
import platform
from tempfile import NamedTemporaryFile
from time import perf_counter
from types import SimpleNamespace
from zipfile import BadZipFile, ZipFile

import pandas as pd

from avaluacio_financera import PuntAvaluacio, avaluar_finances, punts_r1
from avaluacio_fixe_financer import CoberturaRetrospectivaFixe, reconstruir_fixe
from configuracio_obligacions import data_iso, mes_iso
from diagnostic_fixe import _alias
from diagnostic_ingressos import TAULA_ACUMULATS, TAULA_MENSUAL, _aptitud, detall_avaluacio_ingressos
from diagnostic_oci import TAULA_OP01, TAULA_OP02, detall_avaluacio_oci
from diagnostic_previsio_fixe import preparar_fixe_local
from exportacio_diagnostics import comprovar_destinacio_zip, escriure_zip
from historic_lloguer import finestra_cobertura
from previsio_financera import FINESTRES, HORITZO, FontRegistre, comparar_fonts, predir_finances
from previsio_fixe import _import
from previsio_ingressos import HIBRID, ConfiguracioRetributiva, llegir_canvis, llegir_configuracio_retributiva, precisio_suma
from previsio_serveis import BASELINES_SERVEIS, CompletesaMoviments, EvidenciaCorreccio
from temporalitat_registre import ContradiccioTemporal, validar_cobertura


ROOT = Path(__file__).resolve().parent
TAULA_01 = "FIN-P01_previsio_mensual"
TAULA_02 = "FIN-P02_acumulats"
TAULA_03 = "FIN-P03_cobertura_aptitud_i_fonts"
TAULA_04 = "FIN-P04_contrast_emissions"
TAULA_05 = "FIN-P05_avaluacio_aparellada"
TAULA_06 = "FIN-P06_mesures_i_cobertura_avaluacio"
TAULA_07 = "FIN-P07_ingressos_operatius"
TAULA_08 = "FIN-P08_traca_reconstruccio_fixe"
TASQUES = {"fixe": {"FIN-B06-T24", "FIN-B06-T24.3"}, "oci": {"FIN-B06-T27", "FIN-B06-T27.1"},
           "ingressos": {"FIN-B06-T29.2"}}
CLAUS_R1 = ("cobertura_r1_des_de", "cobertura_r1_fins", "excloure_mes_r1")


def _llegir_zip(cami, motor):
    contingut = cami.read_bytes()
    with ZipFile(BytesIO(contingut)) as arxiu:
        manifest = json.loads(arxiu.read("manifest.json"))
        if manifest["tasca"] not in TASQUES[motor]:
            raise ValueError(f"Tasca incompatible a la referència de {motor}")
        mensual, acumulats = {
            "fixe": ("FXP-01_mensual", "FXP-02_acumulats"),
            "oci": (TAULA_OP01, TAULA_OP02),
            "ingressos": (TAULA_MENSUAL, TAULA_ACUMULATS),
        }[motor]
        taules = [pd.read_csv(BytesIO(arxiu.read(f"{nom}.csv")), dtype=str, keep_default_na=False)
                  for nom in (mensual, acumulats)]
    return manifest, taules, sha256(contingut).hexdigest()


def _llegir_auxiliar(cami, manifest, nom, fonts):
    esperada = manifest["sha256_fonts"].get(nom)
    if cami is None:
        if esperada:
            raise ValueError(f"Falta la font original de {nom}")
        return None
    data = cami.read_bytes()
    empremta = sha256(data).hexdigest()
    if esperada is not None and esperada != empremta:
        raise ValueError(f"Empremta incompatible per a {nom}")
    fonts[nom] = empremta
    opcions = {"parse_float": str} if nom in {"canvis_retributius", "calendari_retributiu"} else {}
    return json.loads(data.decode("utf-8-sig"), **opcions)


def _contracte_arxiu(motor, manifest):
    if motor == "fixe":
        ll, sv = manifest["lloguer"], manifest["serveis"]["configuracio"]
        if (data_iso(ll["origen"]) != data_iso(sv["data_origen"]) or ll["horitzo"] != sv["horitzo_meses"]
                or ll["politica_moviments"] != sv["politica_completesa"]
                or ll["objectiu"] != "mes_previst_sortida_bancaria"):
            raise ValueError("Contracte intern de Fixe incompatible")
        return (ll["origen"], ll["horitzo"], ll["politica_moviments"], ll["moneda"],
                ll["snapshot_moviments_data_captura"], ll["snapshot_moviments_disponible_des_de"])
    p = manifest["parametres"]
    if motor == "oci":
        config = manifest["emissio_operativa"]
        if (config["origen"] != p["origen_operatiu"] or config["politica"] != manifest["politica"]
                or config["unitat"] != manifest["unitat"] or config["data_captura"] != p["data_captura"]
                or config["snapshot_disponible_des_de"] != p["snapshot_disponible_des_de"]):
            raise ValueError("Contracte intern d'Oci incompatible")
        origen, horitzo = config["origen"], config["horitzo"]
    else:
        origen, horitzo = p["origen"], HORITZO
    unitat = "EUR_ingressos_positius_net" if motor == "ingressos" else "EUR_sortides_positives_net"
    if manifest["unitat"] != unitat or manifest["font"] != "registre_original_DATA":
        raise ValueError("Signe o font declarada incompatible")
    for des_de, fins in (("cobertura_des_de", "cobertura_fins"), CLAUS_R1[:2]):
        rang = finestra_cobertura(p.get(des_de), p.get(fins))
        validar_cobertura(rang[1], data_iso(p["data_captura"]))
    return origen, horitzo, manifest["politica"], "EUR", p["data_captura"], p["snapshot_disponible_des_de"]


def _totals(taula):
    return taula.loc[taula.gra.eq("conjunt")] if "gra" in taula else taula


def _index_contrast(taula, motor, origen, *, acumulat):
    taula = _totals(taula)
    valors = {}
    mes_origen = pd.Period(origen, freq="M")
    for fila in taula.to_dict("records"):
        h = int(fila["horitzo"])
        if (data_iso(fila["origen"]) != origen or h in valors
                or h not in (FINESTRES if acumulat else range(1, HORITZO + 1))):
            raise ValueError("Origen o horitzó incompatible al contrast")
        camp_fi = ("mes_fi" if motor == "ingressos" else "mes_final") if acumulat else "mes_objectiu"
        if str(fila[camp_fi]) != str(mes_origen + h) or (
                acumulat and "mes_inici" in fila and str(fila["mes_inici"]) != str(mes_origen + 1)):
            raise ValueError("Finestra incompatible al contrast")
        if not acumulat and motor != "fixe" and str(fila["tall_nominal_r1"]) != str(mes_origen - 2):
            raise ValueError("Tall incompatible al contrast")
        if fila.get("politica", "R1") != "R1" or motor == "fixe" and (
                fila["moneda"], fila["politica"], fila["convencio_signe"]) != (
                "EUR", "R1", "sortides_positives"):
            raise ValueError("Unitat incompatible al contrast")
        camps = ("lloguer_eur", "serveis_eur", "import_eur") if motor == "fixe" else ("prediccio_eur",)
        camps = (*camps, "subtotal_conegut_eur")
        valors[h] = {camp: _import(fila[camp]) if fila[camp] != "" else None for camp in camps}
    if len(valors) != (len(FINESTRES) if acumulat else HORITZO):
        raise ValueError("Cobertura de l'horitzó incompatible al contrast")
    return valors


def _contrast(motor, taules_arxivades, originals, origen, origen_arxiu, comparacio, temporal):
    files = []
    if origen != origen_arxiu or not temporal:
        return [dict(motor=motor, estat="contracte_temporal_incompatible")]
    for acumulat, (arxivada, actual) in enumerate(zip(taules_arxivades, originals)):
        vell = _index_contrast(arxivada, motor, origen, acumulat=acumulat)
        nou = _index_contrast(actual, motor, origen, acumulat=acumulat)
        for h, punts in nou.items():
            for camp, import_actual in punts.items():
                import_arxiu = vell[h][camp]
                estat = ("coincident_exacte" if import_actual == import_arxiu else
                         "disponibilitat_diferent" if import_actual is None or import_arxiu is None else "import_diferent")
                files.append(dict(motor=motor, ambit="arxiu", finestra="acumulada" if acumulat else "mensual",
                                  horitzo=h, camp=camp, estat=estat, compatibilitat_font=comparacio["estat"],
                                  import_arxivat_eur=import_arxiu, import_nou_eur=import_actual))
    return files


def _verificar_acumulats(acumulats, actuals, origen):
    """Compara la suma exacta dels punts amb l'acumulació interna dels motors."""
    for motor, (_, taula) in zip(TASQUES, actuals):
        sumes_motor = _index_contrast(taula, motor, origen, acumulat=True)
        camp_total = "import_eur" if motor == "fixe" else "prediccio_eur"
        for fila in acumulats.to_dict("records"):
            valors = sumes_motor[fila["horitzo"]]
            for camp, fi in ((camp_total, "eur"), ("subtotal_conegut_eur", "conegut_eur")):
                suma = _import(fila[f"{motor}_{fi}"])
                if suma != valors[camp]:
                    yield dict(
                        motor=motor, ambit="acumulacio_de_punts", finestra="acumulada", horitzo=fila["horitzo"],
                        camp=camp, import_motor_eur=valors[camp], import_nou_eur=suma,
                        estat="disponibilitat_diferent" if suma is None or valors[camp] is None else "import_diferent",
                    )


def _llegir_t30(cami, arxius):
    contingut = cami.read_bytes()
    with ZipFile(BytesIO(contingut)) as arxiu:
        manifest = json.loads(arxiu.read("manifest.json"))
        if (manifest["tasca"] != "FIN-B06-T30" or manifest["politica"] != "R1" or manifest["moneda"] != "EUR"
                or manifest["horitzo"] != HORITZO or manifest["model_nomina"] != HIBRID
                or manifest["objectiu"] != "flux_net_mes_de_registre" or manifest["signe_error"] != "prediccio_menys_real"
                or manifest["sha256_ZIPs_referencia"] != {m: v[2] for m, v in arxius.items()}):
            raise ValueError("El ZIP T30 no correspon als arxius de referència")
        taules = {nom: pd.read_csv(BytesIO(arxiu.read(f"{nom}.csv")), dtype=str, keep_default_na=False)
                  for nom in (TAULA_01, TAULA_02, TAULA_04, TAULA_05, TAULA_06, TAULA_07)}
    return manifest, taules, sha256(contingut).hexdigest()


def _controls_emissio_t31(anteriors, actual, nomina, origen):
    controls = []
    for (nom, taula, calendari) in ((TAULA_01, actual.mensual, "mes_objectiu"),
                                  (TAULA_02, actual.acumulats, "mes_final")):
        vell = anteriors[nom].assign(horitzo=lambda f: f.horitzo.astype(int)).set_index("horitzo")
        nou = taula.set_index("horitzo")
        if (not vell.index.is_unique or not vell.index.equals(nou.index) or any(vell.origen.map(data_iso).ne(origen))
                or any(vell[calendari].ne(nou[calendari].astype(str)))
                or any(vell.politica.ne("R1") | vell.moneda.ne("EUR"))):
            raise ValueError("Claus operatives de T30 incompatibles")
        for component in ("lloguer", "serveis", "fixe", "oci", "despeses"):
            for h in nou.index:
                for camp in (f"{component}_eur", f"{component}_conegut_eur"):
                    v, n = _import(vell.at[h, camp] or None), _import(nou.at[h, camp])
                    if v != n:
                        raise ValueError("Les despeses reemeses difereixen de T30")
                    controls.append(dict(motor=component, ambit="emissio_t30", horitzo=h, camp=camp,
                                         finestra="mensual" if nom == TAULA_01 else "acumulada",
                                         estat="coincident_exacte", import_arxivat_eur=v, import_nou_eur=n))
    nomina_vella = anteriors[TAULA_07].loc[lambda f: f.categoria.eq("Nomina")]
    vella = nomina_vella.set_index("mes_objectiu")
    vigent = nomina.loc[nomina.categoria.eq("Nomina")].assign(mes_objectiu=lambda f: f.mes_objectiu.astype(str))
    vigent = vigent.set_index("mes_objectiu")
    if not vella.index.is_unique or not vella.index.equals(vigent.index) or not vigent.calendari_confirmat.notna().any():
        raise ValueError("Cal un calendari disponible i vigent per a la reemissió")
    for mes, fila in vigent.iterrows():
        h = int(fila.horitzo)
        for camp in ("ordinari_observat_eur", "ajust_acreditat_eur"):
            v, n = _import(vella.at[mes, camp] or None), _import(fila[camp])
            if v != n or n is None:
                raise ValueError("El nivell ordinari reemès difereix de T30")
            controls.append(dict(motor="nomina", ambit="emissio_t30", horitzo=h, camp=camp, finestra="mensual",
                                 estat="coincident_exacte", import_arxivat_eur=v, import_nou_eur=n))
        calendari = fila.calendari_confirmat
        if pd.notna(calendari):
            camps = ("paga_inferida_eur", "complement_inferit_eur")
            imports = [_import(fila[c]) for c in camps]
            if (calendari not in {"sense_addicional", "addicional"} or bool(any(imports)) != (calendari == "addicional")
                    or pd.notna(fila.mes_referencia_provisional)):
                raise ValueError("Calendari confirmat sense import o amb recurrència incompatible")
            for camp, import_nou in zip(camps, imports):
                import_arxivat = _import(vella.at[mes, camp] or None)
                controls.append(dict(motor="nomina", ambit="calendari_confirmat", horitzo=h, finestra="mensual",
                                     estat=calendari, mes_objectiu=mes, camp=camp, import_nou_eur=import_nou,
                                     import_arxivat_eur=import_arxivat))
    return controls


def _contrast_precisio_t30(anteriors, precisio):
    comparacions = anteriors[TAULA_04]
    if "import_motor_eur" not in comparacions:
        return []
    files = comparacions.loc[comparacions.ambit.eq("acumulacio_de_punts") & comparacions.motor.eq("ingressos")]
    originals = anteriors[TAULA_01].sort_values("horitzo", key=lambda serie: serie.astype(int))
    controls = []
    for fila in files.to_dict("records"):
        h = int(fila["horitzo"])
        camp = "ingressos_eur" if fila["camp"] == "prediccio_eur" else "ingressos_conegut_eur"
        mensuals = [_import(v or None) for v in originals[camp].iloc[:h]]
        arxivat, conjunt = (_import(fila[c] or None) for c in ("import_motor_eur", "import_nou_eur"))
        if arxivat is None or conjunt is None or any(v is None for v in mensuals):
            estat, delta = "diferencia_de_disponibilitat", None
        else:
            with localcontext() as ctx:
                ctx.prec = precisio_suma([*mensuals, arxivat, conjunt])
                delta = arxivat - conjunt
                exacte = sum(mensuals, Decimal(0))
                # Cada suma en el context anterior pot perdre com a màxim una ULP
                # a la magnitud de l'acumulat absolut. Inclou el cas de cancel·lació.
                escala = sum((v.copy_abs() for v in mensuals), Decimal(0)).adjusted()
                limit = Decimal(h).scaleb(escala - precisio + 1)
            estat = ("diferencia_de_precisio_decimal" if exacte == conjunt and delta.copy_abs() <= limit
                     else "diferencia_d_import_per_revisar")
        controls.append(dict(motor="ingressos", ambit="acumulacio_interna_t30", finestra="acumulada", horitzo=h,
                             camp=fila["camp"], import_motor_eur=arxivat, import_nou_eur=conjunt,
                             diferencia_eur=delta, estat=estat))
    return controls


def _punts_originals(taula, serie, referencia):
    mensuals = taula.loc[taula.finestra.eq("mensual")]
    for fila in mensuals.to_dict("records"):
        nivell = fila[f"{serie}_disponibilitat"]
        if nivell == "absent":
            continue
        origen, mes = data_iso(fila["origen"]), mes_iso(fila["mes_final"])
        comparable = fila[f"{serie}_abast_comparable"]
        if comparable not in {"True", "False"} or fila["mes_inici"] != str(mes) or (
                mes.ordinal - pd.Period(origen, freq="M").ordinal != int(fila["horitzo"])):
            raise ValueError("Claus o comparabilitat incompatibles a l'avaluació T30")
        yield PuntAvaluacio(origen, mes, pd.Period(origen, freq="M") - 2, referencia,
                            _import(fila[f"{serie}_prediccio_eur"] or None), _import(fila[f"{serie}_real_eur"] or None),
                            comparable == "True", nivell)


def _avaluar_t31(taules, font, referencia, rang_fixe, opt_fixe, config_serveis, *,
                 cobertura=None, arxivats=None, progres=None):
    ingressos, oci = (list(_punts_originals(taules[TAULA_05], serie, referencia)) for serie in ("ingressos", "oci"))
    claus = {(p.origen, p.mes) for p in (*ingressos, *oci)}
    if arxivats is not None and claus != {(o, m) for o, punts in arxivats.items() for m in punts}:
        raise ValueError("La traça de Serveis de T31 no cobreix les claus originals")
    lloguer, serveis, traca = reconstruir_fixe(font, claus, referencia, rang_lloguer=rang_fixe,
                                               opcions=opt_fixe, config_serveis=config_serveis, cobertura=cobertura,
                                               arxivats=arxivats, alias=(lambda c: _alias(bytes.fromhex(font.sha256), c))
                                               if cobertura else None, progres=progres)
    if progres:
        progres("aparellament")
    detall, mesures = avaluar_finances(ingressos=ingressos, oci=oci, lloguer=lloguer, serveis=serveis, referencia=referencia)
    claus_mesures = ["fase", "finestra", "horitzo", "serie", "disponibilitat"]
    velles = taules[TAULA_06].loc[lambda f: f.serie.isin({"ingressos", "oci"})].copy()
    velles["horitzo"] = velles["horitzo"].astype(int)
    velles = velles.set_index(claus_mesures)
    if not velles.index.is_unique:
        raise ValueError("Claus duplicades a les mesures de T30")
    for i, fila in mesures.loc[mesures.serie.isin({"ingressos", "oci"})].iterrows():
        arxivada = velles.loc[tuple(fila[k] for k in claus_mesures), :]
        for camp in ("puntuables", "amb_parella_ingressos_oci", "casos_amb_suport", "casos"):
            if int(arxivada[camp]) != fila[camp]:
                raise ValueError("La mostra original d'Ingressos i Oci difereix de T30")
        for camp in ("mae_eur", "rmse_eur", "biaix_eur"):
            mesures.at[i, camp] = _import(arxivada[camp] or None)
    limitacions = {
        "ingressos_oci": "punts_i_mesures_marginals_originals_T30",
        "lloguer": "proxy_R1_cadencies_observables_sense_obligacions_actuals",
        "serveis": "reconstruccio_motor_operatiu_R1_sortides_brutes_sense_importar_residuals",
        "balanc": "mateixes_claus_i_fases_particio_verificada_sense_interval",
        "calendari_retributiu": "reservat_a_emissio_operativa",
        "balanc_puntuables_acreditats": int(mesures.query("serie == 'balanc' and disponibilitat == 'acreditada'")
                                           .puntuables.sum()),
        "balanc_puntuables_proxy_R1": int(mesures.query("serie == 'balanc' and disponibilitat == 'proxy_R1'")
                                         .puntuables.sum()),
    }
    return detall, mesures, traca, limitacions


def _taules_avaluacio(emissions, oci, ingressos, font, canvis):
    p_oci, p_inc = (dict(m["parametres"]) for m in (oci, ingressos))
    referencia = data_iso(p_inc["referencia"])
    limitacions = {
        "fixe": "sense_emissions_historiques_aparellades_i_acreditades_de_lloguer_i_serveis",
        "ingressos_oci": "reconstruccio_R1_amb_metadades_originals",
        "balanc": "sense_casos_aparellats_de_tots_tres_motors",
    }
    if referencia != data_iso(p_oci["referencia"]):
        limitacions["ingressos_oci"] = "referencies_de_puntuacio_diferents"
        detall, resum = avaluar_finances(referencia=referencia)
        return detall, resum, limitacions
    params_oci = SimpleNamespace(**p_oci)
    p_inc["model_nomina"] = HIBRID
    detall_oci = detall_avaluacio_oci(emissions.font_oci, bytes.fromhex(font.sha256), params_oci)
    detall_inc = detall_avaluacio_ingressos(emissions.font_ingressos, SimpleNamespace(**p_inc), canvis)
    detall, resum = avaluar_finances(
        ingressos=punts_r1(detall_inc, font, referencia, cobertura_proxy=bool(p_inc["cobertura_r1_des_de"])),
        oci=punts_r1(detall_oci, font, referencia, cobertura_proxy=bool(p_oci["cobertura_r1_des_de"])),
        referencia=referencia,
    )
    return detall, resum, limitacions


def _publicar(destinacio, taules, manifest, *, csv_arxivats=None):
    with NamedTemporaryFile(dir=destinacio.parent, prefix=".finances-", suffix=".zip", delete=False) as fitxer:
        temporal = Path(fitxer.name)
    try:
        escriure_zip(temporal, taules, manifest, reproduible=True, csv_arxivats=csv_arxivats)
        os.link(temporal, destinacio)
    finally:
        temporal.unlink(missing_ok=True)


def _cobertura_t312(args, manifest, captura):
    declarada = data_iso(args.cobertura_fixada_el)
    if declarada is None or declarada < captura or declarada > date.today():
        raise ValueError("La declaració ha de portar la seva data efectiva, entre la captura i avui")
    rangs, exclosos = [], []
    for es_r1, rang, extres in ((False, args.cobertura_fixe_reals, args.excloure_fixe_real),
                                (True, args.cobertura_fixe_r1, args.excloure_fixe_r1)):
        buits = set(extres)
        if args.cobertura_fixe_comuna:
            claus = CLAUS_R1 if es_r1 else ("cobertura_des_de", "cobertura_fins", "excloure_mes")
            fonts = manifest["cobertura_i_exclusions"]
            inc, oci = (tuple(fonts[n].get(k) for k in claus) for n in ("ingressos", "oci"))
            if inc[:2] != oci[:2]:
                raise ValueError("Ingressos i Oci no tenen el mateix rang declarat")
            rang = inc[:2]
            buits.update(inc[2] or ())
            buits.update(oci[2] or ())
        inici, fi = finestra_cobertura(*rang)
        if inici is None:
            raise ValueError("Cal declarar els dos rangs de Fixe")
        validar_cobertura(fi, captura)
        rangs.append((inici, fi))
        buits = frozenset(mes_iso(m) for m in buits)
        if None in buits:
            raise ValueError("Cada exclusió requereix un mes")
        exclosos.append(buits)
    return CoberturaRetrospectivaFixe(*rangs, *exclosos), declarada


def _progres_t312():
    inici = anterior = perf_counter()
    fase, durades = None, {}

    def informar(nova, fets=None, total=None):
        nonlocal fase, anterior
        ara = perf_counter()
        if nova != fase:
            if fase is not None:
                durades[fase] = round(ara - anterior, 3)
                print(f"Fase {fase} completada en {ara - anterior:.2f} s.", flush=True)
            fase, anterior = nova, ara
            if nova is not None:
                print(f"Fase {nova}. Temps transcorregut {ara - inici:.2f} s.", flush=True)
        if fets is not None and (fets <= 3 or fets == total or fets % 5 == 0):
            eta = f" Restant orientatiu {(ara - anterior) / fets * (total - fets):.1f} s." if 3 <= fets < total else ""
            print(f"Orígens {fets}/{total}. Temps transcorregut {ara - inici:.2f} s.{eta}", flush=True)

    return informar, durades


def _emetre_t312(args, destinacio):
    progres, durades = _progres_t312()
    progres("validacio_fonts")
    contingut = args.t31.read_bytes()
    with ZipFile(BytesIO(contingut)) as arxiu:
        manifest = json.loads(arxiu.read("manifest.json"))
        if (manifest["tasca"] != "FIN-B06-T31" or manifest["versio_export"] != 2 or manifest["politica"] != "R1"
                or manifest["moneda"] != "EUR" or manifest["horitzo"] != HORITZO
                or manifest["signe_error"] != "prediccio_menys_real"):
            raise ValueError("Cal el ZIP original de T31 en EUR i política R1")
        taules = {nom: pd.read_csv(BytesIO(arxiu.read(f"{nom}.csv")), dtype=str, keep_default_na=False)
                  for nom in (TAULA_05, TAULA_06, TAULA_08)}
        emeses = {nom: (arxiu.read(f"{nom}.csv"), manifest["taules"][nom]["files"])
                  for nom in (TAULA_01, TAULA_02, TAULA_03, TAULA_04, TAULA_07)}
    font = FontRegistre.des_de_csv(args.moviments.read_bytes(), captura=manifest["captura"],
                                   disponible=manifest["snapshot_disponible_des_de"])
    if font.sha256 != manifest["sha256_fonts"]["moviments"] or font.captura is None:
        raise ValueError("Cal el DATA original de T31 amb la seva captura")
    ref = data_iso(manifest["referencia_puntuacio_ingressos"])
    if ref is None or ref != data_iso(manifest["referencia_puntuacio_oci"]):
        raise ValueError("Cal una mateixa referència de puntuació")
    cobertura, declarada = _cobertura_t312(args, manifest, font.captura)
    if args.disponibilitat and not manifest["sha256_fonts"].get("disponibilitat"):
        raise ValueError("Només es pot reutilitzar la disponibilitat original de T31")
    dades = _llegir_auxiliar(args.disponibilitat, manifest, "disponibilitat", {}) or {}
    fixe = manifest["cobertura_i_exclusions"]["fixe"]
    opts = dict(signe_registre_lloguer=fixe["signe_registre"], mesos_exclosos=fixe["exclusions"],
                complet=CompletesaMoviments(**dades["completesa"]) if dades.get("completesa") else None,
                correccions=tuple(EvidenciaCorreccio(**fila) for fila in dades.get("correccions", [])))
    arxivats = {}
    mensuals = {(p.origen, p.mes): p for p in _punts_originals(taules[TAULA_05], "serveis", ref)}
    for fila in taules[TAULA_08].loc[lambda f: f.serie.eq("serveis")].itertuples():
        origen, mes = data_iso(fila.origen), mes_iso(fila.mes_objectiu)
        punt = mensuals[origen, mes]
        import_arxivat = _import(fila.prediccio_eur or None)
        tall_efectiu = mes_iso(fila.darrer_mes_admes_serveis)
        per_mes = arxivats.setdefault(origen, {})
        if (mes in per_mes or punt.prediccio != import_arxivat or punt.tall != mes_iso(fila.tall_nominal_r1)
                or data_iso(fila.referencia_real) != ref or tall_efectiu is not None and tall_efectiu > punt.tall):
            raise ValueError("Traça retrospectiva de Serveis incompatible amb T31")
        per_mes[mes] = import_arxivat, tall_efectiu, fila.estat_punt
    progres("preparacio_fixe")
    detall, mesures, traca, limits = _avaluar_t31(
        taules, font, ref, (None, None), opts, dict(models=BASELINES_SERVEIS, politica_completesa="R1"),
        cobertura=cobertura, arxivats=arxivats, progres=progres,
    )
    progres("exportacio")
    manifest.update(tasca="FIN-B06-T31.2", versio_export=3, avaluacio=limits,
                    sha256_ZIP_T31_original=sha256(contingut).hexdigest(), temps_avaluacio_segons=durades.copy(),
                    cobertura_retrospectiva_fixe=dict(
                        declarada_el=declarada.isoformat(), qualificacio="proxy_R1",
                        font="rangs_comuns_confirmats" if args.cobertura_fixe_comuna else "rangs_explicits",
                        reals=list(map(str, cobertura.reals)), r1=list(map(str, cobertura.r1)),
                        exclusions_reals=sorted(map(str, cobertura.exclosos_reals)),
                        exclusions_r1=sorted(map(str, cobertura.exclosos_r1)),
                    ),
                    sha256_codi_avaluacio={nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in (
                        "diagnostic_previsio_financera.py", "avaluacio_fixe_financer.py", "avaluacio_financera.py",
                        "exportacio_diagnostics.py", "previsio_serveis.py", "conciliacio_lloguer.py")})
    _publicar(destinacio, {TAULA_05: detall, TAULA_06: mesures, TAULA_08: traca}, manifest, csv_arxivats=emeses)
    progres(None)
    return manifest


def _emetre(args, destinacio):
    arxius = {m: _llegir_zip(p, m) for m, p in zip(TASQUES, (args.t24, args.t27, args.t29))}
    original = _llegir_t30(args.t30, arxius) if args.t30 else None
    manifestos = {m: arxiu[0] for m, arxiu in arxius.items()}
    contractes = {m: _contracte_arxiu(m, v) for m, v in manifestos.items()}
    arxiu_fixe, arxiu_oci, arxiu_inc = manifestos.values()
    p_oci, p_inc = arxiu_oci["parametres"], arxiu_inc["parametres"]
    origen = data_iso(args.origen or (original[0]["origen"] if original else p_inc["origen"]))
    font = FontRegistre.des_de_csv(args.moviments.read_bytes(), captura=p_inc["data_captura"],
                                   disponible=p_inc["snapshot_disponible_des_de"])
    empremtes = {m: v["sha256_fonts"]["moviments"] for m, v in manifestos.items()}
    if empremtes["ingressos"] != font.sha256:
        raise ValueError("El registre compartit ha de correspondre a T29.2")
    altres = {
        m: FontRegistre.des_de_csv(cami.read_bytes(), captura=contractes[m][4],
                                 disponible=contractes[m][5])
        for m, cami in (("fixe", args.moviments_t24), ("oci", args.moviments_t27)) if cami is not None
    }
    fonts = {"moviments": font.sha256}
    comparacions = {
        m: comparar_fonts(font.sha256, empremta, font_a=font, font_b=altres.get(m))
        for m, empremta in empremtes.items()
    }
    compatibles = {"identitat_binaria", "equivalencia_semantica_acreditada"}
    # L'evidència posicional d'Oci continua lligada als bytes que va acreditar.
    if comparacions["oci"]["estat"] not in compatibles:
        raise ValueError("Cal verificar el registre d'Oci abans de reutilitzar la seva configuració")
    if (data_iso(p_oci["data_captura"]), data_iso(p_oci["snapshot_disponible_des_de"])) != (
            font.captura, font.disponible):
        raise ContradiccioTemporal("metadades_oci_i_ingressos_diferents")
    evidencia = _llegir_auxiliar(args.evidencia, arxiu_oci, "evidencia", fonts)
    canvis_raw = _llegir_auxiliar(args.canvis_retributius, arxiu_inc, "canvis_retributius", fonts)
    canvis = llegir_canvis(canvis_raw) if canvis_raw is not None else ()
    configuracio = ConfiguracioRetributiva()
    if args.calendari_retributiu is not None:
        configuracio = llegir_configuracio_retributiva(
            _llegir_auxiliar(args.calendari_retributiu, arxiu_inc, "calendari_retributiu", fonts))
    ll, sv = arxiu_fixe["lloguer"], arxiu_fixe["serveis"]["configuracio"]
    c_inici, c_final = ll["cobertura_declarada"]
    cobertura_fixe_verificada = (
        comparacions["fixe"]["estat"] in compatibles
        and data_iso(contractes["fixe"][4]) in (None, font.captura)
        and data_iso(contractes["fixe"][5]) == font.disponible
    )
    rang_fixe = (c_inici, c_final) if cobertura_fixe_verificada else (None, None)
    config, opt_fixe, fonts_fixe, exp36 = preparar_fixe_local(SimpleNamespace(
        obligacions=args.obligacions, data_snapshot=ll["data_snapshot"],
        disponibilitat=args.disponibilitat if cobertura_fixe_verificada else None,
        cobertura_des_de=rang_fixe[0], cobertura_fins=rang_fixe[1], calibratge_t09=args.calibratge_t09,
        factures=args.factures, signe_registre_lloguer=ll["signe_sortida"], excloure_mes=ll["mesos_moviments_exclosos"],
    ), captura_compartida=font.captura, disponible_compartit=font.disponible)
    for nom, empremta in arxiu_fixe["sha256_fonts"].items():
        if nom == "disponibilitat" and not cobertura_fixe_verificada:
            continue
        if nom != "moviments" and fonts_fixe.get(nom) != empremta:
            raise ValueError(f"Falta la font original de Fixe o té una altra empremta ({nom})")
    if arxiu_fixe["serveis"].get("sha256_exp36") not in (None, exp36):
        raise ValueError("Falta el calibratge de Serveis de l'emissió arxivada")
    fonts.update(fonts_fixe)
    if original:
        antiga = original[0]
        if (origen != data_iso(antiga["origen"]) or antiga["sha256_fonts"] != {
                k: v for k, v in fonts.items() if k != "calendari_retributiu"}
                or data_iso(antiga["captura"]) != font.captura
                or data_iso(antiga["snapshot_disponible_des_de"]) != font.disponible
                or antiga["referencia_puntuacio_ingressos"] != p_inc["referencia"]
                or antiga["referencia_puntuacio_oci"] != p_oci["referencia"]):
            raise ValueError("El ZIP original T30 exigeix el mateix origen i les mateixes fonts arxivades")
    opt_fixe.pop("captura")
    opt_fixe.pop("disponible")
    emissions = predir_finances(
        font, config, origen=origen, opcions_fixe=opt_fixe,
        opcions_oci={**{k: p_oci[k] for k in CLAUS_R1},
                     "anonimitzar_categories": p_oci["anonimitzar_categories"]},
        opcions_ingressos={k: p_inc[k] for k in CLAUS_R1},
        signe_oci=p_oci["signe_sortida"], signe_ingressos=p_inc["signe_ingres"],
        evidencia_oci=evidencia, canvis=canvis, configuracio_retributiva=configuracio,
    )
    fixe, oci, previa = emissions.fixe, emissions.oci, emissions.previsio
    actuals = ((fixe.mensual, fixe.acumulats), (oci.mensual, oci.acumulats),
               (emissions.ingressos, emissions.acumulats_ingressos))
    contrastos, controls = [], []
    for (m, (_, arxivades, _)), actual in zip(arxius.items(), actuals):
        orig, horitzo, politica, moneda, captura, disponible = contractes[m]
        temporal = (horitzo == HORITZO and politica == "R1" and moneda == "EUR"
                    and data_iso(captura) in (None, font.captura) and data_iso(disponible) == font.disponible)
        files = _contrast(m, arxivades, actual, origen, data_iso(orig), comparacions[m], temporal)
        contrastos.extend(files)
        contracte_acreditat = temporal and data_iso(orig) == origen and bool(captura)
        controls.append(dict(motor=m, ambit="arxiu", origen_arxiu=orig, politica_arxiu=politica,
                             horitzo_arxiu=horitzo, moneda_arxiu=moneda,
                             captura_arxiu=captura, disponible_arxiu=disponible,
                             metadades_temporals_coincidents=contracte_acreditat,
                             aptitud_contrast="contracte_verificat" if contracte_acreditat
                             and comparacions[m]["estat"] in compatibles else "comparacio_descriptiva",
                             files_import_coincident=sum(f["estat"] == "coincident_exacte" for f in files),
                             files_import_diferent=sum(f["estat"] != "coincident_exacte" for f in files),
                             **comparacions[m]))
    internes = list(_verificar_acumulats(previa.acumulats, actuals, origen))
    contrastos.extend(internes)
    taules_t31 = {}
    if original:
        if any(f["motor"] == "ingressos" for f in internes):
            raise ValueError("Els acumulats d'Ingressos no quadren amb els punts mensuals")
        anteriors = original[1]
        contrastos.extend(_controls_emissio_t31(anteriors, previa, emissions.ingressos, origen))
        contrastos.extend(_contrast_precisio_t30(anteriors, emissions.font_ingressos.precisio))
        detall, mesures, traca, limitacions = _avaluar_t31(anteriors, font, data_iso(p_inc["referencia"]),
                                                           finestra_cobertura(*rang_fixe), opt_fixe, sv)
        taules_t31[TAULA_08] = traca
    else:
        detall, mesures, limitacions = _taules_avaluacio(emissions, arxiu_oci, arxiu_inc, font, canvis)
    empremta = bytes.fromhex(font.sha256)
    mensual_inc = emissions.ingressos.loc[emissions.ingressos.gra.eq("categoria")].copy()
    mensual_inc["id_categoria"] = mensual_inc.pop("clau").map(lambda c: _alias(empremta, c))
    aptitud_inc = pd.DataFrame(_aptitud(emissions.context_ingressos, empremta, "emissio")).assign(motor="ingressos")
    abast_fixe = previa.abast
    no_cobertes = set(fixe.categories_no_cobertes) - set(abast_fixe.loc[abast_fixe.tipus.eq("fixe"), "categoria"])
    cobertura = pd.concat([
        pd.DataFrame(controls), abast_fixe.assign(ambit="inventari"),
        pd.DataFrame([dict(motor="fixe", ambit="inventari", categoria=c, estat="categoria_no_coberta")
                      for c in sorted(no_cobertes)]),
        pd.DataFrame([dict(motor="lloguer", ambit="cobertura", cobertura_inici=rang_fixe[0], cobertura_fi=rang_fixe[1],
                           tall=fixe.lloguer.configuracio["darrer_mes_admes"]),
                      dict(motor="fixe", ambit="aptitud", inventari_verificat=fixe.inventari_verificat)]),
        fixe.serveis.cobertura.assign(motor="serveis", ambit="cobertura"),
        oci.cobertura.assign(motor="oci", ambit="aptitud"), aptitud_inc.assign(ambit="aptitud"),
    ], ignore_index=True)
    taules = {TAULA_01: previa.mensual, TAULA_02: previa.acumulats, TAULA_03: cobertura,
              TAULA_04: pd.DataFrame(contrastos), TAULA_05: detall, TAULA_06: mesures, TAULA_07: mensual_inc, **taules_t31}
    moduls = set().union(*(m["sha256_codi"] for m in manifestos.values()))
    moduls.intersection_update(p.name for p in ROOT.glob("*.py"))
    moduls.update({"avaluacio_financera.py", "diagnostic_previsio_financera.py", "previsio_financera.py"})
    manifest = {
        "tasca": "FIN-B06-T31" if original else "FIN-B06-T30", "versio_export": 2 if original else 1,
        "origen": origen.isoformat(), "politica": "R1", "moneda": "EUR",
        "horitzo": HORITZO, "objectiu": "flux_net_mes_de_registre", "model_nomina": HIBRID,
        "signe_error": "prediccio_menys_real", "captura": font.captura.isoformat(),
        "snapshot_disponible_des_de": font.disponible.isoformat() if font.disponible else None,
        "reconstruccio_emissio": font.captura > origen,
        "sha256_fonts": fonts, "sha256_exp36": exp36, "sha256_DATA_arxius": empremtes,
        "sha256_ZIPs_referencia": {m: v[2] for m, v in arxius.items()},
        "sha256_codi": {nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in sorted(moduls)},
        "versions": {"python": platform.python_version(), "pandas": pd.__version__},
        "referencies": comparacions, "compatibilitat_arxius": controls,
        "abast_previsio": "font_compartida", "mesos_complets": int(previa.mensual.estat.eq("complet").sum()),
        "avaluacio": limitacions, "referencia_puntuacio_ingressos": p_inc["referencia"],
        "referencia_puntuacio_oci": p_oci["referencia"],
        "fases": {"desenvolupament_fins": "2026-02", "validacio_temporal_inspeccionada": ["2026-05", "2026-10"]},
        "cobertura_i_exclusions": {
            "fixe": {"rang_arxivat": [c_inici, c_final], "rang_aplicat": rang_fixe,
                     "evidencia_registre_reutilitzable": cobertura_fixe_verificada,
                     "exclusions": ll["mesos_moviments_exclosos"],
                     "signe_registre": ll["signe_sortida"], "captura_obligacions": ll["data_snapshot"],
                     "serveis_mesos_exclosos_arxiu": sv["mesos_exclosos"]},
            **{m: {k: v for k, v in p.items() if k.startswith(("cobertura", "excloure", "signe", "origen_"))}
               for m, p in (("oci", p_oci), ("ingressos", p_inc))},
        },
    }
    if original:
        manifest["sha256_ZIP_T30_original"] = original[2]
        manifest["sha256_codi"]["avaluacio_fixe_financer.py"] = sha256((ROOT / "avaluacio_fixe_financer.py").read_bytes()).hexdigest()
    _publicar(destinacio, taules, manifest)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for nom in ("moviments", "sortida"):
        parser.add_argument(f"--{nom}", type=Path, required=True)
    for nom in ("moviments-t24", "moviments-t27", "disponibilitat", "calibratge-t09", "factures",
                "evidencia", "canvis-retributius", "t30", "calendari-retributiu", "t24", "t27", "t29", "obligacions", "t31"):
        parser.add_argument(f"--{nom}", type=Path)
    parser.add_argument("--cobertura-fixe-comuna", action="store_true", help="Confirma per a Fixe els rangs d'Oci i Ingressos")
    parser.add_argument("--cobertura-fixe-reals", nargs=2, metavar=("INICI", "FI"))
    parser.add_argument("--cobertura-fixe-r1", nargs=2, metavar=("INICI", "FI"))
    parser.add_argument("--cobertura-fixada-el", help="Data efectiva de la declaració (AAAA-MM-DD)")
    parser.add_argument("--excloure-fixe-real", action="append", default=[])
    parser.add_argument("--excloure-fixe-r1", action="append", default=[])
    parser.add_argument("--origen", help="AAAA-MM-DD. Per defecte, es recupera de T29.2")
    args = parser.parse_args(argv)
    if args.t31:
        if any((args.t24, args.t27, args.t29, args.obligacions, args.t30, args.calendari_retributiu, args.origen,
                args.moviments_t24, args.moviments_t27, args.evidencia, args.canvis_retributius, args.factures,
                args.calibratge_t09)):
            parser.error("T31.2 reutilitza l'emissió original de T31")
        if not args.cobertura_fixada_el or (any((args.cobertura_fixe_reals, args.cobertura_fixe_r1))
                if args.cobertura_fixe_comuna else not all((args.cobertura_fixe_reals, args.cobertura_fixe_r1))):
            parser.error("Confirmeu els rangs comuns o declareu els dos rangs explícits de T31.2 i la data efectiva")
    elif any((args.cobertura_fixe_comuna, args.cobertura_fixe_reals, args.cobertura_fixe_r1, args.cobertura_fixada_el,
              args.excloure_fixe_real, args.excloure_fixe_r1)):
        parser.error("La declaració retrospectiva requereix --t31")
    elif not all((args.t24, args.t27, args.t29, args.obligacions)):
        parser.error("Calen --t24, --t27, --t29 i --obligacions per emetre T30/T31")
    elif bool(args.t30) != bool(args.calendari_retributiu):
        parser.error("T31 requereix el ZIP T30 original i la configuració retributiva privada")
    try:
        destinacio = comprovar_destinacio_zip(args.sortida, ROOT)
        if destinacio.exists():
            raise FileExistsError
        manifest = _emetre_t312(args, destinacio) if args.t31 else _emetre(args, destinacio)
    except ContradiccioTemporal as error:
        parser.exit(2, f"Diagnòstic aturat. Contradicció temporal: {error}.\n")
    except FileExistsError:
        parser.exit(2, "Diagnòstic aturat. Trieu un ZIP de sortida nou.\n")
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError, BadZipFile, csv.Error) as error:
        parser.exit(2, f"Diagnòstic aturat. Reviseu fitxers i paràmetres ({type(error).__name__}).\n")
    print(f"ZIP privat {manifest['tasca']}. Mesos complets: {manifest['mesos_complets']}/{HORITZO}.")
    for motor, estat in manifest["referencies"].items():
        print(f"Registre de {motor}: {estat['estat']}.")


if __name__ == "__main__":
    main()
