"""Evidència documental i classificació econòmica del candidat ordinari."""

from __future__ import annotations

import re

import pandas as pd


STRUCTURAL = "estructural"
RECURRING = "condicional_recurrent_acreditat"
EXTRAORDINARY = "extraordinari"
UNKNOWN = "naturalesa_no_determinada"

GAS_REQUIRED = (
    "terme_fix", "terme_variable_tram", "impost_hidrocarburs", "lloguer_comptador", "iva",
)
PVPC_REQUIRED = (
    "terme_potencia", "terme_energia", "cost_energia", "bo_social",
    "lloguer_comptador", "impost_electric", "iva",
)
CONDITIONAL_NAMES = {"regularitzacio", "abonament", "interessos_moratoris", "descompte", "altres_carregs"}
PVPC_TRANCHE = re.compile(r"(?:potencia|energia)_pvpc_(?:p[123]|tram_sense_etiqueta)")
PVPC_AGGREGATE = {
    "terme_potencia": ("potencia_pvpc_", ()),
    "terme_energia": ("energia_pvpc_", ("cost_energia",)),
}
_STRUCTURAL_NAMES = set(GAS_REQUIRED + PVPC_REQUIRED) | {
    "potencia_punta", "potencia_valle", "energia_happy", "energia_resto",
    "energia_punta", "energia_llano", "energia_valle", "terme_variable",
}
_DETAIL_HEADER = re.compile(r"(?i)^(?:detalle (?:de tu|de la) factura|detall de la factura)\s*:?$")
_PVPC_POWER_HEADER = re.compile(r"(?i)^facturaci[oó]n\s+por\s+potencia\s+contratada\b")
_PVPC_ENERGY_HEADER = re.compile(r"(?i)^facturaci[oó]n\s+por\s+energ[ií]a\s+consumida\b")
_GAS_AMOUNT_HEADER = re.compile(r"(?i)^importe\s*:?$")
_GAS_READINGS_HEADER = re.compile(r"(?i)^tus\s+[uú]ltimas\s+lecturas\s+y\s+consumos\s+de\s+gas\s*:?$")
_SECTION_LABEL = re.compile(
    r"(?i)^(?:consumo gas|otros conceptos (?:de )?gas|impuestos|impostos|"
    r"importe por peajes de transporte y distribuci[oó]n y cargos|P[123](?:\s*\([^)]*\))?)\s*:?$"
)
_INVOICE_CLOSING = re.compile(r"(?i)^(?:total a pagar|total (?:importe )?factura|import total)\b")
_AMOUNT_MARKER = re.compile(r"(?i)€|\bEUR\b")
_UNLABELLED_MONETARY_DETAIL = re.compile(
    r"(?i)^(?:cargos?|ajuste|compensaci[oó]n|bonificaci[oó]n|descuento|penalizaci[oó]n)\b"
    r".*\d+[,.]\d{2}(?!\d)"
)
_EVIDENCE_PATTERNS = {
    "regularitzacio": (
        EXTRAORDINARY, "ajust_retrospectiu_documentat",
        re.compile(r"(?i)^(?:regularizaci[oó]n|regularitzaci[oó]|ajuste|ajust)\s+(?:de|por|d[e']|per)\s+"
                   r"(?:per[ií]odos? anterior(?:es)?|period[e]s? anteriors?|lectura anterior|factura anterior)\b"),
    ),
    "abonament": (
        EXTRAORDINARY, "abonament_rectificatiu_documentat",
        re.compile(r"(?i)^(?:abono|abonament|devoluci[oó]n)\s+(?:por|per)\s+(?:rectificaci[oó]|regularizaci[oó])"),
    ),
    "descompte": (
        RECURRING, "recurrencia_contractual_explicita",
        re.compile(r"(?i)^(?:descuento|descompte|bonificaci[oó]n?)\s+contractual\s+(?:recurrente|recurrent)\b"),
    ),
}


def classificar_component_economic(name: str, source_line: str = "") -> tuple[str, str]:
    if name in _STRUCTURAL_NAMES or PVPC_TRANCHE.fullmatch(name):
        return STRUCTURAL, "perfil_component_ordinari"
    if name == "interessos_moratoris":
        return EXTRAORDINARY, "interessos_de_mora"
    specific = _EVIDENCE_PATTERNS.get(name)
    if specific and specific[2].search(source_line.strip()):
        return specific[0], specific[1]
    return UNKNOWN, "evidencia_de_naturalesa_insuficient"


def _sum_rows(frame):
    values = pd.to_numeric(frame["valor_numeric"], errors="coerce")
    return None if values.empty or values.isna().any() else float(values.sum())


def _matches(left, right):
    return left is not None and right is not None and abs(left - right) <= 0.005


def _detail_bounds(by_page, template):
    candidates = []
    for page, page_lines in by_page.items():
        lines = [line.strip() for line in page_lines]
        headers = [i for i, line in enumerate(lines) if _DETAIL_HEADER.fullmatch(line)]
        if template == "plantilla-energia-xxi-pvpc":
            power = [i for i, line in enumerate(lines) if _PVPC_POWER_HEADER.match(line)]
            energy = [i for i, line in enumerate(lines) if _PVPC_ENERGY_HEADER.match(line)]
            if len(power) != 1 or len(energy) != 1 or power[0] >= energy[0]:
                continue
            start = headers[0] if headers else power[0]
            if len(headers) > 1 or start > power[0]:
                continue
            last_section = energy[0]
        elif len(headers) == 1:
            start = last_section = headers[0]
        else:
            continue
        ends = [i for i, line in enumerate(lines) if i > start and _INVOICE_CLOSING.match(line)]
        if len(ends) != 1 or ends[0] <= last_section:
            continue
        if template == "plantilla-naturgy-gas-ordinaria-v1" and any(
            _GAS_READINGS_HEADER.fullmatch(line) for line in lines[start + 1:ends[0]]
        ):
            continue
        candidates.append((page, start + 1, ends[0] + 1))
    return candidates[0] if len(candidates) == 1 else None


def documentar_evidencia_economica(
    components, pages, assigned_by_page, reconstruction, *, auditoria_no_assignades=None,
):
    """Acota l'absència a un detall ordinari verificat i conserva només codis i coordenades."""
    for column in ("classe_economica", "evidencia_classe_economica"):
        components[column] = None
    by_page = {page: text.splitlines() for page, text in pages}
    for index, row in components.loc[components["rol_valor"].eq("component")].iterrows():
        lines = by_page.get(row["pagina"], next(iter(by_page.values())) if len(by_page) == 1 else [])
        number = row["linia_origen"]
        source = lines[int(number) - 1] if pd.notna(number) and 0 < int(number) <= len(lines) else ""
        if not source and row["component"] in _EVIDENCE_PATTERNS:
            # El lot conserva algunes etiquetes sense import només a la passada de document.
            matches = [
                line for text in by_page.values() for line in text
                if _EVIDENCE_PATTERNS[row["component"]][2].search(line.strip())
            ]
            source = matches[0] if len(by_page) == 1 and len(matches) == 1 else ""
        cls, evidence = classificar_component_economic(row["component"], source)
        components.loc[index, ["classe_economica", "evidencia_classe_economica"]] = cls, evidence

    template = reconstruction.get("plantilla_id")
    bounds = _detail_bounds(by_page, template)
    if bounds:
        page, _, end = bounds
        closing = (
            components["pagina"].eq(page) & components["linia_origen"].eq(end)
            & components["rol_valor"].eq("total") & components["estat_extraccio"].eq("extret")
        )
        if not closing.any():
            bounds = None
    first_detail_line = next(
        (i for i in range(bounds[1], bounds[2] - 1) if by_page[bounds[0]][i].strip()), None
    ) if bounds else None
    unassigned = 0
    unresolved_extraordinary = False
    for page, lines in by_page.items():
        covered = set(assigned_by_page.get(page, ()))
        for i, line in enumerate(lines):
            line = line.strip()
            inside = bounds and page == bounds[0] and bounds[1] < i + 1 < bounds[2]
            if (not line or i in covered or _SECTION_LABEL.fullmatch(line)
                    or (inside and template == "plantilla-naturgy-gas-ordinaria-v1"
                        and i == first_detail_line and _GAS_AMOUNT_HEADER.fullmatch(line))):
                continue
            if any(cls == EXTRAORDINARY and pattern.search(line)
                   for cls, _, pattern in _EVIDENCE_PATTERNS.values()):
                unresolved_extraordinary = True
                continue
            marker = bool(_AMOUNT_MARKER.search(line))
            unlabeled = bool(_UNLABELLED_MONETARY_DETAIL.search(line))
            if marker or unlabeled or inside:
                unassigned += 1
                if auditoria_no_assignades is not None:
                    auditoria_no_assignades.append({
                        "pagina": page, "linia_origen": i + 1,
                        "dins_detall": bool(inside),
                        "linia_relativa_a_obertura": i + 1 - bounds[1] if bounds and page == bounds[0] else None,
                        "marca_moneda": marker, "patro_carrec_sense_etiqueta": unlabeled,
                        "te_lletres": any(char.isalpha() for char in line),
                        "te_digits": any(char.isdigit() for char in line),
                        "linia_anterior_assignada": i - 1 in covered,
                        "linia_seguent_assignada": i + 1 in covered,
                    })

    reasons = []
    if not bounds:
        reasons.append("detall_sense_obertura_i_tancament_univocs_en_una_pagina")
    if reconstruction.get("naturalesa_documental") != "ordinaria":
        reasons.append("naturalesa_documental_no_ordinaria")
    if unassigned:
        reasons.append("linies_economiques_no_assignades")
    if unresolved_extraordinary:
        reasons.append("ajust_extraordinari_sense_import_inequivoc")
    monetary = components.loc[components["rol_valor"].isin(["component", "subtotal", "total"])]
    extracted = monetary.loc[monetary["estat_extraccio"].eq("extret")]
    if bounds:
        detail = extracted.loc[
            extracted["pagina"].eq(bounds[0])
            & pd.to_numeric(extracted["linia_origen"], errors="coerce").between(bounds[1], bounds[2])
        ]
    else:
        detail = extracted.iloc[0:0]
    additive = detail.loc[detail["rol_valor"].eq("component")]
    duplicate_details = additive.duplicated(
        ["component", "valor_numeric", "quantitat", "preu_unitari", "dies"]
    ).any()
    if (duplicate_details or reconstruction.get("components_repetits_ambigus")
            or reconstruction.get("components_energia_superposats_ambigus")):
        reasons.append("duplicats_o_solapaments")
    if (monetary["ambiguitat_efectiva"].fillna(False).any() or reconstruction.get("totals_ambigus")
            or monetary["estat_validacio_aritmetica"].eq("diferencia_revisable").any()):
        reasons.append("ambiguitat_o_discrepancia_documental")
    if reconstruction.get("coincidencia_monetaria") != "coincideix":
        reasons.append("total_documental_no_conciliat")
    required = set(reconstruction.get("components_obligatoris_contracte", ()))
    if not required or not required.issubset(set(additive["component"])):
        reasons.append("components_obligatoris_sense_detall")
    subtotals = []
    if template == "plantilla-naturgy-gas-ordinaria-v1":
        values = detail.loc[detail["component"].eq("base_imposable"), "valor_numeric"].dropna().unique()
        pretax = additive.loc[~additive["component"].isin(["iva", "terme_variable"])]
        pretax_amount = _sum_rows(pretax)
        if len(values) == 1 and _matches(float(values[0]), pretax_amount):
            subtotals.append("base_imposable_abans_iva")
        else:
            reasons.append("subtotal_fiscal_no_conciliat")
        gas_subtotal = detail.loc[detail["component"].eq("subtotal_gas"), "valor_numeric"].dropna().unique()
        if len(gas_subtotal) == 1 and _matches(float(gas_subtotal[0]), pretax_amount):
            subtotals.append("subtotal_gas")
        elif len(gas_subtotal):
            reasons.append("subtotal_gas_no_conciliat")
    elif template == "plantilla-energia-xxi-pvpc":
        if additive["component"].str.endswith("_tram_sense_etiqueta").any():
            reasons.append("trams_pvpc_sense_etiqueta_inequivoca")
        for aggregate, (prefix, other_names) in PVPC_AGGREGATE.items():
            section = additive.loc[additive["origen_seccio"].eq(f"detall_{prefix.split('_')[0]}")]
            parts = section.loc[section["component"].str.startswith(prefix) | section["component"].isin(other_names)]
            reference = section.loc[section["component"].eq(aggregate)]
            if len(reference) == 1 and _matches(_sum_rows(reference), _sum_rows(parts)):
                subtotals.append(aggregate)
            else:
                reasons.append(f"subtotal_no_conciliat:{aggregate}")
    else:
        reasons.append("perfil_abast_no_validat")
    ordinary_documented = (
        reconstruction.get("total_documental_eur")
        if not reasons and additive["classe_economica"].isin({STRUCTURAL, RECURRING}).all() else None
    )
    return {
        "estat_abast_detall_economic": "detall_ordinari_acreditat" if not reasons else "abast_insuficient",
        "motius_abast_detall_economic": "|".join(reasons),
        "abast_detall_economic": ":".join(map(str, bounds)) if bounds else None,
        "subtotals_detall_conciliats": "|".join(subtotals),
        "linies_economiques_no_assignades": unassigned,
        "import_ordinari_documentat_eur": ordinary_documented,
    }


def estat_documental_component(row, document, name, *, ambiguous=False):
    if ambiguous:
        return "ambigu_documental"
    if row.get("estat_extraccio") == "extret":
        return "zero_explictit" if row.get("estat_valor") == "zero_explictit" else "valor_documentat"
    if row.get("estat_condicional") == "no_aplicable_acreditat" or row.get("estat_extraccio") == "no_aplicable_acreditat":
        return "no_aplicable_acreditat"
    if (name in CONDITIONAL_NAMES and row.get("evidencia_condicional") == "sense_indici_condicional"
            and document.get("estat_abast_detall_economic") == "detall_ordinari_acreditat"):
        return "absencia_observada"
    return "absencia_indeterminada"
