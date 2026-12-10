import pandas as pd
import pytest

from diagnostic_components_batch import exportar_informe_zip, processar_lot_documents
from integracio_models_explicatius import seleccionar_regim_i_contracte_asof
from models_components_energia_gas import carregar_components_mas09_zip
from models_cost_ordinari import estimar_cost_ordinari_asof, preparar_context_cost_ordinari
from test_diagnostic_components_batch import NATURGY_ORDINARY_SYNTHETIC, _pdf_multiline


GAS = (NATURGY_ORDINARY_SYNTHETIC.replace(
    "Término fijo", "Detalle de la factura\nTérmino fijo"
).replace("Total gas\n16,32 EUR\n", "").replace(
    "55 kWh\n0,045038 EUR/kWh\n2,48 €\nPeriodo de 01.01.2026 a 05.02.2026\n94 kWh\n0,042596 EUR/kWh\n4,00€",
    "149 kWh\n0,043490 EUR/kWh\n6,48 €",
))

PVPC = """Factura de electricidad PVPC
Energía XXI
Fecha emisión factura: 15/02/2026
Periodo de consumo: 01/01/2026 a 30/01/2026
Detalle de la factura
Facturación por potencia contratada
8,00 EUR
P1
5 kW x 12,166667 EUR/kW y año x (30 /365) días ... 5,00 EUR
P3 2,5 kW x 14,6 EUR/kW y año x (30 /365) días ... 3,00 EUR
Facturación por energía consumida
14,50 EUR
P1 20 kWh x 0,10 EUR/kWh ... 2,00 EUR
P2 30 kWh x 0,05 EUR/kWh ... 1,50 EUR
P3 50 kWh x 0,02 EUR/kWh ... 1,00 EUR
Costes de la energía 100 kWh x 0,10 EUR/kWh ... 10,00 EUR
Financiación Bono Social 30 días x 0,01 EUR/día x 1,000000 ... 0,30 EUR
Impuesto electricidad: (22,50 EUR X 4 %) ... 0,90 EUR
Alquiler del contador: (30 días x 0,03 EUR/día) ... 0,90 EUR
IVA normal: 10 % s/ 24,60 ... 2,46 EUR
TOTAL IMPORTE FACTURA 27,06 EUR"""

ORIGIN = "2026-02-20"


def _produce(body, *, company="Naturgy", extra=()):
    reports = [body.replace("15/02/2026", date) for date in (
        "15/09/2025", "15/11/2025", "15/01/2026",
    )] + list(extra)
    batch = processar_lot_documents([
        {"companyia": company, "pdf_bytes": _pdf_multiline(text)} for text in reports
    ])
    assert batch["errors"] == 0, batch["errors_df"].to_dict("records")
    mas09 = carregar_components_mas09_zip(exportar_informe_zip(batch))
    physical = batch["documents"][["document_id", "hash_pdf", "servei", "companyia"]].copy()
    physical["data_inici"] = pd.date_range("2025-03-01", periods=len(physical), freq="2MS")
    physical["data_fi"] = physical["data_inici"] + pd.Timedelta(days=29)
    physical["consum_model_normalitzat"] = 149.0 if company == "Naturgy" else 100.0
    physical["unitat_consum_model"] = "kwh"
    physical["consum_apte_model_base"] = True
    return mas09, physical


def _predict(mas09, physical, *, service="Gas", policy="emissio_aproximada", origin=ORIGIN):
    context = preparar_context_cost_ordinari(
        mas09, servei=service, data_origen=origin, politica_disponibilitat=policy,
    )
    return estimar_cost_ordinari_asof(
        context, physical, servei=service,
        consum_fisic={"consum_previst": 149 if service == "Gas" else 100, "unitat": "kWh"},
        dies_prevists=64 if service == "Gas" else 30,
    )


def test_gas_ordinary_is_complete_even_with_an_unpriced_extraordinary_component():
    latest = GAS.replace("Total a pagar", (
        "Descuento no aplica\nSense altres càrrecs\nSin abono\n"
        "Ajuste por periodo anterior\nTotal a pagar"
    ))
    mas09, physical = _produce(GAS, extra=(latest,))
    result = _predict(mas09, physical)
    assert result["estat_cost_ordinari"] == "ordinari_complet", result
    assert result["import_ordinari_estimat_eur"] == pytest.approx(19.75, abs=0.01)
    assert result["quantitats_facturables_ordinaries"] == {"terme_variable_tram": 149.0, "impost_hidrocarburs": 149.0}
    assert "regularitzacio" in result["components_extraordinaris_no_estimats"]
    assert result["import_extraordinari_estimat_eur"] is None
    assert result["import_total_estimat_eur"] is None
    assert not result["pagament_confirmat"]
    strict = seleccionar_regim_i_contracte_asof(
        mas09, servei="Gas", data_origen=ORIGIN, politica_disponibilitat="emissio_aproximada",
    )
    assert "regularitzacio" in strict["contracte_condicionals_pendents"]
    assert _predict(mas09, physical, policy="acreditada")["import_ordinari_estimat_eur"] is None


def test_pvpc_uses_named_tranches_and_does_not_partition_the_full_energy_charge():
    mas09, physical = _produce(PVPC, company="Endesa")
    result = _predict(mas09, physical, service="Electricitat")
    assert result["estat_cost_ordinari"] == "ordinari_complet", result
    assert result["import_ordinari_estimat_eur"] == pytest.approx(27.06, abs=0.01)
    assert result["quantitats_facturables_ordinaries"] == {
        "cost_energia": 100.0, "energia_pvpc_p1": 20.0, "energia_pvpc_p2": 30.0, "energia_pvpc_p3": 50.0,
    }
    assert result["import_total_estimat_eur"] is None
    incompatible = physical.assign(consum_model_normalitzat=110.0)
    assert _predict(mas09, incompatible, service="Electricitat")[
        "motiu_cost_ordinari"
    ] == "enllac_i_quantitats_fisiques_compatibles_insuficients"
    historic_tempo = mas09.loc[mas09["data_emissio"].eq("2025-09-15")].assign(
        document_id="HISTORIC-TEMPO", hash_pdf="HASH-TEMPO", regim_tarifari="Tempo Happy",
        plantilla_id="plantilla-endesa-tempo-happy", data_emissio=pd.Timestamp("2025-04-15"),
        preu_unitari=1000.0,
    )
    transition = _predict(pd.concat([historic_tempo, mas09]), physical, service="Electricitat")
    assert transition["import_ordinari_estimat_eur"] == result["import_ordinari_estimat_eur"]
    assert "HISTORIC-TEMPO" not in transition["documents_parametres_ordinaris_asof"]
    ambiguous, physical = _produce(PVPC.replace("P2 30", "30"), company="Endesa")
    blocked = _predict(ambiguous, physical, service="Electricitat")
    assert blocked["import_ordinari_estimat_eur"] is None
    assert "energia_pvpc_tram_sense_etiqueta" in blocked["components_estructurals_no_resolts"]


@pytest.mark.parametrize("adjustment,field,name", [
    ("Descuento 0,00 EUR", "components_naturalesa_no_determinada", "descompte"),
    ("Descuento contractual recurrente", "components_recurrents_no_resolts", "descompte"),
    ("missing_hydro", "components_estructurals_no_resolts", "impost_hidrocarburs"),
])
def test_uncertain_ordinary_components_block_completion(adjustment, field, name):
    if adjustment == "missing_hydro":
        latest = "\n".join(line for line in GAS.splitlines() if not line.startswith("Impuesto Especial"))
    else:
        latest = GAS.replace("Total a pagar", f"{adjustment}\nTotal a pagar")
    mas09, physical = _produce(GAS, extra=(latest,))
    result = _predict(mas09, physical)
    assert result["import_ordinari_estimat_eur"] is None
    assert name in result[field]


def test_documented_recurring_discount_enters_ordinary_tax_base_and_cost():
    body = GAS.replace("Base imponible", (
        "Descuento contractual recurrente 64 días x -0,01 EUR/día ... -0,64 EUR\nBase imponible"
    )).replace("16,32", "15,68").replace("3,43", "3,29").replace("19,75", "18,97")
    mas09, physical = _produce(body)
    result = _predict(mas09, physical)
    assert result["components_recurrents"] == ("descompte",)
    assert result["import_ordinari_estimat_eur"] == pytest.approx(18.97, abs=0.01), result


def test_adjustment_history_asof_legacy_and_late_proof():
    adjustment = GAS.replace("Término fijo", "Abono por rectificación -1,00 EUR\nTérmino fijo")
    regularisation = GAS.replace("Término fijo", "Regularización de lectura anterior 1,00 EUR\nTérmino fijo")
    regularisation = regularisation.replace("15/02/2026", "16/02/2026")
    future = adjustment.replace("15/02/2026", "15/05/2026")
    mas09, physical = _produce(GAS, extra=(adjustment, regularisation, future))
    result = _predict(mas09, physical, origin="2026-06-01")
    assert result["import_ordinari_estimat_eur"] is not None
    adjustments = {item["component"]: item for item in result["ajustos_extraordinaris_documentats_asof"]}
    assert len(result["ajustos_extraordinaris_documentats_asof"]) == 2
    credit = adjustments["abonament"]
    assert credit["valor_numeric"] == -1.0
    assert credit["naturalesa_documental"] == "abonament"
    assert adjustments["regularitzacio"]["valor_numeric"] == 1.0
    assert adjustments["regularitzacio"]["naturalesa_documental"] == "regularitzacio"
    assert _predict(mas09, physical, origin="2026-02-01")["ajustos_extraordinaris_documentats_asof"] == ()
    legacy = mas09.drop(columns="estat_documental_component")
    assert _predict(legacy, physical)["motiu_cost_ordinari"] == "evidencia_mas09_ordinaria_absent_o_legacy"

    mas09["data_disponibilitat"] = pd.to_datetime(mas09["data_emissio"])
    condition = mas09["component"].eq("descompte") & mas09["data_emissio"].eq("2026-01-15")
    mas09.loc[condition, "data_disponibilitat"] = pd.Timestamp("2026-02-25")
    result = _predict(mas09, physical, policy="acreditada")
    assert result["import_ordinari_estimat_eur"] is None
    assert _predict(mas09, physical, policy="acreditada", origin="2026-02-26")["import_ordinari_estimat_eur"] is not None
