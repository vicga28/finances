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
