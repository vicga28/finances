"""Capa pura i additiva per auditar variables explicatives de factures.

No llegeix serveis externs ni altera els DataFrames d'entrada. Els preus
calculats aquí són ràtios empíriques de factura, mai tarifes contractuals.
"""
from __future__ import annotations

import math
import io
import json
from typing import Any

import pandas as pd


SERVEIS = ("Aigua", "Electricitat", "Gas", "WiFi")
COMPONENTS_ECONOMICS = {
    "Aigua": (
        "import_subministrament_aigua", "import_canon_aigua",
        "import_iva_aigua", "import_clavegueram", "import_residus", "import_tmtr",
    ),
    "Electricitat": ("import_fix", "import_variable"),
    "Gas": (),
    "WiFi": (),
}
_ORDINARY = {"ordinaria", "ordinari", "factura_ordinaria"}
POLITIQUES_DISPONIBILITAT = ("acreditada", "emissio_aproximada")
_ID_FIELDS = ("factura_id", "fitxer_id", "hash_pdf", "numero_factura")
_DATE_FIELDS = ("data_inici", "data_fi", "data_emissio", "data_carrec", "data_carrec_prevista",
                "data_disponibilitat", "data_pagament_real")
_AMOUNT_FIELDS = ("import_total", "import_fix", "import_variable", "import_factura_aigua",
                  "import_subministrament_aigua", "import_quota_servei_aigua", "import_consum_variable_aigua",
                  "import_canon_aigua", "import_clavegueram", "import_iva_aigua", "import_residus", "import_tmtr")
_BOOL_FIELDS = ("duplicat_exclos", "possible_duplicat", "consum_apte_model_base")
_NESTED_FIELDS = ("lectures", "lectures_aigua", "lectures_electricitat", "trams_consum_aigua")


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _date(value: Any) -> pd.Timestamp | None:
    try:
        result = pd.to_datetime(value, errors="coerce")
    except (TypeError, ValueError, OverflowError):
        return None
    if pd.isna(result):
        return None
    return pd.Timestamp(result)


def _service(value: Any) -> str:
    text = "" if value is None or pd.isna(value) else str(value).casefold()
    if "aigua" in text or "agua" in text:
        return "Aigua"
    if "electric" in text or "llum" in text:
        return "Electricitat"
    if "gas" in text:
        return "Gas"
    if "wifi" in text or "internet" in text or "fibra" in text:
        return "WiFi"
    return str(value) if value is not None else "No identificat"


def _is_true(value: Any) -> bool:
    if pd.isna(value):
        return False
    return value is True or str(value).strip().casefold() in {"true", "1", "sí", "si", "yes"}


def _csv_number(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return _finite(value)
    text = str(value).strip().replace("\u00a0", "").replace(" ", "")
    if not text:
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    return _finite(text)


def carregar_factures_csv_estructurat(source: Any) -> pd.DataFrame:
    """Llegeix localment el CSV de test_invoice_reader i audita coercions.

    Format d'export esperat: ``;`` com a separador i coma decimal. Els
    identificadors són text per preservar zeros inicials. Dates malformades i
    imports no numèrics passen a NA però conserven un indicador d'error; cap
    valor es transforma en zero.
    """
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    frame = pd.read_csv(source, sep=";",
                        dtype={field: "string" for field in _ID_FIELDS},
                        keep_default_na=True)
    for field in _NESTED_FIELDS:
        if field not in frame:
            continue
        parsed_values, invalid = [], []
        for value in frame[field]:
            if not isinstance(value, str) or not value.strip():
                parsed_values.append(value)
                invalid.append(False)
                continue
            token = value.strip()
            if token.startswith(("[", "{")):
                try:
                    parsed_values.append(json.loads(token))
                    invalid.append(False)
                except json.JSONDecodeError:
                    # Les repr de Python amb cometes simples no s'executen ni
                    # s'interpreten com a codi: el JSON lateral és l'alternativa.
                    parsed_values.append(value)
                    invalid.append(True)
            else:
                parsed_values.append(value)
                invalid.append(False)
        frame[field] = parsed_values
        frame[f"csv_invalid_estructura_{field}"] = invalid
    for field in _DATE_FIELDS:
        if field not in frame:
            continue
        raw = frame[field].copy()
        parsed = pd.to_datetime(raw, errors="coerce")
        frame[f"csv_invalid_{field}"] = raw.notna() & parsed.isna()
        frame[field] = parsed
    for field in _AMOUNT_FIELDS + ("consum", "dies_facturats"):
        if field not in frame:
            continue
        raw = frame[field].copy()
        parsed = raw.map(_csv_number)
        frame[f"csv_invalid_{field}"] = raw.notna() & parsed.isna()
        frame[field] = pd.to_numeric(parsed, errors="coerce")
    true_values = {"true", "1", "sí", "si", "yes"}
    false_values = {"false", "0", "no", "n"}
    for field in _BOOL_FIELDS:
        if field not in frame:
            continue
        values = []
        for value in frame[field]:
            if pd.isna(value):
                values.append(pd.NA)
                continue
            token = str(value).strip().casefold()
            if token in true_values:
                values.append(True)
            elif token in false_values:
                values.append(False)
            else:
                raise ValueError(f"Booleà CSV no reconegut a {field}: {token!r}")
        frame[field] = pd.Series(values, dtype="boolean")
    return frame


def carregar_factures_json_estructurat(source: Any) -> pd.DataFrame:
    """Llegeix registres JSON preservant lectures/components niats, sense eval."""
    if isinstance(source, (bytes, bytearray)):
        source = source.decode("utf-8-sig")
    payload = json.loads(source) if isinstance(source, str) else json.load(source)
    if isinstance(payload, dict) and isinstance(payload.get("records"), list):
        payload = payload["records"]
    if not isinstance(payload, list) or any(not isinstance(row, dict) for row in payload):
        raise ValueError("El JSON ha de contenir una llista de documents estructurats")
    return pd.DataFrame(payload)


def exportar_factures_json_estructurat(frame: pd.DataFrame) -> bytes:
    """Serialització local de files per preservar estructures niades en JSON."""
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("S'espera un DataFrame de factures")
    forbidden_tokens = ("pdf_text", "text_pdf", "texto_pdf", "text_complet", "document_text", "raw_text")
    columns = [column for column in frame.columns
               if not any(token in str(column).casefold() for token in forbidden_tokens)]
    return frame[columns].to_json(orient="records", date_format="iso", force_ascii=False).encode("utf-8")


def carregar_moviments_csv_estructurat(source: Any) -> pd.DataFrame:
    """Importa només CSV local de DATA sense consultar o alterar Google Sheets."""
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    frame = pd.read_csv(source, sep=";", keep_default_na=True)
    for field in ("Any", "Mes", "Dia"):
        if field in frame:
            raw = frame[field].copy()
            parsed = raw.map(_csv_number)
            frame[f"csv_invalid_{field}"] = raw.notna() & parsed.isna()
            frame[field] = parsed.astype("Int64")
    if "Import" in frame:
        raw = frame["Import"].copy()
        parsed = raw.map(_csv_number)
        frame["csv_invalid_Import"] = raw.notna() & parsed.isna()
        frame["Import"] = parsed
    return frame


def construir_base_explicativa(factures_norm_df: pd.DataFrame | None) -> pd.DataFrame:
    """Copia les factures i hi afegeix aptituds específiques d'ús.

    La disponibilitat documental real només s'accepta des de
    ``data_disponibilitat``. ``data_emissio`` es conserva com a dada i no
    s'eleva silenciosament a disponibilitat.
    """
    if not isinstance(factures_norm_df, pd.DataFrame):
        return pd.DataFrame(columns=["servei_normalitzat", "aptitud_fisica", "aptitud_economica", "aptitud_temporal"])
    result = factures_norm_df.copy(deep=True).reset_index(drop=True)
    normalized_physical_contract = False
    # La capa explicativa consumeix el contracte físic consolidat, sense
    # recalcular-lo des del camp genèric `consum` ni canviar el parser.
    if {"companyia_normalitzada", "periode_valid", "fase_ocupacio"}.issubset(result.columns):
        from normalitzacio import construir_consums_df

        physical_input = result.copy(deep=True)
        if "lectures" not in physical_input:
            physical_input["lectures"] = [[] for _ in range(len(physical_input))]
        physical = construir_consums_df(physical_input)
        if len(physical) != len(result):
            raise ValueError("La normalització física no conserva una fila per document")
        normalized_physical_contract = True
        derived = [
            "consum_m3_normalitzat", "consum_kwh_normalitzat", "consum_p1_kwh",
            "consum_p2_kwh", "consum_p3_kwh", "p123_complets",
            "p123_consistent", "consum_apte_model_base", "motiu_exclusio_model",
            "tipus_lectura_normalitzat", "tipus_factura_normalitzat",
        ]
        for field in derived:
            if field in physical:
                result[field] = physical[field].to_numpy(copy=True)
    for field in ("consum_m3_normalitzat", "consum_kwh_normalitzat",
                  "consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh"):
        if field not in result:
            result[field] = pd.NA
    for field in ("consum_m3_normalitzat", "consum_kwh_normalitzat",
                  "consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh"):
        if field not in result:
            result[field] = pd.NA
    if result.empty:
        for column in ("servei_normalitzat", "aptitud_fisica", "motiu_aptitud_fisica",
                       "aptitud_economica", "motiu_aptitud_economica", "aptitud_temporal",
                       "motiu_aptitud_temporal"):
            result[column] = pd.Series(dtype="object")
        return result

    service_field = "servei" if "servei" in result else None
    duplicate = result.get("duplicat_exclos", pd.Series(False, index=result.index)).map(_is_true)
    kind = result.get("tipus_factura_normalitzat", result.get("tipus_factura", pd.Series("", index=result.index)))
    kind = kind.astype("string").str.strip().str.casefold()
    usage = pd.to_numeric(result.get("consum", pd.Series(index=result.index, dtype="object")), errors="coerce")
    start = pd.to_datetime(result.get("data_inici", pd.Series(index=result.index, dtype="object")), errors="coerce")
    end = pd.to_datetime(result.get("data_fi", pd.Series(index=result.index, dtype="object")), errors="coerce")
    amount = pd.to_numeric(result.get("import_total", pd.Series(index=result.index, dtype="object")), errors="coerce")
    units = result.get("unitat_consum", pd.Series("", index=result.index)).astype("string").str.strip()

    result["servei_normalitzat"] = result[service_field].map(_service) if service_field else "No identificat"
    physical_ok, physical_reasons = [], []
    economic_ok, economic_reasons = [], []
    temporal_states, temporal_reasons = [], []
    for pos, index in enumerate(result.index):
        reasons = []
        unit = units.loc[index]
        service = result.at[index, "servei_normalitzat"]
        normalized_field = {"Aigua": "consum_m3_normalitzat",
                            "Electricitat": "consum_kwh_normalitzat",
                            "Gas": "consum_kwh_normalitzat"}.get(service)
        if normalized_physical_contract and normalized_field and normalized_field in result:
            model_usage = _finite(result.at[index, normalized_field])
            result.at[index, "consum_model_normalitzat"] = model_usage
            result.at[index, "unitat_consum_model"] = "m3" if service == "Aigua" else "kWh"
            valid_usage = model_usage is not None and model_usage >= 0
        else:
            model_usage = _finite(usage.loc[index])
            result.at[index, "consum_model_normalitzat"] = model_usage
            result.at[index, "unitat_consum_model"] = str(units.loc[index]) if pd.notna(units.loc[index]) else None
            valid_usage = model_usage is not None and model_usage >= 0
        valid_period = pd.notna(start.loc[index]) and pd.notna(end.loc[index]) and end.loc[index] >= start.loc[index]
        kind_value = kind.loc[index]
        ordinary = isinstance(kind_value, str) and kind_value in _ORDINARY
        if duplicate.loc[index]: reasons.append("duplicat_exclos")
        if not ordinary: reasons.append("naturalesa_no_ordinaria_o_no_identificada")
        if not valid_usage: reasons.append("consum_absent_o_invalid")
        if pd.isna(unit) or not str(unit).strip(): reasons.append("unitat_absent")
        if not valid_period: reasons.append("periode_absent_o_invalid")
        consolidated_aptitude = result.get("consum_apte_model_base", pd.Series(False, index=result.index)).map(_is_true).loc[index]
        if "companyia_normalitzada" in result and service in {"Aigua", "Electricitat", "Gas"}:
            if not consolidated_aptitude:
                consolidated_reason = result.at[index, "motiu_exclusio_model"] if "motiu_exclusio_model" in result else "aptitud_fisica_consolidada_no_apta"
                reasons.append(str(consolidated_reason or "aptitud_fisica_consolidada_no_apta"))
            elif not valid_usage:
                reasons.append("magnitud_fisica_normalitzada_absent_o_invalida")
        physical_ok.append(not reasons)
        physical_reasons.append("; ".join(reasons))

        amount_value = _finite(amount.loc[index])
        e_reasons = []
        if amount_value is None: e_reasons.append("import_total_absent_o_invalid")
        if duplicate.loc[index]: e_reasons.append("duplicat_exclos_conservat")
        economic_ok.append(amount_value is not None and not duplicate.loc[index])
        economic_reasons.append("; ".join(e_reasons))

        availability = _date(result.at[index, "data_disponibilitat"]) if "data_disponibilitat" in result else None
        if availability is not None:
            temporal_states.append("disponibilitat_acreditada")
            temporal_reasons.append("")
        elif "data_emissio" in result and _date(result.at[index, "data_emissio"]) is not None:
            temporal_states.append("aproximable_per_emissio")
            temporal_reasons.append("data_emissio_no_confirma_disponibilitat")
        else:
            temporal_states.append("desconeguda")
            temporal_reasons.append("sense_data_disponibilitat_ni_emissio")

    result["aptitud_fisica"] = physical_ok
    result["motiu_aptitud_fisica"] = physical_reasons
    result["aptitud_economica"] = economic_ok
    result["motiu_aptitud_economica"] = economic_reasons
    result["aptitud_temporal"] = temporal_states
    result["motiu_aptitud_temporal"] = temporal_reasons
    return result


def diagnosticar_cobertura_explicativa(base_df: pd.DataFrame | None) -> pd.DataFrame:
    """Cobertura de camps per servei; els recomptes absents no són zeros imputats."""
    if not isinstance(base_df, pd.DataFrame) or base_df.empty:
        return pd.DataFrame(columns=["servei", "documents", "consum_present", "periode_complet",
                                     "components_present", "import_total_present", "data_emissio_present",
                                     "data_carrec_present", "disponibilitat_present", "aptitud_fisica",
                                     "aptitud_economica"])
    rows = []
    fields = ("consum", "data_inici", "data_fi", "import_total", "data_emissio", "data_carrec",
              "data_disponibilitat")
    for service, group in base_df.groupby("servei_normalitzat", dropna=False):
        component_fields = COMPONENTS_ECONOMICS.get(str(service), ())
        present = group[list(component_fields)].notna().any(axis=1).sum() if component_fields and set(component_fields) <= set(group.columns) else 0
        def count(field):
            return int(group[field].notna().sum()) if field in group else None
        def nonblank_count(field):
            if field not in group:
                return 0
            values = group[field]
            return int(values.notna().sum() if pd.api.types.is_numeric_dtype(values) or pd.api.types.is_datetime64_any_dtype(values)
                       else (values.astype("string").str.strip().ne("") & values.notna()).sum())
        identifier_any = pd.Series(False, index=group.index)
        for field in ("factura_id", "fitxer_id"):
            if field in group:
                identifier_any |= group[field].astype("string").str.strip().notna() & group[field].astype("string").str.strip().ne("")
        rows.append({
            "servei": service, "documents": len(group),
            "identificador_documental_present": int(identifier_any.sum()),
            "numero_factura_present": nonblank_count("numero_factura"),
            "hash_present": nonblank_count("hash_pdf"),
            "consum_present": count("consum"),
            "consum_m3_normalitzat_present": count("consum_m3_normalitzat"),
            "consum_kwh_normalitzat_present": count("consum_kwh_normalitzat"),
            "periode_complet": int((group["data_inici"].notna() & group["data_fi"].notna()).sum()) if {"data_inici", "data_fi"} <= set(group.columns) else 0,
            "components_present": int(present), "import_total_present": count("import_total"),
            "data_emissio_present": count("data_emissio"), "data_carrec_present": count("data_carrec"),
            "data_carrec_prevista_present": count("data_carrec_prevista"),
            "disponibilitat_present": count("data_disponibilitat"),
            "pagament_real_present": count("data_pagament_real"),
            "aptitud_fisica": int(group["aptitud_fisica"].sum()),
            "aptitud_economica": int(group["aptitud_economica"].sum()),
        })
    return pd.DataFrame(rows)


def reconstruir_components_factura(base_df: pd.DataFrame | None) -> pd.DataFrame:
    """Reconstrueix només components explícitament presents; absències no són zero.

    Un subtotal d'electricitat és deliberadament ``parcial`` perquè el parser
    no exposa aquí tots els conceptes tributaris ni altres càrrecs. Per al gas
    no hi ha components econòmics estructurats en l'esquema actual.
    """
    columns = ["factura_id", "fitxer_id", "numero_factura", "servei", "import_total_documental",
               "components_disponibles", "components_absents", "import_reconstruit_parcial",
               "diferencia_documental_menys_reconstruccio", "estat_reconstruccio", "motiu"]
    if not isinstance(base_df, pd.DataFrame) or base_df.empty:
        return pd.DataFrame(columns=columns)
    rows = []
    for _, row in base_df.iterrows():
        service = row.get("servei_normalitzat", _service(row.get("servei")))
        components = COMPONENTS_ECONOMICS.get(service, ())
        available, missing, values = [], [], []
        for field in components:
            value = _finite(row.get(field))
            if value is None:
                missing.append(field)
            else:
                available.append(field)
                values.append(value)
        total = _finite(row.get("import_total"))
        subtotal = sum(values) if values else None
        fully_specified = bool(components) and not missing
        state = "completa" if fully_specified else "parcial" if available else "no_disponible"
        if service == "Electricitat" and available:
            state = "parcial"  # el contracte del parser no cobreix tots els components de factura
        reason = "" if state == "completa" else (
            "components absents: " + ", ".join(missing) if available else
            "no hi ha components econòmics estructurats per aquest servei"
        )
        rows.append({
            "factura_id": row.get("factura_id"), "fitxer_id": row.get("fitxer_id"),
            "numero_factura": row.get("numero_factura"), "servei": service,
            "import_total_documental": total,
            "components_disponibles": ", ".join(available),
            "components_absents": ", ".join(missing),
            "import_reconstruit_parcial": subtotal,
            "diferencia_documental_menys_reconstruccio": total - subtotal if total is not None and subtotal is not None else None,
            "estat_reconstruccio": state, "motiu": reason,
        })
    return pd.DataFrame(rows, columns=columns)


def construir_mostra_entrenament_explicativa(
    base_df: pd.DataFrame | None, *, data_origen,
    politica_disponibilitat: str = "acreditada",
    camps_requerits: tuple[str, ...] = ("servei", "data_inici", "data_fi", "consum", "import_total"),
    camps_numerics: tuple[str, ...] = ("consum", "import_total"),
) -> dict[str, pd.DataFrame]:
    """Construeix una mostra reproducible i auditada des d'un origen explícit.

    Cada política és independent: ``acreditada`` només consulta
    ``data_disponibilitat``; ``emissio_aproximada`` només consulta
    ``data_emissio``. No hi ha fallback per fila. També exclou períodes que no
    havien acabat a l'origen, dates d'emissió futures, documents exclosos,
    regularitzacions i qualsevol camp requerit absent/no vàlid.

    Retorna ``detall`` (totes les files amb motius), ``mostra`` (només files
    aptes i només les columnes declarades més identificadors/auditoria) i
    ``diagnostic_periode`` (aptitud agregada per servei i mes final del període).
    """
    if politica_disponibilitat not in POLITIQUES_DISPONIBILITAT:
        raise ValueError(f"politica_disponibilitat ha de ser una de {POLITIQUES_DISPONIBILITAT}")
    origin = _date(data_origen)
    if origin is None:
        raise ValueError("data_origen absent o invàlida")
    if not isinstance(camps_requerits, (tuple, list)) or not camps_requerits:
        raise ValueError("camps_requerits ha de declarar almenys un camp")
    if not isinstance(base_df, pd.DataFrame):
        base_df = pd.DataFrame()
    detail = base_df.copy(deep=True).reset_index(drop=True)
    for field in ("data_inici", "data_fi", "data_emissio", "data_disponibilitat"):
        if field in detail:
            detail[f"_{field}_parsed"] = pd.to_datetime(detail[field], errors="coerce")
        else:
            detail[f"_{field}_parsed"] = pd.Series(pd.NaT, index=detail.index, dtype="datetime64[ns]")
    if "servei_normalitzat" not in detail:
        detail["servei_normalitzat"] = detail.get("servei", pd.Series(index=detail.index, dtype="object")).map(_service)
    availability_field = "_data_disponibilitat_parsed" if politica_disponibilitat == "acreditada" else "_data_emissio_parsed"
    detail["politica_disponibilitat"] = politica_disponibilitat
    detail["data_disponibilitat_model"] = detail[availability_field]
    detail["data_origen_model"] = origin
    kind = detail.get("tipus_factura_normalitzat", detail.get("tipus_factura", pd.Series("", index=detail.index)))
    kind = kind.astype("string").str.strip().str.casefold()
    duplicate = detail.get("duplicat_exclos", pd.Series(False, index=detail.index)).map(_is_true)
    amount = pd.to_numeric(detail.get("import_total", pd.Series(index=detail.index, dtype="object")), errors="coerce")
    consumption = pd.to_numeric(detail.get("consum", pd.Series(index=detail.index, dtype="object")), errors="coerce")
    applicable_reasons: list[str] = []
    for idx, row in detail.iterrows():
        reasons: list[str] = []
        available = row[availability_field]
        if pd.isna(available):
            reasons.append(f"disponibilitat_{politica_disponibilitat}_absent")
        elif available > origin:
            reasons.append("disponible_despres_de_l_origen")
        start, end = row["_data_inici_parsed"], row["_data_fi_parsed"]
        if pd.isna(start) or pd.isna(end):
            reasons.append("periode_absent_o_invalid")
        elif end < start:
            reasons.append("periode_invertit")
        elif end > origin:
            reasons.append("periode_no_finalitzat_a_l_origen")
        emission = row["_data_emissio_parsed"]
        if pd.notna(emission) and emission > origin:
            reasons.append("factura_emesa_despres_de_l_origen")
        if duplicate.loc[idx]:
            reasons.append("duplicat_exclos")
        kind_value = kind.loc[idx]
        if not isinstance(kind_value, str) or kind_value not in _ORDINARY:
            reasons.append("naturalesa_no_ordinaria_o_no_identificada")
        raw_cause = row.get("causa_ajust_documental", "")
        cause = "" if pd.isna(raw_cause) else str(raw_cause).casefold()
        if "regularitz" in cause or "regulariz" in cause or "abon" in cause:
            reasons.append("causa_documental_no_recurrent")
        for field in camps_requerits:
            if field not in detail.columns or pd.isna(row.get(field)):
                reasons.append(f"camp_requerit_absent:{field}")
                continue
            if field in camps_numerics and _finite(row.get(field)) is None:
                reasons.append(f"camp_numeric_invalid:{field}")
        if "consum" in camps_requerits and _finite(consumption.loc[idx]) is not None and float(consumption.loc[idx]) < 0:
            reasons.append("consum_negatiu_no_recurrent")
        if "import_total" in camps_requerits and _finite(amount.loc[idx]) is None:
            reasons.append("import_total_no_finit")
        applicable_reasons.append("; ".join(dict.fromkeys(reasons)))
    detail["apte_entrenament"] = [not bool(reason) for reason in applicable_reasons]
    detail["motiu_no_apte_entrenament"] = applicable_reasons
    if "_data_fi_parsed" in detail:
        detail["periode_fi_mes"] = detail["_data_fi_parsed"].dt.to_period("M").astype("string")
    id_fields = [field for field in ("factura_id", "fitxer_id", "hash_pdf", "numero_factura") if field in detail]
    explanatory_fields = [
        # Preserveix el contracte físic original per als adaptadors que
        # reutilitzen normalitzacio.construir_consums_df() després del tall
        # temporal. Sense aquests camps, la mostra as-of perd la companyia,
        # les lectures i els flags de validació necessaris per reconstruir
        # l'històric mensual amb les mateixes regles consolidades.
        "companyia", "companyia_normalitzada", "lectures", "lectures_aigua",
        "lectures_electricitat", "periode_valid", "fase_ocupacio",
        "duplicat_exclos",
        "tipus_lectura", "tipus_lectura_normalitzat", "qualitat_consum",
        "consum_apte_model_base_original", "consum_valid", "unitat_consum", "consum",
        "companyia_normalitzada", "consum_model_normalitzat", "unitat_consum_model",
        "consum_m3_normalitzat", "consum_kwh_normalitzat", "consum_p1_kwh",
        "consum_p2_kwh", "consum_p3_kwh", "p123_complets", "p123_consistent",
        "consum_apte_model_base", "motiu_exclusio_model", "aptitud_fisica",
        "motiu_aptitud_fisica", "data_registre_economic_observada", "data_emissio", "data_disponibilitat",
        "import_registre_economic_observat",
        "data_carrec_prevista", "tipus_factura", "tipus_factura_normalitzat",
        "classificacio_document", "causa_ajust_documental",
        "import_quota_servei_aigua", "import_consum_variable_aigua",
        "consum_m3_detall_subministrament", *COMPONENTS_ECONOMICS.get("Aigua", ()),
    ]
    audit_fields = ["servei_normalitzat", "politica_disponibilitat", "data_disponibilitat_model",
                    "data_origen_model", "apte_entrenament", "motiu_no_apte_entrenament", "periode_fi_mes"]
    selected_fields = list(dict.fromkeys([field for field in camps_requerits if field in detail] + id_fields + audit_fields + [field for field in explanatory_fields if field in detail]))
    sample = detail.loc[detail["apte_entrenament"], selected_fields].copy().reset_index(drop=True)
    if detail.empty:
        period_summary = pd.DataFrame(columns=["servei", "periode_fi_mes", "documents", "aptes", "no_aptes", "motius_no_apte"])
    else:
        detail["_motiu_agrupat"] = detail["motiu_no_apte_entrenament"].replace("", "apte")
        period_summary = detail.groupby(["servei_normalitzat", "periode_fi_mes"], dropna=False).agg(
            documents=("apte_entrenament", "size"),
            aptes=("apte_entrenament", "sum"),
            motius_no_apte=("_motiu_agrupat", lambda s: "; ".join(sorted(set(v for v in s if v != "apte")))),
        ).reset_index().rename(columns={"servei_normalitzat": "servei"})
        period_summary["no_aptes"] = period_summary["documents"] - period_summary["aptes"]
        period_summary = period_summary[["servei", "periode_fi_mes", "documents", "aptes", "no_aptes", "motius_no_apte"]]
    detail = detail.drop(columns=[c for c in detail if c.startswith("_")], errors="ignore")
    return {"detall": detail, "mostra": sample, "diagnostic_periode": period_summary}


def diagnosticar_policies_disponibilitat(
    base_df: pd.DataFrame | None, *, data_origen,
    camps_requerits: tuple[str, ...] = ("servei", "data_inici", "data_fi", "consum", "import_total"),
    camps_numerics: tuple[str, ...] = ("consum", "import_total"),
) -> dict[str, pd.DataFrame]:
    """Compara polítiques acreditada i emissió sense barrejar-ne les files."""
    results = [construir_mostra_entrenament_explicativa(
        base_df, data_origen=data_origen, politica_disponibilitat=policy,
        camps_requerits=camps_requerits, camps_numerics=camps_numerics,
    ) for policy in POLITIQUES_DISPONIBILITAT]
    detail = pd.concat([r["detall"] for r in results], ignore_index=True)
    summary = pd.concat([r["diagnostic_periode"].assign(politica_disponibilitat=policy)
                         for policy, r in zip(POLITIQUES_DISPONIBILITAT, results)], ignore_index=True)
    return {"detall": detail, "diagnostic_periode": summary}


def preveure_cost_efectiu_unitari(
    base_df: pd.DataFrame | None, *, servei: str, consum_previst: float | None,
    data_origen, minim_factures: int = 3,
    politica_disponibilitat: str = "acreditada",
) -> dict[str, Any]:
    """Candidat empíric i provisional: consum previst × mediana import/consum.

    No estima tarifa contractual. ``acreditada`` i ``emissio_aproximada`` són
    polítiques independents, etiquetades a la sortida i sense fallback per fila.
    """
    unavailable = {"estat": "no_disponible", "prediccio_eur": None, "servei": servei,
                   "model": "mediana_cost_efectiu_unitari_empiric",
                   "politica_disponibilitat": politica_disponibilitat, "limitacions": []}
    if politica_disponibilitat not in POLITIQUES_DISPONIBILITAT:
        raise ValueError(f"politica_disponibilitat ha de ser una de {POLITIQUES_DISPONIBILITAT}")
    if _finite(consum_previst) is None or float(consum_previst) < 0:
        unavailable["limitacions"].append("consum_previst absent o invàlid")
        return unavailable
    if isinstance(minim_factures, bool) or not isinstance(minim_factures, int) or minim_factures < 1:
        raise ValueError("minim_factures ha de ser enter positiu")
    if not isinstance(base_df, pd.DataFrame) or base_df.empty:
        unavailable["limitacions"].append("històric explicatiu buit")
        return unavailable
    origin = _date(data_origen)
    if origin is None:
        unavailable["limitacions"].append("data d'origen absent o invàlida")
        return unavailable
    audited = construir_mostra_entrenament_explicativa(
        base_df, data_origen=origin, politica_disponibilitat=politica_disponibilitat,
    )
    all_detail = audited["detall"]
    if "servei_normalitzat" in all_detail:
        detail_service = all_detail[all_detail["servei_normalitzat"].map(_service).eq(_service(servei))]
    else:
        detail_service = all_detail
    df = audited["mostra"]
    if "servei_normalitzat" in df:
        df = df[df["servei_normalitzat"].map(_service).eq(_service(servei))].copy()
    available = pd.to_datetime(df.get("data_disponibilitat_model", pd.Series(pd.NaT, index=df.index)), errors="coerce")
    consumption = pd.to_numeric(df.get("consum", pd.Series(index=df.index, dtype="object")), errors="coerce")
    amounts = pd.to_numeric(df.get("import_total", pd.Series(index=df.index, dtype="object")), errors="coerce")
    mask = consumption.gt(0) & amounts.ge(0) & consumption.notna() & amounts.notna()
    rates = (amounts[mask] / consumption[mask]).replace([float("inf"), -float("inf")], pd.NA).dropna()
    if len(rates) < minim_factures:
        unavailable.update({"observacions_entrenament": int(len(rates)),
                            "documents_servei": int(len(detail_service)),
                            "documents_exclosos": int((~detail_service["apte_entrenament"]).sum()) if "apte_entrenament" in detail_service else 0,
                            "data_max_disponible": available.max() if len(available) else None})
        unavailable["limitacions"].append(f"calen {minim_factures} factures ordinàries disponibles; n={len(rates)}")
        if politica_disponibilitat == "emissio_aproximada":
            unavailable["limitacions"].append("la data d'emissió és només una aproximació de disponibilitat")
        return unavailable
    estimate = float(consum_previst) * float(rates.median())
    return {
        "estat": "candidat_provisional", "prediccio_eur": estimate, "servei": _service(servei),
        "politica_disponibilitat": politica_disponibilitat,
        "model": "mediana_cost_efectiu_unitari_empiric", "import_efectiu_unitari_eur_per_unitat": float(rates.median()),
        "unitat_consum": df.get("unitat_consum", pd.Series([None])).dropna().iloc[0] if df.get("unitat_consum", pd.Series(dtype="object")).notna().any() else None,
        "observacions_entrenament": int(len(rates)), "mostra_factures": df.get("numero_factura", pd.Series(dtype="object")).tolist(),
        "data_max_disponible": available.max(), "procedencia_temporal": politica_disponibilitat,
        "limitacions": ["ràtio empírica d'import total/consum; no és tarifa contractual",
                        "no separa termes fixos, impostos, trams ni regularitzacions",
                        "classificació i duplicats s'han de recalcular des de snapshots per origen"],
    }


def preveure_components_factura(
    base_df: pd.DataFrame | None, *, servei: str, data_origen,
    politica_disponibilitat: str = "acreditada",
    especificacions: tuple[dict[str, Any], ...] = (),
    consum_previst: float | None = None, dies_prevists: float | None = None,
    components_prevists: dict[str, float] | None = None, minim_observacions: int = 3,
) -> pd.DataFrame:
    """Estima components separats amb especificacions aportades explícitament.

    Modes per component: ``fix_per_factura``, ``per_dia``, ``per_consum`` i
    ``factor_sobre_component``. Taxes i altres factors només es calculen quan
    ``camp_base`` és explícit i disponible a cada factura. No hi ha mappings
    tarifaris predeterminats ni imputació de components.
    """
    columns = ["servei", "component", "mode", "estat", "prediccio_eur",
               "factor_empiric", "observacions_entrenament", "politica_disponibilitat",
               "limitacio"]
    if not isinstance(minim_observacions, int) or isinstance(minim_observacions, bool) or minim_observacions < 1:
        raise ValueError("minim_observacions ha de ser enter positiu")
    if not isinstance(especificacions, (tuple, list)):
        raise ValueError("especificacions ha de ser una seqüència de diccionaris")
    if not especificacions:
        return pd.DataFrame(columns=columns)
    common = construir_mostra_entrenament_explicativa(
        base_df, data_origen=data_origen, politica_disponibilitat=politica_disponibilitat,
        camps_requerits=("servei", "data_inici", "data_fi"), camps_numerics=(),
    )["detall"]
    common = common[common.get("servei_normalitzat", pd.Series(index=common.index, dtype="object")).map(_service).eq(_service(servei))].copy()
    rows = []
    for spec in especificacions:
        name, amount_field, mode = spec.get("component"), spec.get("camp_import"), spec.get("mode")
        if not name or not amount_field or mode not in {"fix_per_factura", "per_dia", "per_consum", "factor_sobre_component"}:
            raise ValueError("Especificació invàlida; cal component, camp_import i mode admès")
        required = [amount_field]
        base_field = spec.get("camp_base") if mode == "factor_sobre_component" else None
        if base_field:
            required.append(base_field)
        work = common[common["apte_entrenament"]].copy()
        for field in required:
            if field not in work:
                work[field] = pd.NA
        amount_series = pd.to_numeric(work[amount_field], errors="coerce")
        valid = amount_series.map(lambda value: _finite(value) is not None)
        ratio = amount_series.astype(float)
        if mode in {"per_dia", "per_consum"}:
            driver_field = "_period_days" if mode == "per_dia" else "consum"
            if mode == "per_dia":
                starts = pd.to_datetime(work["data_inici"], errors="coerce")
                ends = pd.to_datetime(work["data_fi"], errors="coerce")
                driver = (ends - starts).dt.days + 1
            else:
                driver = pd.to_numeric(work.get("consum", pd.Series(index=work.index, dtype="object")), errors="coerce")
            valid &= driver.notna() & driver.gt(0)
            ratio = amount_series / driver
        elif mode == "factor_sobre_component":
            if not base_field:
                raise ValueError("factor_sobre_component requereix camp_base explícit")
            base_values = pd.to_numeric(work[base_field], errors="coerce")
            valid &= base_values.notna() & base_values.ne(0)
            ratio = amount_series / base_values
        ratios = ratio.loc[valid].replace([float("inf"), -float("inf")], pd.NA).dropna()
        factor = float(ratios.median()) if len(ratios) >= minim_observacions else None
        target = None
        if factor is not None:
            if mode == "fix_per_factura":
                target = factor
            elif mode == "per_dia":
                target = factor * _finite(dies_prevists) if _finite(dies_prevists) is not None else None
            elif mode == "per_consum":
                target = factor * _finite(consum_previst) if _finite(consum_previst) is not None else None
            else:
                base_target = _finite((components_prevists or {}).get(base_field))
                target = factor * base_target if base_target is not None else None
        state = "candidat_empiric" if target is not None else "no_disponible"
        limitation = "factor empíric provisional, no condició contractual" if target is not None else "mostra insuficient o variable futura absent"
        rows.append({"servei": _service(servei), "component": name, "mode": mode, "estat": state,
                     "prediccio_eur": target, "factor_empiric": factor,
                     "observacions_entrenament": int(len(ratios)),
                     "politica_disponibilitat": politica_disponibilitat,
                     "limitacio": limitation})
    return pd.DataFrame(rows, columns=columns)


def preparar_mostra_components_model_explicatiu(
    components_df: pd.DataFrame | None, *, servei: str, data_origen,
    politica_disponibilitat: str = "acreditada",
) -> dict[str, pd.DataFrame]:
    """Construeix una mostra as-of de línies monetàries explícites.

    Només inclou components monetaris (mai totals/subtotals, tarifes unitàries
    o quantitats), factures ordinàries, no duplicades i identificades. La
    funció és un contracte preparatori; l'absència d'una línia no és zero.
    """
    required = {"document_id", "servei", "naturalesa_documental", "causa_documental",
                "data_emissio", "data_disponibilitat", "duplicat_exclos", "rol_valor",
                "valor_numeric", "estat_extraccio", "incloure_en_reconstruccio",
                "component", "grup_agregacio", "nivell_agregacio"}
    if not isinstance(components_df, pd.DataFrame):
        detail = pd.DataFrame(columns=sorted(required) + ["apte_entrenament", "motiu_no_apte"])
        return {"detall": detail, "mostra": detail.copy()}
    if politica_disponibilitat not in POLITIQUES_DISPONIBILITAT:
        raise ValueError(f"politica_disponibilitat ha de ser una de {POLITIQUES_DISPONIBILITAT}")
    origin = _date(data_origen)
    if origin is None:
        raise ValueError("data_origen absent o invàlida")
    detail = components_df.copy(deep=True).reset_index(drop=True)
    for field in required - set(detail.columns):
        detail[field] = pd.NA
    detail = detail[detail["servei"].map(_service).eq(_service(servei))].copy()
    availability_field = "data_disponibilitat" if politica_disponibilitat == "acreditada" else "data_emissio"
    availability = pd.to_datetime(detail[availability_field], errors="coerce")
    amount = pd.to_numeric(detail["valor_numeric"], errors="coerce")
    reasons = []
    for _, row in detail.iterrows():
        why = []
        if pd.isna(row.get("document_id")) or not str(row.get("document_id")).strip():
            why.append("identificador_documental_absent")
        if _is_true(row.get("duplicat_exclos")):
            why.append("duplicat_exclos")
        nature_raw = row.get("naturalesa_documental")
        nature = "" if pd.isna(nature_raw) else str(nature_raw).casefold()
        if nature not in _ORDINARY:
            why.append("naturalesa_no_ordinaria_o_no_identificada")
        cause_raw = row.get("causa_documental")
        cause = "" if pd.isna(cause_raw) else str(cause_raw).casefold()
        if "regularitz" in cause or "regulariz" in cause:
            why.append("regularitzacio_no_recurrent")
        if pd.isna(availability.loc[row.name]):
            why.append(f"disponibilitat_{politica_disponibilitat}_absent")
        elif availability.loc[row.name] > origin:
            why.append("disponible_despres_de_l_origen")
        if row.get("rol_valor") != "component" or not _is_true(row.get("incloure_en_reconstruccio")):
            why.append("valor_no_es_component_monetari_incloible")
        if row.get("estat_extraccio") != "extret" or _finite(amount.loc[row.name]) is None:
            why.append("component_no_extret_o_import_no_finit")
        reasons.append("; ".join(dict.fromkeys(why)))
    detail["motiu_no_apte"] = reasons
    # En un mateix document i grup, el desglossament per tarifa preval sobre
    # el terme agregat per no sumar dues representacions del mateix import.
    component_rows = detail[detail["rol_valor"].eq("component") & detail["nivell_agregacio"].eq("subcomponent")]
    superseded = set(zip(component_rows["document_id"], component_rows["grup_agregacio"]))
    for idx, row in detail.loc[detail["nivell_agregacio"].eq("agregat")].iterrows():
        if (row.get("document_id"), row.get("grup_agregacio")) in superseded:
            detail.at[idx, "motiu_no_apte"] = (str(detail.at[idx, "motiu_no_apte"]) + "; agregat_substituit_per_desglossament").strip("; ")
    detail["apte_entrenament"] = detail["motiu_no_apte"].eq("")
    return {"detall": detail, "mostra": detail.loc[detail["apte_entrenament"]].copy().reset_index(drop=True)}


def preveure_candidat_components_documentals(
    components_df: pd.DataFrame | None, *, servei: str, data_origen,
    components_requerits: tuple[str, ...], politica_disponibilitat: str = "acreditada",
    minim_documents: int = 3,
) -> dict[str, Any]:
    """Mediana empírica per components, pendent si falta cap línia requerida.

    No infereix tarifes contractuals ni suma totals/subtotals. La llista de
    components requerits és explícita i l'import total només surt si tots
    disposen del mínim d'observacions documentals.
    """
    if not components_requerits:
        raise ValueError("components_requerits ha de ser explícit i no buit")
    if isinstance(minim_documents, bool) or not isinstance(minim_documents, int) or minim_documents < 1:
        raise ValueError("minim_documents ha de ser enter positiu")
    sample = preparar_mostra_components_model_explicatiu(
        components_df, servei=servei, data_origen=data_origen,
        politica_disponibilitat=politica_disponibilitat,
    )["mostra"]
    results = []
    for component in components_requerits:
        rows = sample.loc[sample.get("component", pd.Series(index=sample.index, dtype="object")).eq(component)].copy()
        if not rows.empty:
            rows["valor_numeric"] = pd.to_numeric(rows["valor_numeric"], errors="coerce")
            per_document = rows.groupby("document_id", dropna=False)["valor_numeric"].sum(min_count=1).dropna()
        else:
            per_document = pd.Series(dtype="float64")
        prediction = float(per_document.median()) if len(per_document) >= minim_documents else None
        results.append({"servei": _service(servei), "component": component,
                        "prediccio_eur": prediction, "observacions_entrenament": int(len(per_document)),
                        "estat": "candidat_empiric" if prediction is not None else "pendent_mostra_insuficient"})
    detail = pd.DataFrame(results)
    complete = detail["prediccio_eur"].notna().all()
    return {"servei": _service(servei), "estat_prediccio": "candidat_empiric" if complete else "pendent",
            "complet": bool(complete),
            "import_total_estimat_eur": float(detail["prediccio_eur"].sum()) if complete else None,
            "components": detail, "mostra_entrenament": sample}


def preveure_candidat_aigua_components(
    training_df: pd.DataFrame, *, moviments_entrenament: pd.DataFrame,
    data_origen, mes_objectiu, horitzo_meses: int,
    politica_disponibilitat: str = "acreditada",
    calendar_training_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Primer candidat mensual complet d'aigua, empíric i amb calendari traçable.

    Reutilitza el calendari documental, el predictor de consum i els estimadors
    de components existents. Només presenta un total quan es poden estimar
    tots els components de les factures previstes; les absències no són zero.
    """
    target = _date(mes_objectiu)
    origin = _date(data_origen)
    result: dict[str, Any] = {
        "servei": "Aigua", "model": "aigua_components_medianes_empiriques",
        "politica_disponibilitat": politica_disponibilitat,
        "mes_pagament_previst": target.to_period("M").to_timestamp() if target is not None else pd.NaT,
        "import_factura_estimat_eur": None, "import_pagament_previst_eur": None,
        "consum_previst": None, "estat_prediccio": "no_disponible",
        "complet": False, "motiu_no_disponibilitat": "mostra_o_data_insuficient",
        "factures_previstes": 0,
        "procedencia_calendari": "correspondencies_per_origen_no_confirmades",
        "diagnostic_calendari": pd.DataFrame(), "calendari_previst": pd.DataFrame(),
        "traçabilitat_periodes": pd.DataFrame(),
    }
    if origin is None or target is None or not isinstance(training_df, pd.DataFrame) or training_df.empty:
        return result
    if politica_disponibilitat not in POLITIQUES_DISPONIBILITAT:
        raise ValueError(f"politica_disponibilitat ha de ser una de {POLITIQUES_DISPONIBILITAT}")
    if horitzo_meses < 1:
        raise ValueError("horitzo_meses ha de ser positiu")
    training = training_df.copy(deep=True)
    if "servei_normalitzat" in training:
        training = training[training["servei_normalitzat"].map(_service).eq("Aigua")]
    else:
        training = training[training.get("servei", pd.Series(index=training.index, dtype="object")).map(_service).eq("Aigua")]
    if "aptitud_fisica" in training:
        training = training[training["aptitud_fisica"].map(_is_true)]
    if "duplicat_exclos" in training:
        training = training[~training["duplicat_exclos"].map(_is_true)]
    total_values = pd.to_numeric(training.get("import_total", pd.Series(index=training.index, dtype="object")), errors="coerce")
    negative_total_documents = int(total_values.lt(0).sum())
    training = training[total_values.notna() & total_values.ge(0)].copy()
    result["documents_import_negatiu_exclosos"] = negative_total_documents
    if len(training) < 3:
        result["motiu_no_disponibilitat"] = "menys_de_tres_factures_fisiques_aptes_imports_no_negatius"
        return result

    matched = training.loc[
        pd.to_datetime(training.get("data_registre_economic_observada", pd.Series(pd.NaT, index=training.index)), errors="coerce").notna()
    ].copy()
    matched_totals = pd.to_numeric(matched.get("import_total", pd.Series(index=matched.index, dtype="object")), errors="coerce")
    matched_registers = pd.to_numeric(matched.get("import_registre_economic_observat", pd.Series(index=matched.index, dtype="object")), errors="coerce")
    ratio_mask = matched_totals.notna() & matched_totals.ne(0) & matched_registers.notna()
    ratios = (matched_registers[ratio_mask] / matched_totals[ratio_mask]).replace([float("inf"), -float("inf")], pd.NA).dropna()
    payment_ratio = float(ratios.median()) if len(ratios) >= 3 else None
    correspondencies = pd.DataFrame({
        "servei": pd.Series(["Aigua"] * len(matched), index=matched.index, dtype="object"),
        "data_emissio": pd.to_datetime(matched.get("data_emissio", pd.Series(pd.NaT, index=matched.index)), errors="coerce"),
        "data_registre_economic": pd.to_datetime(matched.get("data_registre_economic_observada", pd.Series(pd.NaT, index=matched.index)), errors="coerce"),
    })
    from calendari_explicatiu import agregar_consum_previst_per_periode, construir_calendari_futur_factures
    calendar_source = calendar_training_df if isinstance(calendar_training_df, pd.DataFrame) else training
    calendar = construir_calendari_futur_factures(
        calendar_source, servei="Aigua", data_origen=origin,
        horitzo_meses=horitzo_meses, politica_disponibilitat=politica_disponibilitat,
        correspondencies_df=correspondencies,
    )
    schedule = calendar["calendari"].copy()
    result["diagnostic_calendari"] = calendar["diagnostic"].copy(deep=True)
    result["calendari_previst"] = schedule.copy(deep=True)
    if schedule.empty or schedule["mes_registre_economic_probable"].isna().all():
        result["motiu_no_disponibilitat"] = "calendari_registre_sense_evidencia_suficient"
        return result
    if payment_ratio is None or not math.isfinite(payment_ratio):
        result["motiu_no_disponibilitat"] = "menys_de_tres_parelles_per_estimar_la_proporcio_de_registre"
        return result

    # Una factura amb data probable de registre passada no es trasllada a un
    # mes futur ni ha de bloquejar tots els leads futurs. En canvi, si no hi ha
    # cap data de registre estimable, no podem situar-la i mantenim el candidat
    # absent per no declarar un zero estructural.
    unresolved_without_register_date = schedule[
        schedule["estat_calendari"].eq("possible_pendent_no_confirmat")
        & pd.to_datetime(schedule["data_registre_economic_probable"], errors="coerce").isna()
    ]
    if not unresolved_without_register_date.empty:
        result["motiu_no_disponibilitat"] = "possible_factura_pendent_amb_registre_no_observable_a_l_origen"
        return result

    target_month_key = target.to_period("M").strftime("%Y-%m")
    future_rows = schedule.loc[
        schedule["mes_registre_economic_probable"].astype("string").eq(target_month_key)
    ].copy()
    if future_rows.empty:
        result["traçabilitat_periodes"] = pd.DataFrame([{
            "servei": "Aigua", "data_origen": origin, "horitzo_meses": horitzo_meses,
            "periode_facturacio_inici_previst": pd.NaT,
            "periode_facturacio_fi_previst": pd.NaT,
            "consum_previst": None, "components_requerits": "",
            "components_estimats": "", "import_factura_estimat_eur": None,
            "import_registre_estimat_eur": 0.0,
            "origen_import_estimat": "cap_factura_projectada",
            "mes_registre_economic_probable": target_month_key,
            "estat_import": "zero_estructural", "estat_prediccio": "no_pagament_previst_per_calendari",
            "motiu_no_disponibilitat": "", "pagament_confirmat": False,
        }])
        result.update({"import_pagament_previst_eur": 0.0, "estat_prediccio": "no_pagament_previst_per_calendari",
                       "complet": True, "motiu_no_disponibilitat": "",
                       "factor_registre_observat": payment_ratio,
                       "diagnostic_calendari": calendar["diagnostic"]})
        return result

    # Projecta consum m³ amb el predictor consolidat de consum; aquesta sèrie
    # només explica la part variable i no s'interpreta com una tarifa.
    # Un període que travessa l'origen pot començar en un mes anterior a
    # l'origen. Cal estimar també aquest mes amb l'històric disponible fins a
    # l'origen; començar al mes d'origen deixava el període incomplet i
    # eliminava l'import del primer lead.
    projected_starts = pd.to_datetime(
        future_rows["periode_facturacio_inici_previst"], errors="coerce"
    ).dropna()
    first_projected_month = (
        projected_starts.min().to_period("M").to_timestamp()
        if not projected_starts.empty else origin.to_period("M").to_timestamp()
    )
    projected_months = pd.date_range(first_projected_month,
                                     target.to_period("M").to_timestamp(), freq="MS")
    projected = []
    try:
        from normalitzacio import construir_historic_consum_df
        from prediccio_consum import construir_base_prediccio_consum, preveure_consum_mensual
        history_input = training.copy(deep=True)
        if "numero_factura" not in history_input:
            history_input["numero_factura"] = pd.NA
        historic = construir_historic_consum_df(history_input)
        base_consum = construir_base_prediccio_consum(historic)
        for month in projected_months:
            forecast = preveure_consum_mensual(base_consum, month, data_origen=origin)
            water = forecast[forecast.get("servei", pd.Series(index=forecast.index, dtype="object")).map(_service).eq("Aigua")]
            value = _finite(water.iloc[0].get("prediccio_recent")) if not water.empty else None
            projected.append({"mes_objectiu": month, "prediccio_recent": value})
    except (KeyError, ValueError, TypeError):
        projected = []
    projected_df = pd.DataFrame(projected)

    has_detailed_supply = (
        {"import_quota_servei_aigua", "import_consum_variable_aigua", "consum_m3_detall_subministrament"}.issubset(training.columns)
        and training[["import_quota_servei_aigua", "import_consum_variable_aigua", "consum_m3_detall_subministrament"]].apply(pd.to_numeric, errors="coerce").notna().all(axis=1).sum() >= 3
    )
    specs: list[dict[str, str]] = []
    if has_detailed_supply:
        specs.extend([
            {"component": "quota_servei", "camp_import": "import_quota_servei_aigua", "mode": "fix_per_factura"},
            {"component": "subministrament_variable", "camp_import": "import_consum_variable_aigua", "mode": "per_consum"},
        ])
    else:
        specs.append({"component": "subministrament_total", "camp_import": "import_subministrament_aigua", "mode": "fix_per_factura"})
    for field in ("import_canon_aigua", "import_iva_aigua", "import_clavegueram", "import_residus", "import_tmtr"):
        specs.append({"component": field, "camp_import": field, "mode": "fix_per_factura"})

    estimates = []
    trace_rows = []
    for _, invoice in future_rows.iterrows():
        trace = {
            "servei": "Aigua", "data_origen": origin, "horitzo_meses": horitzo_meses,
            "periode_facturacio_inici_previst": invoice.get("periode_facturacio_inici_previst"),
            "periode_facturacio_fi_previst": invoice.get("periode_facturacio_fi_previst"),
            "mes_registre_economic_probable": invoice.get("mes_registre_economic_probable"),
            "consum_previst": None, "components_requerits": "; ".join(spec["component"] for spec in specs),
            "components_estimats": "", "import_factura_estimat_eur": None,
            "import_registre_estimat_eur": None,
            "origen_import_estimat": "projeccio_components", "estat_import": "absent",
            "estat_prediccio": "no_disponible", "motiu_no_disponibilitat": "",
            "pagament_confirmat": False,
        }
        if invoice.get("estat_calendari") == "possible_pendent_no_confirmat":
            known_amount = _finite(invoice.get("import_factura_estimat_eur"))
            if known_amount is None:
                trace["motiu_no_disponibilitat"] = "possible_factura_pendent_amb_import_invalid"
                trace_rows.append(trace)
                result.update({"motiu_no_disponibilitat": "possible_factura_pendent_amb_import_invalid"})
                return result
            estimates.append({"import": known_amount, "consum": None})
            trace.update({"import_factura_estimat_eur": known_amount,
                          "import_registre_estimat_eur": known_amount * payment_ratio,
                          "origen_import_estimat": "import_documental_conegut",
                          "estat_import": "import_documental_conegut",
                          "estat_prediccio": "possible_pendent_no_confirmat"})
            trace_rows.append(trace)
            continue
        start, end = invoice["periode_facturacio_inici_previst"], invoice["periode_facturacio_fi_previst"]
        consumption = agregar_consum_previst_per_periode(projected_df, start, end) if not projected_df.empty else {"consum_previst": None}
        variable_consumption = _finite(consumption.get("consum_previst"))
        components = preveure_components_factura(
            training, servei="Aigua", data_origen=origin,
            politica_disponibilitat=politica_disponibilitat,
            especificacions=tuple(specs), consum_previst=variable_consumption,
            minim_observacions=3,
        )
        extracted_components = []
        if isinstance(components, pd.DataFrame) and not components.empty:
            for _, component_row in components.iterrows():
                value = _finite(component_row.get("prediccio_eur"))
                if value is not None:
                    extracted_components.append(f"{component_row.get('component')}={value:.6g} EUR")
        trace.update({"consum_previst": variable_consumption,
                      "components_estimats": "; ".join(extracted_components)})
        if components.empty or not components["prediccio_eur"].map(lambda v: _finite(v) is not None).all():
            trace["motiu_no_disponibilitat"] = "un_o_mes_components_sense_estimacio"
            trace_rows.append(trace)
            result["traçabilitat_periodes"] = pd.DataFrame(trace_rows)
            result.update({"estat_prediccio": "import_parcial", "complet": False,
                           "motiu_no_disponibilitat": "un_o_mes_components_sense_estimacio",
                           "diagnostic_components": components,
                           "diagnostic_calendari": calendar["diagnostic"]})
            return result
        invoice_estimate = float(components["prediccio_eur"].sum())
        estimates.append({"import": invoice_estimate, "consum": variable_consumption})
        trace.update({"import_factura_estimat_eur": invoice_estimate,
                      "import_registre_estimat_eur": invoice_estimate * payment_ratio,
                      "estat_import": "import_projectat_complet",
                      "estat_prediccio": "projectada"})
        trace_rows.append(trace)
    invoice_total = sum(item["import"] for item in estimates)
    if not math.isfinite(invoice_total):
        result["motiu_no_disponibilitat"] = "total_no_finit"
        return result
    result.update({
        "import_factura_estimat_eur": invoice_total,
        "import_pagament_previst_eur": invoice_total * payment_ratio,
        "factor_registre_observat": payment_ratio,
        "consum_previst": sum(item["consum"] for item in estimates) if all(item["consum"] is not None for item in estimates) else None,
        "estat_prediccio": "completa", "complet": True,
        "motiu_no_disponibilitat": "", "factures_previstes": len(estimates),
        "diagnostic_components": components,
        "diagnostic_calendari": calendar["diagnostic"],
        "calendari_previst": schedule.copy(deep=True),
        "traçabilitat_periodes": pd.DataFrame(trace_rows),
    })
    return result


def convertir_estimacions_en_pagaments(prediccions_df: pd.DataFrame | None) -> pd.DataFrame:
    """Assigna previsió al mes de càrrec previst sense repartir-la ni confirmar pagament."""
    columns = ["servei", "mes_consum_objectiu", "import_factura_estimat_eur", "data_carrec_prevista",
               "mes_sortida_prevista", "estat_calendari", "pagament_confirmat"]
    if not isinstance(prediccions_df, pd.DataFrame) or prediccions_df.empty:
        return pd.DataFrame(columns=columns)
    result = prediccions_df.copy(deep=True)
    charge = pd.to_datetime(result.get("data_carrec_prevista", pd.Series(pd.NaT, index=result.index)), errors="coerce")
    result["mes_sortida_prevista"] = charge.dt.to_period("M").astype("string")
    result.loc[charge.isna(), "mes_sortida_prevista"] = pd.NA
    result["estat_calendari"] = charge.notna().map({True: "mes_previst_no_confirmat", False: "calendari_incert"})
    result["pagament_confirmat"] = False
    for field in columns:
        if field not in result:
            result[field] = pd.NA
    return result[columns]


def normalitzar_condicions_wifi(condicions_df: pd.DataFrame | None) -> pd.DataFrame:
    """Valida un esquema de contracte WiFi sense inventar condicions.

    Cada canvi futur ha de venir com a fila independent amb import, vigència i
    procedència aportats explícitament. No s'infereixen venciments ni promocions.
    """
    columns = ["import_mensual_eur", "data_inici", "data_fi", "canvi_futur_conegut", "procedencia", "estat"]
    if not isinstance(condicions_df, pd.DataFrame) or condicions_df.empty:
        return pd.DataFrame(columns=columns)
    result = condicions_df.copy(deep=True)
    for column in columns[:-1]:
        if column not in result:
            result[column] = pd.NA
    result["import_mensual_eur"] = pd.to_numeric(result["import_mensual_eur"], errors="coerce")
    result["data_inici"] = pd.to_datetime(result["data_inici"], errors="coerce")
    result["data_fi"] = pd.to_datetime(result["data_fi"], errors="coerce")
    end_before_start = result["data_fi"].notna() & result["data_inici"].notna() & result["data_fi"].lt(result["data_inici"])
    has_evidence = result["import_mensual_eur"].notna() & result["procedencia"].notna() & result["procedencia"].astype("string").str.strip().ne("")
    result["estat"] = "incomplet"
    result.loc[has_evidence & ~end_before_start, "estat"] = "informat_amb_procedencia"
    result.loc[end_before_start, "estat"] = "revisar_dates"
    return result[columns]


def comparar_prediccions_aparellades(
    candidat_df: pd.DataFrame, baseline_df: pd.DataFrame,
    *, claus=("servei", "data_origen", "mes_objectiu", "horitzo_meses"),
) -> dict[str, pd.DataFrame]:
    """Compara exactament les claus compartides; rebutja claus duplicades."""
    required = set(claus)
    for name, frame in (("candidat", candidat_df), ("baseline", baseline_df)):
        needed = required | {"import_real_eur", "prediccio_eur"}
        if not isinstance(frame, pd.DataFrame) or not needed.issubset(frame.columns):
            raise ValueError(f"{name} no conté totes les claus i imports necessaris")
        if frame.duplicated(list(claus)).any():
            raise ValueError(f"{name} conté més d'una fila per clau d'aparellament")
    left = candidat_df.rename(columns={"import_real_eur": "real_candidat_eur", "prediccio_eur": "prediccio_candidat_eur"})
    right = baseline_df.rename(columns={"import_real_eur": "real_baseline_eur", "prediccio_eur": "prediccio_baseline_eur"})
    paired = left.merge(right, on=list(claus), how="inner", validate="one_to_one")
    for column in ("real_candidat_eur", "real_baseline_eur", "prediccio_candidat_eur", "prediccio_baseline_eur"):
        paired[column] = pd.to_numeric(paired[column], errors="coerce")
    paired = paired.dropna(subset=["real_candidat_eur", "real_baseline_eur", "prediccio_candidat_eur", "prediccio_baseline_eur"])
    if not paired.empty and not (pd.to_numeric(paired["real_candidat_eur"], errors="coerce").eq(pd.to_numeric(paired["real_baseline_eur"], errors="coerce"))).all():
        raise ValueError("Els imports reals no coincideixen entre les mostres aparellades")
    paired["error_candidat_eur"] = paired["prediccio_candidat_eur"] - paired["real_candidat_eur"]
    paired["error_baseline_eur"] = paired["prediccio_baseline_eur"] - paired["real_baseline_eur"]
    def metric(pred, real):
        error = pred - real
        denominator = real.abs().sum()
        return pd.Series({"casos_aparellats": len(error), "mae_eur": error.abs().mean(),
                          "rmse_eur": (error.pow(2).mean()) ** 0.5, "biaix_eur": error.mean(),
                          "wape_pct": 100 * error.abs().sum() / denominator if denominator else pd.NA})
    union_keys = pd.concat([candidat_df[list(claus)], baseline_df[list(claus)]]).drop_duplicates()
    union_count = len(union_keys)
    summary = pd.DataFrame([
        {"model": "candidat", "casos_disponibles": len(candidat_df),
         "cobertura_sobre_unio": len(candidat_df) / union_count if union_count else pd.NA,
         **metric(paired.get("prediccio_candidat_eur", pd.Series(dtype=float)), paired.get("real_candidat_eur", pd.Series(dtype=float))).to_dict()},
        {"model": "baseline", "casos_disponibles": len(baseline_df),
         "cobertura_sobre_unio": len(baseline_df) / union_count if union_count else pd.NA,
         **metric(paired.get("prediccio_baseline_eur", pd.Series(dtype=float)), paired.get("real_baseline_eur", pd.Series(dtype=float))).to_dict()},
    ])
    return {"aparellades": paired, "resum": summary}
