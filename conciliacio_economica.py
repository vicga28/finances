"""Generació pura de candidats i hipòtesis de conciliació econòmica."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from decimal import Decimal, InvalidOperation
from itertools import combinations
import unicodedata

import pandas as pd

from normalitzacio_moviments import preparar_moviments_economics


VERSIO_ESQUEMA_CONCILIACIO = 2
TOLERANCIA_MONETARIA_EUR = Decimal("0.005")
MAX_ELEMENTS_GRUP_DEFAULT = 3
FINESTRA_TEMPORAL_DIES_DEFAULT = 90
MAX_SUBCONJUNTS_DEFAULT = 50_000
MAX_COMBINACIONS_DEFAULT = 50_000
MAX_HIPOTESIS_DEFAULT = 500
_FACTURES_REGULARITZACIO_ELECTRICA_MARC_2023 = {
    "PML301N0318885", "PML301N0326647", "PML301N0336012", "PML301N0313260",
}
REGLES_TEMPORALS_FASE24 = {
    "Aigua": {"base": "data_emissio", "min": 0, "max": 7},
    "Electricitat": {"base": "data_carrec_prevista", "min": 0, "max": 7,
                     "fallback_base": "data_emissio", "fallback_min": 0, "fallback_max": 15,
                     "dia_1_min": 0, "dia_1_max": 21},
    "Gas": {"base": "data_carrec_prevista", "min": -7, "max": 7},
}


def _absent(value) -> bool:
    if value is None:
        return True
    try:
        result = pd.isna(value)
        return bool(result) if not hasattr(result, "__len__") else False
    except (TypeError, ValueError):
        return False


def _decimal_finit(value) -> Decimal | None:
    if _absent(value) or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError):
        return None
    return result if result.is_finite() else None


def _data(value):
    if _absent(value):
        return pd.NaT
    try:
        return pd.to_datetime(value, errors="coerce")
    except (TypeError, ValueError, OverflowError):
        return pd.NaT


def _text(value) -> str:
    return "" if _absent(value) else str(value).strip()


def _clau(value) -> str:
    value = unicodedata.normalize("NFKD", _text(value).casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(value.split())


def _servei(value) -> str | None:
    key = _clau(value)
    return {
        "aigua": "Aigua", "agua": "Aigua", "water": "Aigua",
        "gas": "Gas", "gas natural": "Gas",
        "electricitat": "Electricitat", "electricidad": "Electricitat",
        "electric": "Electricitat", "llum": "Electricitat", "luz": "Electricitat",
        "wifi": "WiFi", "wi fi": "WiFi", "internet": "WiFi", "fibra": "WiFi",
    }.get(key)


def _boolea(value) -> bool:
    if _absent(value):
        return False
    if isinstance(value, str):
        return value.strip().casefold() in {"true", "1", "sí", "si", "yes"}
    try:
        return bool(value)
    except (TypeError, ValueError):
        return False


def _suma(values) -> Decimal | None:
    values = list(values)
    return sum(values, Decimal("0")) if values else None


def _mes_seguent_dia_u(date):
    if pd.isna(date):
        return pd.NaT
    month = int(date.month) + 1
    year = int(date.year)
    if month == 13:
        year += 1
        month = 1
    return pd.Timestamp(year=year, month=month, day=1)


def _diferencia_dies(later, earlier):
    if pd.isna(later) or pd.isna(earlier):
        return None
    return int((later.normalize() - earlier.normalize()).days)


def _mateix_mes(left, right) -> bool | None:
    if pd.isna(left) or pd.isna(right):
        return None
    return (left.year, left.month) == (right.year, right.month)


def _data_seguent_mes_dia_u(registre, documental) -> bool | None:
    if pd.isna(registre) or pd.isna(documental):
        return None
    return registre.normalize() == _mes_seguent_dia_u(documental)


def _referencia_temporal_document(row):
    due = _data(row.get("data_carrec_prevista"))
    if pd.notna(due):
        return due, "data_carrec_prevista"
    issue = _data(row.get("data_emissio"))
    if pd.notna(issue):
        return issue, "data_emissio_fallback"
    return pd.NaT, "no_disponible"


def _sumar_subconjunts(rows, max_elements, max_subconjunts):
    groups = []
    examined = 0
    limit_reached = False
    ordered = sorted(rows, key=lambda row: row["referencia"])
    for size in range(1, min(max_elements, len(ordered)) + 1):
        for group in combinations(ordered, size):
            if examined >= max_subconjunts:
                limit_reached = True
                return groups, examined, limit_reached
            examined += 1
            groups.append({
                "elements": group,
                "references": tuple(item["referencia"] for item in group),
                "amount": sum((item["amount"] for item in group), Decimal("0")),
                "dates": tuple(item["reference_date"] for item in group),
                "services": group[0]["service"],
                "signs": tuple(item["amount"] for item in group),
            })
    return groups, examined, limit_reached


def _has_mixed_sign(group) -> bool:
    return any(value > 0 for value in group["signs"]) and any(
        value < 0 for value in group["signs"]
    )


def _groups_within_amount(left_groups, right_groups, tolerance):
    ordered_right = sorted(right_groups, key=lambda group: (group["amount"], group["references"]))
    amounts = [group["amount"] for group in ordered_right]
    for left in left_groups:
        low = bisect_left(amounts, left["amount"] - tolerance)
        high = bisect_right(amounts, left["amount"] + tolerance)
        for index in range(low, high):
            yield left, ordered_right[index]


def generar_candidats_conciliacio(
    esdeveniments_df: pd.DataFrame | None,
    moviments_df: pd.DataFrame | None,
    *,
    tolerancia_eur= TOLERANCIA_MONETARIA_EUR,
    max_elements_grup: int = MAX_ELEMENTS_GRUP_DEFAULT,
    finestra_temporal_dies: int = FINESTRA_TEMPORAL_DIES_DEFAULT,
    max_subconjunts: int = MAX_SUBCONJUNTS_DEFAULT,
    max_combinacions: int = MAX_COMBINACIONS_DEFAULT,
    max_hipotesis: int = MAX_HIPOTESIS_DEFAULT,
) -> dict[str, object]:
    """Retorna candidats i diagnòstics; no assigna ni confirma cap pagament.

    Les referències ordinal són vàlides només dins d'aquesta execució. Els
    DataFrames d'entrada no es modifiquen i els identificadors documentals no
    s'utilitzen com a claus d'unió.
    """
    tolerance = _decimal_finit(tolerancia_eur)
    if tolerance is None or tolerance < 0:
        raise ValueError("La tolerància ha de ser un decimal finit no negatiu.")
    if not isinstance(max_elements_grup, int) or not 2 <= max_elements_grup <= 3:
        raise ValueError("max_elements_grup ha de ser 2 o 3.")
    if not isinstance(finestra_temporal_dies, int) or finestra_temporal_dies < 0:
        raise ValueError("La finestra temporal ha de ser un enter no negatiu.")
    if any(not isinstance(value, int) or value < 1 for value in (
        max_subconjunts, max_combinacions, max_hipotesis
    )):
        raise ValueError("Els límits de cerca han de ser enters positius.")

    events = (
        esdeveniments_df.copy(deep=True).reset_index(drop=True)
        if isinstance(esdeveniments_df, pd.DataFrame) else pd.DataFrame()
    )
    source_movements = (
        moviments_df.copy(deep=True)
        if isinstance(moviments_df, pd.DataFrame) else pd.DataFrame()
    )
    movements = preparar_moviments_economics(source_movements)
    movement_fields = movements.attrs.get("columnes_diagnostiques", {})

    document_rows = []
    excluded_documents = []
    unfit_documents = []
    for pos, (_, row) in enumerate(events.iterrows(), start=1):
        raw_amount = _decimal_finit(row.get("import_total"))
        duplicate_excluded = _boolea(row.get("duplicat_exclos"))
        service = _servei(row.get("servei"))
        classification = _clau(row.get("classificacio_document"))
        reasons = []
        if duplicate_excluded:
            reasons.append("duplicat_exclos")
        if service is None:
            reasons.append("servei_absent_o_no_identificat")
        if raw_amount is None:
            reasons.append("import_absent_invalid_o_no_finit")

        signed_amount = None
        negative_without_credit_evidence = False
        if raw_amount is not None:
            if classification == "abonament":
                signed_amount = -abs(raw_amount)
            else:
                signed_amount = raw_amount
                negative_without_credit_evidence = raw_amount < 0
        record = {
            "referencia_esdeveniment": pos,
            "factura_id": row.get("factura_id"),
            "fitxer_id": row.get("fitxer_id"),
            "hash_pdf": row.get("hash_pdf"),
            "numero_factura": row.get("numero_factura"),
            "companyia_document": row.get("companyia"),
            "servei": service,
            "classificacio_document": row.get("classificacio_document"),
            "causa_ajust_documental": row.get("causa_ajust_documental"),
            "import_total_original": row.get("import_total"),
            "import_signat_documental": signed_amount,
            "data_emissio": _data(row.get("data_emissio")),
            "data_carrec_prevista": _data(row.get("data_carrec_prevista")),
            "origen_data_carrec_prevista": row.get("origen_data_carrec_prevista"),
            "data_pagament_real": _data(row.get("data_pagament_real")),
            "duplicat_exclos": duplicate_excluded,
            "possible_duplicat": _boolea(row.get("possible_duplicat")),
            "motiu_duplicat": row.get("motiu_duplicat"),
            "motiu_duplicat_manual": row.get("motiu_duplicat_manual"),
            "motiu_duplicat_automatic": row.get("motiu_duplicat_automatic"),
            "motiu_duplicat_llegat": row.get("motiu_duplicat_llegat"),
            "estat_validacio": row.get("estat_validacio"),
            "estat_classificacio_documental": row.get("estat_classificacio_documental"),
            "revisar_sign_negatiu_sense_abonament": negative_without_credit_evidence,
            "apte": not reasons,
            "motiu_no_apte": "; ".join(reasons),
            "_amount": signed_amount,
            "_date": _referencia_temporal_document(row)[0],
            "_date_source": _referencia_temporal_document(row)[1],
        }
        if duplicate_excluded:
            excluded_documents.append(record.copy())
        elif reasons:
            unfit_documents.append(record.copy())
        else:
            document_rows.append(record)

    movement_rows = []
    excluded_movements = []
    unfit_movements = []
    for pos in range(len(movements)):
        row = movements.iloc[pos]

        def movement_value(key):
            column = movement_fields.get(key)
            return row.get(column) if column and column in movements.columns else None

        raw_amount = _decimal_finit(row.get("Import"))
        signed_amount = _decimal_finit(movement_value("import_signe"))
        raw_sign = _text(movement_value("signe")).casefold()
        status_import = _text(movement_value("estat_import"))
        status_date = _text(movement_value("estat_data"))
        service = _servei(movement_value("servei"))
        service_hints = _text(movement_value("serveis"))
        sense = _text(movement_value("sentit"))
        # Ignore unrelated personal movements; retain canonical or ambiguous
        # service candidates so they can be reviewed without exposing all DATA.
        if service is None and not service_hints:
            continue
        reasons = []
        negative_raw = raw_amount is not None and raw_amount < 0
        if status_import != "valid" or raw_amount is None:
            reasons.append("import_absent_invalid_o_no_finit")
        if negative_raw:
            reasons.append("import_original_negatiu_revisar")
        if service is None:
            reasons.append("servei_absent_ambigu_o_no_identificat")
        if sense not in {"entrada", "sortida"} or signed_amount is None:
            reasons.append("sentit_economic_no_determinat")

        record = {
            "referencia_moviment": movement_value("referencia"),
            "data_registre_economic": _data(movement_value("data")),
            "data_registre_economic_status": status_date,
            "Import_original": row.get("Import"),
            "import_normalitzat_original": movement_value("import"),
            "import_amb_signe_economic": signed_amount,
            "signe_original": raw_sign,
            "import_original_negatiu": negative_raw,
            "Tipus": row.get("Tipus"),
            "Categoria": row.get("Categoria"),
            "Concepte": row.get("Concepte"),
            "Concepte_original": row.get(
                "_fase24_concepte_original", row.get("Concepte")
            ),
            "data_registre_economic_original": _data(
                row.get("_fase24_data_registre_original")
            ) if "_fase24_data_registre_original" in row.index else _data(movement_value("data")),
            "id_correccio_manual": row.get("_fase24_id_correccio"),
            "motiu_correccio_manual": row.get("_fase24_motiu_correccio"),
            "estat_correccio_manual": row.get("_fase24_estat_correccio"),
            "Obs": row.get("Obs"),
            "servei": service,
            "serveis_candidats": service_hints,
            "sentit_economic": sense,
            "tipus_candidat_servei": movement_value("prioritat_servei"),
            "apte": not reasons,
            "motiu_no_apte": "; ".join(reasons),
            "_amount": signed_amount,
            "_date": _data(movement_value("data")),
        }
        if reasons:
            unfit_movements.append(record.copy())
        else:
            movement_rows.append(record)

    candidates = []
    document_degree = {row["referencia_esdeveniment"]: 0 for row in document_rows}
    movement_degree = {row["referencia_moviment"]: 0 for row in movement_rows}
    for document in document_rows:
        for movement in movement_rows:
            if document["servei"] != movement["servei"]:
                continue
            difference = document["_amount"] - movement["_amount"]
            if abs(difference) > tolerance:
                continue
            due = document["data_carrec_prevista"]
            issue = document["data_emissio"]
            registered = movement["data_registre_economic"]
            due_lag = _diferencia_dies(registered, due)
            issue_lag = _diferencia_dies(registered, issue)
            due_next_month = _data_seguent_mes_dia_u(registered, due)
            issue_next_month = _data_seguent_mes_dia_u(registered, issue)
            candidates.append({
                "referencia_esdeveniment": document["referencia_esdeveniment"],
                "factura_id": document["factura_id"],
                "fitxer_id": document["fitxer_id"],
                "hash_pdf": document["hash_pdf"],
                "numero_factura": document["numero_factura"],
                "companyia_document": document["companyia_document"],
                "motiu_duplicat": document["motiu_duplicat"],
                "motiu_duplicat_manual": document["motiu_duplicat_manual"],
                "motiu_duplicat_automatic": document["motiu_duplicat_automatic"],
                "motiu_duplicat_llegat": document["motiu_duplicat_llegat"],
                "referencia_moviment": movement["referencia_moviment"],
                "servei": document["servei"],
                "classificacio_document": document["classificacio_document"],
                "causa_ajust_documental": document["causa_ajust_documental"],
                "import_total_original": document["import_total_original"],
                "import_signat_documental": document["_amount"],
                "import_moviment_original": movement["Import_original"],
                "import_amb_signe_economic": movement["_amount"],
                "servei_moviment_original": movement["Concepte_original"],
                "data_registre_economic_original": movement[
                    "data_registre_economic_original"
                ],
                "id_correccio_manual": movement["id_correccio_manual"],
                "motiu_correccio_manual": movement["motiu_correccio_manual"],
                "estat_correccio_manual": movement["estat_correccio_manual"],
                "diferencia_import_eur": difference,
                "data_registre_economic": registered,
                "data_carrec_prevista": due,
                "origen_data_carrec_prevista": document["origen_data_carrec_prevista"],
                "data_emissio": issue,
                "procedencia_data_temporal_document": document["_date_source"],
                "desfasament_dies_vs_carrec": due_lag,
                "desfasament_dies_vs_emissio": issue_lag,
                "coincideix_mes_carrec": _mateix_mes(registered, due),
                "coincideix_data_carrec": (
                    registered.normalize() == due.normalize()
                    if pd.notna(registered) and pd.notna(due) else None
                ),
                "registre_dia_1_mes_seguent_carrec": due_next_month,
                "coincideix_mes_emissio": _mateix_mes(registered, issue),
                "coincideix_data_emissio": (
                    registered.normalize() == issue.normalize()
                    if pd.notna(registered) and pd.notna(issue) else None
                ),
                "registre_dia_1_mes_seguent_emissio": issue_next_month,
                "import_document_negatiu_sense_abonament": document[
                    "revisar_sign_negatiu_sense_abonament"
                ],
                "tipus_candidat": "individual_per_servei_i_import_signat",
                "candidats_factura": None,
                "candidats_moviment": None,
                "cardinalitat": None,
                "requereix_revisio": document["revisar_sign_negatiu_sense_abonament"],
                "confirmacio_pagament": False,
            })
            document_degree[document["referencia_esdeveniment"]] += 1
            movement_degree[movement["referencia_moviment"]] += 1

    for candidate in candidates:
        doc_count = document_degree[candidate["referencia_esdeveniment"]]
        mov_count = movement_degree[candidate["referencia_moviment"]]
        candidate["candidats_factura"] = doc_count
        candidate["candidats_moviment"] = mov_count
        if doc_count == 1 and mov_count == 1:
            cardinality = "univic_dos_costats"
        elif doc_count == 1:
            cardinality = "univic_només_des_de_factura"
        elif mov_count == 1:
            cardinality = "univic_només_des_de_moviment"
        else:
            cardinality = "multiple_ambdos_costats"
        candidate["cardinalitat"] = cardinality
        candidate["requereix_revisio"] = bool(
            candidate["requereix_revisio"] or cardinality != "univic_dos_costats"
        )

    candidate_df = pd.DataFrame(candidates)
    if candidate_df.empty:
        candidate_df = pd.DataFrame(columns=[
            "referencia_esdeveniment", "referencia_moviment", "servei",
            "import_total_original", "import_signat_documental",
            "import_moviment_original", "import_amb_signe_economic",
            "diferencia_import_eur", "data_registre_economic",
            "data_carrec_prevista", "data_emissio", "desfasament_dies_vs_carrec",
            "desfasament_dies_vs_emissio", "cardinalitat", "requereix_revisio",
            "confirmacio_pagament",
        ])

    document_degree_all = {
        row["referencia_esdeveniment"]: document_degree.get(row["referencia_esdeveniment"], 0)
        for row in document_rows
    }
    movement_degree_all = {
        row["referencia_moviment"]: movement_degree.get(row["referencia_moviment"], 0)
        for row in movement_rows
    }
    documents_without = [row for row in document_rows if not document_degree_all[row["referencia_esdeveniment"]]]
    movements_without = [row for row in movement_rows if not movement_degree_all[row["referencia_moviment"]]]

    all_document_records = document_rows + unfit_documents + excluded_documents
    all_movement_records = movement_rows + unfit_movements
    coverage = []
    services = sorted({
        row["servei"]
        for row in document_rows + excluded_documents + unfit_documents + movement_rows + unfit_movements
        if row.get("servei")
    })
    for service in services:
        docs = [row for row in document_rows if row["servei"] == service]
        excluded_docs = [row for row in excluded_documents if row["servei"] == service]
        unfit_docs = [row for row in unfit_documents if row["servei"] == service]
        movs = [row for row in movement_rows if row["servei"] == service]
        unfit_movs = [row for row in unfit_movements if row["servei"] == service]
        candidates_for_service = candidate_df.loc[candidate_df["servei"].eq(service)] if not candidate_df.empty else candidate_df
        coverage.append({
            "servei": service,
            "documents_aptes": len(docs),
            "documents_exclosos_duplicats": len(excluded_docs),
            "documents_no_aptes": len(unfit_docs),
            "moviments_aptes": len(movs),
            "moviments_no_aptes": len(unfit_movs),
            "documents_amb_candidat": sum(document_degree_all[row["referencia_esdeveniment"]] > 0 for row in docs),
            "moviments_amb_candidat": sum(movement_degree_all[row["referencia_moviment"]] > 0 for row in movs),
            "documents_sense_candidat": sum(document_degree_all[row["referencia_esdeveniment"]] == 0 for row in docs),
            "moviments_sense_candidat": sum(movement_degree_all[row["referencia_moviment"]] == 0 for row in movs),
            "parelles_candidates": len(candidates_for_service),
            "parelles_univoces_dos_costats": int(candidates_for_service["cardinalitat"].eq("univic_dos_costats").sum()) if not candidates_for_service.empty else 0,
        })

    temporal_rows = []
    day1_rows = []
    for candidate in candidates:
        category = candidate["cardinalitat"]
        for basis, lag_key, month_key, same_date_key, next_key in (
            ("data_carrec_prevista", "desfasament_dies_vs_carrec", "coincideix_mes_carrec", "coincideix_data_carrec", "registre_dia_1_mes_seguent_carrec"),
            ("data_emissio", "desfasament_dies_vs_emissio", "coincideix_mes_emissio", "coincideix_data_emissio", "registre_dia_1_mes_seguent_emissio"),
        ):
            lag = candidate[lag_key]
            if lag is not None:
                temporal_rows.append({
                    "servei": candidate["servei"], "base_documental": basis,
                    "cardinalitat": category, "desfasament_dies": lag,
                    "coincideix_mes": candidate[month_key],
                    "coincideix_data": candidate[same_date_key],
                })
            if candidate[next_key] is True:
                day1_rows.append({
                    "referencia_esdeveniment": candidate["referencia_esdeveniment"],
                    "referencia_moviment": candidate["referencia_moviment"],
                    "servei": candidate["servei"], "base_documental": basis,
                    "data_referencia_document": candidate[basis],
                    "data_registre_economic": candidate["data_registre_economic"],
                    "desfasament_dies": candidate[lag_key],
                    "import_signat_documental": candidate["import_signat_documental"],
                    "import_amb_signe_economic": candidate["import_amb_signe_economic"],
                    "cardinalitat": category,
                    "possible_desplacament_no_confirmat": True,
                })
    temporal_df = pd.DataFrame(temporal_rows)
    if temporal_df.empty:
        temporal_summary = pd.DataFrame(columns=[
            "servei", "base_documental", "cardinalitat", "parelles",
            "mitjana_dies", "mediana_dies", "q25_dies", "q75_dies",
            "min_dies", "max_dies", "coincideix_mes", "coincideix_data",
        ])
    else:
        temporal_summary = temporal_df.groupby(
            ["servei", "base_documental", "cardinalitat"], dropna=False, sort=True
        ).agg(
            parelles=("desfasament_dies", "size"),
            mitjana_dies=("desfasament_dies", "mean"),
            mediana_dies=("desfasament_dies", "median"),
            q25_dies=("desfasament_dies", lambda x: x.quantile(.25)),
            q75_dies=("desfasament_dies", lambda x: x.quantile(.75)),
            min_dies=("desfasament_dies", "min"), max_dies=("desfasament_dies", "max"),
            coincideix_mes=("coincideix_mes", lambda x: int(x.eq(True).sum())),
            coincideix_data=("coincideix_data", lambda x: int(x.eq(True).sum())),
        ).reset_index()

    # Complex hypotheses use only unresolved or ambiguous eligible nodes.
    doc_candidates = {
        row["referencia_esdeveniment"]: row for row in document_rows
    }
    mov_candidates = {row["referencia_moviment"]: row for row in movement_rows}
    docs_complex = [
        {"referencia": row["referencia_esdeveniment"], "service": row["servei"],
         "amount": row["_amount"], "reference_date": row["_date"],
         "date_source": row["_date_source"], "source": row}
        for row in document_rows
        if document_degree_all[row["referencia_esdeveniment"]] != 1
    ]
    movs_complex = [
        {"referencia": row["referencia_moviment"], "service": row["servei"],
         "amount": row["_amount"], "reference_date": row["_date"],
         "date_source": "data_registre_economic", "source": row}
        for row in movement_rows
        if movement_degree_all[row["referencia_moviment"]] != 1
    ]
    complex_hypotheses = []
    complex_seen = set()
    search_metrics = {
        "subconjunts_documents_explorats": 0,
        "subconjunts_moviments_explorats": 0,
        "parelles_subconjunts_amb_import_coincident": 0,
        "combinacions_temporalment_no_avaluables": 0,
        "combinacions_fora_finestra": 0,
        "limit_subconjunts_assolit": False,
        "limit_combinacions_assolit": False,
        "limit_hipotesis_assolit": False,
    }
    doc_services = {}
    mov_services = {}
    for row in docs_complex:
        doc_services.setdefault(row["service"], []).append(row)
    for row in movs_complex:
        mov_services.setdefault(row["service"], []).append(row)

    for service in sorted(set(doc_services) & set(mov_services)):
        doc_groups, doc_seen, doc_limited = _sumar_subconjunts(
            doc_services[service], max_elements_grup, max_subconjunts
        )
        mov_groups, mov_seen, mov_limited = _sumar_subconjunts(
            mov_services[service], max_elements_grup, max_subconjunts
        )
        search_metrics["subconjunts_documents_explorats"] += doc_seen
        search_metrics["subconjunts_moviments_explorats"] += mov_seen
        search_metrics["limit_subconjunts_assolit"] |= doc_limited or mov_limited
        doc_by_size = {size: [g for g in doc_groups if len(g["elements"]) == size] for size in range(1, max_elements_grup + 1)}
        mov_by_size = {size: [g for g in mov_groups if len(g["elements"]) == size] for size in range(1, max_elements_grup + 1)}

        def iter_matching_groups():
            for size in range(2, max_elements_grup + 1):
                for left, right in _groups_within_amount(
                    doc_by_size[size], mov_by_size[1], tolerance
                ):
                    kind = "compensacio" if _has_mixed_sign(left) else "pagament_agrupat"
                    yield kind, left, right
                for left, right in _groups_within_amount(
                    doc_by_size[1], mov_by_size[size], tolerance
                ):
                    kind = "compensacio" if _has_mixed_sign(right) else "pagament_fraccionat"
                    yield kind, left, right
            for doc_size in range(2, max_elements_grup + 1):
                for mov_size in range(2, max_elements_grup + 1):
                    for left, right in _groups_within_amount(
                        doc_by_size[doc_size], mov_by_size[mov_size], tolerance
                    ):
                        if _has_mixed_sign(left) or _has_mixed_sign(right):
                            yield "compensacio", left, right

        for kind, document_group, movement_group in iter_matching_groups():
            if search_metrics["parelles_subconjunts_amb_import_coincident"] >= max_combinacions:
                search_metrics["limit_combinacions_assolit"] = True
                break
            search_metrics["parelles_subconjunts_amb_import_coincident"] += 1
            document_refs = document_group["references"]
            movement_refs = movement_group["references"]
            key = (kind, document_refs, movement_refs)
            if key in complex_seen:
                continue
            complex_seen.add(key)
            dates = [date for date in document_group["dates"] + movement_group["dates"] if pd.notna(date)]
            expected_date_count = len(document_refs) + len(movement_refs)
            if len(dates) != expected_date_count:
                search_metrics["combinacions_temporalment_no_avaluables"] += 1
                continue
            span_days = int((max(dates) - min(dates)).days)
            if span_days > finestra_temporal_dies:
                search_metrics["combinacions_fora_finestra"] += 1
                continue
            if len(complex_hypotheses) >= max_hipotesis:
                search_metrics["limit_hipotesis_assolit"] = True
                break
            document_sources = [item["source"] for item in document_group["elements"]]
            movement_sources = [item["source"] for item in movement_group["elements"]]
            complex_hypotheses.append({
                "tipus_hipotesi": kind,
                "estat": "hipotesi_revisable_no_resolta",
                "servei": service,
                "referencies_esdeveniment": document_refs,
                "factura_ids": tuple(source["factura_id"] for source in document_sources),
                "fitxer_ids": tuple(source["fitxer_id"] for source in document_sources),
                "referencies_moviment": movement_refs,
                "suma_imports_signats_documents": document_group["amount"],
                "suma_imports_signats_moviments": movement_group["amount"],
                "diferencia_import_eur": document_group["amount"] - movement_group["amount"],
                "dates_referencia_documents": tuple(document_group["dates"]),
                "dates_referencia_moviments": tuple(movement_group["dates"]),
                "referencies_temporals_documents": tuple(item["date_source"] for item in document_group["elements"]),
                "referencies_temporals_moviments": tuple(item["date_source"] for item in movement_group["elements"]),
                "desfasament_temporal_maxim_dies": span_days,
                "finestra_temporal_aplicada_dies": finestra_temporal_dies,
                "referencies_reutilitzables_en_altres_hipotesis": True,
            })
        if search_metrics["limit_combinacions_assolit"] or search_metrics["limit_hipotesis_assolit"]:
            break

    hypotheses_df = pd.DataFrame(complex_hypotheses, columns=[
        "tipus_hipotesi", "estat", "servei", "referencies_esdeveniment",
        "factura_ids", "fitxer_ids", "referencies_moviment",
        "suma_imports_signats_documents", "suma_imports_signats_moviments",
        "diferencia_import_eur", "dates_referencia_documents",
        "dates_referencia_moviments", "referencies_temporals_documents",
        "referencies_temporals_moviments",
        "desfasament_temporal_maxim_dies", "finestra_temporal_aplicada_dies",
        "referencies_reutilitzables_en_altres_hipotesis",
    ])
    search_metrics.update({
        "max_elements_per_costat": max_elements_grup,
        "finestra_temporal_dies": finestra_temporal_dies,
        "max_subconjunts_per_costat_i_servei": max_subconjunts,
        "max_combinacions_import_coincident": max_combinacions,
        "max_hipotesis_retornades": max_hipotesis,
        "hipotesis_retornades": len(hypotheses_df),
    })
    search_limits = pd.DataFrame([search_metrics])

    candidate_invoice_refs = set(candidate_df["referencia_esdeveniment"].tolist()) if not candidate_df.empty else set()
    candidate_movement_refs = set(candidate_df["referencia_moviment"].tolist()) if not candidate_df.empty else set()
    unique_edges = candidate_df.loc[candidate_df["cardinalitat"].eq("univic_dos_costats")] if not candidate_df.empty else candidate_df
    unique_doc_refs = set(unique_edges["referencia_esdeveniment"].tolist()) if not unique_edges.empty else set()
    unique_mov_refs = set(unique_edges["referencia_moviment"].tolist()) if not unique_edges.empty else set()
    unique_doc_amounts = [row["_amount"] for row in document_rows if row["referencia_esdeveniment"] in unique_doc_refs]
    unique_mov_amounts = [row["_amount"] for row in movement_rows if row["referencia_moviment"] in unique_mov_refs]
    reconciliation = pd.DataFrame([{
        "documents_originals": len(events),
        "documents_exclosos_duplicats": len(excluded_documents),
        "documents_no_aptes": len(unfit_documents),
        "documents_aptes": len(document_rows),
        "moviments_originals": len(movements),
        "moviments_rellevants_serveis": len(movement_rows) + len(unfit_movements),
        "moviments_no_aptes": len(unfit_movements),
        "moviments_aptes": len(movement_rows),
        "parelles_candidates": len(candidate_df),
        "documents_distinctes_amb_candidat": len(candidate_invoice_refs),
        "moviments_distinctes_amb_candidat": len(candidate_movement_refs),
        "documents_sense_candidat": len(documents_without),
        "moviments_sense_candidat": len(movements_without),
        "parelles_univoces_dos_costats": len(unique_edges),
        "import_signat_documents_univocs": _suma(unique_doc_amounts),
        "import_signat_moviments_univocs": _suma(unique_mov_amounts),
        "diferencia_import_univocs": _suma(
            _decimal_finit(value) for value in unique_edges.get("diferencia_import_eur", [])
        ),
        "import_signat_documents_aptes": _suma(row["_amount"] for row in document_rows),
        "import_signat_moviments_aptes": _suma(row["_amount"] for row in movement_rows),
        "confirmacions_pagament": 0,
    }])

    service_coverage_df = pd.DataFrame(coverage, columns=[
        "servei", "documents_aptes", "documents_exclosos_duplicats",
        "documents_no_aptes", "moviments_aptes", "moviments_no_aptes",
        "documents_amb_candidat", "moviments_amb_candidat",
        "documents_sense_candidat", "moviments_sense_candidat",
        "parelles_candidates", "parelles_univoces_dos_costats",
    ])
    document_detail = pd.DataFrame(all_document_records)
    movement_detail = pd.DataFrame(all_movement_records)
    if not candidate_df.empty:
        candidate_df = candidate_df.sort_values(
            ["data_registre_economic", "data_carrec_prevista", "referencia_esdeveniment", "referencia_moviment"],
            na_position="last",
        ).reset_index(drop=True)
    day1_df = pd.DataFrame(day1_rows)
    gas_rows = []
    for row in document_rows + unfit_documents + excluded_documents:
        if row.get("servei") == "Gas" or _decimal_finit(row.get("import_total_original")) is not None and _decimal_finit(row.get("import_total_original")) < 0 or _clau(row.get("classificacio_document")) in {"abonament", "regularitzacio"}:
            gas_rows.append({"tipus_registre": "document", **{key: value for key, value in row.items() if not key.startswith("_")}})
    for row in movement_rows + unfit_movements:
        gas_candidate = (
            row.get("servei") == "Gas"
            or "gas" in _clau(row.get("serveis_candidats")).replace(",", " ").split()
        )
        if gas_candidate and (
            row.get("sentit_economic") == "entrada" or row.get("import_original_negatiu")
        ):
            gas_rows.append({"tipus_registre": "moviment", **{key: value for key, value in row.items() if not key.startswith("_")}})
    gas_diagnostic = pd.DataFrame(gas_rows)

    unmatched_documents = pd.DataFrame(documents_without)
    unmatched_movements = pd.DataFrame(movements_without)
    excluded_df = pd.DataFrame(excluded_documents)
    unfit_df = pd.DataFrame([
        {"tipus_registre": "document", **row} for row in unfit_documents
    ] + [
        {"tipus_registre": "moviment", **row} for row in unfit_movements
    ])
    return {
        "versio_esquema": VERSIO_ESQUEMA_CONCILIACIO,
        "candidats_individuals": candidate_df,
        "resum_reconciliacio": reconciliation,
        "cobertura_servei": service_coverage_df,
        "estadistiques_desfasaments": temporal_summary,
        "possibles_desplacaments_dia_1": day1_df,
        "diagnostic_ingressos_gas_i_signes": gas_diagnostic,
        "documents_sense_candidat": unmatched_documents,
        "moviments_sense_candidat": unmatched_movements,
        "registres_exclosos_duplicats": excluded_df,
        "registres_no_aptes": unfit_df,
        "hipotesis_complexes": hypotheses_df,
        "limitacions_cerca": search_limits,
        "documents_aptes": document_detail.loc[document_detail["apte"]].copy() if not document_detail.empty else document_detail,
        "moviments_aptes": movement_detail.loc[movement_detail["apte"]].copy() if not movement_detail.empty else movement_detail,
        "esdeveniments_originals": events,
        "moviments_originals": source_movements,
        "moviments_preparats": movements,
    }


_CORRECCIONS_MANUALS = (
    {
        "id": "servei_gas_electricitat_2022_08_19",
        "motiu": "Intercanvi de servei acceptat pel propietari; no verificat amb extracte bancari.",
        "data": (2022, 8, 19), "tipus": "Fixe", "categoria": "Serveis",
        "concepte": "Electricitat", "import": Decimal("7.19"),
        "concepte_corr": "Gas",
    },
    {
        "id": "servei_electricitat_gas_2022_08_19",
        "motiu": "Intercanvi de servei acceptat pel propietari; no verificat amb extracte bancari.",
        "data": (2022, 8, 19), "tipus": "Fixe", "categoria": "Serveis",
        "concepte": "Gas", "import": Decimal("16.60"),
        "concepte_corr": "Electricitat",
    },
    {
        "id": "data_gas_2023_12_28_a_2022",
        "motiu": "Any corregit segons acceptació del propietari; no verificat amb extracte bancari.",
        "data": (2023, 12, 28), "tipus": "Fixe", "categoria": "Serveis",
        "concepte": "Gas", "import": Decimal("32.74"),
        "data_corr": (2022, 12, 28),
    },
)


def aplicar_correccions_manuals_moviments(
    moviments_df: pd.DataFrame | None, *, ids_autoritzats=None,
):
    """Aplica només correccions explícites i inequívocament localitzades.

    Retorna (moviments corregits, traçabilitat). La font mai no es modifica;
    els ordinales són exclusivament referències d'aquesta execució.
    Si es restringeixen els IDs, una parella de correccions requereix tots dos.
    """
    source = moviments_df.copy(deep=True) if isinstance(moviments_df, pd.DataFrame) else pd.DataFrame()
    result = source.copy(deep=True).reset_index(drop=True)
    for column, default in (("_fase24_concepte_original", None),
                            ("_fase24_data_registre_original", None),
                            ("_fase24_id_correccio", None),
                            ("_fase24_motiu_correccio", None),
                            ("_fase24_estat_correccio", None)):
        if column not in result:
            result[column] = default

    def find(spec):
        if not {"Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Import"}.issubset(result.columns):
            return []
        matches = []
        for i, row in result.iterrows():
            try:
                date = (int(row["Any"]), int(row["Mes"]), int(row["Dia"]))
            except (TypeError, ValueError, OverflowError):
                continue
            amount = _decimal_finit(row["Import"])
            if (date == spec["data"] and _clau(row["Tipus"]) == _clau(spec["tipus"])
                    and _clau(row["Categoria"]) == _clau(spec["categoria"])
                    and _clau(row["Concepte"]) == _clau(spec["concepte"])
                    and amount == spec["import"]):
                matches.append(i)
        return matches

    found = [find(spec) for spec in _CORRECCIONS_MANUALS]
    swap_ok = len(found[0]) == 1 and len(found[1]) == 1
    both_authorized = ids_autoritzats is None or all(
        spec["id"] in ids_autoritzats for spec in _CORRECCIONS_MANUALS[:2]
    )
    applied_rows = set()
    audit = []
    for n, (spec, matches) in enumerate(zip(_CORRECCIONS_MANUALS, found)):
        is_swap = n in (0, 1)
        eligible = swap_ok if is_swap else len(matches) == 1
        authorized = both_authorized if is_swap else ids_autoritzats is None or spec["id"] in ids_autoritzats
        applied = eligible and authorized
        status = "aplicada" if applied else (
            "disponibilitat_no_acreditada" if eligible else
            "no_aplicada_parella_no_inequivoca" if is_swap else
            "no_aplicada_signatura_no_trobada" if not matches else
            "no_aplicada_signatura_ambigua"
        )
        selected = matches if applied else []
        if applied:
            for idx in selected:
                row = result.loc[idx]
                result.at[idx, "_fase24_concepte_original"] = row["Concepte"]
                result.at[idx, "_fase24_data_registre_original"] = pd.Timestamp(
                    int(row["Any"]), int(row["Mes"]), int(row["Dia"])
                )
                result.at[idx, "_fase24_id_correccio"] = spec["id"]
                result.at[idx, "_fase24_motiu_correccio"] = spec["motiu"]
                result.at[idx, "_fase24_estat_correccio"] = status
                if "concepte_corr" in spec:
                    result.at[idx, "Concepte"] = spec["concepte_corr"]
                if "data_corr" in spec:
                    for column, value in zip(("Any", "Mes", "Dia"), spec["data_corr"]):
                        result.at[idx, column] = value
                applied_rows.add(idx)
        audit.append({
            "id_correccio": spec["id"], "motiu": spec["motiu"],
            "files_coincidents": len(matches), "referencies_fila_execucio": selected,
            "estat_aplicacio": status,
            "valors_originals_conservats": bool(applied),
            **({"consolidable": eligible} if ids_autoritzats is not None else {}),
            "valors_originals": {
                "Any_Mes_Dia": spec["data"], "Tipus": spec["tipus"],
                "Categoria": spec["categoria"], "Concepte": spec["concepte"],
                "Import": spec["import"],
            },
            "valors_corregits_proposats": {
                "Concepte": spec.get("concepte_corr"),
                "Any_Mes_Dia": spec.get("data_corr"),
            },
        })
    # A shared status makes the coupled nature of the service swap explicit.
    return result, pd.DataFrame(audit)


def _periode_fase24(date):
    if pd.isna(date):
        return "data_absent"
    date = date.normalize()
    if date < pd.Timestamp("2022-01-01"):
        return "fora_abast_anterior_2022"
    if date < pd.Timestamp("2023-07-01"):
        return "transicio_2022_2023_06"
    return "prioritari_des_de_2023_07"


def seleccionar_correspondencies_plausibles(
    candidats_df: pd.DataFrame | None,
    *,
    regles_temporals: dict | None = None,
):
    """Marca arestes temporals i selecciona només parelles úniques als dos costats."""
    rules = regles_temporals or REGLES_TEMPORALS_FASE24
    edges = candidats_df.copy(deep=True) if isinstance(candidats_df, pd.DataFrame) else pd.DataFrame()
    if edges.empty:
        edges["finestra_temporal"] = pd.Series(dtype="object")
        edges["estat_seleccio"] = pd.Series(dtype="object")
        edges["periode_fase24"] = pd.Series(dtype="object")
        return edges, edges.copy()
    windows, lags, bases, periods = [], [], [], []
    for _, row in edges.iterrows():
        service = _servei(row.get("servei"))
        movement_date = _data(row.get("data_registre_economic"))
        period = _periode_fase24(movement_date)
        periods.append(period)
        due, issue = _data(row.get("data_carrec_prevista")), _data(row.get("data_emissio"))
        selected = None
        if service == "Aigua":
            rule = rules.get("Aigua", {})
            selected = (issue, rule.get("base", "data_emissio"),
                        rule.get("min", 0), rule.get("max", 7)) if pd.notna(issue) else None
        elif service == "Electricitat":
            rule = rules.get("Electricitat", {})
            if pd.notna(due):
                lag = _diferencia_dies(movement_date, due)
                if (pd.notna(movement_date) and movement_date.day == 1
                      and movement_date == _mes_seguent_dia_u(due)
                      and lag is not None
                      and rule.get("dia_1_min", 0) <= lag <= rule.get("dia_1_max", 21)):
                    selected = (due, "excepcio_dia_1_seguent_carrec",
                                rule.get("dia_1_min", 0), rule.get("dia_1_max", 21))
                elif lag is not None and rule.get("min", 0) <= lag <= rule.get("max", 7):
                    selected = (due, rule.get("base", "data_carrec_prevista"),
                                rule.get("min", 0), rule.get("max", 7))
            elif pd.notna(issue):
                selected = (issue, rule.get("fallback_base", "data_emissio_fallback"),
                            rule.get("fallback_min", 0), rule.get("fallback_max", 15))
        elif service == "Gas":
            rule = rules.get("Gas", {})
            selected = (due, rule.get("base", "data_carrec_prevista"),
                        rule.get("min", -7), rule.get("max", 7)) if pd.notna(due) else None
        if selected is None or pd.isna(movement_date):
            windows.append(None); lags.append(None); bases.append(None)
            continue
        reference, basis, lower, upper = selected
        lag = _diferencia_dies(movement_date, reference)
        bases.append(basis); lags.append(lag)
        windows.append(lower <= lag <= upper)
    edges["periode_fase24"] = periods
    edges["base_finestra_temporal"] = bases
    edges["desfasament_finestra_dies"] = lags
    edges["dins_finestra_temporal"] = windows
    in_scope = edges["periode_fase24"].ne("fora_abast_anterior_2022")
    document_degree = edges.loc[edges["dins_finestra_temporal"].eq(True) & in_scope].groupby(
        "referencia_esdeveniment").size().to_dict()
    movement_degree = edges.loc[edges["dins_finestra_temporal"].eq(True) & in_scope].groupby(
        "referencia_moviment").size().to_dict()
    statuses = []
    for _, row in edges.iterrows():
        if row["periode_fase24"] == "fora_abast_anterior_2022":
            statuses.append("pendent_fora_abast_actual")
        elif row["dins_finestra_temporal"] is not True:
            statuses.append("pendent_fora_finestra_o_data_absent")
        elif (document_degree.get(row["referencia_esdeveniment"], 0) == 1
              and movement_degree.get(row["referencia_moviment"], 0) == 1):
            statuses.append("seleccionada_plausible_no_confirmada")
        else:
            statuses.append("pendent_ambigua")
    edges["estat_seleccio"] = statuses
    selected = edges.loc[edges["estat_seleccio"].eq("seleccionada_plausible_no_confirmada")].copy()
    return edges, selected


def diagnosticar_fase24(esdeveniments_df: pd.DataFrame | None,
                        moviments_df: pd.DataFrame | None) -> dict[str, object]:
    """Orquestra el diagnòstic 2.3/2.4 sense efectes externs ni mutacions font."""
    originals = moviments_df.copy(deep=True) if isinstance(moviments_df, pd.DataFrame) else pd.DataFrame()
    corrected, corrections = aplicar_correccions_manuals_moviments(originals)
    base = generar_candidats_conciliacio(esdeveniments_df, originals)
    corrected_diag = generar_candidats_conciliacio(esdeveniments_df, corrected)
    edges, selected = seleccionar_correspondencies_plausibles(corrected_diag["candidats_individuals"])

    rows = []
    for (service, period), group in edges.groupby(["servei", "periode_fase24"], dropna=False):
        selected_group = group.loc[group["estat_seleccio"].eq("seleccionada_plausible_no_confirmada")]
        comparable = service != "WiFi"
        rows.append({
            "servei": service, "periode": period,
            "parelles_candidates": len(group),
            "parelles_seleccionades_plausibles": len(selected_group),
            "parelles_pendents": int(group["estat_seleccio"].str.startswith("pendent").sum()),
            "comparacio_documental_inclosa": comparable,
            "import_documents_seleccionats_eur": _suma(selected_group["import_signat_documental"].tolist()) if comparable else None,
            "import_moviments_seleccionats_eur": _suma(selected_group["import_amb_signe_economic"].tolist()) if comparable else None,
            "confirmacio_pagament": False,
        })
    for service in sorted(set(corrected_diag["documents_aptes"].get("servei", pd.Series(dtype=object)).dropna())
                          | set(corrected_diag["moviments_aptes"].get("servei", pd.Series(dtype=object)).dropna())):
        if service != "WiFi" or not any(row["servei"] == service for row in rows):
            rows.append({"servei": service, "periode": "sense_candidat", "parelles_candidates": 0,
                         "parelles_seleccionades_plausibles": 0, "parelles_pendents": 0,
                         "comparacio_documental_inclosa": service != "WiFi",
                         "import_documents_seleccionats_eur": None,
                         "import_moviments_seleccionats_eur": None,
                         "confirmacio_pagament": False})
    coverage = pd.DataFrame(rows)

    focal = []
    if {"Tipus", "Categoria", "Concepte", "Import"}.issubset(originals.columns):
        for _, row in originals.iterrows():
            amount = _decimal_finit(row.get("Import"))
            if (_clau(row.get("Tipus")) == "fixe" and _clau(row.get("Categoria")) == "serveis"
                    and not _text(row.get("Concepte")) and amount == Decimal("2.29")):
                try:
                    date = pd.Timestamp(int(row["Any"]), int(row["Mes"]), int(row["Dia"]))
                except (TypeError, ValueError, KeyError):
                    date = pd.NaT
                focal.append({"tipus_registre": "moviment_sense_concepte",
                              "data": date, "numero_factura": None,
                              "Import_original": row.get("Import"),
                              "import_signat_economic": abs(amount) if amount is not None else None,
                              "Obs": row.get("Obs"), "servei_assignat": None,
                              "estat": "moviment focal; servei no assignat",
                              "nota": "Relació amb regularització elèctrica no confirmada."})
    focus_rows = list(focal)
    matching_docs = []
    if isinstance(esdeveniments_df, pd.DataFrame) and "numero_factura" in esdeveniments_df:
        for invoice_number in sorted(_FACTURES_REGULARITZACIO_ELECTRICA_MARC_2023):
            found = esdeveniments_df.loc[
                esdeveniments_df["numero_factura"].astype("string").eq(invoice_number)
            ]
            if len(found) == 1:
                doc = found.iloc[0]
                raw = _decimal_finit(doc.get("import_total"))
                classification = _clau(doc.get("classificacio_document"))
                signed = (-abs(raw) if classification == "abonament" else raw)
                matching_docs.append((invoice_number, raw, signed))
                focus_rows.append({"tipus_registre": "document_regularitzacio_electrica",
                                   "data": _data(doc.get("data_emissio")),
                                   "numero_factura": invoice_number,
                                   "Import_original": doc.get("import_total"),
                                   "import_signat_economic": signed, "Obs": None,
                                   "servei_assignat": doc.get("servei"),
                                   "estat": "document identificat per número",
                                   "nota": "Import documental; no acredita el pagament."})
            else:
                matching_docs.append((invoice_number, None, None))
                focus_rows.append({"tipus_registre": "document_regularitzacio_electrica",
                                   "data": pd.NaT, "numero_factura": invoice_number,
                                   "Import_original": None, "import_signat_economic": None,
                                   "Obs": None, "servei_assignat": "Electricitat",
                                   "estat": "absent o no únic a les dades carregades",
                                   "nota": "No s'infereix ni es crea una factura absent."})
    all_docs_unique_and_valid = (len(matching_docs) == 4 and
        all(raw is not None and signed is not None for _, raw, signed in matching_docs))
    movement_unique = len(focal) == 1
    doc_sum = (_suma(signed for _, _, signed in matching_docs)
               if all_docs_unique_and_valid else None)
    movement_signed = _decimal_finit(focal[0]["import_signat_economic"]) if movement_unique else None
    difference = doc_sum - movement_signed if doc_sum is not None and movement_signed is not None else None
    if focal:
        focus_rows.append({"tipus_registre": "resum_comparatiu_no_confirmat", "data": pd.NaT,
                           "numero_factura": None, "Import_original": None,
                           "import_signat_economic": None, "Obs": None,
                           "servei_assignat": None, "estat": "només diagnòstic",
                           "import_documents_4_eur": doc_sum,
                           "import_moviment_focal_eur": movement_signed,
                           "diferencia_documental_menys_moviment_eur": difference,
                           "diferencia_absoluta_eur": abs(difference) if difference is not None else None,
                           "dins_tolerancia_0_005": bool(abs(difference) <= TOLERANCIA_MONETARIA_EUR)
                               if difference is not None else None,
                           "correspondencia_confirmada": False,
                           "nota": "Sense correspondència automàtica; tolerància monetària no relaxada."})
    focus_df = pd.DataFrame(focus_rows)
    return {
        **base,
        "versio_esquema": VERSIO_ESQUEMA_CONCILIACIO,
        "diagnostic_fase24": True,
        "diagnostic_moviments_corregits": corrected_diag,
        "candidats_pre_correccions": base["candidats_individuals"],
        "correccions_manuales": corrections,
        "candidats_amb_filtre_temporal": edges,
        "correspondencies_seleccionades_plausibles": selected,
        "casos_pendents_prioritat_transicio": edges.loc[edges["estat_seleccio"].str.startswith("pendent")].copy(),
        "cobertura_servei_periode": coverage,
        "diagnostic_moviment_2_29": focus_df,
        "candidats_individuals": base["candidats_individuals"],
    }
