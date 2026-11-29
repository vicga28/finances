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
