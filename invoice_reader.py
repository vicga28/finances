"""
invoice_reader.py

Lectura de factures de Google Drive per al projecte de previsions.
Primera versió: Gas (Naturgy) i Electricitat (Endesa / Energía XXI).

Privacitat:
- Els PDFs es descarreguen en memòria.
- El text complet només existeix temporalment durant l'extracció.
- No es desa ni es mostra el text complet del PDF.
- Només es retornen camps estructurats i avisos tècnics.
- No s'eliminen duplicats: cada PDF és un registre independent.

Dependències:
    pip install google-api-python-client pymupdf pandas streamlit
"""

from __future__ import annotations

import io
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
import hashlib
import streamlit as st

import fitz  # PyMuPDF
import pandas as pd
import streamlit as st
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build


DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
FOLDER_MIME = "application/vnd.google-apps.folder"
PDF_MIME = "application/pdf"

SPANISH_MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

OUTPUT_COLUMNS = [
    "servei", "companyia", "numero_factura",
    "data_emissio", "data_carrec", "data_inici", "data_fi",
    "dies_facturats",

    # Consum facturat
    "consum", "unitat_consum", "tipus_lectura",

    # Lectures acumulades del comptador
    "lectura_anterior_valor",
    "lectura_anterior_tipus",
    "lectura_actual_valor",
    "lectura_actual_tipus",

    "import_total", "origen_import_total", "import_fix", "import_variable",
    "fitxer_nom", "fitxer_id", "hash_pdf",
    "tipus_factura", "classificacio_document", "causa_ajust_documental",
    "estat_classificacio_documental", "qualitat_consum",
    "origen_data_carrec_prevista",
    "consum_apte_model_base",
    "estat_extraccio", "observacions", "possible_duplicat",

    "lectures",

    # Camps específics d'electricitat
    "consum_happy_kwh",
    "consum_resto_kwh",
    "qualitat_dada_horaria",
    "lectures_electricitat",

    # Camps específics d'aigua
    "base_facturacio",
    "lectures_aigua",
    "import_factura_aigua",
    "import_subministrament_aigua",
    "import_quota_servei_aigua",
    "import_consum_variable_aigua",
    "consum_m3_detall_subministrament",
    "preu_mitja_variable_aigua_eur_m3",
    "trams_consum_aigua",
    "estat_detall_subministrament",
    "import_canon_aigua",
    "import_clavegueram",
    "import_iva_aigua",
    "import_residus",
    "import_tmtr",

    "consum_p1_kwh",
    "consum_p2_kwh",
    "consum_p3_kwh",
]


# ---------------------------------------------------------------------
# GOOGLE DRIVE
# ---------------------------------------------------------------------

def get_drive_service():
    """Connecta amb Drive utilitzant el compte de servei ja configurat."""
    credentials_dict = {
        "type": st.secrets["type"],
        "project_id": st.secrets["project_id"],
        "private_key_id": st.secrets["private_key_id"],
        "private_key": st.secrets["private_key"].replace("\\n", "\n"),
        "client_email": st.secrets["client_email"],
        "client_id": st.secrets["client_id"],
        "auth_uri": st.secrets["auth_uri"],
        "token_uri": st.secrets["token_uri"],
        "auth_provider_x509_cert_url": st.secrets["auth_provider_x509_cert_url"],
        "client_x509_cert_url": st.secrets["client_x509_cert_url"],
    }

    credentials = Credentials.from_service_account_info(
        credentials_dict,
        scopes=[DRIVE_READONLY_SCOPE],
    )
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def get_drive_children(service, folder_id: str) -> list[dict]:
    """Retorna tots els elements directament dins d'una carpeta."""
    items = []
    page_token = None

    while True:
        response = service.files().list(
            q=f"'{folder_id}' in parents and trashed=false",
            fields="nextPageToken,files(id,name,mimeType,modifiedTime,size)",
            pageSize=1000,
            pageToken=page_token,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
            corpora="allDrives",
        ).execute()

        items.extend(response.get("files", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    return items


def get_service_company(folder_name: str) -> tuple[str, str]:
    """
    Extreu servei i companyia de noms com:
        Gas (Naturgy)
        Electricitat (Endesa)
    """
    match = re.match(r"^\s*(.*?)\s*\((.*?)\)\s*$", folder_name)
    if match:
        return match.group(1).strip(), match.group(2).strip()

    return folder_name.strip(), ""

def normalize_key(value: str) -> str:
    """Normalitza text per comparar noms sense accents ni diferències de caixa."""
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(
        char for char in value
        if not unicodedata.combining(char)
    )
    return re.sub(r"\s+", " ", value).strip().lower()


def list_invoice_pdfs(service, root_folder_id: str) -> list[dict]:
    """
    Busca recursivament PDFs de:
    - Gas / Naturgy
    - Electricitat / Endesa
    - Aigua / Aigües de Barcelona

    Exclou la resta de serveis.
    """
    root_items = get_drive_children(service, root_folder_id)
    results = []

    for folder in root_items:
        if folder.get("mimeType") != FOLDER_MIME:
            continue

        servei, companyia = get_service_company(folder["name"])
        normalized = normalize_key(f"{servei} {companyia}")

        is_naturgy = (
            "gas" in normalized
            and "naturgy" in normalized
        )

        is_endesa = (
            "electricitat" in normalized
            and "endesa" in normalized
        )

        is_aigua = (
            "aigua" in normalized
            and "agbar" in normalized
        )

        if not (is_naturgy or is_endesa or is_aigua):
            continue

        pending = [folder]

        while pending:
            current = pending.pop()

            for item in get_drive_children(service, current["id"]):

                if item.get("mimeType") == FOLDER_MIME:
                    pending.append(item)

                elif item.get("mimeType") == PDF_MIME:
                    results.append({
                        "servei": servei,
                        "companyia": companyia,
                        "fitxer_nom": item["name"],
                        "fitxer_id": item["id"],
                        "modified_time": item.get("modifiedTime"),
                        "size": item.get("size"),
                    })

    return sorted(
        results,
        key=lambda x: (
            x["servei"],
            x["fitxer_nom"].lower(),
            x["fitxer_id"],
        ),
    )


def download_pdf_bytes(service, file_id: str) -> bytes:
    """Descarrega el PDF a memòria; no crea cap fitxer local."""
    return service.files().get_media(
        fileId=file_id,
        supportsAllDrives=True,
    ).execute()


# ---------------------------------------------------------------------
# TEXT EXTRACTION AND NORMALIZATION
# ---------------------------------------------------------------------

def normalize_reading_type(value):
    value = str(value or "").strip().lower()

    if value in {"real", "facilitada"}:
        return "real"

    if value in {"estimada", "estimado", "estimada"}:
        return "estimada"

    if not value:
        return "no_identificada"

    return value

def normalize_text(value: str) -> str:
    """Normalitza text per a cerques; no desa ni mostra dades del PDF."""
    value = unicodedata.normalize("NFKC", value or "")
    value = value.replace("\xa0", " ").replace("\u202f", " ")
    value = value.replace("\r", "\n")
    value = re.sub(r"[ \t]+", " ", value)
    return value


def extract_pdf_text(pdf_bytes: bytes) -> tuple[str, int]:
    """Extreu text de totes les pàgines del PDF."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
        pages = [page.get_text("text") for page in document]
        return normalize_text("\n".join(pages)), len(document)


def compact_text(text: str) -> str:
    """Versió en una sola línia per facilitar expressions regulars."""
    return re.sub(r"\s+", " ", normalize_text(text)).strip()


# ---------------------------------------------------------------------
# FIELD PARSERS
# ---------------------------------------------------------------------

DATE_PATTERN = (
    r"(\d{1,2}\s+de\s+[A-Za-zÁÉÍÓÚÜáéíóúü]+\s+de\s+\d{4}"
    r"|\d{1,2}[./-]\d{1,2}[./-]\d{4})"
)


def parse_date(value: str | None) -> date | None:
    if not value:
        return None

    value = value.strip().lower()
    value = re.sub(r"\s+", " ", value)

    match = re.fullmatch(
        r"(\d{1,2})\s+de\s+([a-záéíóúü]+)\s+de\s+(\d{4})", value
    )
    if match:
        day = int(match.group(1))
        month = SPANISH_MONTHS.get(match.group(2))
        year = int(match.group(3))
        if month:
            try:
                return date(year, month, day)
            except ValueError:
                return None

    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass

    return None


def first_date(pattern: str, text: str, flags=re.IGNORECASE) -> date | None:
    match = re.search(pattern, text, flags)
    return parse_date(match.group(1)) if match else None


def parse_european_decimal(value: str | None) -> float | None:
    if not value:
        return None

    cleaned = value.strip().replace("€", "").replace(" ", "")
    cleaned = cleaned.replace(".", "").replace(",", ".")

    try:
        return float(Decimal(cleaned))
    except (InvalidOperation, ValueError):
        return None


def amount_after_label(
    text: str,
    label_pattern: str,
    max_chars: int = 450,
) -> float | None:
    """
    Busca un import amb símbol € després d'una etiqueta.
    Limita la cerca per reduir el risc d'agafar un altre import.
    """
    match = re.search(label_pattern, text, re.IGNORECASE)
    if not match:
        return None

    section = text[match.end():match.end() + max_chars]
    signe = r"[+\-\u2212\u2012\u2013\u2014\ufe63\uff0b\uff0d]"
    import_europeu = r"(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}"
    money = re.search(
        rf"(?<![\d.,])({signe}\s*)?({import_europeu})\s*€",
        section,
    )
    if not money:
        return None

    prefix_signe = (money.group(1) or "").strip()
    if prefix_signe:
        prefix_signe = prefix_signe.translate(str.maketrans({
            "−": "-", "‒": "-", "–": "-", "—": "-", "﹣": "-", "－": "-", "＋": "+",
        }))
    token = f"{prefix_signe}{money.group(2)}"
    return parse_european_decimal(token)


def parse_invoice_number(text: str) -> str | None:
    patterns = [
        r"N[º°o]\s*factura\s*:\s*([A-Z0-9-]+)",
        r"N[uú]mero\s+de\s+factura\s*:\s*([A-Z0-9-]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def parse_period_endesa(text: str) -> tuple[date | None, date | None, int | None]:
    match = re.search(
        rf"Periodo\s+de\s+consumo\s*:\s*{DATE_PATTERN}\s+a\s*{DATE_PATTERN}"
        rf"(?:\s*\((\d+)\s*d[ií]as?\))?",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None, None, None

    start = parse_date(match.group(1))
    end = parse_date(match.group(2))
    days = int(match.group(3)) if match.group(3) else None
    return start, end, days


def parse_period_naturgy(text: str) -> tuple[date | None, date | None, int | None]:
    match = re.search(
        rf"\bGas\s*:\s*Del\s*{DATE_PATTERN}\s*al\s*{DATE_PATTERN}",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None, None, None

    start = parse_date(match.group(1))
    end = parse_date(match.group(2))
    days = (end - start).days + 1 if start and end else None
    return start, end, days


def parse_consumption_endesa(text: str) -> float | None:
    patterns = [
        r"Su consumo en el periodo facturado ha sido\s*([\d.,]+)\s*kWh",
        r"consum(?:o)?\s+total\s*([\d.,]+)\s*kWh",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return parse_european_decimal(match.group(1))
    return None


def parse_consumption_naturgy(text: str) -> float | None:
    patterns = [
        r"Consumo\s+kWh\s*:\s*([\d.,]+)\s*kWh",
        r"Consumo\s+kWh\s*:\s*([\d.,]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return parse_european_decimal(match.group(1))

    # Alternativa: total en kWh a la secció de lectures/consums.
    match = re.search(
        r"Consumo\s+m3\s*:.*?Consumo\s+kWh\s*:\s*([\d.,]+)\s*kWh",
        text,
        re.IGNORECASE,
    )
    return parse_european_decimal(match.group(1)) if match else None


def parse_reading_type_naturgy(text: str) -> str | None:
    match = re.search(
        r"Lectura\s+actual\s*:\s*(real|facilitada|estimada)",
        text,
        re.IGNORECASE,
    )
    if match:
        return match.group(1).lower()

    # No deduïm el tipus si només apareix en text informatiu genèric.
    return None


def parse_naturgy_number(value: str) -> float | None:
    """Converteix un número del format de Naturgy a float."""
    if value is None:
        return None

    value = value.strip().replace(",", ".")

    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def parse_reading_blocks_naturgy(text: str) -> list[dict]:
    """
    Extreu els grups de lectures i consums de les factures Naturgy.

    Cada grup conté:
    - Lectura actual: data, valor i tipologia.
    - Lectura anterior: data, valor i tipologia.
    - Consum facturat en m3 i kWh.
    """

    pattern = re.compile(
        r"""
        Lectura\s+actual\s*:\s*
        (?P<actual_tipus>real|facilitada|estimada)\s+
        (?P<actual_data>\d{2}\.\d{2}\.\d{2})\s+
        (?P<actual_valor>[\d.,]+)\s*m3

        .*?

        Lectura\s+anterior\s*:\s*
        (?P<anterior_tipus>real|facilitada|estimada)\s+
        (?P<anterior_data>\d{2}\.\d{2}\.\d{2})\s+
        (?P<anterior_valor>[\d.,]+)\s*m3

        (?:(?!Lectura\s+actual\s*:).)*?

        Consumo\s+m3\s*:\s*
        (?P<consum_m3>[\d.,]+)\s*m3

        \s*

        Consumo\s+kWh\s*:\s*
        [\d.,]+\s*m3\s*x\s*
        [\d.,]+\s*kWh\*?\s*
        (?P<consum_kwh>[\d.,]+)\s*kWh
        """,
        re.IGNORECASE | re.DOTALL | re.VERBOSE,
    )

    blocks = []

    for i, match in enumerate(pattern.finditer(text), start=1):

        try:
            data_actual = datetime.strptime(
                match.group("actual_data"), "%d.%m.%y"
            ).date()

            data_anterior = datetime.strptime(
                match.group("anterior_data"), "%d.%m.%y"
            ).date()

        except ValueError:
            continue

        blocks.append({
            "ordre_bloc": i,

            "data_lectura_anterior": data_anterior,
            "lectura_anterior_valor": parse_naturgy_number(
                match.group("anterior_valor")
            ),
            "lectura_anterior_tipus": normalize_reading_type(
                match.group("anterior_tipus")
            ),

            "data_lectura_actual": data_actual,
            "lectura_actual_valor": parse_naturgy_number(
                match.group("actual_valor")
            ),
            "lectura_actual_tipus": normalize_reading_type(
                match.group("actual_tipus")
            ),

            "consum_m3": parse_naturgy_number(
                match.group("consum_m3")
            ),
            "consum_kwh": parse_naturgy_number(
                match.group("consum_kwh")
            ),
        })

    return blocks



# ---------------------------------------------------------------------
# COMPANY-SPECIFIC PARSERS
# ---------------------------------------------------------------------

def calculate_pdf_hash(pdf_bytes: bytes) -> str:
    """Calcula una empremta digital del contingut exacte del PDF."""
    return hashlib.sha256(pdf_bytes).hexdigest()

def classify_invoice_type(numero_factura=None):

    numero = str(numero_factura or "").strip().upper()

    if numero.startswith("AE"):
        return "regularitzacio"

    elif numero.startswith("FE"):
        return "ordinaria"

    return "no_identificada"



def classify_invoice_type_from_text(text: str) -> str:
    """
    Classifica factures d'Agbar i Endesa a partir del text.

    Les regularitzacions s'identifiquen per indicis explícits.
    Si no n'hi ha cap, es considera ordinària, igual que feia
    el parser original d'Endesa. El tipus de lectura és independent.
    """
    flat = compact_text(text)

    indicis_regularitzacio = (
        r"\besta\s+factura\s+regulariza\b",
        r"\bregularizaci[oó]n\b",
        r"\bregularitzaci[oó]\b",
        r"\bfactura\s+rectificativa\b",
        r"\bnota\s+de\s+abono\b",
        r"\bfactura\s+de\s+abono\b",
        r"\babono\s+por\s+regularizaci[oó]n\b",
        r"\bajuste\s+de\s+periodos?\s+anteriores\b",
    )

    if any(
        re.search(pattern, flat, re.IGNORECASE)
        for pattern in indicis_regularitzacio
    ):
        return "regularitzacio"

    return "ordinaria"


def classify_invoice_document_kind(text: str, numero_factura=None) -> str:
    """Retorna la naturalesa documental sense inferir-la del signe monetari."""
    return classify_invoice_document_details(text, numero_factura)[
        "classificacio_document"
    ]


def classify_invoice_document_details(text: str, numero_factura=None) -> dict:
    """Classifica conservadorament la naturalesa i causa documental."""
    flat = compact_text(text)
    abonament = re.search(
        r"\b(?:nota\s+de\s+abono|factura\s+de\s+abono|"
        r"abono\s+por\s+regularizaci[oó]n|abono\s+por\s+regularitzaci[oó])\b",
        flat,
        re.IGNORECASE,
    )
    if abonament:
        causa = (
            "regularitzacio"
            if re.search(r"regularizaci[oó]n|regularitzaci[oó]", flat, re.IGNORECASE)
            else None
        )
        return {
            "classificacio_document": "abonament",
            "causa_ajust_documental": causa,
            "estat_classificacio_documental": "identificada",
        }

    patrons_causa = (
        (
            r"\besta\s+factura\s+regulariza\s+su\s+lectura\s+anterior\b",
            "regularitzacio",
        ),
        (r"\b(?:regularizaci[oó]n|regularitzaci[oó])\b", "regularitzacio"),
        (r"\bfactura\s+rectificativa\b", "rectificacio"),
        (r"\bajuste\s+de\s+periodos?\s+anteriores\b", "ajust_periods_anteriors"),
    )
    for pattern, causa in patrons_causa:
        if re.search(pattern, flat, re.IGNORECASE):
            return {
                "classificacio_document": "regularitzacio",
                "causa_ajust_documental": causa,
                "estat_classificacio_documental": "identificada",
            }

    tipus_numero = classify_invoice_type(numero_factura)
    if tipus_numero != "no_identificada":
        return {
            "classificacio_document": tipus_numero,
            "causa_ajust_documental": None,
            "estat_classificacio_documental": "identificada",
        }
    if re.search(r"\bfactura\s+(?:ordinaria|ordinària|normal)\b", flat, re.IGNORECASE):
        return {
            "classificacio_document": "ordinaria",
            "causa_ajust_documental": None,
            "estat_classificacio_documental": "identificada",
        }
    return {
        "classificacio_document": "no_identificada",
        "causa_ajust_documental": None,
        "estat_classificacio_documental": "revisar",
    }


def classify_consumption(record: dict) -> dict:
    """
    Classifica el consum facturat segons el tipus de lectura actual.
    No confon el consum facturat amb el consum real del comptador.
    """
    consumption = record.get("consum")
    reading_type = record.get("tipus_lectura_actual")

    record["qualitat_consum"] = "no_identificat"
    record["consum_apte_model_base"] = False

    if consumption is None:
        return record

    if reading_type == "real":
        record["qualitat_consum"] = "lectura_real"
    elif reading_type == "estimada":
        record["qualitat_consum"] = "lectura_estimada"

    # De moment no decidim aquí quines dades entraran al model.
    # Aquesta decisió es prendrà després de reconstruir les lectures.
    return record


def base_record(metadata: dict) -> dict:
    return {
        "servei": metadata.get("servei"),
        "companyia": metadata.get("companyia"),
        "numero_factura": None,
        "data_emissio": None,
        "data_carrec": None,
        "data_inici": None,
        "data_fi": None,
        "dies_facturats": None,

        "consum": None,
        "unitat_consum": None,
        "tipus_lectura": None,

        "lectura_anterior_valor": None,
        "lectura_anterior_tipus": None,
        "lectura_actual_valor": None,
        "lectura_actual_tipus": None,

        "import_total": None,
        "origen_import_total": None,
        "import_fix": None,
        "import_variable": None,

        "fitxer_nom": metadata.get("fitxer_nom"),
        "fitxer_id": metadata.get("fitxer_id"),
        "hash_pdf": None,

        "tipus_factura": "no_identificada",
        "classificacio_document": "no_identificada",
        "causa_ajust_documental": None,
        "estat_classificacio_documental": "revisar",
        "origen_data_carrec_prevista": None,
        "qualitat_consum": "no_identificat",
        "consum_apte_model_base": False,

        "estat_extraccio": "pendent",
        "observacions": "",
        "possible_duplicat": False,

        "lectures": [],

        "consum_happy_kwh": None,
        "consum_resto_kwh": None,
        "qualitat_dada_horaria": None,
        "lectures_electricitat": [],

        "base_facturacio": None,
        "lectures_aigua": [],
        "import_factura_aigua": None,
        "import_subministrament_aigua": None,
        "import_quota_servei_aigua": None,
        "import_consum_variable_aigua": None,
        "consum_m3_detall_subministrament": None,
        "preu_mitja_variable_aigua_eur_m3": None,
        "trams_consum_aigua": [],
        "estat_detall_subministrament": "no_identificat",
        "import_canon_aigua": None,
        "import_clavegueram": None,
        "import_iva_aigua": None,
        "import_residus": None,
        "import_tmtr": None,

        "consum_p1_kwh": None,
        "consum_p2_kwh": None,
        "consum_p3_kwh": None,
    }


import re
from datetime import datetime, date


def parse_local_number(value: str | None) -> float | None:
    """
    Converteix nombres amb format europeu a float.

    Exemples:
    1.234,56 -> 1234.56
    13,352   -> 13.352
    -56,69   -> -56.69
    """

    if value is None:
        return None

    value = str(value).strip()
    value = re.sub(r"[^\d,.\-+]", "", value)

    if not value:
        return None

    if "," in value:
        value = value.replace(".", "")
        value = value.replace(",", ".")

    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def parse_date_multilingual(value: str | None) -> date | None:
    """
    Interpreta dates numèriques i dates amb mesos abreujats o complets
    en català i castellà (per exemple, 17-mai-2024).
    """

    if value is None:
        return None

    value = str(value).strip().lower().replace("’", "'")
    value = re.sub(r"\s+", "", value).rstrip(".,;:")

    # Formats numèrics: dia/mes/any, dia-mes-any o dia.mes.any.
    for fmt in (
        "%d/%m/%Y", "%d/%m/%y",
        "%d-%m-%Y", "%d-%m-%y",
        "%d.%m.%Y", "%d.%m.%y",
    ):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass

    mesos = {
        # Català
        "gen": 1, "gener": 1,
        "feb": 2, "febrer": 2,
        "mar": 3, "març": 3, "marc": 3, "marzo": 3,
        "abr": 4, "abril": 4,
        "mai": 5, "maig": 5,
        "jun": 6, "juny": 6,
        "jul": 7, "juliol": 7,
        "ago": 8, "agost": 8,
        "set": 9, "sept": 9, "setembre": 9,
        "oct": 10, "octubre": 10,
        "nov": 11, "novembre": 11,
        "des": 12, "desembre": 12,
        # Castellà
        "ene": 1, "enero": 1,
        "febrero": 2,
        "marzo": 3,
        "apr": 4,
        "may": 5, "mayo": 5,
        "junio": 6,
        "julio": 7,
        "sep": 9, "septiembre": 9, "setiembre": 9,
        "octubre": 10,
        "noviembre": 11,
        "dic": 12, "diciembre": 12,
    }

    match = re.fullmatch(
        r"(\d{1,2})[-/ ]([a-záéíóúüñç]{3,9})\.?[-/ ](\d{2,4})",
        value,
    )

    if not match:
        return None

    dia = int(match.group(1))
    mes_text = match.group(2)
    any_text = int(match.group(3))
    mes = mesos.get(mes_text)

    if mes is None:
        return None

    any_valor = 2000 + any_text if any_text < 100 else any_text

    try:
        return date(any_valor, mes, dia)
    except ValueError:
        return None


def parse_endesa_legacy_tariff_consumption(lectures: list) -> dict:
    """
    Acumula els consums tarifaris de totes les taules
    identificades en una factura Endesa antiga.
    """

    result = {
        "consum_p1_kwh": None,
        "consum_p2_kwh": None,
        "consum_p3_kwh": None,
    }

    mapping = {
        "punta": "consum_p1_kwh",
        "llano": "consum_p2_kwh",
        "valle": "consum_p3_kwh",
    }

    totals = {
        field: 0.0
        for field in result
    }

    trobats = set()

    for lectura in lectures:
        periode = str(
            lectura.get("periode_tarifari", "")
        ).lower()

        field = mapping.get(periode)

        if not field:
            continue

        consum = lectura.get("consum_lectura_kwh")

        if consum is None:
            continue

        totals[field] += consum
        trobats.add(field)

    for field in result:
        if field in trobats:
            result[field] = totals[field]

    return result



def parse_endesa_legacy(text: str, metadata: dict) -> dict:
    """
    Parser de la plantilla antiga d'Endesa.

    Conserva les lectures tarifàries encara que no es pugui
    identificar el consum total o la qualitat horària.
    """

    record = base_record(metadata)
    flat = compact_text(text)

    def get_value(pattern, source=flat, group=1):
        match = re.search(pattern, source, re.IGNORECASE)
        return match.group(group).strip() if match else None

    # --------------------------------------------------
    # DADES GENERALS
    # --------------------------------------------------

    # Normalitzem accents per poder cercar indistintament
    # etiquetes en català i castellà.
    flat_search = unicodedata.normalize("NFKD", flat)
    flat_search = "".join(
        char for char in flat_search
        if not unicodedata.combining(char)
    )

    def get_match(pattern, group=1):
        match = re.search(
            pattern,
            flat_search,
            re.IGNORECASE
        )
        return match.group(group).strip() if match else None

    # Número de factura
    numero_factura = get_match(
        r"(?:"
        r"N\s*[º°o]\s*\.?\s*factura"
        r"|num\.?\s*(?:de\s*)?factura"
        r"|numero\s*(?:de\s*)?factura"
        r")\s*:?\s*([A-Z0-9][A-Z0-9./-]*)"
    )

    # Data d'emissió
    data_emissio_text = get_match(
        r"(?:"
        r"fecha\s+emision\s+factura"
        r"|data\s+(?:d[' ]emissio|emissio)\s+factura"
        r")\s*:?\s*(\d{1,2}/\d{1,2}/\d{4})"
    )

    data_emissio = parse_date_multilingual(
        data_emissio_text
    )

    # Període de facturació
    periode = re.search(
        r"(?:"
        r"periodo\s+de\s+facturacion"
        r"|periode\s+de\s+facturacio"
        r")\s*:?\s*"
        r"(?:del?\s*)?"
        r"(\d{1,2}/\d{1,2}/\d{4})"
        r"\s*(?:a|al|fins\s+al?)\s*"
        r"(\d{1,2}/\d{1,2}/\d{4})",
        flat_search,
        re.IGNORECASE
    )

    data_inici = None
    data_fi = None

    if periode:
        data_inici = parse_date_multilingual(
            periode.group(1)
        )
        data_fi = parse_date_multilingual(
            periode.group(2)
        )

    dies_facturats = None

    if data_inici and data_fi:
        dies_facturats = (
            data_fi - data_inici
        ).days

    record["numero_factura"] = numero_factura
    record["data_emissio"] = data_emissio
    record["data_inici"] = data_inici
    record["data_fi"] = data_fi
    record["dies_facturats"] = dies_facturats

    # --------------------------------------------------
    # CONSUMS
    # --------------------------------------------------

    def get_consumption(label):
        value = get_value(
            rf"(?:Consumo|Consum)\s+{label}\s*:?\s*([\d.,]+)\s*kWh"
        )
        return parse_local_number(value)

    consum_total = get_consumption(r"total")
    consum_happy = get_consumption(r"horas\s+Happy")
    consum_resto = get_consumption(r"resto\s+horas")

    record["consum"] = consum_total
    record["unitat_consum"] = (
        "kWh" if consum_total is not None else None
    )

    record["consum_happy_kwh"] = consum_happy
    record["consum_resto_kwh"] = consum_resto

    # --------------------------------------------------
    # IMPORT TOTAL
    # --------------------------------------------------

    import_total_text = get_value(
        r"\bTOTAL\s+(-?[\d.,]+)\s*€"
    )

    record["import_total"] = parse_local_number(
        import_total_text
    )

    # --------------------------------------------------
    # REGULARITZACIÓ
    # --------------------------------------------------

    es_regularitzacio = bool(
        re.search(
            r"ESTA\s+FACTURA\s+REGULARIZA\s+SU\s+LECTURA\s+ANTERIOR",
            flat,
            re.IGNORECASE,
        )
    )
    record["tipus_factura"] = (
        "regularitzacio" if es_regularitzacio else "ordinaria"
    )
    record.update(classify_invoice_document_details(flat, numero_factura))

    # --------------------------------------------------
    # QUALITAT DE LES DADES HORÀRIES
    # --------------------------------------------------

    qualitat_baixa = bool(
        re.search(
            r"calidad\s+inferior\s+al\s+60\s*%",
            flat,
            re.IGNORECASE,
        )
    )

    record["qualitat_dada_horaria"] = (
        "inferior_60"
        if qualitat_baixa
        else "no_identificada"
    )

    # No deduïm que el consum total sigui apte per al model
    # només perquè existeixin lectures tarifàries.
    record["qualitat_consum"] = "no_identificat"
    record["consum_apte_model_base"] = False

    # --------------------------------------------------
    # LECTURES PER PERÍODE TARIFARI
    # --------------------------------------------------

    lectures = []

    tipus_lectura_anterior = "no_identificada"
    tipus_lectura_actual = "no_identificada"

    tipus_match = re.search(
        r"Lectura\s+(estimada|real|facilitada)\s+"
        r"Lectura\s+(estimada|real|facilitada)",
        flat,
        re.IGNORECASE,
    )

    if tipus_match:
        tipus_lectura_anterior = normalize_reading_type(
            tipus_match.group(1)
        )
        tipus_lectura_actual = normalize_reading_type(
            tipus_match.group(2)
        )

    # Cada fila conté:
    # període, lectura anterior, lectura actual,
    # multiplicador, ajust i consum.

    # Lectura de les taules tarifàries.
    # Primer intentem el format habitual, ordenat per files.

    # Lectura de les taules tarifàries.
    # Detectem primer si tenim el format alternatiu per columnes.

    pattern_columnes = re.compile(
        r"\bPunta\s+Llano\s+Valle\s+"
        r"((?:-?[\d.,]+\s+){14}-?[\d.,]+)",
        re.IGNORECASE,
    )

    taules_columnes = list(pattern_columnes.finditer(flat))

    if taules_columnes:

        # FORMAT ALTERNATIU: dades ordenades per columnes.

        periodes = ["punta", "llano", "valle"]

        for match in taules_columnes:

            valors_text = re.findall(
                r"-?[\d.,]+",
                match.group(1)
            )

            if len(valors_text) != 15:
                continue

            valors = [
                parse_local_number(valor)
                for valor in valors_text
            ]

            columnes = [
                valors[0:3],   # Lectura anterior
                valors[3:6],   # Lectura actual
                valors[6:9],   # Multiplicador
                valors[9:12],  # Consum
                valors[12:15], # Ajust
            ]

            for i, periode in enumerate(periodes):

                lectures.append({
                    "periode_tarifari": periode,

                    "data_lectura_anterior": record["data_inici"],
                    "lectura_anterior_valor": columnes[0][i],
                    "lectura_anterior_tipus": tipus_lectura_anterior,

                    "data_lectura_actual": record["data_fi"],
                    "lectura_actual_valor": columnes[1][i],
                    "lectura_actual_tipus": tipus_lectura_actual,

                    "multiplicador": columnes[2][i],
                    "ajust": columnes[4][i],
                    "consum_lectura_kwh": columnes[3][i],
                })

    else:

        # FORMAT HABITUAL: dades ordenades per files.

        pattern_lectures = re.compile(
            r"\b(Punta|Llano|Valle)\s+"
            r"(-?[\d.,]+)\s+"
            r"(-?[\d.,]+)\s+"
            r"(-?[\d.,]+)\s+"
            r"(-?[\d.,]+)\s+"
            r"(-?[\d.,]+)",
            re.IGNORECASE,
        )

        for match in pattern_lectures.finditer(flat):

            lectures.append({
                "periode_tarifari": match.group(1).lower(),

                "data_lectura_anterior": record["data_inici"],
                "lectura_anterior_valor": parse_local_number(
                    match.group(2)
                ),
                "lectura_anterior_tipus": tipus_lectura_anterior,

                "data_lectura_actual": record["data_fi"],
                "lectura_actual_valor": parse_local_number(
                    match.group(3)
                ),
                "lectura_actual_tipus": tipus_lectura_actual,

                "multiplicador": parse_local_number(
                    match.group(4)
                ),
                "ajust": parse_local_number(
                    match.group(5)
                ),
                "consum_lectura_kwh": parse_local_number(
                    match.group(6)
                ),
            })



    record["lectures_electricitat"] = lectures

    # Consums per període tarifari
    record.update(
        parse_endesa_legacy_tariff_consumption(lectures)
    )
    

    # Consum tarifari acumulat de totes les taules del document.
    mapping_tarifes = {
        "punta": "consum_p1_kwh",
        "llano": "consum_p2_kwh",
        "valle": "consum_p3_kwh",
    }

    for periode, camp in mapping_tarifes.items():
        valors = [
            lectura["consum_lectura_kwh"]
            for lectura in lectures
            if lectura["periode_tarifari"] == periode
            and lectura["consum_lectura_kwh"] is not None
        ]

        record[camp] = sum(valors) if valors else None

    
    # --------------------------------------------------
    # ESTAT I OBSERVACIONS
    # --------------------------------------------------

    observacions = []

    if es_regularitzacio:
        observacions.append(
            "Factura amb regularització de lectura anterior."
        )

    if qualitat_baixa:
        observacions.append(
            "Qualitat de dades horàries inferior al 60%."
        )

    if not lectures:
        observacions.append(
            "No s'han identificat lectures tarifàries."
        )

    if consum_total is None:
        observacions.append(
            "No s'ha identificat el consum total facturat."
        )

    record["observacions"] = " ".join(observacions)

    return finalize_record(record)


def parse_aigues_subministrament_detall(text: str) -> dict:
    """
    Extreu quota del servei i trams del detall de la factura.

    El text dels PDF pot separar etiqueta, preu, volum i import en línies
    diferents. Per això es llegeixen els valors posteriors a cada etiqueta
    i es valida que preu * volum coincideixi amb l'import arrodonit.
    """
    lines = normalize_text(text).splitlines()

    def numeros_sense_percentatge(bloc):
        valors = []
        for linia in bloc:
            if "%" in linia:
                continue
            for token in re.findall(
                r"(?<![\d.,])\d+(?:\.\d{3})*(?:,\d+)?(?![\d.,])",
                linia,
            ):
                valor = parse_local_number(token)
                if valor is not None:
                    valors.append(valor)
        return valors

    quota = None
    quota_index = None
    for index, line in enumerate(lines):
        if re.search(r"\bQuota\s+(?:del\s+)?servei\b", line, re.IGNORECASE):
            etiqueta_tallada = re.sub(
                r"^.*?\bQuota\s+(?:del\s+)?servei\b", "", line,
                flags=re.IGNORECASE,
            )
            valors_mateixa_linia = numeros_sense_percentatge([etiqueta_tallada])
            if valors_mateixa_linia:
                quota = valors_mateixa_linia[0]
                quota_index = index
            else:
                for candidate in lines[index + 1:index + 5]:
                    if re.search(r"\b(?:Consum|Tram|SUBMINISTRAMENT)\b", candidate, re.IGNORECASE):
                        break
                    valors = numeros_sense_percentatge([candidate])
                    if valors:
                        quota = valors[0]
                        quota_index = index
                        break
            if quota is not None:
                break

    trams = []
    if quota_index is not None:
        final_bloc = next(
            (
                i for i in range(quota_index + 1, len(lines))
                if re.search(r"SUBMINISTRAMENT\s+D['’]AIGUA", lines[i], re.IGNORECASE)
            ),
            len(lines),
        )
        for index in range(quota_index + 1, final_bloc):
            line = lines[index]
            if not re.search(r"\bTram\b", line, re.IGNORECASE):
                continue

            bloc_valors = []
            for candidate in lines[index + 1:final_bloc]:
                if re.search(r"\bTram\b", candidate, re.IGNORECASE):
                    break
                bloc_valors.append(candidate)

            valors = numeros_sense_percentatge(bloc_valors)
            if len(valors) < 3:
                # Compatibilitat amb extractors que mantenen els valors
                # a la mateixa línia de l'etiqueta del tram.
                etiqueta_tallada = re.sub(r"^.*?\bm[³3]\b", "", line, flags=re.IGNORECASE)
                valors = numeros_sense_percentatge([etiqueta_tallada]) + valors
            if len(valors) < 3:
                continue

            # En el text extret del PDF d'Agbar l'ordre és preu, volum,
            # import, encara que visualment la taula mostri volum, preu, import.
            preu, volum, import_eur = valors[:3]
            if abs(round(preu * volum + 1e-9, 2) - round(import_eur, 2)) > 0.02:
                # Si l'ordre de lectura varia, busquem una combinació
                # preu-volum-import coherent abans de descartar el tram.
                coherent = None
                for i in range(3):
                    for j in range(3):
                        if i == j:
                            continue
                        k = next(x for x in range(3) if x not in {i, j})
                        if abs(round(valors[i] * valors[j] + 1e-9, 2) - round(valors[k], 2)) <= 0.02:
                            coherent = (valors[i], valors[j], valors[k])
                            break
                    if coherent:
                        break
                if coherent is None:
                    continue
                preu, volum, import_eur = coherent

            tram_label = re.sub(r"\s+", " ", line.strip())
            tram_match = re.search(r"\bTram\s+(.*)", tram_label, re.IGNORECASE)
            trams.append({
                "tram": tram_match.group(1).strip() if tram_match else tram_label,
                "volum_m3": float(volum),
                "preu_eur_m3": float(preu),
                "import_eur": float(import_eur),
            })

    volum_total = sum(t["volum_m3"] for t in trams) if trams else None
    import_variable = sum(t["import_eur"] for t in trams) if trams else None
    preu_mitja = (
        import_variable / volum_total
        if volum_total is not None and volum_total > 0
        else None
    )

    if quota is not None and trams:
        estat = "complet"
    elif quota is not None or trams:
        estat = "parcial"
    else:
        estat = "no_identificat"

    return {
        "import_quota_servei_aigua": quota,
        "import_consum_variable_aigua": import_variable,
        "consum_m3_detall_subministrament": volum_total,
        "preu_mitja_variable_aigua_eur_m3": preu_mitja,
        "trams_consum_aigua": trams,
        "estat_detall_subministrament": estat,
    }


def parse_aigues_barcelona(text: str, metadata: dict) -> dict:
    """
    Parser d'Aigües de Barcelona.

    Les lectures i els imports es mantenen en camps separats.
    No es confon el total de la factura amb el total del servei d'aigua.
    """

    record = base_record(metadata)

    flat = compact_text(text)
    record["tipus_factura"] = classify_invoice_type_from_text(flat)



    def get_value(pattern, source=flat, group=1):
        match = re.search(pattern, source, re.IGNORECASE)
        return match.group(group).strip() if match else None

    def money_after_label(label_pattern, max_lines=4):
        """
        Busca l'import al costat d'una etiqueta, o a les línies
        immediatament següents si l'etiqueta ocupa més d'una línia.
        """
        lines = normalize_text(text).splitlines()

        for index, line in enumerate(lines):
            if re.search(label_pattern, line, re.IGNORECASE):
                section = " ".join(
                    lines[index:index + max_lines]
                )

                amounts = re.findall(
                    r"(?<!\d)(-?\d{1,3}(?:\.\d{3})*,\d{2}|-?\d+,\d{2})"
                    r"\s*€?",
                    section,
                )

                if amounts:
                    return parse_local_number(amounts[-1])

        return None

    # --------------------------------------------------
    # NÚMERO I DATA D'EMISSIÓ
    # --------------------------------------------------

    numero_factura = get_value(
        r"N[uú]m\.?\s*factura\s*:?\s*(\d+)"
    )

    # En algunes versions el número apareix a la línia TOTAL FACTURA.
    if numero_factura is None:
        numero_factura = get_value(
            r"TOTAL\s+FACTURA\s+(\d{8,})"
        )

    # La data pot aparèixer abans o després de l'etiqueta
    # "Data emissió", segons la plantilla de la factura.
    data_emissio_text = get_value(
        r"(?:Data\s+(?:d['’]?\s*)?emissi[oó])\s*:?\s*"
        r"(\d{1,2}\s*(?:[-/]\s*\d{1,2}|[-/]\s*[a-záéíóúüñç]{3,9}\.?)"
        r"\s*[-/]\s*\d{2,4})"
    )

    if data_emissio_text is None:
        data_emissio_text = get_value(
            r"(\d{1,2}\s*[-/]\s*[a-záéíóúüñç]{3,9}\.?"
            r"\s*[-/]\s*\d{2,4})\s*"
            r"Data\s+(?:d['’]?\s*)?emissi[oó]"
        )

    record["numero_factura"] = numero_factura
    record.update(classify_invoice_document_details(flat, numero_factura))
    record["data_emissio"] = parse_date_multilingual(
        data_emissio_text
    )

    # --------------------------------------------------
    # PERÍODE DE FACTURACIÓ
    # --------------------------------------------------

    periode = re.search(
        r"CONSUM\s+(?:BIMESTRAL|TRIMESTRAL|MENSUAL|DEL\s+PER[IÍ]ODE)"
        r"\s+DEL\s+"
        r"(\d{2}/\d{2}/\d{2,4})"
        r"\s+AL\s+"
        r"(\d{2}/\d{2}/\d{2,4})",
        flat,
        re.IGNORECASE,
    )

    if periode is None:
        periode = re.search(
            r"DEL\s+"
            r"(\d{2}/\d{2}/\d{2,4})"
            r"\s+AL\s+"
            r"(\d{2}/\d{2}/\d{2,4})",
            flat,
            re.IGNORECASE,
        )

    if periode:
        record["data_inici"] = parse_date_multilingual(
            periode.group(1)
        )
        record["data_fi"] = parse_date_multilingual(
            periode.group(2)
        )


    # --------------------------------------------------
    # LECTURES DEL COMPTADOR
    # --------------------------------------------------

    lectures_aigua = []

    # Patró principal: estructura de lectura en columnes.
    # Permet lectures reals i estimades, incloent-hi
    # trams estimats sense valor de lectura actual.
    pattern_columnes = re.compile(
        r"(?P<data_actual>\d{2}/\d{2}/\d{2,4})\s+"
        r"(?:(?P<valor_actual>[\d.,]+)\s+)?"
        r"(?:"
        r"(?:Lectura\s+)?(?P<tipus>Real|Estimada|Facilitada)"
        r"|(?P<tipus_consum>CONSUM\s+ESTIMAT)"
        r")\s+"
        r"(?P<valor_anterior>[\d.,]+)\s+"
        r"(?P<consum>[\d.,]+)\s+"
        r"(?P<data_anterior>\d{2}/\d{2}/\d{2,4})",
        re.IGNORECASE,
    )

    coincidencies = list(pattern_columnes.finditer(flat))

    # Patró alternatiu antic: es manté com a compatibilitat
    # per a factures amb una distribució diferent del text.
    if not coincidencies:
        pattern_antic = re.compile(
            r"(?P<data_anterior>\d{2}/\d{2}/\d{2,4})\s+"
            r"(?P<valor_anterior>[\d.,]+)\s+"
            r"(?P<data_actual>\d{2}/\d{2}/\d{2,4})\s+"
            r"(?P<valor_actual>[\d.,]+)\s+"
            r"(?P<consum>[\d.,]+)\s+"
            r"(?:Lectura\s+)?"
            r"(?P<tipus>Real|Estimada|Facilitada)",
            re.IGNORECASE,
        )

        coincidencies = list(pattern_antic.finditer(flat))

    for match in coincidencies:

        dades = match.groupdict()

        data_anterior = parse_date_multilingual(
            dades["data_anterior"]
        )

        data_actual = parse_date_multilingual(
            dades["data_actual"]
        )

        valor_anterior = parse_local_number(
            dades["valor_anterior"]
        )

        valor_actual = (
            parse_local_number(dades["valor_actual"])
            if dades["valor_actual"] is not None
            else None
        )

        consum_lectura = parse_local_number(
            dades["consum"]
        )

        # Identificació del tipus de lectura.
        if dades.get("tipus_consum"):
            tipus_lectura = "estimada"
        else:
            tipus_lectura = normalize_reading_type(
                dades["tipus"]
            )

        lectures_aigua.append({
            "data_lectura_anterior": data_anterior,
            "lectura_anterior_valor": valor_anterior,
            "lectura_anterior_tipus": tipus_lectura,

            "data_lectura_actual": data_actual,
            "lectura_actual_valor": valor_actual,
            "lectura_actual_tipus": tipus_lectura,

            "consum_m3": consum_lectura,
        })

    # Camps generals: mantenim les dades del darrer tram,
    # que és el que acaba el període de lectures.
    if lectures_aigua:

        ultima_lectura = lectures_aigua[-1]

        record["lectura_anterior_valor"] = (
            ultima_lectura["lectura_anterior_valor"]
        )

        record["lectura_anterior_tipus"] = (
            ultima_lectura["lectura_anterior_tipus"]
        )

        record["lectura_actual_valor"] = (
            ultima_lectura["lectura_actual_valor"]
        )

        record["lectura_actual_tipus"] = (
            ultima_lectura["lectura_actual_tipus"]
        )

        tipus_lectura = ultima_lectura["lectura_actual_tipus"]

        record["tipus_lectura"] = tipus_lectura
        record["base_facturacio"] = tipus_lectura

        if record["data_inici"] is None:
            record["data_inici"] = (
                lectures_aigua[0]["data_lectura_anterior"]
            )

        if record["data_fi"] is None:
            record["data_fi"] = (
                ultima_lectura["data_lectura_actual"]
            )

        # Consum acumulat dels trams, per si no existeix
        # el camp CONSUM TOTAL al document.
        consum_lectura = sum(
            tram["consum_m3"]
            for tram in lectures_aigua
            if tram["consum_m3"] is not None
        )

    else:
        consum_lectura = None
        tipus_lectura = None

    record["lectures_aigua"] = lectures_aigua

    # --------------------------------------------------
    # DURADA DEL PERÍODE
    # --------------------------------------------------

    if record["data_inici"] and record["data_fi"]:
        record["dies_facturats"] = (
            record["data_fi"] - record["data_inici"]
        ).days

    # --------------------------------------------------
    # CONSUM TOTAL
    # --------------------------------------------------

    consum_total_text = get_value(
        r"CONSUM\s+TOTAL\s+([\d.,]+)\s*m[³3]"
    )

    consum_total = parse_local_number(consum_total_text)

    if consum_total is None:
        consum_total = consum_lectura

    record["consum"] = consum_total
    record["unitat_consum"] = (
        "m3" if consum_total is not None else None
    )

    # --------------------------------------------------
    # IMPORTS — AIGÜES DE BARCELONA
    # --------------------------------------------------

    # Aïllem el resum econòmic de la primera pàgina.
    resum_match = re.search(
        r"CICLE\s+DE\s+L['’]AGUA(.*?)(?:"
        r"VEURE\s+DETALL\s+AL\s+DORS|"
        r"TARIFES\s+AIGUA:)",
        flat,
        re.IGNORECASE,
    )

    resum_economic = resum_match.group(1) if resum_match else ""

    def import_del_resum(pattern):
        """
        Extreu un import del resum econòmic de la primera pàgina.
        """
        match = re.search(
            pattern,
            resum_economic,
            re.IGNORECASE,
        )

        if not match:
            return None

        return parse_local_number(match.group(1))

    # Total a pagar: agafem l'última aparició vàlida,
    # corresponent al detall de la segona pàgina.
    totals = list(re.finditer(
        r"TOTAL\s+A\s+PAGAR\s+([\d.,]+)\s*€",
        flat,
        re.IGNORECASE,
    ))

    record["import_total"] = (
        parse_local_number(totals[-1].group(1))
        if totals else None
    )

    # Total de la factura d'aigua: subtotal del detall.
    match_factura_aigua = re.search(
        r"TOTAL\s+FACTURA\s+\d+\s+\([^)]*\)\s+([\d.,]+)",
        flat,
        re.IGNORECASE,
    )

    record["import_factura_aigua"] = (
        parse_local_number(match_factura_aigua.group(1))
        if match_factura_aigua else None
    )

    # Imports dels conceptes: resum de la primera pàgina.
    record["import_subministrament_aigua"] = import_del_resum(
        r"SUBMINISTRAMENT\s+D['’]AIGUA\s+([\d.,]+)\s*€"
    )

    # Detall del dors: quota fixa i consum variable per trams.
    record.update(parse_aigues_subministrament_detall(text))

    record["import_canon_aigua"] = import_del_resum(
        r"C[AÀ]NON\s+DE\s+L['’]AIGUA\s+([\d.,]+)\s*€"
    )

    record["import_clavegueram"] = import_del_resum(
        r"TAXA\s+DE\s+CLAVEGUERAM\s+([\d.,]+)\s*€"
    )

    # En el resum, l'import de l'IVA apareix abans de la paraula IVA.
    record["import_iva_aigua"] = import_del_resum(
        r"([\d.,]+)\s*€\s*IVA"
    )

    record["import_residus"] = import_del_resum(
        r"TAXA\s+DE\s+RESIDUS\s+MUNICIPALS\s+"
        r"GENERATS\s+EN\s+DOMICILIS\s+PARTICULARS\s+"
        r"([\d.,]+)\s*€"
    )

    record["import_tmtr"] = import_del_resum(
        r"TAXA\s+METROPOLITANA\s+DE\s+TRACTAMENT\s+"
        r"DE\s+RESIDUS\s+MUNICIPALS\s*"
        r"\(T\.M\.T\.R\)\s+([\d.,]+)\s*€"
    )

    # --------------------------------------------------
    # QUALITAT DEL CONSUM
    # --------------------------------------------------

    tipus_trams = {
        tram["lectura_actual_tipus"]
        for tram in lectures_aigua
        if tram["lectura_actual_tipus"] is not None
    }

    if (
        consum_total is not None
        and "real" in tipus_trams
        and "estimada" in tipus_trams
    ):
        record["qualitat_consum"] = "lectura_mixta"
        record["consum_apte_model_base"] = False

    elif consum_total is not None and tipus_lectura == "real":
        record["qualitat_consum"] = "lectura_real"
        record["consum_apte_model_base"] = True

    elif consum_total is not None and tipus_lectura == "estimada":
        record["qualitat_consum"] = "lectura_estimada"
        record["consum_apte_model_base"] = False

    else:
        record["qualitat_consum"] = "no_identificat"
        record["consum_apte_model_base"] = False


    return finalize_record(record)


def parse_endesa_tariff_consumption(text: str) -> dict:
    """
    Extreu els consums facturats per període tarifari
    de les factures noves d'Endesa.

    Retorna els consums P1, P2 i P3 en kWh.
    No confon les lectures acumulades amb els consums.
    """

    result = {
        "consum_p1_kwh": None,
        "consum_p2_kwh": None,
        "consum_p3_kwh": None,
    }

    patterns = {
        "consum_p1_kwh": r"(?:Consumo|Consum)\s+en\s+P1\s*:\s*([\d.,]+)\s*kWh",
        "consum_p2_kwh": r"(?:Consumo|Consum)\s+en\s+P2\s*:\s*([\d.,]+)\s*kWh",
        "consum_p3_kwh": r"(?:Consumo|Consum)\s+en\s+P3\s*:\s*([\d.,]+)\s*kWh",
    }

    for field, pattern in patterns.items():
        match = re.search(pattern, text, re.IGNORECASE)

        if match:
            result[field] = parse_local_number(match.group(1))

    return result




def parse_endesa(text: str, metadata: dict) -> dict:
    record = base_record(metadata)
    flat = compact_text(text)
    record["tipus_factura"] = classify_invoice_type_from_text(flat)

    record["numero_factura"] = parse_invoice_number(flat)
    record.update(classify_invoice_document_details(flat, record.get("numero_factura")))
    record["data_emissio"] = first_date(
        rf"emitida\s+el\s+{DATE_PATTERN}", flat
    )
    record["data_carrec"] = first_date(
        rf"Fecha\s+de\s+cargo\s*:\s*{DATE_PATTERN}", flat
    )
    if record["data_carrec"] is not None:
        record["origen_data_carrec_prevista"] = "PDF: etiqueta Fecha de cargo"

    start, end, days = parse_period_endesa(flat)
    record["data_inici"] = start
    record["data_fi"] = end
    record["dies_facturats"] = days

    record["import_total"] = amount_after_label(
        flat, r"IMPORTE\s+FACTURA\s*:"
    )
    if record["import_total"] is None:
        record["import_total"] = amount_after_label(
            flat, r"TOTAL\s+IMPORTE\s+FACTURA"
        )

    record["consum"] = parse_consumption_endesa(flat)
    record["unitat_consum"] = "kWh" if record["consum"] is not None else None

    # Consums per període tarifari
    record.update(
        parse_endesa_tariff_consumption(flat)
    )

    # Les parts fixa i variable es deixen pendents en aquesta primera versió.
    # La seva extracció s'afegirà quan s'hagi validat l'ordre de tots els
    # desglossaments de les factures històriques.

    return finalize_record(record)


def parse_naturgy(text: str, metadata: dict) -> dict:
    record = base_record(metadata)
    flat = compact_text(text)

    record["numero_factura"] = parse_invoice_number(flat)
    record.update(classify_invoice_document_details(flat, record.get("numero_factura")))
    record["data_emissio"] = first_date(
        rf"Fecha\s+de\s+emisi[oó]n\s*:\s*{DATE_PATTERN}", flat
    )
    record["data_carrec"] = first_date(
        rf"Fecha\s+de\s+cargo\s*:\s*{DATE_PATTERN}", flat
    )
    if record["data_carrec"] is not None:
        record["origen_data_carrec_prevista"] = "PDF: etiqueta Fecha de cargo"

    start, end, days = parse_period_naturgy(flat)
    record["data_inici"] = start
    record["data_fi"] = end
    record["dies_facturats"] = days

    total_a_pagar = amount_after_label(flat, r"Total\s+a\s+pagar")
    if total_a_pagar is not None:
        record["import_total"] = total_a_pagar
        record["origen_import_total"] = "Total a pagar"
    else:
        importe_total = amount_after_label(flat, r"IMPORTE\s+TOTAL", max_chars=120)
        if importe_total is not None:
            record["import_total"] = importe_total
            record["origen_import_total"] = "IMPORTE TOTAL"
        else:
            # TOTAL IVA coincideix amb una base/component en alguns documents;
            # no és suficient per afirmar que sigui l'import íntegre.
            record["import_total"] = None
            record["origen_import_total"] = "import_no_identificat"

    record["consum"] = parse_consumption_naturgy(flat)
    record["unitat_consum"] = "kWh" if record["consum"] is not None else None
    record["tipus_lectura"] = parse_reading_type_naturgy(flat)

    record["lectures"] = parse_reading_blocks_naturgy(flat)

    record["tipus_factura"] = classify_invoice_type(record.get("numero_factura"))
    record = classify_consumption(record)

    return finalize_record(record)


def diagnosticar_procedencia_imports_naturgy(factures_df: pd.DataFrame | None) -> dict:
    """Resumeix la procedència estructurada dels imports Naturgy sense text PDF."""
    columns = [
        "numero_factura", "data_emissio", "data_inici", "data_fi",
        "data_carrec", "tipus_factura", "classificacio_document",
        "import_total", "origen_import_total",
    ]
    empty = pd.DataFrame(columns=columns)
    if not isinstance(factures_df, pd.DataFrame) or "companyia" not in factures_df.columns:
        return {"camp_disponible": False, "recompte": pd.DataFrame(),
                "detall_revisio": empty, "ae_14_12_2024": empty}

    naturgy = factures_df.loc[
        factures_df["companyia"].astype("string").str.contains("naturgy", case=False, na=False)
    ].copy(deep=True)
    has_source = "origen_import_total" in naturgy.columns
    output_columns = [column for column in columns if column in naturgy.columns]
    if has_source:
        source = naturgy["origen_import_total"].astype("string").str.strip()
        source = source.mask(source.eq(""), pd.NA)
        normalized = source.fillna("procedencia_no_disponible")
        counts = normalized.value_counts(dropna=False).to_dict()
        categories = ["Total a pagar", "IMPORTE TOTAL", "TOTAL IVA", "import_no_identificat",
                      "procedencia_no_disponible"]
        rows = [{"procedencia_import_total": category,
                 "documents": int(counts.get(category, 0))} for category in categories]
        rows.extend({"procedencia_import_total": str(category), "documents": int(count)}
                    for category, count in counts.items() if category not in categories)
        summary = pd.DataFrame(rows)
        needs_review = ~normalized.isin({"Total a pagar", "IMPORTE TOTAL"})
        detail = naturgy.loc[needs_review, output_columns].copy()
        detail["origen_import_total"] = normalized.loc[needs_review]
    else:
        summary = pd.DataFrame([{
            "procedencia_import_total": "camp_absent_actualitzar_extraccio",
            "documents": int(len(naturgy)),
        }])
        detail = naturgy[output_columns].copy()
        detail["origen_import_total"] = "procedencia_no_disponible"

    if "data_emissio" in naturgy.columns:
        issue_date = pd.to_datetime(naturgy["data_emissio"], errors="coerce").dt.normalize()
    else:
        issue_date = pd.Series(pd.NaT, index=naturgy.index)
    if "numero_factura" in naturgy.columns:
        ae_mask = naturgy["numero_factura"].astype("string").str.startswith("AE", na=False)
    else:
        ae_mask = pd.Series(False, index=naturgy.index)
    ae_detail = naturgy.loc[ae_mask & issue_date.eq(pd.Timestamp("2024-12-14")), output_columns].copy()
    for table in (detail, ae_detail):
        if "classificacio_document" in table.columns:
            table["sentit_economic_documental"] = table[
                "classificacio_document"
            ].map(lambda value: "entrada_documentada" if str(value).casefold() == "abonament"
                  else "desconegut")
    if not has_source:
        ae_detail["origen_import_total"] = "procedencia_no_disponible"
    return {"camp_disponible": has_source, "recompte": summary,
            "detall_revisio": detail, "ae_14_12_2024": ae_detail}


def finalize_record(record: dict) -> dict:
    """Valida camps sense eliminar ni modificar cap factura."""
    required = [
        "numero_factura", "data_inici", "data_fi", "import_total"
    ]
    missing = [field for field in required if record.get(field) is None]

    if missing:
        record["estat_extraccio"] = "revisar"
        record["observacions"] = "Camps no identificats: " + ", ".join(missing)
    else:
        record["estat_extraccio"] = "correcte"
        record["observacions"] = ""

    start = record.get("data_inici")
    end = record.get("data_fi")
    if start and end and end < start:
        record["estat_extraccio"] = "revisar"
        record["observacions"] += " | El final del període és anterior a l'inici."

    if record.get("dies_facturats") is None and start and end:
        record["dies_facturats"] = (end - start).days + 1

    return record


def parse_invoice(text: str, metadata: dict) -> dict:
    """
    Selecciona el parser per companyia, servei i plantilla.

    Cada parser retorna un registre complet i validat.
    """

    company = normalize_key(metadata.get("companyia", ""))
    service_name = normalize_key(metadata.get("servei", ""))
    flat = normalize_key(text)

    # --------------------------------------------------
    # NATURGY - GAS
    # --------------------------------------------------

    if "naturgy" in company or "gas" in service_name:
        return parse_naturgy(text, metadata)

    # --------------------------------------------------
    # AIGÜES DE BARCELONA - AIGUA
    # --------------------------------------------------

    if (
        "aigua" in service_name
        or "aigues de barcelona" in company
    ):
        return parse_aigues_barcelona(text, metadata)

    # --------------------------------------------------
    # ENDESA - ELECTRICITAT
    # --------------------------------------------------

    if "endesa" in company or "electricitat" in service_name:

        es_plantilla_antiga = (
            "consumo horas happy" in flat
            or "horas happy de mayor consumo" in flat
            or "fecha emision factura" in flat
        )

        if es_plantilla_antiga:
            return parse_endesa_legacy(text, metadata)

        return parse_endesa(text, metadata)

    # --------------------------------------------------
    # NO COMPATIBLE
    # --------------------------------------------------

    record = base_record(metadata)
    record["estat_extraccio"] = "no compatible"
    record["observacions"] = (
        "No hi ha lector configurat per aquesta companyia o servei."
    )

    return record



# ---------------------------------------------------------------------
# PUBLIC FUNCTIONS FOR STREAMLIT
# ---------------------------------------------------------------------

def test_one_pdf(file_id: str, service=None) -> dict:
    """
    Prova un PDF individual identificat pel seu Drive file ID.
    No mostra ni retorna el text complet del PDF.
    """
    service = service or get_drive_service()

    metadata_result = service.files().get(
        fileId=file_id,
        fields="id,name,mimeType",
        supportsAllDrives=True,
    ).execute()

    if metadata_result.get("mimeType") != PDF_MIME:
        raise ValueError("L'element seleccionat no és un PDF.")

    # Identificació de companyia per al test individual:
    # s'ha de passar el fitxer a través de process_invoice_files()
    # o indicar manualment servei/companyia en metadata.
    return metadata_result


def process_invoice_files(
    root_folder_id: str | None = None,
    file_ids: list[str] | None = None,
    limit_per_company: int | None = None,
    show_progress: bool = True,
) -> pd.DataFrame:
    """
    Processa PDFs de Gas/Naturgy i Electricitat/Endesa.

    Paràmetres útils per provar:
    - root_folder_id: per defecte secrets["DRIVE_FOLDER_ID"].
    - file_ids: limita l'execució a IDs concrets de Drive.
    - limit_per_company=1: prova ràpida d'una factura per companyia.
    - limit_per_company=3: prova amb unes quantes factures.
    - limit_per_company=None: processa tots els PDFs compatibles.
    """
    root_folder_id = root_folder_id or st.secrets["DRIVE_FOLDER_ID"]
    drive = get_drive_service()
    inventory = list_invoice_pdfs(drive, root_folder_id)

    if file_ids is not None:
        selected = set(file_ids)
        inventory = [item for item in inventory if item["fitxer_id"] in selected]

    if limit_per_company is not None:
        limited = []
        counts = {}
        for item in inventory:
            key = item["companyia"]
            counts.setdefault(key, 0)
            if counts[key] < limit_per_company:
                limited.append(item)
                counts[key] += 1
        inventory = limited

    if not inventory:
        st.warning("No s'han trobat PDFs compatibles amb Gas/Naturgy o Electricitat/Endesa.")
        return pd.DataFrame(columns=OUTPUT_COLUMNS)

    records = []
    progress = st.progress(0) if show_progress else None
    status = st.empty() if show_progress else None

    for index, metadata in enumerate(inventory, start=1):
        try:
            pdf_bytes = download_pdf_bytes(drive, metadata["fitxer_id"])

            pdf_hash = calculate_pdf_hash(pdf_bytes)

            text, page_count = extract_pdf_text(pdf_bytes)
            

            if not text.strip():
                record = base_record(metadata)
                record["estat_extraccio"] = "revisar"
                record["observacions"] = (
                    f"El PDF no conté text seleccionable ({page_count} pàgines). "
                    "Caldria estudiar si necessita OCR."
                )
            else:
                record = parse_invoice(text, metadata)

            record["observacions"] = (
                (record["observacions"] + f" | Pàgines: {page_count}").strip(" |")
            )
            record["hash_pdf"] = pdf_hash

        except Exception as exc:
            record = base_record(metadata)
            record["estat_extraccio"] = "error"
            # No registrem el text del PDF ni detalls que puguin contenir dades.
            record["observacions"] = f"Error tècnic: {type(exc).__name__}"

        records.append(record)

        if progress is not None:
            progress.progress(index / len(inventory))
            status.write(f"Processant document {index} de {len(inventory)}")

    if status is not None:
        status.write("Processament finalitzat.")

    # Identifiquem PDFs amb contingut binari exactament igual.
    hash_counts = {}

    for record in records:
        pdf_hash = record.get("hash_pdf")
        if pdf_hash:
            hash_counts[pdf_hash] = hash_counts.get(pdf_hash, 0) + 1

    for record in records:
        pdf_hash = record.get("hash_pdf")
        record["possible_duplicat"] = (
            hash_counts.get(pdf_hash, 0) > 1 if pdf_hash else False
        )

    df = pd.DataFrame(records, columns=OUTPUT_COLUMNS)

    for column in ["data_emissio", "data_carrec", "data_inici", "data_fi"]:
        df[column] = pd.to_datetime(df[column], errors="coerce")

    return df

def audit_gas_invoices(df):
    """
    Audita les factures de gas sense eliminar ni modificar
    les dades originals.
    """

    audit = df[df["companyia"].str.contains(
        "naturgy", case=False, na=False
    )].copy()

    # Convertim les dates
    audit["data_inici"] = pd.to_datetime(
        audit["data_inici"], errors="coerce"
    )
    audit["data_fi"] = pd.to_datetime(
        audit["data_fi"], errors="coerce"
    )

    # Ordenem cronològicament
    audit = audit.sort_values(
        ["data_inici", "data_fi"]
    ).reset_index(drop=True)

    # Inicialitzem les columnes d'auditoria
    audit["solapament"] = False
    audit["dies_solapats"] = 0
    audit["periode_llarg"] = False

    # Revisem períodes llargs
    audit["dies_periode"] = (
        audit["data_fi"] - audit["data_inici"]
    ).dt.days + 1

    audit["periode_llarg"] = audit["dies_periode"] > 60

    # Comprovem solapaments entre factures
    for i, row in audit.iterrows():

        if pd.isna(row["data_inici"]) or pd.isna(row["data_fi"]):
            continue

        for j, other in audit.iterrows():

            if i == j:
                continue

            if (
                pd.isna(other["data_inici"])
                or pd.isna(other["data_fi"])
            ):
                continue

            inici = max(row["data_inici"], other["data_inici"])
            final = min(row["data_fi"], other["data_fi"])

            dies = (final - inici).days + 1

            if dies > 0:
                audit.loc[i, "solapament"] = True
                audit.loc[i, "dies_solapats"] = max(
                    audit.loc[i, "dies_solapats"],
                    dies
                )

    # Resum
    resum = {
        "factures": len(audit),
        "duplicats_exactes": int(
            audit["possible_duplicat"].sum()
        ),
        "solapaments": int(audit["solapament"].sum()),
        "periodes_llargs": int(audit["periode_llarg"].sum()),
        "sense_data_inici": int(audit["data_inici"].isna().sum()),
        "sense_data_fi": int(audit["data_fi"].isna().sum()),
    }

    return audit, resum


def audit_endesa_invoices(
    df: pd.DataFrame,
    long_period_days: int = 60,
    tolerance_kwh: float = 0.05,
):
    """
    Audita les factures d'Endesa sense modificar ni eliminar
    cap registre original.

    Comprova:
    - Camps essencials i estat d'extracció.
    - Duplicats documentals i números de factura.
    - Períodes invertits, llargs, solapats i buits.
    - Coherència dels desglossaments de consum, quan existeixen.
    """

    if df is None or df.empty:
        return pd.DataFrame(), {}, pd.DataFrame(), pd.DataFrame()

    companyia = (
        df.get("companyia", pd.Series("", index=df.index))
        .fillna("")
        .astype(str)
        .str.lower()
    )

    servei = (
        df.get("servei", pd.Series("", index=df.index))
        .fillna("")
        .astype(str)
        .str.lower()
    )

    mask = (
        companyia.str.contains("endesa", na=False)
        | servei.str.contains("electricitat", na=False)
    )

    audit = df.loc[mask].copy().reset_index(drop=True)

    if audit.empty:
        return pd.DataFrame(), {}, pd.DataFrame(), pd.DataFrame()

    # ------------------------------------------------------------
    # 1. Normalització de dates i imports
    # ------------------------------------------------------------

    for column in ["data_inici", "data_fi", "data_emissio"]:
        audit[column] = pd.to_datetime(
            audit[column], errors="coerce"
        )

    for column in [
        "consum",
        "import_total",
        "consum_happy_kwh",
        "consum_resto_kwh",
    ]:
        if column in audit.columns:
            audit[column] = pd.to_numeric(
                audit[column], errors="coerce"
            )
        else:
            audit[column] = float("nan")

    # ------------------------------------------------------------
    # 2. Integritat documental
    # ------------------------------------------------------------

    numero = (
        audit["numero_factura"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    audit["numero_duplicat"] = (
        numero.ne("")
        & numero.duplicated(keep=False)
    )

    audit["duplicat_pdf"] = (
        audit["possible_duplicat"]
        .fillna(False)
        .astype(bool)
    )

    audit["estat_no_correcte"] = (
        audit["estat_extraccio"].ne("correcte")
    )

    # Duplicats de període
    audit["periode_duplicat"] = False

    dates_valides = (
        audit["data_inici"].notna()
        & audit["data_fi"].notna()
    )

    if dates_valides.any():
        audit.loc[dates_valides, "periode_duplicat"] = (
            audit.loc[dates_valides]
            .duplicated(
                subset=["data_inici", "data_fi"],
                keep=False,
            )
        )

    # ------------------------------------------------------------
    # 3. Validació temporal
    # ------------------------------------------------------------

    audit["dies_periode_calculats"] = (
        audit["data_fi"] - audit["data_inici"]
    ).dt.days + 1

    audit["periode_invertit"] = (
        audit["data_inici"].notna()
        & audit["data_fi"].notna()
        & (audit["data_fi"] < audit["data_inici"])
    )

    audit["periode_llarg"] = (
        audit["dies_periode_calculats"] > long_period_days
    )

    # ------------------------------------------------------------
    # 4. Coherència dels consums tarifaris
    # ------------------------------------------------------------

    def sum_tariff_readings(value):
        if not isinstance(value, list) or not value:
            return None

        values = []

        for item in value:
            if not isinstance(item, dict):
                continue

            consumption = pd.to_numeric(
                item.get("consum_lectura_kwh"),
                errors="coerce",
            )

            if pd.notna(consumption):
                values.append(float(consumption))

        return sum(values) if values else None

    if "lectures_electricitat" in audit.columns:
        audit["num_lectures_tarifaries"] = (
            audit["lectures_electricitat"].apply(
                lambda value: (
                    len(value)
                    if isinstance(value, list)
                    else 0
                )
            )
        )

        audit["consum_lectures_tarifaries_kwh"] = (
            audit["lectures_electricitat"].apply(
                sum_tariff_readings
            )
        )
    else:
        audit["num_lectures_tarifaries"] = 0
        audit["consum_lectures_tarifaries_kwh"] = None

    audit["diferencia_lectures_tarifaries_kwh"] = (
        audit["consum_lectures_tarifaries_kwh"]
        - audit["consum"]
    )

    audit["desquadra_lectures_tarifaries"] = (
        audit["consum_lectures_tarifaries_kwh"].notna()
        & audit["consum"].notna()
        & (
            audit["diferencia_lectures_tarifaries_kwh"].abs()
            > tolerance_kwh
        )
    )

    # Comprovació específica de Happy + resta d'hores.
    audit["consum_happy_resto_kwh"] = (
        audit["consum_happy_kwh"]
        + audit["consum_resto_kwh"]
    )

    te_happy_resto = (
        audit["consum_happy_kwh"].notna()
        & audit["consum_resto_kwh"].notna()
        & audit["consum"].notna()
    )

    audit["diferencia_happy_resto_kwh"] = (
        audit["consum_happy_resto_kwh"] - audit["consum"]
    )

    audit["desquadra_happy_resto"] = (
        te_happy_resto
        & (
            audit["diferencia_happy_resto_kwh"].abs()
            > tolerance_kwh
        )
    )

    # ------------------------------------------------------------
    # 5. Solapaments entre períodes
    # ------------------------------------------------------------

    intervals = audit[
        dates_valides & ~audit["periode_invertit"]
    ].copy()

    intervals = intervals.sort_values(
        ["data_inici", "data_fi"]
    ).reset_index(drop=True)

    overlap_records = []

    for i in range(len(intervals)):
        first = intervals.iloc[i]

        for j in range(i + 1, len(intervals)):
            second = intervals.iloc[j]

            if second["data_inici"] > first["data_fi"]:
                break

            overlap_start = max(
                first["data_inici"],
                second["data_inici"],
            )

            overlap_end = min(
                first["data_fi"],
                second["data_fi"],
            )

            overlap_days = (
                overlap_end - overlap_start
            ).days + 1

            if overlap_days > 0:
                overlap_records.append({
                    "factura_1": first["numero_factura"],
                    "factura_2": second["numero_factura"],
                    "tipus_factura_1": first["tipus_factura"],
                    "tipus_factura_2": second["tipus_factura"],
                    "inici_solapament": overlap_start,
                    "fi_solapament": overlap_end,
                    "dies_solapats": overlap_days,
                })

    overlaps_df = pd.DataFrame(overlap_records)

    # ------------------------------------------------------------
    # 6. Buits temporals en la cobertura
    # ------------------------------------------------------------

    gaps = []

    running_end = None
    running_invoice = None

    for _, row in intervals.iterrows():

        start = row["data_inici"]
        end = row["data_fi"]

        if running_end is not None:
            if start > running_end + pd.Timedelta(days=1):
                gaps.append({
                    "factura_anterior": running_invoice,
                    "factura_seguent": row["numero_factura"],
                    "data_final_anterior": running_end,
                    "data_inici_seguent": start,
                    "dies_buit": (
                        start - running_end
                    ).days - 1,
                })

        if running_end is None or end > running_end:
            running_end = end
            running_invoice = row["numero_factura"]

    gaps_df = pd.DataFrame(gaps)

    # ------------------------------------------------------------
    # 7. Resum general
    # ------------------------------------------------------------

    summary = {
        "factures": len(audit),
        "numeros_factura_unics": int(
            numero[numero.ne("")].nunique()
        ),
        "sense_numero": int(audit["numero_factura"].isna().sum()),
        "sense_data_inici": int(audit["data_inici"].isna().sum()),
        "sense_data_fi": int(audit["data_fi"].isna().sum()),
        "sense_consum": int(audit["consum"].isna().sum()),
        "sense_import": int(audit["import_total"].isna().sum()),
        "estat_no_correcte": int(audit["estat_no_correcte"].sum()),
        "numeros_duplicats": int(audit["numero_duplicat"].sum()),
        "pdf_duplicats": int(audit["duplicat_pdf"].sum()),
        "períodes_duplicats": int(audit["periode_duplicat"].sum()),
        "períodes_invertits": int(audit["periode_invertit"].sum()),
        "períodes_llargs": int(audit["periode_llarg"].sum()),
        "parelles_solapades": len(overlaps_df),
        "buits_temporals": len(gaps_df),
        "sense_lectures_tarifaries": int(
            audit["num_lectures_tarifaries"].eq(0).sum()
        ),
        "desquadraments_lectures_tarifaries": int(
            audit["desquadra_lectures_tarifaries"].sum()
        ),
        "desquadraments_happy_resto": int(
            audit["desquadra_happy_resto"].sum()
        ),
        "regularitzacions": int(
            audit["tipus_factura"].eq("regularitzacio").sum()
        ),
    }

    return audit, summary, overlaps_df, gaps_df



def show_invoice_results(df: pd.DataFrame) -> None:
    """Mostra resultats i diagnòstics a Streamlit, sense mostrar dades del PDF."""
    if df.empty:
        st.info("No hi ha factures per mostrar.")
        return

    st.subheader("Classificació de les factures")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            "Lectures reals",
            int((df["qualitat_consum"] == "real_factura").sum())
        )

    with col2:
        st.metric(
            "Lectures estimades",
            int((df["qualitat_consum"] == "estimat").sum())
        )

    with col3:
        st.metric(
            "PDFs duplicats",
            int(df["possible_duplicat"].sum())
        )

    st.write("Tipus de factura:")
    st.write(df["tipus_factura"].value_counts(dropna=False))

    st.subheader("Resultat de l'extracció")

    summary = (
        df.groupby(["servei", "companyia", "estat_extraccio"])
        .size()
        .rename("documents")
        .reset_index()
    )
    st.write("Resum per companyia i estat:")
    st.dataframe(summary, use_container_width=True, hide_index=True)

    st.write("Factures extretes:")
    visible_columns = [
        "servei", "companyia", "numero_factura",
        "data_emissio", "data_carrec", "data_inici", "data_fi",
        "dies_facturats", "consum", "unitat_consum",
        "import_total", "tipus_lectura", "qualitat_consum", "consum_apte_model_base", "tipus_factura","estat_extraccio", "possible_duplicat",
        "observacions", "fitxer_nom",
    ]
    st.dataframe(
        df[visible_columns],
        use_container_width=True,
        hide_index=True,
    )

    issues = df[df["estat_extraccio"] != "correcte"]
    if not issues.empty:
        st.warning(f"Hi ha {len(issues)} documents que necessiten revisió.")
        st.dataframe(
            issues[["companyia", "fitxer_nom", "estat_extraccio", "observacions"]],
            use_container_width=True,
            hide_index=True,
        )


def export_invoice_results(df: pd.DataFrame) -> bytes:
    """Genera un CSV en memòria per descarregar des de Streamlit."""
    return df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")



def audit_regularitzacions_naturgy(lectures_df: pd.DataFrame):
    ae = lectures_df[
        lectures_df["tipus_factura"] == "regularitzacio"
    ].copy()

    if ae.empty:
        return pd.DataFrame(), {}

    ae["mateix_valor_lectures"] = (
        ae["lectura_anterior_valor"].notna()
        & ae["lectura_actual_valor"].notna()
        & ae["lectura_anterior_valor"].eq(
            ae["lectura_actual_valor"]
        )
    )

    ae["consum_m3_zero"] = (
        ae["consum_m3"].notna()
        & ae["consum_m3"].eq(0)
    )

    ae["consum_kwh_zero"] = (
        ae["consum_kwh"].notna()
        & ae["consum_kwh"].eq(0)
    )

    ae["dates_correctes"] = (
        ae["data_lectura_anterior"].notna()
        & ae["data_lectura_actual"].notna()
        & (
            ae["data_lectura_actual"]
            >= ae["data_lectura_anterior"]
        )
    )

    ae["tipus_lectures_estimades"] = (
        ae["lectura_anterior_tipus"].eq("estimada")
        & ae["lectura_actual_tipus"].eq("estimada")
    )

    criteris = [
        "mateix_valor_lectures",
        "consum_m3_zero",
        "consum_kwh_zero",
        "dates_correctes",
        "tipus_lectures_estimades",
    ]

    resum = {
        "blocs_AE": len(ae),
        **{
            criteri: int(ae[criteri].sum())
            for criteri in criteris
        },
    }

    return ae, resum





def build_readings_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Construeix una taula amb una fila per cada període
    de lectures extret de les factures.
    """

    rows = []

    for _, record in df.iterrows():

        lectures = record.get("lectures", [])

        if not isinstance(lectures, list):
            continue

        for block in lectures:

            row = {
                "companyia": record.get("companyia"),
                "numero_factura": record.get("numero_factura"),
                "tipus_factura": record.get("tipus_factura"),
                "fitxer_id": record.get("fitxer_id"),
                "fitxer_nom": record.get("fitxer_nom"),
                **block,
            }

            rows.append(row)

    return pd.DataFrame(rows)


def build_fe_billing_dataframe(
    lectures_df: pd.DataFrame,
    factures_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Construeix una taula de períodes de consum facturat
    a partir dels blocs de lectura de les factures FE.

    No interpreta el consum facturat com a consum físic real.
    """

    fe = lectures_df[
        lectures_df["tipus_factura"] == "ordinaria"
    ].copy()

    if fe.empty:
        return pd.DataFrame()

    # Durada del període de lectura
    fe["dies_period"] = (
        pd.to_datetime(fe["data_lectura_actual"])
        - pd.to_datetime(fe["data_lectura_anterior"])
    ).dt.days

    # Tipus de lectura dels dos extrems
    fe["lectures_ambdos_reals"] = (
        fe["lectura_anterior_tipus"].eq("real")
        & fe["lectura_actual_tipus"].eq("real")
    )

    fe["lectura_actual_real"] = (
        fe["lectura_actual_tipus"].eq("real")
    )

    fe["lectura_actual_estimada"] = (
        fe["lectura_actual_tipus"].eq("estimada")
    )

    # Validacions del període
    fe["periode_valid"] = (
        fe["data_lectura_anterior"].notna()
        & fe["data_lectura_actual"].notna()
        & fe["dies_period"].gt(0)
    )

    fe["consum_m3_valid"] = (
        fe["consum_m3"].notna()
        & fe["consum_m3"].ge(0)
    )

    fe["consum_kwh_valid"] = (
        fe["consum_kwh"].notna()
        & fe["consum_kwh"].ge(0)
    )

    # Intensitat diària del consum facturat.
    # No equival necessàriament al consum físic diari.
    fe["consum_facturat_diari_m3"] = (
        fe["consum_m3"] / fe["dies_period"]
    )

    fe.loc[
        ~fe["periode_valid"],
        "consum_facturat_diari_m3"
    ] = None

    # Estat general del bloc
    fe["bloc_valid_facturacio"] = (
        fe["periode_valid"]
        & fe["consum_m3_valid"]
        & fe["consum_kwh_valid"]
    )

    # Incorporar indicador de possible duplicat, sense eliminar res
    if (
        factures_df is not None
        and "possible_duplicat" in factures_df.columns
    ):
        duplicats = (
            factures_df[
                ["fitxer_id", "possible_duplicat"]
            ]
            .drop_duplicates(subset=["fitxer_id"])
        )

        fe = fe.merge(
            duplicats,
            on="fitxer_id",
            how="left",
        )

    else:
        fe["possible_duplicat"] = False

    return fe.sort_values(
        [
            "data_lectura_anterior",
            "data_lectura_actual",
            "numero_factura",
        ],
        kind="stable",
    ).reset_index(drop=True)


def build_ae_economic_dataframe(
    factures_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Construeix l'historial econòmic dels documents AE de Naturgy.

    Conserva el signe original dels imports:
    - Negatiu: abonament.
    - Positiu: càrrec.
    - Zero: import zero.
    - Nul: import no identificat.

    No interpreta els imports com a consums físics.
    """

    required = [
        "numero_factura",
        "fitxer_id",
        "import_total",
    ]

    missing = [
        col for col in required
        if col not in factures_df.columns
    ]

    if missing:
        raise ValueError(
            "Falten camps per construir l'historial AE: "
            + ", ".join(missing)
        )

    ae = factures_df.copy()

    # Identificar documents AE pel número de factura.
    ae["_numero_normalitzat"] = (
        ae["numero_factura"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    ae = ae[
        ae["_numero_normalitzat"].str.startswith(
            "AE", na=False
        )
    ].copy()

    if ae.empty:
        return pd.DataFrame()

    # Evitar comptar dues vegades el mateix fitxer.
    ae = ae.drop_duplicates(
        subset=["fitxer_id"],
        keep="first",
    )

    ae["import_total"] = pd.to_numeric(
        ae["import_total"],
        errors="coerce",
    )

    ae["tipus_moviment_economic"] = "import_no_identificat"

    ae.loc[
        ae["import_total"] < 0,
        "tipus_moviment_economic",
    ] = "abonament"

    ae.loc[
        ae["import_total"] > 0,
        "tipus_moviment_economic",
    ] = "carrec"

    ae.loc[
        ae["import_total"].eq(0),
        "tipus_moviment_economic",
    ] = "import_zero"

    ae["numero_factura"] = ae["_numero_normalitzat"]
    ae = ae.drop(columns=["_numero_normalitzat"])

    columnes = [
        "numero_factura",
        "data_emissio",
        "data_inici",
        "data_fi",
        "import_total",
        "tipus_moviment_economic",
        "fitxer_nom",
        "fitxer_id",
        "possible_duplicat",
        "estat_extraccio",
    ]

    columnes = [
        col for col in columnes
        if col in ae.columns
    ]

    return ae[columnes].sort_values(
        "numero_factura"
    ).reset_index(drop=True)


def summarize_ae_economic_dataframe(
    ae_df: pd.DataFrame,
    regularitzacions_config: dict,
    factures_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Resumeix els imports AE per episodi de regularització.

    Només calcula un total AE fiable quan:
    - Tots els documents configurats s'han trobat.
    - Cada número de factura apareix una sola vegada.
    - Tots els imports estan identificats.

    La factura FE posterior es mostra separadament.
    No se sumen automàticament els imports FE i AE.
    """

    if ae_df.empty:
        return pd.DataFrame()

    factures = factures_df.copy()

    factures["_numero_normalitzat"] = (
        factures["numero_factura"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    rows = []

    for regularitzacio_id, config in regularitzacions_config.items():

        numeros_esperats = [
            str(numero).strip().upper()
            for numero in config.get("factures_ae", [])
        ]

        grup = ae_df[
            ae_df["numero_factura"].isin(numeros_esperats)
        ].copy()

        comptador = (
            grup["numero_factura"]
            .value_counts()
        )

        documents_faltants = [
            numero for numero in numeros_esperats
            if comptador.get(numero, 0) == 0
        ]

        documents_duplicats = [
            numero for numero in numeros_esperats
            if comptador.get(numero, 0) > 1
        ]

        documents_complets = (
            len(documents_faltants) == 0
            and len(documents_duplicats) == 0
            and len(grup) == len(numeros_esperats)
            and grup["import_total"].notna().all()
        )

        import_total_ae = (
            grup["import_total"].sum()
            if documents_complets
            else None
        )

        factura_fe = str(
            config.get("factura_fe_posterior", "")
        ).strip().upper()

        fe = factures[
            factures["_numero_normalitzat"].eq(factura_fe)
        ].copy()

        import_fe = None

        if (
            len(fe) == 1
            and pd.notna(fe.iloc[0]["import_total"])
        ):
            import_fe = pd.to_numeric(
                fe.iloc[0]["import_total"],
                errors="coerce",
            )

        rows.append({
            "regularitzacio_id": regularitzacio_id,
            "documents_esperats": len(numeros_esperats),
            "documents_trobats": int(
                grup["numero_factura"].nunique()
            ),
            "documents_faltants": documents_faltants,
            "documents_duplicats": documents_duplicats,
            "num_abonaments": int(
                grup["tipus_moviment_economic"]
                .eq("abonament").sum()
            ),
            "num_carrecs": int(
                grup["tipus_moviment_economic"]
                .eq("carrec").sum()
            ),
            "num_import_zero": int(
                grup["tipus_moviment_economic"]
                .eq("import_zero").sum()
            ),
            "num_import_no_identificat": int(
                grup["tipus_moviment_economic"]
                .eq("import_no_identificat").sum()
            ),
            "import_total_ae": import_total_ae,
            "factura_fe_posterior": factura_fe,
            "import_fe_posterior": import_fe,
            "conciliacio_completa": documents_complets,
            "observacions": config.get("observacions", ""),
        })

    return pd.DataFrame(rows)



def build_temporal_reconciliation_dataframe(
    consum_real_df: pd.DataFrame,
    fe_unica_df: pd.DataFrame,
    lectures_df: pd.DataFrame,
) -> dict:
    """
    Relaciona cada interval entre lectures físiques reals amb:
    - Factures FE que queden íntegrament dins de l'interval.
    - Blocs AE que queden íntegrament dins de l'interval.
    - Documents que només hi coincideixen parcialment.

    Els consums FE i AE es mantenen separats.
    No es reparteixen consums entre intervals.
    """

    real = consum_real_df.copy()
    fe = fe_unica_df.copy()
    ae = lectures_df[
        lectures_df["tipus_factura"] == "regularitzacio"
    ].copy()

    # Convertim les dates
    columnes_dates = {
        "real": ["data_inici", "data_fi"],
        "fe": ["data_lectura_anterior", "data_lectura_actual"],
        "ae": ["data_lectura_anterior", "data_lectura_actual"],
    }

    for columna in columnes_dates["real"]:
        real[columna] = pd.to_datetime(
            real[columna], errors="coerce"
        )

    for columna in columnes_dates["fe"]:
        fe[columna] = pd.to_datetime(
            fe[columna], errors="coerce"
        )

    for columna in columnes_dates["ae"]:
        ae[columna] = pd.to_datetime(
            ae[columna], errors="coerce"
        )

    # Només considerem períodes amb dates vàlides
    fe = fe.dropna(
        subset=[
            "data_lectura_anterior",
            "data_lectura_actual",
        ]
    ).copy()

    ae = ae.dropna(
        subset=[
            "data_lectura_anterior",
            "data_lectura_actual",
        ]
    ).copy()

    # Identifiquem els períodes FE i AE amb durada positiva
    fe = fe[
        fe["data_lectura_actual"]
        > fe["data_lectura_anterior"]
    ].copy()

    ae = ae[
        ae["data_lectura_actual"]
        > ae["data_lectura_anterior"]
    ].copy()

    resum = []
    detall_fe = []
    detall_ae = []

    for interval_id, (_, interval) in enumerate(
        real.iterrows(), start=1
    ):
        inici = interval["data_inici"]
        fi = interval["data_fi"]

        if pd.isna(inici) or pd.isna(fi) or fi <= inici:
            continue

        # --------------------------------------------------
        # FE: períodes que coincideixen amb l'interval físic
        # --------------------------------------------------

        fe_solapa = (
            (fe["data_lectura_anterior"] < fi)
            & (fe["data_lectura_actual"] > inici)
        )

        fe_dins = (
            fe_solapa
            & (fe["data_lectura_anterior"] >= inici)
            & (fe["data_lectura_actual"] <= fi)
        )

        fe_completes = fe[fe_dins].copy()
        fe_parcials = fe[fe_solapa & ~fe_dins].copy()

        # --------------------------------------------------
        # AE: blocs que coincideixen amb l'interval físic
        # --------------------------------------------------

        ae_solapa = (
            (ae["data_lectura_anterior"] < fi)
            & (ae["data_lectura_actual"] > inici)
        )

        ae_dins = (
            ae_solapa
            & (ae["data_lectura_anterior"] >= inici)
            & (ae["data_lectura_actual"] <= fi)
        )

        ae_completes = ae[ae_dins].copy()
        ae_parcials = ae[ae_solapa & ~ae_dins].copy()

        # --------------------------------------------------
        # Acumulem el detall FE
        # --------------------------------------------------

        for _, factura in fe_completes.iterrows():
            detall_fe.append({
                "interval_id": interval_id,
                "numero_factura": factura.get("numero_factura"),
                "data_inici": factura["data_lectura_anterior"],
                "data_fi": factura["data_lectura_actual"],
                "consum_m3": factura.get("consum_m3"),
                "consum_kwh": factura.get("consum_kwh"),
                "lectura_anterior_tipus": factura.get(
                    "lectura_anterior_tipus"
                ),
                "lectura_actual_tipus": factura.get(
                    "lectura_actual_tipus"
                ),
            })

        # --------------------------------------------------
        # Acumulem el detall AE
        # --------------------------------------------------

        for _, bloc in ae_completes.iterrows():
            detall_ae.append({
                "interval_id": interval_id,
                "numero_factura": bloc.get("numero_factura"),
                "ordre_bloc": bloc.get("ordre_bloc"),
                "data_inici": bloc["data_lectura_anterior"],
                "data_fi": bloc["data_lectura_actual"],
                "consum_m3": bloc.get("consum_m3"),
                "consum_kwh": bloc.get("consum_kwh"),
                "lectura_anterior_valor": bloc.get(
                    "lectura_anterior_valor"
                ),
                "lectura_actual_valor": bloc.get(
                    "lectura_actual_valor"
                ),
            })

        # --------------------------------------------------
        # Resum de l'interval físic
        # --------------------------------------------------

        resum.append({
            "interval_id": interval_id,
            "data_inici": inici,
            "data_fi": fi,
            "dies": (fi - inici).days,
            "lectura_inicial": interval.get("lectura_inicial"),
            "lectura_final": interval.get("lectura_final"),
            "consum_real_m3": interval.get("consum_real_m3"),
            "apte_model": interval.get("apte_model"),

            "num_factures_FE": len(fe_completes),
            "consum_FE_m3": pd.to_numeric(
                fe_completes["consum_m3"],
                errors="coerce"
            ).sum(min_count=1),
            "consum_FE_kwh": pd.to_numeric(
                fe_completes["consum_kwh"],
                errors="coerce"
            ).sum(min_count=1),

            "num_bloques_AE": len(ae_completes),
            "consum_AE_m3": pd.to_numeric(
                ae_completes["consum_m3"],
                errors="coerce"
            ).sum(min_count=1),
            "consum_AE_kwh": pd.to_numeric(
                ae_completes["consum_kwh"],
                errors="coerce"
            ).sum(min_count=1),

            "FE_parcials": len(fe_parcials),
            "AE_parcials": len(ae_parcials),
        })

    resum_df = pd.DataFrame(resum)
    fe_detall_df = pd.DataFrame(detall_fe)
    ae_detall_df = pd.DataFrame(detall_ae)

    return {
        "resum": resum_df,
        "detall_FE": fe_detall_df,
        "detall_AE": ae_detall_df,
    }



def deduplicate_fe_dataframe(
    fe_df: pd.DataFrame,
    factures_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:

    metadata = factures_df[
        ["fitxer_id", "hash_pdf", "possible_duplicat"]
    ].drop_duplicates(subset=["fitxer_id"])

    result = fe_df.drop(
        columns=["hash_pdf", "possible_duplicat"],
        errors="ignore",
    ).merge(
        metadata,
        on="fitxer_id",
        how="left",
    )

    result["duplicat_exacte"] = (
        result["hash_pdf"].notna()
        & result.duplicated(
            subset=["hash_pdf"],
            keep=False,
        )
    )

    # Conservem totes les files sense hash:
    # no podem assegurar que siguin duplicats.
    amb_hash = result[result["hash_pdf"].notna()].copy()
    sense_hash = result[result["hash_pdf"].isna()].copy()

    amb_hash_unic = amb_hash.drop_duplicates(
        subset=["hash_pdf"],
        keep="first",
    )

    fe_unica = pd.concat(
        [amb_hash_unic, sense_hash],
        ignore_index=True,
    )

    fe_unica = fe_unica.sort_values(
        [
            "data_lectura_anterior",
            "data_lectura_actual",
        ],
        kind="stable",
    ).reset_index(drop=True)

    duplicats = result[
        result["duplicat_exacte"]
    ].copy()

    return fe_unica, duplicats



def audit_fe_continuity(fe_unica_df):
    fe = fe_unica_df.copy()

    # Convertim explícitament les dates a datetime de pandas
    fe["data_lectura_anterior"] = pd.to_datetime(
        fe["data_lectura_anterior"],
        errors="coerce"
    )
    fe["data_lectura_actual"] = pd.to_datetime(
        fe["data_lectura_actual"],
        errors="coerce"
    )

    # Durada de cada període
    fe["dies_period"] = (
        fe["data_lectura_actual"]
        - fe["data_lectura_anterior"]
    ).dt.days

    # Períodes sense dates vàlides o amb durada zero/negativa
    periodes_no_valids = fe[
        fe["dies_period"].isna() | fe["dies_period"].le(0)
    ].copy()

    # Només períodes amb durada positiva
    valid = fe[
        fe["dies_period"].gt(0)
    ].copy()

    valid = valid.sort_values(
        ["data_lectura_anterior", "data_lectura_actual"],
        kind="stable"
    ).reset_index(drop=True)

    # Comprovem la continuïtat entre períodes consecutius
    valid["data_inici_seguent"] = (
        valid["data_lectura_anterior"].shift(-1)
    )

    valid["diferencia_dies"] = (
        valid["data_inici_seguent"]
        - valid["data_lectura_actual"]
    ).dt.days

    transicions = valid.dropna(
        subset=["data_inici_seguent"]
    ).copy()

    buits = transicions[
        transicions["diferencia_dies"] > 0
    ].copy()

    solapaments = transicions[
        transicions["diferencia_dies"] < 0
    ].copy()

    continus = transicions[
        transicions["diferencia_dies"] == 0
    ].copy()

    resum = {
        "factures_FE_uniques": len(fe),
        "periodes_positius": len(valid),
        "periodes_no_valids": len(periodes_no_valids),
        "transicions_continues": len(continus),
        "buits_temporals": len(buits),
        "solapaments_temporals": len(solapaments),
    }

    return {
        "resum": resum,
        "periodes_no_valids": periodes_no_valids,
        "buits": buits,
        "solapaments": solapaments,
        "continus": continus,
    }




def build_regularitzacions_dataframe(
    lectures_df: pd.DataFrame,
    config: dict,
) -> pd.DataFrame:

    resultats = []

    for regularitzacio_id, dades in config.items():

        factures_ae = dades["factures_ae"]
        factura_fe_posterior = dades["factura_fe_posterior"]

        # Blocs AE que formen la regularització
        ae = lectures_df[
            (lectures_df["tipus_factura"] == "regularitzacio")
            & (lectures_df["numero_factura"].isin(factures_ae))
        ].copy()

        if ae.empty:
            raise ValueError(
                f"No s'han trobat blocs AE per a {regularitzacio_id}"
            )

        factures_trobades = set(ae["numero_factura"].dropna())
        factures_esperades = set(factures_ae)

        if factures_trobades != factures_esperades:
            raise ValueError(
                f"Les factures AE de {regularitzacio_id} "
                "no coincideixen amb la configuració."
            )

        ae = ae.sort_values(
            [
                "data_lectura_anterior",
                "data_lectura_actual",
                "ordre_bloc",
            ],
            kind="stable",
        ).reset_index(drop=True)

        # Primer i últim fragment de tota la regularització
        primer_bloc = ae.iloc[0]
        ultim_bloc = ae.iloc[-1]

        # Primera FE posterior
        fe = lectures_df[
            (lectures_df["tipus_factura"] == "ordinaria")
            & (
                lectures_df["numero_factura"]
                == factura_fe_posterior
            )
        ].copy()

        if len(fe) != 1:
            raise ValueError(
                f"La FE posterior de {regularitzacio_id} "
                f"hauria de tenir un únic bloc. "
                f"S'han trobat {len(fe)}."
            )

        fe_posterior = fe.iloc[0]

        # Referència final: lectura anterior de la FE posterior
        referencia_final = fe_posterior[
            "lectura_anterior_valor"
        ]

        # Comprovació independent de continuïtat
        coincideix_referencia_final = (
            pd.notna(referencia_final)
            and pd.notna(ultim_bloc["lectura_actual_valor"])
            and referencia_final
            == ultim_bloc["lectura_actual_valor"]
        )

        resultats.append({
            "regularitzacio_id": regularitzacio_id,

            "factures_ae": factures_ae,
            "num_documents_ae": len(factures_trobades),
            "num_blocs_ae": len(ae),

            "data_inici": primer_bloc[
                "data_lectura_anterior"
            ],
            "data_fi": ultim_bloc[
                "data_lectura_actual"
            ],

            "referencia_inicial": primer_bloc[
                "lectura_anterior_valor"
            ],
            "referencia_inicial_fiable": (
                dades["referencia_inicial_fiable"]
            ),

            "referencia_final": referencia_final,
            "data_referencia_final": fe_posterior[
                "data_lectura_anterior"
            ],

            "factura_fe_posterior": factura_fe_posterior,

            "consum_regularitzat_m3": ae[
                "consum_m3"
            ].sum(min_count=1),

            "consum_regularitzat_kwh": ae[
                "consum_kwh"
            ].sum(min_count=1),

            "coincideix_referencia_final": (
                coincideix_referencia_final
            ),

            "observacions": dades.get("observacions"),
        })

    return pd.DataFrame(resultats)



def build_reading_points_dataframe(lectures_df: pd.DataFrame) -> pd.DataFrame:
    """
    Converteix cada període de lectures en dues observacions:
    lectura anterior i lectura actual.

    Conserva la factura d'origen i el tipus de lectura.
    """

    rows = []

    for _, record in lectures_df.iterrows():

        for costat in ("anterior", "actual"):

            rows.append({
                "companyia": record.get("companyia"),
                "numero_factura": record.get("numero_factura"),
                "tipus_factura": record.get("tipus_factura"),
                "fitxer_id": record.get("fitxer_id"),
                "ordre_bloc": record.get("ordre_bloc"),

                "costat_lectura": costat,

                "data_lectura": record.get(
                    f"data_lectura_{costat}"
                ),
                "lectura_valor": record.get(
                    f"lectura_{costat}_valor"
                ),
                "lectura_tipus": record.get(
                    f"lectura_{costat}_tipus"
                ),
            })

    points_df = pd.DataFrame(rows)

    if not points_df.empty:
        points_df["data_lectura"] = pd.to_datetime(
            points_df["data_lectura"],
            errors="coerce"
        )

        points_df = points_df.sort_values(
            ["data_lectura", "numero_factura", "ordre_bloc"],
            kind="stable"
        ).reset_index(drop=True)

    return points_df


def build_real_consumption_dataframe(
    points_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Calcula el consum físic entre lectures reals/facilitades
    consecutives.

    Les lectures estimades i les regularitzacions no
    intervenen en aquest càlcul.
    """

    real_df = points_df[
        (points_df["lectura_tipus"] == "real")
        & (points_df["tipus_factura"] == "ordinaria")
    ].copy()

    if real_df.empty:
        return pd.DataFrame()

    # Una observació per data i valor.
    # Les repeticions coincidents es consoliden.
    real_df = real_df.drop_duplicates(
        subset=["data_lectura", "lectura_valor"]
    )

    # Comprovem que no hi hagi lectures contradictòries
    # en una mateixa data.
    conflicts = (
        real_df.groupby("data_lectura")["lectura_valor"]
        .nunique()
    )

    if (conflicts > 1).any():
        raise ValueError(
            "Hi ha dates amb més d'un valor de lectura real."
        )

    real_df = real_df.sort_values("data_lectura").copy()

    # Construïm els intervals entre lectures consecutives.
    result = pd.DataFrame({
        "data_inici": real_df["data_lectura"].shift(1),
        "data_fi": real_df["data_lectura"],
        "lectura_inicial": real_df["lectura_valor"].shift(1),
        "lectura_final": real_df["lectura_valor"],
    })

    result = result.dropna().reset_index(drop=True)

    result["dies"] = (
        result["data_fi"] - result["data_inici"]
    ).dt.days

    result["consum_real_m3"] = (
        result["lectura_final"] - result["lectura_inicial"]
    )

    result["consum_diari_m3"] = (
        result["consum_real_m3"] / result["dies"]
    )

    # Excloem el primer interval del model
    result["apte_model"] = True
    result["motiu_exclusio"] = None

    if not result.empty:
        result.loc[0, "apte_model"] = False
        result.loc[0, "motiu_exclusio"] = (
            "Primer interval: origen de la sèrie no validat"
        )

    return result


def prepare_consumption_model_dataframe(
    consum_real_df: pd.DataFrame,
) -> pd.DataFrame:

    if consum_real_df.empty:
        return pd.DataFrame()

    required = [
        "data_inici",
        "data_fi",
        "dies",
        "consum_real_m3",
        "consum_diari_m3",
        "apte_model",
    ]

    missing = [
        column for column in required
        if column not in consum_real_df.columns
    ]

    if missing:
        raise ValueError(
            f"Falten columnes necessàries: {missing}"
        )

    result = consum_real_df.copy()

    result["dies_valids"] = result["dies"].gt(0)

    result["consum_valid"] = (
        result["consum_real_m3"].notna()
        & result["consum_real_m3"].ge(0)
    )

    result["apte_model_final"] = (
        result["apte_model"].fillna(False).astype(bool)
        & result["dies_valids"]
        & result["consum_valid"]
    )

    result["consum_diari_m3"] = (
        result["consum_real_m3"] / result["dies"]
    )

    result["motiu_exclusio_model"] = None

    result.loc[
        ~result["dies_valids"],
        "motiu_exclusio_model",
    ] = "Durada de l'interval no vàlida"

    result.loc[
        ~result["consum_valid"],
        "motiu_exclusio_model",
    ] = "Consum físic no vàlid"

    result.loc[
        ~result["apte_model"].fillna(False).astype(bool)
        & result["dies_valids"]
        & result["consum_valid"],
        "motiu_exclusio_model",
    ] = "Interval exclòs per criteri de qualitat"

    return result






import plotly.express as px
import pandas as pd


def plot_gas_invoice_timeline(df):

    gas = df[
        df["companyia"].str.contains(
            "naturgy", case=False, na=False
        )
    ].copy()

    gas["data_inici"] = pd.to_datetime(
        gas["data_inici"], errors="coerce"
    )

    gas["data_fi"] = pd.to_datetime(
        gas["data_fi"], errors="coerce"
    )

    gas = gas.dropna(
        subset=["data_inici", "data_fi"]
    )

    gas = gas.sort_values(
        ["data_inici", "data_fi"]
    ).reset_index(drop=True)

    gas["factura"] = [
        f"Factura {i+1}" for i in range(len(gas))
    ]

    gas["categoria"] = gas.apply(
        lambda row: (
            "Regularització (AE)"
            if row["tipus_factura"] == "regularitzacio"
            else "Ordinària duplicada"
            if row["possible_duplicat"]
            else "Ordinària (FE)"
        ),
        axis=1
    )

    fig = px.timeline(
        gas,
        x_start="data_inici",
        x_end="data_fi",
        y="factura",
        color="categoria",
        hover_data=[
            "data_inici",
            "data_fi",
            "dies_facturats",
            "tipus_lectura",
            "consum",
            "import_total",
            "fitxer_nom"
        ],
        category_orders={
            "factura": gas["factura"].tolist()
        },
        color_discrete_map={
            "Ordinària (FE)": "#1f77b4",
            "Regularització (AE)": "#ff7f0e",
            "Ordinària duplicada": "#999999"
        },
        title="Cobertura temporal de les factures de gas"
    )

    fig.update_yaxes(
        autorange="reversed",
        title="Documents"
    )

    fig.update_xaxes(
        title="Període facturat",
        dtick="M1",
        tickformat="%b\n%Y"
    )

    fig.update_layout(
        height=max(500, len(gas) * 28),
        legend_title="Tipus de factura",
        hovermode="closest"
    )

    return fig


def summarize_gas_coverage(df):

    gas = df[
        df["companyia"].str.contains(
            "naturgy", case=False, na=False
        )
    ].copy()

    gas["data_inici"] = pd.to_datetime(
        gas["data_inici"], errors="coerce"
    )

    gas["data_fi"] = pd.to_datetime(
        gas["data_fi"], errors="coerce"
    )

    gas = gas.dropna(
        subset=["data_inici", "data_fi"]
    )

    def merge_intervals(subset):
        intervals = sorted(
            zip(subset["data_inici"], subset["data_fi"])
        )

        merged = []

        for start, end in intervals:
            if not merged or start > merged[-1][1] + pd.Timedelta(days=1):
                merged.append([start, end])
            else:
                merged[-1][1] = max(merged[-1][1], end)

        return merged

    fe = gas[gas["tipus_factura"] == "ordinaria"]
    ae = gas[gas["tipus_factura"] == "regularitzacio"]

    fe_intervals = merge_intervals(fe)
    all_intervals = merge_intervals(gas)

    def count_days(intervals):
        return sum(
            (end - start).days + 1
            for start, end in intervals
        )

    fe_days = count_days(fe_intervals)
    all_days = count_days(all_intervals)

    ae_only_days = all_days - fe_days

    return {
        "dies_FE": fe_days,
        "dies_AE_sense_FE": ae_only_days,
        "dies_coberts_total": all_days
    }


