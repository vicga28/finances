"""Candidat ordinari experimental, amb contracte propi i fonts documentals as-of."""

from __future__ import annotations

import math

import pandas as pd

from evidencia_components_economics import (
    CONDITIONAL_NAMES, EXTRAORDINARY, GAS_REQUIRED, PVPC_AGGREGATE, PVPC_REQUIRED, PVPC_TRANCHE,
    RECURRING, STRUCTURAL, UNKNOWN,
)
from models_components_energia_gas import (
    DATA_LIMIT, POLICIES, estimar_distribucio_consum_per_components_asof, preparar_mostra_components_asof,
    vincular_components_amb_consums_fisics,
)


_VALUE_STATES = {"valor_documentat", "zero_explictit"}
_ABSENCE_STATES = {"absencia_observada", "no_aplicable_acreditat"}
_PVPC_ENERGY = ("energia_pvpc_p1", "energia_pvpc_p2", "energia_pvpc_p3")
_PVPC_POWER = ("potencia_pvpc_p1", "potencia_pvpc_p3")
_PROFILE = {
    ("Gas", "no_identificat", "Naturgy"): ("plantilla-naturgy-gas-ordinaria-v1", GAS_REQUIRED),
    ("Electricitat", "PVPC", "Endesa"): ("plantilla-energia-xxi-pvpc", PVPC_REQUIRED),
}


def _known_documents(source, *, origin, policy):
    from integracio_models_explicatius import _truth

    exceptional = source.get("duplicat_exclos", pd.Series(False, index=source.index)).map(_truth)
    rows = source.loc[~exceptional & source["document_id"].notna()].copy()
    issue = pd.to_datetime(rows["data_emissio"], errors="coerce")
    field = "data_disponibilitat" if policy == "acreditada" else "data_emissio"
    available = pd.to_datetime(rows.get(field, pd.Series(pd.NaT, index=rows.index)), errors="coerce")
    visible = issue.le(min(origin, DATA_LIMIT)) & available.le(origin)
    rows["data_model_ordinari"] = available
    complete = visible.groupby(rows["document_id"]).transform("all")
    if "hash_pdf" in rows:
        identifiers = rows.loc[visible, ["hash_pdf", "document_id"]].dropna()
        ambiguous_hashes = identifiers.groupby("hash_pdf")["document_id"].nunique().loc[lambda n: n.gt(1)].index
        complete &= ~rows["hash_pdf"].isin(ambiguous_hashes)
    return rows.loc[complete]


def _component_rows(group):
    amounts = group.loc[group["rol_valor"].eq("component")].copy()
    detail = amounts["origen_seccio"].astype("string").str.startswith("detall", na=False)
    replaced = amounts["origen_seccio"].eq("resum") & amounts["component"].isin(
        amounts.loc[detail & amounts["estat_documental_component"].isin(_VALUE_STATES), "component"]
    )
    return amounts.loc[~replaced]


def _pvpc_contract(amounts, required, structural_missing):
    tranches = amounts.loc[amounts["component"].str.fullmatch(PVPC_TRANCHE.pattern, na=False)]
    structural_missing.update(tranches.loc[
        tranches["estat_documental_component"].eq("ambigu_documental")
        | (tranches["component"].str.endswith("_sense_etiqueta")
           & tranches["estat_documental_component"].isin(_VALUE_STATES)), "component"
    ])
    required = set(required) - set(PVPC_AGGREGATE)
    for aggregate, (prefix, other_names) in PVPC_AGGREGATE.items():
        family = _PVPC_POWER if prefix == "potencia_pvpc_" else _PVPC_ENERGY
        observed = tranches.loc[tranches["component"].str.startswith(prefix)]
        required.update(family)
        required.update(observed.loc[observed["estat_documental_component"].isin(_VALUE_STATES), "component"])
        parent = amounts.loc[
            amounts["component"].eq(aggregate) & amounts["estat_documental_component"].isin(_VALUE_STATES),
            "valor_numeric",
        ]
        # L'import explícit d'un tram ambigu pot conciliar un subtotal, encara
        # que el tram continuï bloquejat com a driver del candidat.
        observed_values = observed.loc[
            observed["estat_documental_component"].isin(_VALUE_STATES | {"ambigu_documental"}), "valor_numeric"
        ]
        child = pd.concat([observed_values, amounts.loc[amounts["component"].isin(other_names), "valor_numeric"]])
        parent = pd.to_numeric(parent, errors="coerce").dropna()
        child = pd.to_numeric(child, errors="coerce")
        if (len(parent) != 1 or child.empty or child.isna().any()
                or not math.isclose(parent.iloc[0], child.sum(), rel_tol=0, abs_tol=0.005)):
            structural_missing.add(aggregate)
    return required


def _inspect_contract(group, required, *, regime):
    amounts = _component_rows(group)
    states = amounts["estat_documental_component"]
    names = amounts["component"]
    valid = states.isin(_VALUE_STATES)
    structural_missing = set()
    if regime == "PVPC":
        required = _pvpc_contract(amounts, required, structural_missing)
    required = set(required)
    structural_missing.update(required - set(names.loc[valid & amounts["classe_economica"].eq(STRUCTURAL)]))
    structural_missing.update(names.loc[names.isin(required) & ~valid])
    arithmetic = amounts.get("estat_validacio_aritmetica", pd.Series(index=amounts.index, dtype="object"))
    structural_missing.update(names.loc[names.isin(required) & arithmetic.eq("diferencia_revisable")])
    structural_resolved = required - structural_missing
    # Un estructural fora del perfil deixa un possible solapament. Els
    # agregats verificats PVPC i el subtotal variable de gas ja tenen detall.
    aggregates = set(PVPC_AGGREGATE) if regime == "PVPC" else {"terme_variable"}
    structural_missing.update(names.loc[
        valid & amounts["classe_economica"].eq(STRUCTURAL) & ~names.isin(required | aggregates)
    ])
    recurring = set(names.loc[amounts["classe_economica"].eq(RECURRING)])
    recurring_missing = set(names.loc[names.isin(recurring) & ~valid])
    recurring_missing.update(names.loc[names.isin(recurring) & arithmetic.eq("diferencia_revisable")])
    unknown = amounts["classe_economica"].eq(UNKNOWN) | amounts["classe_economica"].isna()
    unknown = unknown & (~states.isin(_ABSENCE_STATES)) & (valid | names.isin(CONDITIONAL_NAMES))
    unknown_names = set(names.loc[unknown])
    # La manca d'una fila de control no equival a una absència observada.
    expected_conditionals = CONDITIONAL_NAMES if regime != "PVPC" else CONDITIONAL_NAMES - {"interessos_moratoris"}
    unknown_names.update(expected_conditionals - set(names))
    scope = set(group["motius_abast_detall_economic"].dropna().astype("string").str.split("|").explode())
    issues = scope & {
        "linies_economiques_no_assignades", "duplicats_o_solapaments",
        "subtotal_gas_no_conciliat", "subtotal_fiscal_no_conciliat",
        "subtotal_no_conciliat:terme_potencia", "subtotal_no_conciliat:terme_energia",
    }
    return {
        "structural": structural_resolved, "structural_missing": structural_missing,
        "recurring": recurring, "recurring_missing": recurring_missing,
        "unknown": unknown_names, "issues": issues, "amounts": amounts,
    }


def preparar_context_cost_ordinari(components_df, *, servei, data_origen, politica_disponibilitat):
    """Resol el contracte del règim vigent i manté els ajustos documentats a part."""
    from integracio_models_explicatius import adaptar_unitats_mas09_per_model, seleccionar_regim_i_contracte_asof

    if politica_disponibilitat not in POLICIES:
        raise ValueError(f"politica_disponibilitat ha de ser una de {POLICIES}")
    trace = {
        "estat_cost_ordinari": "no_disponible", "tipus_estimacio_economica": "cap",
        "import_ordinari_estimat_eur": None, "import_extraordinari_estimat_eur": None,
        "import_total_estimat_eur": None, "estat_ajustos_extraordinaris": "sense_estimacio_prospectiva",
        "motiu_import_total": "ajustos_extraordinaris_futurs_sense_estimacio",
        "motiu_cost_ordinari": "evidencia_mas09_ordinaria_absent_o_legacy",
        "estat_contracte_cost_ordinari": "pendent", "estat_parametres_cost_ordinari": "no_avaluats",
        "components_estructurals_resolts": (), "components_estructurals_no_resolts": (),
        "components_recurrents": (), "components_recurrents_no_resolts": (),
        "components_extraordinaris_no_estimats": (), "components_naturalesa_no_determinada": (),
        "ajustos_extraordinaris_documentats_asof": (), "documents_contracte_ordinari_asof": (),
        "data_origen_cost_ordinari": pd.Timestamp(data_origen),
        "politica_disponibilitat_cost_ordinari": politica_disponibilitat, "pagament_confirmat": False,
    }
    context = {"trace": trace, "mostra": pd.DataFrame(), "components_requerits": ()}
    schema = {
        "servei", "companyia", "regim_tarifari", "plantilla_id", "document_id", "data_emissio",
        "component", "rol_valor", "origen_seccio", "estat_documental_component", "classe_economica",
        "evidencia_classe_economica", "motius_abast_detall_economic", "naturalesa_documental", "valor_numeric",
    }
    if not isinstance(components_df, pd.DataFrame) or not schema.issubset(components_df):
        return context
    source = adaptar_unitats_mas09_per_model(components_df)
    source = source.loc[source["servei"].astype("string").str.casefold().eq(servei.casefold())]
    visible = _known_documents(source, origin=pd.Timestamp(data_origen), policy=politica_disponibilitat)
    extraordinary = visible.loc[visible["classe_economica"].eq(EXTRAORDINARY)]
    trace["ajustos_extraordinaris_documentats_asof"] = tuple(
        extraordinary.loc[extraordinary["estat_documental_component"].isin(_VALUE_STATES), [
            "document_id", "component", "valor_numeric", "data_model_ordinari",
            "naturalesa_documental", "evidencia_classe_economica",
        ]].to_dict("records")
    )
    trace["components_extraordinaris_no_estimats"] = tuple(sorted(set(extraordinary["component"])))
    audit = preparar_mostra_components_asof(
        visible, servei=servei, data_origen=data_origen, politica_disponibilitat=politica_disponibilitat,
    )
    contractual = audit["detall"].loc[audit["detall"]["motiu_no_apte_asof"].isin((
        "", "valor_component_absent_o_invalid",
    ))]
    selected = seleccionar_regim_i_contracte_asof(
        contractual, servei=servei, data_origen=data_origen, politica_disponibilitat=politica_disponibilitat,
    )
    regime, company = selected.get("regim_tarifari"), selected.get("companyia_asof")
    trace.update({"regim_cost_ordinari": regime, "companyia_cost_ordinari": company})
    contract = _PROFILE.get((servei, regime, company))
    if contract is None:
        trace["motiu_cost_ordinari"] = "regim_ordinari_vigent_no_identificat_o_fora_abast"
        return context
    template, required = contract
    latest_by_id = contractual.groupby("document_id")["data_model_ordinari"].transform("max")
    latest = contractual.loc[latest_by_id.eq(selected.get("data_regim_asof"))]
    if latest.empty or not latest["plantilla_id"].eq(template).all():
        trace["motiu_cost_ordinari"] = "perfil_ordinari_no_acreditat_a_l_origen"
        return context
    groups = latest.groupby("document_id")
    inspections = [_inspect_contract(group, required, regime=regime) for _, group in groups]
    trace["documents_contracte_ordinari_asof"] = tuple(groups.groups)
    trace["data_contracte_ordinari_asof"] = selected["data_regim_asof"]
    for field, role in (
        ("components_estructurals_resolts", "structural"),
        ("components_estructurals_no_resolts", "structural_missing"),
        ("components_recurrents", "recurring"), ("components_recurrents_no_resolts", "recurring_missing"),
        ("components_naturalesa_no_determinada", "unknown"),
    ):
        trace[field] = tuple(sorted(set.union(*(item[role] for item in inspections))))
    trace["components_estructurals_resolts"] = tuple(
        name for name in trace["components_estructurals_resolts"]
        if name not in trace["components_estructurals_no_resolts"]
    )
    contracts = {frozenset(item["structural"] | item["recurring"]) for item in inspections}
    blockers = sorted(set.union(*(item["issues"] for item in inspections)))
    for role, reason in (
        ("structural_missing", "estructurals_no_resolts"), ("recurring_missing", "recurrents_no_resolts"),
        ("unknown", "naturalesa_components_no_resolta"),
    ):
        if any(item[role] for item in inspections):
            blockers.append(reason)
    if len(contracts) != 1:
        blockers.append("contractes_ordinaris_discrepants_a_data_maxima")
    if blockers:
        trace["motiu_cost_ordinari"] = "|".join(blockers)
        return context

    historical = contractual.loc[contractual["regim_tarifari"].eq(regime) & contractual["plantilla_id"].eq(template)
                                 & contractual["companyia"].eq(company)]
    names = next(iter(contracts))
    ordinary_groups = []
    for _, group in historical.groupby("document_id"):
        observed = _inspect_contract(group, required, regime=regime)
        if (observed["structural"] | observed["recurring"] != names
                or any(observed[key] for key in ("structural_missing", "recurring_missing", "unknown", "issues"))):
            continue
        if group["motius_abast_detall_economic"].astype("string").str.contains(
            "total_documental_no_conciliat|ambiguitat_o_discrepancia_documental", na=False,
        ).any():
            continue
        extra_rows = observed["amounts"].loc[observed["amounts"]["classe_economica"].eq(EXTRAORDINARY)]
        if not extra_rows.empty and extra_rows["estat_documental_component"].isin(_VALUE_STATES | {"ambigu_documental"}).any():
            continue
        amounts = observed["amounts"].loc[lambda frame: frame["component"].isin(names)]
        factors = pd.to_numeric(amounts.get("factor_multiplicatiu"), errors="coerce")
        if isinstance(factors, pd.Series) and not factors.dropna().eq(1).all():
            continue
        fiscal = group.loc[group["component"].isin(("base_imposable", "percentatge_iva", "percentatge_impost_electric"))]
        ordinary_groups.append(pd.concat([amounts, fiscal]))
    context["mostra"] = pd.concat(ordinary_groups, ignore_index=True) if ordinary_groups else historical.iloc[0:0]
    context["components_requerits"] = tuple(sorted(names))
    trace["estat_contracte_cost_ordinari"] = "components_ordinaris_identificats_asof"
    trace["documents_parametres_ordinaris_asof"] = tuple(sorted(context["mostra"]["document_id"].unique()))
    trace["motiu_cost_ordinari"] = ""
    return context


def estimar_cost_ordinari_asof(context, consums_asof_df, *, servei, consum_fisic, dies_prevists,
                               minim_documents=3):
    """Projecta cost ordinari, condicionat al consum i calendari estimats pel caller."""
    from integracio_models_explicatius import _finite, _unit_token, estimar_import_documental_asof

    trace = context["trace"].copy()
    trace["estat_consum_cost_ordinari"] = consum_fisic.get("estat", "driver_fisic_proporcionat")
    trace["motiu_consum_cost_ordinari"] = consum_fisic.get("motiu")
    required = context["components_requerits"]
    if not required:
        return trace
    trace["procedencia_cost_ordinari"] = {
        "consum": consum_fisic.get("estrategia"), "economia": "mas09_contracte_i_parametres_asof",
    }
    quantity = _finite(consum_fisic.get("consum_previst"))
    unit = _unit_token(consum_fisic.get("unitat"))
    if quantity is None or quantity < 0 or unit != "kwh" or dies_prevists <= 0:
        trace["motiu_cost_ordinari"] = "consum_fisic_kwh_o_dies_prevists_absents"
        return trace
    physical = vincular_components_amb_consums_fisics(context["mostra"], consums_asof_df)["components"]
    trace["components_ordinaris_estimats"] = ()
    full_volume = ("terme_variable_tram", "impost_hidrocarburs") if servei == "Gas" else ("cost_energia",)
    partition = () if servei == "Gas" else _PVPC_ENERGY
    valid = []
    for _, group in physical.groupby("document_id"):
        if not group["aptitud_consum_fisic_enllac"].all():
            continue
        total = group.get("consum_enllac_consum_model_normalitzat", pd.Series(dtype=float)).dropna().unique()
        units = group.get("consum_enllac_unitat_consum_model", pd.Series(dtype=str)).map(_unit_token).unique()
        if len(total) != 1 or set(units) != {"kwh"}:
            continue
        selections = [(name,) for name in full_volume] + ([partition] if partition else [])
        for selection in selections:
            line_items = group.loc[group["component"].isin(selection)]
            calculated = pd.to_numeric(line_items["quantitat"], errors="coerce")
            compatible = (
                not calculated.empty and calculated.notna().all() and calculated.ge(0).all()
                and line_items["unitat_quantitat"].map(_unit_token).eq("kwh").all()
                and not line_items.duplicated(["component", "tram_id"]).any()
                and math.isclose(float(calculated.sum()), float(total[0]), rel_tol=0, abs_tol=0.001)
            )
            if not compatible:
                break
        else:
            valid.append(group)
    if len(valid) < minim_documents:
        trace["motiu_cost_ordinari"] = "enllac_i_quantitats_fisiques_compatibles_insuficients"
        return trace
    eligible = pd.concat(valid, ignore_index=True)
    quantities = dict.fromkeys(full_volume, quantity)
    if partition:
        distribution = estimar_distribucio_consum_per_components_asof(
            eligible, servei=servei, components_requerits=partition, consum_total_previst=quantity,
            unitat_consum="kwh", data_origen=trace["data_origen_cost_ordinari"],
            politica_disponibilitat=trace["politica_disponibilitat_cost_ordinari"],
            regim_tarifari=trace["regim_cost_ordinari"], minim_documents=minim_documents,
        )
        if distribution["estat"] != "distribucio_empirica_asof":
            trace["motiu_cost_ordinari"] = f"distribucio_pvpc_no_acreditada:{distribution['motiu']}"
            return trace
        quantities.update(distribution["components"].set_index("component")["consum_component_previst"].to_dict())
    economics = estimar_import_documental_asof(
        eligible, eligible, servei=servei, data_origen=trace["data_origen_cost_ordinari"],
        politica_disponibilitat=trace["politica_disponibilitat_cost_ordinari"],
        regim_tarifari=trace["regim_cost_ordinari"], companyia=trace["companyia_cost_ordinari"],
        components_requerits=required, consum_previst=quantity, unitat_consum="kwh", dies_prevists=dies_prevists,
        minim_documents=minim_documents, quantitats_consum_acreditades=quantities,
    )
    trace.update({
        "estat_parametres_cost_ordinari": economics["estat_import"],
        "components_ordinaris_estimats": economics["components_estimats"],
        "motiu_cost_ordinari": economics["motiu_import_no_disponible"],
        "quantitats_facturables_ordinaries": quantities,
        "procedencia_parametres_ordinaris": economics["parametres_seleccionats"],
        "bases_fiscals_ordinaries_previstes": economics["bases_fiscals_previstes"],
        "documents_drivers_ordinaris_asof": tuple(sorted(eligible["document_id"].unique())),
    })
    if economics["estat_import"] == "explicativa_completa":
        trace.update({
            "estat_cost_ordinari": "ordinari_complet", "tipus_estimacio_economica": "ordinaria_explicativa",
            "import_ordinari_estimat_eur": economics["import_factura_estimat_eur"],
        })
    return trace
