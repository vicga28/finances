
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

    if "factura_id" not in df.columns:
        if "fitxer_id" in df.columns:
            df["factura_id"] = df["fitxer_id"].astype(str)
        else:
            df["factura_id"] = df.index.astype(str)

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

    df["duplicat_exclos"] = False
    df["motiu_duplicat"] = ""

    # Respectem qualsevol exclusió manual ja existent.
    if "duplicat_exclos" in df.columns:
        df["duplicat_exclos"] = (
            df["duplicat_exclos"].apply(_bool_value)
        )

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
        df.loc[duplicats_hash, "motiu_duplicat"] = (
            "Hash PDF idèntic a un document anterior"
        )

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
        df.loc[nous_duplicats, "motiu_duplicat"] = (
            "Mateix número de factura i període"
        )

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
        "companyia",
        "companyia_normalitzada",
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

                    "mes": inici_mes,

                    "numero_factura":
                        factura["numero_factura"],

                    "dies_mes": dies_mes,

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
            ["companyia_normalitzada", "mes"],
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
        )
    )

    # --------------------------------------------------
    # 4. Graella completa companyia × mes
    # --------------------------------------------------

    companyies = sorted(
        aptes["companyia_normalitzada"].dropna().unique()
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

    graella = pd.MultiIndex.from_product(
        [companyies, mesos],
        names=["companyia_normalitzada", "mes"]
    ).to_frame(index=False)

    mensual = graella.merge(
        mensual,
        on=["companyia_normalitzada", "mes"],
        how="left"
    )

    mensual["dies_mes"] = mensual["mes"].dt.days_in_month

    columnes_numeriques = [
        "dies_coberts_m3",
        "consum_m3_historic_mes",
        "dies_coberts_kwh",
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

    def classificar_cobertura(dies_coberts, dies_mes):

        if dies_coberts == 0:
            return "sense_dades"

        if dies_coberts > dies_mes:
            return "solapament"

        if dies_coberts == dies_mes:
            return "completa"

        return "parcial"

    mensual["estat_cobertura_m3"] = mensual.apply(
        lambda fila: classificar_cobertura(
            fila["dies_coberts_m3"],
            fila["dies_mes"]
        ),
        axis=1
    )

    mensual["estat_cobertura_kwh"] = mensual.apply(
        lambda fila: classificar_cobertura(
            fila["dies_coberts_kwh"],
            fila["dies_mes"]
        ),
        axis=1
    )

    # --------------------------------------------------
    # 6. Ordenació i retorn
    # --------------------------------------------------

    mensual = mensual.sort_values(
        ["companyia_normalitzada", "mes"]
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

        for companyia, grup in dades.groupby(
            "companyia_normalitzada"
        ):

            consum_total = grup[config["consum"]].sum()
            dies_totals = grup[config["dies"]].sum()

            resultats.append({
                "companyia": companyia,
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

        for companyia, grup in dades.groupby(
            "companyia_normalitzada"
        ):

            valors = grup[config["consum_dia"]]

            consum_total = grup[
                config["consum_total"]
            ].sum()

            dies_totals = grup["dies_historic"].sum()

            resultats.append({
                "companyia": companyia,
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


def construir_estacionalitat_df(historic_consum_df):
    """
    Construeix:
      1. Un històric mensual detallat per any i mes.
      2. Un resum estacional agrupat per mes de l'any.

    Només utilitza factures aptes per al model.
    El resum estacional considera mesos amb cobertura >= 90%.
    """

    import pandas as pd

    df = historic_consum_df.copy()

    mesos_noms = {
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
    }

    configuracions = [
        {
            "unitat": "m3",
            "consum": "consum_m3_normalitzat",
        },
        {
            "unitat": "kwh",
            "consum": "consum_kwh_normalitzat",
        },
    ]

    registres = []

    dades = df[
        df["apte_historic_consum"] == True
    ].copy()

    dades["data_inici"] = pd.to_datetime(
        dades["data_inici"],
        errors="coerce"
    )

    dades["data_fi"] = pd.to_datetime(
        dades["data_fi"],
        errors="coerce"
    )

    for _, factura in dades.iterrows():

        inici = factura["data_inici"]
        fi = factura["data_fi"]

        if pd.isna(inici) or pd.isna(fi):
            continue

        dies_factura = (fi - inici).days

        if dies_factura <= 0:
            continue

        cursor = inici

        while cursor < fi:

            inici_mes = cursor.to_period("M").to_timestamp()

            fi_mes = inici_mes + pd.offsets.MonthBegin(1)

            final_tram = min(fi, fi_mes)

            dies_tram = (final_tram - cursor).days

            any_mes = cursor.year
            numero_mes = cursor.month

            for config in configuracions:

                consum_total = factura[config["consum"]]

                if pd.isna(consum_total):
                    continue

                consum_diari = consum_total / dies_factura

                registres.append({
                    "companyia_normalitzada":
                        factura["companyia_normalitzada"],

                    "unitat": config["unitat"],

                    "any": any_mes,

                    "mes_num": numero_mes,

                    "mes": mesos_noms[numero_mes],

                    "dies_coberts": dies_tram,

                    "dies_mes": fi_mes.days_in_month,

                    "consum": consum_diari * dies_tram,

                    "consum_diari": consum_diari,

                    "factures_aportadores": 1,
                })

            cursor = final_tram

    trams_df = pd.DataFrame(registres)

    if trams_df.empty:
        return pd.DataFrame(), pd.DataFrame()

    # --------------------------------------------------
    # 1. HISTÒRIC MENSUAL DETALLAT
    # --------------------------------------------------

    mensual_df = (
        trams_df
        .groupby(
            [
                "companyia_normalitzada",
                "unitat",
                "any",
                "mes_num",
                "mes",
                "dies_mes",
            ],
            as_index=False
        )
        .agg(
            dies_coberts=("dies_coberts", "sum"),
            consum=("consum", "sum"),
            factures_aportadores=(
                "factures_aportadores",
                "sum"
            ),
        )
    )

    mensual_df["cobertura"] = (
        mensual_df["dies_coberts"]
        / mensual_df["dies_mes"]
    )

    mensual_df["consum_diari"] = (
        mensual_df["consum"]
        / mensual_df["dies_coberts"]
    )

    mensual_df["qualitat"] = "baixa"

    mensual_df.loc[
        mensual_df["cobertura"] >= 0.90,
        "qualitat"
    ] = "alta"

    mensual_df.loc[
        (mensual_df["cobertura"] >= 0.50)
        & (mensual_df["cobertura"] < 0.90),
        "qualitat"
    ] = "mitjana"

    mensual_df = mensual_df.sort_values(
        ["companyia_normalitzada", "unitat", "any", "mes_num"]
    ).reset_index(drop=True)

    # --------------------------------------------------
    # 2. RESUM ESTACIONAL
    # --------------------------------------------------

    mensuals_aptes = mensual_df[
        mensual_df["cobertura"] >= 0.90
    ].copy()

    estacionalitat_df = (
        mensuals_aptes
        .groupby(
            [
                "companyia_normalitzada",
                "unitat",
                "mes_num",
                "mes",
            ],
            as_index=False
        )
        .agg(
            mesos_complets=("any", "count"),
            anys_observats=("any", "nunique"),
            dies_coberts=("dies_coberts", "sum"),
            consum_total=("consum", "sum"),
            factures_aportadores=(
                "factures_aportadores",
                "sum"
            ),
            mediana_diaria_mensual=(
                "consum_diari",
                "median"
            ),
            minim_diari=(
                "consum_diari",
                "min"
            ),
            maxim_diari=(
                "consum_diari",
                "max"
            ),
            desviacio_diaria_mensual=(
                "consum_diari",
                "std"
            ),
        )
    )

    estacionalitat_df["mitjana_diaria_ponderada"] = (
        estacionalitat_df["consum_total"]
        / estacionalitat_df["dies_coberts"]
    )

    estacionalitat_df = estacionalitat_df.sort_values(
        ["unitat", "companyia_normalitzada", "mes_num"]
    ).reset_index(drop=True)

    return mensual_df, estacionalitat_df


def construir_solidesa_estacional_df(estacionalitat_mensual_df):
    """
    Avalua separadament:
    1. La qualitat de cobertura de les dades.
    2. L'estabilitat del consum diari entre diferents anys.

    Per calcular l'estabilitat només es consideren observacions
    amb una cobertura mensual igual o superior al 75%.
    """

    claus = [
        "companyia_normalitzada",
        "unitat",
        "mes_num",
        "mes_nom",
    ]

    resultats = []

    for (companyia, unitat, mes_num, mes_nom), grup in (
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

        # Estabilitat del consum:
        # només utilitzem mesos amb cobertura >= 75%.
        grup_valid = grup[
            (grup["cobertura"] >= 0.75)
            & grup["consum_dia"].notna()
        ].copy()

        observacions_valides = len(grup_valid)
        anys_valids = grup_valid["any"].nunique()

        mitjana_consum_dia = grup_valid["consum_dia"].mean()
        desviacio_consum_dia = grup_valid["consum_dia"].std()

        if (
            observacions_valides >= 2
            and mitjana_consum_dia > 0
        ):
            coeficient_variacio = (
                desviacio_consum_dia / mitjana_consum_dia
            )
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
            "coeficient_variacio": coeficient_variacio,
            "estabilitat_consum": estabilitat_consum,
        })

    solidesa_df = pd.DataFrame(resultats)

    if not solidesa_df.empty:
        solidesa_df = solidesa_df.sort_values(
            ["companyia_normalitzada", "unitat", "mes_num"]
        ).reset_index(drop=True)

    return solidesa_df


def comparar_estacionalitat_factures(
    estacionalitat_df,
    resum_factures_df
):

    estacional = estacionalitat_df.copy()
    factures = resum_factures_df.copy()

    # Normalitzar el nom de la companyia per poder fer el merge
    factures = factures.rename(
        columns={
            "companyia": "companyia_normalitzada",
            "mitjana_ponderada_dia": "mitjana_factura_dia",
            "mediana_diaria": "mediana_factura_dia",
            "desviacio_diaria": "desviacio_factura_dia",
            "factures": "nombre_factures"
        }
    )

    # Naturgy: utilitzem kWh com a unitat de referència.
    # Els m3 són una altra representació del mateix gas.
    estacional = estacional[
        ~(
            (estacional["companyia_normalitzada"] == "Naturgy")
            & (estacional["unitat"] == "m3")
        )
    ]

    factures = factures[
        ~(
            (factures["companyia_normalitzada"] == "Naturgy")
            & (factures["unitat"] == "m3")
        )
    ]

    comparacio = estacional.merge(
        factures[
            [
                "companyia_normalitzada",
                "unitat",
                "nombre_factures",
                "mitjana_factura_dia",
                "mediana_factura_dia",
                "desviacio_factura_dia"
            ]
        ],
        on=[
            "companyia_normalitzada",
            "unitat"
        ],
        how="left"
    )

    comparacio["diferencia_diaria"] = (
        comparacio["mitjana_diaria_ponderada"]
        - comparacio["mitjana_factura_dia"]
    )

    comparacio["diferencia_pct"] = (
        comparacio["diferencia_diaria"]
        / comparacio["mitjana_factura_dia"]
        * 100
    )

    comparacio["relacio_estacional_global"] = (
        comparacio["mitjana_diaria_ponderada"]
        / comparacio["mitjana_factura_dia"]
    )

    return comparacio


import pandas as pd
import numpy as np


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
            "unitat",
            "any",
            "mes_num",
        ]
    ).reset_index(drop=True)

    # Resum estacional: compara el mateix mes entre diferents anys.
    estacional = (
        mensual
        .groupby(
            [
                "companyia_normalitzada",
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
        )
    )

    # Mitjana ponderada pels dies coberts.
    estacional["mitjana_diaria_ponderada"] = (
        estacional["consum_total"]
        / estacional["dies_coberts"]
    )

    estacional = estacional.sort_values(
        ["companyia_normalitzada", "unitat", "mes_num"]
    ).reset_index(drop=True)

    return mensual, estacional


def construir_solidesa_estacional_df(estacionalitat_mensual_df):
    """
    Classifica la solidesa de cada mes estacional segons
    els anys observats i el nombre d'observacions any-mes.
    """

    if estacionalitat_mensual_df.empty:
        return pd.DataFrame()

    resum = (
        estacionalitat_mensual_df
        .groupby(
            [
                "companyia_normalitzada",
                "unitat",
                "mes_num",
                "mes_nom",
            ],
            as_index=False,
        )
        .agg(
            anys_observats=("any", "nunique"),
            observacions=("any", "count"),
            cobertura_mitjana=("cobertura", "mean"),
            cobertura_minima=("cobertura", "min"),
        )
    )

    def classificar(row):

        anys = row["anys_observats"]
        cobertura = row["cobertura_mitjana"]

        if anys >= 3 and cobertura >= 0.90:
            return "alta"

        if anys >= 2 and cobertura >= 0.75:
            return "mitjana"

        if anys >= 1:
            return "baixa"

        return "sense_dades"

    resum["solidesa_estacional"] = resum.apply(
        classificar,
        axis=1,
    )

    return resum.sort_values(
        [
            "companyia_normalitzada",
            "unitat",
            "mes_num",
        ]
    ).reset_index(drop=True)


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
            ["companyia_normalitzada", "unitat"],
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
            ["companyia_normalitzada", "unitat"]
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
                "unitat",
                "mitjana_ponderada_factura_dia",
            ]
        ],
        on=["companyia_normalitzada", "unitat"],
        how="left",
    )

    comparacio = estacionalitat_df.merge(
        resum_factures,
        on=["companyia_normalitzada", "unitat"],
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
