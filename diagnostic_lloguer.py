"""Diagnòstic local de Lloguer. Només presenta recomptes i estats agregats."""

import argparse

from configuracio_obligacions import carregar_obligacions_csv, llegir_csv_local
from previsio_lloguer import predir_lloguer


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
    args = parser.parse_args(argv)
    try:
        configuracio = carregar_obligacions_csv(
            args.obligacions, id_snapshot=args.id_snapshot, data_snapshot=args.data_snapshot,
        )
        resultat = predir_lloguer(
            llegir_csv_local(args.moviments), configuracio, origen=args.origen, horitzo=args.horitzo,
            snapshot_moviments_disponible_des_de=args.moviments_disponibles_des_de,
            mesos_moviments_exclosos=args.excloure_mes, signe_sortida=args.signe_sortida,
        )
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
