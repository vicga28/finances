"""Capa experimental de predicció explicativa d'electricitat i gas.

Les funcions són pures i locals. No llegeixen fitxers, serveis ni secrets.
Els candidats requereixen drivers, unitats, règim i paràmetres declarats; cap
absència documental o física no es converteix en zero.
"""
from __future__ import annotations

import inspect
from io import BytesIO
import math
from typing import Any, Callable
from zipfile import BadZipFile, ZipFile

import pandas as pd


DATA_LIMIT = pd.Timestamp("2026-02-28")
POLICIES = ("acreditada", "emissio_aproximada")
_ORDINARY = {"ordinaria", "ordinari", "factura_ordinaria"}
_TAX_PERCENTAGES = {
    "impost_electric": "percentatge_impost_electric",
    "iva": "percentatge_iva",
}
_PHYSICAL_FIELDS = (
    "companyia_normalitzada", "servei", "data_inici", "data_fi",
    "consum_model_normalitzat", "unitat_consum_model", "consum_kwh_normalitzat",
    "consum_m3_normalitzat", "consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh",
    "consum_apte_model_base", "aptitud_fisica", "fase_ocupacio", "periode_valid",
)


def _finite(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _truth(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None or pd.isna(value):
        return False
    return str(value).strip().casefold() in {"true", "1", "sí", "si", "yes"}


def _normal(value: Any) -> str:
    return "" if value is None or pd.isna(value) else str(value).strip().casefold()


def _date(value: Any) -> pd.Timestamp | None:
    try:
        result = pd.to_datetime(value, errors="coerce")
    except (TypeError, ValueError, OverflowError):
        return None
    return None if pd.isna(result) else pd.Timestamp(result)


def _document_key(row: pd.Series | dict[str, Any]) -> tuple[str, str] | None:
    for field in ("hash_pdf", "document_id", "factura_id", "fitxer_id"):
        value = row.get(field)
        token = _normal(value)
        if token:
            return field, token
    return None


def carregar_components_mas09_zip(source: bytes | bytearray) -> pd.DataFrame:
    """Llegeix només el CSV estructurat MAS-09 d'un ZIP local d'auditoria.

    El ZIP es manté en memòria; no s'extreu cap fitxer. Rebutja entrades
    excessivament grans i mai no intenta llegir text PDF.
    """
    if not isinstance(source, (bytes, bytearray)):
        raise TypeError("source ha de ser bytes d'un ZIP estructurat local")
    try:
        with ZipFile(BytesIO(bytes(source))) as archive:
            entries = [item for item in archive.infolist()
                       if item.filename.rsplit("/", 1)[-1].startswith("MAS-09_")
                       and item.filename.casefold().endswith(".csv")]
            if len(entries) != 1:
                raise ValueError("El ZIP ha de contenir exactament un CSV MAS-09")
            entry = entries[0]
            if entry.file_size > 50_000_000:
                raise ValueError("El CSV MAS-09 supera el límit local de lectura")
            raw = archive.read(entry)
    except BadZipFile as exc:
        raise ValueError("El fitxer seleccionat no és un ZIP vàlid") from exc
    frame = pd.read_csv(BytesIO(raw), encoding="utf-8-sig")
    required = {"document_id", "servei", "component", "naturalesa_documental"}
    if not required.issubset(frame.columns):
        raise ValueError(f"El CSV MAS-09 no conté l'esquema estructurat requerit: {sorted(required - set(frame.columns))}")
    return frame


def vincular_components_amb_consums_fisics(
    components_df: pd.DataFrame | None,
    consums_df: pd.DataFrame | None,
) -> dict[str, pd.DataFrame]:
    """Enllaça components i consum normalitzat amb claus documentals unívoques.

    Es prioritza ``hash_pdf`` i després un identificador amb el mateix nom als
    dos DataFrames. No hi ha cap emparellament per import, data o proximitat.
    Les files de components poden ser múltiples per document; la font física
    ha de tenir exactament una fila per clau.
    """
    components = components_df.copy(deep=True) if isinstance(components_df, pd.DataFrame) else pd.DataFrame()
    physical = consums_df.copy(deep=True) if isinstance(consums_df, pd.DataFrame) else pd.DataFrame()
    if components.empty:
        return {"components": components, "auditoria": pd.DataFrame(columns=["document_id", "clau_enllac", "estat_enllac", "aptitud_consum_fisic"])}
    candidate_fields = ("hash_pdf", "document_id", "factura_id", "fitxer_id")
    key_field = next((field for field in candidate_fields if field in components and field in physical), None)
    if not key_field:
        components["estat_enllac_fisic"] = "no_hi_ha_clau_documental_compartida"
        components["aptitud_consum_fisic_enllac"] = False
        return {"components": components, "auditoria": pd.DataFrame([{
            "document_id": pd.NA, "clau_enllac": pd.NA,
            "estat_enllac": "no_hi_ha_clau_documental_compartida", "aptitud_consum_fisic": False,
        }])}

    def keymap(frame):
        counts: dict[str, int] = {}
        rows: dict[str, dict[str, Any]] = {}
        for _, row in frame.iterrows():
            token = _normal(row.get(key_field))
            if not token:
                continue
            counts[token] = counts.get(token, 0) + 1
            rows[token] = row.to_dict()
        return counts, rows

    physical_counts, physical_rows = keymap(physical)
    component_document_counts: dict[str, set[str]] = {}
    for _, row in components.iterrows():
        token = _normal(row.get(key_field))
        doc_id = _normal(row.get("document_id", row.get("factura_id", token)))
        if token:
            component_document_counts.setdefault(token, set()).add(doc_id)
    enriched = components.copy(deep=True).reset_index(drop=True)
    audit_rows: list[dict[str, Any]] = []
    physical_fields = [field for field in _PHYSICAL_FIELDS if field in physical.columns]
    for column in physical_fields:
        enriched[f"consum_enllac_{column}"] = pd.NA
    enriched["estat_enllac_fisic"] = "no_enllac"
    enriched["aptitud_consum_fisic_enllac"] = False
    groups = enriched.groupby(key_field, dropna=True, sort=False) if key_field in enriched else []
    for raw_key, group in groups:
        token = _normal(raw_key)
        doc_id = group.get("document_id", pd.Series(dtype="object")).dropna().astype(str)
        doc_label = doc_id.iloc[0] if not doc_id.empty else token
        if len(component_document_counts.get(token, set())) != 1:
            state = "clau_components_no_univoca"
        elif physical_counts.get(token, 0) == 0:
            state = "no_trobat_consum_fisic"
        elif physical_counts[token] != 1:
            state = "consum_fisic_ambigu"
        else:
            p = physical_rows[token]
            services = {_normal(v) for v in group.get("servei", pd.Series(dtype="object")).dropna()}
            physical_service = _normal(p.get("servei"))
            companies = {_normal(v) for v in group.get("companyia", pd.Series(dtype="object")).dropna()}
            physical_company = _normal(p.get("companyia_normalitzada", p.get("companyia")))
            if services and physical_service and services != {physical_service}:
                state = "servei_incompatible"
            elif companies and physical_company and companies != {physical_company}:
                state = "companyia_incompatible"
            elif any(_truth(value) for value in group.get("duplicat_exclos", pd.Series(False, index=group.index))):
                state = "document_exclos_duplicat"
            elif _truth(p.get("duplicat_exclos")):
                state = "consum_fisic_exclos_duplicat"
            else:
                period_start = _date(p.get("data_inici"))
                period_end = _date(p.get("data_fi"))
                valid_period = (period_start is not None and period_end is not None
                                and period_end >= period_start)
                if "periode_valid" in p and not _truth(p.get("periode_valid")):
                    valid_period = False
                unit = _normal(p.get("unitat_consum_model"))
                if not unit:
                    has_kwh = _finite(p.get("consum_kwh_normalitzat")) is not None
                    has_m3 = _finite(p.get("consum_m3_normalitzat")) is not None
                    unit = "kwh" if has_kwh and not has_m3 else "m3" if has_m3 and not has_kwh else ""
                measure = p.get("consum_model_normalitzat")
                if _finite(measure) is None:
                    measure = p.get("consum_kwh_normalitzat") if unit == "kwh" else p.get("consum_m3_normalitzat") if unit == "m3" else None
                valid_measure = unit in {"kwh", "m3"} and _finite(measure) is not None and _finite(measure) >= 0
                # El contracte específic del model és prioritari; un camp
                # genèric d'aptitud no pot anul·lar explícitament un False.
                physical_ok = (
                    _truth(p.get("consum_apte_model_base"))
                    if "consum_apte_model_base" in p
                    else _truth(p.get("aptitud_fisica"))
                )
                if not valid_period:
                    state = "periode_fisic_invalid"
                elif not valid_measure:
                    state = "unitat_o_consum_fisic_no_interpretable"
                elif not physical_ok:
                    state = "enllac_documental_sense_consum_apte"
                else:
                    state = "enllac_univoc_i_consum_apte"
                for idx in group.index:
                    for field in physical_fields:
                        enriched.at[idx, f"consum_enllac_{field}"] = p.get(field, pd.NA)
                    enriched.at[idx, "estat_enllac_fisic"] = state
                    enriched.at[idx, "aptitud_consum_fisic_enllac"] = state == "enllac_univoc_i_consum_apte"
        if state != "enllac_univoc_i_consum_apte":
            enriched.loc[group.index, "estat_enllac_fisic"] = state
        audit_rows.append({"document_id": doc_label, "clau_enllac": token,
                           "camp_clau": key_field, "estat_enllac": state,
                           "aptitud_consum_fisic": state == "enllac_univoc_i_consum_apte"})
    missing_key = enriched[key_field].isna() if key_field in enriched else pd.Series(True, index=enriched.index)
    if missing_key.any():
        enriched.loc[missing_key, "estat_enllac_fisic"] = "identificador_estable_absent"
        audit_rows.extend({"document_id": row.get("document_id"), "clau_enllac": pd.NA,
                           "camp_clau": key_field, "estat_enllac": "identificador_estable_absent",
                           "aptitud_consum_fisic": False}
                          for _, row in enriched.loc[missing_key].drop_duplicates("document_id").iterrows())
    return {"components": enriched, "auditoria": pd.DataFrame(audit_rows)}


def projectar_parametres_fiscals_per_tram(components_df: pd.DataFrame | None) -> pd.DataFrame:
    """Reconstrueix base, percentatge i quota només dins document+tram+impost."""
    columns = ["document_id", "hash_pdf", "servei", "companyia", "tram_id", "component_fiscal",
               "base_imposable_eur", "percentatge", "quota_eur", "estat_parametres",
               "procedencia_base", "procedencia_percentatge", "procedencia_quota"]
    if not isinstance(components_df, pd.DataFrame) or components_df.empty:
        return pd.DataFrame(columns=columns)
    frame = components_df.copy(deep=True)
    for field in ("document_id", "tram_id", "component", "valor_numeric"):
        if field not in frame:
            frame[field] = pd.NA
    rows = []
    key_fields = [field for field in ("document_id", "hash_pdf", "tram_id") if field in frame]
    charges = frame[frame["component"].isin(_TAX_PERCENTAGES)].copy()
    for keys, group in charges.groupby(key_fields, dropna=False, sort=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        identity = dict(zip(key_fields, keys))
        tax_names = group["component"].dropna().astype(str).unique()
        for tax in tax_names:
            charge_rows = group.loc[group["component"].eq(tax)]
            percent_field = _TAX_PERCENTAGES[tax]
            scoped = frame
            for key, value in identity.items():
                if pd.isna(value):
                    scoped = scoped.loc[scoped[key].isna()]
                else:
                    scoped = scoped.loc[scoped[key].eq(value)]
            base_values = scoped.loc[scoped["component"].eq("base_imposable")]
            rate_values = scoped.loc[scoped["component"].eq(percent_field)]
            quote_values = pd.to_numeric(charge_rows.get("valor_numeric"), errors="coerce").dropna()
            if quote_values.empty and "import_calculat_eur" in charge_rows:
                quote_values = pd.to_numeric(charge_rows["import_calculat_eur"], errors="coerce").dropna()
            def unique_value(values):
                numbers = pd.to_numeric(values, errors="coerce").dropna()
                unique = numbers.drop_duplicates()
                return (float(unique.iloc[0]) if len(unique) == 1 else None,
                        bool(len(unique) > 1))
            base, base_ambiguous = unique_value(base_values.get("valor_numeric", pd.Series(dtype=float)))
            rate, rate_ambiguous = unique_value(rate_values.get("valor_numeric", pd.Series(dtype=float)))
            quote, quote_ambiguous = unique_value(quote_values)
            if pd.isna(identity.get("tram_id")):
                state = "tram_absent_no_enllac_fiscal"
            elif base_ambiguous or rate_ambiguous or quote_ambiguous:
                state = "ambiguu_mes_d_un_valor_per_rol"
            elif base is not None and rate is not None and quote is not None:
                state = "complet_per_tram"
            else:
                state = "parametres_fiscals_parcials"
            first = charge_rows.iloc[0]
            rows.append({**{field: first.get(field) for field in ("document_id", "hash_pdf", "servei", "companyia")},
                         "tram_id": identity.get("tram_id"), "component_fiscal": tax,
                         "base_imposable_eur": base, "percentatge": rate, "quota_eur": quote,
                         "estat_parametres": state,
                         "procedencia_base": "; ".join(base_values.get("procedencia_extraccio", pd.Series(dtype="object")).dropna().astype(str).unique()),
                         "procedencia_percentatge": "; ".join(rate_values.get("procedencia_extraccio", pd.Series(dtype="object")).dropna().astype(str).unique()),
                         "procedencia_quota": "; ".join(charge_rows.get("procedencia_extraccio", pd.Series(dtype="object")).dropna().astype(str).unique())})
    return pd.DataFrame(rows, columns=columns)


def preparar_mostra_components_asof(
    components_df: pd.DataFrame | None, *, servei: str, data_origen,
    politica_disponibilitat: str = "acreditada", regim_tarifari: str | None = None,
    companyia: str | None = None, fi_desenvolupament=DATA_LIMIT,
) -> dict[str, pd.DataFrame]:
    """Filtra components ordinaris coneguts a l'origen, sense proxy implícit."""
    if politica_disponibilitat not in POLICIES:
        raise ValueError(f"politica_disponibilitat ha de ser una de {POLICIES}")
    origin, development_end = _date(data_origen), _date(fi_desenvolupament)
    if origin is None or development_end is None:
        raise ValueError("data_origen i fi_desenvolupament han de ser dates vàlides")
    source = components_df.copy(deep=True).reset_index(drop=True) if isinstance(components_df, pd.DataFrame) else pd.DataFrame()
    required = ("document_id", "servei", "naturalesa_documental", "causa_documental", "data_emissio",
                "duplicat_exclos", "component", "valor_numeric", "estat_extraccio")
    for field in required:
        if field not in source:
            source[field] = pd.NA
    origin_field = "data_disponibilitat" if politica_disponibilitat == "acreditada" else "data_emissio"
    if origin_field not in source:
        source[origin_field] = pd.NaT
    source["_issue"] = pd.to_datetime(source["data_emissio"], errors="coerce")
    source["_available"] = pd.to_datetime(source[origin_field], errors="coerce")
    source["_amount"] = pd.to_numeric(source["valor_numeric"], errors="coerce")
    source["servei_sollicitat"] = str(servei).strip()
    reasons = []
    keep_service = source["servei"].map(_normal).eq(_normal(servei))
    for idx, row in source.iterrows():
        why = []
        if not keep_service.loc[idx]: why.append("servei_incompatible")
        if not _normal(row.get("document_id")) and not _normal(row.get("hash_pdf")): why.append("identificador_documental_absent")
        if _truth(row.get("duplicat_exclos")): why.append("duplicat_exclos")
        nature = _normal(row.get("naturalesa_documental"))
        if nature not in _ORDINARY: why.append("naturalesa_no_ordinaria_o_no_identificada")
        cause = _normal(row.get("causa_documental"))
        if any(term in cause for term in ("regularitz", "regulariz", "abon", "rectific", "credit", "crèdit")):
            why.append("causa_documental_no_recurrent")
        issue = row["_issue"]
        if pd.isna(issue): why.append("data_emissio_absent")
        elif issue > origin: why.append("factura_emesa_despres_de_l_origen")
        elif issue > development_end: why.append("fora_tall_desenvolupament")
        available = row["_available"]
        if pd.isna(available): why.append(f"disponibilitat_{politica_disponibilitat}_absent")
        elif available > origin: why.append("disponible_despres_de_l_origen")
        if row.get("estat_extraccio") != "extret" or _finite(row.get("_amount")) is None:
            # Rates/quantities can be valid even when valor_numeric is absent;
            # those rows remain available to tariff estimation if the unit rate is finite.
            if _finite(row.get("preu_unitari")) is None and _finite(row.get("quantitat")) is None:
                why.append("valor_component_absent_o_invalid")
        if regim_tarifari is not None and _normal(row.get("regim_tarifari")) != _normal(regim_tarifari):
            why.append("regim_tarifari_incompatible")
        if companyia is not None and _normal(row.get("companyia")) != _normal(companyia):
            why.append("companyia_incompatible")
        reasons.append("; ".join(dict.fromkeys(why)))
    source["motiu_no_apte_asof"] = reasons
    source["apte_asof"] = source["motiu_no_apte_asof"].eq("")
    source.drop(columns=["_issue", "_available", "_amount"], inplace=True)
    return {"detall": source, "mostra": source.loc[source["apte_asof"]].copy().reset_index(drop=True)}


def seleccionar_components_per_documents(
    components_df: pd.DataFrame | None, training_df: pd.DataFrame | None,
) -> pd.DataFrame:
    """Retorna components només per hashes unívocs de la mostra as-of."""
    if not isinstance(components_df, pd.DataFrame) or not isinstance(training_df, pd.DataFrame):
        return pd.DataFrame()
    common = next((field for field in ("hash_pdf", "document_id", "factura_id", "fitxer_id")
                   if field in components_df and field in training_df), None)
    if not common:
        return components_df.iloc[0:0].copy()
    def unique_values(frame):
        values = frame[common].dropna().map(_normal)
        counts = values.value_counts()
        return set(counts.loc[counts.eq(1)].index)
    allowed = unique_values(training_df)
    allowed &= unique_values(components_df.drop_duplicates(subset=["document_id"] if "document_id" in components_df else [common]))
    return components_df.loc[components_df[common].map(_normal).isin(allowed)].copy(deep=True).reset_index(drop=True)


def _unit_token(value: Any) -> str:
    token = _normal(value).replace("€", "eur").replace(" ", "").replace("²", "2").replace("³", "3")
    return token.replace("euros", "eur").replace("euro", "eur").replace("kw", "kw").replace("kwh", "kwh")


def _rate_observations(rows: pd.DataFrame, component: str, unit: str) -> pd.DataFrame:
    if rows.empty:
        return pd.DataFrame(columns=["document_id", "rate"])
    part = rows.loc[rows["component"].astype("string").eq(component)].copy()
    if part.empty:
        return pd.DataFrame(columns=["document_id", "rate"])
    part["_unit"] = part.get("unitat_preu", pd.Series(index=part.index, dtype="object")).map(_unit_token)
    required_unit = _unit_token(unit)
    part = part.loc[part["_unit"].eq(required_unit)]
    part["_rate"] = pd.to_numeric(part.get("preu_unitari"), errors="coerce")
    # Una ràtio efectiva només s'accepta dins la mateixa línia/tram si el valor
    # i la quantitat comparteixen unitat documental i la quantitat és positiva.
    absent = part["_rate"].isna()
    amount = pd.to_numeric(part.get("import_calculat_eur", part.get("valor_numeric")), errors="coerce")
    quantity = pd.to_numeric(part.get("quantitat"), errors="coerce")
    derivable = absent & amount.notna() & quantity.gt(0) & part.get("unitat_quantitat", pd.Series(index=part.index, dtype="object")).map(_unit_token).eq(required_unit.split("/", 1)[-1])
    part.loc[derivable, "_rate"] = amount.loc[derivable] / quantity.loc[derivable]
    part = part.loc[pd.to_numeric(part["_rate"], errors="coerce").map(_finite).notna()]
    keys = [field for field in ("document_id", "tram_id") if field in part]
    if not keys:
        return pd.DataFrame(columns=["document_id", "rate"])
    result = []
    for document_id, document_rows in part.groupby("document_id", dropna=True, sort=False):
        # Si una mateixa etiqueta/component té trams amb tarifes diferents,
        # no hi ha base per assignar la quantitat futura a cada tram. No es
        # redueixen aquests preus a una mediana que esborri les diferències.
        rates = pd.to_numeric(document_rows["_rate"], errors="coerce").dropna().drop_duplicates()
        divisor_values = document_rows.get(
            "divisor_temporal", pd.Series(index=document_rows.index, dtype="float64")
        )
        divisors = pd.to_numeric(divisor_values, errors="coerce").dropna().unique()
        if len(rates) == 1 and len(divisors) <= 1:
            result.append({"document_id": document_id, "rate": float(rates.iloc[0]),
                           "tram_id": document_rows.iloc[0].get("tram_id"),
                           "divisor_temporal": float(divisors[0]) if len(divisors) == 1 else None})
    return pd.DataFrame(result)


def preveure_candidat_components_energia_gas(
    components_df: pd.DataFrame | None, *, servei: str, data_origen,
    politica_disponibilitat: str = "acreditada", regim_tarifari: str | None = None,
    components_requerits: tuple[str, ...], quantitats_previstes: dict[str, float] | None = None,
    unitats_previstes: dict[str, str] | None = None,
    unitats_quantitat_previstes: dict[str, str] | None = None,
    dies_prevists: float | None = None,
    potencia_kw: float | None = None, bases_fiscals_previstes: dict[str, float] | None = None,
    minim_documents: int = 3, fallback_baseline_eur: float | None = None,
    companyia: str | None = None,
) -> dict[str, Any]:
    """Estima costos documentals amb ràtios explícites, unitats exactes i estats.

    Els trams es mantenen independents per component+tram. Fiscalitat usa la
    base i el percentatge associats al mateix impost i tram. El total només es
    publica quan tots els components requerits són estimables.
    """
    service = str(servei).strip()
    if service not in {"Electricitat", "Gas"}:
        raise ValueError("El candidat només admet Electricitat o Gas")
    if not components_requerits:
        raise ValueError("components_requerits ha de ser explícit i no buit")
    if isinstance(minim_documents, bool) or not isinstance(minim_documents, int) or minim_documents < 1:
        raise ValueError("minim_documents ha de ser enter positiu")
    origin = _date(data_origen)
    if origin is None:
        raise ValueError("data_origen invàlida")
    quantitats_previstes = quantitats_previstes or {}
    unitats_previstes = unitats_previstes or {}
    unitats_quantitat_previstes = unitats_quantitat_previstes or {}
    bases_fiscals_previstes = bases_fiscals_previstes or {}
    audit = preparar_mostra_components_asof(
        components_df, servei=service, data_origen=origin,
        politica_disponibilitat=politica_disponibilitat, regim_tarifari=regim_tarifari,
        companyia=companyia,
    )
    eligible = audit["mostra"]
    tax_projection = projectar_parametres_fiscals_per_tram(eligible)
    rows = []
    for component in components_requerits:
        trace = {"servei": service, "component": component, "regim_tarifari": regim_tarifari,
                 "prediccio_eur": None, "unitat": None, "observacions_entrenament": 0,
                 "procedencia_parametre": None, "estat_component": "no_disponible", "motiu": "parametres_absents_o_insuficients"}
        if component in _TAX_PERCENTAGES:
            tax = tax_projection.loc[tax_projection["component_fiscal"].eq(component)
                                     & tax_projection["estat_parametres"].eq("complet_per_tram")]
            rates_by_document = []
            ambiguous_tax_documents = 0
            if not tax.empty:
                for _, document_taxes in tax.groupby("document_id", dropna=True, sort=False):
                    document_rates = pd.to_numeric(document_taxes["percentatge"], errors="coerce").dropna().drop_duplicates()
                    if len(document_rates) == 1:
                        rates_by_document.append(float(document_rates.iloc[0]))
                    elif len(document_rates) > 1:
                        # Si un document aporta tipus diferents segons el tram,
                        # manca la distribució futura necessària per aplicar-los.
                        ambiguous_tax_documents += 1
            rates = pd.Series(rates_by_document, dtype="float64")
            trace["observacions_entrenament"] = int(rates.size)
            trace["documents_fiscals_amb_trams_ambigus"] = ambiguous_tax_documents
            base = _finite(bases_fiscals_previstes.get(component))
            if len(rates) >= minim_documents and base is not None:
                trace.update({"prediccio_eur": base * float(rates.median()) / 100,
                              "unitat": "EUR", "observacions_entrenament": int(rates.size),
                              "procedencia_parametre": "mediana_percentatge_asof_per_document_i_tram",
                              "estat_component": "estimacio_empirica_asof", "motiu": ""})
            else:
                trace["motiu"] = (
                    "base_fiscal_prevista_absent" if base is None else
                    "trams_fiscals_amb_tipus_diferents_sense_distribucio_futura" if ambiguous_tax_documents else
                    "percentatge_fiscal_amb_mostra_insuficient"
                )
                trace["documents_fiscals_amb_trams_ambigus"] = ambiguous_tax_documents
            rows.append(trace)
            continue

        expected_unit = unitats_previstes.get(component)
        quantity = _finite(quantitats_previstes.get(component))
        unit_token = _unit_token(expected_unit) if expected_unit else ""
        part = eligible.loc[eligible["component"].astype("string").eq(component)].copy()
        rates = _rate_observations(eligible, component, expected_unit) if expected_unit else pd.DataFrame()
        daily_units = {"eur/dia", "eur/day"}
        power_units = {"eur/kw/dia", "eur/kw/day", "eur/kw/any", "eur/kw/ano", "eur/kw/year"}
        requires_quantity = unit_token not in daily_units | power_units
        quantity_unit = _unit_token(unitats_quantitat_previstes.get(component))
        quantity_unit_ok = (not requires_quantity) or (
            bool(quantity_unit) and quantity_unit == unit_token.split("/", 1)[1]
        )
        power_kw_driver = _finite(potencia_kw)
        if power_kw_driver is None and quantity is not None and quantity_unit == "kw":
            power_kw_driver = quantity
        driver_available = (
            (_finite(dies_prevists) is not None and power_kw_driver is not None)
            if unit_token in power_units else
            _finite(dies_prevists) is not None if unit_token in daily_units else
            quantity is not None and quantity_unit_ok
        )
        if expected_unit and len(rates) >= minim_documents and driver_available:
            rate_values = pd.to_numeric(rates["rate"], errors="coerce").dropna()
            rate = float(rate_values.median()) if len(rate_values) >= minim_documents else None
            if rate is not None:
                amount = None
                if unit_token in {"eur/kw/dia", "eur/kw/day", "eur/kw/dia."}:
                    days = _finite(dies_prevists)
                    kw = power_kw_driver
                    amount = rate * kw * days if days is not None and kw is not None else None
                elif unit_token in {"eur/kw/any", "eur/kw/ano", "eur/kw/year"}:
                    days = _finite(dies_prevists)
                    kw = power_kw_driver
                    divisor_series = pd.to_numeric(rates.get("divisor_temporal"), errors="coerce")
                    divisors = divisor_series.dropna().unique()
                    divisor = float(divisors[0]) if (
                        divisor_series.notna().all() and len(divisors) == 1 and divisors[0] > 0
                    ) else None
                    amount = rate * kw * days / divisor if days is not None and kw is not None and divisor is not None else None
                elif unit_token in {"eur/dia", "eur/day"}:
                    days = _finite(dies_prevists)
                    amount = rate * days if days is not None else None
                elif unit_token.startswith("eur/") and quantity_unit_ok:
                    amount = rate * quantity
                if amount is not None and math.isfinite(amount):
                    trace.update({"prediccio_eur": amount, "unitat": "EUR", "observacions_entrenament": int(len(rate_values)),
                                  "procedencia_parametre": "tarifa_documental_asof_o_efectiva_derivada_univocament",
                                  "estat_component": "estimacio_empirica_asof", "motiu": ""})
                else:
                    trace["motiu"] = "driver_o_unitat_incompatible_o_divisor_anual_absent"
            else:
                trace["motiu"] = "tarifa_amb_mostra_insuficient"
        elif not expected_unit:
            trace["motiu"] = "unitat_preu_prevista_absent"
        elif unit_token in daily_units and _finite(dies_prevists) is None:
            trace["motiu"] = "dies_futurs_absents"
        elif unit_token in power_units and (_finite(dies_prevists) is None or power_kw_driver is None):
            trace["motiu"] = "potencia_o_dies_futurs_absents"
        elif requires_quantity and quantity is None:
            trace["motiu"] = "quantitat_futura_absent"
        elif requires_quantity and not quantity_unit:
            trace["motiu"] = "unitat_quantitat_futura_absent"
        elif requires_quantity and not quantity_unit_ok:
            trace["motiu"] = "unitat_quantitat_futura_incompatible"
        else:
            trace["motiu"] = "tarifa_compatible_amb_mostra_insuficient"
        rows.append(trace)

    components = pd.DataFrame(rows)
    available = components["prediccio_eur"].map(_finite).notna()
    complete = bool(available.all()) and not components.empty
    predicted_total = float(pd.to_numeric(components["prediccio_eur"], errors="coerce").sum()) if complete else None
    fallback = _finite(fallback_baseline_eur)
    partial_total = float(pd.to_numeric(components.loc[available, "prediccio_eur"], errors="coerce").sum()) if available.any() else None
    if complete:
        state, payment_amount, reason = "explicativa_completa", predicted_total, ""
    elif fallback is not None:
        state, payment_amount, reason = "fallback_baseline", fallback, (
            "candidat_explicatiu_parcial;fallback_explicit" if available.any()
            else "candidat_explicatiu_no_disponible;fallback_explicit"
        )
    elif available.any():
        state, payment_amount, reason = "explicativa_parcial", None, "manca_un_o_mes_components_requerits"
    else:
        state, payment_amount, reason = "no_disponible", None, "cap_component_requerit_estimable"
    return {"servei": service, "regim_tarifari": regim_tarifari,
            "data_origen": origin, "politica_disponibilitat": politica_disponibilitat,
            "estat_prediccio": state, "complet": complete,
            "import_factura_estimat_eur": predicted_total,
            "import_components_parcials_eur": partial_total,
            "import_pagament_previst_eur": payment_amount,
            "pagament_confirmat": False, "motiu_no_disponibilitat": reason,
            "components": components, "auditoria_asof": audit["detall"],
            "parametres_fiscals": tax_projection}


def preveure_candidat_electricitat_components(components_df: pd.DataFrame | None, *, regim_tarifari: str, **kwargs) -> dict[str, Any]:
    if regim_tarifari not in {"Tempo Happy", "PVPC"}:
        raise ValueError("regim_tarifari elèctric ha de ser Tempo Happy o PVPC")
    return preveure_candidat_components_energia_gas(
        components_df, servei="Electricitat", regim_tarifari=regim_tarifari, **kwargs,
    )


def preveure_candidat_gas_components(components_df: pd.DataFrame | None, *, companyia: str, **kwargs) -> dict[str, Any]:
    if not str(companyia).strip():
        raise ValueError("Cal indicar una companyia de gas explícitament")
    return preveure_candidat_components_energia_gas(
        components_df, servei="Gas", companyia=companyia, **kwargs,
    )


def estimar_distribucio_consum_per_components_asof(
    components_enllacats_df: pd.DataFrame | None, *, servei: str,
    components_requerits: tuple[str, ...], consum_total_previst: float,
    unitat_consum: str, data_origen, politica_disponibilitat: str = "acreditada",
    regim_tarifari: str | None = None, companyia: str | None = None,
    minim_documents: int = 3,
) -> dict[str, Any]:
    """Distribueix un total físic previst segons proporcions documentals as-of.

    Només accepta documents ordinaris no duplicats amb enllaç físic unívoc,
    quantitats explícites de tots els components requerits i unitat coincident.
    Les proporcions són medianes per document; no es barregen règims ni s'usa
    consum o informació publicada després de l'origen.
    """
    if not components_requerits or len(set(components_requerits)) != len(components_requerits):
        raise ValueError("components_requerits ha de contenir etiquetes úniques")
    if isinstance(minim_documents, bool) or not isinstance(minim_documents, int) or minim_documents < 1:
        raise ValueError("minim_documents ha de ser enter positiu")
    origin = _date(data_origen)
    future_total = _finite(consum_total_previst)
    requested_unit = _unit_token(unitat_consum)
    if origin is None or future_total is None or future_total < 0:
        return {"estat": "no_disponible", "motiu": "origen_o_consum_total_futur_absent_invalid",
                "consum_total_previst": future_total, "unitat": requested_unit,
                "components": pd.DataFrame(), "auditoria_documents": pd.DataFrame()}
    if requested_unit not in {"kwh", "m3"}:
        return {"estat": "no_disponible", "motiu": "unitat_fisica_no_admesa_sense_conversio",
                "consum_total_previst": future_total, "unitat": requested_unit,
                "components": pd.DataFrame(), "auditoria_documents": pd.DataFrame()}
    source = components_enllacats_df.copy(deep=True) if isinstance(components_enllacats_df, pd.DataFrame) else pd.DataFrame()
    sample = preparar_mostra_components_asof(
        source, servei=servei, data_origen=origin,
        politica_disponibilitat=politica_disponibilitat,
        regim_tarifari=regim_tarifari, companyia=companyia,
    )
    eligible = sample["mostra"].copy(deep=True)
    required_fields = ("component", "document_id", "quantitat", "unitat_quantitat",
                       "aptitud_consum_fisic_enllac", "consum_enllac_unitat_consum_model")
    for field in required_fields:
        if field not in eligible:
            eligible[field] = pd.NA
    eligible["_quantity"] = pd.to_numeric(eligible["quantitat"], errors="coerce")
    eligible["_quantity_unit"] = eligible["unitat_quantitat"].map(_unit_token)
    eligible["_physical_unit"] = eligible["consum_enllac_unitat_consum_model"].map(_unit_token)
    eligible["_linked_ok"] = eligible["aptitud_consum_fisic_enllac"].map(_truth)
    audit_rows = []
    usable_documents: list[dict[str, Any]] = []
    target_components = set(components_requerits)
    for document_id, document_rows in eligible.groupby("document_id", dropna=True, sort=False):
        reason = ""
        if not _normal(document_id):
            reason = "identificador_documental_absent"
        elif not document_rows["_linked_ok"].all():
            reason = "enllac_fisic_no_apte_o_ambigu"
        elif not document_rows["_physical_unit"].eq(requested_unit).all():
            reason = "unitat_consum_fisic_incompatible"
        else:
            observed = set(document_rows.loc[document_rows["component"].isin(target_components), "component"].astype(str))
            if observed != target_components:
                reason = "components_fisics_requerits_incomplets"
            elif not document_rows.loc[document_rows["component"].isin(target_components), "_quantity_unit"].eq(requested_unit).all():
                reason = "unitat_quantitat_component_incompatible"
            elif document_rows.loc[document_rows["component"].isin(target_components), "_quantity"].isna().any():
                reason = "quantitat_component_absent_o_invalid"
            elif document_rows.loc[document_rows["component"].isin(target_components), "_quantity"].lt(0).any():
                reason = "quantitat_component_negativa"
            else:
                tranche_keys = document_rows.loc[
                    document_rows["component"].isin(target_components),
                    ["component", "tram_id"],
                ] if "tram_id" in document_rows else pd.DataFrame()
                if not tranche_keys.empty and tranche_keys.duplicated(["component", "tram_id"]).any():
                    reason = "component_i_tram_repetits_ambigus"
        if reason:
            audit_rows.append({"document_id": document_id, "estat": "exclos", "motiu": reason})
            continue
        component_totals = document_rows.loc[document_rows["component"].isin(target_components)].groupby(
            "component", sort=False
        )["_quantity"].sum()
        total = float(component_totals.sum())
        if not math.isfinite(total) or total <= 0:
            audit_rows.append({"document_id": document_id, "estat": "exclos", "motiu": "total_components_no_positiu"})
            continue
        proportions = {name: float(component_totals.get(name, 0.0)) / total for name in components_requerits}
        usable_documents.append({"document_id": document_id, **proportions})
        audit_rows.append({"document_id": document_id, "estat": "apte", "motiu": ""})
    usable = pd.DataFrame(usable_documents)
    if len(usable) < minim_documents:
        return {"estat": "no_disponible", "motiu": "mostra_de_distribucio_inferior_al_minim",
                "documents_aptes": len(usable), "consum_total_previst": future_total,
                "unitat": requested_unit, "components": pd.DataFrame(),
                "auditoria_documents": pd.DataFrame(audit_rows)}
    shares = usable[list(components_requerits)].median(axis=0).astype(float)
    share_total = float(shares.sum())
    if not math.isfinite(share_total) or share_total <= 0:
        return {"estat": "no_disponible", "motiu": "proporcions_asof_no_normalitzables",
                "documents_aptes": len(usable), "consum_total_previst": future_total,
                "unitat": requested_unit, "components": pd.DataFrame(),
                "auditoria_documents": pd.DataFrame(audit_rows)}
    shares = shares / share_total
    rows = [{"component": name, "proporcio_mediana_asof": float(shares[name]),
             "consum_component_previst": future_total * float(shares[name]),
             "unitat": requested_unit, "documents_aptes": len(usable)}
            for name in components_requerits]
    return {"estat": "distribucio_empirica_asof", "motiu": "",
            "consum_total_previst": future_total, "unitat": requested_unit,
            "documents_aptes": len(usable), "components": pd.DataFrame(rows),
            "auditoria_documents": pd.DataFrame(audit_rows)}


def estimar_consum_fisic_per_periode(
    factures_asof_df: pd.DataFrame | None, *, servei: str, data_inici, data_fi,
    data_origen, politica_disponibilitat: str = "acreditada",
    estrategia: str = "recent",
) -> dict[str, Any]:
    """Estima consum d'un període amb la normalització i predictor mensual vigents.

    ``data_fi`` és inclusiva segons el contracte de factures. El consum del
    període s'obté sumant fraccions dels mesos que se solapen. Per mesos
    complets passats s'usa només la seva observació mensual apta disponible a
    l'origen; els mesos futurs es prediuen amb ``preveure_consum_mensual``.
    No s'estima una conversió m³/kWh.
    """
    start, end, origin = _date(data_inici), _date(data_fi), _date(data_origen)
    if start is None or end is None or origin is None or end < start:
        return {"consum_previst": None, "unitat": None, "estat": "no_disponible",
                "motiu": "periode_o_origen_absent_o_invalid", "detall_mesos": pd.DataFrame()}
    if politica_disponibilitat not in POLICIES:
        raise ValueError(f"politica_disponibilitat ha de ser una de {POLICIES}")
    if estrategia not in {"recent", "estacional_si_disponible"}:
        raise ValueError("estrategia ha de ser recent o estacional_si_disponible")
    if not isinstance(factures_asof_df, pd.DataFrame) or factures_asof_df.empty:
        return {"consum_previst": None, "unitat": None, "estat": "no_disponible",
                "motiu": "mostra_fisica_asof_buida", "detall_mesos": pd.DataFrame()}
    from models_explicatius import construir_mostra_entrenament_explicativa
    physical_detail = construir_mostra_entrenament_explicativa(
        factures_asof_df, data_origen=origin, politica_disponibilitat=politica_disponibilitat,
        camps_requerits=("servei", "data_inici", "data_fi"), camps_numerics=(),
    )["mostra"]
    if "aptitud_fisica" in physical_detail:
        physical_detail = physical_detail.loc[physical_detail["aptitud_fisica"].map(_truth)].copy()
    service_values = physical_detail.get(
        "servei_normalitzat", physical_detail.get("servei", pd.Series(index=physical_detail.index, dtype="object"))
    ).map(_normal)
    physical_detail = physical_detail.loc[service_values.eq(_normal(servei))].copy()
    if physical_detail.empty:
        return {"consum_previst": None, "unitat": None, "estat": "no_disponible",
                "motiu": "cap_observacio_fisica_apta_asof", "detall_mesos": pd.DataFrame()}
    from normalitzacio import construir_consums_df, construir_historic_consum_df
    from prediccio_consum import construir_base_prediccio_consum, preveure_consum_mensual
    physical_input = physical_detail.copy(deep=True)
    if "lectures" not in physical_input:
        physical_input["lectures"] = [[] for _ in range(len(physical_input))]
    try:
        invoice_consumption = construir_consums_df(physical_input)
        invoice_history = construir_historic_consum_df(invoice_consumption)
        monthly_base = construir_base_prediccio_consum(invoice_history)
    except (KeyError, ValueError, TypeError) as exc:
        return {"consum_previst": None, "unitat": None, "estat": "no_disponible",
                "motiu": f"contracte_fisic_incompatible:{type(exc).__name__}", "detall_mesos": pd.DataFrame()}
    unit = "kwh" if servei in {"Electricitat", "Gas"} else None
    if unit is None or monthly_base.empty:
        return {"consum_previst": None, "unitat": unit, "estat": "no_disponible",
                "motiu": "predictor_fisic_no_disponible_per_servei_o_unitat", "detall_mesos": pd.DataFrame()}
    period_end_exclusive = end.normalize() + pd.Timedelta(days=1)
    month_starts = pd.date_range(start.normalize().to_period("M").to_timestamp(),
                                 period_end_exclusive.to_period("M").to_timestamp(), freq="MS")
    monthly_base = monthly_base.loc[
        monthly_base.get("servei", pd.Series(index=monthly_base.index, dtype="object")).map(_normal).eq(_normal(servei))
    ].copy()
    monthly_base["mes"] = pd.to_datetime(monthly_base.get("mes"), errors="coerce").dt.to_period("M").dt.to_timestamp()
    monthly_base["data_disponible"] = pd.to_datetime(monthly_base.get("data_disponible"), errors="coerce")
    estimates = []
    total = 0.0
    for month in month_starts:
        segment_start = max(start.normalize(), month)
        segment_end = min(period_end_exclusive, month + pd.offsets.MonthBegin(1))
        covered_days = max(0, int((segment_end - segment_start).days))
        if covered_days == 0:
            continue
        month_rows = monthly_base.loc[
            monthly_base["mes"].eq(month)
            & monthly_base.get("mes_apte", pd.Series(False, index=monthly_base.index)).map(_truth)
            & monthly_base["data_disponible"].notna()
            & monthly_base["data_disponible"].le(origin)
        ]
        monthly_value, unit, source = None, None, None
        if month < origin.to_period("M").to_timestamp() and len(month_rows) == 1:
            monthly_value = _finite(month_rows.iloc[0].get("consum_mes_equivalent"))
            unit = _normal(month_rows.iloc[0].get("unitat"))
            source = "observacio_mensual_apta_abans_origen"
        else:
            predicted = preveure_consum_mensual(monthly_base, month, data_origen=origin)
            forecast_rows = predicted.loc[
                predicted.get("servei", pd.Series(index=predicted.index, dtype="object")).map(_normal).eq(_normal(servei))
            ]
            if len(forecast_rows) == 1:
                choice = "prediccio_estacional" if (
                    estrategia == "estacional_si_disponible"
                    and _finite(forecast_rows.iloc[0].get("prediccio_estacional")) is not None
                ) else "prediccio_recent"
                monthly_value = _finite(forecast_rows.iloc[0].get(choice))
                unit = _normal(forecast_rows.iloc[0].get("unitat"))
                source = choice
        if monthly_value is None or monthly_value < 0 or covered_days > month.days_in_month:
            return {"consum_previst": None, "unitat": unit, "estat": "no_disponible",
                    "motiu": f"mes_fisic_no_estimable:{month:%Y-%m}",
                    "detall_mesos": pd.DataFrame(estimates)}
        segment_value = monthly_value * covered_days / month.days_in_month
        total += segment_value
        estimates.append({"mes": month, "dies_periode": covered_days, "consum_mes_equivalent": monthly_value,
                          "consum_segment": segment_value, "unitat": unit, "procedencia": source})
    return {"consum_previst": total, "unitat": unit, "estat": "estimacio_fisica_empirica_asof",
            "motiu": "", "estrategia": estrategia, "detall_mesos": pd.DataFrame(estimates)}


def construir_predictor_rolling_origin_components(
    components_df: pd.DataFrame,
    driver_provider: Callable[..., dict[str, Any]],
    *, minim_documents: int = 3,
) -> Callable[..., dict[str, Any]]:
    """Adapta un provider explícit de calendari/consum al motor T08 existent.

    ``driver_provider`` rep únicament la mostra d'entrenament ja filtrada pel
    motor, claus d'origen/target i servei; ha de retornar règim, components,
    quantitats/unitats futures i data/mes probable de registre basats en
    evidència as-of. Només un ``zero_estructural_acreditat=True`` pot retornar
    zero. La funció no confirma cap pagament.
    """
    frozen_components = components_df.copy(deep=True)

    def predictor(training, *, servei, data_origen, mes_objectiu, horitzo_meses,
                  politica_disponibilitat, moviments_entrenament, calendar_training_df=None,
                  fallback_baseline_eur=None):
        if servei not in {"Electricitat", "Gas"}:
            return {"estat_prediccio": "no_disponible", "complet": False,
                    "motiu_no_disponibilitat": "servei_fora_de_l_abast_dels_candidats_explicatius"}
        docs = seleccionar_components_per_documents(frozen_components, training)
        provider_kwargs = {
            "servei": servei,
            "data_origen": data_origen,
            "mes_objectiu": mes_objectiu,
            "horitzo_meses": horitzo_meses,
            "politica_disponibilitat": politica_disponibilitat,
            "calendar_training_df": calendar_training_df.copy(deep=True)
            if isinstance(calendar_training_df, pd.DataFrame) else pd.DataFrame(),
        }
        try:
            provider_parameters = inspect.signature(driver_provider).parameters.values()
            accepts_fallback = any(
                parameter.name == "fallback_baseline_eur"
                or parameter.kind == inspect.Parameter.VAR_KEYWORD
                for parameter in provider_parameters
            )
        except (TypeError, ValueError):
            accepts_fallback = False
        if accepts_fallback:
            provider_kwargs["fallback_baseline_eur"] = fallback_baseline_eur
        inputs = driver_provider(training.copy(deep=True), **provider_kwargs)
        if not isinstance(inputs, dict):
            raise TypeError("driver_provider ha de retornar un diccionari estructurat")
        expected_month = pd.Timestamp(mes_objectiu).to_period("M").to_timestamp()
        output_month = _date(inputs.get("mes_pagament_previst"))
        common = {"servei": servei, "mes_pagament_previst": output_month,
                  "consum_previst": inputs.get("consum_previst"),
                  "factures_previstes": inputs.get("factures_previstes"),
                  "diagnostic_calendari": inputs.get("diagnostic_calendari", pd.DataFrame()),
                  "calendari_previst": inputs.get("calendari_previst", pd.DataFrame()),
                  "traçabilitat_periodes": inputs.get("traçabilitat_periodes", pd.DataFrame()),
                  "pagament_confirmat": False}
        if "traçabilitat_cost_ordinari" in inputs:
            common["traçabilitat_cost_ordinari"] = inputs["traçabilitat_cost_ordinari"]
        for field in (
            "max_data_predictor", "data_maxima_consum_asof", "data_maxima_factura_asof",
            "data_maxima_component_asof", "data_maxima_moviment_complet",
            "data_maxima_font_predictors", "documents_exclosos_asof",
            "components_exclosos_asof", "moviments_exclosos_asof",
            "font_calendari", "font_consum", "font_components", "font_moviments",
            "informacio_futura_exclosa", "causa_absencia",
        ):
            if field in inputs:
                common[field] = inputs[field]
        if output_month is not None and output_month.to_period("M").to_timestamp() != expected_month:
            return {**common, "estat_prediccio": "no_disponible", "complet": False,
                    "import_factura_estimat_eur": None, "import_pagament_previst_eur": None,
                    "motiu_no_disponibilitat": "calendari_no_coincideix_amb_mes_objectiu"}
        if inputs.get("zero_estructural_acreditat") is True:
            return {**common, "estat_prediccio": "zero_estructural_calendari", "complet": True,
                    "import_factura_estimat_eur": 0.0, "import_pagament_previst_eur": 0.0,
                    "mes_pagament_previst": expected_month, "motiu_no_disponibilitat": ""}
        if inputs.get("candidat_mensual_precalculat") is True:
            state = str(inputs.get("estat_prediccio", "no_disponible"))
            predicted_payment = _finite(inputs.get("import_pagament_previst_eur"))
            invoice_amount = _finite(inputs.get("import_factura_estimat_eur"))
            is_complete = state in {"explicativa_completa", "fallback_baseline"} and predicted_payment is not None
            trace = inputs.get("traçabilitat_periodes", pd.DataFrame())
            return {
                **common,
                "regim_tarifari": inputs.get("regim_tarifari"),
                "estat_regim": inputs.get("estat_regim"),
                "regims_historics_asof": inputs.get("regims_historics_asof"),
                "canvi_regim_acreditat": inputs.get("canvi_regim_acreditat"),
                "companyia_asof": inputs.get("companyia_asof"),
                "components_requerits": tuple(inputs.get("components_requerits", ())),
                "estat_prediccio": state if is_complete else "no_disponible",
                "complet": bool(is_complete),
                "import_factura_estimat_eur": invoice_amount,
                "import_pagament_previst_eur": predicted_payment if is_complete else None,
                "fallback_baseline_eur": inputs.get("fallback_baseline_eur"),
                "motiu_no_disponibilitat": "" if is_complete else str(inputs.get(
                    "motiu_no_disponibilitat", "candidat_mensual_incomplet"
                )),
                "traçabilitat_periodes": trace,
                "pagament_confirmat": False,
            }
        required = tuple(inputs.get("components_requerits", ()))
        if not required:
            fallback = _finite(inputs.get("fallback_baseline_eur", fallback_baseline_eur))
            if fallback is not None and output_month is not None:
                return {**common, "estat_prediccio": "fallback_baseline", "complet": True,
                        "import_factura_estimat_eur": None, "import_pagament_previst_eur": fallback,
                        "mes_pagament_previst": expected_month,
                        "motiu_no_disponibilitat": str(inputs.get(
                            "causa_absencia", "components_requerits_absents")),
                        "informacio_futura_exclosa": bool(inputs.get("informacio_futura_exclosa", True))}
            return {**common, "estat_prediccio": "no_disponible", "complet": False,
                    "import_factura_estimat_eur": None, "import_pagament_previst_eur": None,
                    "motiu_no_disponibilitat": "components_requerits_absents"}
        service_components = seleccionar_components_per_documents(docs, training)
        kwargs = {key: inputs.get(key) for key in (
            "politica_disponibilitat", "regim_tarifari", "quantitats_previstes", "unitats_previstes",
            "unitats_quantitat_previstes", "dies_prevists", "potencia_kw",
            "bases_fiscals_previstes", "fallback_baseline_eur",
        ) if key in inputs}
        kwargs["politica_disponibilitat"] = politica_disponibilitat
        kwargs["minim_documents"] = minim_documents
        result = preveure_candidat_components_energia_gas(
            service_components, servei=servei, data_origen=data_origen,
            components_requerits=required, **kwargs,
        )
        candidate_amount = _finite(result.get("import_pagament_previst_eur"))
        candidate_available = candidate_amount is not None and output_month is not None
        return {**common, **result,
                "complet": bool(result.get("complet") or candidate_available),
                "mes_pagament_previst": expected_month if candidate_available else output_month,
                "import_pagament_previst_eur": candidate_amount if candidate_available else None,
                "components_estimats": ", ".join(result.get("components", pd.DataFrame()).loc[
                    result.get("components", pd.DataFrame()).get("prediccio_eur", pd.Series(dtype=float)).notna(), "component"
                ].astype(str)) if isinstance(result.get("components"), pd.DataFrame) else ""}

    return predictor
