"""CLI offline. Executeu amb python -m app_next.validation.compare_exports."""
import argparse
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from .comparison import compare
from app_next.data.csv_imports import DELIMITERS, SCHEMAS
from .csv_sources import load_source


def _format_override(value):
    parts = value.split(":")
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("format esperat FONT:SEPARADOR:DECIMAL")
    source, separator, decimal = parts
    if source not in SCHEMAS or separator not in DELIMITERS or decimal not in {".", ",", "auto"}:
        raise argparse.ArgumentTypeError("font o format desconeguts")
    return source, (DELIMITERS[separator], None if decimal == "auto" else decimal)


def main(argv=None):
    cli = argparse.ArgumentParser(description="Compara DATA, bf i af locals amb app_next.")
    cli.add_argument("--data", required=True, help="Ruta local explícita a DATA.csv")
    cli.add_argument("--bf")
    cli.add_argument("--af")
    cli.add_argument("--limits")
    cli.add_argument("--last-row")
    cli.add_argument("--date", type=date.fromisoformat, help="Data efectiva YYYY-MM-DD de Europe/Madrid")
    cli.add_argument("--format", type=_format_override, action="append", default=[],
                     help="FONT:SEPARADOR:DECIMAL. Separador , ; tab auto. Decimal . , auto. Repetible.")
    cli.add_argument("--null-category-token", help="Marcador explícit de categoria nul·la, p. ex. <NULL>")
    cli.add_argument("--accounting-dash-zero", action="store_true", help="Interpreta el guió comptable com a zero")
    cli.add_argument("--tolerance", default="1e-8", help="Tolerància numèrica absoluta")
    cli.add_argument("--output", help="Fitxer JSON nou fora del repositori. Per defecte, sortida estàndard.")
    args = cli.parse_args(argv)
    paths = dict(zip(SCHEMAS, [args.data, args.bf, args.af, args.limits, args.last_row]))
    formats = dict(args.format)
    try:
        if len(formats) != len(args.format) or any(not paths[name] for name in formats):
            raise ValueError("Cada --format ha de correspondre a una única font proporcionada")
        if args.null_category_token == "":
            raise ValueError("El marcador de categoria nul·la ha de ser diferent del buit literal")
        if any(str(path).startswith(("\\\\", "//")) for path in [*paths.values(), args.output] if path):
            raise ValueError("Indiqueu rutes locals, sense camins de xarxa UNC")
        output = Path(args.output).resolve() if args.output else None
        if output and output.is_relative_to(Path(__file__).resolve().parents[2]):
            raise ValueError("L'informe s'ha de desar fora del repositori")
        if output and output.exists():
            raise ValueError("L'informe requereix un fitxer nou")
        sources = {}
        for name, path in paths.items():
            if path:
                delimiter, decimal = formats.get(name, (None, None))
                sources[name] = load_source(path, name, delimiter=delimiter, decimal=decimal,
                                            null_category_token=args.null_category_token,
                                            accounting_dash_zero=args.accounting_dash_zero)
        effective = args.date or datetime.now(ZoneInfo("Europe/Madrid")).date()
        report = compare(sources, today=effective, tolerance=Decimal(args.tolerance))
        report["seccions"]["A"]["configuracio"] = {
            "data_explicita": args.date is not None, "marcador_nul_explícit": args.null_category_token is not None,
        }
        if output:
            with output.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write("\n")
        else:
            json.dump(report, sys.stdout, ensure_ascii=True, indent=2, allow_nan=False)
            sys.stdout.write("\n")
    except (ValueError, KeyError, OSError, InvalidOperation) as exc:
        # Filesystem exception text can carry personal folder names.
        message = "No s'ha pogut escriure o llegir el fitxer indicat" if isinstance(exc, OSError) else str(exc)
        cli.exit(2, f"Error: {message}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
