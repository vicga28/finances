"""Contracte compartit dels exports CSV financers locals."""
from collections import Counter
import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import re


SCHEMAS = {
    "DATA": ("Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Import"),
    "bf": ("Any", "Mes", "Tipus", "Categoria", "Import"),
    "af": ("Any", "Tipus", "Categoria", "Import"),
    "limits": ("Categoria", "Limit"),
    "last_row": ("last_row",),
}
DELIMITERS = {",": ",", ";": ";", "tab": "\t", "auto": None}


@dataclass(frozen=True)
class Source:
    rows: list
    metadata: dict


def integer_component(raw):
    return int(raw) if re.fullmatch(r"[+-]?[0-9]{1,9}", raw.strip()) else None


def _amount(raw, decimal, *, accounting_dash_zero):
    raw = raw.strip()
    if not raw:
        return None, "absent"
    raw = raw.replace("\u00a0", " ").replace("\u202f", " ")
    if raw.endswith("€"):
        if decimal != ",":
            return None, "invalid"
        raw = raw[:-1].strip()
    if raw == "-" and accounting_dash_zero:
        return Decimal(0), "zero"
    other = "," if decimal == "." else "."
    mark = re.escape(decimal)
    thousands = re.escape(other)
    integer = rf"(?:[0-9]+|[0-9]{{1,3}}(?:{thousands}[0-9]{{3}})+|[0-9]{{1,3}}(?: [0-9]{{3}})+)"
    if not re.fullmatch(rf"[+-]?(?:{integer}(?:{mark}[0-9]+)?|{mark}[0-9]+)", raw):
        return None, "invalid"
    value = Decimal(raw.replace(" ", "").replace(other, "").replace(decimal, "."))
    # The migrated pipeline consumes float64. Reject magnitudes beyond its range.
    if value and not (-300 <= value.adjusted() <= 300):
        return None, "invalid"
    return value, "zero" if value == 0 else "value"


def _records(content, source, delimiter):
    if source == "last_row":
        lines = content.strip().splitlines()
        if len(lines) == 2 and lines[0].strip() == "0":
            lines = lines[1:]
        if len(lines) == 1 and re.fullmatch(r"[0-9]{1,9}", lines[0].strip()):
            return [{"last_row": lines[0].strip()}], None
    candidates = []
    for separator in [delimiter] if delimiter else [",", ";", "\t"]:
        reader = csv.reader(StringIO(content, newline=""), delimiter=separator, strict=True)
        try:
            headers = next(reader, [])
            headers = [header.strip() for header in headers]
            if not set(SCHEMAS[source]).issubset(headers):
                continue
            if len(headers) != len(set(headers)):
                raise ValueError(f"{source}: capçaleres duplicades")
            rows = []
            for row in reader:
                if not row:
                    continue
                if len(row) != len(headers):
                    raise ValueError(f"{source}: amplada incorrecta a la línia {reader.line_num}")
                rows.append(dict(zip(headers, row)))
        except csv.Error:
            if delimiter:
                raise ValueError(f"{source}: CSV mal format") from None
            continue
        candidates.append((rows, separator))
    if len(candidates) != 1:
        if source == "last_row" and candidates and all(rows == candidates[0][0] for rows, _ in candidates):
            return candidates[0][0], None
        raise ValueError(f"{source}: separador ambigu o esquema incorrecte. Manquen columnes {source} o cal indicar el format")
    return candidates[0]


def _decimals(rows, column, selected, source, accounting_dash_zero):
    if selected:
        return selected
    possible = {".", ","}
    ambiguous = False
    for row in rows:
        interpretations = {
            mark: _amount(row[column], mark, accounting_dash_zero=accounting_dash_zero)[0]
            for mark in (".", ",")
        }
        valid = {mark for mark, value in interpretations.items() if value is not None}
        if valid:
            possible &= valid
        ambiguous |= len(valid) == 2 and interpretations["."] != interpretations[","]
    if not possible or (len(possible) == 2 and ambiguous):
        raise ValueError(f"{source}: convenció decimal ambigua o mixta. Indiqueu --format")
    return next(iter(possible)) if len(possible) == 1 else None


def parse_source(payload, name, *, delimiter=None, decimal=None, null_category_token=None,
                 accounting_dash_zero=False):
    try:
        content = payload.decode("utf-8-sig")
    except UnicodeError:
        raise ValueError(f"{name}: el fitxer ha d'estar en UTF-8") from None
    rows, separator = _records(content, name, delimiter)
    column = "Limit" if name == "limits" else "Import"
    if name != "last_row":
        decimal = _decimals(rows, column, decimal, name, accounting_dash_zero)
    quality = Counter()
    for row in rows:
        if name == "last_row":
            row["last_row"] = integer_component(row["last_row"])
            if row["last_row"] is None or row["last_row"] < 0:
                quality["marca_invalid"] += 1
            continue
        row["amount"], state = _amount(row[column], decimal or ".", accounting_dash_zero=accounting_dash_zero)
        row["amount_state"] = state
        if state == "zero" and row[column].strip().removesuffix("€").strip() == "-":
            quality["guio_comptable_zero"] += 1
        quality[f"{column}_{state}"] += 1
        cat = row["Categoria"]
        if null_category_token is not None and cat == null_category_token:
            row["Categoria"] = None
        if name == "DATA" and null_category_token is not None and row["Concepte"] == null_category_token:
            row["Concepte"] = None
        state = "null" if row["Categoria"] is None else "empty" if cat == "" else "text"
        quality[f"categoria_{state}"] += 1
        if name == "limits":
            continue
        year, month = integer_component(row["Any"]), integer_component(row.get("Mes", "1"))
        day = integer_component(row.get("Dia", "1"))
        row["period"] = None
        try:
            row["period"] = date(year, month, day)
            row["date_state"] = "valid"
            quality["data_valid"] += 1
        except (ValueError, TypeError):
            fields = SCHEMAS[name][:3 if name == "DATA" else 2 if name == "bf" else 1]
            state = "absent" if any(row[field].strip() == "" for field in fields) and all(
                not row[field].strip() or integer_component(row[field]) is not None for field in fields
            ) else "invalid"
            row["date_state"] = state
            quality[f"data_{state}"] += 1
    if name == "DATA" and not (quality["Import_value"] or quality["Import_zero"]):
        raise ValueError("DATA: cap import interpretable")
    return Source(rows, {"sha256": sha256(payload).hexdigest(), "bytes": len(payload),
                         "files": len(rows), "separador": separator, "decimal": decimal,
                         "guio_comptable_zero": accounting_dash_zero,
                         "qualitat": dict(sorted(quality.items()))})
