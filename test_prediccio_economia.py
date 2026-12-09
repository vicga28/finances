import pandas as pd

from prediccio_economia import construir_historic_mensual_economia_df


def _fila(
    factura_id,
    data_inici,
    data_fi,
    import_eur,
    tipus_factura="ordinaria",
    data_emissio="2023-09-20",
    fase_ocupacio="ocupacio",
    duplicat_exclos=False,
):
    return {
        "factura_id": factura_id,
        "companyia": "Endesa",
        "numero_factura": factura_id,
        "concepte": "import_total",
        "data_inici": data_inici,
        "data_fi": data_fi,
        "data_emissio": data_emissio,
        "data_carrec": None,
        "fase_ocupacio": fase_ocupacio,
        "tipus_factura": tipus_factura,
        "duplicat_exclos": duplicat_exclos,
        "import_eur": import_eur,
    }


def test_distribueix_import_proporcionalment_als_dies():
    economia = pd.DataFrame([
        _fila("F1", "2023-08-16", "2023-09-15", 60.0)
    ])

    resultat = construir_historic_mensual_economia_df(economia)
    detall = resultat["detall_mensual"].sort_values("mes")

    assert len(detall) == 2
    assert detall.iloc[0]["dies_mes_facturats"] == 16
    assert detall.iloc[1]["dies_mes_facturats"] == 14
    assert detall.iloc[0]["import_ordinari_mes_eur"] == 32.0
    assert detall.iloc[1]["import_ordinari_mes_eur"] == 28.0
    assert round(detall["import_ordinari_mes_eur"].sum(), 8) == 60.0


def test_mes_complet_i_data_disponible_apte():
    economia = pd.DataFrame([
        _fila(
            "F1",
            "2023-08-01",
            "2023-09-01",
            31.0,
            data_emissio="2023-09-05",
        )
    ])

    mensual = construir_historic_mensual_economia_df(
        economia
    )["mensual"]

    assert len(mensual) == 1
    assert mensual.iloc[0]["cobertura"] == 1.0
    assert bool(mensual.iloc[0]["mes_apte_model"])
    assert mensual.iloc[0]["data_disponible"] == pd.Timestamp("2023-09-05")


def test_regularitzacio_no_es_distribueix_com_a_despesa_ordinaria():
    economia = pd.DataFrame([
        _fila(
            "R1",
            "2023-08-01",
            "2023-09-01",
            30.0,
            tipus_factura="regularitzacio",
            data_emissio="2023-09-10",
        )
    ])

    resultat = construir_historic_mensual_economia_df(economia)

    assert resultat["detall_mensual"].empty
    assert resultat["mensual"].empty
    assert len(resultat["regularitzacions"]) == 1
    assert resultat["regularitzacions"].iloc[0][
        "mes_emissio"
    ] == pd.Timestamp("2023-09-01")
    assert resultat["regularitzacions"].iloc[0][
        "import_regularitzacio_eur"
    ] == 30.0


def test_exclou_duplicats_i_periodes_no_ocupacio():
    economia = pd.DataFrame([
        _fila("D1", "2023-08-01", "2023-09-01", 31.0,
              duplicat_exclos=True),
        _fila("P1", "2022-08-01", "2022-09-01", 31.0,
              fase_ocupacio="abans_ocupacio"),
    ])

    resultat = construir_historic_mensual_economia_df(economia)

    assert resultat["detall_mensual"].empty
    assert len(resultat["exclosos"]) == 2


def test_detecta_solapament_encara_que_la_cobertura_no_superi_un():
    economia = pd.DataFrame([
        _fila("F1", "2023-08-01", "2023-08-16", 15.0),
        _fila("F2", "2023-08-10", "2023-08-20", 10.0),
    ])

    mensual = construir_historic_mensual_economia_df(
        economia
    )["mensual"]

    assert len(mensual) == 1
    assert mensual.iloc[0]["cobertura"] == 19 / 31
    assert bool(mensual.iloc[0]["solapament"])
    assert not bool(mensual.iloc[0]["mes_apte_model"])



def test_auditoria_integritat_detecta_duplicats_i_concilia_agbar():
    from prediccio_economia import auditar_integritat_economia

    factures = pd.DataFrame([
        {
            "factura_id": "A1",
            "companyia_normalitzada": "Agbar",
            "numero_factura": "1001",
            "import_total": 20.00,
            "import_subministrament_aigua": 5.00,
            "import_canon_aigua": 3.00,
            "import_iva_aigua": 1.00,
            "import_clavegueram": 2.00,
            "import_residus": 6.00,
            "import_tmtr": 3.00,
        },
        {
            "factura_id": "A1-copia",
            "companyia_normalitzada": "Agbar",
            "numero_factura": "1001",
            "import_total": 20.00,
            "import_subministrament_aigua": 5.00,
            "import_canon_aigua": 3.00,
            "import_iva_aigua": 1.00,
            "import_clavegueram": 2.00,
            "import_residus": 6.00,
            "import_tmtr": 3.00,
        },
    ])

    economia = pd.DataFrame([
        {"factura_id": "A1", "concepte": "import_subministrament_aigua"},
        {"factura_id": "A1", "concepte": "import_subministrament_aigua"},
    ])

    resultat = auditar_integritat_economia(factures, economia)

    assert len(resultat["duplicats_factures"]) == 1
    assert len(resultat["duplicats_conceptes"]) == 1
    assert resultat["reconciliacio_agbar"].iloc[0][
        "estat_conciliacio"
    ] == "correcta"


def test_auditoria_integritat_marca_diferencia_agbar():
    from prediccio_economia import auditar_integritat_economia

    factura = {
        "factura_id": "A2",
        "companyia_normalitzada": "Agbar",
        "numero_factura": "1002",
        "import_total": 20.00,
        "import_subministrament_aigua": 5.00,
        "import_canon_aigua": 3.00,
        "import_iva_aigua": 1.00,
        "import_clavegueram": 2.00,
        "import_residus": 6.00,
        "import_tmtr": 2.00,
    }

    resultat = auditar_integritat_economia(
        pd.DataFrame([factura]),
        pd.DataFrame(),
    )

    assert resultat["reconciliacio_agbar"].iloc[0][
        "estat_conciliacio"
    ] == "diferencia"
    assert resultat["reconciliacio_agbar"].iloc[0][
        "diferencia_eur"
    ] == -1.0


def _factura_import(
    factura_id,
    inici,
    fi,
    emissio,
    import_total,
    tipus="ordinaria",
    duplicat=False,
):
    return {
        "factura_id": factura_id,
        "companyia_normalitzada": "Endesa",
        "numero_factura": factura_id,
        "data_inici": inici,
        "data_fi": fi,
        "data_emissio": emissio,
        "data_carrec": None,
        "fase_ocupacio": "ocupacio",
        "tipus_factura_normalitzat": tipus,
        "duplicat_exclos": duplicat,
        "import_total": import_total,
    }


def test_base_prediccio_imports_exclou_regularitzacions_i_duplicats():
    from prediccio_economia import construir_base_prediccio_imports

    factures = pd.DataFrame([
        _factura_import(
            "F1", "2023-08-01", "2023-09-01",
            "2023-09-05", 30.0,
        ),
        _factura_import(
            "F2", "2023-09-01", "2023-10-01",
            "2023-10-05", 32.0,
        ),
        _factura_import(
            "R1", "2023-10-01", "2023-11-01",
            "2023-11-05", -5.0, tipus="regularitzacio",
        ),
        _factura_import(
            "D1", "2023-10-01", "2023-11-01",
            "2023-11-05", 32.0, duplicat=True,
        ),
    ])

    base = construir_base_prediccio_imports(factures)

    assert set(base["mes"]) == {
        pd.Timestamp("2023-08-01"),
        pd.Timestamp("2023-09-01"),
    }
    assert base["import_observat_eur"].sum() == 62.0
    assert base["mes_apte"].all()


def test_prediccio_imports_no_utilitza_mesos_no_disponibles():
    from prediccio_economia import (
        construir_base_prediccio_imports,
        preveure_import_mensual,
    )

    factures = pd.DataFrame([
        _factura_import(
            "F1", "2023-08-01", "2023-09-01",
            "2023-09-05", 10.0,
        ),
        _factura_import(
            "F2", "2023-09-01", "2023-10-01",
            "2023-10-05", 20.0,
        ),
        _factura_import(
            "F3", "2023-10-01", "2023-11-01",
            "2023-11-05", 30.0,
        ),
    ])

    base = construir_base_prediccio_imports(factures)
    pred = preveure_import_mensual(
        base,
        "2023-11-01",
        data_origen="2023-11-01",
    )

    assert len(pred) == 1
    # El mes d'octubre no estava disponible l'1 de novembre.
    assert pred.iloc[0]["observacions_entrenament"] == 2
    assert pd.isna(pred.iloc[0]["prediccio_recent_eur"])


def test_backtesting_imports_retorn_no_buit_amb_quatre_mesos():
    from prediccio_economia import (
        construir_base_prediccio_imports,
        executar_backtesting_imports,
    )

    factures = pd.DataFrame([
        _factura_import(
            f"F{i}", f"2023-{i:02d}-01",
            f"2023-{i+1:02d}-01",
            f"2023-{i+1:02d}-05", float(i * 10),
        )
        for i in range(1, 6)
    ])

    base = construir_base_prediccio_imports(factures)
    detall, resum = executar_backtesting_imports(base)

    assert not detall.empty
    assert not resum.empty
    assert set(resum["model"]).issubset({
        "nivell_recent", "estacional_mateix_mes"
    })

def test_backtesting_no_compara_mes_objectiu_no_apt():
    from prediccio_economia import executar_backtesting_imports

    files = []
    mesos = pd.date_range("2024-01-01", periods=4, freq="MS")
    for companyia in ["A", "B"]:
        for i, mes in enumerate(mesos):
            files.append({
                "companyia": companyia,
                "mes": mes,
                "mes_apte": not (companyia == "B" and i == 3),
                "cobertura": 0.80 if companyia == "B" and i == 3 else 1.0,
                "import_observat_eur": 30.0 + i,
                "data_disponible": mes + pd.Timedelta(days=1),
            })

    detall, _ = executar_backtesting_imports(pd.DataFrame(files))

    assert not (
        detall["companyia"].eq("B")
        & detall["mes"].eq(pd.Timestamp("2024-04-01"))
    ).any()


def test_backtesting_components_agbar_compara_suma_i_total_en_mateixos_mesos():
    from prediccio_economia import (
        CONCEPTES_AGBAR_MODEL,
        executar_backtesting_components_agbar,
    )

    mesos = pd.date_range("2024-01-01", periods=5, freq="MS")
    components = []
    totals = []
    for i, mes in enumerate(mesos):
        disponible = mes + pd.offsets.MonthBegin(1)
        for concepte in CONCEPTES_AGBAR_MODEL:
            components.append({
                "companyia": "Agbar",
                "concepte": concepte,
                "mes": mes,
                "cobertura": 1.0,
                "mes_apte_model": True,
                "import_ordinari_eur": 1.0 + i * 0.1,
                "data_disponible": disponible,
            })
        totals.append({
            "companyia": "Agbar",
            "mes": mes,
            "cobertura": 1.0,
            "mes_apte": True,
            "import_observat_eur": 6.0 + i * 0.6,
            "data_disponible": disponible,
        })

    detall, resum = executar_backtesting_components_agbar(
        pd.DataFrame(components),
        pd.DataFrame(totals),
    )

    agregat = detall[detall["model"].eq("suma_components")]
    directe = detall[detall["model"].eq("total_directe_nivell_recent")]
    assert len(agregat) == 2
    assert len(directe) == 2
    assert set(agregat["mes"]) == set(directe["mes"])
    imports_alineats = agregat[["mes", "import_predicte_eur"]].merge(
        directe[["mes", "import_predicte_eur"]],
        on="mes",
        suffixes=("_agregat", "_directe"),
    )
    assert (
        imports_alineats["import_predicte_eur_agregat"]
        - imports_alineats["import_predicte_eur_directe"]
    ).abs().max() < 1e-9
    assert {"suma_components", "total_directe_nivell_recent"}.issubset(
        set(resum["model"])
    )


def test_backtesting_components_agbar_exigeix_tots_els_conceptes_aptes():
    from prediccio_economia import (
        CONCEPTES_AGBAR_MODEL,
        executar_backtesting_components_agbar,
    )

    mesos = pd.date_range("2024-01-01", periods=4, freq="MS")
    components = []
    totals = []
    for mes in mesos:
        for concepte in CONCEPTES_AGBAR_MODEL:
            components.append({
                "companyia": "Agbar",
                "concepte": concepte,
                "mes": mes,
                "cobertura": 1.0,
                "mes_apte_model": not (
                    concepte == "import_tmtr" and mes == mesos[-1]
                ),
                "import_ordinari_eur": 1.0,
                "data_disponible": mes + pd.offsets.MonthBegin(1),
            })
        totals.append({
            "companyia": "Agbar",
            "mes": mes,
            "cobertura": 1.0,
            "mes_apte": True,
            "import_observat_eur": 6.0,
            "data_disponible": mes + pd.offsets.MonthBegin(1),
        })

    detall, _ = executar_backtesting_components_agbar(
        pd.DataFrame(components),
        pd.DataFrame(totals),
    )
    assert not detall["mes"].eq(mesos[-1]).any()

def test_components_agbar_zero_clavegueram_només_si_concilia():
    from prediccio_economia import construir_base_components_agbar

    base = {
        "factura_id": "A1",
        "companyia_normalitzada": "Agbar",
        "numero_factura": "1001",
        "data_inici": "2024-01-01",
        "data_fi": "2024-02-01",
        "data_emissio": "2024-02-05",
        "data_carrec": None,
        "fase_ocupacio": "ocupacio",
        "tipus_factura_normalitzat": "ordinaria",
        "duplicat_exclos": False,
        "import_total": 30.0,
        "import_subministrament_aigua": 10.0,
        "import_canon_aigua": 5.0,
        "import_iva_aigua": 2.0,
        "import_clavegueram": None,
        "import_residus": 8.0,
        "import_tmtr": 5.0,
    }
    resultat = construir_base_components_agbar(pd.DataFrame([base]))
    diag = resultat["diagnostic"].iloc[0]
    assert diag["tractament"] == "clavegueram_zero_conciliat"
    assert resultat["mensual"]["concepte"].nunique() == 6
    clavegueram = resultat["mensual"].loc[
        resultat["mensual"]["concepte"].eq("import_clavegueram")
    ]
    assert clavegueram["import_ordinari_eur"].iloc[0] == 0.0


def test_components_agbar_no_imputa_altres_conceptes_absents():
    from prediccio_economia import construir_base_components_agbar

    factura = {
        "factura_id": "A2",
        "companyia_normalitzada": "Agbar",
        "numero_factura": "1002",
        "data_inici": "2024-01-01",
        "data_fi": "2024-02-01",
        "data_emissio": "2024-02-05",
        "fase_ocupacio": "ocupacio",
        "tipus_factura_normalitzat": "ordinaria",
        "duplicat_exclos": False,
        "import_total": 30.0,
        "import_subministrament_aigua": 10.0,
        "import_canon_aigua": None,
        "import_iva_aigua": 2.0,
        "import_clavegueram": 5.0,
        "import_residus": 8.0,
        "import_tmtr": 5.0,
    }
    resultat = construir_base_components_agbar(pd.DataFrame([factura]))
    assert resultat["diagnostic"].iloc[0]["tractament"] == "incompleta_exclosa"
    assert resultat["mensual"].empty



def test_backtesting_subministrament_agbar_compara_models_en_mateixos_mesos():
    from prediccio_economia import executar_backtesting_subministrament_agbar

    mesos = pd.date_range("2024-01-01", periods=6, freq="MS")
    base = pd.DataFrame([
        {
            "mes": mes,
            "quota_fixa": 8.0,
            "import_variable": 2.4,
            "consum_m3": 3.0,
            "preu_variable_eur_m3": 0.8,
            "import_subministrament_eur": 10.4,
            "cobertura": 1.0,
            "mes_apte_model": True,
            "data_disponible": mes + pd.offsets.MonthBegin(1),
        }
        for mes in mesos
    ])

    detall, resum = executar_backtesting_subministrament_agbar(base)

    assert not detall.empty
    assert set(resum["model"]) == {
        "subministrament_directe_nivell_recent",
        "quota_mes_consum_per_tarifa",
    }
    assert detall.groupby("mes")["model"].nunique().eq(2).all()
    assert detall["error_absolut_eur"].max() < 1e-9


def test_base_subministrament_agbar_separa_quota_variable_i_consum():
    from prediccio_economia import construir_base_subministrament_agbar

    factures = pd.DataFrame([
        {
            "factura_id": f"A{i}",
            "companyia_normalitzada": "Agbar",
            "numero_factura": f"A{i}",
            "data_inici": f"2024-{i:02d}-01",
            "data_fi": f"2024-{i+1:02d}-01",
            "data_emissio": f"2024-{i+1:02d}-01",
            "data_carrec": None,
            "fase_ocupacio": "ocupacio",
            "tipus_factura_normalitzat": "ordinaria",
            "duplicat_exclos": False,
            "tipus_lectura_normalitzat": "real",
            "import_quota_servei_aigua": 16.0,
            "import_consum_variable_aigua": 4.0,
            "consum_m3_detall_subministrament": 5.0,
        }
        for i in range(1, 7)
    ])

    base = construir_base_subministrament_agbar(factures)

    assert len(base) == 6
    assert base["quota_fixa"].eq(16.0).all()
    assert base["import_variable"].eq(4.0).all()
    assert base["consum_m3"].eq(5.0).all()
    assert base["preu_variable_eur_m3"].eq(0.8).all()
    assert base["import_subministrament_eur"].eq(20.0).all()



def test_base_consum_endesa_reparteix_p123_i_detecta_buit_temporal():
    from prediccio_economia import construir_base_consum_endesa

    factures = pd.DataFrame([
        {
            "factura_id": "E1", "companyia_normalitzada": "Endesa",
            "numero_factura": "E1", "data_inici": "2023-08-01",
            "data_fi": "2023-09-01", "data_emissio": "2023-09-05",
            "data_carrec": None, "fase_ocupacio": "ocupacio",
            "tipus_factura_normalitzat": "ordinaria",
            "duplicat_exclos": False, "consum": 100.0,
            "consum_p1_kwh": 20.0, "consum_p2_kwh": 30.0,
            "consum_p3_kwh": 50.0,
        },
        {
            "factura_id": "E2", "companyia_normalitzada": "Endesa",
            "numero_factura": "E2", "data_inici": "2023-10-01",
            "data_fi": "2023-11-01", "data_emissio": "2023-11-05",
            "data_carrec": None, "fase_ocupacio": "ocupacio",
            "tipus_factura_normalitzat": "ordinaria",
            "duplicat_exclos": False, "consum": 120.0,
            "consum_p1_kwh": 20.0, "consum_p2_kwh": 40.0,
            "consum_p3_kwh": 60.0,
        },
    ])

    resultat = construir_base_consum_endesa(factures)

    assert resultat["resum"].iloc[0]["factures_aptes_base_p123"] == 2
    assert len(resultat["buits"]) == 1
    assert resultat["buits"].iloc[0]["diferencia_dies"] == 30
    mensual = resultat["mensual"]
    assert set(mensual["concepte"]) == {"P1", "P2", "P3"}
    assert mensual["mes_apte_model"].all()
    assert round(mensual.loc[ mensual["concepte"].eq("P1"), "consum_kwh"].sum(), 6) == 40.0


def test_base_consum_endesa_exclou_regularitzacio_i_p123_inconsistent():
    from prediccio_economia import construir_base_consum_endesa

    factures = pd.DataFrame([
        {
            "factura_id": "E1", "companyia_normalitzada": "Endesa",
            "numero_factura": "E1", "data_inici": "2023-08-01",
            "data_fi": "2023-09-01", "data_emissio": "2023-09-05",
            "data_carrec": None, "fase_ocupacio": "ocupacio",
            "tipus_factura_normalitzat": "ordinaria",
            "duplicat_exclos": False, "consum": 100.0,
            "consum_p1_kwh": 20.0, "consum_p2_kwh": 30.0,
            "consum_p3_kwh": 49.0,
        },
        {
            "factura_id": "R1", "companyia_normalitzada": "Endesa",
            "numero_factura": "R1", "data_inici": "2023-09-01",
            "data_fi": "2023-10-01", "data_emissio": "2023-10-05",
            "data_carrec": None, "fase_ocupacio": "ocupacio",
            "tipus_factura_normalitzat": "regularitzacio",
            "duplicat_exclos": False, "consum": 100.0,
            "consum_p1_kwh": 20.0, "consum_p2_kwh": 30.0,
            "consum_p3_kwh": 50.0,
        },
    ])

    resultat = construir_base_consum_endesa(factures)

    assert resultat["resum"].iloc[0]["factures_aptes_base_p123"] == 0
    assert resultat["mensual"].empty
    auditoria = resultat["factures_auditoria"].set_index("numero_factura")
    assert not bool(auditoria.loc["E1", "p123_consistent"])
    assert not bool(auditoria.loc["R1", "apte_consum_p123"])


def test_esdeveniment_factura_preserva_total_i_dates_amb_semantica():
    from normalitzacio import construir_esdeveniments_factura_df

    esdeveniments = construir_esdeveniments_factura_df(pd.DataFrame([{
        "factura_id": "F1", "fitxer_id": "drive-1", "hash_pdf": "abc",
        "numero_factura": "FE123", "companyia": "Endesa",
        "servei": "Electricitat", "import_total": 84.25,
        "data_inici": "2024-01-15", "data_fi": "2024-03-15",
        "data_emissio": "2024-03-20", "data_carrec": "2024-03-28",
        "tipus_factura": "ordinaria", "estat_extraccio": "correcte",
    }]))

    assert len(esdeveniments) == 1
    factura = esdeveniments.iloc[0]
    assert factura["import_total"] == 84.25
    assert factura["concepte"] == "total_factura"
    assert pd.isna(factura["categoria"])
    assert factura["data_inici"] == pd.Timestamp("2024-01-15")
    assert factura["data_fi"] == pd.Timestamp("2024-03-15")
    assert factura["data_emissio"] == pd.Timestamp("2024-03-20")
    assert factura["data_carrec_prevista"] == pd.Timestamp("2024-03-28")
    assert pd.isna(factura["origen_data_carrec_prevista"])
    assert pd.isna(factura["data_disponibilitat"])
    assert pd.isna(factura["data_pagament_real"])
    assert factura["servei"] == "Electricitat"
    assert factura["fitxer_id"] == "drive-1"
    assert factura["hash_pdf"] == "abc"


def test_esdeveniments_preserven_duplicats_i_classificacio_documental():
    from normalitzacio import construir_esdeveniments_factura_df

    files = pd.DataFrame([
        {
            "factura_id": "F1", "fitxer_id": "drive-1", "hash_pdf": "same",
            "numero_factura": "FE1", "companyia": "Endesa",
            "servei": "Electricitat", "import_total": 10,
            "tipus_factura": "ordinaria", "classificacio_document": "ordinaria",
        },
        {
            "factura_id": "F2", "fitxer_id": "drive-2", "hash_pdf": "same",
            "numero_factura": "AB2", "companyia": "Endesa",
            "servei": "Electricitat", "import_total": -2,
            "tipus_factura": "regularitzacio", "classificacio_document": "abonament",
        },
        {
            "factura_id": "F3", "fitxer_id": "drive-3", "hash_pdf": "third",
            "numero_factura": "AE3", "companyia": "Naturgy",
            "servei": "Gas", "import_total": 3,
            "tipus_factura": "regularitzacio", "classificacio_document": "regularitzacio",
        },
    ])

    result = construir_esdeveniments_factura_df(files).set_index("factura_id")
    assert len(result) == 3
    assert bool(result.loc["F2", "duplicat_exclos"])
    assert result.loc["F2", "classificacio_document"] == "abonament"
    assert result.loc["F3", "classificacio_document"] == "regularitzacio"
    assert pd.isna(result.loc["F1", "data_disponibilitat"])
    assert pd.isna(result.loc["F1", "data_carrec_prevista"])
    assert pd.isna(result.loc["F1", "data_pagament_real"])


def test_esdeveniments_accepten_entrada_buida_i_dates_malformades():
    from normalitzacio import construir_esdeveniments_factura_df

    empty = construir_esdeveniments_factura_df(pd.DataFrame())
    assert empty.empty
    result = construir_esdeveniments_factura_df(pd.DataFrame([{
        "fitxer_id": "drive-1", "companyia": "Agbar", "servei": "Aigua",
        "data_emissio": "no es una data", "data_carrec": "32/13/2024",
    }]))
    assert len(result) == 1
    assert pd.isna(result.iloc[0]["data_emissio"])
    assert pd.isna(result.iloc[0]["data_carrec_prevista"])
    assert result.iloc[0]["factura_id"] == "drive-1"
    assert result.iloc[0]["estat_validacio"] == "revisar"


def test_esdeveniments_conserven_motius_manuals_i_detecten_duplicat_logic():
    from normalitzacio import construir_esdeveniments_factura_df

    files = pd.DataFrame([
        {
            "fitxer_id": "drive-a", "hash_pdf": "hash-a",
            "numero_factura": "FE55", "companyia": "Endesa",
            "servei": "Electricitat", "data_inici": "2024-01-01",
            "data_fi": "2024-02-01", "import_total": 20,
            "duplicat_exclos": True,
            "motiu_duplicat_manual": "Revisió manual",
        },
        {
            "fitxer_id": "drive-b", "hash_pdf": "hash-b",
            "numero_factura": "FE55", "companyia": "Endesa",
            "servei": "Electricitat", "data_inici": "2024-01-01",
            "data_fi": "2024-02-01", "import_total": 20,
        },
    ])
    result = construir_esdeveniments_factura_df(files).set_index("fitxer_id")
    assert len(result) == 2
    assert result.loc["drive-a", "motiu_duplicat_manual"] == "Revisió manual"
    assert result.loc["drive-a", "motiu_duplicat"] == "Revisió manual"
    assert bool(result.loc["drive-b", "duplicat_exclos"])
    assert result.loc["drive-b", "motiu_duplicat_automatic"] == (
        "Mateix número de factura i període"
    )


def test_identificadors_absents_no_es_converteixen_en_text_literal():
    from normalitzacio import construir_esdeveniments_factura_df

    sense_identificadors = construir_esdeveniments_factura_df(pd.DataFrame([{
        "companyia": "Endesa", "servei": "Electricitat",
        "import_total": 10.0, "data_inici": "2024-01-01",
        "data_fi": "2024-02-01",
    }])).iloc[0]
    assert pd.isna(sense_identificadors["factura_id"])
    assert pd.isna(sense_identificadors["fitxer_id"])
    assert sense_identificadors["estat_validacio"] == "revisar"

    id_factura_valid = construir_esdeveniments_factura_df(pd.DataFrame([{
        "factura_id": "INV-1", "fitxer_id": None, "companyia": "Endesa",
    }])).iloc[0]
    assert id_factura_valid["factura_id"] == "INV-1"
    assert pd.isna(id_factura_valid["fitxer_id"])

    id_fitxer_valid = construir_esdeveniments_factura_df(pd.DataFrame([{
        "factura_id": None, "fitxer_id": "drive-2", "companyia": "Endesa",
    }])).iloc[0]
    assert id_fitxer_valid["factura_id"] == "drive-2"
    assert id_fitxer_valid["fitxer_id"] == "drive-2"

    valors_nuls = [
        None, float("nan"), pd.NA, "", "   ", "None", " NaN ",
        "<NA>", "null", "NaT", " N/A ",
    ]
    files = pd.DataFrame([
        {"factura_id": valor, "fitxer_id": valor, "companyia": "Endesa"}
        for valor in valors_nuls
    ])
    resultat = construir_esdeveniments_factura_df(files)
    for camp in ["factura_id", "fitxer_id"]:
        assert resultat[camp].isna().all()
        assert not resultat[camp].astype("string").str.lower().isin(
            {"none", "nan", "<na>", "null", "nat", "n/a"}
        ).any()

    id_similars_pero_reals = construir_esdeveniments_factura_df(pd.DataFrame([
        {
            "factura_id": "None-123", "fitxer_id": "nan123",
            "companyia": "Endesa",
        },
        {
            "factura_id": "nullifier", "fitxer_id": "N/A-archive",
            "companyia": "Endesa",
        },
    ]))
    assert id_similars_pero_reals["factura_id"].tolist() == [
        "None-123", "nullifier",
    ]
    assert id_similars_pero_reals["fitxer_id"].tolist() == [
        "nan123", "N/A-archive",
    ]


def test_esdeveniment_sense_identificador_valid_es_revisable():
    from normalitzacio import construir_esdeveniments_factura_df

    document_complet = {
        "factura_id": None,
        "fitxer_id": None,
        "numero_factura": "FE-FASE14",
        "import_total": 35.75,
        "data_inici": "2024-01-01",
        "data_fi": "2024-02-01",
        "data_emissio": "2024-02-05",
        "companyia": "Endesa",
        "servei": "Electricitat",
        "estat_extraccio": "correcte",
        "observacions": "",
    }

    sense_id = construir_esdeveniments_factura_df(
        pd.DataFrame([document_complet])
    ).iloc[0]
    assert pd.isna(sense_id["factura_id"])
    assert pd.isna(sense_id["fitxer_id"])
    assert sense_id["estat_validacio"] == "revisar"
    assert "identificador" in sense_id["observacions"].lower()

    amb_fitxer_id = construir_esdeveniments_factura_df(pd.DataFrame([{
        **document_complet, "fitxer_id": "drive-fase14",
    }])).iloc[0]
    assert amb_fitxer_id["factura_id"] == "drive-fase14"
    assert amb_fitxer_id["fitxer_id"] == "drive-fase14"
    assert amb_fitxer_id["estat_validacio"] != "revisar"


def test_motius_duplicacio_estables_entre_normalitzacions():
    from normalitzacio import normalitzar_factures

    files = pd.DataFrame([
        {
            "fitxer_id": "auto-a", "hash_pdf": "hash-auto",
            "numero_factura": "AUTO-A", "companyia": "Endesa",
            "data_inici": "2024-01-01", "data_fi": "2024-02-01",
        },
        {
            "fitxer_id": "auto-b", "hash_pdf": "hash-auto",
            "numero_factura": "AUTO-B", "companyia": "Endesa",
            "data_inici": "2024-01-01", "data_fi": "2024-02-01",
        },
        {
            "fitxer_id": "manual", "hash_pdf": "hash-manual",
            "numero_factura": "MANUAL", "companyia": "Endesa",
            "data_inici": "2024-03-01", "data_fi": "2024-04-01",
            "duplicat_exclos": True,
            "motiu_duplicat_manual": "Exclusió manual",
        },
        {
            "fitxer_id": "both-a", "hash_pdf": "hash-both",
            "numero_factura": "BOTH-A", "companyia": "Endesa",
            "data_inici": "2024-05-01", "data_fi": "2024-06-01",
        },
        {
            "fitxer_id": "both-b", "hash_pdf": "hash-both",
            "numero_factura": "BOTH-B", "companyia": "Endesa",
            "data_inici": "2024-05-01", "data_fi": "2024-06-01",
            "motiu_duplicat_manual": "Exclusió manual i automàtica",
        },
        {
            "fitxer_id": "legacy", "hash_pdf": "hash-legacy",
            "numero_factura": "LEGACY", "companyia": "Endesa",
            "data_inici": "2024-07-01", "data_fi": "2024-08-01",
            "motiu_duplicat": "Motiu llegat ambigu",
        },
    ])

    primera = normalitzar_factures(files)
    segona = normalitzar_factures(primera).set_index("fitxer_id")
    automatic = segona.loc["auto-b"]
    assert automatic["motiu_duplicat_manual"] == ""
    assert automatic["motiu_duplicat_automatic"] == (
        "Hash PDF idèntic a un document anterior"
    )
    assert bool(automatic["duplicat_exclos"])

    manual = segona.loc["manual"]
    assert manual["motiu_duplicat_manual"] == "Exclusió manual"
    assert manual["motiu_duplicat_automatic"] == ""
    assert bool(manual["duplicat_exclos"])

    both = segona.loc["both-b"]
    assert both["motiu_duplicat_manual"] == "Exclusió manual i automàtica"
    assert both["motiu_duplicat_automatic"] == (
        "Hash PDF idèntic a un document anterior"
    )
    assert both["motiu_duplicat"] == "Exclusió manual i automàtica"

    legacy = segona.loc["legacy"]
    assert legacy["motiu_duplicat_manual"] == ""
    assert legacy["motiu_duplicat_automatic"] == ""
    assert legacy["motiu_duplicat_llegat"] == "Motiu llegat ambigu"
    assert legacy["motiu_duplicat"] == "Motiu llegat ambigu"


def test_fallback_classificacio_documental_per_dades_antigues():
    from normalitzacio import construir_esdeveniments_factura_df

    files = pd.DataFrame([
        {
            "fitxer_id": "old-ordinary", "companyia": "Endesa",
            "tipus_factura": "ordinaria", "numero_factura": "X-1",
            "import_total": 10.0, "data_inici": "2024-01-01",
            "data_fi": "2024-02-01",
        },
        {
            "fitxer_id": "old-regularization", "companyia": "Naturgy",
            "tipus_factura": "regularitzacio", "numero_factura": "X-2",
            "import_total": 12.0, "data_inici": "2024-02-01",
            "data_fi": "2024-03-01",
        },
        {
            "fitxer_id": "explicit", "companyia": "Agbar",
            "tipus_factura": "ordinaria", "classificacio_document": "abonament",
            "causa_ajust_documental": "regularitzacio",
            "estat_classificacio_documental": "identificada",
            "numero_factura": "X-3", "import_total": 14.0,
            "data_inici": "2024-03-01", "data_fi": "2024-04-01",
        },
        {
            "fitxer_id": "unknown", "companyia": "Endesa",
            "numero_factura": "X-4", "import_total": 16.0,
            "data_inici": "2024-04-01", "data_fi": "2024-05-01",
        },
    ])
    originals = files["tipus_factura"].copy()
    result = construir_esdeveniments_factura_df(files).set_index("fitxer_id")

    assert result.loc["old-ordinary", "classificacio_document"] == "no_identificada"
    assert result.loc["old-ordinary", "estat_classificacio_documental"] == "revisar"
    assert result.loc["old-ordinary", "tipus_factura"] == "ordinaria"
    assert result.loc["old-regularization", "classificacio_document"] == "regularitzacio"
    assert result.loc["old-regularization", "estat_classificacio_documental"] == "identificada"
    assert pd.isna(result.loc["old-regularization", "causa_ajust_documental"])
    assert result.loc["explicit", "classificacio_document"] == "abonament"
    assert result.loc["explicit", "causa_ajust_documental"] == "regularitzacio"
    assert result.loc["unknown", "classificacio_document"] == "no_identificada"
    assert result.loc["unknown", "estat_classificacio_documental"] == "revisar"
    pd.testing.assert_series_equal(files["tipus_factura"], originals)


def test_endesa_plantilla_antiga_classifica_regularitzacio_sense_abonament():
    from invoice_reader import parse_endesa_legacy

    text = (
        "Nº factura: X-OLD-7 "
        "Fecha emision factura: 20/03/2024 "
        "Periodo de facturacion: del 01/03/2024 a 31/03/2024 "
        "TOTAL 42,10 € "
        "ESTA FACTURA REGULARIZA SU LECTURA ANTERIOR"
    )
    factura = parse_endesa_legacy(
        text,
        {"companyia": "Endesa", "servei": "Electricitat", "fitxer_id": "old-1"},
    )
    assert factura["classificacio_document"] == "regularitzacio"
    assert factura["causa_ajust_documental"] == "regularitzacio"
    assert factura["classificacio_document"] != "abonament"
    assert factura["tipus_factura"] == "regularitzacio"


def test_classificacio_documental_conservadora_i_independent_de_l_import():
    from invoice_reader import classify_invoice_document_details

    abonament = classify_invoice_document_details("Factura de abono")
    assert abonament["classificacio_document"] == "abonament"
    assert abonament["estat_classificacio_documental"] == "identificada"

    abonament_regularitzacio = classify_invoice_document_details(
        "Abono por regularización del periodo anterior"
    )
    assert abonament_regularitzacio["classificacio_document"] == "abonament"
    assert abonament_regularitzacio["causa_ajust_documental"] == "regularitzacio"

    regularitzacio = classify_invoice_document_details(
        "Regularización del consumo anterior"
    )
    assert regularitzacio["classificacio_document"] == "regularitzacio"
    assert regularitzacio["classificacio_document"] != "abonament"

    ambigu = classify_invoice_document_details("Factura servicios enero")
    assert ambigu["classificacio_document"] == "no_identificada"
    assert ambigu["estat_classificacio_documental"] == "revisar"

    # Un import negatiu sense indicis no converteix el document en abonament.
    from normalitzacio import construir_esdeveniments_factura_df
    import_negatiu = construir_esdeveniments_factura_df(pd.DataFrame([{
        "fitxer_id": "credit-1", "companyia": "Endesa", "servei": "Gas",
        "numero_factura": "X-7", "import_total": -12.50,
        "data_inici": "2024-01-01", "data_fi": "2024-02-01",
        "data_emissio": "2024-02-03",
    }])).iloc[0]
    assert import_negatiu["classificacio_document"] == "no_identificada"
    assert import_negatiu["import_total"] == -12.50


def test_parsers_sintetics_preserven_dates_i_classificacio_per_proveidor():
    from invoice_reader import parse_aigues_barcelona, parse_endesa, parse_naturgy

    agbar = parse_aigues_barcelona(
        "Núm. factura: 12345678 Data emissió: 20/03/2024 "
        "Nota de abono. CONSUM BIMESTRAL DEL 15/01/2024 AL 15/03/2024",
        {"companyia": "Agbar", "servei": "Aigua", "fitxer_id": "a1"},
    )
    assert agbar["data_emissio"] is not None
    assert agbar["data_carrec"] is None
    assert agbar["classificacio_document"] == "abonament"
    assert agbar["origen_data_carrec_prevista"] is None

    endesa = parse_endesa(
        "Nº factura: FE123 emitida el 20 de marzo de 2024 "
        "Fecha de cargo: 28 de marzo de 2024 "
        "Periodo de consumo: 15 de enero de 2024 a 15 de marzo de 2024 "
        "IMPORTE FACTURA: 84,25 €",
        {"companyia": "Endesa", "servei": "Electricitat", "fitxer_id": "e1"},
    )
    assert endesa["data_emissio"] != endesa["data_carrec"]
    assert endesa["origen_data_carrec_prevista"] == "PDF: etiqueta Fecha de cargo"
    assert endesa["classificacio_document"] == "ordinaria"

    naturgy = parse_naturgy(
        "Nº factura: FE456 Fecha de emisión: 20 de marzo de 2024 "
        "Fecha de cargo: 28 de marzo de 2024 "
        "Gas: Del 15 de enero de 2024 al 15 de marzo de 2024 "
        "Total a pagar 42,10 €",
        {"companyia": "Naturgy", "servei": "Gas", "fitxer_id": "n1"},
    )
    assert naturgy["data_emissio"] != naturgy["data_carrec"]
    assert naturgy["origen_data_carrec_prevista"] == "PDF: etiqueta Fecha de cargo"
    assert naturgy["classificacio_document"] == "ordinaria"
    assert "data_pagament_real" not in naturgy

    from normalitzacio import construir_esdeveniments_factura_df
    esdeveniments = construir_esdeveniments_factura_df(
        pd.DataFrame([endesa, naturgy])
    )
    assert set(esdeveniments["companyia"]) == {"Endesa", "Naturgy"}
    assert set(esdeveniments["servei"]) == {"Electricitat", "Gas"}


def test_naturgy_import_origin_tracks_labels_and_preserves_extracted_amounts(monkeypatch):
    import invoice_reader

    prefix = (
        "Nº factura: AE123 Fecha de emisión: 14/12/2024 "
        "Gas: del 01/11/2024 al 30/11/2024 "
    )
    total = invoice_reader.parse_naturgy(
        prefix + "Total a pagar 42,10 € IMPORTE TOTAL 99,99 €",
        {"companyia": "Naturgy", "servei": "Gas", "fitxer_id": "n-total"},
    )
    importe_total = invoice_reader.parse_naturgy(
        prefix.replace("AE123", "AE456")
        + "BASE IMPONIBLE 28,04 € TOTAL IVA 28,04 € IMPORTE TOTAL 29,63 €",
        {"companyia": "Naturgy", "servei": "Gas", "fitxer_id": "n-iva"},
    )
    unknown = invoice_reader.parse_naturgy(
        prefix.replace("AE123", "AE789") + "BASE IMPONIBLE 8,90 € TOTAL IVA 8,90 €",
        {"companyia": "Naturgy", "servei": "Gas", "fitxer_id": "n-unknown"},
    )
    assert total["origen_import_total"] == "Total a pagar"
    assert total["import_total"] == 42.10
    assert importe_total["origen_import_total"] == "IMPORTE TOTAL"
    assert importe_total["import_total"] == 29.63
    assert unknown["origen_import_total"] == "import_no_identificat"
    assert unknown["import_total"] is None
    assert unknown["classificacio_document"] == "regularitzacio"
    assert unknown["classificacio_document"] != "abonament"

    explicit_abono = invoice_reader.parse_naturgy(
        prefix.replace("AE123", "AE999")
        + "Nota de abono por regularización. IMPORTE TOTAL 8,90 €",
        {"companyia": "Naturgy", "servei": "Gas", "fitxer_id": "n-abono"},
    )
    assert explicit_abono["classificacio_document"] == "abonament"
    assert explicit_abono["import_total"] == 8.90
    source_diagnostic = invoice_reader.diagnosticar_procedencia_imports_naturgy(
        pd.DataFrame([total, importe_total, unknown])
    )
    source_counts = source_diagnostic["recompte"].set_index("procedencia_import_total")["documents"]
    assert source_counts["Total a pagar"] == 1
    assert source_counts["IMPORTE TOTAL"] == 1
    assert source_counts["TOTAL IVA"] == 0
    assert source_counts["import_no_identificat"] == 1
    assert len(source_diagnostic["detall_revisio"]) == 1
    assert len(source_diagnostic["ae_14_12_2024"]) == 3
    assert set(source_diagnostic["ae_14_12_2024"]["sentit_economic_documental"]) == {"desconegut"}

    # Exercise the real record-to-DataFrame path with external I/O replaced.
    monkeypatch.setattr(invoice_reader, "get_drive_service", lambda: object())
    monkeypatch.setattr(invoice_reader, "list_invoice_pdfs", lambda *_: [{
        "companyia": "Naturgy", "servei": "Gas", "fitxer_id": "synthetic",
        "fitxer_nom": "synthetic.pdf",
    }])
    monkeypatch.setattr(invoice_reader, "download_pdf_bytes", lambda *_: b"synthetic")
    monkeypatch.setattr(
        invoice_reader, "extract_pdf_text",
        lambda _: (prefix + "BASE IMPONIBLE 8,90 € TOTAL IVA 8,90 € IMPORTE TOTAL 9,80 €", 1),
    )
    extracted = invoice_reader.process_invoice_files(
        root_folder_id="synthetic-root", show_progress=False
    )
    assert "origen_import_total" in extracted.columns
    assert extracted.loc[0, "origen_import_total"] == "IMPORTE TOTAL"
    assert extracted.loc[0, "import_total"] == 9.80

    diagnosis = invoice_reader.diagnosticar_procedencia_imports_naturgy(extracted)
    assert diagnosis["camp_disponible"]
    assert diagnosis["recompte"].set_index("procedencia_import_total").loc[
        "IMPORTE TOTAL", "documents"
    ] == 1
    assert diagnosis["detall_revisio"].empty

    legacy = invoice_reader.diagnosticar_procedencia_imports_naturgy(
        extracted.drop(columns=["origen_import_total"])
    )
    assert not legacy["camp_disponible"]
    assert legacy["recompte"].iloc[0]["procedencia_import_total"] == (
        "camp_absent_actualitzar_extraccio"
    )


def test_amount_after_label_preserves_ascii_unicode_and_spaced_signs():
    from invoice_reader import amount_after_label

    cases = [
        ("IMPORTE TOTAL -29,63 €", -29.63),
        ("IMPORTE TOTAL 29,63 €", 29.63),
        ("IMPORTE TOTAL -56,69 €", -56.69),
        ("IMPORTE TOTAL -1.234,56 €", -1234.56),
        ("IMPORTE TOTAL − 1.234,56 €", -1234.56),
        ("IMPORTE TOTAL + 29,63 €", 29.63),
        ("IMPORTE TOTAL 29,63", None),
    ]
    for text, expected in cases:
        assert amount_after_label(text, r"IMPORTE\s+TOTAL") == expected


def test_four_endesa_and_naturgy_amount_after_label_callers_keep_negative_sign():
    from invoice_reader import parse_endesa, parse_naturgy

    metadata_endesa = {"companyia": "Endesa", "servei": "Electricitat", "fitxer_id": "E-sign"}
    direct_endesa = parse_endesa(
        "Nº factura FE123 IMPORTE FACTURA: -29,63 €", metadata_endesa,
    )
    fallback_endesa = parse_endesa(
        "Nº factura FE124 TOTAL IMPORTE FACTURA − 1.234,56 €", metadata_endesa,
    )
    naturgy_prefix = "Fecha de emisión: 10/02/2023 Gas: 01/01/2023 al 31/01/2023 "
    direct_naturgy = parse_naturgy(
        "Nº factura FE123 " + naturgy_prefix + "Total a pagar -56,69 €",
        {"companyia": "Naturgy", "servei": "Gas", "fitxer_id": "N-sign-direct"},
    )
    fallback_naturgy = parse_naturgy(
        "Nº factura FE124 " + naturgy_prefix + "IMPORTE TOTAL − 1.234,56 €",
        {"companyia": "Naturgy", "servei": "Gas", "fitxer_id": "N-sign-fallback"},
    )

    assert direct_endesa["import_total"] == -29.63
    assert fallback_endesa["import_total"] == -1234.56
    assert direct_naturgy["import_total"] == -56.69
    assert direct_naturgy["origen_import_total"] == "Total a pagar"
    assert fallback_naturgy["import_total"] == -1234.56
    assert fallback_naturgy["origen_import_total"] == "IMPORTE TOTAL"


def test_negative_parser_sign_flows_through_normalization_and_ae_classification():
    from invoice_reader import build_ae_economic_dataframe, parse_naturgy
    from normalitzacio import construir_esdeveniments_factura_df

    parsed = parse_naturgy(
        "Nº factura: AE123 Fecha de emisión: 10/02/2023 "
        "Gas: del 01/01/2023 al 31/01/2023 Total a pagar -29,63 €",
        {"companyia": "Naturgy", "servei": "Gas", "fitxer_id": "N-AE-sign"},
    )
    events = construir_esdeveniments_factura_df(pd.DataFrame([parsed]))
    ae = build_ae_economic_dataframe(pd.DataFrame([parsed])).iloc[0]

    assert parsed["import_total"] == -29.63
    assert events.iloc[0]["import_total"] == -29.63
    assert ae["import_total"] == -29.63
    assert ae["tipus_moviment_economic"] == "abonament"


def _factura_diagnostic(fitxer_id, import_total, **camps):
    factura = {
        "fitxer_id": fitxer_id,
        "hash_pdf": f"hash-{fitxer_id}",
        "numero_factura": f"F-{fitxer_id}",
        "companyia": "Endesa",
        "servei": "Electricitat",
        "import_total": import_total,
        "data_inici": "2024-01-01",
        "data_fi": "2024-02-01",
        "data_emissio": "2024-02-05",
        "estat_extraccio": "correcte",
    }
    factura.update(camps)
    return factura


def test_diagnostic_esdeveniments_reconciliacio_i_no_modifica_entrada():
    from normalitzacio import diagnosticar_esdeveniments_factura_df

    originals = pd.DataFrame([
        _factura_diagnostic(
            "diag-a", 10.25,
            classificacio_document="ordinaria",
            estat_classificacio_documental="identificada",
            data_carrec="2024-02-10",
            origen_data_carrec_prevista="PDF: etiqueta Fecha de cargo",
        ),
        _factura_diagnostic("diag-b", -4.50),
    ])
    copia = originals.copy(deep=True)

    diagnostic = diagnosticar_esdeveniments_factura_df(originals)
    resum = diagnostic["resum"].iloc[0]

    assert resum["documents_originals"] == 2
    assert resum["esdeveniments_generats"] == 2
    assert resum["import_original_total"] == 5.75
    assert resum["import_esdeveniments_total"] == 5.75
    assert resum["diferencia_import_total"] == 0
    assert resum["estat_reconciliacio_imports"] == "coherent"
    assert set(diagnostic["reconciliacio_individual"]["estat_reconciliacio"]) == {
        "coherent",
    }
    assert diagnostic["no_reconciliables"].empty
    assert diagnostic["resum_companyia_servei"].iloc[0]["documents"] == 2
    classificacions = diagnostic["resum_classificacio"]
    assert classificacions["classificacions_explicites"].sum() == 1
    assert classificacions["requereixen_revisio"].sum() == 1
    cobertura = diagnostic["cobertura"].set_index("camp")
    assert cobertura.loc["data_carrec_prevista", "documents_amb_valor"] == 1
    assert cobertura.loc["data_disponibilitat", "documents_amb_valor"] == 0
    assert cobertura.loc["data_pagament_real", "documents_amb_valor"] == 0
    pd.testing.assert_frame_equal(originals, copia)


def test_diagnostic_detecta_diferencies_individuals_compensades():
    from normalitzacio import (
        construir_esdeveniments_factura_df,
        diagnosticar_esdeveniments_factura_df,
    )

    originals = pd.DataFrame([
        _factura_diagnostic("match-a", 10.0),
        _factura_diagnostic("match-b", 20.0),
    ])
    esdeveniments = construir_esdeveniments_factura_df(originals)
    esdeveniments.loc[0, "import_total"] = 20.0
    esdeveniments.loc[1, "import_total"] = 10.0

    diagnostic = diagnosticar_esdeveniments_factura_df(
        originals, esdeveniments
    )
    resum = diagnostic["resum"].iloc[0]
    files = diagnostic["reconciliacio_individual"].set_index("fitxer_id")

    assert resum["diferencia_import_total"] == 0
    assert resum["estat_reconciliacio_imports"] == "coherent"
    assert files.loc["match-a", "diferencia_import"] == 10.0
    assert files.loc["match-b", "diferencia_import"] == -10.0
    assert set(files["estat_reconciliacio"]) == {"diferencia"}
    assert len(diagnostic["incidencies_estructurals"]) == 2

    ids_repetits = pd.DataFrame([
        _factura_diagnostic("id-repetit", 1.0, hash_pdf="hash-repetit"),
        _factura_diagnostic("id-repetit", 2.0, hash_pdf="hash-repetit"),
    ])
    events_repetits = construir_esdeveniments_factura_df(ids_repetits)
    diagnostic_repetits = diagnosticar_esdeveniments_factura_df(
        ids_repetits, events_repetits
    )
    assert len(diagnostic_repetits["esdeveniments"]) == 2
    assert set(
        diagnostic_repetits["reconciliacio_individual"]["estat_reconciliacio"]
    ) == {"correspondencia_ambigua"}

def test_diagnostic_duplica_imports_i_classifica_imports_absents_invalids_i_negatius():
    from normalitzacio import diagnosticar_esdeveniments_factura_df

    originals = pd.DataFrame([
        _factura_diagnostic("dup-a", 12.0, hash_pdf="mateix-hash"),
        _factura_diagnostic("dup-b", 12.0, hash_pdf="mateix-hash"),
        _factura_diagnostic("absent", None),
        _factura_diagnostic("invalid", "no és import"),
        _factura_diagnostic("no-finit", float("inf")),
        _factura_diagnostic("negative", -7.5),
    ])

    diagnostic = diagnosticar_esdeveniments_factura_df(originals)
    resum = diagnostic["resum"].iloc[0]

    assert resum["documents_originals"] == 6
    assert resum["esdeveniments_generats"] == 6
    assert resum["import_duplicats_exclosos"] == 12.0
    assert resum["import_no_exclosos"] == 4.5
    assert resum["import_original_valids"] == 3
    assert resum["import_original_absents"] == 1
    assert resum["import_originals_invalids"] == 2
    assert bool(resum["totals_parcials"])
    assert diagnostic["esdeveniments"]["data_pagament_real"].isna().all()


def test_diagnostic_mostra_mancances_de_duplicats_i_gestiona_buit():
    from normalitzacio import diagnosticar_esdeveniments_factura_df

    originals = pd.DataFrame([
        _factura_diagnostic("dup-complet", 8.0, hash_pdf="hash-duplicat"),
        _factura_diagnostic(
            "dup-incomplet", 8.0, hash_pdf="hash-duplicat",
            numero_factura=None, data_inici=None,
        ),
        _factura_diagnostic(
            None, 3.0, factura_id=None,
            numero_factura=None,
        ),
        _factura_diagnostic(
            "periode-invertit", 5.0,
            data_inici="2024-03-01", data_fi="2024-02-01",
        ),
    ])
    diagnostic = diagnosticar_esdeveniments_factura_df(originals)
    events = diagnostic["esdeveniments"]
    mancances = diagnostic["mancances_obligatories"]

    event_duplicat_incomplet = events.loc[
        events["fitxer_id"].eq("dup-incomplet")
    ].iloc[0]
    manca_duplicat_incomplet = mancances.loc[
        mancances["fitxer_id"].eq("dup-incomplet")
    ].iloc[0]
    assert event_duplicat_incomplet["estat_validacio"] == "duplicat_exclos"
    assert bool(manca_duplicat_incomplet["duplicat_exclos"])
    assert "numero_factura" in manca_duplicat_incomplet[
        "camps_obligatoris_absents"
    ]

    event_sense_id = events.loc[
        events["factura_id"].isna() & events["fitxer_id"].isna()
    ].iloc[0]
    assert event_sense_id["estat_validacio"] == "revisar"
    per_revisar_sense_id = diagnostic["documents_revisar"].loc[
        diagnostic["documents_revisar"]["factura_id"].isna()
        & diagnostic["documents_revisar"]["fitxer_id"].isna()
    ].iloc[0]
    assert "identificador" in per_revisar_sense_id["motiu_revisio"]
    assert not diagnostic["incidencies_estructurals"]["tipus"].eq(
        "incomplet_no_marcat_per_revisio"
    ).any()
    assert diagnostic["incidencies_estructurals"]["tipus"].eq(
        "periode_invertit"
    ).any()

    buit = diagnosticar_esdeveniments_factura_df(pd.DataFrame())
    assert buit["esdeveniments"].empty
    assert buit["reconciliacio_individual"].empty
    assert buit["resum"].iloc[0]["documents_originals"] == 0
    assert pd.isna(buit["resum"].iloc[0]["import_original_total"])
