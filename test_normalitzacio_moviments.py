import ast
from pathlib import Path

import pandas as pd
import pytest

from normalitzacio_moviments import (
    diagnosticar_moviments_economics,
    preparar_moviments_economics,
)


def _moviment(data, import_, *, tipus="Fixe", categoria="Serveis", concepte="Aigua", **extra):
    any_, mes, dia = data
    resultat = {
        "Any": any_, "Mes": mes, "Dia": dia,
        "Tipus": tipus, "Categoria": categoria, "Concepte": concepte,
        "Import": import_, "Obs": "", "Camp addicional": "conserva",
    }
    resultat.update(extra)
    return resultat


def test_preparacio_conserva_files_columnes_i_data_originals():
    originals = pd.DataFrame([
        _moviment((2025, 1, 1), 42.5),
        _moviment((2025, 1, 16), -42.5),
    ], index=[4, 4])
    copia = originals.copy(deep=True)

    preparats = preparar_moviments_economics(originals)

    assert len(preparats) == len(originals) == 2
    for column in originals.columns:
        pd.testing.assert_series_equal(preparats[column], originals[column])
    assert preparats["referencia_fila_lectura"].tolist() == [1, 2]
    assert preparats["data_registre_economic"].tolist() == [
        pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-16"),
    ]
    assert preparats["es_dia_1"].tolist() == [True, False]
    assert originals.loc[4, "Dia"].tolist() == [1, 16]
    pd.testing.assert_frame_equal(originals, copia)


def test_dates_absents_i_invalides_queden_distingits():
    originals = pd.DataFrame([
        _moviment((2025, 3, 1), 1.0),
        _moviment((2025, 3, None), 2.0),
        _moviment((2025, 2, 30), 3.0),
        _moviment(("any", 4, 5), 4.0),
    ])

    preparats = preparar_moviments_economics(originals)

    assert preparats["estat_data_registre_economic"].tolist() == [
        "valid", "absent", "invalid", "invalid",
    ]
    assert preparats["data_registre_economic"].iloc[0] == pd.Timestamp("2025-03-01")
    assert preparats["data_registre_economic"].iloc[1:].isna().all()
    assert preparats["es_dia_1"].tolist() == [True, False, False, False]


def test_imports_positius_negatius_zero_absents_invalids_i_no_finites():
    originals = pd.DataFrame([
        _moviment((2025, 1, 1), 9.25),
        _moviment((2025, 1, 2), -4.5),
        _moviment((2025, 1, 3), 0),
        _moviment((2025, 1, 4), None),
        _moviment((2025, 1, 5), ""),
        _moviment((2025, 1, 6), "import desconegut"),
        _moviment((2025, 1, 7), float("inf")),
        _moviment((2025, 1, 8), float("-inf")),
    ])

    preparats = preparar_moviments_economics(originals)

    assert preparats["estat_import"].tolist() == [
        "valid", "valid", "valid", "absent", "absent", "invalid",
        "invalid", "invalid",
    ]
    assert preparats["signe_import"].tolist() == [
        "positive", "negative", "zero", "absent", "absent", "invalid",
        "invalid", "invalid",
    ]
    assert preparats["import_normalitzat"].iloc[:3].tolist() == [9.25, -4.5, 0.0]
    assert preparats["import_normalitzat"].iloc[3:].isna().all()


def test_detecta_candidats_variants_i_no_interpreta_obs():
    originals = pd.DataFrame([
        _moviment((2025, 1, 1), 35, concepte="Aigua"),
        _moviment(
            (2025, 1, 2), 50, tipus="Oci", categoria="Altres",
            concepte="Servei d'electricidad",
        ),
        _moviment(
            (2025, 1, 3), 10, tipus="Oci", categoria="Altres",
            concepte="Telefonia", Obs="Gas natural",
        ),
        _moviment(
            (2025, 1, 4), 12, tipus="Oci", categoria="Altres",
            concepte="Aigua i gas",
        ),
        _moviment(
            (2025, 1, 5), 18, tipus="Oci", categoria="Electricidad",
            concepte="Facturació mensual",
        ),
    ])

    diagnostic = diagnosticar_moviments_economics(originals)
    candidats = diagnostic["moviments_candidats"]
    per_referencia = candidats.set_index("referencia_fila_lectura")

    assert per_referencia.loc[1, "servei_candidat"] == "Aigua"
    assert per_referencia.loc[1, "tipus_candidat_servei"] == "prioritari"
    assert per_referencia.loc[2, "servei_candidat"] == "Electricitat"
    assert per_referencia.loc[2, "tipus_candidat_servei"] == "possible_relacionat"
    assert 3 not in per_referencia.index
    assert pd.isna(per_referencia.loc[4, "servei_candidat"])
    assert per_referencia.loc[4, "tipus_candidat_servei"] == "ambigui"
    assert per_referencia.loc[5, "servei_candidat"] == "Electricitat"
    assert per_referencia.loc[5, "tipus_candidat_servei"] == "possible_relacionat"
    assert len(diagnostic["variants_serveis"]) == 3


def test_moviments_repetits_i_dia_1_es_conserven_sense_reassignar_dates():
    originals = pd.DataFrame([
        _moviment((2025, 1, 1), 40),
        _moviment((2025, 1, 1), 40),
        _moviment((2025, 3, 1), -5),
    ])
    copia = originals.copy(deep=True)

    diagnostic = diagnosticar_moviments_economics(originals)
    preparats = diagnostic["moviments_preparats"]

    assert len(preparats) == 3
    assert len(diagnostic["repeticions_potencials"]) == 1
    assert diagnostic["repeticions_potencials"].iloc[0]["moviments"] == 2
    assert len(diagnostic["moviments_serveis_dia_1"]) == 3
    assert set(diagnostic["resum_dia_1_per_any_servei"]["any"]) == {2025}
    assert preparats["data_registre_economic"].tolist() == [
        pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-01"),
        pd.Timestamp("2025-03-01"),
    ]
    pd.testing.assert_frame_equal(originals, copia)


def test_historic_no_inventa_mesos_i_entrades_buides_o_incompletes():
    originals = pd.DataFrame([
        _moviment((2025, 1, 10), 10),
        _moviment((2025, 3, 10), 30),
    ])
    diagnostic = diagnosticar_moviments_economics(originals)
    history = diagnostic["historics_serveis"]

    assert history[["any", "mes"]].values.tolist() == [[2025, 1], [2025, 3]]
    assert 2 not in history["mes"].tolist()

    buit = diagnosticar_moviments_economics(pd.DataFrame())
    assert buit["moviments_preparats"].empty
    assert buit["resum_general"].iloc[0]["moviments_originals"] == 0
    assert pd.isna(buit["resum_general"].iloc[0]["import_total_valid"])
    assert set(buit["columnes_esquema_absents"]) >= {"Any", "Mes", "Dia", "Import"}

    incomplet = diagnosticar_moviments_economics(pd.DataFrame({"Import": [2.5]}))
    fila = incomplet["moviments_preparats"].iloc[0]
    assert fila["estat_data_registre_economic"] == "esquema_incomplet"
    assert fila["estat_import"] == "valid"
    assert "Concepte" in incomplet["columnes_esquema_absents"]
    assert len(incomplet["moviments_preparats"]) == 1


def test_gas_inclou_ingressos_i_separa_imports_bruts_i_saldo_net():
    originals = pd.DataFrame([
        *[
            _moviment(
                (2026, 9, 1 + index % 20), 22.32 if index < 28 else 22.08,
                concepte="Gas",
            )
            for index in range(29)
        ],
        _moviment((2026, 9, 21), 20, tipus="Income", categoria="Altres", concepte="Gas"),
        _moviment((2026, 9, 22), 31.07, tipus="Income", categoria="Altres", concepte="Gas"),
        _moviment((2026, 9, 23), 50, tipus="Income", categoria="Altres", concepte="Regulerització Gas"),
        _moviment((2026, 9, 24), 50, tipus="Income", categoria="Altres", concepte="Regulerització Gas"),
        _moviment((2026, 9, 25), 53.62, tipus="Income", categoria="Altres", concepte="Regulerització Gas"),
    ])
    original_imports = originals["Import"].copy(deep=True)

    diagnostic = diagnosticar_moviments_economics(originals)
    candidates = diagnostic["moviments_candidats"]
    inventory = diagnostic["inventari_tipus_categoria_concepte"]
    gas_month = diagnostic["historics_serveis"].query(
        "servei_candidat == 'Gas' and any == 2026 and mes == 9"
    ).iloc[0]

    def inventory_row(tipus, concepte):
        row = inventory.loc[
            inventory["Tipus"].eq(tipus) & inventory["Concepte"].eq(concepte)
        ].iloc[0]
        return row

    fixed_gas = inventory_row("Fixe", "Gas")
    gas_income = inventory_row("Income", "Gas")
    gas_regularization = inventory_row("Income", "Regulerització Gas")
    assert fixed_gas["moviments"] == 29
    assert fixed_gas["import_total_valid"] == pytest.approx(647.04)
    assert gas_income["moviments"] == 2
    assert gas_income["import_total_valid"] == pytest.approx(51.07)
    assert gas_regularization["moviments"] == 3
    assert gas_regularization["import_total_valid"] == pytest.approx(153.62)

    assert len(candidates.loc[candidates["servei_candidat"].eq("Gas")]) == 34
    assert gas_month["import_total_valid"] == pytest.approx(851.73)
    assert gas_month["moviments_sortida"] == 29
    assert gas_month["import_total_sortides"] == pytest.approx(647.04)
    assert gas_month["moviments_entrada"] == 5
    assert gas_month["import_total_entrades"] == pytest.approx(204.69)
    assert gas_month["saldo_net_registrat"] == pytest.approx(442.35)
    assert gas_month["moviments_sentit_no_determinat"] == 0
    assert candidates.loc[candidates["Tipus"].eq("Income"), "import_amb_signe_economic"].lt(0).all()
    assert candidates.loc[candidates["Tipus"].eq("Fixe"), "import_amb_signe_economic"].gt(0).all()
    pd.testing.assert_series_equal(originals["Import"], original_imports)


def test_claus_camps_de_la_interficie_existeixen_al_contracte_diagnostic():
    diagnostic = diagnosticar_moviments_economics(pd.DataFrame([_moviment((2025, 1, 1), 1)]))
    camps_disponibles = set(diagnostic["columnes_derivades"])
    arrel_ui = ast.parse(
        Path(__file__).with_name("diagnostic_moviments.py").read_text(encoding="utf-8")
    )
    claus_ui = {
        node.slice.value
        for node in ast.walk(arrel_ui)
        if isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id == "camps"
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, str)
    }

    assert {"sentit", "import_signe"} <= camps_disponibles
    assert claus_ui <= camps_disponibles
