import ast
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from conciliacio_economica import (
    aplicar_correccions_manuals_moviments,
    diagnosticar_fase24,
    generar_candidats_conciliacio,
    seleccionar_correspondencies_plausibles,
)


def _event(
    amount, *, service="Gas", company="Naturgy", issue="2025-01-01",
    due="2025-01-05", classification="ordinaria", cause=None,
    excluded=False, invoice_id="F-1", file_id="PDF-1", **extra,
):
    row = {
        "factura_id": invoice_id,
        "fitxer_id": file_id,
        "hash_pdf": f"hash-{file_id}",
        "numero_factura": invoice_id,
        "companyia": company,
        "servei": service,
        "import_total": amount,
        "data_emissio": issue,
        "data_carrec_prevista": due,
        "data_disponibilitat": None,
        "data_pagament_real": None,
        "classificacio_document": classification,
        "causa_ajust_documental": cause,
        "estat_validacio": "valid",
        "estat_classificacio_documental": "identificada",
        "duplicat_exclos": excluded,
        "possible_duplicat": False,
    }
    row.update(extra)
    return row


def _movement(amount, registered="2025-01-05", *, service="Gas", kind="Fixe", category="Serveis", concept=None, **extra):
    registered_date = pd.Timestamp(registered) if registered is not None else pd.NaT
    row = {
        "Any": registered_date.year if pd.notna(registered_date) else None,
        "Mes": registered_date.month if pd.notna(registered_date) else None,
        "Dia": registered_date.day if pd.notna(registered_date) else None,
        "Tipus": kind,
        "Categoria": category,
        "Concepte": concept or service,
        "Import": amount,
        "Obs": "nota de prova",
    }
    row.update(extra)
    return row


def _run(events, movements, **kwargs):
    return generar_candidats_conciliacio(pd.DataFrame(events), pd.DataFrame(movements), **kwargs)


def test_tolerancia_absoluta_dins_al_limit_i_fora():
    diagnostic = _run(
        [_event(10), _event(20, invoice_id="F-2"), _event(30, invoice_id="F-3")],
        [_movement(10.0049), _movement(20.005), _movement(30.0051)],
    )
    pairs = diagnostic["candidats_individuals"]
    assert set(pairs["referencia_esdeveniment"]) == {1, 2}
    assert set(pairs["referencia_moviment"]) == {1, 2}
    assert pairs["diferencia_import_eur"].map(abs).max() <= Decimal("0.005")


def test_servei_igual_amb_comercialitzadores_diferents_i_import_original():
    events = pd.DataFrame([_event(45.25, company="Naturgy")])
    movements = pd.DataFrame([_movement(45.25, kind="Fixe")])
    events_copy, movements_copy = events.copy(deep=True), movements.copy(deep=True)

    result = generar_candidats_conciliacio(events, movements)

    assert len(result["candidats_individuals"]) == 1
    assert result["candidats_individuals"].iloc[0]["companyia_document"] == "Naturgy"
    pd.testing.assert_frame_equal(events, events_copy)
    pd.testing.assert_frame_equal(movements, movements_copy)


def test_duplicats_exclosos_no_generen_candidats_i_conserven_traçabilitat():
    result = _run(
        [_event(
            20, excluded=True, invoice_id="same", file_id="dup-file",
            motiu_duplicat="revisió manual",
            motiu_duplicat_manual="revisió manual",
            motiu_duplicat_automatic="hash igual",
        )],
        [_movement(20)],
    )
    assert result["candidats_individuals"].empty
    excluded = result["registres_exclosos_duplicats"]
    assert len(excluded) == 1
    assert excluded.iloc[0]["factura_id"] == "same"
    assert excluded.iloc[0]["fitxer_id"] == "dup-file"
    assert excluded.iloc[0]["motiu_duplicat_manual"] == "revisió manual"
    assert excluded.iloc[0]["motiu_duplicat_automatic"] == "hash igual"
    assert "duplicat_exclos" in excluded.iloc[0]["motiu_no_apte"]


def test_abonament_signat_negatiu_regularitzacio_conserva_signe_original():
    result = _run(
        [
            _event(60, classification="abonament", cause="regularitzacio"),
            _event(40, classification="regularitzacio", cause="regularitzacio", invoice_id="F-2", file_id="PDF-2"),
        ],
        [
            _movement(60, kind="Income", category="Altres"),
            _movement(40, kind="Fixe", category="Serveis"),
        ],
    )
    pairs = result["candidats_individuals"]
    by_ref = pairs.set_index("referencia_esdeveniment")
    assert by_ref.loc[1, "import_signat_documental"] == Decimal("-60")
    assert by_ref.loc[1, "import_total_original"] == 60
    assert by_ref.loc[2, "import_signat_documental"] == Decimal("40")
    assert by_ref.loc[2, "causa_ajust_documental"] == "regularitzacio"


def test_import_documental_negatiu_extret_es_conserva_i_es_concilia_amb_sentit_economic():
    result = _run(
        [_event(-29.63, classification="regularitzacio", cause="regularitzacio")],
        [_movement(29.63, kind="Income", category="Altres")],
    )
    pairs = result["candidats_individuals"]
    assert len(pairs) == 1
    assert Decimal(str(pairs.iloc[0]["import_total_original"])) == Decimal("-29.63")
    assert Decimal(str(pairs.iloc[0]["import_signat_documental"])) == Decimal("-29.63")
    assert pairs.iloc[0]["import_moviment_original"] == 29.63
    assert Decimal(str(pairs.iloc[0]["import_amb_signe_economic"])) == Decimal("-29.63")


def test_import_original_negatiu_a_sheets_es_excepcio_no_candidat_ordinari():
    result = _run([_event(50)], [_movement(-50)])
    assert result["candidats_individuals"].empty
    exceptions = result["registres_no_aptes"]
    assert len(exceptions) == 1
    assert exceptions.iloc[0]["import_original_negatiu"]
    assert "import_original_negatiu_revisar" in exceptions.iloc[0]["motiu_no_apte"]


def test_cardinalitat_amb_identificadors_repetits_i_resum_sense_doble_recompte():
    result = _run(
        [
            _event(100, invoice_id="repetit", file_id="mateix"),
            _event(100, invoice_id="repetit", file_id="mateix"),
        ],
        [_movement(100)],
    )
    pairs = result["candidats_individuals"]
    assert len(pairs) == 2
    assert pairs["referencia_esdeveniment"].nunique() == 2
    assert pairs["referencia_moviment"].nunique() == 1
    assert set(pairs["cardinalitat"]) == {"univic_només_des_de_factura"}
    summary = result["resum_reconciliacio"].iloc[0]
    assert summary["documents_distinctes_amb_candidat"] == 2
    assert summary["moviments_distinctes_amb_candidat"] == 1
    assert summary["parelles_candidates"] == 2
    assert summary["import_signat_moviments_aptes"] == Decimal("100")


def test_univocitat_des_de_cada_costat_i_ambiguitat_des_de_tots_dos():
    only_invoice_side = _run(
        [_event(10, invoice_id="A"), _event(10, invoice_id="B", file_id="B")],
        [_movement(10), _movement(20, registered="2025-01-06")],
    )["candidats_individuals"]
    assert set(only_invoice_side["cardinalitat"]) == {"univic_només_des_de_factura"}

    only_movement_side = _run(
        [_event(10)], [_movement(10), _movement(10, registered="2025-01-06")]
    )["candidats_individuals"]
    assert set(only_movement_side["cardinalitat"]) == {"univic_només_des_de_moviment"}

    both_sides = _run(
        [_event(10), _event(10, invoice_id="B", file_id="B")],
        [_movement(10), _movement(10, registered="2025-01-06")],
    )["candidats_individuals"]
    assert len(both_sides) == 4
    assert set(both_sides["cardinalitat"]) == {"multiple_ambdos_costats"}
    assert not both_sides["confirmacio_pagament"].any()


def test_no_candidats_i_no_aptes_son_sortides_diferenciades():
    result = _run(
        [_event(20, service=None), _event(99, invoice_id="unmatched", file_id="unmatched")],
        [_movement(30), _movement(40, service="Aigua")],
    )
    assert len(result["documents_sense_candidat"]) == 1
    assert result["documents_sense_candidat"].iloc[0]["referencia_esdeveniment"] == 2
    assert len(result["registres_no_aptes"]) == 1
    assert result["registres_no_aptes"].iloc[0]["tipus_registre"] == "document"
    assert len(result["moviments_sense_candidat"]) == 2


def test_dates_separades_desfasaments_amb_signe_i_absencies():
    result = _run(
        [
            _event(12, issue="2025-01-20", due="2025-01-31"),
            _event(15, issue=None, due=None, invoice_id="F-2", file_id="P-2"),
            _event(18, issue="2025-02-10", due="2025-02-01", invoice_id="F-3", file_id="P-3"),
        ],
        [
            _movement(12, "2025-02-01"),
            _movement(15, None, service="Gas"),
            _movement(18, "2025-01-29"),
        ],
    )
    pairs = result["candidats_individuals"].set_index("referencia_esdeveniment")
    assert pairs.loc[1, "desfasament_dies_vs_carrec"] == 1
    assert pairs.loc[1, "desfasament_dies_vs_emissio"] == 12
    assert not bool(pairs.loc[1, "coincideix_mes_carrec"])
    assert not bool(pairs.loc[1, "coincideix_mes_emissio"])
    assert pd.isna(pairs.loc[2, "desfasament_dies_vs_carrec"])
    assert pairs.loc[3, "desfasament_dies_vs_carrec"] == -3
    assert pairs.loc[3, "desfasament_dies_vs_emissio"] == -12


def test_desplacament_dia_1_de_gener_des_de_carrec_i_emissio():
    result = _run(
        [_event(25, issue="2025-12-15", due="2025-12-30")],
        [_movement(25, "2026-01-01")],
    )
    pairs = result["candidats_individuals"].iloc[0]
    day1 = result["possibles_desplacaments_dia_1"]
    assert pairs["registre_dia_1_mes_seguent_carrec"]
    assert pairs["registre_dia_1_mes_seguent_emissio"]
    assert set(day1["base_documental"]) == {"data_carrec_prevista", "data_emissio"}
    assert day1["possible_desplacament_no_confirmat"].all()


def test_hipotesi_pagament_agrupat_fraccionat_i_compensacio():
    grouped = _run(
        [
            _event(40, issue="2025-01-01", due="2025-01-03"),
            _event(60, issue="2025-01-10", due=None, invoice_id="B", file_id="B"),
        ],
        [_movement(100, "2025-01-20")],
    )
    grouped_hypotheses = grouped["hipotesis_complexes"]
    assert "pagament_agrupat" in set(grouped_hypotheses["tipus_hipotesi"])
    assert any(
        "data_emissio_fallback" in sources
        for sources in grouped_hypotheses["referencies_temporals_documents"]
    )

    split = _run(
        [_event(100)],
        [_movement(40, "2025-01-10"), _movement(60, "2025-01-20")],
    )["hipotesis_complexes"]
    assert "pagament_fraccionat" in set(split["tipus_hipotesi"])

    compensation = _run(
        [
            _event(100, due="2025-01-05"),
            _event(-40, due="2025-01-10", classification="no_identificada", invoice_id="C", file_id="C"),
        ],
        [_movement(60, "2025-01-15")],
    )["hipotesis_complexes"]
    assert "compensacio" in set(compensation["tipus_hipotesi"])
    for row in compensation.to_dict("records"):
        assert len(row["referencies_esdeveniment"]) == len(set(row["referencies_esdeveniment"]))
        assert len(row["referencies_moviment"]) == len(set(row["referencies_moviment"]))


def test_hipotesis_no_avaluables_i_limitacions_de_cerca():
    missing_dates = _run(
        [_event(40, due=None, issue=None), _event(60, due=None, issue=None, invoice_id="B", file_id="B")],
        [_movement(100, None)],
    )
    assert missing_dates["hipotesis_complexes"].empty
    assert missing_dates["limitacions_cerca"].iloc[0]["combinacions_temporalment_no_avaluables"] >= 1

    limited = _run(
        [
            _event(40), _event(60, invoice_id="B", file_id="B"),
            _event(35, invoice_id="C", file_id="C"),
            _event(65, invoice_id="D", file_id="D"),
        ],
        [_movement(100)],
        max_combinacions=1,
    )
    assert limited["limitacions_cerca"].iloc[0]["limit_combinacions_assolit"]
    assert limited["limitacions_cerca"].iloc[0]["max_elements_per_costat"] == 3
    assert limited["limitacions_cerca"].iloc[0]["finestra_temporal_dies"] == 90

    subset_limited = _run(
        [_event(40), _event(60, invoice_id="B", file_id="B")],
        [_movement(100)],
        max_subconjunts=1,
    )
    assert subset_limited["limitacions_cerca"].iloc[0]["limit_subconjunts_assolit"]

    hypotheses_limited = _run(
        [
            _event(40), _event(60, invoice_id="B", file_id="B"),
            _event(35, invoice_id="C", file_id="C"),
            _event(65, invoice_id="D", file_id="D"),
        ],
        [_movement(100)],
        max_hipotesis=1,
    )
    assert hypotheses_limited["limitacions_cerca"].iloc[0]["limit_hipotesis_assolit"]


def test_combinacions_fora_de_finestra_no_apareixen_com_a_hipotesis():
    result = _run(
        [_event(40, due="2025-01-01"), _event(60, due="2025-06-01", invoice_id="B", file_id="B")],
        [_movement(100, "2025-06-02")],
    )
    assert result["hipotesis_complexes"].empty
    assert result["limitacions_cerca"].iloc[0]["combinacions_fora_finestra"] >= 1


def test_entrades_buides_i_no_mutacio():
    events = pd.DataFrame([
        _event(10),
        _event(20, invoice_id="B", file_id="B"),
    ])
    movements = pd.DataFrame([_movement(10), _movement(20, registered="2025-01-06")])
    events_copy, movements_copy = events.copy(deep=True), movements.copy(deep=True)

    diagnostic = generar_candidats_conciliacio(events, movements)
    empty = generar_candidats_conciliacio(pd.DataFrame(), pd.DataFrame())

    assert len(diagnostic["candidats_individuals"]) == 2
    assert diagnostic["resum_reconciliacio"].iloc[0]["confirmacions_pagament"] == 0
    assert empty["candidats_individuals"].empty
    assert empty["resum_reconciliacio"].iloc[0]["documents_originals"] == 0
    assert empty["resum_reconciliacio"].iloc[0]["moviments_originals"] == 0
    pd.testing.assert_frame_equal(events, events_copy)
    pd.testing.assert_frame_equal(movements, movements_copy)


def test_contracte_de_sortida_cobreix_totes_les_claus_de_la_interficie():
    result = diagnosticar_fase24(pd.DataFrame(), pd.DataFrame())
    ui_tree = ast.parse(
        Path(__file__).with_name("test_invoice_reader.py").read_text(encoding="utf-8")
    )
    ui_result_keys = {
        node.slice.value
        for node in ast.walk(ui_tree)
        if isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id == "conciliacio"
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, str)
    }
    ui_summary_keys = {
        node.slice.value
        for node in ast.walk(ui_tree)
        if isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id == "resum_conciliacio"
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, str)
    }

    assert ui_result_keys <= set(result)
    assert ui_summary_keys <= set(result["resum_reconciliacio"].columns)


def _manual_movement(date, concept, amount):
    date = pd.Timestamp(date)
    return {"Any": date.year, "Mes": date.month, "Dia": date.day,
            "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": concept,
            "Import": amount, "Obs": "prova"}


def test_correccions_manuals_son_uniques_conjuntes_i_no_mutables():
    source = pd.DataFrame([
        _manual_movement("2022-08-19", "Electricitat", 7.19),
        _manual_movement("2022-08-19", "Gas", 16.60),
        _manual_movement("2023-12-28", "Gas", 32.74),
    ])
    original = source.copy(deep=True)
    corrected, audit = aplicar_correccions_manuals_moviments(source)
    assert corrected.loc[0, "Concepte"] == "Gas"
    assert corrected.loc[1, "Concepte"] == "Electricitat"
    assert corrected.loc[0, "_fase24_concepte_original"] == "Electricitat"
    assert corrected.loc[2, ["Any", "Mes", "Dia"]].tolist() == [2022, 12, 28]
    assert corrected.loc[2, "_fase24_data_registre_original"] == pd.Timestamp("2023-12-28")
    assert audit["estat_aplicacio"].eq("aplicada").all()
    pd.testing.assert_frame_equal(source, original)

    ambiguous = pd.DataFrame([
        _manual_movement("2022-08-19", "Electricitat", 7.19),
        _manual_movement("2022-08-19", "Electricitat", 7.19),
        _manual_movement("2022-08-19", "Gas", 16.60),
    ])
    unchanged, audit = aplicar_correccions_manuals_moviments(ambiguous)
    assert unchanged["Concepte"].tolist() == ambiguous["Concepte"].tolist()
    assert audit.iloc[0]["estat_aplicacio"] != "aplicada"
    assert audit.iloc[1]["estat_aplicacio"] != "aplicada"

    missing_pair = pd.DataFrame([
        _manual_movement("2022-08-19", "Electricitat", 7.19),
        _manual_movement("2023-12-28", "Gas", 32.74),
        _manual_movement("2023-12-28", "Gas", 32.74),
    ])
    unchanged, audit = aplicar_correccions_manuals_moviments(missing_pair)
    assert unchanged["Concepte"].tolist() == missing_pair["Concepte"].tolist()
    assert audit.iloc[0]["estat_aplicacio"] == "no_aplicada_parella_no_inequivoca"
    assert audit.iloc[1]["estat_aplicacio"] == "no_aplicada_parella_no_inequivoca"
    assert audit.iloc[2]["estat_aplicacio"] == "no_aplicada_signatura_ambigua"


def _edge(doc, movement, service, date, due, issue="2025-01-01"):
    return {"referencia_esdeveniment": doc, "referencia_moviment": movement,
            "servei": service, "data_registre_economic": pd.Timestamp(date),
            "data_carrec_prevista": pd.Timestamp(due) if due else pd.NaT,
            "data_emissio": pd.Timestamp(issue) if issue else pd.NaT}


def test_finestres_temporals_seleccionen_només_aresta_univoca_als_dos_costats():
    edges = pd.DataFrame([
        _edge(1, 1, "Aigua", "2025-01-05", "2025-01-01", "2025-01-01"),
        _edge(2, 2, "Gas", "2025-01-12", "2025-01-05"),  # +7
        _edge(3, 3, "Electricitat", "2025-01-16", None, "2025-01-01"),  # +15 fallback
        _edge(4, 4, "Electricitat", "2025-02-01", "2025-01-31"),  # dia 1
        _edge(5, 5, "Gas", "2025-01-20", "2025-01-05"),  # fora finestra
    ])
    all_edges, selected = seleccionar_correspondencies_plausibles(edges)
    assert set(selected["referencia_esdeveniment"]) == {1, 2, 3, 4}
    assert all_edges.loc[3, "base_finestra_temporal"] == "excepcio_dia_1_seguent_carrec"
    assert all_edges.loc[4, "estat_seleccio"] == "pendent_fora_finestra_o_data_absent"


def test_ambiguitat_temporal_es_resol_sense_reutilitzar_moviments():
    edges = pd.DataFrame([
        _edge(1, 1, "Gas", "2025-01-05", "2025-01-05"),
        _edge(1, 2, "Gas", "2025-01-06", "2025-01-05"),
        _edge(2, 3, "Gas", "2025-01-05", "2025-01-05"),
    ])
    all_edges, selected = seleccionar_correspondencies_plausibles(edges)
    assert selected["referencia_esdeveniment"].tolist() == [2]
    assert all_edges.loc[all_edges["referencia_esdeveniment"].eq(1), "estat_seleccio"].eq("pendent_ambigua").all()
    assert selected["referencia_moviment"].is_unique


def test_periodes_separats_i_pre_2022_conservat_fora_de_seleccio():
    edges = pd.DataFrame([
        _edge(1, 1, "Gas", "2021-12-31", "2022-01-01"),
        _edge(2, 2, "Gas", "2022-02-01", "2022-02-01"),
        _edge(3, 3, "Gas", "2023-07-01", "2023-07-01"),
        _edge(2, 4, "Gas", "2021-12-31", "2021-12-31"),
    ])
    all_edges, selected = seleccionar_correspondencies_plausibles(edges)
    assert len(all_edges) == 4
    assert all_edges["periode_fase24"].tolist() == [
        "fora_abast_anterior_2022", "transicio_2022_2023_06",
        "prioritari_des_de_2023_07", "fora_abast_anterior_2022"
    ]
    assert set(selected["referencia_esdeveniment"]) == {2, 3}


def test_resum_fase24_exclou_wifi_i_mostra_moviment_229_sense_confirmar():
    events = pd.DataFrame([
        _event(10, service="Gas", due="2025-01-05"),
        _event(11.42, service="Electricitat", invoice_id="PML301N0318885"),
        _event(21.44, service="Electricitat", invoice_id="PML301N0326647", file_id="PDF-2"),
        _event(21.67, service="Electricitat", invoice_id="PML301N0336012", file_id="PDF-3"),
        _event(-56.69, service="Electricitat", invoice_id="PML301N0313260", file_id="PDF-4"),
    ])
    movements = pd.DataFrame([
        _movement(10, "2025-01-05", service="Gas"),
        _movement(8, "2025-01-05", service="WiFi"),
        _manual_movement("2025-01-05", "", 2.29),
    ])
    movements.loc[2, "Any"] = 2025
    movements.loc[2, "Mes"] = 1
    movements.loc[2, "Dia"] = 5
    movements.loc[2, "Obs"] = "focal observació"
    diag = diagnosticar_fase24(events, movements)
    wifi = diag["cobertura_servei_periode"].loc[
        diag["cobertura_servei_periode"]["servei"].eq("WiFi")
    ].iloc[0]
    assert not wifi["comparacio_documental_inclosa"]
    assert pd.isna(wifi["import_moviments_seleccionats_eur"])
    focus_df = diag["diagnostic_moviment_2_29"]
    focus = focus_df.loc[focus_df["tipus_registre"].eq("moviment_sense_concepte")].iloc[0]
    assert focus["Obs"] == "focal observació"
    assert focus["Import_original"] == 2.29
    summary = focus_df.loc[focus_df["tipus_registre"].eq("resum_comparatiu_no_confirmat")].iloc[0]
    assert summary["import_documents_4_eur"] == Decimal("-2.16")
    assert summary["diferencia_documental_menys_moviment_eur"] == Decimal("-4.45")
    assert summary["diferencia_absoluta_eur"] == Decimal("4.45")
    assert focus_df["tipus_registre"].eq("document_regularitzacio_electrica").sum() == 4
    assert not summary["correspondencia_confirmada"]
    assert not diag["correspondencies_seleccionades_plausibles"]["confirmacio_pagament"].any()
