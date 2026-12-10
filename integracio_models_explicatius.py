"""Validació local de fonts i contextos temporals as-of per a T06/T07/T08.

No llegeix fitxers, serveis ni secrets. Les fonts les passa explícitament la
pantalla; el consum físic es deriva des de les factures normalitzades vigents.
"""
from __future__ import annotations

import ast
import math
from typing import Any

import pandas as pd

from models_components_energia_gas import preparar_mostra_components_asof
from models_explicatius import construir_mostra_entrenament_explicativa
from normalitzacio_moviments import preparar_moviments_economics

DATA_LIMMIT_DESENVOLUPAMENT = pd.Timestamp("2026-02-28")
DATA_INICI_HISTORIC_PRIORITARI = pd.Timestamp("2023-07-01")
POLITIQUES_DISPONIBILITAT = ("acreditada", "emissio_aproximada")
RETARDS_COMPLETESA_VALIDATS = (0, 1)

FACTURES_REQUERIDES = ("servei", "data_inici", "data_fi", "data_emissio", "import_total")
MOVIMENTS_REQUERITS = ("Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Import")
MAS09_REQUERIDES = (
    "document_id", "hash_pdf", "servei", "companyia", "component", "tram_id",
    "naturalesa_documental", "causa_documental", "duplicat_exclos", "regim_tarifari",
    "data_emissio", "data_disponibilitat", "valor_numeric", "unitat", "quantitat",
    "unitat_quantitat", "preu_unitari", "unitat_preu", "aptitud_cost_fix",
    "aptitud_cost_variable", "aptitud_estimacio_tarifa",
)


def _truth(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None or pd.isna(value):
        return False
    return str(value).strip().casefold() in {"true", "1", "sí", "si", "yes"}


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, (tuple, list, set)):
        return bool(value)
    if pd.isna(value):
        return False
    token = str(value).strip()
    return token.casefold() not in {"", "none", "nan", "<na>", "null", "nat", "n/a"}


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _name_set(value: Any) -> tuple[str, ...]:
    """Llegeix llistes de contracte de CSV sense executar cap contingut."""
    if isinstance(value, (tuple, list, set)):
        candidates = list(value)
    elif not _present(value):
        return ()
    else:
        token = str(value).strip()
        candidates = None
        for parser in (ast.literal_eval,):
            try:
                parsed = parser(token)
            except (ValueError, SyntaxError):
                continue
            if isinstance(parsed, (tuple, list, set)):
                candidates = list(parsed)
                break
        if candidates is None:
            # MAS-09 serialitza tuples com a text amb " | "; també acceptem
            # comes i punt i coma sense executar contingut del CSV.
            candidates = token.strip("[](){} ").replace(";", ",").replace("|", ",").split(",")
    return tuple(dict.fromkeys(
        str(item).strip().strip("'\" ") for item in candidates
        if _present(item) and str(item).strip().strip("'\" ")
    ))


def adaptar_unitats_mas09_per_model(components_df: pd.DataFrame | None) -> pd.DataFrame:
    """Adapta unitats explícites del CSV MAS-09 a les unitats del provider.

    La font queda intacta. Només s'adapten parelles de moneda/denominador
    explícites i compatibles; qualsevol combinació desconeguda es conserva.
    """
    frame = components_df.copy(deep=True) if isinstance(components_df, pd.DataFrame) else pd.DataFrame()
    for field in ("unitat", "unitat_preu", "unitat_quantitat", "unitat_divisor"):
        if field not in frame:
            frame[field] = pd.NA
    for field in ("preu_unitari", "quantitat", "divisor_temporal"):
        if field not in frame:
            frame[field] = pd.NA

    def norm(value):
        return "" if not _present(value) else str(value).strip().casefold()

    for idx, row in frame.iterrows():
        currency = norm(row.get("unitat"))
        source = norm(row.get("unitat_preu"))
        quantity = norm(row.get("unitat_quantitat"))
        target = None
        if currency in {"eur", "€", "euro", "euros"} and source in {"kwh", "kw", "m3", "dia", "día", "dias", "días", "day", "days"}:
            if source in {"kwh", "kw", "m3"} and quantity != source:
                continue
            denominator = "dia" if source in {"dia", "día", "dias", "días", "day", "days"} else source
            target = f"EUR/{denominator}"
        elif (currency in {"eur", "€", "euro", "euros"} and quantity == "kw"
              and source.replace(" ", "") in {"kw/dia", "kw/día", "kw/dias", "kw/días", "kw/day"}):
            target = "EUR/kW/dia"
        elif source in {"eur/(kw*any)", "eur/(kw*ano)", "eur/(kw*year)"}:
            divisor = _finite(row.get("divisor_temporal"))
            divisor_unit = norm(row.get("unitat_divisor")).replace(" ", "")
            if (currency in {"eur", "€", "euro", "euros"} and quantity == "kw"
                    and divisor is not None and divisor > 0
                    and divisor_unit in {"dies/any", "days/year", "dia/any"}):
                target = "EUR/kW/any"
        if target is not None:
            frame.at[idx, "unitat_preu"] = target
    return frame


def seleccionar_regim_i_contracte_asof(
    components_df: pd.DataFrame | None, *, servei: str, data_origen,
    politica_disponibilitat: str,
) -> dict[str, Any]:
    """Tria el règim de l'últim document conegut, sense barrejar-ne històrics.

    Un conflicte entre documents amb la mateixa data màxima o dos règims dins
    del mateix document deixa el règim indeterminat. El contracte de
    components s'obté només d'aquesta mateixa cohort documental.
    """
    origin = pd.to_datetime(data_origen, errors="coerce")
    frame = adaptar_unitats_mas09_per_model(components_df)
    if frame.empty or pd.isna(origin):
        return {"regim_tarifari": None, "estat_regim": "regim_no_identificat_asof",
                "regims_historics": (), "canvi_regim_acreditat": False,
                "components_requerits": (), "estat_contracte": "contracte_absent"}
    service_values = frame.get("servei", pd.Series(index=frame.index, dtype="object")).astype("string").str.casefold()
    frame = frame.loc[service_values.eq(str(servei).casefold())].copy()
    availability_field = "data_disponibilitat" if politica_disponibilitat == "acreditada" else "data_emissio"
    date_values = pd.to_datetime(frame.get(availability_field, pd.Series(pd.NaT, index=frame.index)), errors="coerce")
    issue_values = pd.to_datetime(frame.get("data_emissio", pd.Series(pd.NaT, index=frame.index)), errors="coerce")
    frame["_date_asof"] = date_values
    frame = frame.loc[frame["_date_asof"].notna() & frame["_date_asof"].le(origin)
                      & issue_values.notna() & issue_values.le(origin)]
    if "duplicat_exclos" in frame:
        frame = frame.loc[~frame["duplicat_exclos"].map(_truth)]
    if frame.empty:
        return {"regim_tarifari": None, "estat_regim": "regim_no_identificat_asof",
                "regims_historics": (), "canvi_regim_acreditat": False,
                "components_requerits": (), "estat_contracte": "contracte_absent"}

    historical = tuple(sorted({
        str(value).strip() for value in frame.get("regim_tarifari", pd.Series(dtype="object")).dropna()
        if str(value).strip().casefold() not in {"", "no_identificat", "nan", "none"}
    }))
    document_field = "document_id" if "document_id" in frame else "hash_pdf" if "hash_pdf" in frame else None
    if document_field is None:
        return {"regim_tarifari": None, "estat_regim": "identificador_documental_absent_asof",
                "regims_historics": historical, "canvi_regim_acreditat": len(historical) > 1,
                "components_requerits": (), "estat_contracte": "contracte_absent"}
    documents = []
    for document_id, rows in frame.groupby(document_field, dropna=True, sort=False):
        regimes = tuple(sorted({str(v).strip() for v in rows.get(
            "regim_tarifari", pd.Series(dtype="object")
        ).dropna() if str(v).strip().casefold() not in {"", "no_identificat", "nan", "none"}}))
        issue = pd.to_datetime(rows.get("data_emissio", pd.Series(pd.NaT, index=rows.index)), errors="coerce").max()
        availability = rows["_date_asof"].max()
        documents.append({"document_id": document_id, "data_asof": availability,
                          "data_emissio": issue, "regims": regimes, "rows": rows})
    latest_date = max((item["data_asof"] for item in documents if pd.notna(item["data_asof"])), default=pd.NaT)
    latest = [item for item in documents if item["data_asof"] == latest_date]
    latest_regimes = {regime for item in latest for regime in item["regims"]}
    internal_conflict = any(len(item["regims"]) > 1 for item in latest)
    regime = next(iter(latest_regimes)) if len(latest_regimes) == 1 and not internal_conflict else None
    latest_rows = pd.concat([item["rows"] for item in latest], ignore_index=True, sort=False) if latest else pd.DataFrame()
    raw_latest_regimes = {
        str(value).strip().casefold() for value in latest_rows.get(
            "regim_tarifari", pd.Series(dtype="object")
        ).dropna() if str(value).strip()
    }
    if regime is None and servei == "Gas" and raw_latest_regimes == {"no_identificat"}:
        # Gas sense etiqueta tarifària pot continuar usant ràtios de
        # components explícits; el marcador no és una tarifa inventada.
        regime = "no_identificat"
    regime_state = (
        "regim_seleccionat_ultim_document_asof" if regime else
        "conflicte_regim_a_data_maxima" if latest_regimes or internal_conflict else
        "regim_no_identificat_asof"
    )
    companies = {
        str(value).strip() for item in latest for value in item["rows"].get(
            "companyia", pd.Series(dtype="object")
        ).dropna() if str(value).strip()
    }
    company = next(iter(companies)) if len(companies) == 1 else None
    contract_sets = [_name_set(item["rows"].iloc[0].get("components_obligatoris_contracte"))
                     for item in latest]
    legacy_profile_columns = {
        "document_id", "companyia", "component", "rol_valor",
        "estat_extraccio", "valor_numeric", "nivell_agregacio",
        "grup_agregacio",
    }
    legacy_profile_reconstructable = (
        not latest_rows.empty
        and legacy_profile_columns.issubset(latest_rows.columns)
    )
    # Els ZIP MAS-09 antics no exportaven les columnes de contracte. Recuperem
    # el perfil només des de la cohort documental as-of i amb el resum de
    # contractes existent; no inferim requisits a partir d'import o consum.
    # Si falta l'esquema mínim (per exemple, rol_valor), el contracte queda
    # desconegut en lloc de passar una taula incompleta al reconstruïdor.
    if not any(contract_sets) and legacy_profile_reconstructable:
        legacy = latest_rows.copy(deep=True)
        if "estat_valor" not in legacy:
            extracted_zero = (
                legacy.get("estat_extraccio", pd.Series(index=legacy.index, dtype="object"))
                .astype("string").eq("extret")
                & pd.to_numeric(legacy.get("valor_numeric", pd.Series(index=legacy.index)), errors="coerce").eq(0)
            )
            legacy["estat_valor"] = pd.Series(pd.NA, index=legacy.index, dtype="string")
            legacy.loc[extracted_zero, "estat_valor"] = "zero_explictit"
        from components_economics import reconstruir_total_des_de_components
        profiles = reconstruir_total_des_de_components(legacy)
        by_document = {}
        if not profiles.empty and "document_id" in profiles:
            for _, profile in profiles.iterrows():
                names = _name_set(profile.get("components_obligatoris_contracte"))
                if names:
                    by_document[str(profile["document_id"])] = names
        contract_sets = [
            by_document.get(str(item["document_id"]), ()) for item in latest
        ]
    contract_sets = [tuple(sorted(values)) for values in contract_sets]
    contract = contract_sets[0] if contract_sets and contract_sets[0] else ()
    contract_state = (
        "contracte_univoc_asof" if contract and all(values == contract for values in contract_sets)
        else "contracte_absent" if not contract
        else "contracte_ambiguu_a_data_maxima"
    )
    conditional_sets = [
        _name_set(item["rows"].iloc[0].get("components_condicionals_contracte"))
        for item in latest
    ]
    if (not any(conditional_sets) and legacy_profile_reconstructable
            and "components_condicionals_contracte" not in latest_rows):
        # El mateix perfil contractual existent és l'única font de condicionals
        # admissible en esquemes legacy; cap condicional s'activa sense estat.
        legacy = latest_rows.copy(deep=True)
        if "estat_valor" not in legacy:
            legacy["estat_valor"] = pd.NA
        from components_economics import reconstruir_total_des_de_components
        profiles = reconstruir_total_des_de_components(legacy)
        by_document = {
            str(profile["document_id"]): _name_set(profile.get("components_condicionals_contracte"))
            for profile in profiles.to_dict("records")
        }
        conditional_sets = [by_document.get(str(item["document_id"]), ()) for item in latest]
    active_conditionals: list[str] = []
    conditional_unknown: list[str] = []
    for component in sorted({name for names in conditional_sets for name in names}):
        states = set()
        for item, names in zip(latest, conditional_sets):
            rows = item["rows"]
            component_rows = rows.loc[rows.get(
                "component", pd.Series(index=rows.index, dtype="object")
            ).astype("string").eq(component)]
            values = component_rows.get(
                "estat_condicional", pd.Series(pd.NA, index=component_rows.index, dtype="string")
            )
            if component not in names or values.empty:
                states.add("indeterminat")
            else:
                states.update(values.astype("string").fillna("indeterminat").str.strip().str.casefold())
        if states == {"activat"}:
            active_conditionals.append(component)
        elif states == {"no_aplicable_acreditat"}:
            continue
        else:
            conditional_unknown.append(component)
    required = (tuple(dict.fromkeys((*contract, *active_conditionals)))
                if contract_state == "contracte_univoc_asof" else ())
    if conditional_unknown:
        contract_state = "components_condicionals_ambigus:" + ",".join(sorted(conditional_unknown))
    return {
        "regim_tarifari": regime,
        "estat_regim": regime_state,
        "regims_historics": historical,
        "canvi_regim_acreditat": len(historical) > 1 and regime is not None,
        "data_regim_asof": latest_date,
        "companyia_asof": company,
        "companyia_asof_ambigua": len(companies) > 1,
        "components_requerits": required,
        "estat_contracte": contract_state,
        "contracte_condicionals_pendents": tuple(sorted(conditional_unknown)),
    }


def _unit_token(value: Any) -> str:
    token = "" if not _present(value) else str(value).strip().casefold()
    return (token.replace("€", "eur").replace("euros", "eur")
            .replace("euro", "eur").replace(" ", "").replace("³", "3").replace("²", "2"))


def _component_key(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy(deep=True)
    if "component" not in result:
        result["component"] = result.get("component_predictiu", pd.Series(pd.NA, index=result.index))
    else:
        current = result["component"].astype("string").str.strip()
        predicted = result.get("component_predictiu", pd.Series(pd.NA, index=result.index)).astype("string").str.strip()
        result["component"] = current.where(current.notna() & current.ne(""), predicted)
    return result


def _component_amounts_by_document(frame: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Imports de línia observats, sense sumar bases, quotes o totals."""
    if frame.empty:
        return {}
    source = _component_key(frame)
    source = source.loc[~source["component"].astype("string").str.casefold().isin({
        "base_imposable", "percentatge_iva", "percentatge_impost_electric",
        "iva", "impost_electric", "__total_factura__",
    })].copy()
    if "document_id" not in source:
        return {}
    amounts: dict[str, dict[str, float]] = {}
    seen: set[tuple[str, str, str]] = set()
    for _, row in source.iterrows():
        doc = str(row.get("document_id", "")).strip()
        component = str(row.get("component", "")).strip()
        if not doc or not component:
            continue
        role = str(row.get("rol_valor", "component")).strip().casefold()
        if role not in {"component", "total", ""}:
            continue
        key = (doc, component, str(row.get("tram_id", "")))
        if key in seen:
            continue
        seen.add(key)
        amount = _finite(row.get("import_calculat_eur"))
        if amount is None and _unit_token(row.get("unitat")) == "eur":
            amount = _finite(row.get("valor_numeric"))
        if amount is None:
            continue
        amounts.setdefault(doc, {})[component] = amounts.setdefault(doc, {}).get(component, 0.0) + amount
    return amounts


def _historical_tax_base_evidence(
    components: pd.DataFrame, *, servei: str, regim_tarifari: str,
    components_cost: tuple[str, ...], min_documents: int,
) -> dict[str, Any]:
    """Valida la fórmula de base contra documents as-of abans de projectar-la."""
    from models_components_energia_gas import projectar_parametres_fiscals_per_tram

    source = _component_key(components)
    if source.empty or "component" not in source:
        return {"estats": {}, "motius": {"iva": "sense_components_fiscals_asof"}}
    source = source.loc[
        source.get("servei", pd.Series(index=source.index, dtype="object")).astype("string").str.casefold().eq(servei.casefold())
        & source.get("regim_tarifari", pd.Series(index=source.index, dtype="object")).astype("string").str.casefold().eq(regim_tarifari.casefold())
    ].copy()
    fiscal = projectar_parametres_fiscals_per_tram(source)
    amounts = _component_amounts_by_document(source)
    tax_charges: dict[tuple[str, str], float] = {}
    for (doc, tax), rows in source.loc[source["component"].eq("impost_electric")].groupby(
        ["document_id", "component"], dropna=True, sort=False
    ):
        values = []
        for _, row in rows.drop_duplicates(subset=[field for field in ("component", "tram_id") if field in rows]).iterrows():
            amount = _finite(row.get("import_calculat_eur"))
            if amount is None and _unit_token(row.get("unitat")) == "eur":
                amount = _finite(row.get("valor_numeric"))
            if amount is not None:
                values.append(amount)
        if values:
            tax_charges[(str(doc), str(tax))] = sum(values)

    required_cost = set(components_cost)
    electric_names = {name for name in required_cost if name.startswith((
        "energia_", "potencia_", "terme_energia", "terme_potencia", "cost_energia",
    ))}
    result: dict[str, Any] = {"estats": {}, "motius": {}, "observacions": {}}
    for tax in ("impost_electric", "iva"):
        tax_rows = fiscal.loc[
            fiscal.get("component_fiscal", pd.Series(index=fiscal.index, dtype="object")).eq(tax)
            & fiscal.get("estat_parametres", pd.Series(index=fiscal.index, dtype="object")).eq("complet_per_tram")
        ]
        if tax_rows.empty:
            result["motius"][tax] = f"parametres_{tax}_asof_absents_o_incomplets"
            result["observacions"][tax] = 0
            continue
        bases = tax_rows.groupby("document_id", dropna=True)["base_imposable_eur"].sum(min_count=1)
        matched = 0
        inspected = 0
        for doc, base in bases.items():
            costs = amounts.get(str(doc), {})
            if tax == "impost_electric":
                if not electric_names or not electric_names.issubset(costs):
                    continue
                expected = sum(costs[name] for name in electric_names)
            else:
                if not required_cost or not required_cost.issubset(costs):
                    continue
                expected = sum(costs[name] for name in required_cost)
                expected += sum(value for (charge_doc, charge_name), value in tax_charges.items()
                                if charge_doc == str(doc) and charge_name != "iva")
            inspected += 1
            if _finite(base) is not None and math.isclose(float(base), expected, rel_tol=0.0, abs_tol=0.01):
                matched += 1
        result["observacions"][tax] = inspected
        if inspected >= min_documents and matched == inspected:
            result["estats"][tax] = "formula_base_validada_asof"
        else:
            result["motius"][tax] = (
                f"base_{tax}_no_coincideix_amb_components_asof:{matched}/{inspected}"
                if inspected else f"assignacio_base_{tax}_no_verificable_asof"
            )
    return result


def estimar_import_documental_asof(
    components_asof_df: pd.DataFrame, components_enllacats_df: pd.DataFrame,
    *, servei: str, data_origen, politica_disponibilitat: str,
    regim_tarifari: str | None, companyia: str | None,
    components_requerits: tuple[str, ...], consum_previst: float | None,
    unitat_consum: str | None, dies_prevists: int,
    fallback_baseline_eur: float | None = None, minim_documents: int = 3,
    contracte_condicionals_pendents: tuple[str, ...] = (),
    quantitats_consum_acreditades: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Projecta import documental usant només drivers/tarifes fiscals as-of.

    Les bases prospectives es calculen des dels components econòmics previstos;
    es projecten només després de validar la mateixa composició contra bases
    documentades en un mínim de factures històriques del règim.
    """
    from models_components_energia_gas import (
        estimar_distribucio_consum_per_components_asof,
        preveure_candidat_components_energia_gas,
        vincular_components_amb_consums_fisics,
    )

    trace: dict[str, Any] = {
        "servei": servei, "regim_tarifari": regim_tarifari,
        "components_requerits": tuple(components_requerits),
        "components_estimats": (), "parametres_seleccionats": (),
        "bases_fiscals_previstes": {}, "estat_import": "no_disponible",
        "import_factura_estimat_eur": None, "import_components_parcials_eur": None,
        "motiu_import_no_disponible": "",
        "pagament_confirmat": False,
        "components_condicionals_pendents": tuple(contracte_condicionals_pendents),
    }
    if regim_tarifari is None:
        trace["motiu_import_no_disponible"] = "regim_tarifari_no_identificat_a_l_origen"
        return trace
    if servei == "Gas" and not companyia:
        trace["motiu_import_no_disponible"] = "companyia_gas_no_identificada_a_l_origen"
        return trace
    if not components_requerits:
        trace["motiu_import_no_disponible"] = "components_obligatoris_contracte_absents"
        return trace
    if contracte_condicionals_pendents:
        trace["motiu_import_no_disponible"] = "components_condicionals_contracte_indeterminats"
        return trace
    if consum_previst is None or _finite(consum_previst) is None or _finite(consum_previst) < 0:
        trace["motiu_import_no_disponible"] = "consum_fisic_previst_absent_o_invalid"
        return trace
    if not unitat_consum:
        trace["motiu_import_no_disponible"] = "unitat_consum_previst_absent"
        return trace

    source = _component_key(adaptar_unitats_mas09_per_model(components_asof_df))
    linked = _component_key(adaptar_unitats_mas09_per_model(components_enllacats_df))
    taxes = {"iva", "impost_electric"}
    required = tuple(dict.fromkeys(str(item).strip() for item in components_requerits if _present(item)))
    tax_required = tuple(name for name in required if name in taxes)
    cost_required = tuple(name for name in required if name not in taxes)
    if "iva" not in tax_required:
        trace["motiu_import_no_disponible"] = "iva_no_inclosa_al_contracte_documental_asof"
        return trace
    if servei == "Electricitat" and "impost_electric" not in tax_required:
        trace["motiu_import_no_disponible"] = "impost_electric_no_inclos_al_contracte_documental_asof"
        return trace
    if not cost_required:
        trace["motiu_import_no_disponible"] = "components_economics_no_fiscals_absents"
        return trace
    rows = source.loc[
        source.get("servei", pd.Series(index=source.index, dtype="object")).astype("string").str.casefold().eq(servei.casefold())
        & source.get("regim_tarifari", pd.Series(index=source.index, dtype="object")).astype("string").str.casefold().eq(str(regim_tarifari).casefold())
    ].copy()
    if companyia and servei == "Gas":
        rows = rows.loc[rows.get("companyia", pd.Series(index=rows.index, dtype="object")).astype("string").str.casefold().eq(companyia.casefold())]
    unitat = _unit_token(unitat_consum)
    quantities: dict[str, float] = {}
    quantity_units: dict[str, str] = {}
    units: dict[str, str] = {}
    missing: list[str] = []
    variable_components: list[str] = []
    for component in cost_required:
        part = rows.loc[rows.get("component", pd.Series(index=rows.index, dtype="object")).astype("string").eq(component)]
        unit_values = part.get("unitat_preu", pd.Series(index=part.index, dtype="object")).dropna().astype(str).map(_unit_token).unique()
        if len(unit_values) != 1:
            missing.append(f"{component}:unitat_preu_absent_o_ambigua")
            continue
        units[component] = str(unit_values[0])
        unit_token = units[component]
        if unit_token.endswith("/" + unitat) and unitat in {"kwh", "m3"}:
            variable_components.append(component)
            quantity_units[component] = unitat
        elif unit_token in {"eur/kw/dia", "eur/kw/day", "eur/kw/any", "eur/kw/year", "eur/kw/ano"}:
            quantity_values = pd.to_numeric(part.get("quantitat"), errors="coerce").dropna().unique()
            quantity_unit_values = part.get("unitat_quantitat", pd.Series(index=part.index, dtype="object")).dropna().astype(str).map(_unit_token).unique()
            if len(quantity_values) != 1 or len(quantity_unit_values) != 1 or quantity_unit_values[0] != "kw":
                missing.append(f"{component}:potencia_contractada_asof_no_univoca")
            else:
                quantities[component] = float(quantity_values[0])
                quantity_units[component] = "kw"
        elif unit_token in {"eur/dia", "eur/day"}:
            continue
        else:
            missing.append(f"{component}:unitat_o_driver_futur_no_suportat:{unit_token}")
    if missing:
        trace["motiu_import_no_disponible"] = "parametres_tarifaris_absents_o_ambigus:" + ";".join(missing)
        return trace

    if variable_components and quantitats_consum_acreditades is not None:
        for component in variable_components:
            value = _finite(quantitats_consum_acreditades.get(component))
            if value is not None and value >= 0:
                quantities[component] = value
    elif variable_components:
        linked_regime = linked.loc[
            linked.get("servei", pd.Series(index=linked.index, dtype="object")).astype("string").str.casefold().eq(servei.casefold())
            & linked.get("regim_tarifari", pd.Series(index=linked.index, dtype="object")).astype("string").str.casefold().eq(str(regim_tarifari).casefold())
        ].copy()
        distribution = estimar_distribucio_consum_per_components_asof(
            linked_regime, servei=servei, components_requerits=tuple(variable_components),
            consum_total_previst=float(consum_previst), unitat_consum=unitat,
            data_origen=data_origen, politica_disponibilitat=politica_disponibilitat,
            regim_tarifari=regim_tarifari, companyia=companyia, minim_documents=minim_documents,
        )
        if distribution.get("estat") != "distribucio_empirica_asof":
            trace["motiu_import_no_disponible"] = "distribucio_fisica_de_components_no_disponible:" + str(distribution.get("motiu"))
            return trace
        for _, row in distribution["components"].iterrows():
            quantities[str(row["component"])] = float(row["consum_component_previst"])

    missing_quantities = [component for component in variable_components if component not in quantities]
    if missing_quantities:
        trace["motiu_import_no_disponible"] = "quantitats_futures_absents:" + ",".join(missing_quantities)
        return trace

    preliminary = preveure_candidat_components_energia_gas(
        rows, servei=servei, data_origen=data_origen,
        politica_disponibilitat=politica_disponibilitat, regim_tarifari=regim_tarifari,
        companyia=companyia, components_requerits=cost_required,
        quantitats_previstes=quantities, unitats_previstes=units,
        unitats_quantitat_previstes=quantity_units, dies_prevists=float(dies_prevists),
        minim_documents=minim_documents,
    )
    components_trace = preliminary.get("components", pd.DataFrame())
    amounts = {
        str(row.get("component")): _finite(row.get("prediccio_eur"))
        for _, row in components_trace.iterrows()
    } if isinstance(components_trace, pd.DataFrame) else {}
    partial = sum(value for value in amounts.values() if value is not None) if any(value is not None for value in amounts.values()) else None
    trace["import_components_parcials_eur"] = partial
    if not preliminary.get("complet"):
        reasons = components_trace.get("motiu", pd.Series(dtype="object")).dropna().astype(str).tolist() if isinstance(components_trace, pd.DataFrame) else []
        trace["motiu_import_no_disponible"] = "components_economics_no_estimables:" + ";".join(dict.fromkeys(reasons))
        trace["components_estimats"] = tuple(name for name, value in amounts.items() if value is not None)
        return trace

    base_evidence = _historical_tax_base_evidence(
        rows, servei=servei, regim_tarifari=regim_tarifari,
        components_cost=cost_required, min_documents=minim_documents,
    )
    bases: dict[str, float] = {}
    if "impost_electric" in tax_required:
        if base_evidence.get("estats", {}).get("impost_electric") != "formula_base_validada_asof":
            trace["motiu_import_no_disponible"] = base_evidence.get("motius", {}).get(
                "impost_electric", "assignacio_base_impost_electric_no_verificable_asof")
            return trace
        electric_cost = [name for name in cost_required if name.startswith((
            "energia_", "potencia_", "terme_energia", "terme_potencia", "cost_energia",
        ))]
        if not electric_cost or any(amounts.get(name) is None for name in electric_cost):
            trace["motiu_import_no_disponible"] = "components_subjectes_a_impost_electric_prevists_incomplets"
            return trace
        bases["impost_electric"] = sum(float(amounts[name]) for name in electric_cost)
    if base_evidence.get("estats", {}).get("iva") != "formula_base_validada_asof":
        trace["motiu_import_no_disponible"] = base_evidence.get("motius", {}).get(
            "iva", "assignacio_base_iva_no_verificable_asof")
        return trace
    bases["iva"] = sum(float(amounts[name]) for name in cost_required)
    if "impost_electric" in tax_required:
        # La base d'IVA incorpora la quota d'impost elèctric si el contracte
        # fiscal observat l'ha validat com a component subjecte.
        tax_observations = rows.loc[rows.get("component", pd.Series(index=rows.index, dtype="object")).eq("impost_electric")]
        if tax_observations.empty:
            trace["motiu_import_no_disponible"] = "quota_impost_electric_asof_absent_per_base_iva"
            return trace
        tax_pre = preveure_candidat_components_energia_gas(
            rows, servei=servei, data_origen=data_origen,
            politica_disponibilitat=politica_disponibilitat, regim_tarifari=regim_tarifari,
            companyia=companyia, components_requerits=("impost_electric",),
            bases_fiscals_previstes={"impost_electric": bases["impost_electric"]},
            minim_documents=minim_documents,
        )
        electric_tax = _finite(tax_pre.get("import_factura_estimat_eur"))
        if electric_tax is None:
            trace["motiu_import_no_disponible"] = "quota_impost_electric_no_estimable_per_base_iva"
            return trace
        bases["iva"] += electric_tax

    required_with_tax = tuple(dict.fromkeys((*cost_required, *tax_required)))
    result = preveure_candidat_components_energia_gas(
        rows, servei=servei, data_origen=data_origen,
        politica_disponibilitat=politica_disponibilitat, regim_tarifari=regim_tarifari,
        companyia=companyia, components_requerits=required_with_tax,
        quantitats_previstes=quantities, unitats_previstes=units,
        unitats_quantitat_previstes=quantity_units, dies_prevists=float(dies_prevists),
        bases_fiscals_previstes=bases, fallback_baseline_eur=fallback_baseline_eur,
        minim_documents=minim_documents,
    )
    final_components = result.get("components", pd.DataFrame())
    trace.update({
        "estat_import": result.get("estat_prediccio"),
        "import_factura_estimat_eur": result.get("import_factura_estimat_eur"),
        "import_components_parcials_eur": result.get("import_components_parcials_eur"),
        "bases_fiscals_previstes": bases,
        "components_estimats": tuple(final_components.loc[
            pd.to_numeric(final_components.get("prediccio_eur"), errors="coerce").notna(), "component"
        ].astype(str)) if isinstance(final_components, pd.DataFrame) else (),
        "bases_fiscals_calculades": tuple(sorted(bases)),
        "parametres_seleccionats": tuple(sorted(units.items())),
        "motiu_import_no_disponible": result.get("motiu_no_disponibilitat") or "",
        "component_model_result": result,
        "evidencia_bases_fiscals": base_evidence,
        "pagament_confirmat": False,
    })
    return trace


def validar_fonts_models_explicatius(
    factures_df: pd.DataFrame | None,
    moviments_df: pd.DataFrame | None,
    components_df: pd.DataFrame | None,
    consums_normalitzats_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Retorna incidències d'esquema/cobertura sense alterar les fonts."""
    rows: list[dict[str, Any]] = []

    def inspect(name, frame, required, identity=()):
        if not isinstance(frame, pd.DataFrame):
            rows.append({"font": name, "estat": "absent", "files": None,
                         "columnes_absents": "; ".join(required),
                         "cobertura_identificador_pct": None,
                         "camps_temporals_absents": "data_disponibilitat; data_emissio",
                         "motiu": "font_no_seleccionada"})
            return
        missing = [field for field in required if field not in frame.columns]
        id_fields = [field for field in identity if field in frame.columns]
        if id_fields:
            id_valid = pd.Series(False, index=frame.index)
            for field in id_fields:
                id_valid |= frame[field].map(_present)
            coverage = 100 * float(id_valid.mean()) if len(frame) else None
        else:
            coverage = None if not identity else 0.0
        temporal_missing = [field for field in ("data_disponibilitat", "data_emissio")
                            if field not in frame.columns]
        rows.append({
            "font": name, "estat": "incompatible" if missing else "compatible",
            "files": len(frame), "columnes_absents": "; ".join(missing),
            "cobertura_identificador_pct": coverage,
            "camps_temporals_absents": "; ".join(temporal_missing),
            "motiu": "manquen columnes obligatòries" if missing else "",
        })

    inspect("factures_estructurades", factures_df, FACTURES_REQUERIDES,
            ("hash_pdf", "factura_id", "fitxer_id"))
    inspect("moviments_economics", moviments_df, MOVIMENTS_REQUERITS)
    inspect("components_MAS09", components_df, MAS09_REQUERIDES,
            ("hash_pdf", "document_id"))
    if isinstance(consums_normalitzats_df, pd.DataFrame):
        required_physical = (
            "servei_normalitzat", "data_inici", "data_fi", "consum_model_normalitzat",
            "unitat_consum_model", "aptitud_fisica",
        )
        missing = [field for field in required_physical if field not in consums_normalitzats_df]
        physical_values = pd.to_numeric(
            consums_normalitzats_df.get(
                "consum_model_normalitzat", pd.Series(pd.NA, index=consums_normalitzats_df.index)
            ), errors="coerce",
        )
        rows.append({
            "font": "consum_fisic_normalitzat_derivat",
            "estat": "incompatible" if missing else "compatible",
            "files": len(consums_normalitzats_df),
            "columnes_absents": "; ".join(missing),
            "cobertura_identificador_pct": None,
            "camps_temporals_absents": "",
            "cobertura_prediccio_fisica_pct": (
                100 * float((physical_values.notna() & consums_normalitzats_df.get(
                    "aptitud_fisica", pd.Series(False, index=consums_normalitzats_df.index)
                ).map(_truth)).mean()) if len(consums_normalitzats_df) else None
            ),
            "motiu": "consum derivat en memòria de la normalització vigent",
        })
    else:
        rows.append({
            "font": "consum_fisic_normalitzat_derivat", "estat": "absent",
            "files": None, "columnes_absents": "; ".join((
                "servei_normalitzat", "data_inici", "data_fi",
                "consum_model_normalitzat", "unitat_consum_model", "aptitud_fisica",
            )),
            "cobertura_identificador_pct": None, "camps_temporals_absents": "",
            "cobertura_prediccio_fisica_pct": None,
            "motiu": "cal derivar-lo des de les factures normalitzades seleccionades",
        })
    return pd.DataFrame(rows)


def comprovar_preparacio_experiment_models_explicatius(
    auditoria_fonts_df: pd.DataFrame | None,
) -> dict[str, Any]:
    """Bloqueja l'experiment si manca una font o una clau estable utilitzable.

    L'auditoria continua disponible per exportar diagnòstics parcials encara
    que el backtesting no es pugui executar.
    """
    required = (
        "factures_estructurades", "moviments_economics", "components_MAS09",
        "consum_fisic_normalitzat_derivat",
    )
    if not isinstance(auditoria_fonts_df, pd.DataFrame):
        return {"preparat": False, "motius": ["auditoria_de_fonts_absent"]}
    blockers: list[str] = []
    for source in required:
        rows = auditoria_fonts_df.loc[auditoria_fonts_df.get(
            "font", pd.Series(index=auditoria_fonts_df.index, dtype="object")
        ).eq(source)]
        if rows.empty:
            blockers.append(f"{source}:auditoria_absent")
            continue
        row = rows.iloc[0]
        if row.get("estat") != "compatible":
            blockers.append(f"{source}:esquema_no_compatible")
        count = pd.to_numeric(pd.Series([row.get("files")]), errors="coerce").iloc[0]
        if pd.isna(count) or count <= 0:
            blockers.append(f"{source}:sense_registres")
        if source in {"factures_estructurades", "components_MAS09"}:
            coverage = pd.to_numeric(
                pd.Series([row.get("cobertura_identificador_pct")]), errors="coerce"
            ).iloc[0]
            if pd.isna(coverage) or coverage <= 0:
                blockers.append(f"{source}:sense_clau_documental_valida")
    return {"preparat": not blockers, "motius": blockers}


def enriquir_calendari_amb_imports_univocs(
    calendari_df: pd.DataFrame | None,
    factures_asof_df: pd.DataFrame | None,
) -> pd.DataFrame:
    """Afegeix camps documentals al calendari només per una clau estable única.

    No fa merges many-to-many ni assigna imports quan una clau es repeteix.
    El nombre i l'ordre de files del calendari es conserven.
    """
    calendar = calendari_df.copy(deep=True) if isinstance(calendari_df, pd.DataFrame) else pd.DataFrame()
    facts = factures_asof_df.copy(deep=True) if isinstance(factures_asof_df, pd.DataFrame) else pd.DataFrame()
    field_dtypes = {
        "import_total": "Float64",
        "data_emissio": "datetime64[ns]",
        "data_disponibilitat": "datetime64[ns]",
        "data_carrec": "datetime64[ns]",
        "origen_data_carrec_prevista": "string",
        "naturalesa_documental": "string",
    }
    for field, dtype in field_dtypes.items():
        if field not in calendar:
            if dtype.startswith("datetime"):
                calendar[field] = pd.Series(pd.NaT, index=calendar.index, dtype=dtype)
            else:
                calendar[field] = pd.Series(pd.NA, index=calendar.index, dtype=dtype)
        elif dtype == "Float64":
            calendar[field] = pd.to_numeric(calendar[field], errors="coerce").astype("Float64")
        elif dtype.startswith("datetime"):
            calendar[field] = pd.to_datetime(calendar[field], errors="coerce")
        else:
            calendar[field] = calendar[field].astype(dtype)
    calendar["estat_enllac_font_documental"] = "sense_clau_compartida"
    key_field = next(
        (field for field in ("hash_pdf", "factura_id", "fitxer_id")
         if field in calendar.columns and field in facts.columns),
        None,
    )
    if key_field is None or calendar.empty or facts.empty:
        return calendar

    invalid_tokens = {"", "none", "nan", "<na>", "null", "nat", "n/a"}

    def normalized_key(series):
        def normalize(value):
            if value is None or pd.isna(value):
                return pd.NA
            token = str(value).strip()
            return pd.NA if token.casefold() in invalid_tokens else token.casefold()

        return series.map(normalize).astype("string")

    duplicate = facts.get("duplicat_exclos", pd.Series(False, index=facts.index)).map(_truth)
    facts = facts.loc[~duplicate].copy()
    # Prefer the strongest available key that yields at least one one-to-one
    # overlap. A present-but-empty hash column must not hide a valid factura_id.
    selected = None
    for candidate_field in ("hash_pdf", "factura_id", "fitxer_id"):
        if candidate_field not in calendar or candidate_field not in facts:
            continue
        candidate_calendar_keys = normalized_key(calendar[candidate_field])
        candidate_fact_keys = normalized_key(facts[candidate_field])
        calendar_counts = candidate_calendar_keys.value_counts(dropna=True)
        fact_counts = candidate_fact_keys.value_counts(dropna=True)
        unique_calendar = set(calendar_counts.index[calendar_counts.eq(1)])
        unique_fact = set(fact_counts.index[fact_counts.eq(1)])
        if unique_calendar.intersection(unique_fact):
            selected = (candidate_field, candidate_calendar_keys, candidate_fact_keys)
            break
    if selected is None:
        return calendar
    key_field, calendar_keys, fact_keys = selected
    calendar_counts = calendar_keys.value_counts(dropna=True)
    fact_counts = fact_keys.value_counts(dropna=True)
    unique_facts = facts.loc[fact_keys.map(fact_counts).eq(1)].copy()
    unique_keys = normalized_key(unique_facts[key_field])
    unique_lookup = {
        str(key): row
        for key, (_, row) in zip(unique_keys.tolist(), unique_facts.iterrows())
        if pd.notna(key)
    }
    calendar["estat_enllac_font_documental"] = "clau_ambigua_o_absent"
    for index, key in calendar_keys.items():
        if pd.isna(key) or calendar_counts.get(key, 0) != 1:
            continue
        source_row = unique_lookup.get(str(key))
        if source_row is None:
            continue
        calendar.at[index, "estat_enllac_font_documental"] = "enllac_univoc"
        for field in (
            "import_total", "data_emissio", "data_disponibilitat",
            "data_carrec", "origen_data_carrec_prevista", "naturalesa_documental",
        ):
            if field in source_row and (field not in calendar or pd.isna(calendar.at[index, field])):
                value = source_row.get(field)
                if field == "import_total":
                    value = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
                elif field in {"data_emissio", "data_disponibilitat", "data_carrec"}:
                    value = pd.to_datetime(value, errors="coerce")
                elif field in {"origen_data_carrec_prevista", "naturalesa_documental"}:
                    value = pd.NA if pd.isna(value) else str(value)
                calendar.at[index, field] = value
    return calendar


def construir_context_asof(
    factures_base_df: pd.DataFrame | None,
    moviments_df: pd.DataFrame | None,
    components_df: pd.DataFrame | None,
    *,
    data_origen,
    politica_disponibilitat: str,
    retard_mesos_complets: int,
) -> dict[str, Any]:
    """Construeix només predictors observables segons política, retard i tall.

    R0/R1 són retards de completesa del registre econòmic: 0 conserva fins a
    l'últim mes anterior a l'origen; 1 deixa un mes addicional enrere.
    Les polítiques acreditada i emissio_aproximada filtren factures/components
    i són una dimensió diferent.
    """
    origin = pd.to_datetime(data_origen, errors="coerce")
    if pd.isna(origin):
        raise ValueError("data_origen absent o invàlida")
    origin = pd.Timestamp(origin)
    if origin > DATA_LIMMIT_DESENVOLUPAMENT:
        raise ValueError("l'origen excedeix el tall de desenvolupament 2026-02-28")
    if politica_disponibilitat not in POLITIQUES_DISPONIBILITAT:
        raise ValueError("política de disponibilitat desconeguda")
    if isinstance(retard_mesos_complets, bool) or retard_mesos_complets not in RETARDS_COMPLETESA_VALIDATS:
        raise ValueError("el retard de completesa ha de ser R0 (0) o R1 (1)")
    invoices = factures_base_df.copy(deep=True) if isinstance(factures_base_df, pd.DataFrame) else pd.DataFrame()
    raw_movements = moviments_df.copy(deep=True) if isinstance(moviments_df, pd.DataFrame) else pd.DataFrame()
    components = components_df.copy(deep=True) if isinstance(components_df, pd.DataFrame) else pd.DataFrame()

    availability_field = "data_disponibilitat" if politica_disponibilitat == "acreditada" else "data_emissio"
    issue = pd.to_datetime(invoices.get("data_emissio", pd.Series(pd.NaT, index=invoices.index)), errors="coerce")
    availability = pd.to_datetime(invoices.get(availability_field, pd.Series(pd.NaT, index=invoices.index)), errors="coerce")
    period_end = pd.to_datetime(invoices.get("data_fi", pd.Series(pd.NaT, index=invoices.index)), errors="coerce")
    visible_mask = availability.notna() & availability.le(origin) & issue.notna() & issue.le(origin)
    if "duplicat_exclos" in invoices:
        visible_mask &= ~invoices["duplicat_exclos"].map(_truth)
    visible = invoices.loc[visible_mask].copy(deep=True)
    complete_mask = visible_mask & period_end.notna() & period_end.le(origin)
    calendar_history = invoices.loc[complete_mask].copy(deep=True)
    physical_sample = construir_mostra_entrenament_explicativa(
        invoices, data_origen=origin, politica_disponibilitat=politica_disponibilitat,
        camps_requerits=("servei", "data_inici", "data_fi", "consum", "import_total"),
        camps_numerics=("consum", "import_total"),
    )["mostra"]

    component_details = [
        preparar_mostra_components_asof(
            components, servei=service, data_origen=origin,
            politica_disponibilitat=politica_disponibilitat,
        )["detall"]
        for service in ("Electricitat", "Gas")
    ]
    component_audit = pd.concat(component_details, ignore_index=True, sort=False)
    component_sample = component_audit.loc[component_audit.get(
        "apte_asof", pd.Series(False, index=component_audit.index)
    ).fillna(False)].copy()
    from models_components_energia_gas import seleccionar_components_per_documents
    linked_components = seleccionar_components_per_documents(component_sample, physical_sample)

    prepared_movements = preparar_moviments_economics(raw_movements)
    origin_month = origin.to_period("M").to_timestamp()
    last_complete_month = origin_month - pd.DateOffset(months=retard_mesos_complets + 1)
    last_complete_date = last_complete_month + pd.offsets.MonthEnd(0)
    movement_dates = pd.to_datetime(prepared_movements.get(
        "data_registre_economic", pd.Series(pd.NaT, index=prepared_movements.index)
    ), errors="coerce")
    movement_mask = (movement_dates.notna()
                     & movement_dates.ge(DATA_INICI_HISTORIC_PRIORITARI)
                     & movement_dates.le(last_complete_date))
    raw_movement_training = raw_movements.loc[movement_mask].copy(deep=True)
    prepared_movement_training = prepared_movements.loc[movement_mask].copy(deep=True)

    predictor_dates = []
    for frame, field in ((visible, availability_field),
                         (linked_components, availability_field),
                         (prepared_movement_training, "data_registre_economic")):
        if field in frame:
            values = pd.to_datetime(frame[field], errors="coerce").dropna()
            if not values.empty:
                predictor_dates.append(values.max())
    max_predictor_date = max(predictor_dates) if predictor_dates else pd.NaT
    future_invoice_count = int((issue > origin).sum())
    component_availability = pd.to_datetime(
        components.get(availability_field, pd.Series(pd.NaT, index=components.index)),
        errors="coerce",
    )
    strict_availability_values = pd.to_datetime(
        invoices.get("data_disponibilitat", pd.Series(pd.NaT, index=invoices.index)),
        errors="coerce",
    )
    if politica_disponibilitat != "acreditada":
        strict_availability_reason = ""
    elif strict_availability_values.notna().sum() == 0:
        strict_availability_reason = "data_disponibilitat_absent"
    elif not strict_availability_values.le(origin).any():
        strict_availability_reason = "data_disponibilitat_només_futura"
    else:
        strict_availability_reason = ""
    return {
        "data_origen": origin,
        "politica_disponibilitat": politica_disponibilitat,
        "escenari_completesa_moviments": f"R{retard_mesos_complets}",
        "retard_mesos_complets": retard_mesos_complets,
        "ultim_mes_moviments_complet": last_complete_month,
        "data_final_moviments_disponible": last_complete_date,
        "factures_visibles": visible.reset_index(drop=True),
        "factures_calendari_asof": calendar_history.reset_index(drop=True),
        "factures_entrenament_fisic": physical_sample.reset_index(drop=True),
        "components_detall_asof": component_audit.reset_index(drop=True),
        "components_asof": linked_components.reset_index(drop=True),
        "moviments_entrenament_raw": raw_movement_training.reset_index(drop=True),
        "moviments_entrenament_preparat": prepared_movement_training.reset_index(drop=True),
        "data_maxima_predictor": max_predictor_date,
        "factures_excloses_per_emissio_futura": future_invoice_count,
        "components_exclosos_per_disponibilitat_futura": int((component_availability > origin).sum()),
        "reserva_i_post_tall_exclosos": True,
        "motiu_disponibilitat_estricta": strict_availability_reason,
    }


def construir_driver_provider_diagnostic(
    moviments_raw_df: pd.DataFrame,
    components_df: pd.DataFrame,
    *,
    retard_mesos_complets: int,
    factures_raw_df: pd.DataFrame | None = None,
    incloure_candidat_ordinari: bool = False,
):
    """Deriva calendari i consum físic per origen, sense forçar cap import.

    El calendari només usa correspondències històriques unívoques fins al tall
    de completesa R0/R1. Quan no es pot assignar fiscalitat o quantitats
    futures de manera unívoca, el predictor queda absent i el motor pot
    etiquetar explícitament el fallback del baseline.
    """
    cache: dict[tuple[str, str, str, int, str], dict[str, Any]] = {}
    movements = moviments_raw_df.copy(deep=True)
    components = components_df.copy(deep=True)
    invoices = factures_raw_df.copy(deep=True) if isinstance(factures_raw_df, pd.DataFrame) else pd.DataFrame()
    from conciliacio_economica import aplicar_correccions_manuals_moviments
    corrected_movements, _ = aplicar_correccions_manuals_moviments(movements)
    prepared_movements = preparar_moviments_economics(corrected_movements)
    from backtesting_execution import dataframe_fingerprint
    if incloure_candidat_ordinari:
        from models_cost_ordinari import estimar_cost_ordinari_asof, preparar_context_cost_ordinari

    def max_date(frame: pd.DataFrame, fields: tuple[str, ...]) -> pd.Timestamp | pd.NaT:
        for field in fields:
            if field in frame:
                values = pd.to_datetime(frame[field], errors="coerce").dropna()
                if not values.empty:
                    return pd.Timestamp(values.max())
        return pd.NaT

    def provider(
        training,
        *,
        servei,
        data_origen,
        mes_objectiu,
        horitzo_meses,
        politica_disponibilitat,
        calendar_training_df=None,
        moviments_entrenament=None,
        fallback_baseline_eur=None,
    ):
        from calendari_explicatiu import construir_calendari_futur_factures
        from conciliacio_economica import (
            generar_candidats_conciliacio,
            seleccionar_correspondencies_plausibles,
        )
        from models_components_energia_gas import estimar_consum_fisic_per_periode
        from normalitzacio import construir_esdeveniments_factura_df

        origin = pd.Timestamp(data_origen)
        target = pd.Timestamp(mes_objectiu).to_period("M").to_timestamp()
        calendar_source = (
            calendar_training_df if isinstance(calendar_training_df, pd.DataFrame)
            else pd.DataFrame()
        )
        cache_key = (
            str(servei), origin.isoformat(), str(politica_disponibilitat),
            max(12, int(horitzo_meses)), dataframe_fingerprint(calendar_source),
            incloure_candidat_ordinari,
        )
        if cache_key not in cache:
            calendar_training = (
                calendar_training_df.copy(deep=True)
                if isinstance(calendar_training_df, pd.DataFrame) else pd.DataFrame()
            )
            pairs = pd.DataFrame()
            max_movement_date = pd.NaT
            movements_excluded_asof = None
            if not calendar_training.empty and not movements.empty:
                service_values = calendar_training.get(
                    "servei_normalitzat",
                    calendar_training.get("servei", pd.Series(index=calendar_training.index, dtype="object")),
                ).astype("string").str.casefold()
                service_docs = calendar_training.loc[service_values.eq(str(servei).casefold())].copy()
                event_rows = construir_esdeveniments_factura_df(service_docs) if not service_docs.empty else pd.DataFrame()
                movement_dates = pd.to_datetime(
                    prepared_movements.get("data_registre_economic", pd.Series(pd.NaT, index=prepared_movements.index)),
                    errors="coerce",
                )
                origin_month = origin.to_period("M").to_timestamp()
                last_month = origin_month - pd.DateOffset(months=retard_mesos_complets + 1)
                last_date = last_month + pd.offsets.MonthEnd(0)
                relevant = prepared_movements.get(
                    "servei_candidat", pd.Series(index=prepared_movements.index, dtype="object")
                ).astype("string").str.casefold().eq(str(servei).casefold())
                movement_mask = (
                    relevant & movement_dates.notna()
                    & movement_dates.le(last_date)
                    & movement_dates.ge(DATA_INICI_HISTORIC_PRIORITARI)
                )
                movements_excluded_asof = int((relevant & ~movement_mask).sum())
                if movement_mask.any():
                    max_movement_date = pd.Timestamp(movement_dates.loc[movement_mask].max())
                movement_rows = corrected_movements.loc[movement_mask].copy()
                if not event_rows.empty and not movement_rows.empty:
                    candidates = generar_candidats_conciliacio(event_rows, movement_rows)
                    selection = seleccionar_correspondencies_plausibles(
                        candidates.get("candidats_individuals")
                    )
                    pairs = selection[1] if isinstance(selection, tuple) and len(selection) > 1 else pd.DataFrame()
                    if isinstance(pairs, pd.DataFrame) and not pairs.empty:
                        if "servei" not in pairs:
                            pairs["servei"] = servei
                        pairs = pairs.loc[
                            pairs["servei"].astype("string").str.casefold().eq(str(servei).casefold())
                        ].copy()

            calendar_result = construir_calendari_futur_factures(
                calendar_training_df,
                servei=servei,
                data_origen=origin,
                horitzo_meses=max(12, int(horitzo_meses)),
                politica_disponibilitat=politica_disponibilitat,
                correspondencies_df=pairs,
                minim_documents=3,
            )
            component_audit = preparar_mostra_components_asof(
                components,
                servei=servei,
                data_origen=origin,
                politica_disponibilitat=politica_disponibilitat,
            )
            component_sample = component_audit.get("mostra", pd.DataFrame())
            contract_sample = component_audit.get("detall", pd.DataFrame())
            if "motiu_no_apte_asof" in contract_sample:
                # L'estat contractual pot estar documentat sense import ni tarifa.
                # Conserva tots els altres motius d'exclusió de la mostra as-of.
                contract_sample = contract_sample.loc[contract_sample["motiu_no_apte_asof"].isin(
                    ("", "valor_component_absent_o_invalid")
                )]
            availability_field = (
                "data_disponibilitat" if politica_disponibilitat == "acreditada"
                else "data_emissio"
            )
            invoice_max_date = max_date(
                calendar_training,
                ("data_disponibilitat_model", availability_field, "data_emissio"),
            )
            component_max_date = max_date(
                component_sample,
                ("data_disponibilitat_model", availability_field, "data_emissio"),
            )
            source_max_dates = [
                date for date in (invoice_max_date, component_max_date, max_movement_date)
                if pd.notna(date)
            ]
            source_max_date = max(source_max_dates) if source_max_dates else pd.NaT
            service_invoice_mask = invoices.get(
                "servei_normalitzat", invoices.get("servei", pd.Series(index=invoices.index, dtype="object"))
            ).astype("string").str.casefold().eq(str(servei).casefold())
            invoice_issue = pd.to_datetime(
                invoices.get("data_emissio", pd.Series(pd.NaT, index=invoices.index)), errors="coerce"
            )
            invoice_availability_field = (
                "data_disponibilitat" if politica_disponibilitat == "acreditada" else "data_emissio"
            )
            invoice_availability = pd.to_datetime(
                invoices.get(invoice_availability_field, pd.Series(pd.NaT, index=invoices.index)),
                errors="coerce",
            )
            invoice_period_end = pd.to_datetime(
                invoices.get("data_fi", pd.Series(pd.NaT, index=invoices.index)), errors="coerce"
            )
            visible_invoice = (
                invoice_issue.notna() & invoice_issue.le(origin)
                & invoice_availability.notna() & invoice_availability.le(origin)
            )
            if "duplicat_exclos" in invoices:
                visible_invoice &= ~invoices["duplicat_exclos"].map(_truth)
            invoice_calendar_eligible = visible_invoice & invoice_period_end.notna() & invoice_period_end.le(origin)
            invoices_excluded_asof = int((service_invoice_mask & ~invoice_calendar_eligible).sum())

            service_component_mask = components.get(
                "servei", pd.Series(index=components.index, dtype="object")
            ).astype("string").str.casefold().eq(str(servei).casefold())
            component_issue = pd.to_datetime(
                components.get("data_emissio", pd.Series(pd.NaT, index=components.index)), errors="coerce"
            )
            component_availability = pd.to_datetime(
                components.get(invoice_availability_field, pd.Series(pd.NaT, index=components.index)),
                errors="coerce",
            )
            component_eligible = (
                component_issue.notna() & component_issue.le(origin)
                & component_availability.notna() & component_availability.le(origin)
            )
            if "duplicat_exclos" in components:
                component_eligible &= ~components["duplicat_exclos"].map(_truth)
            components_excluded_asof = int((service_component_mask & ~component_eligible).sum())
            if len(cache) >= 64:
                cache.pop(next(iter(cache)))
            cache[cache_key] = {
                "calendar": calendar_result,
                "component_audit": component_audit,
                "components_asof": component_sample.reset_index(drop=True),
                "contracte_asof": contract_sample.reset_index(drop=True),
                "data_maxima_factura_asof": invoice_max_date,
                "data_maxima_component_asof": component_max_date,
                "data_maxima_moviment_complet": max_movement_date,
                "data_maxima_font_predictors": source_max_date,
                "documents_exclosos_asof": invoices_excluded_asof,
                "components_exclosos_asof": components_excluded_asof,
                "moviments_exclosos_asof": movements_excluded_asof,
            }
            if incloure_candidat_ordinari and servei in {"Electricitat", "Gas"}:
                cache[cache_key]["context_cost_ordinari"] = preparar_context_cost_ordinari(
                    components, servei=servei, data_origen=origin,
                    politica_disponibilitat=politica_disponibilitat,
                )

        cached = cache[cache_key]
        calendar = cached["calendar"]["calendari"].copy(deep=True)
        month_tokens = calendar.get(
            "mes_registre_economic_probable", pd.Series(index=calendar.index, dtype="object")
        ).astype("string").str.slice(0, 7)
        scheduled = calendar.loc[month_tokens.eq(target.strftime("%Y-%m"))].copy()
        training_dates = pd.to_datetime(
            training.get(
                "data_disponibilitat_model",
                training.get("data_emissio", pd.Series(pd.NaT, index=training.index)),
            ),
            errors="coerce",
        ).dropna()
        max_training_date = training_dates.max() if not training_dates.empty else pd.NaT
        source_dates = [
            date for date in (
                cached.get("data_maxima_factura_asof"),
                cached.get("data_maxima_component_asof"),
                cached.get("data_maxima_moviment_complet"),
                max_training_date,
            ) if pd.notna(date)
        ]
        max_predictor_date = max(source_dates) if source_dates else pd.NaT

        regime_info = seleccionar_regim_i_contracte_asof(
            cached.get("contracte_asof"), servei=servei,
            data_origen=origin, politica_disponibilitat=politica_disponibilitat,
        )
        regime = regime_info.get("regim_tarifari")
        company = regime_info.get("companyia_asof")
        selected_components = cached.get("components_asof", pd.DataFrame()).copy(deep=True)
        if not selected_components.empty and regime:
            selected_components = selected_components.loc[
                selected_components.get("servei", pd.Series(index=selected_components.index, dtype="object"))
                .astype("string").str.casefold().eq(str(servei).casefold())
                & selected_components.get("regim_tarifari", pd.Series(index=selected_components.index, dtype="object"))
                .astype("string").str.casefold().eq(str(regime).casefold())
            ].copy()
            if company and servei == "Gas":
                selected_components = selected_components.loc[
                    selected_components.get("companyia", pd.Series(index=selected_components.index, dtype="object"))
                    .astype("string").str.casefold().eq(company.casefold())
                ].copy()

        linked_components = pd.DataFrame()
        if not selected_components.empty and isinstance(training, pd.DataFrame) and not training.empty:
            from models_components_energia_gas import vincular_components_amb_consums_fisics
            linked_components = vincular_components_amb_consums_fisics(
                selected_components, training,
            )["components"]

        physical_rows = []
        ordinary_rows = []
        ordinary_context = cached.get("context_cost_ordinari")
        for _, period in scheduled.iterrows():
            estimate = estimar_consum_fisic_per_periode(
                training,
                servei=servei,
                data_inici=period.get("periode_facturacio_inici_previst"),
                data_fi=period.get("periode_facturacio_fi_previst"),
                data_origen=origin,
                politica_disponibilitat=politica_disponibilitat,
            )
            period_start = pd.to_datetime(period.get("periode_facturacio_inici_previst"), errors="coerce")
            period_end = pd.to_datetime(period.get("periode_facturacio_fi_previst"), errors="coerce")
            days = int((period_end.normalize() - period_start.normalize()).days + 1) if pd.notna(period_start) and pd.notna(period_end) else 0
            if ordinary_context is not None:
                ordinary_rows.append({
                    "servei": servei, "data_origen": origin, "mes_objectiu": target,
                    "periode_facturacio_inici_previst": period_start, "periode_facturacio_fi_previst": period_end,
                    "mes_registre_economic_probable": period.get("mes_registre_economic_probable"),
                    "consum_previst": estimate.get("consum_previst"), "unitat_consum": estimate.get("unitat"),
                    "periode_projectat": True,
                    "retard_mesos_complets": retard_mesos_complets,
                    **estimar_cost_ordinari_asof(
                        ordinary_context, training, servei=servei, consum_fisic=estimate, dies_prevists=days,
                    ),
                })
            economics = estimar_import_documental_asof(
                selected_components, linked_components,
                servei=servei, data_origen=origin,
                politica_disponibilitat=politica_disponibilitat,
                regim_tarifari=regime, companyia=company,
                components_requerits=tuple(regime_info.get("components_requerits", ())),
                consum_previst=estimate.get("consum_previst"),
                unitat_consum=estimate.get("unitat"), dies_prevists=days,
                fallback_baseline_eur=None,
                contracte_condicionals_pendents=tuple(
                    regime_info.get("contracte_condicionals_pendents", ())
                ),
            )
            available_components = set(
                cached.get("components_asof", pd.DataFrame())
                .get("component", pd.Series(dtype="object")).dropna().astype(str)
            )
            linked_names = set(
                linked_components.get("component", pd.Series(dtype="object")).dropna().astype(str)
            )
            required_names = set(regime_info.get("components_requerits", ()))
            selected_required = required_names & available_components
            econ_reason = str(economics.get("motiu_import_no_disponible") or "")
            if not regime:
                blocked_reason = "regim_contracte_no_identificat"
            elif not required_names:
                blocked_reason = "contracte_sense_components_obligatoris"
            elif not selected_required:
                blocked_reason = "components_contractuals_absents_o_no_aptes_asof"
            elif "unitat" in econ_reason or "driver" in econ_reason:
                blocked_reason = "unitats_o_drivers_incompatibles"
            elif "parametre" in econ_reason or "base_fiscal" in econ_reason:
                blocked_reason = "parametres_fiscals_absents_o_ambigus"
            elif economics.get("estat_import") == "explicativa_completa":
                blocked_reason = "contracte_i_parametres_disponibles"
            else:
                blocked_reason = "altres_evidencies_economiques_insuficients" if econ_reason else ""
            physical_rows.append({
                "servei": servei,
                "data_origen": origin,
                "mes_objectiu": target,
                "periode_facturacio_inici_previst": period.get("periode_facturacio_inici_previst"),
                "periode_facturacio_fi_previst": period.get("periode_facturacio_fi_previst"),
                "mes_registre_economic_probable": period.get("mes_registre_economic_probable"),
                "consum_previst": estimate.get("consum_previst"),
                "unitat_consum": estimate.get("unitat"),
                "estat_consum_fisic": estimate.get("estat"),
                "procedencia_consum": estimate.get("estrategia", "predictor_fisic_consolidat_asof"),
                "data_maxima_predictor": max_predictor_date,
                "data_maxima_consum_asof": max_training_date,
                "data_maxima_factura_asof": cached.get("data_maxima_factura_asof"),
                "data_maxima_component_asof": cached.get("data_maxima_component_asof"),
                "data_maxima_moviment_complet": cached.get("data_maxima_moviment_complet"),
                "data_maxima_font_predictors": cached.get("data_maxima_font_predictors"),
                "documents_exclosos_asof": cached.get("documents_exclosos_asof"),
                "components_exclosos_asof": cached.get("components_exclosos_asof"),
                "moviments_exclosos_asof": cached.get("moviments_exclosos_asof"),
                **economics,
                "estat_calendari": period.get("estat_calendari"),
                "estat_regim": regime_info.get("estat_regim"),
                "regims_historics_asof": regime_info.get("regims_historics"),
                "canvi_regim_acreditat": regime_info.get("canvi_regim_acreditat"),
                "data_regim_asof": regime_info.get("data_regim_asof"),
                "estat_contracte": regime_info.get("estat_contracte"),
                "causa_bloqueig_economic": blocked_reason,
                "components_disponibles_asof": len(available_components),
                "components_enllacats_asof": len(linked_names),
                "components_seleccionats_contracte": len(selected_required),
                "components_descartats_asof": len(available_components - selected_required),
                "motius_components_descartats_asof": " | ".join(sorted(available_components - required_names)),
                "companyia_asof": company,
                "dies_prevists": days,
                "pagament_confirmat": False,
            })
        if not physical_rows:
            diagnostic = cached["calendar"]["diagnostic"]
            calendar_state = diagnostic.iloc[0].get("estat") if not diagnostic.empty else "sense_diagnostic_calendari"
            projected_calendar = cached["calendar"].get("calendari", pd.DataFrame())
            if calendar_state != "disponible":
                calendar_reason = f"calendari_no_projectable:{calendar_state}"
            elif projected_calendar.empty:
                calendar_reason = "calendari_sense_periodes_projectats"
            elif pd.to_datetime(projected_calendar.get(
                "data_registre_economic_probable", pd.Series(pd.NaT, index=projected_calendar.index)
            ), errors="coerce").isna().all():
                calendar_reason = "retard_registre_asof_no_estimable"
            else:
                calendar_reason = "cap_periode_amb_registre_projectat_al_mes_objectiu"
            physical_rows.append({
                "servei": servei,
                "data_origen": origin,
                "mes_objectiu": target,
                "mes_registre_economic_probable": pd.NA,
                "estat_consum_fisic": "no_disponible",
                "estat_consum_fisic": "no_aplicable_sense_periode_calendari",
                "motiu_import_no_disponible": calendar_reason,
                "estat_import": "no_disponible",
                "estat_calendari": calendar_state,
                "estat_regim": regime_info.get("estat_regim"),
                "regims_historics_asof": regime_info.get("regims_historics"),
                "canvi_regim_acreditat": regime_info.get("canvi_regim_acreditat"),
                "data_regim_asof": regime_info.get("data_regim_asof"),
                "estat_contracte": regime_info.get("estat_contracte"),
                "companyia_asof": company,
                "data_maxima_predictor": max_predictor_date,
                "data_maxima_consum_asof": max_training_date,
                "data_maxima_factura_asof": cached.get("data_maxima_factura_asof"),
                "data_maxima_component_asof": cached.get("data_maxima_component_asof"),
                "data_maxima_moviment_complet": cached.get("data_maxima_moviment_complet"),
                "data_maxima_font_predictors": cached.get("data_maxima_font_predictors"),
                "documents_exclosos_asof": cached.get("documents_exclosos_asof"),
                "components_exclosos_asof": cached.get("components_exclosos_asof"),
                "moviments_exclosos_asof": cached.get("moviments_exclosos_asof"),
                "pagament_confirmat": False,
            })

        trace = pd.DataFrame(physical_rows)
        trace["escenari_disponibilitat"] = politica_disponibilitat
        trace["retard_completesa_moviments"] = retard_mesos_complets
        trace["regim_tarifari"] = regime
        trace["origen_calendari"] = "periodicitat_i_desfasament_historics_asof"
        trace["informacio_futura_exclosa"] = True
        fallback = pd.to_numeric(pd.Series([fallback_baseline_eur]), errors="coerce").iloc[0]
        fallback = float(fallback) if pd.notna(fallback) else None
        period_amounts = pd.to_numeric(
            trace.get("import_factura_estimat_eur", pd.Series(dtype="float64")), errors="coerce"
        )
        period_register_months = trace.get(
            "mes_registre_economic_probable", pd.Series(index=trace.index, dtype="object")
        ).astype("string").str.slice(0, 7)
        periods_complete = bool(
            not trace.empty
            and trace.get("estat_import", pd.Series(index=trace.index, dtype="object")).eq("explicativa_completa").all()
            and period_amounts.notna().all()
            and period_register_months.eq(target.strftime("%Y-%m")).all()
        )
        if periods_complete:
            monthly_document_amount = float(period_amounts.sum())
            monthly_prediction = monthly_document_amount
            prediction_state = "explicativa_completa"
            no_availability_reason = ""
        elif fallback is not None:
            monthly_document_amount = None
            monthly_prediction = fallback
            prediction_state = "fallback_baseline"
            no_availability_reason = "candidat_explicatiu_mensual_incomplet;fallback_baseline_explicit"
        else:
            monthly_document_amount = None
            monthly_prediction = None
            prediction_state = "no_disponible"
            reasons = trace.get("motiu_import_no_disponible", pd.Series(dtype="object")).dropna().astype(str)
            no_availability_reason = ";".join(dict.fromkeys(value for value in reasons if value))
            if not no_availability_reason:
                calendar_state = cached["calendar"]["diagnostic"].iloc[0].get("estat") if not cached["calendar"]["diagnostic"].empty else "sense_diagnostic_calendari"
                no_availability_reason = f"mes_registre_no_projectat_univocament:{calendar_state}"
        trace["estat_prediccio_mensual"] = prediction_state
        trace["import_mensual_previst_eur"] = monthly_prediction
        trace["import_factura_mensual_complet_eur"] = monthly_document_amount
        trace["motiu_prediccio_mensual_no_disponible"] = "" if monthly_prediction is not None else no_availability_reason
        result = {
            "servei": servei,
            "regim_tarifari": regime,
            "mes_pagament_previst": target if monthly_prediction is not None else None,
            "factures_previstes": len(scheduled),
            "consum_previst": trace.get("consum_previst", pd.Series(dtype="float64")).sum(min_count=1),
            "components_requerits": tuple(regime_info.get("components_requerits", ())),
            "politica_disponibilitat": politica_disponibilitat,
            "fallback_baseline_eur": fallback,
            "candidat_mensual_precalculat": True,
            "estat_prediccio": prediction_state,
            "complet": prediction_state in {"explicativa_completa", "fallback_baseline"},
            "import_factura_estimat_eur": monthly_document_amount,
            "import_pagament_previst_eur": monthly_prediction,
            "motiu_no_disponibilitat": no_availability_reason,
            "regim_tarifari": regime,
            "estat_regim": regime_info.get("estat_regim"),
            "regims_historics_asof": regime_info.get("regims_historics"),
            "canvi_regim_acreditat": regime_info.get("canvi_regim_acreditat"),
            "companyia_asof": company,
            "diagnostic_calendari": cached["calendar"]["diagnostic"],
            "calendari_previst": scheduled,
            "traçabilitat_periodes": trace,
            "max_data_predictor": max_predictor_date,
            "data_maxima_consum_asof": max_training_date,
            "data_maxima_factura_asof": cached.get("data_maxima_factura_asof"),
            "data_maxima_component_asof": cached.get("data_maxima_component_asof"),
            "data_maxima_moviment_complet": cached.get("data_maxima_moviment_complet"),
            "data_maxima_font_predictors": cached.get("data_maxima_font_predictors"),
            "documents_exclosos_asof": cached.get("documents_exclosos_asof"),
            "components_exclosos_asof": cached.get("components_exclosos_asof"),
            "moviments_exclosos_asof": cached.get("moviments_exclosos_asof"),
            "font_calendari": "factures_i_correspondencies_univoques_asof",
            "font_consum": "historial_factures_normalitzades_asof",
            "font_components": "MAS09_filtrat_per_politica_asof",
            "font_moviments": f"registre_economic_complet_R{retard_mesos_complets}",
            "causa_absencia": no_availability_reason,
            "informacio_futura_exclosa": True,
            "zero_estructural_acreditat": False,
        }
        if ordinary_context is not None:
            if not ordinary_rows:
                calendar_diagnostic = cached["calendar"]["diagnostic"]
                calendar_state = calendar_diagnostic.iloc[0].get("estat") if not calendar_diagnostic.empty else None
                ordinary_rows.append({
                    **ordinary_context["trace"],
                    "servei": servei, "data_origen": origin, "mes_objectiu": target,
                    "periode_projectat": False,
                    "retard_mesos_complets": retard_mesos_complets,
                    "estat_calendari_cost_ordinari": calendar_state,
                    "motiu_contractual_cost_ordinari": ordinary_context["trace"]["motiu_cost_ordinari"],
                    "motiu_cost_ordinari": "sense_periode_projectat_al_mes_objectiu",
                })
            for row in ordinary_rows:
                row["regim_cost_ordinari"] = row.get("regim_cost_ordinari") or regime
            result["traçabilitat_cost_ordinari"] = pd.DataFrame(ordinary_rows)
        return result

    return provider
