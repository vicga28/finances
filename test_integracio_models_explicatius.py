import pandas as pd
import pytest
from io import BytesIO
from zipfile import ZipFile
import calendari_explicatiu
import integracio_models_explicatius as integration
import models_components_energia_gas as candidate_models
import diagnostic_components_batch as mas09_producer

from integracio_models_explicatius import (
    comprovar_preparacio_experiment_models_explicatius,
    construir_context_asof,
    construir_driver_provider_diagnostic,
    estimar_import_documental_asof,
    enriquir_calendari_amb_imports_univocs,
    seleccionar_regim_i_contracte_asof,
    validar_fonts_models_explicatius,
)
from backtesting_components_explicatius import executar_backtesting_components_energia_gas
from models_components_energia_gas import (
    carregar_components_mas09_zip,
    construir_predictor_rolling_origin_components,
    preparar_mostra_components_asof,
    vincular_components_amb_consums_fisics,
)
from test_components_economics import (
    ENDESA_TEMPO_HAPPY_SYNTHETIC,
    ENERGIA_XXI_PVPC_SYNTHETIC,
    NATURGY_ORDINARY_SYNTHETIC,
)
from test_diagnostic_components_batch import _pdf_multiline
from models_explicatius import construir_base_explicativa
from normalitzacio import normalitzar_factures


def test_mas09_pipe_contract_and_unit_adapter_preserve_source():
    raw = pd.DataFrame([
        {"components_obligatoris_contracte": "energia_p1 | iva | impost_electric",
         "unitat": "EUR", "unitat_preu": "kWh", "unitat_quantitat": "kWh",
         "preu_unitari": 0.24, "quantitat": 10.0, "divisor_temporal": pd.NA,
         "unitat_divisor": pd.NA},
        {"components_obligatoris_contracte": "terme_fix",
         "unitat": "EUR", "unitat_preu": "mystery", "unitat_quantitat": "mystery",
         "preu_unitari": 1.0, "quantitat": 1.0},
    ])
    names = integration._name_set(raw.iloc[0]["components_obligatoris_contracte"])
    adapted = integration.adaptar_unitats_mas09_per_model(raw)
    assert names == ("energia_p1", "iva", "impost_electric")
    assert adapted.loc[0, "unitat_preu"] == "EUR/kwh"
    assert adapted.loc[1, "unitat_preu"] == "mystery"
    assert raw.loc[0, "unitat_preu"] == "kWh"


def _invoice(hash_pdf, issue, available=None, *, end=None, amount=20.0, consumption=10.0):
    issue = pd.Timestamp(issue)
    period_end = pd.Timestamp(end) if end else issue - pd.Timedelta(days=2)
    return {
        "hash_pdf": hash_pdf,
        "factura_id": f"F-{hash_pdf}",
        "servei": "Gas",
        "companyia": "Naturgy",
        "data_emissio": issue,
        "data_disponibilitat": pd.Timestamp(available) if available else pd.NaT,
        "data_inici": period_end - pd.Timedelta(days=59),
        "data_fi": period_end,
        "import_total": amount,
        "consum": consumption,
        "unitat_consum": "kWh",
        "tipus_factura": "ordinaria",
        "duplicat_exclos": False,
    }


def _component(hash_pdf, issue, available=None, *, rate=0.1, regime="Gas"):
    return {
        "document_id": f"D-{hash_pdf}",
        "hash_pdf": hash_pdf,
        "servei": "Gas",
        "companyia": "Naturgy",
        "component": "terme_variable",
        "tram_id": "T1",
        "naturalesa_documental": "ordinaria",
        "causa_documental": "consum_ordinari",
        "duplicat_exclos": False,
        "regim_tarifari": regime,
        "data_emissio": pd.Timestamp(issue),
        "data_disponibilitat": pd.Timestamp(available) if available else pd.NaT,
        "valor_numeric": pd.NA,
        "unitat": "EUR",
        "quantitat": 10.0,
        "unitat_quantitat": "kWh",
        "preu_unitari": rate,
        "unitat_preu": "EUR/kWh",
        "estat_extraccio": "extret",
        "aptitud_cost_fix": "no_aplicable",
        "aptitud_cost_variable": "apte_documentalment",
        "aptitud_estimacio_tarifa": "apte_documentalment",
    }


def _full_candidate_fixture(service, regime, *, cadence_months=1):
    if service == "Electricitat" and regime == "Tempo Happy":
        company = "Endesa"
        cost_specs = {
            "potencia_punta": (0.10, "EUR/kW/dia", 4.0, "kW"),
            "potencia_valle": (0.08, "EUR/kW/dia", 4.0, "kW"),
            "energia_happy": (0.10, "EUR/kWh", 80.0, "kWh"),
            "energia_resto": (0.20, "EUR/kWh", 20.0, "kWh"),
        }
    elif service == "Electricitat" and regime == "PVPC":
        company = "Endesa"
        cost_specs = {
            "potencia_pvpc_p1": (0.10, "EUR/kW/dia", 4.0, "kW"),
            "potencia_pvpc_p3": (0.08, "EUR/kW/dia", 4.0, "kW"),
            "energia_pvpc_p1": (0.10, "EUR/kWh", 50.0, "kWh"),
            "energia_pvpc_p2": (0.20, "EUR/kWh", 30.0, "kWh"),
            "energia_pvpc_p3": (0.05, "EUR/kWh", 20.0, "kWh"),
        }
    else:
        company = "Naturgy"
        regime = "no_identificat"
        cost_specs = {
            "terme_fix": (0.30, "EUR/dia", None, None),
            "terme_variable_tram": (0.08, "EUR/kWh", 100.0, "kWh"),
            "impost_hidrocarburs": (0.002, "EUR/kWh", 100.0, "kWh"),
            "lloguer_comptador": (0.10, "EUR/dia", None, None),
        }
    cost_names = tuple(cost_specs)
    tax_names = ("impost_electric", "iva") if service == "Electricitat" else ("iva",)
    required = (*cost_names, *tax_names)
    rows = []
    physical = []
    first_start = "2023-01-01" if cadence_months == 1 else "2024-01-01"
    final_start = "2024-10-01" if cadence_months == 1 else "2025-01-01"
    period_starts = pd.date_range(
        first_start, final_start, freq=f"{cadence_months}MS"
    )
    periods = []
    for month in period_starts:
        period_end = month + pd.DateOffset(months=cadence_months) - pd.Timedelta(days=1)
        periods.append((month, period_end + pd.Timedelta(days=5)))
    for index, (period_start, issue) in enumerate(periods, start=1):
        document_id = f"SYN-{service[:1]}-{index}"
        hash_pdf = f"HASH-{document_id}"
        available = pd.Timestamp(issue) + pd.Timedelta(days=1)
        period_end = pd.Timestamp(period_start) + pd.DateOffset(months=cadence_months) - pd.Timedelta(days=1)
        physical.append({
            "document_id": document_id, "hash_pdf": hash_pdf, "factura_id": document_id,
            "servei": service, "companyia_normalitzada": company, "companyia": company,
            "data_inici": pd.Timestamp(period_start), "data_fi": period_end,
            "data_emissio": pd.Timestamp(issue), "data_disponibilitat": available,
            "consum_model_normalitzat": 100.0, "consum_kwh_normalitzat": 100.0,
            "unitat_consum_model": "kwh", "consum_apte_model_base": True,
            "aptitud_fisica": True, "duplicat_exclos": False,
        })
        costs: dict[str, float] = {}
        for component, (rate, price_unit, quantity, quantity_unit) in cost_specs.items():
            # Els imports històrics són distints perquè la conciliació sintètica
            # disposi de correspondències unívoques per document i moviment.
            rate = rate * (1.0 + 0.025 * index)
            if component.startswith(("energia_", "terme_variable")):
                # El preu conegut pels darrers documents canvia; una mediana
                # as-of de tot l'històric no és el mateix que l'últim import.
                rate = rate * (1.2 if index > len(periods) - 3 else 0.5)
            elif component == "impost_hidrocarburs":
                rate = rate * (1.2 if index > len(periods) - 3 else 0.5)
            amount = rate * quantity if quantity is not None else rate * 30
            if price_unit.casefold() in {"eur/kw/dia", "eur/kw/day"}:
                amount = rate * float(quantity) * 30
            costs[component] = amount
            rows.append({
                "document_id": document_id, "hash_pdf": hash_pdf, "servei": service,
                "companyia": company, "regim_tarifari": regime,
                "naturalesa_documental": "ordinaria", "causa_documental": "consum_ordinari",
                "components_obligatoris_contracte": repr(required),
                "components_condicionals_contracte": "()",
                "data_emissio": pd.Timestamp(issue), "data_disponibilitat": available,
                "duplicat_exclos": False, "component": component,
                "tram_id": f"{document_id}-{component}", "valor_numeric": amount,
                "unitat": "EUR", "estat_extraccio": "extret", "rol_valor": "component",
                "quantitat": quantity, "unitat_quantitat": quantity_unit,
                "preu_unitari": rate, "unitat_preu": price_unit,
                "dies": 30, "import_calculat_eur": amount,
            })
        electric_base = sum(value for component, value in costs.items()
                            if component.startswith(("energia_", "potencia_", "terme_energia", "terme_potencia", "cost_energia")))
        electric_tax = electric_base * 5.1126963 / 100 if service == "Electricitat" else 0.0
        vat_base = sum(costs.values()) + electric_tax
        tax_values = {"impost_electric": (electric_base, 5.1126963, electric_tax)} if service == "Electricitat" else {}
        tax_values["iva"] = (vat_base, 21.0, vat_base * 0.21)
        for tax, (base, rate, charge) in tax_values.items():
            tram = f"{document_id}-{tax}"
            rows.extend([
                {"document_id": document_id, "hash_pdf": hash_pdf, "servei": service,
                 "companyia": company, "regim_tarifari": regime, "naturalesa_documental": "ordinaria",
                 "causa_documental": "consum_ordinari", "components_obligatoris_contracte": repr(required),
                 "components_condicionals_contracte": "()", "data_emissio": pd.Timestamp(issue),
                 "data_disponibilitat": available, "duplicat_exclos": False,
                 "component": "base_imposable", "tram_id": tram, "valor_numeric": base,
                 "unitat": "EUR", "estat_extraccio": "extret", "rol_valor": "quantitat"},
                {"document_id": document_id, "hash_pdf": hash_pdf, "servei": service,
                 "companyia": company, "regim_tarifari": regime, "naturalesa_documental": "ordinaria",
                 "causa_documental": "consum_ordinari", "components_obligatoris_contracte": repr(required),
                 "components_condicionals_contracte": "()", "data_emissio": pd.Timestamp(issue),
                 "data_disponibilitat": available, "duplicat_exclos": False,
                 "component": tax, "tram_id": tram, "valor_numeric": charge,
                 "unitat": "EUR", "estat_extraccio": "extret", "rol_valor": "component",
                 "import_calculat_eur": charge},
                {"document_id": document_id, "hash_pdf": hash_pdf, "servei": service,
                 "companyia": company, "regim_tarifari": regime, "naturalesa_documental": "ordinaria",
                 "causa_documental": "consum_ordinari", "components_obligatoris_contracte": repr(required),
                 "components_condicionals_contracte": "()", "data_emissio": pd.Timestamp(issue),
                 "data_disponibilitat": available, "duplicat_exclos": False,
                 "component": "percentatge_impost_electric" if tax == "impost_electric" else "percentatge_iva",
                 "tram_id": tram, "valor_numeric": rate, "unitat": "%", "estat_extraccio": "extret",
                 "rol_valor": "percentatge"},
            ])
    return pd.DataFrame(physical), pd.DataFrame(rows), required, company, regime


def _movements():
    return pd.DataFrame([
        {"Any": 2024, "Mes": 3, "Dia": 15, "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Gas", "Import": 20.0},
        {"Any": 2024, "Mes": 4, "Dia": 15, "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Gas", "Import": 21.0},
        {"Any": 2024, "Mes": 6, "Dia": 15, "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": "Gas", "Import": 22.0},
    ])


@pytest.mark.parametrize("service,template,cadence,consumption", [
    ("Gas", NATURGY_ORDINARY_SYNTHETIC, 2, 149.0),
    ("Electricitat", ENDESA_TEMPO_HAPPY_SYNTHETIC, 1, 99.227),
    ("Electricitat", ENERGIA_XXI_PVPC_SYNTHETIC, 1, 76.95),
], ids=["gas-bimestral", "tempo-happy", "pvpc"])
def test_batch_mas09_zip_contract_reaches_provider(service, template, cadence, consumption):
    company = "Naturgy" if service == "Gas" else "Endesa"
    is_pvpc = template == ENERGIA_XXI_PVPC_SYNTHETIC
    negatives = "\nSense regularització\nSin abono\nOtros cargos no aplica\n"
    if service == "Gas":
        negatives = negatives.replace("Otros cargos no aplica", "Sense altres càrrecs")
        negatives += "Intereses moratorios no aplica\n"
        # Un mateix preu documentat per a tot el consum del període.
        template = template.replace(
            "55 kWh\n0,045038 EUR/kWh\n2,48 €\nPeriodo de 01.01.2026 a 05.02.2026\n94 kWh\n0,042596 EUR/kWh\n4,00€",
            "149 kWh\n0,043490 EUR/kWh\n6,48 €",
        )
    elif not is_pvpc:
        template = template.replace("Eur/kW x", "Eur/kW/día x").replace("37,69 Eur", "37,51 Eur").replace(
            "Resto de horas 19,062 kWh x 0,327130 Eur/kWh .... 6,24 €\n"
            "Resto de horas 44,163 kWh x 0,327081 Eur/kWh .... 14,44 €",
            "Resto de horas 63,225 kWh x 0,327086 Eur/kWh .... 20,68 €",
        )
    starts = pd.date_range("2025-01-01", periods=5, freq=f"{cadence}MS")
    inputs, invoices = [], []
    for start in starts:
        end = start + pd.DateOffset(months=cadence) - pd.Timedelta(days=1)
        issue = end + pd.Timedelta(days=5)
        register = issue + pd.Timedelta(days=10)
        body = "\n".join(line for line in template.splitlines()
                         if not line.startswith(("Fecha emisión", "Fecha de cargo", "Periodo de consumo:")))
        if service == "Gas":
            body = body.replace("04.12.2025 a 31.12.2025", f"{start:%d.%m.%Y} a {end:%d.%m.%Y}")
        body += f"\nFecha emisión factura: {issue:%d/%m/%Y}\n" + negatives
        pdf = _pdf_multiline(body + "Descuento no aplica")
        inputs.append({"pdf_bytes": pdf, "companyia": company})
        invoices.append({
            "factura_id": f"SYN-{start:%Y%m}", "numero_factura": f"SYN-{start:%Y%m}",
            "hash_pdf": mas09_producer.sha256_document(pdf),
            "servei": service, "companyia": company, "tipus_factura": "ordinaria",
            "data_inici": start, "data_fi": end, "data_emissio": issue,
            "data_carrec": register, "origen_data_carrec_prevista": "fixture_sintetic_explicita",
            "data_registre_economic_observada": register,
            "import_total": 19.75 if service == "Gas" else (32.17 if is_pvpc else 47.64),
            "consum": consumption, "unitat_consum": "kWh", "tipus_lectura": "real",
            "lectures": [{"consum_m3": 10.0, "consum_kwh": consumption}] if service == "Gas" else [],
            "duplicat_exclos": False,
        })

    next_start = starts[-1] + pd.DateOffset(months=cadence)
    next_issue = next_start + pd.DateOffset(months=cadence) + pd.Timedelta(days=4)
    future = body.replace(f"{issue:%d/%m/%Y}", f"{next_issue:%d/%m/%Y}")
    if service == "Gas":
        next_end = next_issue - pd.Timedelta(days=5)
        future = future.replace(f"{start:%d.%m.%Y} a {end:%d.%m.%Y}", f"{next_start:%d.%m.%Y} a {next_end:%d.%m.%Y}")
    future = future.replace("Otros cargos no aplica\n", "").replace("Sense altres càrrecs\n", "")
    future += "Descuento 1,00 EUR 2,00 EUR"
    future_pdf = _pdf_multiline(future)
    inputs.extend([inputs[-1], {"pdf_bytes": future_pdf, "companyia": company}])
    report = mas09_producer.processar_lot_documents(inputs)
    assert report["errors"] == 0
    components = carregar_components_mas09_zip(mas09_producer.exportar_informe_zip(report))
    duplicate = components.loc[components["component"].eq("__document_duplicat__")]
    assert duplicate["duplicat_exclos"].tolist() == [True]
    discounts = components.loc[components["component"].eq("descompte")]
    assert discounts["estat_condicional"].value_counts().to_dict() == {
        "no_aplicable_acreditat": 5, "indeterminat": 1,
    }
    assert discounts["valor_numeric"].isna().all()
    assert set(discounts["estat_valor"]) == {"no_aplicable_acreditat", "ambiguu"}
    assert set(discounts["evidencia_condicional"]) == {
        "no_aplicabilitat_explicita", "component_present_ambiguu",
    }
    future_rows = components.loc[components["hash_pdf"].eq(mas09_producer.sha256_document(future_pdf))]
    absent = future_rows.loc[future_rows["component"].eq("altres_carregs")].iloc[0]
    if not is_pvpc:
        assert absent["estat_valor"] == "absent"
        assert absent["estat_condicional"] == "indeterminat"
        assert pd.isna(absent["valor_numeric"])
    if template.startswith("Factura de electricidad Tempo Happy"):
        zero = components.loc[components["component"].eq("energia_happy")]
        assert zero["estat_valor"].eq("zero_explictit").all()
        assert zero["valor_numeric"].eq(0).all()
    mas10 = report["tables"]["MAS-10"]
    denominators = mas10["documents_denominador_component_aplicable"]
    assert denominators.max() == 6
    if not is_pvpc:
        assert denominators.loc[mas10["component"].eq("descompte")].tolist()
        assert denominators.loc[mas10["component"].eq("descompte")].eq(1).all()
    mas11 = report["tables"]["MAS-11"]
    complete_vat = mas11.loc[mas11["component_fiscal"].eq("iva")
                             & mas11["estat_parametres"].eq("complet_per_tram")]
    assert complete_vat["document_id"].nunique() == 6

    invoices = pd.DataFrame(invoices)
    training = construir_base_explicativa(normalitzar_factures(invoices))
    assert training["consum_apte_model_base"].all(), training["motiu_exclusio_model"].tolist()
    target = next_issue + pd.Timedelta(days=10)
    origin = issue + pd.Timedelta(days=1)
    movements = pd.DataFrame([
        {"Any": row.data_carrec.year, "Mes": row.data_carrec.month, "Dia": row.data_carrec.day,
         "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": service, "Import": row.import_total}
        for row in invoices.itertuples()
    ])
    def forecast(source, policy="emissio_aproximada", *, ordinary=False):
        provider = construir_driver_provider_diagnostic(
            movements, source, retard_mesos_complets=0, factures_raw_df=invoices,
            incloure_candidat_ordinari=ordinary,
        )
        return provider(
            training, servei=service, data_origen=origin, mes_objectiu=target, horitzo_meses=cadence,
            politica_disponibilitat=policy, calendar_training_df=invoices,
        )

    observed = forecast(components)
    trace = observed["traçabilitat_periodes"]
    if service == "Gas":
        additive = forecast(components, ordinary=True)
        additive_trace = additive["traçabilitat_periodes"]
        pd.testing.assert_frame_equal(
            additive_trace.drop(columns="component_model_result"),
            trace.drop(columns="component_model_result"),
        )
        pd.testing.assert_frame_equal(
            additive_trace.iloc[0]["component_model_result"]["components"],
            trace.iloc[0]["component_model_result"]["components"],
        )
        assert additive["import_pagament_previst_eur"] == observed["import_pagament_previst_eur"]
        ordinary_trace = additive["traçabilitat_cost_ordinari"]
        assert len(ordinary_trace) == len(trace)
        assert ordinary_trace["import_total_estimat_eur"].isna().all()
    assert len(trace) == 1, observed
    period = trace.iloc[0] if isinstance(trace, pd.DataFrame) else trace[0]
    past = components.drop(index=future_rows.index)
    past_result = forecast(past)
    assert observed["estat_prediccio"] == past_result["estat_prediccio"]
    assert observed["import_factura_estimat_eur"] == past_result["import_factura_estimat_eur"]
    assert pd.Timestamp(period["data_regim_asof"]) == issue
    assert forecast(components, "acreditada")["import_factura_estimat_eur"] is None
    if is_pvpc:
        assert period["motiu_import_no_disponible"] == "components_condicionals_contracte_indeterminats"
        assert "potencia_pvpc_p1" in period["components_requerits"]
        assert "potencia_pvpc_tram_sense_etiqueta" in period["components_condicionals_pendents"]
        assert observed["import_factura_estimat_eur"] is None
        ordinary = forecast(components, ordinary=True)["traçabilitat_cost_ordinari"].iloc[0]
        assert ordinary["regim_cost_ordinari"] == "PVPC"
        assert "potencia_pvpc_tram_sense_etiqueta" in ordinary["components_estructurals_no_resolts"]
        assert pd.isna(ordinary["import_ordinari_estimat_eur"])
    else:
        assert period["estat_contracte"] == "contracte_univoc_asof", period
        assert observed["estat_prediccio"] == "explicativa_completa", period["motiu_import_no_disponible"]
        assert observed["import_factura_estimat_eur"] > 0
        later = seleccionar_regim_i_contracte_asof(
            components, servei=service, data_origen=next_issue,
            politica_disponibilitat="emissio_aproximada",
        )
        assert {"descompte", "altres_carregs"} <= set(later["contracte_condicionals_pendents"])
        legacy = past.drop(columns=["estat_valor", "estat_condicional", "evidencia_condicional",
                                    "components_obligatoris_contracte", "components_condicionals_contracte"])
        legacy = carregar_components_mas09_zip(mas09_producer.exportar_informe_zip({"tables": {"MAS-09": legacy}}))
        assert forecast(legacy)["import_factura_estimat_eur"] is None


def test_source_contract_lists_exact_required_fields_and_missing_sources():
    invoices = pd.DataFrame([_invoice("H1", "2024-04-10")])
    movements = _movements()
    components = pd.DataFrame([_component("H1", "2024-04-10")])
    audit = validar_fonts_models_explicatius(invoices, movements, components, invoices.assign(
        servei_normalitzat="Gas", consum_model_normalitzat=10.0,
        unitat_consum_model="kWh", aptitud_fisica=True,
    ))
    assert set(audit["font"]) == {
        "factures_estructurades", "moviments_economics", "components_MAS09",
        "consum_fisic_normalitzat_derivat",
    }
    assert audit["estat"].eq("compatible").all()
    missing = validar_fonts_models_explicatius(None, movements, components)
    assert missing.loc[missing["font"].eq("factures_estructurades"), "estat"].item() == "absent"
    assert "data_inici" in missing.loc[missing["font"].eq("factures_estructurades"), "columnes_absents"].item()


def test_experiment_gate_requires_nonempty_sources_and_linkable_document_keys():
    invoices = pd.DataFrame([_invoice("H1", "2024-04-10")])
    movements = _movements()
    components = pd.DataFrame([_component("H1", "2024-04-10")])
    physical = invoices.assign(
        servei_normalitzat="Gas", consum_model_normalitzat=10.0,
        unitat_consum_model="kWh", aptitud_fisica=True,
    )
    audit = validar_fonts_models_explicatius(invoices, movements, components, physical)
    assert comprovar_preparacio_experiment_models_explicatius(audit) == {
        "preparat": True, "motius": [],
    }

    unlinked = invoices.copy(deep=True)
    unlinked["hash_pdf"] = None
    unlinked["factura_id"] = " NaN "
    unlinked_audit = validar_fonts_models_explicatius(
        unlinked, movements, components, physical,
    )
    blocked = comprovar_preparacio_experiment_models_explicatius(unlinked_audit)
    assert blocked["preparat"] is False
    assert "factures_estructurades:sense_clau_documental_valida" in blocked["motius"]

    empty_movement_audit = validar_fonts_models_explicatius(
        invoices, movements.iloc[0:0], components, physical,
    )
    empty_block = comprovar_preparacio_experiment_models_explicatius(empty_movement_audit)
    assert "moviments_economics:sense_registres" in empty_block["motius"]


def test_asof_separates_emission_proxy_from_strict_availability_and_r0_r1():
    invoices = pd.DataFrame([
        _invoice("H1", "2024-04-10", end="2024-04-08"),
        _invoice("H2", "2024-06-10", "2024-06-11", end="2024-06-08", consumption=999.0),
    ])
    components = pd.DataFrame([
        _component("H1", "2024-04-10"),
        _component("H2", "2024-06-10", "2024-06-11", rate=99.0, regime="FUTUR"),
    ])
    origin = "2024-05-01"
    strict = construir_context_asof(
        invoices, _movements(), components, data_origen=origin,
        politica_disponibilitat="acreditada", retard_mesos_complets=0,
    )
    approximate_r0 = construir_context_asof(
        invoices, _movements(), components, data_origen=origin,
        politica_disponibilitat="emissio_aproximada", retard_mesos_complets=0,
    )
    approximate_r1 = construir_context_asof(
        invoices, _movements(), components, data_origen=origin,
        politica_disponibilitat="emissio_aproximada", retard_mesos_complets=1,
    )
    assert strict["factures_visibles"].empty
    assert strict["components_asof"].empty
    assert strict["motiu_disponibilitat_estricta"] == "data_disponibilitat_només_futura"
    assert approximate_r0["factures_visibles"]["hash_pdf"].tolist() == ["H1"]
    assert approximate_r0["components_asof"]["hash_pdf"].unique().tolist() == ["H1"]
    assert approximate_r0["ultim_mes_moviments_complet"] == pd.Timestamp("2024-04-01")
    assert approximate_r0["moviments_entrenament_raw"]["Mes"].tolist() == [3, 4]
    assert approximate_r1["ultim_mes_moviments_complet"] == pd.Timestamp("2024-03-01")
    assert approximate_r1["moviments_entrenament_raw"]["Mes"].tolist() == [3]
    assert approximate_r0["escenari_completesa_moviments"] == "R0"


def test_strict_availability_absence_stays_unknown_and_development_cutoff_is_enforced():
    invoices = pd.DataFrame([_invoice("H1", "2024-04-10", available=None)])
    strict = construir_context_asof(
        invoices, _movements(), pd.DataFrame(), data_origen="2024-05-01",
        politica_disponibilitat="acreditada", retard_mesos_complets=0,
    )
    assert strict["factures_visibles"].empty
    assert strict["motiu_disponibilitat_estricta"] == "data_disponibilitat_absent"
    with pytest.raises(ValueError, match="excedeix el tall de desenvolupament"):
        construir_context_asof(
            invoices, _movements(), pd.DataFrame(), data_origen="2026-03-01",
            politica_disponibilitat="emissio_aproximada", retard_mesos_complets=0,
        )


def test_future_invoice_component_and_movement_changes_do_not_change_asof_predictors():
    invoices = pd.DataFrame([
        _invoice("H1", "2024-04-10", end="2024-04-08"),
        _invoice("H2", "2024-06-10", "2024-06-11", end="2024-06-08", amount=20.0, consumption=10.0),
    ])
    components = pd.DataFrame([
        _component("H1", "2024-04-10"),
        _component("H2", "2024-06-10", "2024-06-11", rate=0.2, regime="PVPC"),
    ]).assign(percentatge_iva=21.0)
    movements = _movements()
    before = construir_context_asof(
        invoices, movements, components, data_origen="2024-05-01",
        politica_disponibilitat="emissio_aproximada", retard_mesos_complets=0,
    )
    changed_invoices = invoices.copy(deep=True)
    changed_invoices.loc[1, ["import_total", "consum", "data_emissio", "data_disponibilitat"]] = [
        9000.0, 8000.0, pd.Timestamp("2025-11-01"), pd.Timestamp("2025-11-15"),
    ]
    changed_components = components.copy(deep=True)
    changed_components.loc[1, ["preu_unitari", "regim_tarifari", "percentatge_iva", "data_emissio", "data_disponibilitat"]] = [
        900.0, "FUTUR", 99.0, pd.Timestamp("2025-11-01"), pd.Timestamp("2025-11-15"),
    ]
    changed_movements = movements.copy(deep=True)
    changed_movements.loc[2, ["Dia", "Import"]] = [28, 9876.0]
    after = construir_context_asof(
        changed_invoices, changed_movements, changed_components,
        data_origen="2024-05-01", politica_disponibilitat="emissio_aproximada",
        retard_mesos_complets=0,
    )
    assert before["factures_entrenament_fisic"].equals(after["factures_entrenament_fisic"])
    assert before["components_asof"].equals(after["components_asof"])
    assert before["moviments_entrenament_raw"].equals(after["moviments_entrenament_raw"])
    assert before["data_maxima_predictor"] == after["data_maxima_predictor"]


def test_diagnostic_provider_uses_baseline_only_as_labeled_fallback():
    provider = construir_driver_provider_diagnostic(
        pd.DataFrame(), pd.DataFrame(), retard_mesos_complets=1,
    )
    candidate = construir_predictor_rolling_origin_components(
        pd.DataFrame(), provider,
    )
    result = candidate(
        pd.DataFrame(), servei="Gas", data_origen=pd.Timestamp("2024-01-01"),
        mes_objectiu=pd.Timestamp("2024-02-01"), horitzo_meses=1,
        politica_disponibilitat="emissio_aproximada",
        moviments_entrenament=pd.DataFrame(),
        calendar_training_df=pd.DataFrame(),
        fallback_baseline_eur=23.5,
    )
    assert result["estat_prediccio"] == "fallback_baseline"
    assert result["complet"] is True
    assert result["import_factura_estimat_eur"] is None
    assert result["import_pagament_previst_eur"] == 23.5
    assert result["pagament_confirmat"] is False
    assert result["informacio_futura_exclosa"] is True


def test_diagnostic_provider_cache_invalidates_when_calendar_content_changes(monkeypatch):
    calls = []

    def fake_calendar(*_args, **_kwargs):
        return {
            "calendari": pd.DataFrame(),
            "diagnostic": pd.DataFrame([{"estat": "no_projectable"}]),
        }

    def fake_component_sample(*_args, **_kwargs):
        calls.append("components")
        return {"mostra": pd.DataFrame()}

    monkeypatch.setattr(calendari_explicatiu, "construir_calendari_futur_factures", fake_calendar)
    monkeypatch.setattr(integration, "preparar_mostra_components_asof", fake_component_sample)
    monkeypatch.setattr(
        integration, "seleccionar_regim_i_contracte_asof",
        lambda *_args, **_kwargs: {
            "regim_tarifari": None, "companyia_asof": None,
            "components_requerits": (), "contracte_condicionals_pendents": (),
            "estat_regim": "no_identificat", "estat_contracte": "no_identificat",
        },
    )
    monkeypatch.setattr(
        "normalitzacio.construir_esdeveniments_factura_df",
        lambda _frame: pd.DataFrame(),
    )

    provider = construir_driver_provider_diagnostic(
        pd.DataFrame(), pd.DataFrame(), retard_mesos_complets=1,
    )
    common = dict(
        training=pd.DataFrame(), servei="Gas", data_origen="2025-03-01",
        mes_objectiu="2025-04-01", horitzo_meses=1,
        politica_disponibilitat="emissio_aproximada",
    )
    first_calendar = pd.DataFrame([{"servei": "Gas", "marker": "A"}])
    same_calendar = first_calendar.copy(deep=True)
    changed_calendar = pd.DataFrame([{"servei": "Gas", "marker": "B"}])

    provider(**common, calendar_training_df=first_calendar)
    provider(**common, calendar_training_df=same_calendar)
    assert calls == ["components"]
    provider(**common, calendar_training_df=changed_calendar)
    assert calls == ["components", "components"]


def test_calendar_enrichment_uses_unique_valid_keys_and_preserves_rows():
    calendar = pd.DataFrame([
        {"hash_pdf": None, "factura_id": "F-1", "servei_normalitzat": "Gas"},
        {"hash_pdf": None, "factura_id": "F-AMB", "servei_normalitzat": "Gas"},
        {"hash_pdf": None, "factura_id": " NaN ", "servei_normalitzat": "Gas"},
    ])
    invoices = pd.DataFrame([
        {"hash_pdf": None, "factura_id": "F-1", "import_total": 19.75,
         "data_carrec": pd.Timestamp("2024-01-15"),
         "origen_data_carrec_prevista": "fixture_explicita",
         "duplicat_exclos": False},
        {"hash_pdf": None, "factura_id": "F-AMB", "import_total": 20.00, "duplicat_exclos": False},
        {"hash_pdf": None, "factura_id": "F-AMB", "import_total": 21.00, "duplicat_exclos": False},
        {"hash_pdf": None, "factura_id": "nan", "import_total": 99.00, "duplicat_exclos": False},
    ])
    calendar_before = calendar.copy(deep=True)
    invoice_before = invoices.copy(deep=True)

    result = enriquir_calendari_amb_imports_univocs(calendar, invoices)

    assert len(result) == len(calendar)
    assert result.loc[0, "import_total"] == 19.75
    assert result.loc[0, "data_carrec"] == pd.Timestamp("2024-01-15")
    assert result.loc[0, "origen_data_carrec_prevista"] == "fixture_explicita"
    assert result.loc[0, "estat_enllac_font_documental"] == "enllac_univoc"
    assert pd.isna(result.loc[1, "import_total"])
    assert result.loc[1, "estat_enllac_font_documental"] == "clau_ambigua_o_absent"
    assert pd.isna(result.loc[2, "import_total"])
    assert result.loc[2, "estat_enllac_font_documental"] == "clau_ambigua_o_absent"
    pd.testing.assert_frame_equal(calendar, calendar_before)
    pd.testing.assert_frame_equal(invoices, invoice_before)


def test_calendar_enrichment_normalizes_nullable_field_dtypes_before_assignment():
    # La instrucció antiga feia .at sobre un float64 existent amb pd.NaT.
    legacy = pd.DataFrame({
        "factura_id": ["F-NULL"],
        "data_disponibilitat": pd.Series([float("nan")], dtype="float64"),
    })
    with pytest.raises(TypeError, match="Invalid value 'NaT'.*float64"):
        legacy.at[0, "data_disponibilitat"] = pd.NaT

    calendar = pd.DataFrame({
        "factura_id": ["F-NULL"],
        "import_total": pd.Series([float("nan")], dtype="float64"),
        "data_emissio": pd.Series([pd.NaT], dtype="datetime64[ns]"),
        "data_disponibilitat": pd.Series([float("nan")], dtype="float64"),
        "data_carrec": pd.Series([float("nan")], dtype="float64"),
        "origen_data_carrec_prevista": pd.Series([float("nan")], dtype="float64"),
        "naturalesa_documental": pd.Series([float("nan")], dtype="float64"),
    })
    invoices = pd.DataFrame([{
        "factura_id": "F-NULL", "import_total": -19.75,
        "data_emissio": pd.Timestamp("2025-01-03"),
        "data_disponibilitat": pd.NaT,
        "data_carrec": pd.Timestamp("2025-01-10"),
        "origen_data_carrec_prevista": "PDF: etiqueta Fecha de cargo",
        "naturalesa_documental": "ordinaria",
        "duplicat_exclos": False,
    }])
    invoices["data_disponibilitat"] = invoices["data_disponibilitat"].astype(object)

    result = enriquir_calendari_amb_imports_univocs(calendar, invoices)
    assert result.loc[0, "estat_enllac_font_documental"] == "enllac_univoc"
    assert result.loc[0, "import_total"] == pytest.approx(-19.75)
    assert pd.isna(result.loc[0, "data_disponibilitat"])
    assert result.loc[0, "data_emissio"] == pd.Timestamp("2025-01-03")
    assert result.loc[0, "data_carrec"] == pd.Timestamp("2025-01-10")
    assert result.loc[0, "origen_data_carrec_prevista"] == "PDF: etiqueta Fecha de cargo"
    assert result.loc[0, "naturalesa_documental"] == "ordinaria"
    assert str(result["import_total"].dtype) == "Float64"
    assert pd.api.types.is_datetime64_any_dtype(result["data_disponibilitat"])
    assert str(result["origen_data_carrec_prevista"].dtype) == "string"
    assert str(result["naturalesa_documental"].dtype) == "string"
    assert str(calendar["data_disponibilitat"].dtype) == "float64"


def test_calendar_enrichment_does_not_infer_across_tempo_pvpc_transition():
    calendar = pd.DataFrame([
        {"factura_id": "HAPPY-1", "servei_normalitzat": "Electricitat",
         "regim_tarifari": "Tempo Happy", "import_total": pd.NA},
        {"factura_id": "PVPC-1", "servei_normalitzat": "Electricitat",
         "regim_tarifari": "PVPC", "import_total": pd.NA},
    ])
    invoices = pd.DataFrame([
        {"factura_id": "HAPPY-1", "servei": "Electricitat", "regim_tarifari": "Tempo Happy",
         "import_total": 47.64, "data_emissio": pd.Timestamp("2024-12-01"),
         "duplicat_exclos": False},
        {"factura_id": "PVPC-1", "servei": "Electricitat", "regim_tarifari": "PVPC",
         "import_total": 32.17, "data_emissio": pd.Timestamp("2025-01-10"),
         "duplicat_exclos": False},
    ])
    result = enriquir_calendari_amb_imports_univocs(calendar, invoices)
    assert result["regim_tarifari"].tolist() == ["Tempo Happy", "PVPC"]
    assert result["import_total"].tolist() == [47.64, 32.17]
    assert result["estat_enllac_font_documental"].eq("enllac_univoc").all()


@pytest.mark.parametrize("second_period_complete", [True, False])
def test_provider_aggregates_same_month_periods_only_when_all_are_complete(
    monkeypatch, second_period_complete,
):
    target_month = pd.Timestamp("2025-04-01")
    calendar = pd.DataFrame([
        {"periode_facturacio_inici_previst": pd.Timestamp("2025-02-01"),
         "periode_facturacio_fi_previst": pd.Timestamp("2025-02-28"),
         "mes_registre_economic_probable": "2025-04",
         "data_registre_economic_probable": pd.Timestamp("2025-04-15"),
         "estat_calendari": "periodicitat_projectada"},
        {"periode_facturacio_inici_previst": pd.Timestamp("2025-03-01"),
         "periode_facturacio_fi_previst": pd.Timestamp("2025-03-31"),
         "mes_registre_economic_probable": "2025-04",
         "data_registre_economic_probable": pd.Timestamp("2025-04-15"),
         "estat_calendari": "periodicitat_projectada"},
    ])
    monkeypatch.setattr(
        calendari_explicatiu, "construir_calendari_futur_factures",
        lambda *_args, **_kwargs: {
            "calendari": calendar.copy(deep=True),
            "diagnostic": pd.DataFrame([{"servei": "Gas", "estat": "disponible"}]),
        },
    )
    monkeypatch.setattr(
        integration, "preparar_mostra_components_asof",
        lambda *_args, **_kwargs: {"mostra": pd.DataFrame(), "detall": pd.DataFrame()},
    )
    monkeypatch.setattr(
        integration, "seleccionar_regim_i_contracte_asof",
        lambda *_args, **_kwargs: {
            "regim_tarifari": "no_identificat", "companyia_asof": "Naturgy",
            "components_requerits": ("terme_fix",), "estat_regim": "sense_tarifa_identificada",
        },
    )
    monkeypatch.setattr(
        candidate_models, "estimar_consum_fisic_per_periode",
        lambda *_args, **_kwargs: {
            "consum_previst": 10.0, "unitat": "kwh",
            "estat": "estimacio_fisica_empirica_asof", "estrategia": "fixture_sintetic",
        },
    )
    economic_calls = []

    def estimate_amount(*_args, **kwargs):
        index = len(economic_calls)
        economic_calls.append(index)
        complete = second_period_complete or index == 0
        return {
            "estat_import": "explicativa_completa" if complete else "no_disponible",
            "import_factura_estimat_eur": 20.0 + index if complete else None,
            "components_estimats": ("terme_fix",) if complete else (),
            "bases_fiscals_calculades": ("iva",) if complete else (),
            "motiu_import_no_disponible": "" if complete else "parametre_absent",
            "pagament_confirmat": False,
        }

    monkeypatch.setattr(integration, "estimar_import_documental_asof", estimate_amount)
    provider = construir_driver_provider_diagnostic(
        pd.DataFrame(), pd.DataFrame(), retard_mesos_complets=0,
    )
    result = provider(
        pd.DataFrame(), servei="Gas", data_origen="2025-03-15",
        mes_objectiu=target_month, horitzo_meses=1,
        politica_disponibilitat="emissio_aproximada",
        calendar_training_df=pd.DataFrame([{"servei": "Gas"}]),
        moviments_entrenament=pd.DataFrame(), fallback_baseline_eur=None,
    )
    assert len(result["traçabilitat_periodes"]) == 2
    assert result["factures_previstes"] == 2
    if second_period_complete:
        assert result["estat_prediccio"] == "explicativa_completa"
        assert result["import_factura_estimat_eur"] == pytest.approx(41.0)
        assert result["import_pagament_previst_eur"] == pytest.approx(41.0)
    else:
        assert result["estat_prediccio"] == "no_disponible"
        assert result["import_factura_estimat_eur"] is None
        assert result["import_pagament_previst_eur"] is None


@pytest.mark.parametrize("service,regime", [
    ("Electricitat", "Tempo Happy"),
    ("Electricitat", "PVPC"),
    ("Gas", "no_identificat"),
])
def test_positive_full_document_candidate_uses_asof_physical_rates_and_fiscal_bases(service, regime):
    physical, raw_components, _required, company, _stored_regime = _full_candidate_fixture(service, regime)
    origin = pd.Timestamp("2024-12-01")
    audit = preparar_mostra_components_asof(
        raw_components, servei=service, data_origen=origin,
        politica_disponibilitat="emissio_aproximada",
    )
    asof_components = audit["mostra"]
    linked = vincular_components_amb_consums_fisics(asof_components, physical)["components"]
    regime_info = seleccionar_regim_i_contracte_asof(
        asof_components, servei=service, data_origen=origin,
        politica_disponibilitat="emissio_aproximada",
    )
    assert regime_info["components_requerits"]
    if service == "Gas":
        assert regime_info["regim_tarifari"] == "no_identificat"
        assert regime_info["companyia_asof"] == "Naturgy"
    else:
        assert regime_info["regim_tarifari"] == regime

    forecast = estimar_import_documental_asof(
        asof_components, linked, servei=service, data_origen=origin,
        politica_disponibilitat="emissio_aproximada",
        regim_tarifari=regime_info["regim_tarifari"],
        companyia=company, components_requerits=regime_info["components_requerits"],
        consum_previst=110.0, unitat_consum="kwh", dies_prevists=30,
    )
    assert forecast["estat_import"] == "explicativa_completa", forecast["motiu_import_no_disponible"]
    assert forecast["import_factura_estimat_eur"] is not None
    assert forecast["import_factura_estimat_eur"] != pytest.approx(5.0)  # no és el baseline sintètic
    expected_taxes = {"iva"} if service == "Gas" else {"impost_electric", "iva"}
    assert set(forecast["bases_fiscals_calculades"]) == expected_taxes
    assert forecast["component_model_result"]["pagament_confirmat"] is False
    if service == "Gas":
        assert "impost_electric" not in forecast["components_requerits"]


@pytest.mark.parametrize("service,regime,cadence_months,template,expected_required", [
    ("Electricitat", "Tempo Happy", 1, "plantilla-endesa-tempo-happy",
     {"potencia_punta", "potencia_valle", "energia_happy", "energia_resto",
      "bo_social", "lloguer_comptador", "impost_electric", "iva"}),
    ("Electricitat", "PVPC", 1, "plantilla-energia-xxi-pvpc",
     {"terme_potencia", "terme_energia", "cost_energia", "bo_social",
      "lloguer_comptador", "impost_electric", "iva"}),
    ("Gas", "no_identificat", 2, "plantilla-naturgy-gas-ordinaria-v1",
     {"terme_fix", "terme_variable_tram", "impost_hidrocarburs",
      "lloguer_comptador", "iva"}),
])
def test_legacy_mas09_without_contract_columns_recovers_profile_conservatively(
    service, regime, cadence_months, template, expected_required,
):
    _physical, raw_components, _required, _company, _stored_regime = _full_candidate_fixture(
        service, regime, cadence_months=cadence_months,
    )
    documents = raw_components.drop_duplicates("document_id").copy()
    documents["plantilla_id"] = template
    produced_mas09, _ = mas09_producer._build_mas09_mas10(
        pd.DataFrame(), documents, raw_components,
    )
    # L'esquema antic real no inclou aquestes columnes exportades avui pel productor.
    legacy_csv = produced_mas09.drop(columns=[
        "components_obligatoris_contracte", "components_condicionals_contracte", "estat_valor",
    ], errors="ignore")
    archive = BytesIO()
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("MAS-09_synthetic.csv", legacy_csv.to_csv(index=False))
    legacy_components = carregar_components_mas09_zip(archive.getvalue())
    assert not ({"components_obligatoris_contracte", "components_condicionals_contracte", "estat_valor"}
                & set(legacy_components.columns))

    origin = pd.Timestamp("2025-12-01")
    asof = preparar_mostra_components_asof(
        legacy_components, servei=service, data_origen=origin,
        politica_disponibilitat="emissio_aproximada",
    )["mostra"]
    selected = seleccionar_regim_i_contracte_asof(
        asof, servei=service, data_origen=origin,
        politica_disponibilitat="emissio_aproximada",
    )
    assert set(selected["components_requerits"]) == expected_required
    assert selected["estat_contracte"].startswith("components_condicionals_ambigus:")
    assert selected["contracte_condicionals_pendents"]

    blocked = estimar_import_documental_asof(
        asof, pd.DataFrame(), servei=service, data_origen=origin,
        politica_disponibilitat="emissio_aproximada",
        regim_tarifari=selected["regim_tarifari"],
        companyia=selected["companyia_asof"],
        components_requerits=tuple(selected["components_requerits"]),
        consum_previst=110.0, unitat_consum="kwh", dies_prevists=30,
        contracte_condicionals_pendents=tuple(selected["contracte_condicionals_pendents"]),
    )
    assert blocked["estat_import"] == "no_disponible"
    assert blocked["import_factura_estimat_eur"] is None
    assert blocked["motiu_import_no_disponible"] == "components_condicionals_contracte_indeterminats"


def test_latest_tariff_regime_is_selected_asof_without_future_leakage_or_historical_ambiguity():
    components = pd.DataFrame([
        {**_component("H1", "2024-01-05", "2024-01-06", regime="Tempo Happy"),
         "document_id": "D1", "servei": "Electricitat", "component": "energia_happy"},
        {**_component("H2", "2024-02-05", "2024-02-06", regime="PVPC"),
         "document_id": "D2", "servei": "Electricitat", "component": "energia_pvpc_p1"},
        {**_component("H3", "2024-03-05", "2024-03-06", regime="PVPC"),
         "document_id": "D3", "servei": "Electricitat", "component": "energia_pvpc_p1"},
    ])
    selected = seleccionar_regim_i_contracte_asof(
        components, servei="Electricitat", data_origen="2024-04-01",
        politica_disponibilitat="emissio_aproximada",
    )
    assert selected["regim_tarifari"] == "PVPC"
    assert selected["regims_historics"] == ("PVPC", "Tempo Happy")
    assert selected["canvi_regim_acreditat"] is True

    future = pd.concat([components, pd.DataFrame([{
        **_component("FUTURE", "2024-05-05", "2024-05-06", regime="FUTURE_RATE"),
        "document_id": "D-FUTURE", "servei": "Electricitat", "component": "energia_pvpc_p1",
    }])], ignore_index=True)
    selected_future = seleccionar_regim_i_contracte_asof(
        future, servei="Electricitat", data_origen="2024-04-01",
        politica_disponibilitat="emissio_aproximada",
    )
    assert selected_future["regim_tarifari"] == selected["regim_tarifari"]
    assert selected_future["regims_historics"] == selected["regims_historics"]


@pytest.mark.parametrize("service,regime,cadence_months,origin", [
    ("Electricitat", "Tempo Happy", 1, "2024-11-15"),
    ("Electricitat", "PVPC", 1, "2024-11-15"),
    ("Gas", "no_identificat", 2, "2025-03-15"),
])
def test_positive_candidate_runs_through_screen_backtest_and_pairs_later_actual(
    service, regime, cadence_months, origin,
):
    physical, components, _required, company, stored_regime = _full_candidate_fixture(
        service, regime, cadence_months=cadence_months,
    )
    documents = components.drop_duplicates("document_id").copy()
    if regime == "Tempo Happy":
        documents["plantilla_id"] = "plantilla-endesa-tempo-happy"
    elif regime == "PVPC":
        documents["plantilla_id"] = "plantilla-energia-xxi-pvpc"
    else:
        documents["plantilla_id"] = "plantilla-naturgy-gas"
    produced_mas09, _ = mas09_producer._build_mas09_mas10(
        pd.DataFrame(), documents, components,
    )
    archive = BytesIO()
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("MAS-09_synthetic.csv", produced_mas09.to_csv(index=False))
    components = carregar_components_mas09_zip(archive.getvalue())
    component_amounts = pd.to_numeric(components["import_calculat_eur"], errors="coerce")
    components_for_total = components.assign(_amount=component_amounts)
    document_totals = components_for_total.groupby("document_id", sort=False)["_amount"].sum()
    raw_invoices = []
    historical_movements = []
    for _, row in physical.iterrows():
        document_id = row["document_id"]
        total = float(document_totals.loc[document_id])
        register_date = pd.Timestamp(row["data_emissio"]) + pd.Timedelta(days=10)
        raw_invoices.append({
            "factura_id": row["factura_id"], "fitxer_id": f"FILE-{document_id}",
            "hash_pdf": row["hash_pdf"], "numero_factura": f"FE-{document_id}",
            "servei": service, "companyia": company, "tipus_factura": "ordinaria",
            "data_inici": row["data_inici"], "data_fi": row["data_fi"],
            "data_emissio": row["data_emissio"], "data_disponibilitat": row["data_disponibilitat"],
            # El contracte d'entrada del constructor és data_carrec; la sortida
            # l'exposa com data_carrec_prevista.
            "data_carrec": register_date,
            "origen_data_carrec_prevista": "fixture_sintetic_explicita",
            "import_total": total, "consum": 100.0, "unitat_consum": "kWh",
            "tipus_lectura": "real", "lectures": [
                {"consum_m3": 10.0, "consum_kwh": 100.0},
            ] if service == "Gas" else [],
        })
        historical_movements.append({
            "Any": register_date.year, "Mes": register_date.month, "Dia": register_date.day,
            "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": service,
            "Obs": "synthetic matched historical invoice", "Import": total,
        })

    invoices_df = pd.DataFrame(raw_invoices)
    latest = invoices_df.sort_values("data_fi").iloc[-1]
    next_start = pd.Timestamp(latest["data_fi"]) + pd.Timedelta(days=1)
    next_end = next_start + pd.DateOffset(months=cadence_months) - pd.Timedelta(days=1)
    target_issue = next_end + pd.Timedelta(days=5)
    target_register = target_issue + pd.Timedelta(days=10)
    target_amount = float(document_totals.iloc[-1]) * 1.37 + 3.21
    target_horizon = int(
        (target_register.to_period("M") - pd.Timestamp(origin).to_period("M")).n
    )
    historical_movements.append({
        "Any": target_register.year, "Mes": target_register.month, "Dia": target_register.day,
        "Tipus": "Fixe", "Categoria": "Serveis", "Concepte": service,
        "Obs": "synthetic later actual", "Import": target_amount,
    })
    movements_df = pd.DataFrame(historical_movements)
    provider = construir_driver_provider_diagnostic(
        movements_df, components, retard_mesos_complets=0, factures_raw_df=invoices_df,
    )

    result = executar_backtesting_components_energia_gas(
        invoices_df, movements_df, components, driver_provider=provider,
        dates_origen=[origin], data_avaluacio="2026-02-28",
        politica_disponibilitat="emissio_aproximada", retard_mesos_complets=0,
        horitzo_maxim=target_horizon, fi_mostra_desenvolupament="2026-02-01",
    )
    details = result["detall"]
    target = details.loc[details["mes_objectiu"].dt.to_period("M").eq(target_register.to_period("M"))]
    target = target.loc[target["servei"].eq(service)]
    assert len(target) == 1
    row = target.iloc[0]
    trace = result["traçabilitat_candidat"]
    target_trace = trace.loc[
        trace["servei"].eq(service)
        & pd.to_datetime(trace["mes_objectiu"], errors="coerce").dt.to_period("M").eq(target_register.to_period("M"))
    ]
    assert pd.notna(row["prediccio_candidat_eur"]), (
        row["motiu_no_disponibilitat_candidat"],
        target_trace.to_dict(orient="records"),
    )
    trace_fields = [
        "estat_consum_fisic", "consum_previst", "motiu_import_no_disponible",
        "estat_import", "components_estimats", "bases_fiscals_calculades",
        "import_factura_estimat_eur", "mes_registre_economic_probable",
    ]
    assert row["estat_prediccio_candidat"] == "explicativa_completa", (
        row["estat_prediccio_candidat"],
        row.to_dict(),
        result["auditoria_calendari"].to_dict(orient="records"),
        result["calendari_projectat"].to_dict(orient="records"),
        target_trace[[field for field in trace_fields if field in target_trace]].to_dict(orient="records"),
    )
    assert len(target_trace) == 1, target_trace.to_dict(orient="records")
    period = target_trace.iloc[0]
    assert period["estat_consum_fisic"] == "estimacio_fisica_empirica_asof"
    assert pd.notna(period["consum_previst"]) and float(period["consum_previst"]) > 0
    assert period["estat_import"] == "explicativa_completa"
    assert period["components_estimats"]
    assert period["bases_fiscals_calculades"]
    assert pd.notna(period["import_factura_estimat_eur"])
    assert str(period["mes_registre_economic_probable"]) == target_register.strftime("%Y-%m")
    if service == "Electricitat":
        assert row["regim_tarifari_candidat"] == stored_regime
    assert pd.notna(row["prediccio_baseline_eur"]), row.to_dict()
    assert row["prediccio_candidat_eur"] != pytest.approx(row["prediccio_baseline_eur"])
    assert row["actual_eur"] == pytest.approx(target_amount)
    assert bool(row["cas_aparellat"]), row.to_dict()

    candidate_metrics = result["metriques_candidates"]
    pure = candidate_metrics.loc[
        candidate_metrics["servei"].eq(service)
        & candidate_metrics["model"].eq("explicatiu_pur")
        & candidate_metrics["horitzo_meses"].eq(int(
            (target_register.to_period("M") - pd.Timestamp(origin).to_period("M")).n
        ))
    ]
    assert len(pure) == 1
    assert pure.iloc[0]["casos_real_i_prediccio"] == 1
    assert pure.iloc[0]["parelles_baseline"] == 1
    paired_metrics = result["metriques_aparellades_candidates"]
    paired_pure = paired_metrics.loc[
        paired_metrics["servei"].eq(service)
        & paired_metrics["model"].eq("explicatiu_pur")
        & paired_metrics["horitzo_meses"].eq(target_horizon)
    ]
    assert len(paired_pure) == 1
    assert paired_pure.iloc[0]["casos_aparellats"] == 1
    assert pd.notna(paired_pure.iloc[0]["mae_candidat_eur"])
    assert pure.iloc[0]["prediccions_completes_sense_fallback"] == 1
