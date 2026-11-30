from invoice_reader import classify_invoice_type, classify_invoice_type_from_text


def test_factura_sense_indicis_es_ordinaria():
    text = "Factura de subministrament. Import factura: 42,50 EUR."
    assert classify_invoice_type_from_text(text) == "ordinaria"


def test_lectura_estimada_no_implica_regularitzacio():
    text = "Lectura estimada del comptador. Total factura: 35,20 EUR."
    assert classify_invoice_type_from_text(text) == "ordinaria"


def test_detecta_regularitzacio_endesa_plantilla_antiga():
    text = "Esta factura regulariza su lectura anterior."
    assert classify_invoice_type_from_text(text) == "regularitzacio"


def test_detecta_regularizacion_castella():
    text = "Concepto: regularización de consumos anteriores."
    assert classify_invoice_type_from_text(text) == "regularitzacio"


def test_detecta_regularitzacio_catala():
    text = "Aquesta factura inclou una regularització del període anterior."
    assert classify_invoice_type_from_text(text) == "regularitzacio"


def test_detecta_factura_rectificativa():
    text = "Factura rectificativa de la factura anterior."
    assert classify_invoice_type_from_text(text) == "regularitzacio"


def test_detecta_nota_de_abono():
    text = "Nota de abono por importe facturado anteriormente."
    assert classify_invoice_type_from_text(text) == "regularitzacio"



def test_classificacio_naturgy_per_prefix_es_mante():
    assert classify_invoice_type("FE123456") == "ordinaria"
    assert classify_invoice_type("AE123456") == "regularitzacio"
    assert classify_invoice_type("S25CON123456") == "no_identificada"


def test_detecta_regularitzacio_o_ajust_endesa():
    text = "Observació: Regularització o ajust del període anterior."
    assert classify_invoice_type_from_text(text) == "regularitzacio"



def test_parseig_detall_subministrament_aigua_quota_i_tram():
    from invoice_reader import parse_aigues_subministrament_detall

    text = """
    DETALL CONCEPTES A PAGAR
    Quota del servei                                      18,66     10%
    Consum
    Tram fins a 2 m³                         2       0,8229       1,65     10%
    SUBMINISTRAMENT D'AIGUA                              20,31
    """
    resultat = parse_aigues_subministrament_detall(text)

    assert resultat["estat_detall_subministrament"] == "complet"
    assert resultat["import_quota_servei_aigua"] == 18.66
    assert resultat["import_consum_variable_aigua"] == 1.65
    assert resultat["consum_m3_detall_subministrament"] == 2.0
    assert resultat["preu_mitja_variable_aigua_eur_m3"] == 0.825
    assert resultat["trams_consum_aigua"][0]["preu_eur_m3"] == 0.8229


def test_parseig_detall_subministrament_aigua_suma_trams():
    from invoice_reader import parse_aigues_subministrament_detall

    text = """
    Quota del servei 18,66 10%
    Consum
    Tram fins a 2 m³ 2 0,8229 1,65 10%
    Tram de 2 a 5 m³ 3 1,2345 3,70 10%
    SUBMINISTRAMENT D'AIGUA 24,01
    """
    resultat = parse_aigues_subministrament_detall(text)

    assert resultat["import_consum_variable_aigua"] == 5.35
    assert resultat["consum_m3_detall_subministrament"] == 5.0
    assert len(resultat["trams_consum_aigua"]) == 2
