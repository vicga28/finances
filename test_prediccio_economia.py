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
