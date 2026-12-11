"""Diagnòstic local de Lloguer, amb exportació ZIP opcional."""

import argparse
from hashlib import sha256
from importlib.metadata import version
from io import StringIO
import json
from pathlib import Path
import platform
import zlib

import pandas as pd

from avaluacio_lloguer import ESQUEMES_AVALUACIO, ESCENARIS, avaluar_lloguer
from configuracio_obligacions import (
    clau_etiqueta, configurar_obligacions, data_iso, llegir_csv_local, llegir_files_csv, mes_iso,
)
from exportacio_diagnostics import comprovar_destinacio_zip, escriure_zip
from historic_lloguer import INTERVALS, SUPORT_FASE, SUPORT_IMPORT, ZERO
from previsio_lloguer import CONCEPTES_LLOGUER, predir_lloguer
from temporalitat_registre import ContradiccioTemporal


ROOT = Path(__file__).resolve().parent
VERSIO_EXPORT = 1
_CONCEPTES_CANONICS = {clau_etiqueta(concepte): concepte for concepte in CONCEPTES_LLOGUER}
_CAMPS_AGREGAT = [
    "import_eur", "subtotal_conegut_eur", "estat", "zero_estructural",
    "origen_import", "origens_import", "motius",
]
_CAMPS_EXTRES = ["extres_pendents", "abast_extraordinaris"]
_CODI_EXPORT = (
    "diagnostic_lloguer.py", "exportacio_diagnostics.py", "previsio_lloguer.py",
    "configuracio_obligacions.py", "conciliacio_lloguer.py", "normalitzacio_moviments.py",
    "temporalitat_registre.py",
)


def _llegir_font(cami, empremtes, font):
    if empremtes is None:
        return llegir_csv_local(cami)
    contingut = Path(cami).read_bytes()
    empremtes[font] = sha256(contingut).hexdigest()
    with StringIO(contingut.decode("utf-8-sig"), newline="") as fitxer:
        return llegir_files_csv(fitxer)


def _alias(mapa, prefix, valor):
    return mapa.setdefault(valor, f"{prefix}-{len(mapa) + 1:04d}") if valor else ""


def _projectar_export(resultat, avaluacio=None):
    obligacions, carrecs, files, conceptes = {}, {}, {}, {}

    def alias_concepte(valor):
        return _CONCEPTES_CANONICS.get(clau_etiqueta(valor)) or _alias(conceptes, "concepte", valor)

    def alias_carrec(valor):
        return _alias(carrecs, "carrec", valor)

    calendari = resultat.carrecs[
        ["id_obligacio", "concepte", "id_carrec", "mes_objectiu", "mes_base", "naturalesa",
         "import_eur", "estat", "origen_import", "motiu", "id_versio", "id_excepcio",
         "estat_venciment", "vigent_des_de", "disponible_des_de", "import_programat_eur", "aplicat_registre_eur"]
    ].assign(
        id_obligacio=lambda taula: taula["id_obligacio"].map(lambda valor: _alias(obligacions, "obligacio", valor)),
        concepte=lambda taula: taula["concepte"].map(alias_concepte),
        id_carrec=lambda taula: taula["id_carrec"].map(alias_carrec),
        id_versio=lambda taula: taula["id_versio"].map(lambda valor: _alias(files, "versio", valor)),
        id_excepcio=lambda taula: taula["id_excepcio"].map(lambda valor: _alias(files, "versio", valor)),
    )
    mensual = resultat.mensual[["horitzo", "mes_objectiu", "concepte", *_CAMPS_AGREGAT]].assign(
        concepte=lambda taula: taula["concepte"].map(alias_concepte),
    )
    conjunt = resultat.conjunt[["horitzo", "mes_objectiu", *_CAMPS_AGREGAT, *_CAMPS_EXTRES]].assign(
        extres_pendents=lambda taula: taula["extres_pendents"].map(lambda ids: tuple(map(alias_carrec, ids))),
    )
    acumulats = resultat.acumulats[["horitzo", "mes_inici", "mes_final", *_CAMPS_AGREGAT, *_CAMPS_EXTRES]].assign(
        extres_pendents=lambda taula: taula["extres_pendents"].map(lambda ids: tuple(map(alias_carrec, ids))),
    )
    conciliacio = resultat.conciliacio[
        ["concepte", "data_registre", "import_signat_eur", "naturalesa", "estat", "motiu",
         "obligacions_candidates", "carrecs_candidats", "id_carrec", "mes_previst", "desplacament_mesos", "aplicat_eur"]
    ].assign(
        concepte=lambda taula: taula["concepte"].map(alias_concepte),
        data_registre=lambda taula: taula["data_registre"].map(
            lambda data: data.strftime("%Y-%m") if pd.notna(data) else None,
        ),
        import_signat_eur=lambda taula: taula["import_signat_eur"].where(taula["estat"] != "exclos", None),
        obligacions_candidates=lambda taula: taula["obligacions_candidates"].map(
            lambda ids: tuple(_alias(obligacions, "obligacio", ident) for ident in ids),
        ),
        carrecs_candidats=lambda taula: taula["carrecs_candidats"].map(lambda ids: tuple(map(alias_carrec, ids))),
        id_carrec=lambda taula: taula["id_carrec"].map(alias_carrec),
        desplacament_mesos=lambda taula: taula["desplacament_mesos"].astype("Int64"),
    ).rename(columns={"data_registre": "mes_registre"})
    conciliacio.insert(0, "alias_moviment", [f"moviment-{i:04d}" for i in range(1, len(conciliacio) + 1)])
    incidencies = (
        conciliacio[["estat", "motiu"]].assign(motiu=lambda taula: taula["motiu"].replace("", "sense_incidencia"))
        .groupby(["estat", "motiu"], sort=True).size().reset_index(name="files")
    )
    if resultat.historic is not None:
        calendari = calendari.assign(
            origen_calendari=resultat.carrecs["origen_calendari"], model_import=resultat.carrecs["model_import"],
        )
        for taula, original in ((mensual, resultat.mensual), (conjunt, resultat.conjunt), (acumulats, resultat.acumulats)):
            taula["origens_calendari"] = original["origens_calendari"]
    for taula in (mensual, conjunt, acumulats, conciliacio):
        for camp in ("origens_import", "origens_calendari", "motius", "extres_pendents",
                     "obligacions_candidates", "carrecs_candidats"):
            if camp in taula:
                taula[camp] = taula[camp].map(json.dumps)
    taules = dict(zip(
        ("LL-01_calendari_carrecs", "LL-02_previsio_concepte", "LL-03_totals_mensuals",
         "LL-04_acumulats", "LL-05_conciliacio", "LL-06_incidencies_conciliacio"),
        (calendari, mensual, conjunt, acumulats, conciliacio, incidencies),
    ))
    if resultat.historic is not None:
        taules.update(_taules_estimacio(resultat, avaluacio, files, carrecs))
    return taules


def _taules_estimacio(resultat, avaluacio, versions, carrecs):
    historic = resultat.historic
    cohort = {
        (concepte, mes) for concepte, intervals in INTERVALS.items()
        for interval in intervals for mes, _ in historic.regim(concepte, interval).rebuts
    }
    mensual = pd.DataFrame((
        {
            "concepte": concepte, "mes": mes, "files": fila.files, "import_signat_observat_eur": fila.import_signat,
            "sortida_neta_acreditada_eur": fila.sortida_neta, "cobertura": fila.estat_cobertura,
            "aptitud": historic.aptitud(concepte, fila), "apte_cohort_detectada": (concepte, mes) in cohort,
        }
        for (concepte, mes), fila in historic.mesos.items()
    ), columns=("concepte", "mes", "files", "import_signat_observat_eur", "sortida_neta_acreditada_eur",
                "cobertura", "aptitud", "apte_cohort_detectada"))
    moviments = pd.DataFrame(historic.moviments, columns=(
        "concepte", "mes_registre", "import_signat_eur", "estat_aptitud", "motiu",
    ))
    cicles = pd.DataFrame((
        {
            "concepte": concepte, "any": cicle.any, "estat": cicle.estat, "regim_observat": cicle.regim,
            "interval": cicle.interval, "fase_mes": cicle.fase + 1 if cicle.fase is not None else None,
            "n_rebuts_candidats": len(cicle.rebuts), "cobertura_acreditada": cicle.cobertura_acreditada,
            "total_ordinari_eur": sum(cicle.rebuts.values(), ZERO) if cicle.estat == "observat_complet" else None,
            "fraccions_observades_eur": json.dumps({str(mes): str(valor) for mes, valor in cicle.rebuts.items()}),
            "motiu": cicle.motiu,
        }
        for concepte, grup in historic.cicles.items() for cicle in grup
    ), columns=("concepte", "any", "estat", "regim_observat", "interval", "fase_mes", "n_rebuts_candidats",
                "cobertura_acreditada", "total_ordinari_eur", "fraccions_observades_eur", "motiu"))
    fases = resultat.fases.assign(id_versio=lambda t: t["id_versio"].map(lambda x: _alias(versions, "versio", x)))
    candidats = resultat.candidats.assign(
        id_versio=lambda t: t["id_versio"].map(lambda x: _alias(versions, "versio", x)),
        id_carrec=lambda t: t["id_carrec"].map(lambda x: _alias(carrecs, "carrec", x)),
    )
    avaluacio = avaluacio or {nom: pd.DataFrame(columns=camps) for nom, camps in ESQUEMES_AVALUACIO.items()}
    detall = avaluacio["LL-12_avaluacio_mensual"]
    cobertura = []
    for ambit, taula, camp, model in (
        ("historic", mensual, "cobertura", ""),
        ("historic_aptitud", moviments, "estat_aptitud", ""),
        ("fase", fases, "motiu", ""),
        ("emissio", resultat.mensual.loc[resultat.mensual["concepte"].isin(INTERVALS)].assign(
            motiu=lambda t: t["motius"].map("|".join)
        ), "motiu", ""),
        ("avaluacio_prediccio", detall, "motiu_prediccio", "model"),
        ("avaluacio_real", detall, "motiu_real", "model"),
        ("avaluacio_ocurrencia_real", detall, "motiu_ocurrencia_real", "model"),
    ):
        claus = ["concepte", *([model] if model else []), camp]
        for clau, n in taula.groupby(claus, dropna=False, sort=True).size().items():
            cobertura.append({
                "ambit": ambit, "concepte": clau[0], "model": clau[1] if model else "",
                "estat_o_motiu": clau[-1] or "sense_incidencia", "files": n,
            })
    return {
        "LL-07_historic_mensual": mensual,
        "LL-08_moviments_predictius": moviments,
        "LL-09_cicles_regims": cicles,
        "LL-10_periodicitat_fase": fases,
        "LL-11_candidats_import": candidats,
        **avaluacio,
        "LL-16_causes_cobertura": pd.DataFrame(
            cobertura, columns=("ambit", "concepte", "model", "estat_o_motiu", "files"),
        ),
    }


def _manifest_export(configuracio, empremtes, parametres_avaluacio):
    captura = configuracio["data_snapshot"].isoformat()
    snapshot = sha256(f"{empremtes['obligacions']}:{captura}".encode("ascii")).hexdigest()
    estimar = configuracio["estimar"]
    codi = (*_CODI_EXPORT, "historic_lloguer.py", "avaluacio_lloguer.py") if estimar else _CODI_EXPORT
    manifest = {
        "tasca": "FIN-B06-T19.2a",
        "origen": configuracio["origen"].isoformat(),
        "horitzo": configuracio["horitzo"],
        "politica_moviments": configuracio["politica_moviments"],
        "darrer_mes_admes": str(configuracio["darrer_mes_admes"]),
        "id_snapshot": f"snapshot-{snapshot}",
        "data_snapshot": captura,
        "versio_esquema": configuracio["versio_esquema"],
        "versio_export": VERSIO_EXPORT,
        "signe_sortida": configuracio["signe_sortida"],
        "moneda": configuracio["moneda"],
        "objectiu": configuracio["objectiu"],
        "mesos_moviments_exclosos": sorted({mes.strip() for mes in configuracio["mesos_moviments_exclosos"] if mes.strip()}),
        "snapshot_moviments_disponible_des_de": configuracio["snapshot_moviments_disponible_des_de"].isoformat()
        if configuracio["snapshot_moviments_disponible_des_de"] else None,
        "snapshot_moviments_data_captura": configuracio["snapshot_moviments_data_captura"].isoformat()
        if configuracio["snapshot_moviments_data_captura"] else None,
        "estat_font_moviments": configuracio["estat_font_moviments"],
        "sha256_fonts": empremtes,
        "sha256_codi": {nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in codi},
        "versions_entorn": {
            "python": platform.python_version(), "pandas": pd.__version__, "numpy": version("numpy"),
            "zlib": zlib.ZLIB_RUNTIME_VERSION, "sistema": platform.system(),
        },
    }
    if estimar:
        manifest.update(
            tasca="FIN-B06-T20", versio_export=2, mode="estimacions", model_emissio=configuracio["model_import"],
            cobertura_declarada=[str(mes) if mes is not None else None for mes in configuracio["cobertura_declarada"]],
            minims_cicles_fase=SUPORT_FASE, minims_mostra_import=SUPORT_IMPORT, avaluacio=parametres_avaluacio,
        )
    return manifest


def _parametres_avaluacio(args):
    if not any((args.avaluar_des_de, args.avaluar_fins, args.data_avaluacio, args.avaluacio_retrospectiva)):
        return None
    inici, final = mes_iso(args.avaluar_des_de), mes_iso(args.avaluar_fins)
    data_avaluacio = data_iso(args.data_avaluacio)
    if args.mode != "estimacions" or inici is None or final is None or inici > final or data_avaluacio is None:
        raise ValueError("calen mode estimacions, dates d'origen i data d'avaluació")
    return {
        "origens": [f"{mes}-01" for mes in pd.period_range(inici, final, freq="M")],
        "data_avaluacio": data_avaluacio.isoformat(),
        "escenari": ESCENARIS[int(args.avaluacio_retrospectiva)],
        "referencia_periodicitat": args.origen if args.avaluacio_retrospectiva else None,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--obligacions", required=True, help="CSV local de la configuració")
    parser.add_argument("--moviments", required=True, help="CSV local del registre")
    parser.add_argument("--id-snapshot", required=True)
    parser.add_argument("--data-snapshot", required=True, help="YYYY-MM-DD, data de captura de la configuració")
    parser.add_argument("--origen", required=True, help="YYYY-MM-DD")
    parser.add_argument("--horitzo", type=int, default=12)
    parser.add_argument("--signe-sortida", type=int, choices=(-1, 1), default=1)
    parser.add_argument("--moviments-disponibles-des-de", help="YYYY-MM-DD, si la data es pot acreditar")
    parser.add_argument("--data-captura-moviments", help="YYYY-MM-DD, data de captura del CSV de DATA")
    parser.add_argument("--excloure-mes", action="append", default=[], metavar="YYYY-MM")
    parser.add_argument("--sortida", type=Path, help="ZIP amb el detall minimitzat, fora del repositori")
    parser.add_argument("--mode", choices=("contractual", "estimacions"), default="contractual")
    parser.add_argument("--cobertura-des-de", help="Primer mes acreditat del registre, YYYY-MM")
    parser.add_argument("--cobertura-fins", help="Últim mes acreditat del registre, YYYY-MM")
    parser.add_argument("--avaluar-des-de", help="Primer mes d'origen rolling, YYYY-MM")
    parser.add_argument("--avaluar-fins", help="Últim mes d'origen rolling, YYYY-MM")
    parser.add_argument("--data-avaluacio", help="Data de disponibilitat del real per aplicar R1, YYYY-MM-DD")
    parser.add_argument("--avaluacio-retrospectiva", action="store_true", help="Hipòtesi amb la periodicitat actual")
    args = parser.parse_args(argv)
    try:
        parametres_avaluacio = _parametres_avaluacio(args)
        destinacio = comprovar_destinacio_zip(args.sortida, ROOT) if args.sortida is not None else None
        if destinacio is not None and destinacio in {Path(args.obligacions).resolve(), Path(args.moviments).resolve()}:
            raise ValueError("La sortida ha de ser diferent de les fonts")
        empremtes = {} if destinacio is not None else None
        configuracio = configurar_obligacions(
            _llegir_font(args.obligacions, empremtes, "obligacions"),
            id_snapshot=args.id_snapshot, data_snapshot=args.data_snapshot,
        )
        moviments = _llegir_font(args.moviments, empremtes, "moviments")
        comuns = dict(
            horitzo=args.horitzo, cobertura_des_de=args.cobertura_des_de, cobertura_fins=args.cobertura_fins,
            snapshot_moviments_disponible_des_de=args.moviments_disponibles_des_de,
            snapshot_moviments_data_captura=args.data_captura_moviments,
            mesos_moviments_exclosos=args.excloure_mes, signe_sortida=args.signe_sortida,
        )
        resultat = predir_lloguer(
            moviments, configuracio, origen=args.origen, estimar=args.mode == "estimacions", **comuns,
        )
        avaluacio = avaluar_lloguer(
            moviments, configuracio, **parametres_avaluacio, **comuns,
        ) if parametres_avaluacio is not None else None
        export = _projectar_export(resultat, avaluacio) if destinacio is not None or resultat.historic is not None else {}
        if destinacio is not None:
            escriure_zip(destinacio, export, _manifest_export(resultat.configuracio, empremtes, parametres_avaluacio),
                         reproduible=True)
    except ContradiccioTemporal as error:
        parser.exit(2, f"Diagnòstic aturat. Contradicció temporal: {error}.\n")
    except (ValueError, OSError) as error:
        # Els errors de calendari poden incloure identificadors privats.
        parser.exit(2, f"Diagnòstic aturat. Reviseu els CSV i els paràmetres ({type(error).__name__}).\n")
    taules = (
        ("LL-01", "Línies del calendari mensual", resultat.carrecs, "estat"),
        ("LL-02", "Previsió per concepte", resultat.mensual, "estat"),
        ("LL-03", "Total mensual", resultat.conjunt, "estat"),
        ("LL-04", "Acumulats", resultat.acumulats, "estat"),
        ("LL-05", "Conciliació amb el registre", resultat.conciliacio, "estat"),
        ("LL-06", "Motius de conciliació", resultat.conciliacio, "motiu"),
    )
    print(f"R1. Darrer mes admissible: {resultat.configuracio['darrer_mes_admes']}")
    for identificador, titol, taula, camp in taules:
        print(f"\n{identificador} — {titol}")
        recompte = taula[camp].replace("", "sense_incidencia").value_counts().sort_index()
        if recompte.empty:
            print("Cap fila")
        else:
            print(recompte.to_string())
    if args.mode == "estimacions":
        for nom, taula in list(export.items())[6:]:
            print(f"{nom}: {len(taula)} files")


if __name__ == "__main__":
    main()
