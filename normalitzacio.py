
"""
normalitzacio.py

Normalització de les dades extretes de les factures.

Genera:
- factures_norm_df: una fila per document.
- consums_df: una fila per factura i període de consum.
- lectures_df: una fila per lectura o tram de comptador.
- economia_df: una fila per concepte econòmic.

No modifica el DataFrame original ni elimina documents.
"""

from __future__ import annotations

import math

import pandas as pd


# ================================================================
# CONFIGURACIÓ
# ================================================================

# Data d'entrada a viure al pis.
# Modificar-la si es coneix el dia exacte.
DATA_INICI_OCUPACIO = pd.Timestamp("2023-07-01")

# Tolerància per validar la suma P1 + P2 + P3.
# S'accepta una diferència màxima de 0,5 kWh o del 0,5%.
TOLERANCIA_P123_ABSOLUTA = 0.5
TOLERANCIA_P123_RELATIVA = 0.005


# Camps econòmics desglossats d'Aigües de Barcelona.
# No incloem import_factura_aigua perquè és un subtotal
# que duplicaria els seus components.
CONCEPTES_ECONOMICS_AIGUA = [
    "import_subministrament_aigua",
    "import_canon_aigua",
    "import_iva_aigua",
    "import_clavegueram",
    "import_residus",
    "import_tmtr",
]


# ================================================================
# FUNCIONS AUXILIARS
# ================================================================

def _bool_value(value, default=False):
    """Converteix valors diversos a booleans de manera segura."""

    if pd.isna(value):
        return default

    if isinstance(value, bool):
        return value

    if isinstance(value, (int, float)):
        return bool(value)

    value = str(value).strip().lower()

    if value in {"true", "1", "sí", "si", "yes"}:
        return True

    if value in {"false", "0", "no"}:
        return False

    return default


def _normalitzar_consum_des_lectures(lectures, camp):
    """
    Recupera i suma el consum d'un camp dels blocs de lectura.

    Retorna None si no hi ha blocs o si algun bloc no conté
    un valor numèric vàlid.
    """

    registres = _nested_records(lectures)

    if not registres:
        return None

    valors = []

    for registre in registres:

        valor = registre.get(camp)

        if valor is None:
            return None

        # Admet valors numèrics i textos amb coma decimal.
        if isinstance(valor, str):
            valor = valor.strip().replace(",", ".")

        try:
            valor = float(valor)
        except (TypeError, ValueError):
            return None

        if pd.isna(valor) or valor < 0:
            return None

        valors.append(valor)

    return sum(valors)


def _normalitzar_companyia(value):
    """Normalitza els noms de companyia."""

    value = str(value or "").strip().lower()

    if "agbar" in value or "aigües" in value or "aigues" in value:
        return "Agbar"

    if "endesa" in value:
        return "Endesa"

    if "naturgy" in value:
        return "Naturgy"

    return str(value).strip()


def _normalitzar_tipus_lectura(companyia, value):
    """
    Normalitza el tipus de lectura sense perdre el valor original.

    Agbar:
        real / estimada

    Naturgy:
        real / facilitada -> real
        estimada -> estimada

    Endesa:
        no informada
    """

    if pd.isna(value) or str(value).strip() == "":
        return "no_informada"

    value = str(value).strip().lower()

    if companyia == "Naturgy":
        if value in {"real", "facilitada"}:
            return "real"

        if value == "estimada":
            return "estimada"

    if companyia == "Agbar":
        if value in {"real", "estimada"}:
            return value

    return value


def _normalitzar_tipus_factura(row):
    """Identifica factures ordinàries i regularitzacions."""

    tipus = str(row.get("tipus_factura", "")).strip().lower()
    numero = str(row.get("numero_factura", "")).strip().upper()

    if (
        "regularitz" in tipus
        or "ajust" in tipus
        or "crèdit" in tipus
        or "credito" in tipus
        or numero.startswith("AE")
    ):
        return "regularitzacio"

    if (
        "ordinaria" in tipus
        or "ordinària" in tipus
        or "normal" in tipus
        or numero.startswith("FE")
    ):
        return "ordinaria"

    return "no_identificada"


def _nested_records(value):
    """Converteix una estructura niada en una llista de diccionaris."""

    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]

    if isinstance(value, dict):
        return [value]

    return []


def _numeric_series(df, column):
    """Retorna una columna numèrica, o una sèrie buida de valors nuls."""

    if column not in df.columns:
        return pd.Series(float("nan"), index=df.index)

    return pd.to_numeric(df[column], errors="coerce")


# ================================================================
# 1. NORMALITZACIÓ DE FACTURES
# ================================================================

def normalitzar_factures(
    factures_df: pd.DataFrame,
    data_inici_ocupacio=DATA_INICI_OCUPACIO,
) -> pd.DataFrame:
    """
    Prepara una còpia del DataFrame original.

    Identifica:
    - Períodes anteriors a l'ocupació.
    - Períodes de transició.
    - Períodes íntegrament posteriors a l'ocupació.
    - Duplicats documentals i lògics.
    - Tipus de lectura i tipus de factura normalitzats.
    """

    if factures_df is None or factures_df.empty:
        return pd.DataFrame()

    df = factures_df.copy()

    data_inici_ocupacio = pd.Timestamp(data_inici_ocupacio)

    # ------------------------------------------------------------
    # Identificador de document
    # ------------------------------------------------------------

    def identificador_absent(series):
        text = series.astype("string").str.strip().str.lower()
        sentinelles = {
            "", "none", "nan", "<na>", "null", "nat", "n/a",
        }
        return series.isna() | text.isin(sentinelles)

    if "fitxer_id" in df.columns:
        df.loc[identificador_absent(df["fitxer_id"]), "fitxer_id"] = pd.NA

    if "factura_id" not in df.columns:
        if "fitxer_id" in df.columns:
            df["factura_id"] = df["fitxer_id"].astype("string")
        else:
            df["factura_id"] = pd.Series(pd.NA, index=df.index, dtype="string")
    else:
        absent_factura_id = identificador_absent(df["factura_id"])
        if "fitxer_id" in df.columns:
            disponibles = ~identificador_absent(df["fitxer_id"])
            df["factura_id"] = df["factura_id"].astype(object)
            df.loc[absent_factura_id & disponibles, "factura_id"] = (
                df.loc[absent_factura_id & disponibles, "fitxer_id"].astype(str)
            )
            df.loc[absent_factura_id & ~disponibles, "factura_id"] = pd.NA
        else:
            df.loc[absent_factura_id, "factura_id"] = pd.NA

    # ------------------------------------------------------------
    # Dates
    # ------------------------------------------------------------

    for column in [
        "data_emissio",
        "data_carrec",
        "data_inici",
        "data_fi",
    ]:
        if column in df.columns:
            df[column] = pd.to_datetime(
                df[column],
                errors="coerce",
            )

    # ------------------------------------------------------------
    # Valors numèrics
    # ------------------------------------------------------------

    numeric_columns = [
        "consum",
        "consum_m3",
        "consum_kwh",
        "consum_p1_kwh",
        "consum_p2_kwh",
        "consum_p3_kwh",
        "dies_facturats",
        "import_total",
        "import_factura_aigua",
        "import_subministrament_aigua",
        "import_quota_servei_aigua",
        "import_consum_variable_aigua",
        "consum_m3_detall_subministrament",
        "preu_mitja_variable_aigua_eur_m3",
        "import_canon_aigua",
        "import_clavegueram",
        "import_iva_aigua",
        "import_residus",
        "import_tmtr",
    ]

    for column in numeric_columns:
        if column in df.columns:
            df[column] = pd.to_numeric(
                df[column],
                errors="coerce",
            )

    # ------------------------------------------------------------
    # Companyia i tipus de lectura
    # ------------------------------------------------------------

    df["companyia_normalitzada"] = (
        df["companyia"].apply(_normalitzar_companyia)
    )

    if "tipus_lectura" not in df.columns:
        df["tipus_lectura"] = None

    df["tipus_lectura_original"] = df["tipus_lectura"]

    df["tipus_lectura_normalitzat"] = df.apply(
        lambda row: _normalitzar_tipus_lectura(
            row["companyia_normalitzada"],
            row["tipus_lectura_original"],
        ),
        axis=1,
    )

    df["tipus_factura_normalitzat"] = df.apply(
        _normalitzar_tipus_factura,
        axis=1,
    )

    # ------------------------------------------------------------
    # Validesa temporal
    # ------------------------------------------------------------

    df["periode_valid"] = (
        df["data_inici"].notna()
        & df["data_fi"].notna()
        & (df["data_fi"] >= df["data_inici"])
    )

    df["dies_periode_calculats"] = (
        df["data_fi"] - df["data_inici"]
    ).dt.days

    df["fase_ocupacio"] = "dates_no_valides"

    df.loc[
        df["periode_valid"]
        & (df["data_fi"] < data_inici_ocupacio),
        "fase_ocupacio",
    ] = "abans_ocupacio"

    df.loc[
        df["periode_valid"]
        & (df["data_inici"] < data_inici_ocupacio)
        & (df["data_fi"] >= data_inici_ocupacio),
        "fase_ocupacio",
    ] = "transicio"

    df.loc[
        df["periode_valid"]
        & (df["data_inici"] >= data_inici_ocupacio),
        "fase_ocupacio",
    ] = "ocupacio"

    df["periode_complet_post_ocupacio"] = (
        df["fase_ocupacio"] == "ocupacio"
    )

    # ------------------------------------------------------------
    # Duplicats
    # ------------------------------------------------------------

    df["possible_duplicat_normalitzat"] = False
    if "possible_duplicat" in df.columns:
        df["possible_duplicat_normalitzat"] = (
            df["possible_duplicat"].apply(_bool_value)
        )

    if "duplicat_exclos" in df.columns:
        df["duplicat_exclos"] = (
            df["duplicat_exclos"].apply(_bool_value)
        )
    else:
        df["duplicat_exclos"] = False
    motiu_preexistent = (
        df["motiu_duplicat"].fillna("").astype(str)
        if "motiu_duplicat" in df.columns
        else pd.Series("", index=df.index, dtype=object)
    )
    if "motiu_duplicat_manual" in df.columns:
        motiu_manual = df["motiu_duplicat_manual"].fillna("").astype(str)
    else:
        motiu_manual = pd.Series("", index=df.index, dtype=object)
    motiu_auto_preexistent = (
        df["motiu_duplicat_automatic"].fillna("").astype(str)
        if "motiu_duplicat_automatic" in df.columns
        else pd.Series("", index=df.index, dtype=object)
    )
    if "motiu_duplicat_llegat" in df.columns:
        motiu_llegat = df["motiu_duplicat_llegat"].fillna("").astype(str)
    else:
        # Només tractem el camp combinat com a llegat quan els camps
        # separats no donen cap evidència d'origen manual o automàtic.
        motiu_llegat = motiu_preexistent.where(
            motiu_manual.str.strip().eq("")
            & motiu_auto_preexistent.str.strip().eq(""),
            "",
        )
    df["motiu_duplicat_manual"] = motiu_manual
    df["motiu_duplicat_llegat"] = motiu_llegat
    df["motiu_duplicat_automatic"] = ""
    df["motiu_duplicat"] = motiu_manual.where(
        motiu_manual.str.strip().ne(""), motiu_llegat
    )

    # Respectem qualsevol exclusió manual ja existent.

    # A. PDFs amb hash idèntic: conservem la primera aparició.
    if "hash_pdf" in df.columns:
        hashes_valids = (
            df["hash_pdf"].notna()
            & df["hash_pdf"].astype(str).str.strip().ne("")
        )

        duplicats_hash = (
            hashes_valids
            & df["hash_pdf"].duplicated(keep="first")
        )

        df.loc[duplicats_hash, "duplicat_exclos"] = True
        motiu_hash = (
            "Hash PDF idèntic a un document anterior"
        )
        df.loc[duplicats_hash, "motiu_duplicat_automatic"] = motiu_hash
        df.loc[
            duplicats_hash
            & df["motiu_duplicat_manual"].str.strip().eq(""),
            "motiu_duplicat",
        ] = motiu_hash

    # B. Mateix número i mateix període:
    # permet detectar duplicats lògics encara que el PDF canviï.
    claus = [
        column
        for column in [
            "companyia_normalitzada",
            "numero_factura",
            "data_inici",
            "data_fi",
        ]
        if column in df.columns
    ]

    if len(claus) == 4:
        duplicats_logics = (
            df["numero_factura"].notna()
            & df.duplicated(subset=claus, keep="first")
        )

        nous_duplicats = (
            duplicats_logics
            & ~df["duplicat_exclos"]
        )

        df.loc[nous_duplicats, "duplicat_exclos"] = True
        motiu_logical = (
            "Mateix número de factura i període"
        )
        df.loc[nous_duplicats, "motiu_duplicat_automatic"] = motiu_logical
        df.loc[
            nous_duplicats
            & df["motiu_duplicat_manual"].str.strip().eq(""),
            "motiu_duplicat",
        ] = motiu_logical

    # ------------------------------------------------------------
    # Validesa del consum
    # ------------------------------------------------------------

    if "consum" not in df.columns:
        df["consum"] = float("nan")

    df["consum"] = pd.to_numeric(
        df["consum"],
        errors="coerce",
    )

    df["consum_valid"] = (
        df["consum"].notna()
        & (df["consum"] >= 0)
    )

    # ------------------------------------------------------------
    # Conservem el criteri original
    # ------------------------------------------------------------

    if "consum_apte_model_base" in df.columns:
        df["consum_apte_model_base_original"] = (
            df["consum_apte_model_base"].apply(_bool_value)
        )
    else:
        df["consum_apte_model_base_original"] = False

    return df.reset_index(drop=True)


def construir_esdeveniments_factura_df(
    factures_df: pd.DataFrame,
    data_inici_ocupacio=DATA_INICI_OCUPACIO,
) -> pd.DataFrame:
    """Construeix un registre econòmic per document, sense repartir imports.

    ``concepte`` descriu el tipus d'import del registre (``total_factura``),
    mentre que ``import_total`` conté l'import monetari. Les dates de càrrec
    provenen del camp documental ``data_carrec`` i no acrediten un pagament.
    No s'infereixen dates de disponibilitat ni de pagament real.
    ``categoria`` queda absent perquè l'extracció actual no defineix una
    taxonomia de categories econòmiques.
    """
    columnes = [
        "factura_id", "fitxer_id", "hash_pdf", "numero_factura",
        "companyia", "servei", "concepte", "categoria", "import_total",
        "data_inici", "data_fi", "data_emissio", "data_disponibilitat",
        "data_carrec_prevista", "data_pagament_real",
        "origen_data_carrec_prevista", "estat_validacio", "tipus_factura",
        "classificacio_document",
        "causa_ajust_documental", "estat_classificacio_documental",
        "duplicat_exclos", "possible_duplicat", "motiu_duplicat",
        "motiu_duplicat_manual", "motiu_duplicat_automatic",
        "motiu_duplicat_llegat",
        "estat_extraccio", "observacions",
    ]
    if factures_df is None or factures_df.empty:
        return pd.DataFrame(columns=columnes)

    entrada = factures_df.copy()
    columnes_opcionals = [
        "fitxer_id", "hash_pdf", "numero_factura",
        "companyia", "servei", "import_total", "data_inici", "data_fi",
        "data_emissio", "data_carrec", "origen_data_carrec_prevista",
        "tipus_factura", "classificacio_document", "causa_ajust_documental",
        "estat_classificacio_documental", "estat_extraccio", "observacions",
        "duplicat_exclos", "possible_duplicat", "motiu_duplicat",
        "motiu_duplicat_manual", "motiu_duplicat_automatic",
        "motiu_duplicat_llegat",
    ]
    for camp in columnes_opcionals:
        if camp not in entrada.columns:
            entrada[camp] = None
    entrada["companyia"] = entrada["companyia"].fillna("")
    normalitzades = normalitzar_factures(
        entrada, data_inici_ocupacio=data_inici_ocupacio
    )
    esdeveniments = pd.DataFrame(index=normalitzades.index)
    camps = [
        "factura_id", "fitxer_id", "hash_pdf", "numero_factura",
        "servei", "import_total", "data_inici", "data_fi",
        "data_emissio", "data_carrec", "origen_data_carrec_prevista",
    ]
    for camp in camps:
        esdeveniments[camp] = normalitzades[camp] if camp in normalitzades else pd.NA

    esdeveniments["companyia"] = normalitzades.get(
        "companyia_normalitzada", pd.Series(pd.NA, index=normalitzades.index)
    )
    esdeveniments["concepte"] = "total_factura"
    esdeveniments["categoria"] = pd.NA
    esdeveniments["data_disponibilitat"] = pd.NaT
    esdeveniments["data_carrec_prevista"] = esdeveniments.pop("data_carrec")
    esdeveniments["data_pagament_real"] = pd.NaT
    origen_disponible = esdeveniments["origen_data_carrec_prevista"]
    esdeveniments["origen_data_carrec_prevista"] = origen_disponible.where(
        esdeveniments["data_carrec_prevista"].notna(), pd.NA
    )
    esdeveniments["tipus_factura"] = normalitzades.get(
        "tipus_factura_normalitzat",
        pd.Series("no_identificada", index=normalitzades.index),
    )
    fallback_classificacio = esdeveniments["tipus_factura"].where(
        esdeveniments["tipus_factura"].eq("regularitzacio"),
        "no_identificada",
    )
    classificacio = normalitzades["classificacio_document"].where(
        normalitzades["classificacio_document"].notna(),
        fallback_classificacio,
    )
    esdeveniments["classificacio_document"] = classificacio
    esdeveniments["causa_ajust_documental"] = normalitzades.get(
        "causa_ajust_documental", pd.Series(pd.NA, index=normalitzades.index)
    )
    estat_classificacio = normalitzades[
        "estat_classificacio_documental"
    ].fillna("revisar")
    estat_classificacio = estat_classificacio.where(
        normalitzades["classificacio_document"].notna()
        | ~esdeveniments["tipus_factura"].eq("regularitzacio"),
        "identificada",
    )
    esdeveniments["estat_classificacio_documental"] = estat_classificacio
    esdeveniments["duplicat_exclos"] = normalitzades.get(
        "duplicat_exclos", pd.Series(False, index=normalitzades.index)
    )
    esdeveniments["possible_duplicat"] = normalitzades.get(
        "possible_duplicat_normalitzat", pd.Series(False, index=normalitzades.index)
    )
    esdeveniments["motiu_duplicat"] = normalitzades.get(
        "motiu_duplicat", pd.Series("", index=normalitzades.index)
    )
    esdeveniments["estat_extraccio"] = normalitzades.get(
        "estat_extraccio", pd.Series(pd.NA, index=normalitzades.index)
    )
    esdeveniments["observacions"] = normalitzades.get(
        "observacions", pd.Series(pd.NA, index=normalitzades.index)
    )
    esdeveniments["motiu_duplicat_manual"] = normalitzades.get(
        "motiu_duplicat_manual", pd.Series("", index=normalitzades.index)
    )
    esdeveniments["motiu_duplicat_automatic"] = normalitzades.get(
        "motiu_duplicat_automatic", pd.Series("", index=normalitzades.index)
    )
    esdeveniments["motiu_duplicat_llegat"] = normalitzades.get(
        "motiu_duplicat_llegat", pd.Series("", index=normalitzades.index)
    )
    esdeveniments["estat_validacio"] = esdeveniments[
        "estat_extraccio"
    ].fillna("no_informat")
    sense_identificador = (
        esdeveniments["factura_id"].isna()
        & esdeveniments["fitxer_id"].isna()
    )
    camps_incomplets = (
        sense_identificador
        | esdeveniments["import_total"].isna()
        | esdeveniments["data_inici"].isna()
        | esdeveniments["data_fi"].isna()
        | esdeveniments["numero_factura"].isna()
    )
    esdeveniments.loc[camps_incomplets, "estat_validacio"] = "revisar"
    observacions_buides = (
        esdeveniments["observacions"].isna()
        | esdeveniments["observacions"].astype("string").str.strip().eq("").fillna(False)
    )
    esdeveniments.loc[
        sense_identificador & observacions_buides, "observacions"
    ] = "Manca identificador de factura i fitxer."
    esdeveniments.loc[
        esdeveniments["duplicat_exclos"].fillna(False), "estat_validacio"
    ] = "duplicat_exclos"
    return esdeveniments.reindex(columns=columnes).reset_index(drop=True)


def diagnosticar_esdeveniments_factura_df(
    factures_df: pd.DataFrame,
    esdeveniments_df: pd.DataFrame | None = None,
) -> dict[str, pd.DataFrame]:
    """Construeix resums i incidències de la base d'esdeveniments.

    Per defecte, els esdeveniments es generen amb
    ``construir_esdeveniments_factura_df``. Es pot passar ``esdeveniments_df``
    per auditar una sortida ja construïda. La funció només llegeix les entrades
    i retorna DataFrames nous sota aquestes claus:

    ``esdeveniments``, ``resum``, ``reconciliacio_individual``,
    ``no_reconciliables``, ``resum_companyia_servei``,
    ``resum_classificacio``, ``cobertura``, ``incidencies_estructurals``,
    ``mancances_obligatories``, ``absencies_opcionals``, ``documents_revisar``
    i ``revisions_classificacio``.
    """
    originals = (
        factures_df.copy()
        if isinstance(factures_df, pd.DataFrame)
        else pd.DataFrame()
    ).reset_index(drop=True)
    generats_internament = not isinstance(esdeveniments_df, pd.DataFrame)
    esdeveniments = (
        construir_esdeveniments_factura_df(originals)
        if generats_internament else esdeveniments_df.copy()
    ).reset_index(drop=True)
    for camp in ["companyia", "servei"]:
        if camp not in esdeveniments.columns:
            esdeveniments[camp] = pd.NA

    def columna(df: pd.DataFrame, nom: str) -> pd.Series:
        if nom in df.columns:
            return df[nom].copy()
        return pd.Series(pd.NA, index=df.index, dtype="object")

    def analitzar_imports(valors: pd.Series) -> tuple[pd.Series, int, int, int, float | None]:
        text_buit = valors.astype("string").str.strip().eq("").fillna(False)
        absents = pd.Series(
            (valors.isna() | text_buit).fillna(False).to_numpy(dtype=bool),
            index=valors.index,
            dtype=bool,
        )
        numerics = pd.to_numeric(valors.where(~absents), errors="coerce")
        finits = pd.Series(
            [
                bool(pd.notna(valor) and math.isfinite(float(valor)))
                for valor in numerics
            ],
            index=numerics.index,
            dtype=bool,
        )
        valids = numerics.where(finits)
        invalids = ~absents & ~finits
        total = float(valids.sum(min_count=1)) if valids.notna().any() else None
        return valids, int(valids.notna().sum()), int(absents.sum()), int(invalids.sum()), total

    import_original, valid_original, absents_original, invalids_original, total_original = (
        analitzar_imports(columna(originals, "import_total"))
    )
    import_event, valid_event, absents_event, invalids_event, total_event = (
        analitzar_imports(columna(esdeveniments, "import_total"))
    )
    original_import_raw = columna(originals, "import_total")
    event_import_raw = columna(esdeveniments, "import_total")
    event_factura_id = columna(esdeveniments, "factura_id")
    event_fitxer_id = columna(esdeveniments, "fitxer_id")
    event_numero_factura = columna(esdeveniments, "numero_factura")
    event_data_inici = pd.to_datetime(
        columna(esdeveniments, "data_inici"), errors="coerce"
    )
    event_data_fi = pd.to_datetime(
        columna(esdeveniments, "data_fi"), errors="coerce"
    )
    event_estat_validacio = columna(esdeveniments, "estat_validacio")
    duplicat = columna(esdeveniments, "duplicat_exclos").fillna(False).astype(bool)
    total_exclos = (
        float(import_event.where(duplicat).sum(min_count=1))
        if import_event.where(duplicat).notna().any()
        else None
    )
    total_no_exclos = (
        float(import_event.where(~duplicat).sum(min_count=1))
        if import_event.where(~duplicat).notna().any()
        else None
    )

    n_originals = len(originals)
    n_esdeveniments = len(esdeveniments)
    diferencia_total = (
        total_event - total_original
        if total_event is not None and total_original is not None
        else None
    )
    imports_parcials = any(
        [absents_original, invalids_original, absents_event, invalids_event]
    )
    total_row = {
        "documents_originals": n_originals,
        "esdeveniments_generats": n_esdeveniments,
        "diferencia_recompte": n_esdeveniments - n_originals,
        "import_original_total": total_original,
        "import_original_valids": valid_original,
        "import_original_absents": absents_original,
        "import_originals_invalids": invalids_original,
        "import_esdeveniments_total": total_event,
        "import_esdeveniments_valids": valid_event,
        "import_esdeveniments_absents": absents_event,
        "import_esdeveniments_invalids": invalids_event,
        "import_duplicats_exclosos": total_exclos,
        "import_no_exclosos": total_no_exclos,
        "diferencia_import_total": diferencia_total,
        "totals_parcials": imports_parcials,
        "estat_reconciliacio_imports": (
            "parcial" if imports_parcials else
            "sense_imports_valids" if total_original is None or total_event is None else
            "coherent" if abs(diferencia_total) <= 0.005 else "diferencia"
        ),
    }
    resum = pd.DataFrame([total_row])

    # La sortida del constructor manté una fila per document i l'ordre
    # d'entrada. En sortides proporcionades per tercers, només es vinculen files
    # amb un identificador/hash únic a banda i banda; mai no es fa un merge que
    # pugui multiplicar documents.
    correspondencies: dict[int, int] = {}
    if n_originals == n_esdeveniments and generats_internament:
        correspondencies = {pos: pos for pos in range(n_originals)}
    elif n_originals == n_esdeveniments:
        camps_clau = ["fitxer_id", "factura_id", "hash_pdf"]

        def clau_valida(valor) -> bool:
            if pd.isna(valor):
                return False
            return str(valor).strip().lower() not in {
                "", "none", "nan", "<na>", "null", "nat", "n/a",
            }

        usats: set[int] = set()
        for camp in camps_clau:
            orig_keys = columna(originals, camp)
            event_keys = columna(esdeveniments, camp)
            orig_counts = orig_keys[orig_keys.map(clau_valida)].astype(str).value_counts()
            event_counts = event_keys[event_keys.map(clau_valida)].astype(str).value_counts()
            event_positions = {
                str(valor): idx for idx, valor in event_keys.items()
                if clau_valida(valor) and event_counts.get(str(valor), 0) == 1
            }
            for idx, valor in orig_keys.items():
                key = str(valor)
                if (
                    idx not in correspondencies
                    and clau_valida(valor)
                    and orig_counts.get(key, 0) == 1
                    and event_counts.get(key, 0) == 1
                    and key in event_positions
                    and event_positions[key] not in usats
                ):
                    correspondencies[idx] = event_positions[key]
                    usats.add(event_positions[key])
    files_reconciliacio: list[dict] = []
    for posicio in range(n_originals):
        event_posicio = correspondencies.get(posicio)
        if event_posicio is not None:
            original_raw = original_import_raw.iloc[posicio]
            event_raw = event_import_raw.iloc[event_posicio]
            import_o = import_original.iloc[posicio]
            import_e = import_event.iloc[event_posicio]
            diff = float(import_e - import_o) if pd.notna(import_o) and pd.notna(import_e) else None
            if pd.isna(import_o) or pd.isna(import_e):
                if pd.isna(original_raw) or str(original_raw).strip() == "":
                    estat = "import_original_absent"
                elif pd.isna(import_o):
                    estat = "import_original_invalid"
                elif pd.isna(event_raw) or str(event_raw).strip() == "":
                    estat = "import_esdeveniment_absent"
                else:
                    estat = "import_esdeveniment_invalid"
            else:
                estat = "coherent" if abs(diff) <= 0.005 else "diferencia"
            files_reconciliacio.append({
                "fila_original": posicio,
                "fila_esdeveniment": event_posicio,
                "factura_id": event_factura_id.iloc[event_posicio],
                "fitxer_id": event_fitxer_id.iloc[event_posicio],
                "import_original": original_raw,
                "import_esdeveniment": event_raw,
                "diferencia_import": diff,
                "estat_reconciliacio": estat,
            })
            continue
        files_reconciliacio.append({
            "fila_original": posicio,
            "fila_esdeveniment": pd.NA,
            "factura_id": pd.NA,
            "fitxer_id": pd.NA,
            "import_original": original_import_raw.iloc[posicio],
            "import_esdeveniment": pd.NA,
            "diferencia_import": pd.NA,
            "estat_reconciliacio": (
                "recompte_diferent_sense_correspondencia"
                if n_originals != n_esdeveniments else "correspondencia_ambigua"
            ),
        })
    for event_posicio in range(n_esdeveniments):
        if event_posicio not in correspondencies.values():
            files_reconciliacio.append({
                "fila_original": pd.NA,
                "fila_esdeveniment": event_posicio,
                "factura_id": event_factura_id.iloc[event_posicio],
                "fitxer_id": event_fitxer_id.iloc[event_posicio],
                "import_original": pd.NA,
                "import_esdeveniment": event_import_raw.iloc[event_posicio],
                "diferencia_import": pd.NA,
                "estat_reconciliacio": (
                    "recompte_diferent_sense_correspondencia"
                    if n_originals != n_esdeveniments else "correspondencia_ambigua"
                ),
            })
    reconciliacio_individual = pd.DataFrame(files_reconciliacio, columns=[
        "fila_original", "fila_esdeveniment", "factura_id", "fitxer_id",
        "import_original", "import_esdeveniment", "diferencia_import",
        "estat_reconciliacio",
    ])
    no_reconciliables = reconciliacio_individual[
        reconciliacio_individual["estat_reconciliacio"].ne("coherent")
    ].copy() if not reconciliacio_individual.empty else reconciliacio_individual.copy()
    resum["documents_no_reconciliables_individualment"] = len(no_reconciliables)

    # Resum per companyia i servei, preservant imports negatius i totals
    # absents quan no hi ha cap import vàlid al grup.
    esd = esdeveniments.copy()
    esd["_import_valid"] = import_event
    esd["_duplicat"] = duplicat
    grups = []
    for (companyia, servei), grup in esd.groupby(
        ["companyia", "servei"], dropna=False, sort=True
    ):
        grups.append({
            "companyia": companyia,
            "servei": servei,
            "documents": len(grup),
            "documents_duplicats_exclosos": int(grup["_duplicat"].sum()),
            "import_facturat": (
                float(grup["_import_valid"].sum(min_count=1))
                if grup["_import_valid"].notna().any() else None
            ),
            "import_duplicats_exclosos": (
                float(grup.loc[grup["_duplicat"], "_import_valid"].sum(min_count=1))
                if grup.loc[grup["_duplicat"], "_import_valid"].notna().any() else None
            ),
        })
    resum_companyia_servei = pd.DataFrame(grups, columns=[
        "companyia", "servei", "documents", "documents_duplicats_exclosos",
        "import_facturat", "import_duplicats_exclosos",
    ])

    classificacio = columna(esdeveniments, "classificacio_document")
    estat_class = columna(
        esdeveniments, "estat_classificacio_documental"
    ).fillna("no_informat")
    classificacio_text = classificacio.astype("string").fillna("no_identificada")
    expl = (
        classificacio.notna()
        & classificacio_text.ne("no_identificada")
        & estat_class.ne("revisar")
    )
    revisio_class = estat_class.eq("revisar") | classificacio_text.eq("no_identificada")
    esd["_classificacio"] = classificacio
    esd["_estat_classificacio"] = estat_class
    esd["_classificacio_explicita"] = expl
    esd["_classificacio_revisar"] = revisio_class
    resum_classificacio = esd.groupby(
        ["_classificacio", "_estat_classificacio"], dropna=False, sort=True
    ).agg(
        documents=("_classificacio", "size"),
        classificacions_explicites=("_classificacio_explicita", "sum"),
        requereixen_revisio=("_classificacio_revisar", "sum"),
    ).reset_index().rename(columns={
        "_classificacio": "classificacio_document",
        "_estat_classificacio": "estat_classificacio_documental",
    })

    camps_cobertura = [
        ("factura_id", "Identificador de factura"),
        ("fitxer_id", "Identificador de fitxer"),
        ("numero_factura", "Número de factura"),
        ("hash_pdf", "Hash del document"),
        ("data_emissio", "Data d'emissió"),
        ("data_inici", "Inici del període"),
        ("data_fi", "Final del període"),
        ("data_carrec_prevista", "Data de càrrec prevista"),
        ("origen_data_carrec_prevista", "Procedència del càrrec"),
        ("data_disponibilitat", "Data de disponibilitat"),
        ("data_pagament_real", "Data de pagament real"),
    ]
    cobertura_rows = []
    for camp, etiqueta in camps_cobertura:
        valors = columna(esdeveniments, camp)
        presents = valors.notna() & valors.astype("string").str.strip().ne("")
        cobertura_rows.append({
            "camp": camp,
            "descripcio": etiqueta,
            "documents_amb_valor": int(presents.sum()),
            "documents_sense_valor": len(esdeveniments) - int(presents.sum()),
            "percentatge_cobertura": (
                100.0 * int(presents.sum()) / len(esdeveniments)
                if len(esdeveniments) else None
            ),
        })
    cobertura = pd.DataFrame(cobertura_rows)

    obligatoris = ["import_total", "data_inici", "data_fi", "numero_factura"]
    series_obligatories = {
        "import_total": event_import_raw,
        "data_inici": event_data_inici,
        "data_fi": event_data_fi,
        "numero_factura": event_numero_factura,
    }
    identificadors_absents = (
        columna(esdeveniments, "factura_id").isna()
        & columna(esdeveniments, "fitxer_id").isna()
    )
    manquen_per_fila: list[list[str]] = []
    for posicio in range(len(esdeveniments)):
        manquen = []
        if identificadors_absents.iloc[posicio]:
            manquen.append("identificador")
        for camp in obligatoris:
            valor = series_obligatories[camp].iloc[posicio]
            if pd.isna(valor) or (isinstance(valor, str) and not valor.strip()):
                manquen.append(camp)
        manquen_per_fila.append(manquen)
    files_mancances = []
    incidencies = []
    for posicio, manquen in enumerate(manquen_per_fila):
        if manquen:
            fila = {
                "fila_esdeveniment": posicio,
                "factura_id": event_factura_id.iloc[posicio],
                "fitxer_id": event_fitxer_id.iloc[posicio],
                "camps_obligatoris_absents": ", ".join(manquen),
                "estat_validacio": event_estat_validacio.iloc[posicio],
                "duplicat_exclos": bool(duplicat.iloc[posicio]),
            }
            files_mancances.append(fila)
            estat_fila = (
                str(fila["estat_validacio"])
                if pd.notna(fila["estat_validacio"]) else ""
            )
            if estat_fila not in {"revisar", "duplicat_exclos"}:
                incidencies.append({
                    "tipus": "incomplet_no_marcat_per_revisio",
                    "fila_esdeveniment": posicio,
                    "detall": fila["camps_obligatoris_absents"],
                })

        inici = event_data_inici.iloc[posicio]
        fi = event_data_fi.iloc[posicio]
        if pd.notna(inici) and pd.notna(fi) and inici > fi:
            incidencies.append({
                "tipus": "periode_invertit",
                "fila_esdeveniment": posicio,
                "detall": f"{inici} posterior a {fi}",
            })

    mancances_obligatories = pd.DataFrame(files_mancances, columns=[
        "fila_esdeveniment", "factura_id", "fitxer_id",
        "camps_obligatoris_absents", "estat_validacio", "duplicat_exclos",
    ])
    absencies_opcionals = cobertura[
        cobertura["camp"].isin([
            "hash_pdf", "data_emissio", "data_carrec_prevista",
            "origen_data_carrec_prevista", "data_disponibilitat",
            "data_pagament_real",
        ])
    ].copy()
    revisions_classificacio = esdeveniments.loc[
        revisio_class,
        [c for c in [
            "factura_id", "fitxer_id", "numero_factura", "companyia", "servei",
            "classificacio_document", "estat_classificacio_documental",
        ] if c in esdeveniments.columns],
    ].copy()
    documents_revisar_rows = []
    estat_validacio = event_estat_validacio
    estat_extraccio = columna(esdeveniments, "estat_extraccio")
    for posicio in range(len(esdeveniments)):
        estat_fila = estat_validacio.iloc[posicio]
        if pd.isna(estat_fila) or estat_fila != "revisar":
            continue
        if manquen_per_fila[posicio]:
            motiu = "Camps obligatoris absents: " + ", ".join(manquen_per_fila[posicio])
        elif (
            pd.notna(estat_extraccio.iloc[posicio])
            and estat_extraccio.iloc[posicio] not in {"correcte", "no_informat"}
        ):
            motiu = f"Estat d'extracció: {estat_extraccio.iloc[posicio]}"
        else:
            motiu = "Revisió demanada; consulteu les incidències de camps estructurats"
        documents_revisar_rows.append({
            "fila_esdeveniment": posicio,
            "factura_id": event_factura_id.iloc[posicio],
            "fitxer_id": event_fitxer_id.iloc[posicio],
            "numero_factura": event_numero_factura.iloc[posicio],
            "motiu_revisio": motiu,
            "duplicat_exclos": bool(duplicat.iloc[posicio]),
        })
    documents_revisar = pd.DataFrame(documents_revisar_rows, columns=[
        "fila_esdeveniment", "factura_id", "fitxer_id", "numero_factura",
        "motiu_revisio", "duplicat_exclos",
    ])

    if n_originals != n_esdeveniments:
        incidencies.append({
            "tipus": "diferencia_recompte_documents",
            "fila_esdeveniment": pd.NA,
            "detall": f"{n_originals} originals i {n_esdeveniments} esdeveniments",
        })
    if diferencia_total is not None and abs(diferencia_total) > 0.005:
        incidencies.append({
            "tipus": "diferencia_imports_totals_parcials" if imports_parcials else "diferencia_imports_totals",
            "fila_esdeveniment": pd.NA,
            "detall": f"Diferència de {diferencia_total:.6f} EUR",
        })
    for _, fila in reconciliacio_individual[
        reconciliacio_individual["estat_reconciliacio"].eq("diferencia")
    ].iterrows() if not reconciliacio_individual.empty else []:
        incidencies.append({
            "tipus": "diferencia_import_individual",
            "fila_esdeveniment": fila["fila_esdeveniment"],
            "detall": f"Diferència de {fila['diferencia_import']:.6f} EUR",
        })
    incidencies_estructurals = pd.DataFrame(incidencies, columns=[
        "tipus", "fila_esdeveniment", "detall",
    ])

    return {
        "esdeveniments": esdeveniments,
        "resum": resum,
        "reconciliacio_individual": reconciliacio_individual,
        "no_reconciliables": no_reconciliables,
        "resum_companyia_servei": resum_companyia_servei,
        "resum_classificacio": resum_classificacio,
        "cobertura": cobertura,
        "incidencies_estructurals": incidencies_estructurals,
        "mancances_obligatories": mancances_obligatories,
        "absencies_opcionals": absencies_opcionals,
        "documents_revisar": documents_revisar,
        "revisions_classificacio": revisions_classificacio,
    }


# ================================================================
# 2. TAULA DE CONSUMS
# ================================================================


def construir_consums_df(
    factures_norm_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Una fila per factura.

    Manté separats:
    - Consum d'aigua en m³.
    - Consum de gas en m³ i kWh.
    - Consum elèctric total en kWh.
    - Consum elèctric P1/P2/P3.

    Naturgy:
    - Recupera els consums dels blocs de lectures.
    - Suma els consums si hi ha més d'un bloc.
    - Considera real tant una lectura real com facilitada
      segons la classificació normalitzada.

    La validació P1/P2/P3 no determina si el consum total
    d'Endesa és apte per al model.
    """

    if factures_norm_df.empty:
        return pd.DataFrame()

    df = factures_norm_df.copy()

    # ------------------------------------------------------------
    # Identificar companyies
    # ------------------------------------------------------------

    agbar = df["companyia_normalitzada"].eq("Agbar")
    endesa = df["companyia_normalitzada"].eq("Endesa")
    naturgy = df["companyia_normalitzada"].eq("Naturgy")

    # ------------------------------------------------------------
    # Inicialitzar unitats normalitzades
    # ------------------------------------------------------------

    df["consum_m3_normalitzat"] = float("nan")
    df["consum_kwh_normalitzat"] = float("nan")

    # Agbar: consum general en m³.
    df.loc[agbar, "consum_m3_normalitzat"] = pd.to_numeric(
        df.loc[agbar, "consum"],
        errors="coerce",
    )

    # Endesa: consum general en kWh.
    df.loc[endesa, "consum_kwh_normalitzat"] = pd.to_numeric(
        df.loc[endesa, "consum"],
        errors="coerce",
    )

    # ------------------------------------------------------------
    # Naturgy: recuperar consums dels blocs de lectura
    # ------------------------------------------------------------

    def recuperar_consum_naturgy(lectures, camp):
        registres = _nested_records(lectures)

        if not registres:
            return float("nan")

        valors = []

        for registre in registres:

            valor = registre.get(camp)

            if valor is None:
                return float("nan")

            if isinstance(valor, str):
                valor = valor.strip().replace(",", ".")

            try:
                valor = float(valor)
            except (TypeError, ValueError):
                return float("nan")

            if pd.isna(valor) or valor < 0:
                return float("nan")

            valors.append(valor)

        return sum(valors)

    if naturgy.any():
        df.loc[naturgy, "consum_m3_normalitzat"] = (
            df.loc[naturgy, "lectures"].apply(
                lambda lectures: recuperar_consum_naturgy(
                    lectures,
                    "consum_m3",
                )
            )
        )

        df.loc[naturgy, "consum_kwh_normalitzat"] = (
            df.loc[naturgy, "lectures"].apply(
                lambda lectures: recuperar_consum_naturgy(
                    lectures,
                    "consum_kwh",
                )
            )
        )

    # ------------------------------------------------------------
    # Validació de P1/P2/P3
    # ------------------------------------------------------------

    for column in [
        "consum_p1_kwh",
        "consum_p2_kwh",
        "consum_p3_kwh",
    ]:
        if column not in df.columns:
            df[column] = float("nan")

    for column in [
        "consum_p1_kwh",
        "consum_p2_kwh",
        "consum_p3_kwh",
    ]:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    df["suma_p123_kwh"] = (
        df["consum_p1_kwh"]
        + df["consum_p2_kwh"]
        + df["consum_p3_kwh"]
    )

    df["diferencia_p123_kwh"] = (
        df["suma_p123_kwh"] - df["consum_kwh_normalitzat"]
    )

    df["tolerancia_p123_kwh"] = (
        df["consum_kwh_normalitzat"]
        .abs()
        .fillna(0)
        * TOLERANCIA_P123_RELATIVA
    ).clip(lower=TOLERANCIA_P123_ABSOLUTA)

    df["p123_complets"] = (
        df[
            [
                "consum_p1_kwh",
                "consum_p2_kwh",
                "consum_p3_kwh",
            ]
        ].notna().all(axis=1)
    )

    df["p123_consistent"] = (
        df["p123_complets"]
        & df["consum_kwh_normalitzat"].notna()
        & (
            df["diferencia_p123_kwh"].abs()
            <= df["tolerancia_p123_kwh"]
        )
    )

    # ------------------------------------------------------------
    # Criteris de model per companyia
    # ------------------------------------------------------------

    df["consum_apte_model_base"] = False
    df["motiu_exclusio_model"] = ""

    def excloure(index, motiu):
        actual = df.at[index, "motiu_exclusio_model"]

        if actual:
            df.at[index, "motiu_exclusio_model"] = (
                actual + " | " + motiu
            )
        else:
            df.at[index, "motiu_exclusio_model"] = motiu

    for index, row in df.iterrows():

        companyia = row["companyia_normalitzada"]

        # Criteris comuns.
        if row["duplicat_exclos"]:
            excloure(index, "Duplicat exclòs")
            continue

        if not row["periode_valid"]:
            excloure(index, "Període no vàlid")
            continue

        if row["fase_ocupacio"] == "abans_ocupacio":
            excloure(index, "Anterior a l'ocupació")
            continue

        if row["fase_ocupacio"] == "transicio":
            excloure(index, "Període de transició")
            continue

        if not row["consum_valid"]:
            excloure(index, "Consum absent o negatiu")
            continue

        if row["tipus_factura_normalitzat"] == "regularitzacio":
            excloure(index, "Regularització o ajust")
            continue

        # --------------------------------------------------------
        # Agbar
        # --------------------------------------------------------

        if companyia == "Agbar":

            qualitat = str(
                row.get("qualitat_consum", "")
            ).strip().lower()

            lectura_real = (
                row["tipus_lectura_normalitzat"] == "real"
                and qualitat == "lectura_real"
            )

            criteri_original = (
                row["consum_apte_model_base_original"]
            )

            apte = lectura_real and criteri_original

            if not apte:
                excloure(
                    index,
                    "Lectura estimada, mixta o no validada",
                )
            else:
                df.at[index, "consum_apte_model_base"] = True

        # --------------------------------------------------------
        # Endesa
        # --------------------------------------------------------

        elif companyia == "Endesa":

            df.at[index, "consum_apte_model_base"] = True

            if not row["p123_consistent"]:
                df.at[index, "observacio_p123"] = (
                    "Desglossament P1/P2/P3 no validat"
                )
            else:
                df.at[index, "observacio_p123"] = (
                    "Desglossament P1/P2/P3 validat"
                )

        # --------------------------------------------------------
        # Naturgy
        # --------------------------------------------------------

        elif companyia == "Naturgy":

            lectura_real = (
                row["tipus_lectura_normalitzat"] == "real"
            )

            consum_m3 = row["consum_m3_normalitzat"]
            consum_kwh = row["consum_kwh_normalitzat"]

            unitats_valides = (
                pd.notna(consum_m3)
                and consum_m3 >= 0
                and pd.notna(consum_kwh)
                and consum_kwh >= 0
            )

            if lectura_real and unitats_valides:
                df.at[index, "consum_apte_model_base"] = True

            elif not lectura_real:
                excloure(
                    index,
                    "Lectura estimada o no identificada",
                )

            else:
                excloure(
                    index,
                    "Consum en m³ o kWh no vàlid",
                )

        else:
            excloure(index, "Companyia no identificada")

    # ------------------------------------------------------------
    # Columnes finals
    # ------------------------------------------------------------

    columns = [
        "factura_id",
        "data_emissio",
        "data_carrec",
        "companyia",
        "companyia_normalitzada",
        "servei",
        "numero_factura",
        "data_inici",
        "data_fi",
        "dies_facturats",
        "dies_periode_calculats",
        "fase_ocupacio",
        "consum",
        "unitat_consum",
        "consum_m3_normalitzat",
        "consum_kwh_normalitzat",
        "consum_p1_kwh",
        "consum_p2_kwh",
        "consum_p3_kwh",
        "suma_p123_kwh",
        "diferencia_p123_kwh",
        "p123_complets",
        "p123_consistent",
        "tipus_lectura_original",
        "tipus_lectura_normalitzat",
        "qualitat_consum",
        "tipus_factura_normalitzat",
        "duplicat_exclos",
        "consum_apte_model_base",
        "motiu_exclusio_model",
        "fitxer_nom",
    ]

    columns = [c for c in columns if c in df.columns]

    return df[columns].copy().reset_index(drop=True)


def construir_historic_consum_df(
    consums_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Construeix l'històric de consums per període de facturació.

    Manté una fila per factura i calcula:
    - Consum total normalitzat.
    - Consum mitjà diari.
    - Consum diari P1/P2/P3 per a Endesa.

    Només les factures aptes s'utilitzen com a base
    per als càlculs de consum diari.
    """

    if consums_df.empty:
        return pd.DataFrame()

    df = consums_df.copy()

    if "servei" not in df.columns:
        df["servei"] = ""

    # ------------------------------------------------------------
    # Dates i durada
    # ------------------------------------------------------------

    df["data_inici"] = pd.to_datetime(
        df["data_inici"],
        errors="coerce",
    )

    df["data_fi"] = pd.to_datetime(
        df["data_fi"],
        errors="coerce",
    )

    # Durada real del període segons les dates.
    df["dies_historic"] = (
        df["data_fi"] - df["data_inici"]
    ).dt.days

    # Només són vàlids els períodes amb dates correctes.
    df.loc[
        df["dies_historic"] <= 0,
        "dies_historic"
    ] = pd.NA

    # ------------------------------------------------------------
    # Consums numèrics
    # ------------------------------------------------------------

    columnes_consum = [
        "consum_m3_normalitzat",
        "consum_kwh_normalitzat",
        "consum_p1_kwh",
        "consum_p2_kwh",
        "consum_p3_kwh",
    ]

    for columna in columnes_consum:
        if columna in df.columns:
            df[columna] = pd.to_numeric(
                df[columna],
                errors="coerce",
            )

    # ------------------------------------------------------------
    # Consum mitjà diari
    # ------------------------------------------------------------

    dies_valids = df["dies_historic"].gt(0)

    df["consum_m3_dia"] = (
        df["consum_m3_normalitzat"]
        / df["dies_historic"]
    ).where(dies_valids)

    df["consum_kwh_dia"] = (
        df["consum_kwh_normalitzat"]
        / df["dies_historic"]
    ).where(dies_valids)

    for periode in ["p1", "p2", "p3"]:
        columna = f"consum_{periode}_kwh"

        df[f"{columna}_dia"] = (
            df[columna] / df["dies_historic"]
        ).where(dies_valids)

    # ------------------------------------------------------------
    # Identificar registres aptes
    # ------------------------------------------------------------

    df["apte_historic_consum"] = (
        df["consum_apte_model_base"].fillna(False).astype(bool)
        & dies_valids
    )

    # ------------------------------------------------------------
    # Seleccionar columnes
    # ------------------------------------------------------------

    columnes = [
        "factura_id",
        "data_emissio",
        "data_carrec",
        "companyia",
        "companyia_normalitzada",
        "servei",
        "numero_factura",
        "data_inici",
        "data_fi",
        "dies_historic",
        "fase_ocupacio",
        "consum",
        "unitat_consum",
        "consum_m3_normalitzat",
        "consum_m3_dia",
        "consum_kwh_normalitzat",
        "consum_kwh_dia",
        "consum_p1_kwh",
        "consum_p1_kwh_dia",
        "consum_p2_kwh",
        "consum_p2_kwh_dia",
        "consum_p3_kwh",
        "consum_p3_kwh_dia",
        "tipus_lectura_original",
        "tipus_lectura_normalitzat",
        "tipus_factura_normalitzat",
        "duplicat_exclos",
        "consum_apte_model_base",
        "apte_historic_consum",
        "motiu_exclusio_model",
    ]

    columnes = [
        columna
        for columna in columnes
        if columna in df.columns
    ]

    return (
        df[columnes]
        .sort_values(
            ["companyia_normalitzada", "data_inici"],
            na_position="last",
        )
        .reset_index(drop=True)
    )



# ================================================================
# 3. TAULA DE LECTURES
# ================================================================

def construir_lectures_df(
    factures_norm_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Desglossa les estructures niades de lectures.

    Agbar:
        lectures_aigua

    Endesa:
        lectures_electricitat

    Naturgy:
        lectures
    """

    if factures_norm_df.empty:
        return pd.DataFrame()

    structures = {
        "Agbar": "lectures_aigua",
        "Endesa": "lectures_electricitat",
        "Naturgy": "lectures",
    }

    records = []

    for _, row in factures_norm_df.iterrows():

        companyia = row["companyia_normalitzada"]
        column = structures.get(companyia)

        if not column or column not in factures_norm_df.columns:
            continue

        nested = _nested_records(row[column])

        for ordre, lectura in enumerate(nested, start=1):

            record = {
                "factura_id": row["factura_id"],
                "companyia": companyia,
                "numero_factura": row.get("numero_factura"),
                "data_inici_factura": row.get("data_inici"),
                "data_fi_factura": row.get("data_fi"),
                "fase_ocupacio": row.get("fase_ocupacio"),
                "tipus_factura": row.get(
                    "tipus_factura_normalitzat"
                ),
                "duplicat_exclos": row.get("duplicat_exclos"),
                "ordre_lectura": ordre,
            }

            # Conservem tots els camps originals de la lectura.
            record.update(lectura)

            # Normalitzem tipus de lectura dels dos extrems,
            # si existeixen.
            for camp in [
                "lectura_anterior_tipus",
                "lectura_actual_tipus",
            ]:
                if camp in record:
                    record[camp + "_normalitzat"] = (
                        _normalitzar_tipus_lectura(
                            companyia,
                            record[camp],
                        )
                    )

            records.append(record)

    if not records:
        return pd.DataFrame()

    df = pd.DataFrame(records)

    return df.reset_index(drop=True)


# ================================================================
# 4. TAULA ECONÒMICA
# ================================================================

def construir_economia_df(
    factures_norm_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Genera una taula econòmica en format llarg.

    Agbar:
        Un registre per concepte desglossat.

    Endesa i Naturgy:
        Un registre per import total de factura.

    No duplica els subtotals d'Agbar.
    """

    if factures_norm_df.empty:
        return pd.DataFrame()

    records = []

    for _, row in factures_norm_df.iterrows():

        companyia = row["companyia_normalitzada"]

        base = {
            "factura_id": row["factura_id"],
            "companyia": companyia,
            "numero_factura": row.get("numero_factura"),
            "data_inici": row.get("data_inici"),
            "data_fi": row.get("data_fi"),
            "data_emissio": row.get("data_emissio"),
            "data_carrec": row.get("data_carrec"),
            "fase_ocupacio": row.get("fase_ocupacio"),
            "tipus_factura": row.get(
                "tipus_factura_normalitzat"
            ),
            "duplicat_exclos": row.get("duplicat_exclos"),
        }

        # Agbar: desglossament de conceptes.
        if companyia == "Agbar":

            conceptes_trobats = False

            for concepte in CONCEPTES_ECONOMICS_AIGUA:

                import_eur = row.get(concepte)

                if pd.notna(import_eur):

                    records.append({
                        **base,
                        "concepte": concepte,
                        "import_eur": float(import_eur),
                    })

                    conceptes_trobats = True

            # Si no hi ha desglossament, conservem el total.
            if not conceptes_trobats:
                import_total = row.get("import_total")

                if pd.notna(import_total):
                    records.append({
                        **base,
                        "concepte": "import_total",
                        "import_eur": float(import_total),
                    })

        # Endesa i Naturgy: total de factura.
        else:

            import_total = row.get("import_total")

            if pd.notna(import_total):
                records.append({
                    **base,
                    "concepte": "import_total",
                    "import_eur": float(import_total),
                })

    if not records:
        return pd.DataFrame()

    return pd.DataFrame(records).reset_index(drop=True)


# ================================================================
# 5. FUNCIÓ PRINCIPAL
# ================================================================

def construir_taules_normalitzades(
    factures_df: pd.DataFrame,
    data_inici_ocupacio=DATA_INICI_OCUPACIO,
) -> dict:
    """
    Funció principal.

    Rep factures_df i retorna totes les taules normalitzades.
    """

    factures_norm_df = normalitzar_factures(
        factures_df,
        data_inici_ocupacio=data_inici_ocupacio,
    )

    if factures_norm_df.empty:
        return {
            "factures_norm_df": pd.DataFrame(),
            "consums_df": pd.DataFrame(),
            "lectures_df": pd.DataFrame(),
            "economia_df": pd.DataFrame(),
        }

    consums_df = construir_consums_df(
        factures_norm_df
    )

    historic_consum_df = construir_historic_consum_df(
        consums_df
    )

    lectures_df = construir_lectures_df(
        factures_norm_df
    )

    economia_df = construir_economia_df(
        factures_norm_df
    )

    return {
        "factures_norm_df": factures_norm_df,
        "consums_df": consums_df,
        "historic_consum_df": historic_consum_df,
        "lectures_df": lectures_df,
        "economia_df": economia_df,
    }



def construir_historic_mensual_df(historic_consum_df):
    """
    Construeix un històric mensual a partir dels consums per període.

    Distribueix el consum de cada factura apta proporcionalment
    als dies de cada mes que queden dins del període facturat.

    No extrapola consum als dies sense cobertura.
    """

    import pandas as pd

    df = historic_consum_df.copy()

    if "servei" not in df.columns:
        df["servei"] = ""

    df["servei"] = df["servei"].fillna("").astype(str).str.strip()

    if "data_emissio" not in df.columns:
        df["data_emissio"] = pd.NaT

    df["data_emissio"] = pd.to_datetime(
        df["data_emissio"], errors="coerce"
    )

    columnes_requerides = [
        "companyia_normalitzada",
        "numero_factura",
        "data_inici",
        "data_fi",
        "dies_historic",
        "consum_m3_normalitzat",
        "consum_kwh_normalitzat",
        "apte_historic_consum",
    ]

    falten = [
        columna
        for columna in columnes_requerides
        if columna not in df.columns
    ]

    if falten:
        raise ValueError(
            f"Falten columnes a historic_consum_df: {falten}"
        )

    # --------------------------------------------------
    # 1. Preparació de dades
    # --------------------------------------------------

    df["data_inici"] = pd.to_datetime(
        df["data_inici"],
        errors="coerce"
    )

    df["data_fi"] = pd.to_datetime(
        df["data_fi"],
        errors="coerce"
    )

    df["dies_historic"] = pd.to_numeric(
        df["dies_historic"],
        errors="coerce"
    )

    for columna in [
        "consum_m3_normalitzat",
        "consum_kwh_normalitzat",
    ]:
        df[columna] = pd.to_numeric(
            df[columna],
            errors="coerce"
        )

    aptes = df[
        df["apte_historic_consum"].fillna(False)
    ].copy()

    aptes = aptes[
        aptes["companyia_normalitzada"].notna()
        & aptes["data_inici"].notna()
        & aptes["data_fi"].notna()
        & aptes["dies_historic"].gt(0)
        & aptes["data_fi"].gt(aptes["data_inici"])
    ].copy()

    if aptes.empty:
        return pd.DataFrame()

    # --------------------------------------------------
    # 2. Distribució de cada factura entre mesos
    # --------------------------------------------------

    registres = []

    for _, factura in aptes.iterrows():

        inici = factura["data_inici"].normalize()
        fi = factura["data_fi"].normalize()

        dies_factura = float(factura["dies_historic"])

        consum_m3 = factura["consum_m3_normalitzat"]
        consum_kwh = factura["consum_kwh_normalitzat"]

        # Consum diari segons la durada utilitzada
        # en l'històric per període.
        consum_m3_dia = (
            consum_m3 / dies_factura
            if pd.notna(consum_m3)
            else None
        )

        consum_kwh_dia = (
            consum_kwh / dies_factura
            if pd.notna(consum_kwh)
            else None
        )

        # Recorrem tots els mesos tocats pel període.
        mes_actual = inici.to_period("M").to_timestamp()

        while mes_actual < fi:

            inici_mes = mes_actual
            fi_mes = inici_mes + pd.offsets.MonthBegin(1)

            # Intersecció entre factura i mes.
            inici_tram = max(inici, inici_mes)
            fi_tram = min(fi, fi_mes)

            dies_tram = (fi_tram - inici_tram).days

            if dies_tram > 0:

                dies_mes = (fi_mes - inici_mes).days

                registres.append({
                    "companyia_normalitzada":
                        factura["companyia_normalitzada"],

                    "servei": factura["servei"],

                    "mes": inici_mes,

                    "numero_factura":
                        factura["numero_factura"],

                    "data_emissio": factura["data_emissio"],

                    "dies_mes": dies_mes,

                    "data_tram_inici": inici_tram,
                    "data_tram_fi": fi_tram,

                    "dies_coberts_m3": (
                        dies_tram
                        if consum_m3_dia is not None
                        else 0
                    ),

                    "consum_m3_historic_mes": (
                        consum_m3_dia * dies_tram
                        if consum_m3_dia is not None
                        else 0.0
                    ),

                    "dies_coberts_kwh": (
                        dies_tram
                        if consum_kwh_dia is not None
                        else 0
                    ),

                    "consum_kwh_historic_mes": (
                        consum_kwh_dia * dies_tram
                        if consum_kwh_dia is not None
                        else 0.0
                    ),
                })

            mes_actual = fi_mes

    distribucio = pd.DataFrame(registres)

    # --------------------------------------------------
    # 3. Agregació per companyia i mes
    # --------------------------------------------------

    mensual = (
        distribucio
        .groupby(
            ["companyia_normalitzada", "servei", "mes"],
            as_index=False
        )
        .agg(
            dies_mes=("dies_mes", "max"),

            dies_coberts_m3=("dies_coberts_m3", "sum"),
            consum_m3_historic_mes=(
                "consum_m3_historic_mes", "sum"
            ),

            dies_coberts_kwh=("dies_coberts_kwh", "sum"),
            consum_kwh_historic_mes=(
                "consum_kwh_historic_mes", "sum"
            ),

            factures_contribuents=("numero_factura", "nunique"),
            data_disponible=(
                "data_emissio",
                lambda s: s.max() if s.notna().all() else pd.NaT,
            ),
            factures_sense_data_emissio=(
                "data_emissio", lambda s: int(s.isna().sum())
            ),
        )
    )

    # Cobertura: comptem dies calendari únics i dies amb més d'una
    # factura per companyia, servei, mes i unitat.
    diagnostics_cobertura = []

    for (companyia, servei, mes), grup in distribucio.groupby(
        ["companyia_normalitzada", "servei", "mes"]
    ):
        registre = {
            "companyia_normalitzada": companyia,
            "servei": servei,
            "mes": mes,
        }

        for unitat in ["m3", "kwh"]:
            intervals = grup.loc[
                grup[f"dies_coberts_{unitat}"].gt(0),
                ["data_tram_inici", "data_tram_fi"],
            ]
            recompte_dies = {}

            for inici_tram, fi_tram in intervals.itertuples(
                index=False, name=None
            ):
                for dia in pd.date_range(
                    start=inici_tram,
                    end=fi_tram - pd.Timedelta(days=1),
                    freq="D",
                ):
                    recompte_dies[dia] = recompte_dies.get(dia, 0) + 1

            dies_coberts_unics = len(recompte_dies)
            dies_solapats = sum(
                recompte > 1 for recompte in recompte_dies.values()
            )
            dies_mes = int(grup["dies_mes"].max())
            registre[f"dies_coberts_{unitat}"] = dies_coberts_unics
            registre[f"dies_solapats_{unitat}"] = dies_solapats
            registre[f"dies_descoberts_{unitat}"] = (
                dies_mes - dies_coberts_unics
            )

        diagnostics_cobertura.append(registre)

    mensual = mensual.drop(
        columns=["dies_coberts_m3", "dies_coberts_kwh"]
    ).merge(
        pd.DataFrame(diagnostics_cobertura),
        on=["companyia_normalitzada", "servei", "mes"],
        how="left",
    )

    # --------------------------------------------------
    # 4. Graella completa companyia × mes
    # --------------------------------------------------

    sèries = aptes[
        ["companyia_normalitzada", "servei"]
    ].drop_duplicates().sort_values(
        ["companyia_normalitzada", "servei"]
    )

    primer_mes = (
        aptes["data_inici"].min()
        .to_period("M")
        .to_timestamp()
    )

    ultim_mes = (
        (aptes["data_fi"].max() - pd.Timedelta(days=1))
        .to_period("M")
        .to_timestamp()
    )

    mesos = pd.date_range(
        start=primer_mes,
        end=ultim_mes,
        freq="MS"
    )

    graella = sèries.merge(
        pd.DataFrame({"mes": mesos}),
        how="cross",
    )

    mensual = graella.merge(
        mensual,
        on=["companyia_normalitzada", "servei", "mes"],
        how="left"
    )

    mensual["dies_mes"] = mensual["mes"].dt.days_in_month

    columnes_numeriques = [
        "dies_coberts_m3",
        "dies_solapats_m3",
        "dies_descoberts_m3",
        "consum_m3_historic_mes",
        "dies_coberts_kwh",
        "dies_solapats_kwh",
        "dies_descoberts_kwh",
        "consum_kwh_historic_mes",
        "factures_contribuents",
    ]

    mensual[columnes_numeriques] = (
        mensual[columnes_numeriques].fillna(0)
    )

    # --------------------------------------------------
    # 5. Percentatge i estat de cobertura
    # --------------------------------------------------

    mensual["cobertura_m3_pct"] = (
        mensual["dies_coberts_m3"]
        / mensual["dies_mes"]
        * 100
    )

    mensual["cobertura_kwh_pct"] = (
        mensual["dies_coberts_kwh"]
        / mensual["dies_mes"]
        * 100
    )

    def classificar_cobertura(dies_coberts, dies_mes, dies_solapats):

        if dies_coberts == 0:
            return "sense_dades"

        if dies_solapats > 0 or dies_coberts > dies_mes:
            return "solapament"

        if dies_coberts == dies_mes:
            return "completa"

        return "parcial"

    mensual["estat_cobertura_m3"] = mensual.apply(
        lambda fila: classificar_cobertura(
            fila["dies_coberts_m3"],
            fila["dies_mes"],
            fila["dies_solapats_m3"],
        ),
        axis=1
    )

    mensual["estat_cobertura_kwh"] = mensual.apply(
        lambda fila: classificar_cobertura(
            fila["dies_coberts_kwh"],
            fila["dies_mes"],
            fila["dies_solapats_kwh"],
        ),
        axis=1
    )

    # --------------------------------------------------
    # 6. Ordenació i retorn
    # --------------------------------------------------

    mensual = mensual.sort_values(
        ["companyia_normalitzada", "servei", "mes"]
    ).reset_index(drop=True)

    return mensual


def afegir_consum_diari_mensual(historic_mensual_df):
    """
    Afegeix el consum diari equivalent de cada mes,
    calculat únicament sobre els dies amb cobertura.

    Els mesos sense cobertura queden com a NaN.
    """

    import pandas as pd

    df = historic_mensual_df.copy()

    df["consum_m3_dia"] = (
        df["consum_m3_historic_mes"]
        / df["dies_coberts_m3"].where(
            df["dies_coberts_m3"] > 0
        )
    )

    df["consum_kwh_dia"] = (
        df["consum_kwh_historic_mes"]
        / df["dies_coberts_kwh"].where(
            df["dies_coberts_kwh"] > 0
        )
    )

    return df


def classificar_qualitat_historic_mensual(historic_mensual_df):
    """
    Classifica la qualitat de cada registre mensual
    segons el percentatge de cobertura de cada unitat.
    """

    df = historic_mensual_df.copy()

    def qualitat(cobertura):
        if pd.isna(cobertura) or cobertura == 0:
            return "sense_dades"
        elif cobertura >= 90:
            return "alta"
        elif cobertura >= 50:
            return "mitjana"
        return "baixa"

    df["qualitat_m3"] = df["cobertura_m3_pct"].apply(
        qualitat
    )

    df["qualitat_kwh"] = df["cobertura_kwh_pct"].apply(
        qualitat
    )

    return df


def construir_resum_estadistic_mensual(historic_mensual_df):
    """
    Construeix un resum estadístic mensual per companyia
    i unitat, utilitzant només mesos de qualitat alta.
    """

    import pandas as pd

    df = historic_mensual_df.copy()

    resultats = []

    configuracions = [
        {
            "unitat": "m3",
            "consum": "consum_m3_historic_mes",
            "dies": "dies_coberts_m3",
            "qualitat": "qualitat_m3",
        },
        {
            "unitat": "kwh",
            "consum": "consum_kwh_historic_mes",
            "dies": "dies_coberts_kwh",
            "qualitat": "qualitat_kwh",
        },
    ]

    for config in configuracions:

        dades = df[
            (df[config["qualitat"]] == "alta")
            & (df[config["dies"]] > 0)
        ].copy()

        dades["consum_diari"] = (
            dades[config["consum"]]
            / dades[config["dies"]]
        )

        for (companyia, servei), grup in dades.groupby(
            ["companyia_normalitzada", "servei"], dropna=False
        ):

            consum_total = grup[config["consum"]].sum()
            dies_totals = grup[config["dies"]].sum()

            resultats.append({
                "companyia": companyia,
                "servei": servei,
                "unitat": config["unitat"],
                "mesos_alta": len(grup),
                "consum_total": consum_total,
                "dies_totals": dies_totals,
                "mitjana_ponderada_dia": (
                    consum_total / dies_totals
                    if dies_totals > 0 else None
                ),
                "mediana_diaria": grup["consum_diari"].median(),
                "minim_diari": grup["consum_diari"].min(),
                "maxim_diari": grup["consum_diari"].max(),
                "desviacio_diaria": grup["consum_diari"].std(),
            })

    return pd.DataFrame(resultats)



def construir_resum_estadistic_factures(historic_consum_df):
    """
    Construeix un resum estadístic per companyia i unitat,
    utilitzant només factures aptes per al model.

    Cada factura compta una sola vegada.
    """

    import pandas as pd

    df = historic_consum_df.copy()
    if "servei" not in df.columns:
        df["servei"] = ""

    configuracions = [
        {
            "unitat": "m3",
            "consum_dia": "consum_m3_dia",
            "consum_total": "consum_m3_normalitzat",
        },
        {
            "unitat": "kwh",
            "consum_dia": "consum_kwh_dia",
            "consum_total": "consum_kwh_normalitzat",
        },
    ]

    resultats = []

    for config in configuracions:

        dades = df[
            (df["apte_historic_consum"] == True)
            & (df[config["consum_dia"]].notna())
            & (df[config["consum_dia"]] >= 0)
        ].copy()

        for (companyia, servei), grup in dades.groupby(
            ["companyia_normalitzada", "servei"], dropna=False
        ):

            valors = grup[config["consum_dia"]]

            consum_total = grup[
                config["consum_total"]
            ].sum()

            dies_totals = grup["dies_historic"].sum()

            resultats.append({
                "companyia": companyia,
                "servei": servei,
                "unitat": config["unitat"],
                "factures": len(grup),
                "consum_total": consum_total,
                "dies_totals": dies_totals,
                "mitjana_ponderada_dia": (
                    consum_total / dies_totals
                    if dies_totals > 0 else None
                ),
                "mediana_diaria": valors.median(),
                "minim_diari": valors.min(),
                "maxim_diari": valors.max(),
                "desviacio_diaria": valors.std(),
            })

    return pd.DataFrame(resultats)


def construir_solidesa_estacional_df(estacionalitat_mensual_df):
    """
    Avalua separadament:
    1. La qualitat de cobertura de les dades.
    2. L'estabilitat del consum diari entre diferents anys.

    Per calcular l'estabilitat només es consideren observacions
    amb una cobertura mensual igual o superior al 75%.
    """

    if estacionalitat_mensual_df is None or estacionalitat_mensual_df.empty:
        return pd.DataFrame(
            columns=[
                "companyia_normalitzada",
                "servei",
                "unitat",
                "mes_num",
                "mes_nom",
                "anys_observats",
                "observacions",
                "cobertura_mitjana",
                "cobertura_minima",
                "qualitat_cobertura",
                "anys_valids_estabilitat",
                "observacions_valides",
                "mitjana_consum_dia",
                "desviacio_consum_dia",
                "mitjana_index_estacional",
                "desviacio_index_estacional",
                "coeficient_variacio",
                "metrica_estabilitat",
                "estabilitat_consum",
            ]
        )

    claus = [
        "companyia_normalitzada",
        "servei",
        "unitat",
        "mes_num",
        "mes_nom",
    ]

    if "servei" not in estacionalitat_mensual_df.columns:
        estacionalitat_mensual_df = estacionalitat_mensual_df.copy()
        estacionalitat_mensual_df["servei"] = ""

    resultats = []

    for (companyia, servei, unitat, mes_num, mes_nom), grup in (
        estacionalitat_mensual_df
        .groupby(claus, dropna=False)
    ):

        grup = grup.copy()

        # Cobertura i anys observats
        anys_observats = grup["any"].nunique()
        observacions = len(grup)

        cobertura_mitjana = grup["cobertura"].mean()
        cobertura_minima = grup["cobertura"].min()

        # Classificació de la qualitat de les dades
        if (
            anys_observats >= 3
            and cobertura_mitjana >= 0.90
        ):
            qualitat_cobertura = "alta"

        elif (
            anys_observats >= 2
            and cobertura_mitjana >= 0.75
        ):
            qualitat_cobertura = "mitjana"

        elif anys_observats >= 1:
            qualitat_cobertura = "baixa"

        else:
            qualitat_cobertura = "sense_dades"

        # Estabilitat: comparem cada mes amb el nivell mitjà
        # del mateix any. Això redueix la confusió entre estacionalitat
        # i canvis generals de consum d'un any a l'altre.
        grup_valid = grup[
            (grup["cobertura"] >= 0.75)
            & grup["consum_dia"].notna()
        ].copy()

        mitjana_consum_dia = grup_valid["consum_dia"].mean()
        desviacio_consum_dia = grup_valid["consum_dia"].std()

        if "index_estacional_any" in grup_valid.columns:
            mostra_estabilitat = grup_valid[
                grup_valid["index_estacional_any"].notna()
            ].copy()
            valors_estabilitat = mostra_estabilitat[
                "index_estacional_any"
            ]
            metrica_estabilitat = "index_anual_normalitzat"
        else:
            # Compatibilitat amb taules antigues sense índex anual.
            mostra_estabilitat = grup_valid
            valors_estabilitat = grup_valid["consum_dia"].dropna()
            metrica_estabilitat = "consum_dia"

        # El nombre d'anys vàlids ha de reflectir exactament la mètrica
        # emprada per al CV, no només els mesos amb cobertura suficient.
        observacions_valides = len(valors_estabilitat)
        anys_valids = mostra_estabilitat.loc[
            valors_estabilitat.index, "any"
        ].nunique()

        mitjana_index = valors_estabilitat.mean()
        desviacio_index = valors_estabilitat.std()

        if len(valors_estabilitat) >= 2 and mitjana_index > 0:
            coeficient_variacio = desviacio_index / mitjana_index
        else:
            coeficient_variacio = float("nan")

        # Classificació de l'estabilitat del consum
        if observacions_valides < 2:
            estabilitat_consum = "insuficient"

        elif anys_valids < 3:
            estabilitat_consum = "provisional"

        elif coeficient_variacio <= 0.10:
            estabilitat_consum = "alta"

        elif coeficient_variacio <= 0.20:
            estabilitat_consum = "mitjana"

        else:
            estabilitat_consum = "baixa"

        resultats.append({
            "companyia_normalitzada": companyia,
            "servei": servei,
            "unitat": unitat,
            "mes_num": mes_num,
            "mes_nom": mes_nom,

            "anys_observats": anys_observats,
            "observacions": observacions,

            "cobertura_mitjana": cobertura_mitjana,
            "cobertura_minima": cobertura_minima,
            "qualitat_cobertura": qualitat_cobertura,

            "anys_valids_estabilitat": anys_valids,
            "observacions_valides": observacions_valides,
            "mitjana_consum_dia": mitjana_consum_dia,
            "desviacio_consum_dia": desviacio_consum_dia,
            "mitjana_index_estacional": mitjana_index,
            "desviacio_index_estacional": desviacio_index,
            "coeficient_variacio": coeficient_variacio,
            "metrica_estabilitat": metrica_estabilitat,
            "estabilitat_consum": estabilitat_consum,
        })

    solidesa_df = pd.DataFrame(resultats)

    if not solidesa_df.empty:
        solidesa_df = solidesa_df.sort_values(
            ["companyia_normalitzada", "servei", "unitat", "mes_num"]
        ).reset_index(drop=True)

    return solidesa_df




def construir_estacionalitat_df(historic_consum_df):
    """
    Construeix l'històric mensual i el resum estacional a partir
    de les factures aptes de historic_consum_df.

    Criteris:
    - Els períodes són [data_inici, data_fi): inclou inici, exclou fi.
    - El consum es distribueix proporcionalment als dies de cada mes.
    - Agbar: m³.
    - Endesa: kWh.
    - Naturgy: kWh (no es duplica en m³).
    """

    necessaries = [
        "companyia_normalitzada",
        "data_inici",
        "data_fi",
        "apte_historic_consum",
        "consum_m3_normalitzat",
        "consum_kwh_normalitzat",
        "numero_factura",
    ]

    falten = [
        col for col in necessaries
        if col not in historic_consum_df.columns
    ]

    if falten:
        raise ValueError(
            f"Falten columnes a historic_consum_df: {falten}"
        )

    factures = historic_consum_df.copy()
    if "servei" not in factures.columns:
        factures["servei"] = ""
    factures["servei"] = (
        factures["servei"].fillna("").astype(str).str.strip()
    )

    factures["data_inici"] = pd.to_datetime(
        factures["data_inici"], errors="coerce"
    )
    factures["data_fi"] = pd.to_datetime(
        factures["data_fi"], errors="coerce"
    )

    factures = factures[
        factures["apte_historic_consum"].fillna(False)
        & factures["data_inici"].notna()
        & factures["data_fi"].notna()
        & (factures["data_fi"] > factures["data_inici"])
    ].copy()

    registres = []

    for _, factura in factures.iterrows():

        companyia = factura["companyia_normalitzada"]
        servei = factura["servei"]

        # Naturgy es representa només en kWh.
        if companyia == "Agbar":
            unitat = "m3"
            consum = pd.to_numeric(
                factura["consum_m3_normalitzat"],
                errors="coerce",
            )

        elif companyia in ["Endesa", "Naturgy"]:
            unitat = "kwh"
            consum = pd.to_numeric(
                factura["consum_kwh_normalitzat"],
                errors="coerce",
            )

        else:
            continue

        if pd.isna(consum) or consum < 0:
            continue

        inici = factura["data_inici"].normalize()
        fi = factura["data_fi"].normalize()

        dies_totals = (fi - inici).days

        if dies_totals <= 0:
            continue

        consum_dia = float(consum) / dies_totals

        cursor = inici

        while cursor < fi:

            inici_mes = cursor.replace(day=1)
            final_mes = inici_mes + pd.offsets.MonthBegin(1)

            final_tram = min(fi, final_mes)

            dies_tram = (final_tram - cursor).days

            if dies_tram > 0:

                registres.append({
                    "companyia_normalitzada": companyia,
                    "servei": servei,
                    "unitat": unitat,
                    "numero_factura": factura["numero_factura"],
                    "any": cursor.year,
                    "mes_num": cursor.month,
                    "dies_coberts": dies_tram,
                    "consum_mes": consum_dia * dies_tram,
                    "consum_dia": consum_dia,
                })

            cursor = final_tram

    detall = pd.DataFrame(registres)

    columnes_detall = [
        "companyia_normalitzada",
        "servei",
        "unitat",
        "any",
        "mes_num",
        "dies_calendari",
        "dies_coberts",
        "consum_mes",
        "factures",
        "cobertura",
        "consum_dia",
    ]

    if detall.empty:
        return (
            pd.DataFrame(columns=columnes_detall),
            pd.DataFrame(),
        )

    # Agregació per companyia, unitat, any i mes.
    mensual = (
        detall
        .groupby(
            [
                "companyia_normalitzada",
                "servei",
                "unitat",
                "any",
                "mes_num",
            ],
            as_index=False,
        )
        .agg(
            dies_coberts=("dies_coberts", "sum"),
            consum_mes=("consum_mes", "sum"),
            factures=("numero_factura", "nunique"),
        )
    )

    mensual["dies_calendari"] = mensual.apply(
        lambda r: pd.Period(
            year=int(r["any"]),
            month=int(r["mes_num"]),
            freq="M",
        ).days_in_month,
        axis=1,
    )

    mensual["cobertura"] = (
        mensual["dies_coberts"]
        / mensual["dies_calendari"]
    ).clip(upper=1)

    mensual["consum_dia"] = (
        mensual["consum_mes"]
        / mensual["dies_coberts"]
    )

    mensual["mes_nom"] = mensual["mes_num"].map({
        1: "Gener",
        2: "Febrer",
        3: "Març",
        4: "Abril",
        5: "Maig",
        6: "Juny",
        7: "Juliol",
        8: "Agost",
        9: "Setembre",
        10: "Octubre",
        11: "Novembre",
        12: "Desembre",
    })

    mensual = mensual[columnes_detall + ["mes_nom"]].sort_values(
        [
            "companyia_normalitzada",
            "servei",
            "unitat",
            "any",
            "mes_num",
        ]
    ).reset_index(drop=True)

    # Baseline anual: només utilitzem mesos amb cobertura >= 75%.
    # Cada any queda normalitzat respecte del seu propi nivell de consum.
    factures_diagnosi = factures.copy()
    factures_diagnosi["dies_historic"] = (
        factures_diagnosi["data_fi"]
        - factures_diagnosi["data_inici"]
    ).dt.days

    historic_mensual_diagnosi = construir_historic_mensual_df(
        factures_diagnosi
    )
    mesos_solapats = []

    for _, fila in historic_mensual_diagnosi.iterrows():
        for unitat, columna in [
            ("m3", "dies_solapats_m3"),
            ("kwh", "dies_solapats_kwh"),
        ]:
            if fila[columna] > 0:
                mesos_solapats.append({
                    "companyia_normalitzada": fila["companyia_normalitzada"],
                    "servei": fila["servei"],
                    "unitat": unitat,
                    "any": fila["mes"].year,
                    "mes_num": fila["mes"].month,
                })

    if mesos_solapats:
        mensual = mensual.merge(
            pd.DataFrame(mesos_solapats).drop_duplicates().assign(
                mes_solapat=True
            ),
            on=[
                "companyia_normalitzada",
                "servei",
                "unitat",
                "any",
                "mes_num",
            ],
            how="left",
        )
    else:
        mensual["mes_solapat"] = False

    mensual["mes_solapat"] = (
        mensual["mes_solapat"].fillna(False).astype(bool)
    )
    mensual["mes_valid_index"] = (
        mensual["cobertura"].ge(0.75)
        & ~mensual["mes_solapat"]
    )

    base_anual = (
        mensual[mensual["mes_valid_index"]]
        .groupby(
            ["companyia_normalitzada", "servei", "unitat", "any"],
            as_index=False,
        )
        .agg(
            consum_anual_observat=("consum_mes", "sum"),
            dies_anuals_observats=("dies_coberts", "sum"),
            mesos_valids_any=("mes_num", "nunique"),
        )
    )

    # Evitem calcular una "mitjana anual" a partir d'uns pocs mesos
    # consecutius: podria confondre l'estació observada amb el nivell anual.
    base_anual = base_anual[
        base_anual["mesos_valids_any"] >= 9
    ].copy()

    base_anual["mitjana_anual_consum_dia"] = (
        base_anual["consum_anual_observat"]
        / base_anual["dies_anuals_observats"]
    )

    mensual = mensual.merge(
        base_anual[
            [
                "companyia_normalitzada",
                "servei",
                "unitat",
                "any",
                "mesos_valids_any",
                "mitjana_anual_consum_dia",
            ]
        ],
        on=["companyia_normalitzada", "servei", "unitat", "any"],
        how="left",
    )

    mensual["index_estacional_any"] = (
        mensual["consum_dia"]
        / mensual["mitjana_anual_consum_dia"]
    ).where(
        mensual["mes_valid_index"]
        & mensual["mitjana_anual_consum_dia"].gt(0)
    )

    mensual["desviacio_anual_pct"] = (
        mensual["index_estacional_any"] - 1
    ) * 100

    # Resum estacional: compara el mateix mes entre diferents anys.
    estacional = (
        mensual[~mensual["mes_solapat"]]
        .groupby(
            [
                "companyia_normalitzada",
                "servei",
                "unitat",
                "mes_num",
                "mes_nom",
            ],
            as_index=False,
        )
        .agg(
            anys_observats=("any", "nunique"),
            observacions=("consum_dia", "count"),
            dies_coberts=("dies_coberts", "sum"),
            consum_total=("consum_mes", "sum"),
            factures=("factures", "sum"),
            mitjana_diaria=("consum_dia", "mean"),
            mediana_diaria=("consum_dia", "median"),
            desviacio_diaria=("consum_dia", "std"),
            minim_diari=("consum_dia", "min"),
            maxim_diari=("consum_dia", "max"),
            observacions_index_valides=("index_estacional_any", "count"),
            mitjana_index_estacional=("index_estacional_any", "mean"),
            mediana_index_estacional=("index_estacional_any", "median"),
            desviacio_index_estacional=("index_estacional_any", "std"),
        )
    )

    # Mitjana ponderada pels dies coberts.
    estacional["mitjana_diaria_ponderada"] = (
        estacional["consum_total"]
        / estacional["dies_coberts"]
    )

    estacional = estacional.sort_values(
        ["companyia_normalitzada", "servei", "unitat", "mes_num"]
    ).reset_index(drop=True)

    return mensual, estacional



def comparar_estacionalitat_factures(
    historic_consum_df,
    estacionalitat_df,
):
    """
    Compara el perfil estacional amb les estadístiques
    calculades factura a factura.

    No necessita cap dataframe intermediari anomenat 'factures'.
    """

    if estacionalitat_df.empty:
        return pd.DataFrame()

    factures = historic_consum_df.copy()
    if "servei" not in factures.columns:
        factures["servei"] = ""

    factures["data_inici"] = pd.to_datetime(
        factures["data_inici"], errors="coerce"
    )
    factures["data_fi"] = pd.to_datetime(
        factures["data_fi"], errors="coerce"
    )

    factures = factures[
        factures["apte_historic_consum"].fillna(False)
        & factures["data_inici"].notna()
        & factures["data_fi"].notna()
    ].copy()

    factures["dies"] = (
        factures["data_fi"] - factures["data_inici"]
    ).dt.days

    factures = factures[factures["dies"] > 0].copy()

    registres = []

    for _, factura in factures.iterrows():

        companyia = factura["companyia_normalitzada"]
        servei = factura["servei"]

        if companyia == "Agbar":
            unitat = "m3"
            consum = pd.to_numeric(
                factura["consum_m3_normalitzat"],
                errors="coerce",
            )

        elif companyia in ["Endesa", "Naturgy"]:
            unitat = "kwh"
            consum = pd.to_numeric(
                factura["consum_kwh_normalitzat"],
                errors="coerce",
            )

        else:
            continue

        if pd.isna(consum) or consum < 0:
            continue

        registres.append({
            "companyia_normalitzada": companyia,
            "servei": servei,
            "unitat": unitat,
            "numero_factura": factura["numero_factura"],
            "consum_factura_dia": float(consum) / factura["dies"],
            "dies": factura["dies"],
        })

    factures_dia = pd.DataFrame(registres)

    if factures_dia.empty:
        return pd.DataFrame()

    resum_factures = (
        factures_dia
        .groupby(
            ["companyia_normalitzada", "servei", "unitat"],
            as_index=False,
        )
        .agg(
            nombre_factures=("numero_factura", "nunique"),
            dies_totals=("dies", "sum"),
            consum_total_dia=("consum_factura_dia", "sum"),
            mitjana_factura_dia=("consum_factura_dia", "mean"),
            mediana_factura_dia=("consum_factura_dia", "median"),
            desviacio_factura_dia=("consum_factura_dia", "std"),
        )
    )

    factures_dia["consum_dies"] = (
        factures_dia["consum_factura_dia"]
        * factures_dia["dies"]
    )

    ponderacions = (
        factures_dia
        .groupby(
            ["companyia_normalitzada", "servei", "unitat"]
        )
        .agg(
            consum_dies=("consum_dies", "sum"),
            dies=("dies", "sum"),
        )
        .reset_index()
    )

    ponderacions["mitjana_ponderada_factura_dia"] = (
        ponderacions["consum_dies"]
        / ponderacions["dies"]
    )

    resum_factures = resum_factures.merge(
        ponderacions[
            [
                "companyia_normalitzada",
                "servei",
                "unitat",
                "mitjana_ponderada_factura_dia",
            ]
        ],
        on=["companyia_normalitzada", "servei", "unitat"],
        how="left",
    )

    comparacio = estacionalitat_df.merge(
        resum_factures,
        on=["companyia_normalitzada", "servei", "unitat"],
        how="left",
    )

    comparacio["diferencia_pct"] = (
        (
            comparacio["mitjana_diaria_ponderada"]
            / comparacio["mitjana_ponderada_factura_dia"]
        ) - 1
    ) * 100

    comparacio["relacio_estacional_global"] = (
        comparacio["diferencia_pct"].apply(
            lambda x: (
                "superior"
                if pd.notna(x) and x > 5
                else "inferior"
                if pd.notna(x) and x < -5
                else "similar"
                if pd.notna(x)
                else "sense_dades"
            )
        )
    )

    return comparacio.sort_values(
        [
            "companyia_normalitzada",
            "unitat",
            "mes_num",
        ]
    ).reset_index(drop=True)
