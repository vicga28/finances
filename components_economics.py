"""Extracció econòmica documental lateral i conservadora per Endesa/Naturgy.

No modifica ni substitueix els parsers consolidats. Només reconeix etiquetes
explícites al text que rep; les absències i ambigüitats no són zeros.
"""
from __future__ import annotations

import math
import hashlib
import json
import re
import unicodedata
from typing import Any

import pandas as pd


COMPONENT_COLUMNS = [
    "document_id", "companyia", "servei", "naturalesa_documental", "causa_documental",
    "pagina", "component", "grup_agregacio", "nivell_agregacio", "rol_valor",
    "valor_original", "valor_numeric", "unitat", "unitat_original", "etiqueta_origen",
    "estat_extraccio", "estat_valor", "motiu_absencia", "ambiguitat", "data_emissio",
    "data_disponibilitat", "duplicat_exclos", "incloure_en_reconstruccio",
    "origen_seccio", "linia_origen", "tram_id", "quantitat", "unitat_quantitat",
    "preu_unitari", "unitat_preu", "dies", "procedencia_extraccio",
    "naturalesa_documental_local", "causa_documental_local",
    "divisor_temporal", "unitat_divisor", "factor_multiplicatiu",
    "metode_ponderacio", "origen_data_emissio", "import_calculat_eur",
    "diferencia_calculada_eur", "estat_validacio_aritmetica",
    "ambiguitat_efectiva", "observacions", "estat_condicional", "evidencia_condicional",
]

_NUM = r"[+-]?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+|\.\d+)?"
_MONEY_RE = re.compile(rf"(?<![\w/])({_NUM})\s*(?:\u20ac|EUR)(?!\w)", re.IGNORECASE)
_NUMBER_TOKEN_RE = re.compile(rf"(?<![\w/])({_NUM})(?![\w/.,])")
_RATE_RE = re.compile(rf"(?<![\w/])({_NUM})\s*(?:\u20ac|EUR)\s*/\s*(kWh|kW\s*/\s*(?:d[ií]as?|day)|kW|m3|m³|d[ií]as?|day)", re.IGNORECASE)
_PVPC_RATE_RE = re.compile(
    rf"(?<![\w/])({_NUM})\s*(?:\u20ac|EUR)\s*/\s*(kW|kWh)"
    rf"(?P<period>\s*(?:(?:y|\*)\s*(?:a[nñ]o|d[ií]a)|/\s*(?:a[nñ]o|d[ií]a)))?(?!\w)", re.IGNORECASE
)
_QUANTITY_RE = re.compile(rf"({_NUM})\s*(kWh|kW|m3|m³|dies|días|dias)\b", re.IGNORECASE)
_PERCENT_RE = re.compile(rf"({_NUM})\s*%", re.IGNORECASE)
_CONVERSION_RE = re.compile(rf"({_NUM})\s*(?:kwh\s*/\s*m[³3]|m[³3]\s*[-–]?\s*(?:a|to)\s*kwh)", re.IGNORECASE)


def anonimitzar_text_pdf(text: Any, *, marcador="[DADA PERSONAL ELIMINADA]") -> str:
    """Redacció automàtica conservadora de dades personals habituals.

    Preserva les línies i els tokens econòmics. No detecta tots els noms ni
    adreces sense etiqueta; la sortida s'ha de revisar abans d'exportar.
    """
    value = str(text or "")
    line_labels = re.compile(
        r"(?im)^(?P<label>[ \t]*(?:titular|nombre(?:[ \t]+y[ \t]+apellidos)?|nom(?:[ \t]+i[ \t]+cognoms)?|"
        r"direcci[oó]n(?:[ \t]+de[ \t]+suministro)?|domicilio|adre[cç]a|tel[eé]fono|telefono|"
        r"correo(?:[ \t]+electr[oó]nico)?|email|(?:n[uú]mero|n[ºo°])[ \t]+de[ \t]+cliente|cliente|id[ \t]+cliente|"
        r"n[uú]mero[ \t]+de[ \t]+contrato|contrato|n[uú]mero[ \t]+de[ \t]+contador|contador|"
        r"n[uú]mero[ \t]+de[ \t]+equipo|identificador[ \t]+de[ \t]+contador|cups|mandato(?:[ \t]+sepa)?|"
        r"referencia[ \t]+de[ \t]+mandato(?:[ \t]+sepa)?|referencia[ \t]+de[ \t]+contrato|"
        r"referencia[ \t]+de[ \t]+suministro|identificador[ \t]+de[ \t]+suministro|"
        r"id[ \t]+de[ \t]+contrato|cuenta[ \t]+bancaria|iban|dni|nie|nif|cif)"
        r"[ \t]*[:#-][ \t]*)(?P<personal>[^\r\n]+)$"
    )
    value = line_labels.sub(lambda match: match.group("label") + marcador, value)

    # Redacta identificadors quan van associats a una etiqueta explícita.
    labeled_ids = re.compile(
        r"(?i)\b(?P<label>CUPS|IBAN|DNI|NIF|NIE|CIF|n[uú]mero[ \t]+de[ \t]+cliente|"
        r"n[uú]mero[ \t]+de[ \t]+contrato|referencia[ \t]+de[ \t]+contrato|"
        r"n[uú]mero[ \t]+de[ \t]+contador|n[uú]mero[ \t]+de[ \t]+equipo|"
        r"referencia[ \t]+de[ \t]+mandato(?:[ \t]+SEPA)?|referencia[ \t]+de[ \t]+contrato|"
        r"referencia[ \t]+de[ \t]+suministro|identificador[ \t]+de[ \t]+suministro|"
        r"identificador[ \t]+de[ \t]+contador|id[ \t]+de[ \t]+contrato|mandato(?:[ \t]+SEPA)?)\b"
        r"(?P<separator>[ \t]*[:#]?[ \t]*)(?P<id>[A-Z0-9][A-Z0-9 \t./-]{5,})"
    )
    value = labeled_ids.sub(lambda match: match.group("label") + match.group("separator") + marcador, value)

    patterns = (
        r"\bES\d{2}(?:[ \t-]?\d{4}){5}\b",  # IBAN espanyol
        r"\b[XYZ]?\d{7,8}[A-Z]\b",         # DNI/NIE
        r"\b[A-HJ-NP-SUVW]\d{7}[0-9A-J]\b",  # NIF d'entitat
        r"\b[A-Z]{2}\d{18,22}\b",         # CUPS
        r"\b(?:\+34[\s.-]?)?[6789]\d(?:[\s.-]?\d{2}){3}\b",  # telèfon ES
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",  # correu
    )
    for pattern in patterns:
        value = re.sub(pattern, marcador, value, flags=re.IGNORECASE)
    return value


def netejar_text_pdf_diagnostic(text: Any) -> str:
    """Elimina controls no imprimibles i línies de codi/URL QR del diagnòstic."""
    value = str(text or "")
    value = "".join(
        char for char in value
        if char in "\r\n\t" or not unicodedata.category(char).startswith("C")
    )
    kept = []
    for line in value.splitlines():
        clean = line.strip()
        if re.match(r"(?i)^(?:c[oó]digo\s+qr|qr(?:\s+code)?|lectura\s+qr)\s*[:#-]", clean):
            continue
        if re.match(r"(?i)^(?:https?://|data:image/)", clean) and len(clean) > 80:
            continue
        if re.fullmatch(r"[A-Za-z0-9+/=_-]{100,}", clean):
            continue
        kept.append(line)
    return "\n".join(kept)


_ECONOMIC_LINE = re.compile(
    r"(?i)(?:\b(?:factura|rectific|importe|total|subtotal|base\s+imponible|iva|impuesto|"
    r"gas|energ[ií]a|potencia|punta|valle|happy|resto|consumo|per[ií]odo|tarifa|"
    r"precio|bono\s+social|alquiler|contador|hidrocarburos|intereses|conceptos|"
    r"kwh|kw|m3|m³|d[ií]as?|eur|t[eé]rmino\s+(?:fijo|variable)|terme\s+(?:fix|variable))\b|€|\d{1,2}[./-]\d{1,2}[./-]\d{4}|%)"
)


def seleccionar_text_economic(text: Any) -> str:
    """Selecció conservadora de línies econòmiques per defecte a l'exportació."""
    clean = netejar_text_pdf_diagnostic(text)
    lines = clean.splitlines()
    selected = []
    for line in lines:
        value = line.strip()
        if re.match(r"(?i)^(?:n[ºo°]|n[uú]mero)\s+(?:de\s+)?factura\b", value):
            continue
        if not value:
            if selected and selected[-1] != "":
                selected.append("")
            continue
        if _ECONOMIC_LINE.search(value):
            selected.append(line)
    while selected and not selected[-1]:
        selected.pop()
    return "\n".join(selected)


def identificador_documental_cmp(fingerprint: str) -> str:
    """ID anònim estable per bytes documentals, independent de l'ordre de càrrega."""
    value = str(fingerprint or "").strip().casefold()
    if not re.fullmatch(r"[0-9a-f]{24,}", value):
        raise ValueError("fingerprint documental invàlid")
    return f"DOC-{value[:24].upper()}"


def clau_widget_data_emissio_cmp(fingerprint: str) -> str:
    """Clau de sessió estable i exclusiva del contingut PDF (SHA-256 complet)."""
    value = str(fingerprint or "").strip().casefold()
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("fingerprint PDF SHA-256 invàlid")
    return f"component_issue_date_{value}"


def carregar_acreditacions_data_emissio(payload: str | bytes | None) -> dict[str, str]:
    """Llegeix acreditacions manuals exportades, validades i indexades per SHA-256."""
    if not payload:
        return {}
    try:
        decoded = payload.decode("utf-8-sig") if isinstance(payload, bytes) else str(payload)
        parsed = json.loads(decoded)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
        return {}
    records = parsed.get("acreditacions", []) if isinstance(parsed, dict) else parsed
    if not isinstance(records, list):
        return {}
    result: dict[str, str] = {}
    conflicts: set[str] = set()
    for record in records:
        if not isinstance(record, dict):
            continue
        fingerprint = str(record.get("fingerprint_sha256") or "").strip().casefold()
        value = str(record.get("data_emissio") or "").strip()
        if not re.fullmatch(r"[0-9a-f]{64}", fingerprint) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            continue
        parsed_date = pd.to_datetime(value, format="%Y-%m-%d", errors="coerce")
        if pd.isna(parsed_date) or record.get("origen_data_emissio") not in {None, "confirmada_manual"}:
            continue
        canonical = parsed_date.date().isoformat()
        if fingerprint in result and result[fingerprint] != canonical:
            conflicts.add(fingerprint)
        else:
            result[fingerprint] = canonical
    for fingerprint in conflicts:
        result.pop(fingerprint, None)
    return result


def serialitzar_acreditacions_data_emissio(records: dict[str, Any] | list[dict[str, Any]]) -> str:
    """Serialitza només fingerprint, data i procedència manual (sense PDF/text)."""
    if isinstance(records, dict):
        values = [
            {"fingerprint_sha256": fingerprint, "data_emissio": value,
             "origen_data_emissio": "confirmada_manual"}
            for fingerprint, value in records.items()
        ]
    else:
        values = records
    normalized = carregar_acreditacions_data_emissio(json.dumps({"acreditacions": values}))
    payload = [{"fingerprint_sha256": fingerprint, "data_emissio": value,
                "origen_data_emissio": "confirmada_manual"}
               for fingerprint, value in sorted(normalized.items())]
    return json.dumps({"versio": 1, "acreditacions": payload}, ensure_ascii=False, indent=2)


_MONTHS_DATE_TEXT = {
    "enero": 1, "ene": 1, "gener": 1, "gen": 1,
    "febrero": 2, "febrer": 2, "feb": 2,
    "marzo": 3, "marc": 3, "mar": 3,
    "abril": 4, "abr": 4,
    "mayo": 5, "maig": 5, "may": 5,
    "junio": 6, "juny": 6, "jun": 6,
    "julio": 7, "juliol": 7, "jul": 7,
    "agosto": 8, "agost": 8, "ago": 8,
    "septiembre": 9, "setiembre": 9, "setembre": 9, "sept": 9, "sep": 9, "set": 9,
    "octubre": 10, "octubre": 10, "oct": 10,
    "noviembre": 11, "novembre": 11, "nov": 11,
    "diciembre": 12, "desembre": 12, "dic": 12, "des": 12,
}


def _parse_issue_date_token(token: str) -> pd.Timestamp:
    value = unicodedata.normalize("NFKD", str(token)).casefold()
    value = "".join(char for char in value if not unicodedata.combining(char))
    iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", value)
    if iso:
        return pd.to_datetime(f"{int(iso.group(1)):04d}-{int(iso.group(2)):02d}-{int(iso.group(3)):02d}",
                              format="%Y-%m-%d", errors="coerce")
    numeric = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", value)
    if numeric:
        return pd.to_datetime(value, dayfirst=True, errors="coerce")
    textual = re.fullmatch(r"(\d{1,2})[\s./-]+(?:de\s+)?([a-z]+)(?:\.|[\s,/-]+)(?:de\s+)?(\d{4})", value)
    if textual:
        month = _MONTHS_DATE_TEXT.get(textual.group(2))
        if month:
            return pd.to_datetime(f"{int(textual.group(3)):04d}-{month:02d}-{int(textual.group(1)):02d}",
                                  format="%Y-%m-%d", errors="coerce")
    return pd.NaT


def extreure_data_emissio_explicita(text: str) -> pd.Timestamp:
    """Busca només dates adjacents a etiquetes explícites d'emissió/expedició."""
    value = unicodedata.normalize("NFKC", netejar_text_pdf_diagnostic(str(text or "")))
    folded = unicodedata.normalize("NFKD", value).casefold()
    folded = "".join(char for char in folded if not unicodedata.combining(char))
    date_token = (
        r"(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|"
        r"\d{1,2}[\s./-]+(?:de\s+)?[a-z]+(?:\.|[\s,/-]+)(?:de\s+)?\d{4})"
    )
    label = (
        r"(?:fecha|data)\s+(?:de\s+|d['’])?(?:emision|emissio|expedicion|emessa|emitida)"
        r"(?:\s+(?:de\s+)?(?:la\s+)?factura)?|factura\s+emitida\s+(?:el\s+)?|emitida\s+el\s+"
    )
    # Agrupa les dues formes perquè el separador i la data s'apliquin també
    # a les etiquetes "Fecha/Data ...", no només a "Factura emitida ...".
    match = re.search(rf"(?:{label})\s*[:：-]?\s*({date_token})", folded, re.IGNORECASE)
    return _parse_issue_date_token(match.group(1)) if match else pd.NaT


def construir_payload_text_revisat_cmp04(document: dict[str, Any], text: Any) -> str:
    """Serialitza només el text revisat i les metadades documentals anònimes."""
    issue = pd.to_datetime(document.get("data_emissio"), errors="coerce")
    issue_text = issue.date().isoformat() if pd.notna(issue) else "no identificada"
    return (
        f"Document: {document['document_id']}\n"
        f"Data d'emissió: {issue_text}\n"
        f"Procedència de la data d'emissió: {document.get('origen_data_emissio', 'no acreditada')}\n"
        f"Grup/parser: {document.get('companyia_grup', document.get('companyia', 'no identificat'))}\n"
        f"Servei: {document.get('servei', 'no identificat')}\n"
        f"Comercialitzadora emissora: {document.get('comercialitzadora_emissora', 'no identificada')}\n"
        f"Plantilla: {document.get('plantilla_id', 'no identificada')}\n\n"
        f"{str(text or '')}"
    )


def _number(value: str) -> float | None:
    text = value.strip().replace("\u00a0", "").replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        value = float(text)
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _definitions(companyia: str) -> list[tuple[str, str, str, str, str]]:
    company = str(companyia).strip().casefold()
    if company not in {"endesa", "naturgy"}:
        raise ValueError("companyia ha de ser Endesa o Naturgy")
    total_pattern = r"total\s+a\s+pagar|total\s+importe\s+factura|importe\s+factura|total\s+factura|importe\s+total(?!\s+iva)|^total\s+[-+]?\d"
    common = [
        ("total_factura", "total_factura", "total", "total", total_pattern),
        ("subtotal_gas", "energia", "subtotal", "agregat", r"^(?:total\s+)?gas(?:\s*[:：]?\s+[-+]?\d|\s*[:：]?$)"),
        ("subtotal_energia", "energia", "subtotal", "agregat", r"^energ[ií]a(?:\s+[-+]?\d|$)"),
        ("subtotal_potencia", "potencia", "subtotal", "agregat", r"^potencia(?:\s+[-+]?\d|$)"),
        ("subtotal_altres", "altres", "subtotal", "agregat", r"^(?:varios|otros(?:\s+conceptos)?)(?:\s+[-+]?\d|$)"),
        ("subtotal_impostos", "impostos", "subtotal", "agregat", r"^impuestos(?:\s+[-+]?\d|$)"),
        ("regularitzacio", "regularitzacions", "component", "independent", r"regularizaci[oó]n|regularitzaci[oó]|ajuste|ajust"),
        ("abonament", "abonaments", "component", "independent", r"abono|abonament|devoluci[oó]n|devoluci[oó]"),
        ("descompte", "descomptes", "component", "independent", r"descuento|descompte|bonificaci[oó]n"),
            ("lloguer_comptador", "altres", "component", "independent", r"alquiler\s+(?:(?:de|del)\s+)?(?:contador|equipo)|lloguer\s+(?:(?:de|del)\s+)?(?:comptador|equip)"),
        ("subtotal_iva", "impostos", "subtotal", "agregat", r"total\s+iva"),
        ("base_imposable", "impostos", "subtotal", "agregat", r"base\s+imponible|base\s+imposable"),
        ("percentatge_iva", "impostos", "percentatge", "independent", r"\biva\b"),
        ("iva", "impostos", "component", "independent", r"(?<!total )\biva\b"),
    ]
    if company == "endesa":
        return common + [
            ("impost_electric", "impostos", "component", "independent", r"impuesto\s+(?:sobre\s+la\s+)?electricidad|impost\s+(?:sobre\s+la\s+)?electricitat"),
            ("potencia_punta", "potencia", "component", "subcomponent", r"pot(?:encia)?\.?\s*punta"),
            ("potencia_valle", "potencia", "component", "subcomponent", r"pot(?:encia)?\.?\s*valle"),
            ("terme_potencia", "potencia", "component", "agregat", r"t[eé]rmino\s+de\s+potencia|terme\s+de\s+pot[eè]ncia|potencia\s+facturada|facturaci[oó]n\s+por\s+potencia\s+contratada|por\s+potencia\s+contratada"),
            ("potencia_contractada", "potencia", "quantitat", "independent", r"potencia\s+contratada|pot[eè]ncia\s+contractada"),
            ("terme_energia", "energia", "component", "agregat", r"t[eé]rmino\s+de\s+energ[ií]a|terme\s+d['’ ]energia|energia\s+facturada|consumo\s+de\s+energ[ií]a|facturaci[oó]n\s+por\s+energ[ií]a\s+consumida|por\s+energ[ií]a\s+consumida"),
            ("cost_energia", "energia", "component", "independent", r"costes?\s+de\s+la\s+energ[ií]a|cost\s+de\s+l['’ ]energia"),
            ("energia_happy", "energia", "component", "subcomponent", r"happy"),
            ("energia_resto", "energia", "component", "subcomponent", r"resto\s+(?:de\s+)?horas|resta\s+(?:d['’ ]hores)?"),
            ("energia_punta", "energia", "component", "subcomponent", r"\b(?:punta|p1)\b"),
            ("energia_llano", "energia", "component", "subcomponent", r"\b(?:llano|pla|p2)\b"),
            ("energia_valle", "energia", "component", "subcomponent", r"\b(?:valle|vall|p3)\b"),
            ("bo_social", "altres", "component", "independent", r"(?:financiaci[oó]n|finan[cç]ament).*bono\s+social|bono\s+social"),
            ("altres_carregs", "altres", "component", "independent", r"otros\s+cargos|altres\s+c[aà]rrecs|peajes|peatges|cargos\s+regulados"),
            ("preu_unitari", "energia", "preu_unitari", "independent", r"precio.{0,30}(?:kwh|kw|kwh)|preu.{0,30}(?:kwh|kw)"),
        ]
    return common + [
        ("terme_fix", "terme_fix", "component", "independent", r"t[eé]rmino\s+fijo|terme\s+fix|cuota\s+fija"),
        ("terme_variable", "energia", "component", "agregat", r"t[eé]rmino\s+variable|terme\s+variable|consumo\s+facturado|consum\s+facturat"),
        ("terme_variable_tram", "energia", "component", "subcomponent", r"^per[ií]odo\b|^per[ií]ode\b"),
        ("preu_unitari", "energia", "preu_unitari", "independent", r"precio.{0,30}(?:kwh|m3|m³)|preu.{0,30}(?:kwh|m3|m³)|€/\s*(?:kwh|m3|m³)"),
        ("factor_conversio", "energia", "factor_conversio", "independent", r"factor\s+de\s+conversi[oó]n|conversi[oó]n\s+(?:de\s+)?m3\s+a\s+kwh"),
        ("impost_hidrocarburs", "impostos", "component", "independent", r"impuesto\s+(?:especial\s+de\s+)?hidrocarburos|impost\s+d['’ ]hidrocarburs"),
        ("interessos_moratoris", "altres", "component", "independent", r"intereses\s+moratorios|interessos\s+moratoris"),
        ("altres_carregs", "altres", "component", "independent", r"otros\s+conceptos|altres\s+conceptes|peajes|peatges|cargos\s+regulados"),
    ]


_STANDALONE_MONEY_LABEL = re.compile(
    r"(?i)^(?:importe\s+total|total\s+a\s+pagar|total(?:\s+(?:importe\s+)?factura)?|importe\s+factura|"
    r"facturaci[oó]n\s+por\s+(?:potencia\s+contratada|energ[ií]a\s+consumida)(?:\s*\([^)]*\))?|"
    r"por\s+(?:potencia\s+contratada|energ[ií]a\s+consumida)|"
    r"(?:total\s+)?gas|energ[ií]a|potencia|varios|otros(?:\s+conceptos)?|impuestos|iva(?:\s+normal)?|"
    r"costes?\s+de\s+la\s+energ[ií]a|"
    r"base\s+imponible|base\s+imposable|t[eé]rmino\s+fijo|t[eé]rmino\s+variable|"
    r"otros\s+conceptos\s+gas|pot\.?\s*(?:punta|valle)|energ[ií]a\s+happy|"
    r"resto\s+de\s+horas|alquiler\s+del\s+contador|alquiler\s+de\s+contador|"
    r"financiaci[oó]n\s+bono\s+social|impuesto\s+electricidad|"
    r"impuesto\s+especial\s+sobre\s+hidrocarburos|intereses\s+moratorios)\s*[:：]?$"
)
_COMPONENT_CONTINUATION = re.compile(
    r"(?i)pot\.?\s*(?:punta|valle)|happy|resto\s+de\s+horas|alquiler.{0,30}contador|"
    r"bono\s+social|impuesto.{0,20}electricidad|iva\s+normal"
)
_CONDITIONAL_CUES = {
    "regularitzacio": re.compile(r"(?i)regularizaci[oó]|regularitza|ajuste|regularització"),
    "abonament": re.compile(r"(?i)abono|abonament|nota\s+de\s+cr[eé]dito|devoluci[oó]n|devolució"),
    "descompte": re.compile(r"(?i)descuento|descompte|bonificaci[oó]n"),
    "altres_carregs": re.compile(r"(?i)otros\s+(?:cargos|conceptos)|altres\s+(?:càrrecs|conceptes)|peatges|peajes|cargos\s+regulados"),
    "interessos_moratoris": re.compile(r"(?i)intereses\s+moratorios|interessos\s+moratoris"),
    "terme_fix": re.compile(r"(?i)t[eé]rmino\s+fijo|terme\s+fix|cuota\s+fija"),
    "lloguer_comptador": re.compile(r"(?i)alquiler\s+(?:de|del\s+)?contador|lloguer\s+(?:de|del\s+)?comptador"),
}
_CONDITIONAL_NOT_APPLICABLE = {
    "regularitzacio": re.compile(r"(?i)sin\s+regularizaci[oó]n|sense\s+regularitzaci[oó]"),
    "abonament": re.compile(r"(?i)sin\s+abono|sense\s+abonament|no\s+hay\s+abono"),
    "descompte": re.compile(r"(?i)sin\s+descuento|sense\s+descompte|no\s+se\s+aplica\s+descuento"),
    "altres_carregs": re.compile(r"(?i)sin\s+otros\s+cargos|sense\s+altres\s+càrrecs"),
    "interessos_moratoris": re.compile(r"(?i)sin\s+intereses\s+moratorios|sense\s+interessos\s+moratoris"),
}


def _is_conditional_context_only(record: dict[str, Any]) -> bool:
    """Reconeix capçaleres i referències explícites a imports ja desglossats."""
    line = re.sub(r"\s+", " ", record["text"]).strip(" :：")
    if re.fullmatch(
        r"(?i)otros(?:\s+conceptos(?:\s+(?:de\s+)?gas)?)?|altres(?:\s+conceptes)?|"
        r"informaci[oó]n\s+sobre\s+la\s+regularizaci[oó]n", line,
    ):
        return True
    if re.match(r"(?i)^desglose\s+informativo\s+de\s+otros\s+cargos\s+incluidos\s+en\s+varios\s*[:：]", line):
        return True
    return record["origen_seccio"] in {"detall_potencia", "detall_energia"} and bool(re.fullmatch(
        r"(?i)importe\s+por\s+peajes\s+de\s+transporte\s+y\s+distribuci[oó]n\s+y\s+cargos", line,
    ))


def _conditional_cue_present(component: str, text: str) -> bool:
    cue = _CONDITIONAL_CUES.get(component)
    return cue is not None and any(cue.search(line) for line in text.splitlines())


def _economic_line_records(text: str) -> list[dict[str, Any]]:
    """Une etiqueta i import només en línies adjacents i amb token monetari únic."""
    lines = str(text or "").splitlines()
    records: list[dict[str, Any]] = []
    section = "resum"
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        upper = line.casefold()
        if re.search(r"detalle\s+de\s+tu\s+factura|detalle\s+de\s+la\s+factura|detall\s+de\s+la\s+factura", upper):
            section = "detall"
        elif re.fullmatch(r"(?i)resumen\s+de\s+la\s+factura", line):
            section = "resum"
        elif re.match(r"(?i)^facturaci[oó]n\s+por\s+potencia\s+contratada", line):
            section = "detall_potencia"
        elif re.match(r"(?i)^facturaci[oó]n\s+por\s+energ[ií]a\s+consumida", line):
            section = "detall_energia"
        elif (section.startswith("detall") and re.match(
                r"(?i)^(?:financiaci[oó]n\s+bono\s+social|impuesto\s+electricidad|"
                r"alquiler\s+(?:del\s+)?contador|iva\s+normal)", line)):
            section = "detall_impostos" if re.match(r"(?i)^(?:impuesto|iva)", line) else "detall_altres"
        elif re.fullmatch(r"resumen|resum", upper):
            section = "resum"
        elif re.search(r"(?i)consumo\s+tarifario\s+de\s+acceso|consum\s+tarifari\s+d['’]acc[eé]s", line):
            section = "consum_tarifari_acces"
        elif re.search(r"(?i)consumo\s+comercial|consum\s+comercial", line):
            section = "consum_comercial"
        elif re.fullmatch(r"(?i)impuestos|impostos", line) and (
            section in {"consum_tarifari_acces", "consum_comercial"} or section.startswith("detall")
        ):
            section = "detall"
        if not line:
            index += 1
            continue
        record = {"text": line, "linia_origen": index + 1, "origen_seccio": section,
                  "procedencia_extraccio": "pdf_text_linia"}
        can_pair = bool(
            _STANDALONE_MONEY_LABEL.fullmatch(line)
            or re.match(r"(?i)^intereses\s+moratorios\b[^€]*$", line)
        )
        if can_pair:
            next_index = index + 1
            while next_index < len(lines) and not lines[next_index].strip():
                next_index += 1
            if next_index < len(lines):
                amount_line = lines[next_index].strip()
                money = list(_MONEY_RE.finditer(amount_line))
                prefix = amount_line[:money[0].start()].strip() if len(money) == 1 else None
                suffix = amount_line[money[0].end():].strip() if len(money) == 1 else None
                amount_with_filler = bool(
                    len(money) == 1 and suffix == ""
                    and re.fullmatch(r"[.\u00b7\u2026\s]*", prefix or "")
                )
                if amount_with_filler:
                    record["text"] = f"{line} {amount_line}"
                    record["procedencia_extraccio"] = "etiqueta_i_import_en_linies_adjacent"
                    index = next_index
        fiscal_label = bool(re.fullmatch(r"(?i)(?:impuesto\s+electricidad|iva\s+normal)\s*[:：]?", line))
        if fiscal_label and index + 1 < len(lines):
            next_index = index + 1
            while next_index < len(lines) and not lines[next_index].strip():
                next_index += 1
            if next_index < len(lines):
                fiscal_text = f"{line} {lines[next_index].strip()}"
                money = list(_MONEY_RE.finditer(fiscal_text))
                rate = next(iter(_PERCENT_RE.finditer(fiscal_text)), None)
                if line.casefold().startswith("impuesto"):
                    evidence = len(money) >= 2 and rate is not None
                else:
                    evidence = (
                        re.search(r"(?i)\bs\s*/\s*" + _NUM, fiscal_text) is not None
                        and rate is not None and bool(money)
                    )
                if evidence:
                    record["text"] = fiscal_text
                    record["procedencia_extraccio"] = "etiqueta_fiscal_i_valors_en_linies_adjacent"
                    index = next_index
        if _COMPONENT_CONTINUATION.search(line) and index + 1 < len(lines):
            rates = list(_RATE_RE.finditer(line))
            values = [
                match for match in _MONEY_RE.finditer(line)
                if not any(match.start(1) == rate.start(1) for rate in rates)
            ]
            next_index = index + 1
            while next_index < len(lines) and not lines[next_index].strip():
                next_index += 1
            if not values and rates and next_index < len(lines):
                continuation = lines[next_index].strip()
                amounts = [
                    match for match in _MONEY_RE.finditer(continuation)
                    if not any(match.start(1) == rate.start(1) for rate in _RATE_RE.finditer(continuation))
                ]
                if len(amounts) == 1:
                    record["text"] = f"{line} {continuation}"
                    record["procedencia_extraccio"] = "component_i_import_en_linies_adjacent"
                    index = next_index
        record["linia_fi_origen"] = index + 1
        records.append(record)
        if section == "consum_tarifari_acces" and re.match(r"(?i)^P3\s+", line):
            section = "detall"
        index += 1
    return records


def _detail_fields(line: str) -> dict[str, Any]:
    quantities = list(_QUANTITY_RE.finditer(line))
    quantity = next((item for item in quantities if item.group(2).casefold() not in {"dies", "dia", "días", "dias", "day"}), None)
    day_match = next((item for item in quantities if item.group(2).casefold() in {"dies", "dia", "días", "dias", "day"}), None)
    rate = next(iter(_RATE_RE.finditer(line)), None)
    factor = re.search(rf"(?i)(?:x|×)\s*({_NUM})(?!\s*/)", line[rate.end():]) if rate else None
    quantity_value = quantity or day_match
    return {
        "quantitat": _number(quantity_value.group(1)) if quantity_value else None,
        "unitat_quantitat": quantity_value.group(2) if quantity_value else None,
        "preu_unitari": _number(rate.group(1)) if rate else None,
        "unitat_preu": rate.group(2) if rate else None,
        "dies": _number(day_match.group(1)) if day_match else None,
        "factor_multiplicatiu": _number(factor.group(1)) if factor else None,
    }


def _pure_currency_value(line: str) -> float | None:
    stripped = str(line).strip()
    matches = list(_MONEY_RE.finditer(stripped))
    if len(matches) != 1 or matches[0].span() != (0, len(stripped)):
        return None
    return _number(matches[0].group(1))


_NATURGY_TUR_LABEL = re.compile(r"(?i)^tarifa\s+TUR\s*[123]\s*:?$")


def _naturgy_daily_charge_rows(text: str, *, companyia: str, nature: str, cause: str,
                               document_id: Any, pagina: int | None, data_emissio: Any,
                               data_disponibilitat: Any, duplicat_exclos: bool):
    """Reconstrueix terme fix i lloguer només amb dies, tarifa diària i import contigus."""
    lines = str(text or "").splitlines()
    rows, consumed, found = [], set(), set()
    labels = (
        ("terme_fix", re.compile(r"(?i)^t[eé]rmino\s+fijo$|^terme\s+fix$|^cuota\s+fija$")),
        ("lloguer_comptador", re.compile(
            r"(?i)^alquiler\s+(?:(?:de|del)\s+)?(?:contador|equipo)$|"
            r"^lloguer\s+(?:(?:de|del)\s+)?(?:comptador|equip)$"
        )),
    )
    for index, raw in enumerate(lines):
        label = raw.strip()
        tur = bool(_NATURGY_TUR_LABEL.fullmatch(label))
        component = "terme_fix" if tur else next((name for name, pattern in labels if pattern.fullmatch(label)), None)
        if component is None:
            continue
        following, positions = [], []
        for pos in range(index + 1, len(lines)):
            if lines[pos].strip():
                following.append(lines[pos].strip())
                positions.append(pos)
            if len(following) == (4 if tur else 3):
                break
        # La primera columna TUR repeteix els dies del càlcul. Només s'omet
        # aquesta cel·la si les dues lectures completes acrediten els mateixos dies.
        if tur and len(following) >= 2:
            day_cells = [_QUANTITY_RE.fullmatch(value) for value in following[:2]]
            if all(cell and cell[2].casefold() in {"días", "dias", "dies"} for cell in day_cells):
                if _number(day_cells[0][1]) != _number(day_cells[1][1]):
                    continue
                following = following[1:]
            else:
                following = following[:3]
                positions = positions[:3]
        if len(following) != 3:
            continue
        quantity_matches = list(_QUANTITY_RE.finditer(following[0]))
        rate_matches = list(_RATE_RE.finditer(following[1]))
        amount_matches = list(_MONEY_RE.finditer(following[2]))
        if (len(quantity_matches) != 1 or quantity_matches[0].span() != (0, len(following[0]))
                or quantity_matches[0].group(2).casefold() not in {"días", "dias", "dies"}
                or len(rate_matches) != 1 or rate_matches[0].span() != (0, len(following[1]))
                or (tur and rate_matches[0].group(2).casefold() not in {"día", "dia", "días", "dias", "day"})
                or len(amount_matches) != 1 or amount_matches[0].span() != (0, len(following[2]))):
            continue
        days = _number(quantity_matches[0].group(1))
        rate = _number(rate_matches[0].group(1))
        amount = _number(amount_matches[0].group(1))
        if days is None or rate is None or amount is None or round(days * rate, 2) != round(amount, 2):
            continue
        group = "terme_fix" if component == "terme_fix" else "altres"
        rows.append(_row(
            document_id, companyia, "Gas", nature, cause, pagina, component, group,
            "independent", "component", amount_matches[0].group(1), amount, "EUR", label,
            "extret", "", "quantitat de dies × tarifa diària concorda a cèntims",
            data_emissio, data_disponibilitat, duplicat_exclos,
            origen_seccio="detall_energia" if component == "terme_fix" else "detall_altres",
            linia_origen=index + 1,
            tram_id=f"{document_id or 'doc'}-{pagina or 0}-{component}-{index + 1}",
            quantitat=days, unitat_quantitat=quantity_matches[0].group(2),
            preu_unitari=rate, unitat_preu=rate_matches[0].group(2), dies=days,
            procedencia_extraccio="component_diari_multilinia_pdf",
        ))
        consumed.update({index, *positions})
        found.add(component)
    return rows, consumed, found


def _pvpc_tariff_rows(text: str, *, companyia: str, nature: str, cause: str,
                      document_id: Any, pagina: int | None, data_emissio: Any,
                      data_disponibilitat: Any, duplicat_exclos: bool):
    """Llegeix trams PVPC estructurats i conserva tarifa, divisor i etiqueta literals."""
    lines = str(text or "").splitlines()
    rows, consumed, found = [], set(), set()
    section = None
    pending_period = None
    period_label = re.compile(r"(?i)^P([123])\s*(?:\([^)]*\))?$")
    detail_head = re.compile(r"(?i)^facturaci[oó]n\s+por\s+(potencia\s+contratada|energ[ií]a\s+consumida)")
    end_head = re.compile(
        r"(?i)^(?:costes?\s+de\s+la\s+energ[ií]a|financiaci[oó]n|impuesto\s+electricidad|"
        r"alquiler\s+(?:del\s+)?contador|iva\s+normal|total\b|importe\s+factura)"
    )

    def parse_candidate(value, active_section, label_hint, line_number, source_count):
        quantities = [item for item in _QUANTITY_RE.finditer(value) if item.group(2).casefold() in {"kw", "kwh"}]
        rates = list(_PVPC_RATE_RE.finditer(value))
        if len(quantities) != 1 or len(rates) != 1:
            return None
        quantity, rate = quantities[0], rates[0]
        q_value = _number(quantity.group(1))
        rate_value = _number(rate.group(1))
        q_unit, rate_unit = quantity.group(2).casefold(), rate.group(2).casefold()
        if q_value is None or rate_value is None or q_unit != rate_unit:
            return None
        annual = bool(rate.group("period") and re.search(r"a[nñ]o", rate.group("period"), re.IGNORECASE))
        daily = bool(rate.group("period") and re.search(r"d[ií]a", rate.group("period"), re.IGNORECASE))
        day_divisor = re.search(
            rf"(?:x|×)\s*\(?\s*({_NUM})\s*/\s*({_NUM})\s*\)?\s*d[ií]as?\b",
            value[rate.end():], re.IGNORECASE,
        )
        days = _number(day_divisor.group(1)) if day_divisor else None
        divisor = _number(day_divisor.group(2)) if day_divisor else None
        if annual and (days is None or divisor is None or divisor <= 0):
            return None
        if daily and days is None:
            return None
        amounts = [
            match for match in _MONEY_RE.finditer(value)
            if not any(match.start(1) == rate.start(1) for rate in rates)
        ]
        if len(amounts) != 1:
            return None
        amount = _number(amounts[0].group(1))
        if amount is None:
            return None
        factor_start = rate.end() + day_divisor.end() if day_divisor else rate.end()
        factor_match = re.search(rf"(?:x|×)\s*({_NUM})(?!\s*/)", value[factor_start:])
        factor = _number(factor_match.group(1)) if factor_match else 1.0
        if factor is None:
            return None
        if annual:
            expected = q_value * rate_value * days / divisor * factor
            rate_dimension, divisor_unit = "EUR/(kW*any)", "dies/any"
        elif daily:
            expected = q_value * rate_value * days * factor
            rate_dimension, divisor_unit = "EUR/(kW*dia)", "dies"
        elif q_unit == "kwh":
            expected = q_value * rate_value * factor
            rate_dimension, divisor_unit = "EUR/kWh", None
        else:
            return None
        arithmetic_status = "coherent_a_centim" if round(expected, 2) == round(amount, 2) else "diferencia_revisable"
        prefix = value[:quantity.start()]
        explicit = {f"P{period}" for period in re.findall(r"(?i)\bP([123])\b", prefix)}
        labels = explicit | ({label_hint} if label_hint else set())
        expected_unit = "kw" if active_section == "potencia" else "kwh"
        label = next(iter(labels)) if len(labels) == 1 and q_unit == expected_unit else None
        if active_section == "potencia":
            component = f"potencia_pvpc_p{label[1]}" if label else "potencia_pvpc_tram_sense_etiqueta"
            group, role = "potencia", "subcomponent"
        else:
            component = f"energia_pvpc_p{label[1]}" if label else "energia_pvpc_tram_sense_etiqueta"
            group, role = "energia", "subcomponent"
        ambiguity_items = []
        if not label:
            ambiguity_items.append("període/naturalesa tarifària sense etiqueta suficient")
        ambiguity = "; ".join(ambiguity_items)
        return _row(
            document_id, companyia, "Electricitat", nature, cause, pagina, component, group,
            role, "component", amounts[0].group(1), amount, "EUR", label or "Tram PVPC sense etiqueta",
            "extret", "", ambiguity, data_emissio, data_disponibilitat, duplicat_exclos,
            origen_seccio=f"detall_{active_section}", linia_origen=line_number,
            tram_id=f"{document_id or 'doc'}-{pagina or 0}-pvpc-{active_section}-{line_number}",
            quantitat=q_value, unitat_quantitat=quantity.group(2), preu_unitari=rate_value,
            unitat_preu=rate_dimension, dies=days, divisor_temporal=divisor,
            unitat_divisor=divisor_unit, factor_multiplicatiu=factor,
            import_calculat_eur=expected, diferencia_calculada_eur=amount - expected,
            estat_validacio_aritmetica=arithmetic_status,
            ambiguitat_efectiva=not bool(label),
            procedencia_extraccio="pvpc_tram_mateixa_linia" if source_count == 1 else "pvpc_tram_multilinia",
        )

    index = 0
    while index < len(lines):
        line = lines[index].strip()
        head = detail_head.match(line)
        if head:
            section = "potencia" if "potencia" in head.group(1).casefold() else "energia"
            pending_period = None
            index += 1
            continue
        if section and end_head.match(line):
            section = None
            pending_period = None
        period = period_label.fullmatch(line)
        if period:
            pending_period = f"P{period.group(1)}" if section else None
            index += 1
            continue
        if not line:
            index += 1
            continue
        if not section or not (_QUANTITY_RE.search(line) or _PVPC_RATE_RE.search(line)):
            pending_period = None
            index += 1
            continue
        parts = [line]
        positions = [index]
        selected = parse_candidate(line, section, pending_period, index + 1, 1)
        for next_index in range(index + 1, min(len(lines), index + 4)):
            if selected is not None:
                break
            next_line = lines[next_index].strip()
            if not next_line:
                continue
            if detail_head.match(next_line) or end_head.match(next_line) or period_label.fullmatch(next_line):
                break
            if _QUANTITY_RE.search(next_line) and _PVPC_RATE_RE.search(next_line) and parts:
                break
            parts.append(next_line)
            positions.append(next_index)
            combined = " ".join(parts)
            selected = parse_candidate(combined, section, pending_period, index + 1, len(parts))
            rates_combined = list(_PVPC_RATE_RE.finditer(combined))
            has_amount = any(
                not any(match.start(1) == rate.start(1) for rate in rates_combined)
                for match in _MONEY_RE.finditer(combined)
            )
            if selected is not None or has_amount:
                break
        if selected is not None:
            rows.append(selected)
            consumed.update(positions)
            if pending_period:
                prior = index - 1
                if prior >= 0 and period_label.fullmatch(lines[prior].strip()):
                    consumed.add(prior)
            found.add(selected["component"])
            pending_period = None
            index = max(positions) + 1
        else:
            pending_period = None
            index += 1
    return rows, consumed, found


def _pvpc_daily_component_rows(text: str, *, companyia: str, nature: str, cause: str,
                              document_id: Any, pagina: int | None, data_emissio: Any,
                              data_disponibilitat: Any, duplicat_exclos: bool):
    """Llegeix bo social i lloguer en EUR/dia sense perdre factors ni repeticions."""
    lines = str(text or "").splitlines()
    rows, consumed, found = [], set(), set()
    labels = (
        ("bo_social", re.compile(r"(?i)financiaci[oó]n\s+bono\s+social|finan[cç]ament\s+bo\s+social")),
        ("lloguer_comptador", re.compile(r"(?i)alquiler\s+(?:del\s+|de\s+)?contador|lloguer\s+(?:del\s+|de\s+)?comptador")),
    )
    for index, raw in enumerate(lines):
        line = raw.strip()
        component = next((name for name, pattern in labels if pattern.search(line)), None)
        if component is None:
            continue
        combined = line
        positions = [index]
        day_quantity = next((match for match in _QUANTITY_RE.finditer(combined)
                             if match.group(2).casefold() in {"día", "dia", "días", "dias"}), None)
        rate = next(iter(_RATE_RE.finditer(combined)), None)
        amounts = [match for match in _MONEY_RE.finditer(combined)
                   if not rate or match.start(1) != rate.start(1)]
        if not (day_quantity and rate and len(amounts) == 1):
            next_index = index + 1
            while next_index < len(lines) and not lines[next_index].strip():
                next_index += 1
            if next_index >= len(lines) or any(pattern.search(lines[next_index]) for _, pattern in labels):
                continue
            combined = f"{line} {lines[next_index].strip()}"
            positions.append(next_index)
            day_quantity = next((match for match in _QUANTITY_RE.finditer(combined)
                                 if match.group(2).casefold() in {"día", "dia", "días", "dias"}), None)
            rate = next(iter(_RATE_RE.finditer(combined)), None)
            amounts = [match for match in _MONEY_RE.finditer(combined)
                       if not rate or match.start(1) != rate.start(1)]
        if day_quantity is None or rate is None or len(amounts) != 1:
            continue
        days = _number(day_quantity.group(1))
        rate_value = _number(rate.group(1))
        amount = _number(amounts[0].group(1))
        factor_match = re.search(rf"(?:x|×)\s*({_NUM})(?!\s*/)", combined[rate.end():])
        factor = _number(factor_match.group(1)) if factor_match else 1.0
        if days is None or rate_value is None or amount is None or factor is None:
            continue
        if round(days * rate_value * factor, 2) != round(amount, 2):
            continue
        rows.append(_row(
            document_id, companyia, "Electricitat", nature, cause, pagina, component,
            "altres", "independent", "component", amounts[0].group(1), amount, "EUR", line,
            "extret", "", "",
            data_emissio, data_disponibilitat, duplicat_exclos,
            origen_seccio="detall_altres", linia_origen=index + 1,
            tram_id=f"{document_id or 'doc'}-{pagina or 0}-{component}-{index + 1}",
            quantitat=days, unitat_quantitat=day_quantity.group(2), preu_unitari=rate_value,
            unitat_preu="EUR/dia", dies=days, factor_multiplicatiu=factor,
            import_calculat_eur=days * rate_value * factor,
            diferencia_calculada_eur=amount - (days * rate_value * factor),
            estat_validacio_aritmetica="coherent_a_centim",
            procedencia_extraccio="pvpc_component_diari_mateixa_linia" if len(positions) == 1 else "pvpc_component_diari_multilinia",
        ))
        consumed.update(positions)
        found.add(component)
    return rows, consumed, found


def _vat_block_rows(text: str, *, companyia: str, service: str, nature: str, cause: str,
                    document_id: Any, pagina: int | None, data_emissio: Any,
                    data_disponibilitat: Any, duplicat_exclos: bool):
    """Llegeix taula IVA multilínia només amb base, percentatge i quota explícits."""
    lines = str(text or "").splitlines()
    rows, consumed = [], set()
    for index, line in enumerate(lines):
        if not re.search(r"(?i)^\s*total\s+iva\b", line):
            continue
        rate_in_header = next(iter(_PERCENT_RE.finditer(line)), None)
        following = []
        for position in range(index + 1, len(lines)):
            if lines[position].strip():
                following.append((position, lines[position].strip()))
            if len(following) == 3:
                break
        if len(following) != 3:
            continue
        base_index, base_line = following[0]
        rate_index, rate_line = following[1]
        tax_index, tax_line = following[2]
        base = _pure_currency_value(base_line)
        tax = _pure_currency_value(tax_line)
        rate_match = rate_in_header or next(iter(_PERCENT_RE.finditer(rate_line)), None)
        rate = _number(rate_match.group(1)) if rate_match else None
        if base is None or tax is None or rate is None or not 0 < rate <= 100:
            continue
        if round(abs(base) * rate / 100, 2) != round(abs(tax), 2):
            continue
        context = {
            "origen_seccio": "detall_impostos", "linia_origen": index + 1,
            "procedencia_extraccio": "taula_iva_multilinia", "tram_id": f"iva-{index + 1}",
        }
        rows.extend([
            _row(document_id, companyia, service, nature, cause, pagina, "base_imposable", "impostos",
                 "agregat", "subtotal", _MONEY_RE.search(base_line).group(1), base, "EUR",
                 line.strip(), "extret", "", "base de la taula IVA, no sumar com a component",
                 data_emissio, data_disponibilitat, duplicat_exclos, **context),
            _row(document_id, companyia, service, nature, cause, pagina, "percentatge_iva", "impostos",
                 "independent", "percentatge", rate_match.group(1), rate, "%", line.strip(),
                 "extret", "", "percentatge de la taula IVA", data_emissio,
                 data_disponibilitat, duplicat_exclos, **context),
            _row(document_id, companyia, service, nature, cause, pagina, "iva", "impostos",
                 "independent", "component", _MONEY_RE.search(tax_line).group(1), tax, "EUR",
                 line.strip(), "extret", "", "quota IVA acreditada per la taula", data_emissio,
                 data_disponibilitat, duplicat_exclos, **context),
        ])
        consumed.update({index, base_index, rate_index, tax_index})
    return rows, consumed


def _gas_detail_rows(text: str, *, companyia: str, nature: str, cause: str,
                     document_id: Any, pagina: int | None, data_emissio: Any,
                     data_disponibilitat: Any, duplicat_exclos: bool):
    """Extreu trams de consum facturat i hidrocarburs sense barrejar lectures físiques."""
    lines = str(text or "").splitlines()
    rows, consumed, found = [], set(), set()

    def next_nonempty(start, count):
        result = []
        for pos in range(start, len(lines)):
            if lines[pos].strip():
                result.append((pos, lines[pos].strip()))
            if len(result) == count:
                break
        return result if len(result) == count else []

    for index, line in enumerate(lines):
        if re.match(r"(?i)^\s*per[ií]odo\s+de\b", line):
            following = next_nonempty(index + 1, 3)
            if following:
                (q_index, q_line), (rate_index, rate_line), (amount_index, amount_line) = following
                quantity = next(iter(_QUANTITY_RE.finditer(q_line)), None)
                rate = next(iter(_RATE_RE.finditer(rate_line)), None)
                amount_matches = list(_MONEY_RE.finditer(amount_line))
                amount = _pure_currency_value(amount_line)
                q_value = _number(quantity.group(1)) if quantity and quantity.group(2).casefold() == "kwh" else None
                rate_value = _number(rate.group(1)) if rate else None
                if (q_value is not None and rate_value is not None and amount is not None
                        and len(amount_matches) == 1
                        and round(abs(q_value) * rate_value, 2) == round(abs(amount), 2)):
                    tram_id = f"{document_id or 'doc'}-{pagina or 0}-gas-{index + 1}"
                    common = {
                        "origen_seccio": "detall_energia", "linia_origen": index + 1,
                        "tram_id": tram_id, "procedencia_extraccio": "tram_multilinia_pdf",
                    }
                    rows.extend([
                        _row(document_id, companyia, "Gas", nature, cause, pagina,
                             "terme_variable_tram", "energia", "subcomponent", "component",
                             amount_matches[0].group(1), amount, "EUR", line.strip(), "extret", "",
                             "import del tram, validat contra quantitat × preu arrodonit",
                             data_emissio, data_disponibilitat, duplicat_exclos,
                             quantitat=q_value, unitat_quantitat="kWh", preu_unitari=rate_value,
                             unitat_preu=rate.group(2), **common),
                        _row(document_id, companyia, "Gas", nature, cause, pagina,
                             "quantitat_terme_variable_tram", "energia", "independent", "quantitat",
                             quantity.group(1), q_value, "kWh", line.strip(), "extret", "",
                             "quantitat del tram de període", data_emissio, data_disponibilitat,
                             duplicat_exclos, **common),
                        _row(document_id, companyia, "Gas", nature, cause, pagina,
                             "preu_unitari_terme_variable_tram", "energia", "independent", "preu_unitari",
                             rate.group(1), rate_value, "EUR/kWh", line.strip(), "extret", "",
                             "preu unitari del tram", data_emissio, data_disponibilitat,
                             duplicat_exclos, **common),
                    ])
                    consumed.update({index, q_index, rate_index, amount_index})
                    found.add("terme_variable_tram")

    for index, line in enumerate(lines):
        if not re.search(r"(?i)hidrocarburos|hidrocarburs", line):
            continue
        quantity = next(iter(_QUANTITY_RE.finditer(line)), None)
        rate = next(iter(_RATE_RE.finditer(line)), None)
        amount_matches = [
            match for match in _MONEY_RE.finditer(line)
            if not rate or match.start(1) != rate.start(1)
        ]
        source_indices = {index}
        source_label = line.strip()
        if not (quantity and rate and amount_matches):
            following = next_nonempty(index + 1, 3)
            if following:
                (q_index, q_line), (rate_index, rate_line), (amount_index, amount_line) = following
                quantity = next(iter(_QUANTITY_RE.finditer(q_line)), None)
                rate = next(iter(_RATE_RE.finditer(rate_line)), None)
                amount = _pure_currency_value(amount_line)
                amount_matches = list(_MONEY_RE.finditer(amount_line))
                source_indices.update({q_index, rate_index, amount_index})
            else:
                amount = None
        else:
            amount = _number(amount_matches[-1].group(1))
        q_value = _number(quantity.group(1)) if quantity and quantity.group(2).casefold() == "kwh" else None
        rate_value = _number(rate.group(1)) if rate else None
        if (q_value is None or rate_value is None or amount is None or not amount_matches
                or abs(abs(q_value) * rate_value - abs(amount)) > 0.01):
            continue
        source_text = " ".join(lines[pos].strip() for pos in sorted(source_indices) if lines[pos].strip())
        tram_id = f"{document_id or 'doc'}-{pagina or 0}-hydro-{index + 1}"
        common = {
            "origen_seccio": "detall_impostos", "linia_origen": index + 1,
            "tram_id": tram_id, "procedencia_extraccio": "fila_hidrocarburs_pdf",
        }
        rows.extend([
            _row(document_id, companyia, "Gas", nature, cause, pagina, "impost_hidrocarburs",
                 "impostos", "independent", "component", amount_matches[-1].group(1), amount,
                 "EUR", source_label, "extret", "", "quantitat × preu unitari concorda a cèntims",
                 data_emissio, data_disponibilitat, duplicat_exclos, quantitat=q_value,
                 unitat_quantitat="kWh", preu_unitari=rate_value, unitat_preu=rate.group(2), **common),
            _row(document_id, companyia, "Gas", nature, cause, pagina, "quantitat_impost_hidrocarburs",
                 "impostos", "independent", "quantitat", quantity.group(1), q_value, "kWh",
                 source_label, "extret", "", "quantitat del càrrec d'hidrocarburs",
                 data_emissio, data_disponibilitat, duplicat_exclos, **common),
            _row(document_id, companyia, "Gas", nature, cause, pagina, "preu_unitari_impost_hidrocarburs",
                 "impostos", "independent", "preu_unitari", rate.group(1), rate_value,
                 "EUR/kWh", source_label, "extret", "", "preu unitari d'hidrocarburs",
                 data_emissio, data_disponibilitat, duplicat_exclos, **common),
        ])
        consumed.update(source_indices)
        found.add("impost_hidrocarburs")

    for index, line in enumerate(lines):
        if not re.search(r"(?i)lectura.{0,30}f[ií]sic|consumo\s+f[ií]sico", line):
            continue
        for number, unit in _QUANTITY_RE.findall(line):
            normalized = unit.casefold()
            component = "consum_fisic_m3" if normalized in {"m3", "m³"} else (
                "consum_fisic_kwh" if normalized == "kwh" else None
            )
            if component is None:
                continue
            value = _number(number)
            if value is None:
                continue
            rows.append(_row(
                document_id, companyia, "Gas", nature, cause, pagina, component,
                "consum_fisic", "independent", "quantitat", number, value, unit,
                line.strip(), "extret", "", "lectura física; no s'incorpora a la reconstrucció econòmica",
                data_emissio, data_disponibilitat, duplicat_exclos,
                origen_seccio="lectura_fisica", linia_origen=index + 1,
                tram_id=f"{document_id or 'doc'}-{pagina or 0}-lectura-{index + 1}",
                procedencia_extraccio="lectura_fisica_pdf",
            ))
    return rows, consumed, found


def classificar_naturalesa_causa(text: str) -> tuple[str, str]:
    """Classifica només evidència textual; naturalesa i causa són separades."""
    value = str(text or "").casefold()
    # Una declaració negativa explícita no és una nota d'abonament.
    value = "\n".join(line for line in value.splitlines() if not (
        _CONDITIONAL_NOT_APPLICABLE["abonament"].fullmatch(line.strip(" .:"))
        or re.fullmatch(r"\s*(?:abono|abonament)\s*[:–-]?\s*no\s+aplica(?:ble)?[.\s]*", line)
    ))
    rectificativa = bool(re.search(
        r"factura\s+rectificativa|\brectificativa\b|\brectifica\b|complementa\s*/\s*rectifica",
        value,
    ))
    regular = bool(re.search(
        r"regulariza\s+su\s+lectura(?:\s+anterior)?|"
        r"regularizaci[oó]n?\s+(?:de|por|del|de\s+la)\s+(?:lectura|consumo|factura|periodo|per[ií]odo|facturaci[oó]n)|"
        r"abono\s+por\s+regularizaci[oó]n?|ajuste\s+de\s+periodos?\s+anteriores",
        value,
    )) or rectificativa
    credit = bool(re.search(r"\babono\b|\babonament\b|nota\s+de\s+abono|devoluci[oó]n", value))
    if credit:
        return "abonament", "regularitzacio" if regular else "no_identificada"
    if rectificativa:
        return "rectificativa", "regularitzacio"
    if regular:
        return "regularitzacio", "regularitzacio"
    if re.search(r"\bfactura\b|\bfacturaci[oó]n\b|\bfacturaci[oó]\b", value):
        return "ordinaria", "no_identificada"
    return "no_identificada", "no_identificada"


def aplicar_classificacio_documental_document(components_df: pd.DataFrame, text_document: str) -> pd.DataFrame:
    """Harmonitza naturalesa i causa al document preservant la classificació local."""
    result = components_df.copy(deep=True)
    if result.empty:
        return result
    if "naturalesa_documental_local" not in result:
        result["naturalesa_documental_local"] = result.get("naturalesa_documental", pd.Series(index=result.index, dtype="object"))
    if "causa_documental_local" not in result:
        result["causa_documental_local"] = result.get("causa_documental", pd.Series(index=result.index, dtype="object"))
    nature, cause = classificar_naturalesa_causa(text_document)
    nature_rank = {"no_identificada": 0, "ordinaria": 1, "regularitzacio": 2, "rectificativa": 3, "abonament": 4}
    local_natures = result["naturalesa_documental_local"].dropna().astype(str)
    local_causes = result["causa_documental_local"].dropna().astype(str)
    if nature == "no_identificada" and not local_natures.empty:
        nature = max(local_natures, key=lambda value: nature_rank.get(value, 0))
    if cause == "no_identificada" and local_causes.eq("regularitzacio").any():
        cause = "regularitzacio"
    result["naturalesa_documental"] = nature
    result["causa_documental"] = cause
    return result


def extreure_components_economics(
    text: str, *, companyia: str, document_id: Any = None, pagina: int | None = None,
    data_emissio: Any = None, data_disponibilitat: Any = None,
    duplicat_exclos: bool = False, origen_data_emissio: str | None = None,
    auditar_abast: bool = False,
) -> pd.DataFrame:
    """Extreu etiquetes econòmiques explícites d'un text local de factura.

    No retorna ni emmagatzema el text complet. Cada component conserva el
    token original, l'etiqueta, el rol (total/component/preu/unitat) i l'estat.
    """
    definitions = _definitions(companyia)
    raw_text = str(text or "")
    nature, cause = classificar_naturalesa_causa(raw_text)
    service = "Electricitat" if companyia.casefold() == "endesa" else "Gas"
    rows: list[dict[str, Any]] = []
    found: set[str] = set()
    vat_rows, vat_consumed = _vat_block_rows(
        raw_text, companyia=companyia, service=service, nature=nature, cause=cause,
        document_id=document_id, pagina=pagina, data_emissio=data_emissio,
        data_disponibilitat=data_disponibilitat, duplicat_exclos=duplicat_exclos,
    )
    gas_rows, gas_consumed, gas_found = _gas_detail_rows(
        raw_text, companyia=companyia, nature=nature, cause=cause,
        document_id=document_id, pagina=pagina, data_emissio=data_emissio,
        data_disponibilitat=data_disponibilitat, duplicat_exclos=duplicat_exclos,
    )
    rows.extend(vat_rows)
    rows.extend(gas_rows)
    found.update(gas_found)
    daily_rows, daily_consumed, daily_found = _naturgy_daily_charge_rows(
        raw_text, companyia=companyia, nature=nature, cause=cause,
        document_id=document_id, pagina=pagina, data_emissio=data_emissio,
        data_disponibilitat=data_disponibilitat, duplicat_exclos=duplicat_exclos,
    ) if companyia.casefold() == "naturgy" else ([], set(), set())
    rows.extend(daily_rows)
    found.update(daily_found)
    pvpc_rows, pvpc_consumed, pvpc_found = _pvpc_tariff_rows(
        raw_text, companyia=companyia, nature=nature, cause=cause,
        document_id=document_id, pagina=pagina, data_emissio=data_emissio,
        data_disponibilitat=data_disponibilitat, duplicat_exclos=duplicat_exclos,
    ) if companyia.casefold() == "endesa" else ([], set(), set())
    rows.extend(pvpc_rows)
    found.update(pvpc_found)
    pvpc_daily_rows, pvpc_daily_consumed, pvpc_daily_found = _pvpc_daily_component_rows(
        raw_text, companyia=companyia, nature=nature, cause=cause,
        document_id=document_id, pagina=pagina, data_emissio=data_emissio,
        data_disponibilitat=data_disponibilitat, duplicat_exclos=duplicat_exclos,
    ) if companyia.casefold() == "endesa" else ([], set(), set())
    rows.extend(pvpc_daily_rows)
    found.update(pvpc_daily_found)
    records = [record for record in _economic_line_records(raw_text)
               if not _is_conditional_context_only(record)]
    conditional_text = "\n".join(record["text"] for record in records)
    consumed = vat_consumed | gas_consumed | daily_consumed | pvpc_consumed | pvpc_daily_consumed
    explained_lines = set(consumed)
    for line_record in records:
        if line_record["linia_origen"] - 1 in consumed:
            continue
        line = line_record["text"].strip()
        if not line:
            continue
        row_start = len(rows)
        special_components: set[str] = set()

        if line_record["origen_seccio"] == "consum_tarifari_acces":
            access_match = re.match(r"(?i)^P([123])\s+(" + _NUM + r")\s*(kWh)\b", line)
            if access_match:
                rows.append(_row(
                    document_id, companyia, service, nature, cause, pagina,
                    f"consum_acces_p{access_match.group(1)}", "consum_tarifari_acces",
                    "independent", "quantitat", access_match.group(2),
                    _number(access_match.group(2)), "kWh", "P" + access_match.group(1),
                    "extret", "", "consum tarifari d'accés; no sumar amb consum comercial",
                    data_emissio, data_disponibilitat, duplicat_exclos,
                    origen_seccio="consum_tarifari_acces", linia_origen=line_record["linia_origen"],
                    tram_id=f"{document_id or 'doc'}-{pagina or 0}-acces-{access_match.group(1)}",
                    procedencia_extraccio=line_record["procedencia_extraccio"],
                ))
            continue

        # Desglossament fiscal: separar base, tipus i quota quan tots tres
        # apareixen explícitament a la mateixa línia.
        electric_tax_line = bool(re.search(
            r"(?i)impuesto\s+(?:sobre\s+la\s+)?electricidad|impost\s+(?:sobre\s+la\s+)?electricitat",
            line,
        ))
        if electric_tax_line:
            tax_money = list(_MONEY_RE.finditer(line))
            tax_rate = next(iter(_PERCENT_RE.finditer(line)), None)
            if len(tax_money) >= 2 and tax_rate:
                base_value = _number(tax_money[0].group(1))
                tax_value = _number(tax_money[-1].group(1))
                rate_value = _number(tax_rate.group(1))
                if base_value is not None and tax_value is not None and rate_value is not None:
                    fiscal_context = {
                        "origen_seccio": line_record["origen_seccio"],
                        "linia_origen": line_record["linia_origen"],
                        "tram_id": f"impost-electric-{pagina or 0}-{line_record['linia_origen']}",
                        "procedencia_extraccio": "impost_electric_explicit_mateixa_linia",
                    }
                    rows.extend([
                        _row(document_id, companyia, service, nature, cause, pagina, "base_imposable",
                             "impostos", "agregat", "subtotal", tax_money[0].group(1), base_value,
                             "EUR", line, "extret", "", "base fiscal, no sumar com a component",
                             data_emissio, data_disponibilitat, duplicat_exclos, **fiscal_context),
                        _row(document_id, companyia, service, nature, cause, pagina, "percentatge_impost_electric",
                             "impostos", "independent", "percentatge", tax_rate.group(1), rate_value,
                             "%", line, "extret", "", "tipus explícit d'impost elèctric",
                             data_emissio, data_disponibilitat, duplicat_exclos, **fiscal_context),
                        _row(document_id, companyia, service, nature, cause, pagina, "impost_electric",
                             "impostos", "independent", "component", tax_money[-1].group(1), tax_value,
                             "EUR", line, "extret", "", "",
                             data_emissio, data_disponibilitat, duplicat_exclos, **fiscal_context),
                    ])
                    special_components.update({"base_imposable", "impost_electric"})

        # L'IVA Endesa pot expressar la base amb «s/» i només la quota amb EUR.
        if re.search(r"(?i)\biva\b", line) and not electric_tax_line:
            base_without_currency = re.search(r"(?i)\bs\s*/\s*(" + _NUM + r")", line)
            percentage = next(iter(_PERCENT_RE.finditer(line)), None)
            iva_money = list(_MONEY_RE.finditer(line))
            if base_without_currency and percentage and iva_money:
                fiscal_context = {
                    "origen_seccio": line_record["origen_seccio"],
                    "linia_origen": line_record["linia_origen"],
                    "tram_id": f"iva-{pagina or 0}-{line_record['linia_origen']}",
                    "procedencia_extraccio": "iva_explicit_mateixa_linia",
                }
                rows.extend([
                    _row(document_id, companyia, service, nature, cause, pagina, "base_imposable",
                         "impostos", "agregat", "subtotal", base_without_currency.group(1),
                         _number(base_without_currency.group(1)), "EUR", line, "extret", "",
                         "base explícita després de s/, no sumar com a component",
                         data_emissio, data_disponibilitat, duplicat_exclos, **fiscal_context),
                    _row(document_id, companyia, service, nature, cause, pagina, "percentatge_iva",
                         "impostos", "independent", "percentatge", percentage.group(1),
                         _number(percentage.group(1)), "%", line, "extret", "",
                         "percentatge d'IVA explícit", data_emissio,
                         data_disponibilitat, duplicat_exclos, **fiscal_context),
                    _row(document_id, companyia, service, nature, cause, pagina, "iva",
                         "impostos", "independent", "component", iva_money[-1].group(1),
                         _number(iva_money[-1].group(1)), "EUR", line, "extret", "",
                         "", data_emissio,
                         data_disponibilitat, duplicat_exclos, **fiscal_context),
                ])
                special_components.update({"base_imposable", "percentatge_iva", "iva"})

        # Resum IVA tabular sense símbols: percentatge | base | percentatge |
        # quota. Acceptem-lo només si les taxes coincideixen i la relació
        # percentual explica la quota a cèntims; no fem guesses per proximitat.
        if (re.search(r"\biva\b", line, re.IGNORECASE)
                and not re.search(r"(?:€|\bEUR\b)", line, re.IGNORECASE)):
            tokens = list(_NUMBER_TOKEN_RE.finditer(line))
            if len(tokens) == 4:
                rate_a, base_token, rate_b, tax_token = tokens
                rate_value, base_value, rate_b_value, tax_value = (
                    _number(token.group(1)) for token in tokens
                )
                if (rate_value is not None and base_value is not None and rate_b_value is not None
                        and tax_value is not None and rate_value == rate_b_value
                        and 0 < rate_value <= 100
                        and round(base_value * rate_value / 100, 2) == round(tax_value, 2)):
                    rows.extend([
                        _row(document_id, companyia, service, nature, cause, pagina, "base_imposable", "impostos",
                             "agregat", "subtotal", base_token.group(1), base_value, "EUR", "base IVA contextual",
                             "extret", "",
                             "", data_emissio, data_disponibilitat, duplicat_exclos,
                             unitat_original="sense símbol EUR; columna base IVA"),
                        _row(document_id, companyia, service, nature, cause, pagina, "percentatge_iva", "impostos",
                             "independent", "percentatge", f"{rate_a.group(1)} | {rate_b.group(1)}", rate_value,
                             "%", "IVA", "extret", "percentatge repetit al bloc IVA; valor únic preservat",
                             "dues columnes de percentatge coincidents", data_emissio, data_disponibilitat,
                             duplicat_exclos, unitat_original="percentatge contextual sense símbol %"),
                        _row(document_id, companyia, service, nature, cause, pagina, "iva", "impostos",
                             "independent", "component", tax_token.group(1), tax_value, "EUR", "quota IVA contextual",
                             "extret", "",
                             "", data_emissio, data_disponibilitat, duplicat_exclos,
                             unitat_original="sense símbol EUR; columna quota IVA"),
                    ])
                    special_components.update({"base_imposable", "percentatge_iva", "iva"})

        # Fila de gas: quantitat, tarifa i import. Sense EUR només s'assignen
        # rols si hi ha unitat kWh i el producte és coherent amb l'import.
        if (re.search(r"hidrocarburos|hidrocarburs", line, re.IGNORECASE)
                and re.search(r"\bkwh\b", line, re.IGNORECASE)
                and not re.search(r"(?:€|\bEUR\b)", line, re.IGNORECASE)):
            tokens = list(_NUMBER_TOKEN_RE.finditer(line))
            if len(tokens) == 3:
                quantity_token, rate_token, amount_token = tokens
                quantity_value, rate_value, amount_value = (_number(token.group(1)) for token in tokens)
                if (quantity_value is not None and rate_value is not None and amount_value is not None
                        and abs(quantity_value * rate_value - amount_value) <= 0.01):
                    rows.extend([
                        _row(document_id, companyia, service, nature, cause, pagina, "quantitat_impost_hidrocarburs",
                             "impostos", "independent", "quantitat", quantity_token.group(1), quantity_value,
                             "kWh", "Hidrocarburos", "extret", "", "quantitat identificada per unitat i ordre",
                             data_emissio, data_disponibilitat, duplicat_exclos, unitat_original="kWh"),
                        _row(document_id, companyia, service, nature, cause, pagina, "preu_unitari_impost_hidrocarburs",
                             "impostos", "independent", "preu_unitari", rate_token.group(1), rate_value,
                             "EUR/kWh", "Hidrocarburos", "extret", "",
                             "", data_emissio, data_disponibilitat, duplicat_exclos,
                             unitat_original="EUR/kWh contextual sense símbol EUR explícit"),
                        _row(document_id, companyia, service, nature, cause, pagina, "impost_hidrocarburs",
                             "impostos", "independent", "component", amount_token.group(1), amount_value,
                             "EUR", "Hidrocarburos", "extret", "",
                             "", data_emissio, data_disponibilitat, duplicat_exclos,
                             unitat_original="sense símbol EUR; import final de fila"),
                    ])
                    special_components.add("impost_hidrocarburs")

        found.update(special_components)
        for component, group, role, level, pattern in definitions:
            match = re.search(pattern, line, re.IGNORECASE)
            if not match:
                continue
            if component == "terme_variable_tram" and re.match(r"(?i)^per[ií]odo\s+de\s+consumo\b", line):
                continue
            if (component == "energia_punta" and re.search(r"(?i)pot\.?\s*punta", line)):
                continue
            if (component == "energia_valle" and re.search(r"(?i)pot\.?\s*valle", line)):
                continue
            if (component == "energia_happy" and line_record["origen_seccio"] == "resum"
                    and not _MONEY_RE.search(line) and not _QUANTITY_RE.search(line)):
                continue
            found.add(component)
            if (component == "altres_carregs" and line_record["origen_seccio"] == "resum"
                    and re.match(r"(?i)^otros\s+conceptos\b", line)):
                continue
            if component in special_components:
                continue
            rate_matches = list(_RATE_RE.finditer(line))
            money_matches = list(_MONEY_RE.finditer(line))
            quantities = list(_QUANTITY_RE.finditer(line))
            if role == "quantitat":
                quantity = quantities[0] if len(quantities) == 1 else None
                original = quantity.group(1) if quantity else None
                value = _number(original) if original else None
                unit = quantity.group(2) if quantity else None
                status = "extret" if value is not None else "ambiguu" if len(quantities) > 1 else "absent"
                reason = "" if status == "extret" else "mes_de_una_quantitat_o_cap_quantitat"
                rows.append(_row(document_id, companyia, service, nature, cause, pagina, component, group, level,
                                 role, original, value, unit, match.group(0), status, reason,
                                 "quantitat no monetària; no suma al total", data_emissio, data_disponibilitat, duplicat_exclos))
                continue
            if role == "percentatge":
                percentages = list(_PERCENT_RE.finditer(line))
                selected = percentages[0] if len(percentages) == 1 else None
                original = selected.group(1) if selected else None
                value = _number(original) if original else None
                status = "extret" if value is not None else "ambiguu" if len(percentages) > 1 else "absent"
                reason = "" if status == "extret" else "percentatge_ambigu_o_absent"
                rows.append(_row(document_id, companyia, service, nature, cause, pagina, component, group, level,
                                 role, original, value, "%", match.group(0), status, reason,
                                 "percentatge; no és un import", data_emissio, data_disponibilitat, duplicat_exclos))
                continue
            if role == "preu_unitari" or role == "factor_conversio":
                source_matches = _CONVERSION_RE.finditer(line) if role == "factor_conversio" else (rate_matches or quantities)
                source_matches = list(source_matches)
                selected = source_matches[0] if len(source_matches) == 1 else None
                original = selected.group(1) if selected else None
                value = _number(original) if original else None
                raw_unit = selected.group(2) if selected and selected.lastindex and selected.lastindex >= 2 else None
                normalized_unit = re.sub(r"\s+", "", str(raw_unit or "")).casefold()
                rate_units = {"kwh": "EUR/kWh", "kwdia": "EUR/kW·dia", "kwdía": "EUR/kW·dia",
                              "kwday": "EUR/kW·day", "m3": "EUR/m³", "m³": "EUR/m³",
                              "dia": "EUR/dia", "día": "EUR/dia", "dias": "EUR/dia", "días": "EUR/dia",
                              "day": "EUR/day"}
                unit = ("kWh/m³" if role == "factor_conversio" else rate_units.get(normalized_unit))
                status = "extret" if value is not None else "ambiguu" if len(source_matches) > 1 else "absent"
                reason = "" if status == "extret" else "unitat_o_valor_unitari_ambigus_o_absents"
                rows.append(_row(document_id, companyia, service, nature, cause, pagina, component, group, level,
                                 role, original, value, unit, match.group(0), status, reason,
                                 "preu/factor unitari; no és un import total", data_emissio, data_disponibilitat, duplicat_exclos,
                                 unitat_original=raw_unit))
                continue

            # Total/base poden aparèixer sense EUR quan l'etiqueta és
            # inequívocament monetària. Més d'un token continua sent ambigu.
            contextual_token = None
            if (not money_matches and role in {"total", "subtotal"}
                    and not re.search(r"[%]|\b(?:kwh|kw|m3|m³|dies|d[ií]as)\b", line, re.IGNORECASE)):
                amount_matches = list(_NUMBER_TOKEN_RE.finditer(line))
                contextual_token = amount_matches[0] if len(amount_matches) == 1 else None
            else:
                # El preu unitari no és l'import de línia.
                amount_matches = [item for item in money_matches if not any(item.start() == rate.start(1) for rate in rate_matches)]
            selected = contextual_token or (amount_matches[-1] if len(amount_matches) == 1 else None)
            original = selected.group(1) if selected else None
            value = _number(original) if original else None
            status = "extret" if value is not None else "ambiguu" if len(amount_matches) > 1 else "absent"
            reason = "" if status == "extret" else "mes_d_un_import_a_la_linia" if status == "ambiguu" else "etiqueta_present_sense_import_euro"
            if component == "altres_carregs" and re.search(r"\b(?:informativos?|informativas?|incluidos?|incluidas?|inclu[iï]ts?|desglose\s+informativo)\b", line, re.IGNORECASE):
                status, value, reason = "ambiguu", None, "carrec_informatiu_no_incloure_sense_evidencia_de_totalitat"
            if value is not None and value == 0:
                value_state = "zero_explictit"
            else:
                value_state = status
            if re.search(r"\bno\s+(?:aplica|aplicable|aplicable)\b", line, re.IGNORECASE):
                status, value, reason, value_state = "no_aplicable_acreditat", None, "no_aplicabilitat_explicita_al_document", "no_aplicable_acreditat"
            rows.append(_row(document_id, companyia, service, nature, cause, pagina, component, group, level,
                             role, original, value, "EUR", match.group(0), status, reason,
                             "", data_emissio, data_disponibilitat, duplicat_exclos,
                             estat_valor=value_state,
                             unitat_original="sense símbol EUR; etiqueta monetària explícita" if contextual_token else None))
        detail = _detail_fields(line)
        if auditar_abast and (
            any(row["estat_extraccio"] in {"extret", "no_aplicable_acreditat"}
                and row["rol_valor"] in {"component", "subtotal", "total"} for row in rows[row_start:])
            or any(expression.fullmatch(line.strip(" .:")) for expression in _CONDITIONAL_NOT_APPLICABLE.values())
        ):
            explained_lines.update(range(line_record["linia_origen"] - 1, line_record["linia_fi_origen"]))
        for row in rows[row_start:]:
            if row.get("origen_seccio") is None:
                row["origen_seccio"] = line_record["origen_seccio"]
            if row.get("linia_origen") is None:
                row["linia_origen"] = line_record["linia_origen"]
            if row.get("tram_id") is None:
                row["tram_id"] = f"{document_id or 'doc'}-{pagina or 0}-{line_record['linia_origen']}"
            if row.get("procedencia_extraccio") is None:
                row["procedencia_extraccio"] = line_record["procedencia_extraccio"]
            if row.get("rol_valor") == "component":
                for key, value in detail.items():
                    if row.get(key) is None:
                        row[key] = value
    for component, group, role, level, _ in definitions:
        if component in found:
            continue
        rows.append(_row(document_id, companyia, service, nature, cause, pagina, component, group, level,
                         role, None, None, "EUR" if role in {"total", "component"} else None,
                         None, "absent", "etiqueta_no_identificada_al_text_disponible; no implica zero ni no_aplicable",
                         "", data_emissio, data_disponibilitat, duplicat_exclos,
                         estat_valor="absent"))
    for row in rows:
        ambiguity_note = str(row.get("ambiguitat") or "").strip()
        ambiguity_effective = bool(row.get("ambiguitat_efectiva"))
        if ambiguity_note and not ambiguity_effective:
            row["observacions"] = ambiguity_note
            row["ambiguitat"] = ""
        component = row.get("component")
        if component in {"potencia_pvpc_tram_sense_etiqueta", "energia_pvpc_tram_sense_etiqueta"}:
            if row.get("estat_extraccio") == "absent":
                row["estat_condicional"] = "no_activat"
                row["evidencia_condicional"] = "cap_tram_sense_etiqueta_extret"
            elif ambiguity_effective:
                row["estat_condicional"] = "indeterminat"
                row["evidencia_condicional"] = "tram_extret_sense_etiqueta_suficient"
            else:
                row["estat_condicional"] = "activat"
                row["evidencia_condicional"] = "tram_extret"
            continue
        if component not in _CONDITIONAL_CUES:
            continue
        row_status = row.get("estat_extraccio")
        if row_status == "no_aplicable_acreditat":
            state, evidence = "no_aplicable_acreditat", "no_aplicabilitat_explicita"
        elif row_status == "extret" and not ambiguity_effective:
            state, evidence = "activat", "component_extret"
        elif row_status == "ambiguu" or ambiguity_effective:
            state, evidence = "indeterminat", "component_present_ambiguu"
        elif _CONDITIONAL_NOT_APPLICABLE.get(component) and _CONDITIONAL_NOT_APPLICABLE[component].search(conditional_text):
            state, evidence = "no_aplicable_acreditat", "frase_explicita_no_aplicable"
        elif _conditional_cue_present(component, conditional_text):
            state, evidence = "indeterminat", "indici_textual_sense_import_inequivoc"
        else:
            state, evidence = "no_activat", "sense_indici_condicional"
        row["estat_condicional"] = state
        row["evidencia_condicional"] = evidence
    result = pd.DataFrame(rows, columns=COMPONENT_COLUMNS)
    if origen_data_emissio is not None:
        result["origen_data_emissio"] = origen_data_emissio
    if auditar_abast:
        result.attrs["linies_economiques_assignades"] = tuple(sorted(explained_lines))
    return result


def metadades_cmp03(
    page_texts: list[tuple[int, str]], *, companyia: str | None = None,
    comercialitzadora_emissora: str | None = None, origen_companyia: str | None = None,
) -> dict[str, Any]:
    """Deriva data, servei, emissora i plantilla sense confondre'n les dimensions."""
    text = "\n".join(value for _, value in page_texts)
    text = netejar_text_pdf_diagnostic(text)
    issue = extreure_data_emissio_explicita(text)
    raw_family = str(companyia or "").strip()
    normalized_family = re.sub(r"[^a-z0-9]", "", raw_family.casefold())
    supplied_family = (
        "Endesa" if normalized_family == "endesa" else
        "Naturgy" if normalized_family == "naturgy" else None
    )
    input_category = (
        "absent" if not raw_family else
        "endesa" if supplied_family == "Endesa" else
        "naturgy" if supplied_family == "Naturgy" else "valor_no_reconegut"
    )
    family = supplied_family or ""
    text_folded = text.casefold()
    if not family:
        if re.search(r"endesa", text_folded):
            family, family_evidence = "Endesa", "mencio_endesa"
        elif re.search(r"energ[ií]a\s+xxi", text_folded):
            family, family_evidence = "Endesa", "mencio_energia_xxi"
        elif re.search(r"naturgy", text_folded):
            family, family_evidence = "Naturgy", "mencio_naturgy"
        else:
            family = "desconeguda"
            family_evidence = (
                "emissora_gas_power_sense_familia_parser"
                if re.search(r"gas\s*&\s*power|gas\s+y\s+power", text_folded)
                else "signatura_familia_absent"
            )
        family_origin = "deteccio_automatica_pdf" if family != "desconeguda" else "indeterminada"
    else:
        family_origin = str(origen_companyia or "entrada_explicita").strip().casefold()
        if family_origin not in {"seleccio_manual", "metadades_drive", "metadades_font", "entrada_explicita"}:
            family_origin = "entrada_explicita"
        family_evidence = "familia_entrada_explicita_validada"
    service = "Electricitat" if family.casefold() == "endesa" else (
        "Gas" if family.casefold() == "naturgy" else None
    )
    if comercialitzadora_emissora:
        issuer = comercialitzadora_emissora
    elif re.search(r"energ[ií]a\s+xxi", text_folded):
        issuer = "Energía XXI"
    elif re.search(r"gas\s*&\s*power|gas\s+y\s+power", text_folded):
        issuer = "Gas & Power"
    elif family.casefold() == "endesa":
        issuer = "Endesa"
    elif family.casefold() == "naturgy":
        issuer = "Naturgy"
    else:
        issuer = None
    if family.casefold() == "endesa" and re.search(r"tempo\s+happy|happy", text_folded):
        template = "plantilla-endesa-tempo-happy"
    elif (family.casefold() == "endesa" and issuer == "Energía XXI"
          and re.search(r"\bpvpc\b|peajes\s+de\s+transporte", text_folded)):
        template = "plantilla-energia-xxi-pvpc"
    elif family.casefold() == "naturgy" and re.search(r"rectificativa|rectifica|regulariza", text_folded):
        template = "plantilla-naturgy-rectificativa"
    elif (family.casefold() == "naturgy"
          and (re.search(r"t[eé]rmino\s+fijo", text_folded)
               or any(_NATURGY_TUR_LABEL.fullmatch(line.strip()) for _, page_text in page_texts
                      for line in page_text.splitlines()))
          and re.search(r"consumo\s+gas|per[ií]odo\s+de\s+\d", text_folded)
          and re.search(r"total\s+a\s+pagar", text_folded)):
        template = "plantilla-naturgy-gas-ordinaria-v1"
    else:
        template = None
    signatures = sorted(set(re.findall(
        r"energ[ií]a\s+xxi|total\s+a\s+pagar|fecha\s+de\s+cargo|periodo\s+de\s+consumo|t[eé]rmino\s+de\s+energ[ií]a|naturgy|endesa",
        text, re.IGNORECASE,
    )))
    if template is None:
        template = "plantilla-" + hashlib.sha256(
            (f"{family.casefold()}|{service}|{issuer}|pages={len(page_texts)}|" +
             "|".join(value.casefold() for value in signatures)).encode("utf-8")
        ).hexdigest()[:12]
    if pd.isna(issue):
        sample = "data_emissio_absent_no_apta_per_ajust_empiric"
    elif issue <= pd.Timestamp("2026-02-28"):
        sample = "desenvolupament_fins_2026_02"
    elif pd.Timestamp("2026-05-01") <= issue <= pd.Timestamp("2026-10-31"):
        sample = "reserva_2026_05_10_exclosa_dajust"
    else:
        sample = "fora_tall_desenvolupament"
    return {
        "plantilla_id": template, "data_emissio": issue, "mostra_temporal": sample,
        "origen_data_emissio": "etiqueta_pdf" if pd.notna(issue) else "no_acreditada",
        "companyia_grup": family, "servei": service,
        "comercialitzadora_emissora": issuer,
        "origen_familia_parser": family_origin,
        "evidencia_familia_parser": family_evidence,
        "categoria_companyia_entrada": input_category,
    }


def aplicar_data_emissio_confirmada(metadata: dict[str, Any], value: Any) -> tuple[dict[str, Any], bool]:
    """Aplica una data comunicada/editada sense presentar-la com a extracció PDF."""
    result = dict(metadata)
    raw = str(value or "").strip()
    if not raw:
        return result, True
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return result, False
    issue = pd.to_datetime(raw, errors="coerce", dayfirst=False)
    if pd.isna(issue):
        return result, False
    current = pd.to_datetime(result.get("data_emissio"), errors="coerce")
    if pd.notna(current) and issue.normalize() == current.normalize():
        return result, True
    result["data_emissio"] = issue
    result["origen_data_emissio"] = "confirmada_manual"
    if issue <= pd.Timestamp("2026-02-28"):
        result["mostra_temporal"] = "desenvolupament_fins_2026_02"
    elif pd.Timestamp("2026-05-01") <= issue <= pd.Timestamp("2026-10-31"):
        result["mostra_temporal"] = "reserva_2026_05_10_exclosa_dajust"
    else:
        result["mostra_temporal"] = "fora_tall_desenvolupament"
    return result, True


def construir_diagnostic_cmp03(
    components_df: pd.DataFrame, page_blocks: list[dict[str, Any]], *,
    document_id: str, companyia: str, plantilla_id: str,
    data_emissio: Any = None, tall_desenvolupament="2026-02-28",
) -> pd.DataFrame:
    """Construeix context econòmic minim sense retornar text lliure del PDF.

    Manté tokens numèrics/unitats i coordenades relatives dels blocs, però
    substitueix qualsevol altra paraula per cues reconegudes. Això permet
    revisar etiquetes i imports sense exposar adreces, noms ni identificadors.
    """
    columns = ["document_id", "companyia", "plantilla_id", "data_emissio",
               "mostra_temporal", "component", "rol_valor", "valor_original", "valor_numeric",
               "unitat", "estat_extraccio", "estat_valor", "seccio_economica", "familia_context",
               "pagina", "posicio_x_relativa", "posicio_y_relativa", "cues_economiques",
               "tokens_numerics", "unitats", "motiu_absencia"]
    if not isinstance(components_df, pd.DataFrame) or components_df.empty:
        return pd.DataFrame(columns=columns)
    cue_patterns = {
        "total_factura": r"total\s+a\s+pagar|total\s+factura|importe\s+total|importe\s+factura",
        "subtotal_iva": r"total\s+iva|subtotal|iva",
        "base_imposable": r"base\s+imponible|base\s+imposable",
        "percentatge_iva": r"\biva\b",
        "iva": r"\biva\b",
        "terme_potencia": r"t[eé]rmino\s+de\s+potencia|potencia\s+facturada",
        "potencia_contractada": r"potencia\s+contratada|pot[eè]ncia\s+contractada",
        "terme_energia": r"t[eé]rmino\s+de\s+energ[ií]a|energia\s+facturada|consumo\s+de\s+energ[ií]a",
        "energia_happy": r"happy",
        "energia_resto": r"resto\s+(?:de\s+)?horas|resta\s+(?:d['’ ]hores)?",
        "energia_punta": r"punta|p1",
        "energia_llano": r"llano|pla|p2",
        "energia_valle": r"valle|vall|p3",
        "terme_fix": r"t[eé]rmino\s+fijo|cuota\s+fija",
        "terme_variable": r"t[eé]rmino\s+variable|consumo\s+facturado",
        "preu_unitari": r"precio|preu|€\s*/",
        "factor_conversio": r"factor\s+de\s+conversi[oó]n|m3\s+a\s+kwh",
        "regularitzacio": r"regularizaci[oó]n|regularitzaci[oó]|ajuste",
        "abonament": r"abono|abonament|devoluci[oó]n",
        "descompte": r"descuento|descompte|bonificaci[oó]n",
        "lloguer_comptador": r"alquiler|lloguer|contador|comptador",
        "impost_electric": r"impuesto.*electricidad|impost.*electricitat",
        "impost_hidrocarburs": r"hidrocarburos|hidrocarburs",
        "quantitat_impost_hidrocarburs": r"hidrocarburos|hidrocarburs",
        "preu_unitari_impost_hidrocarburs": r"hidrocarburos|hidrocarburs",
        "altres_carregs": r"otros\s+cargos|altres\s+c[aà]rrecs|peajes|peatges|cargos\s+regulados",
    }
    issue = pd.to_datetime(data_emissio, errors="coerce")
    cutoff = pd.to_datetime(tall_desenvolupament, errors="coerce")
    if pd.isna(issue):
        sample = "data_emissio_absent_no_apta_per_ajust_empiric"
    elif issue <= cutoff:
        sample = "desenvolupament_fins_2026_02"
    elif pd.Timestamp("2026-05-01") <= issue <= pd.Timestamp("2026-10-31"):
        sample = "reserva_2026_05_10_exclosa_dajust"
    else:
        sample = "fora_tall_desenvolupament"
    rows = []
    for _, component in components_df.iterrows():
        state = component.get("estat_extraccio")
        name = str(component.get("component") or "")
        pattern = cue_patterns.get(name)
        if not pattern:
            continue
        for block in page_blocks:
            text = str(block.get("text") or "")
            matches = list(re.finditer(pattern, text, re.IGNORECASE))
            if not matches:
                continue
            numeric_matches = []
            for number_match in _NUMBER_TOKEN_RE.finditer(text):
                token = number_match.group(1)
                # Evitem exportar identificadors numèrics llargs del bloc.
                if sum(character.isdigit() for character in token) <= 9:
                    numeric_matches.append((number_match.start(1), token))
            numeric_tokens = [value for _, value in numeric_matches]
            units = sorted({match.group(0) for match in re.finditer(
                r"(?:\b(?:EUR|€|kWh|kW|m3|m³|kW\s*/\s*(?:dia|day)|dies|d[ií]as)\b|%)",
                text, re.IGNORECASE,
            )})
            cues = sorted({match.group(0).casefold() for match in matches})
            bbox = block.get("bbox") or ()
            page_width = _finite(block.get("page_width"))
            page_height = _finite(block.get("page_height"))
            x = _finite(bbox[0]) if len(bbox) >= 1 else None
            y = _finite(bbox[1]) if len(bbox) >= 2 else None
            rows.append({
                "document_id": document_id, "companyia": companyia,
                "plantilla_id": plantilla_id, "data_emissio": issue if pd.notna(issue) else pd.NaT,
                "mostra_temporal": sample, "component": name,
                "rol_valor": component.get("rol_valor"),
                "valor_original": component.get("valor_original"),
                "valor_numeric": component.get("valor_numeric"),
                "unitat": component.get("unitat"),
                "estat_extraccio": state, "estat_valor": component.get("estat_valor"),
                "seccio_economica": component.get("grup_agregacio"),
                "familia_context": (
                    "resum_documental" if name == "total_factura" else
                    "parametre_o_quantitat" if component.get("rol_valor") in {"quantitat", "preu_unitari", "factor_conversio"} else
                    "detall_tarifari" if component.get("nivell_agregacio") == "subcomponent" else
                    "detall_economic"
                ),
                "pagina": block.get("pagina"),
                "posicio_x_relativa": x / page_width if x is not None and page_width else None,
                "posicio_y_relativa": y / page_height if y is not None and page_height else None,
                "cues_economiques": " | ".join(cues),
                "tokens_numerics": " | ".join(numeric_tokens), "unitats": " | ".join(units),
                "motiu_absencia": component.get("motiu_absencia"),
            })
    result = pd.DataFrame(rows, columns=columns)
    return result.drop_duplicates(subset=columns, keep="first").reset_index(drop=True)


def _row(document_id, companyia, service, nature, cause, page, component, group, level,
         role, original, number, unit, label, status, reason, ambiguity, issue, available, duplicate,
         *, estat_valor=None, unitat_original=None, origen_seccio=None, linia_origen=None,
         tram_id=None, quantitat=None, unitat_quantitat=None, preu_unitari=None,
         unitat_preu=None, dies=None, procedencia_extraccio=None, divisor_temporal=None,
         unitat_divisor=None, factor_multiplicatiu=None, metode_ponderacio=None,
         origen_data_emissio=None, import_calculat_eur=None, diferencia_calculada_eur=None,
         estat_validacio_aritmetica=None, ambiguitat_efectiva=None,
         observacions=None, estat_condicional=None, evidencia_condicional=None):
    include = role == "component" and status == "extret"
    return {
        "document_id": document_id, "companyia": companyia, "servei": service,
        "naturalesa_documental": nature, "causa_documental": cause, "pagina": page,
        "component": component, "grup_agregacio": group, "nivell_agregacio": level,
        "rol_valor": role, "valor_original": original, "valor_numeric": number,
        "unitat": unit, "unitat_original": unitat_original if unitat_original is not None else unit,
        "etiqueta_origen": label, "estat_extraccio": status,
        "estat_valor": estat_valor or ("zero_explictit" if number is not None and number == 0 else status),
        "motiu_absencia": reason, "ambiguitat": ambiguity,
        "ambiguitat_efectiva": (
            bool(ambiguitat_efectiva) if ambiguitat_efectiva is not None
            else status == "ambiguu" or estat_valor == "ambiguu"
        ),
        "observacions": observacions, "estat_condicional": estat_condicional,
        "evidencia_condicional": evidencia_condicional,
        "data_emissio": issue, "data_disponibilitat": available,
        "duplicat_exclos": bool(duplicate), "incloure_en_reconstruccio": include,
        "origen_seccio": origen_seccio, "linia_origen": linia_origen, "tram_id": tram_id,
        "quantitat": quantitat, "unitat_quantitat": unitat_quantitat,
        "preu_unitari": preu_unitari, "unitat_preu": unitat_preu, "dies": dies,
        "procedencia_extraccio": procedencia_extraccio,
        "naturalesa_documental_local": nature, "causa_documental_local": cause,
        "divisor_temporal": divisor_temporal, "unitat_divisor": unitat_divisor,
        "factor_multiplicatiu": factor_multiplicatiu, "metode_ponderacio": metode_ponderacio,
        "origen_data_emissio": origen_data_emissio,
        "import_calculat_eur": import_calculat_eur,
        "diferencia_calculada_eur": diferencia_calculada_eur,
        "estat_validacio_aritmetica": estat_validacio_aritmetica,
    }


def reconstruir_total_des_de_components(components_df: pd.DataFrame | None) -> pd.DataFrame:
    """Compara total amb components sense sumar total/subtotal ni duplicar grups.

    La suma i la completesa es mantenen separades. Només s'avaluen components
    del contracte d'una plantilla coneguda; el recompte genèric no assumeix
    que altres serveis o estructures tarifàries siguin aplicables.
    """
    columns = ["document_id", "companyia", "total_documental_eur", "components_extrets_eur",
               "diferencia_documental_menys_components_eur", "components_incloses",
               "components_absents_o_ambigus", "components_repetits_ambigus",
               "components_energia_superposats_ambigus", "totals_repetits_deduplicats",
               "totals_ambigus", "plantilla_id", "naturalesa_documental",
               "components_obligatoris_contracte", "components_condicionals_contracte",
               "components_no_aplicables_acreditats", "components_absents_contracte",
               "components_ambigus_contracte", "components_condicionals_pendents",
               "components_condicionals_estat", "components_condicionals_no_activats",
               "components_condicionals_no_aplicables",
               "components_zero_explicits",
               "coincidencia_monetaria", "completesa_components_exigibles",
               "completesa_monetaria", "completesa_parametres_model",
               "aptitud_potencial_modelitzacio", "parametres_model_absents", "estat_reconstruccio"]
    if not isinstance(components_df, pd.DataFrame) or components_df.empty:
        return pd.DataFrame(columns=columns)
    def profile_for(company, template, nature):
        template = str(template or "").casefold()
        nature = str(nature or "").casefold()
        if company.casefold() == "naturgy" and (
            template == "plantilla-naturgy-gas-ordinaria-v1"
        ) and nature == "ordinaria":
            return {
                "required": ("terme_fix", "terme_variable_tram", "impost_hidrocarburs", "lloguer_comptador", "iva"),
                "conditional": ("regularitzacio", "abonament", "descompte", "altres_carregs", "interessos_moratoris"),
                "parameters": {
                    "terme_fix": ("dies", "preu_unitari"), "terme_variable_tram": ("quantitat", "preu_unitari"),
                    "impost_hidrocarburs": ("quantitat", "preu_unitari"), "lloguer_comptador": ("dies", "preu_unitari"),
                    "iva": ("base_imposable", "percentatge_iva"),
                },
            }
        if company.casefold() == "naturgy" and nature == "rectificativa":
            return {
                "required": ("terme_variable_tram", "impost_hidrocarburs", "iva"),
                "conditional": ("terme_fix", "lloguer_comptador", "regularitzacio", "abonament", "descompte", "altres_carregs", "interessos_moratoris"),
                "parameters": {
                    "terme_variable_tram": ("quantitat", "preu_unitari"),
                    "impost_hidrocarburs": ("quantitat", "preu_unitari"),
                    "iva": ("base_imposable", "percentatge_iva"),
                },
            }
        if company.casefold() == "endesa" and template == "plantilla-endesa-tempo-happy":
            return {
                "required": ("potencia_punta", "potencia_valle", "energia_happy", "energia_resto", "bo_social", "lloguer_comptador", "impost_electric", "iva"),
                "conditional": ("descompte", "regularitzacio", "abonament", "altres_carregs"),
                "parameters": {
                    "potencia_punta": ("quantitat", "preu_unitari", "dies"),
                    "potencia_valle": ("quantitat", "preu_unitari", "dies"),
                    "energia_happy": ("quantitat", "preu_unitari"), "energia_resto": ("quantitat", "preu_unitari"),
                    "bo_social": ("dies", "preu_unitari"), "lloguer_comptador": ("dies", "preu_unitari"),
                    "impost_electric": ("base_imposable", "percentatge_impost_electric"),
                    "iva": ("base_imposable", "percentatge_iva"),
                },
            }
        if company.casefold() == "endesa" and template == "plantilla-energia-xxi-pvpc":
            return {
                "required": ("terme_potencia", "terme_energia", "cost_energia", "bo_social", "lloguer_comptador", "impost_electric", "iva"),
                "conditional": (
                    "potencia_pvpc_p1", "potencia_pvpc_p3", "potencia_pvpc_tram_sense_etiqueta",
                    "energia_pvpc_p1", "energia_pvpc_p3", "energia_pvpc_tram_sense_etiqueta",
                ),
                "parameters": {
                    "potencia_pvpc_p1": ("quantitat", "preu_unitari", "dies", "divisor_temporal"),
                    "potencia_pvpc_p3": ("quantitat", "preu_unitari", "dies", "divisor_temporal"),
                    "potencia_pvpc_tram_sense_etiqueta": ("quantitat", "preu_unitari", "dies", "divisor_temporal"),
                    "energia_pvpc_p1": ("quantitat", "preu_unitari"),
                    "energia_pvpc_p3": ("quantitat", "preu_unitari"),
                    "energia_pvpc_tram_sense_etiqueta": ("quantitat", "preu_unitari"),
                    "bo_social": ("dies", "preu_unitari", "factor_multiplicatiu"),
                    "lloguer_comptador": ("dies", "preu_unitari"),
                    "impost_electric": ("base_imposable", "percentatge_impost_electric"),
                    "iva": ("base_imposable", "percentatge_iva"),
                },
            }
        return None

    rows = []
    for (doc, company), group in components_df.groupby(["document_id", "companyia"], dropna=False, sort=False):
        template = group["plantilla_id"].dropna().astype(str).iloc[0] if "plantilla_id" in group and group["plantilla_id"].notna().any() else None
        nature = group["naturalesa_documental"].dropna().astype(str).iloc[0] if "naturalesa_documental" in group and group["naturalesa_documental"].notna().any() else None
        profile = profile_for(str(company), template, nature)
        totals = pd.to_numeric(
            group.loc[group["rol_valor"].eq("total") & group["estat_extraccio"].eq("extret"), "valor_numeric"],
            errors="coerce",
        ).dropna()
        unique_totals = totals.drop_duplicates()
        total = float(unique_totals.iloc[0]) if len(unique_totals) == 1 else None
        repeated_totals = max(0, int(len(totals) - len(unique_totals))) if len(unique_totals) == 1 else 0
        ambiguous_totals = int(len(unique_totals) > 1)
        values = group.loc[group["rol_valor"].eq("component") & group["estat_extraccio"].eq("extret")].copy()
        # Quan una etiqueta apareix al resum i al detall, el detall és la
        # font additiva; el resum continua traçable però no entra al total.
        if "origen_seccio" in values.columns:
            detailed_components = set(values.loc[
                values["origen_seccio"].astype("string").str.startswith("detall", na=False), "component"
            ])
            summary_duplicate = (
                values["origen_seccio"].eq("resum") & values["component"].isin(detailed_components)
            )
            values = values.loc[~summary_duplicate].copy()
        if "tram_id" in values.columns:
            values = values.drop_duplicates(subset=["component", "tram_id"], keep="first")
        additive_components = {
            "energia_resto", "lloguer_comptador", "terme_variable_tram",
            "potencia_punta", "potencia_valle", "bo_social",
            "potencia_pvpc_p1", "potencia_pvpc_p2", "potencia_pvpc_p3",
            "potencia_pvpc_tram_sense_etiqueta", "energia_pvpc_p1", "energia_pvpc_p2",
            "energia_pvpc_p3", "energia_pvpc_tram_sense_etiqueta",
        }
        repeated_components = values["component"].value_counts()
        repeated_components = set(
            repeated_components[repeated_components.gt(1)].index
        ) - additive_components
        repeated_count = int(values["component"].isin(repeated_components).sum())
        values = values.loc[~values["component"].isin(repeated_components)].copy()
        energy_component_set = {"energia_happy", "energia_resto", "energia_punta", "energia_llano", "energia_valle"}
        energy_values = values.loc[values["component"].isin(energy_component_set)]
        families = {
            "happy_or_resto" if component in {"energia_happy", "energia_resto"} else "periods_tariff"
            for component in energy_values["component"]
        }
        overlapping_energy_count = 0
        if len(families) > 1:
            overlapping_energy_count = len(energy_values)
            values = values.loc[~values["component"].isin(energy_component_set)].copy()
        # Si hi ha desglossament per període, preval sobre el terme agregat.
        for aggregate in values.loc[values["nivell_agregacio"].eq("agregat"), "grup_agregacio"].dropna().unique():
            if (values["grup_agregacio"].eq(aggregate)
                    & values["nivell_agregacio"].eq("subcomponent")).any():
                values = values.loc[~(values["grup_agregacio"].eq(aggregate) & values["nivell_agregacio"].eq("agregat"))]
        component_total = float(pd.to_numeric(values["valor_numeric"], errors="coerce").sum(min_count=1)) if not values.empty else None
        required = tuple(profile["required"]) if profile else ()
        conditional = tuple(profile["conditional"]) if profile else ()
        contract_components = required + conditional

        def component_state(name):
            current = group.loc[group["component"].eq(name)]
            states = set(current["estat_extraccio"].dropna().astype(str))
            if "extret" in states:
                extracted = current.loc[current["estat_extraccio"].eq("extret")]
                effective = (
                    extracted["ambiguitat_efectiva"].fillna(False).astype(bool)
                    if "ambiguitat_efectiva" in extracted
                    else pd.Series(False, index=extracted.index)
                )
                if effective.any() or "ambiguu" in set(extracted.get("estat_valor", pd.Series(dtype=str)).dropna().astype(str)):
                    return "ambiguu"
                return "extret"
            if "no_aplicable_acreditat" in states:
                return "no_aplicable_acreditat"
            if "ambiguu" in states:
                return "ambiguu"
            return "absent"

        states = {name: component_state(name) for name in contract_components}
        missing_required = tuple(name for name in required if states[name] == "absent")
        ambiguous_required = tuple(name for name in required if states[name] == "ambiguu")
        def conditional_state(name):
            current = group.loc[group["component"].eq(name)]
            if "estat_condicional" in current:
                supplied = tuple(current["estat_condicional"].dropna().astype(str))
                if "indeterminat" in supplied:
                    return "indeterminat"
                if "activat" in supplied:
                    return "activat"
                if "no_aplicable_acreditat" in supplied:
                    return "no_aplicable_acreditat"
                if "no_activat" in supplied:
                    return "no_activat"
            if (template == "plantilla-energia-xxi-pvpc"
                    and name in {"potencia_pvpc_tram_sense_etiqueta", "energia_pvpc_tram_sense_etiqueta"}
                    and current.empty):
                # El contracte PVPC inclou trams sense etiqueta només quan apareixen;
                # la seva absència és estructural, no un condicional indeterminat.
                return "no_activat"
            state = states[name]
            if state == "extret":
                return "activat"
            if state == "no_aplicable_acreditat":
                return "no_aplicable_acreditat"
            # Esquemes antics no contenen evidència negativa suficient per
            # concloure que un condicional no estava activat.
            return "indeterminat"

        conditional_states = {name: conditional_state(name) for name in conditional}
        pending_conditional = tuple(
            name for name in conditional
            if conditional_states[name] in {"activat", "indeterminat"}
            and states[name] in {"absent", "ambiguu"}
        )
        missing_conditional = tuple(name for name in pending_conditional if states[name] == "absent")
        ambiguous_conditional = tuple(name for name in pending_conditional if states[name] == "ambiguu")
        unresolved_conditional = pending_conditional
        not_applicable = tuple(name for name in contract_components if states[name] == "no_aplicable_acreditat")
        conditional_not_activated = tuple(name for name in conditional if conditional_states[name] == "no_activat")
        conditional_not_applicable = tuple(name for name in conditional if conditional_states[name] == "no_aplicable_acreditat")
        conditional_state_summary = tuple((name, conditional_states[name]) for name in conditional)
        explicit_zero = tuple(sorted(set(
            group.loc[group["component"].isin(contract_components)
                      & group["estat_valor"].eq("zero_explictit"), "component"].dropna().astype(str)
        )))
        applicable_absent_ambiguous = tuple(sorted(set(
            missing_required + missing_conditional + ambiguous_required + ambiguous_conditional
        )))
        absent = len(applicable_absent_ambiguous) + repeated_count + overlapping_energy_count if profile else None

        param_missing = []
        if profile:
            for name, required_fields in profile["parameters"].items():
                if name in conditional and conditional_states[name] != "activat":
                    # Camps condicionals indeterminats ja bloquegen la completesa
                    # contractual; no inventem camps/quantitats per components absents.
                    continue
                selected_rows = group.loc[group["component"].eq(name) & group["rol_valor"].eq("component")
                                          & group["estat_extraccio"].eq("extret")]
                if "origen_seccio" in selected_rows.columns:
                    has_detail = selected_rows["origen_seccio"].astype("string").str.startswith("detall", na=False).any()
                    if has_detail:
                        selected_rows = selected_rows.loc[
                            selected_rows["origen_seccio"].astype("string").str.startswith("detall", na=False)
                        ]
                if selected_rows.empty:
                    param_missing.append(f"{name}:component")
                    continue
                for field in required_fields:
                    if field in {"base_imposable", "percentatge_iva", "percentatge_impost_electric"}:
                        roles = group.loc[group["component"].eq(field) & group["estat_extraccio"].eq("extret")]
                        if roles.empty:
                            param_missing.append(f"{name}:{field}")
                    elif field == "divisor_temporal":
                        if "divisor_temporal" not in selected_rows or selected_rows["divisor_temporal"].isna().any():
                            param_missing.append(f"{name}:{field}")
                    elif selected_rows[field].isna().any() if field in selected_rows else True:
                        param_missing.append(f"{name}:{field}")
        diff = total - component_total if total is not None and component_total is not None else None
        monetary_match = "no_comparable" if diff is None else "coincideix" if abs(diff) <= 0.005 else "diferencia"
        required_complete = bool(profile) and not missing_required and not ambiguous_required
        if not profile:
            monetary_status = "no_identificada"
            parameter_status = "no_identificada"
        elif (missing_required or ambiguous_required or unresolved_conditional or diff is None
              or abs(diff) > 0.005 or repeated_count or overlapping_energy_count or ambiguous_totals):
            monetary_status = "parcial_no_concloent"
            parameter_status = "incompleta" if param_missing else "completa"
        else:
            monetary_status = "completa_per_contracte"
            parameter_status = "incompleta" if param_missing else "completa"
        reconstruction_state = (
            "completa_per_contracte" if monetary_status == "completa_per_contracte"
            else "parcial_no_concloent" if total is not None or component_total is not None
            else "no_disponible"
        )
        rows.append({"document_id": doc, "companyia": company, "total_documental_eur": total,
                     "components_extrets_eur": component_total,
                     "diferencia_documental_menys_components_eur": diff,
                     "components_incloses": int(len(values)), "components_absents_o_ambigus": absent,
                     "components_repetits_ambigus": repeated_count,
                     "components_energia_superposats_ambigus": overlapping_energy_count,
                      "totals_repetits_deduplicats": repeated_totals,
                      "totals_ambigus": ambiguous_totals,
                     "plantilla_id": template, "naturalesa_documental": nature,
                     "components_obligatoris_contracte": required,
                     "components_condicionals_contracte": conditional,
                     "components_no_aplicables_acreditats": not_applicable,
                     "components_absents_contracte": missing_required + missing_conditional,
                     "components_ambigus_contracte": ambiguous_required + ambiguous_conditional,
                     "components_condicionals_pendents": unresolved_conditional,
                     "components_condicionals_estat": conditional_state_summary,
                     "components_condicionals_no_activats": conditional_not_activated,
                     "components_condicionals_no_aplicables": conditional_not_applicable,
                     "components_zero_explicits": explicit_zero,
                     "coincidencia_monetaria": monetary_match,
                     "completesa_components_exigibles": "no_identificada" if not profile else "completa" if required_complete else "incompleta",
                     "completesa_monetaria": monetary_status,
                     "completesa_parametres_model": parameter_status,
                     "aptitud_potencial_modelitzacio": (
                         "no_identificada" if not profile else
                         "requereix_revisio_total_ambigu" if ambiguous_totals else
                         "requereix_revisio_total_no_identificat" if total is None else
                         "incompleta" if param_missing else
                         "requereix_revisio_d_etiquetes" if ambiguous_conditional or ambiguous_required else
                         "parametres_disponibles_per_estudi" if monetary_status == "completa_per_contracte"
                         else "requereix_revisio_reconstruccio"
                     ),
                     "parametres_model_absents": tuple(sorted(set(param_missing))),
                     "estat_reconstruccio": reconstruction_state})
    return pd.DataFrame(rows, columns=columns)
