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

from configuracio_obligacions import clau_etiqueta, configurar_obligacions, llegir_csv_local, llegir_files_csv
from exportacio_diagnostics import comprovar_destinacio_zip, escriure_zip
from previsio_lloguer import CONCEPTES_LLOGUER, predir_lloguer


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


def _projectar_export(resultat):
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
    for taula in (mensual, conjunt, acumulats, conciliacio):
        for camp in ("origens_import", "motius", "extres_pendents", "obligacions_candidates", "carrecs_candidats"):
            if camp in taula:
                taula[camp] = taula[camp].map(json.dumps)
    return dict(zip(
        ("LL-01_calendari_carrecs", "LL-02_previsio_concepte", "LL-03_totals_mensuals",
         "LL-04_acumulats", "LL-05_conciliacio", "LL-06_incidencies_conciliacio"),
        (calendari, mensual, conjunt, acumulats, conciliacio, incidencies),
    ))


def _manifest_export(configuracio, empremtes):
    captura = configuracio["data_snapshot"].isoformat()
    snapshot = sha256(f"{empremtes['obligacions']}:{captura}".encode("ascii")).hexdigest()
    return {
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
        "sha256_fonts": empremtes,
        "sha256_codi": {nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in _CODI_EXPORT},
        "versions_entorn": {
            "python": platform.python_version(), "pandas": pd.__version__, "numpy": version("numpy"),
            "zlib": zlib.ZLIB_RUNTIME_VERSION, "sistema": platform.system(),
        },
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
    parser.add_argument("--excloure-mes", action="append", default=[], metavar="YYYY-MM")
    parser.add_argument("--sortida", type=Path, help="ZIP amb el detall minimitzat, fora del repositori")
    args = parser.parse_args(argv)
    try:
        destinacio = comprovar_destinacio_zip(args.sortida, ROOT) if args.sortida is not None else None
        if destinacio is not None and destinacio in {Path(args.obligacions).resolve(), Path(args.moviments).resolve()}:
            raise ValueError("La sortida ha de ser diferent de les fonts")
        empremtes = {} if destinacio is not None else None
        configuracio = configurar_obligacions(
            _llegir_font(args.obligacions, empremtes, "obligacions"),
            id_snapshot=args.id_snapshot, data_snapshot=args.data_snapshot,
        )
        resultat = predir_lloguer(
            _llegir_font(args.moviments, empremtes, "moviments"), configuracio, origen=args.origen, horitzo=args.horitzo,
            snapshot_moviments_disponible_des_de=args.moviments_disponibles_des_de,
            mesos_moviments_exclosos=args.excloure_mes, signe_sortida=args.signe_sortida,
        )
        if destinacio is not None:
            escriure_zip(destinacio, _projectar_export(resultat), _manifest_export(resultat.configuracio, empremtes),
                         reproduible=True)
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


if __name__ == "__main__":
    main()
