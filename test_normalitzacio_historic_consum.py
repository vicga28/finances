import pandas as pd
import pytest

from normalitzacio import (
    construir_consums_df,
    construir_historic_consum_df,
    construir_historic_mensual_df,
    normalitzar_factures,
)
from prediccio_consum import (
    construir_base_prediccio_consum,
    preveure_consum_mensual,
)


def _historic_factura(
    factura_id,
    inici,
    fi,
    consum_kwh=None,
    consum_m3=None,
    companyia="Endesa",
    servei=None,
    apte=True,
):
    inici = pd.Timestamp(inici)
    fi = pd.Timestamp(fi)
    return {
        "factura_id": factura_id,
        "numero_factura": factura_id,
        "companyia": companyia,
        "companyia_normalitzada": companyia,
        "servei": servei or {
            "Agbar": "Aigua",
            "Endesa": "Electricitat",
            "Naturgy": "Gas",
        }.get(companyia, ""),
        "data_inici": inici,
        "data_fi": fi,
        "data_emissio": fi + pd.Timedelta(days=5),
        "dies_historic": (fi - inici).days,
        "consum_kwh_normalitzat": consum_kwh,
        "consum_m3_normalitzat": consum_m3,
        "apte_historic_consum": apte,
    }


def _construir_series(factures):
    historic = pd.DataFrame(factures)
    mensual = construir_historic_mensual_df(historic)
    base = construir_base_prediccio_consum(historic)
    return mensual, base


def _fila_mensual(mensual, mes, companyia="Endesa"):
    fila = mensual.loc[
        mensual["mes"].eq(pd.Timestamp(mes))
        & mensual["companyia_normalitzada"].eq(companyia)
    ]
    assert len(fila) == 1
    return fila.iloc[0]


def _fila_base(base, mes, companyia="Endesa"):
    fila = base.loc[
        base["mes"].eq(pd.Timestamp(mes))
        & base["companyia"].eq(companyia)
    ]
    assert len(fila) == 1
    return fila.iloc[0]


def _factura_raw(
    factura_id,
    numero_factura,
    inici,
    fi,
    consum,
    hash_pdf,
    *,
    duplicat_exclos=False,
    tipus_factura="ordinaria",
    companyia="Endesa",
    servei=None,
    lectures=None,
):
    return {
        "factura_id": factura_id,
        "fitxer_id": factura_id,
        "fitxer_nom": f"{factura_id}.pdf",
        "hash_pdf": hash_pdf,
        "companyia": companyia,
        "servei": servei or {
            "Agbar": "Aigua",
            "Endesa": "Electricitat",
            "Naturgy": "Gas",
        }.get(companyia, ""),
        "numero_factura": numero_factura,
        "data_emissio": "2024-02-05",
        "data_carrec": None,
        "data_inici": inici,
        "data_fi": fi,
        "consum": consum,
        "tipus_factura": tipus_factura,
        "tipus_lectura": "real",
        "consum_apte_model_base": True,
        "duplicat_exclos": duplicat_exclos,
        "lectures": [] if lectures is None else lectures,
    }


def _historic_des_de_factures(factures):
    normalitzades = normalitzar_factures(pd.DataFrame(factures))
    consums = construir_consums_df(normalitzades)
    historic = construir_historic_consum_df(consums)
    return normalitzades, consums, historic


def test_construir_consums_només_endesa_deixa_unitats_naturgy_buides():
    normalitzades = normalitzar_factures(pd.DataFrame([
        _factura_raw(
            "DOC-ENDESA", "FE-ENDESA", "2024-01-01", "2024-02-01",
            310, "HASH-ENDESA",
        ),
    ]))

    consums = construir_consums_df(normalitzades)

    assert len(consums) == 1
    assert consums.loc[0, "companyia_normalitzada"] == "Endesa"
    assert consums.loc[0, "consum_kwh_normalitzat"] == 310
    assert pd.isna(consums.loc[0, "consum_m3_normalitzat"])


def test_intervals_consecutius_cobreixen_gener_sense_buit_ni_solapament():
    mensual, base = _construir_series([
        _historic_factura("F1", "2024-01-01", "2024-01-16", 150),
        _historic_factura("F2", "2024-01-16", "2024-02-01", 160),
    ])

    gener_mensual = _fila_mensual(mensual, "2024-01-01")
    gener_base = _fila_base(base, "2024-01-01")
    assert gener_mensual["dies_coberts_kwh"] == 31
    assert gener_mensual["dies_solapats_kwh"] == 0
    assert gener_mensual["dies_descoberts_kwh"] == 0
    assert gener_mensual["cobertura_kwh_pct"] == 100
    assert gener_mensual["consum_kwh_historic_mes"] == 310
    assert gener_base["dies_coberts"] == 31
    assert gener_base["mes_apte"]


def test_solapament_dun_dia_no_es_compta_com_a_dia_cobert_doble():
    mensual, base = _construir_series([
        _historic_factura("F1", "2024-01-01", "2024-01-16", 150),
        _historic_factura("F2", "2024-01-15", "2024-02-01", 170),
    ])

    gener_mensual = _fila_mensual(mensual, "2024-01-01")
    gener_base = _fila_base(base, "2024-01-01")
    assert gener_mensual["dies_coberts_kwh"] == 31
    assert gener_mensual["dies_solapats_kwh"] == 1
    assert gener_mensual["dies_descoberts_kwh"] == 0
    assert gener_mensual["cobertura_kwh_pct"] == 100
    assert gener_mensual["consum_kwh_historic_mes"] == 320
    assert gener_base["dies_solapats"] == 1
    assert gener_base["dies_descoberts"] == 0
    assert not gener_base["mes_apte"]


def test_solapament_compensat_per_buit_es_detecta_i_no_apta_el_mes():
    mensual, base = _construir_series([
        _historic_factura("F1", "2024-01-01", "2024-01-11", 100),
        _historic_factura("F2", "2024-01-10", "2024-01-15", 50),
        _historic_factura("F3", "2024-01-17", "2024-02-01", 150),
    ])

    gener_mensual = _fila_mensual(mensual, "2024-01-01")
    gener_base = _fila_base(base, "2024-01-01")
    assert gener_mensual["dies_coberts_kwh"] == 29
    assert gener_mensual["dies_solapats_kwh"] == 1
    assert gener_mensual["dies_descoberts_kwh"] == 2
    assert gener_mensual["cobertura_kwh_pct"] == pytest.approx(29 / 31 * 100)
    assert gener_mensual["dies_mes"] - gener_mensual["dies_coberts_kwh"] == 2
    assert gener_mensual["consum_kwh_historic_mes"] == 300
    assert gener_base["dies_coberts"] == 29
    assert gener_base["dies_solapats"] == 1
    assert gener_base["dies_descoberts"] == 2
    assert gener_base["cobertura"] == pytest.approx(29 / 31)
    assert not gener_base["mes_apte"]


def test_factura_es_distribueix_proporcionalment_entre_mesos():
    mensual, base = _construir_series([
        _historic_factura(
            "F1", "2024-01-15", "2024-04-01", 770
        ),
    ])

    gener = _fila_mensual(mensual, "2024-01-01")
    febrer = _fila_mensual(mensual, "2024-02-01")
    marc = _fila_mensual(mensual, "2024-03-01")
    assert gener["dies_coberts_kwh"] == 17
    assert gener["dies_solapats_kwh"] == 0
    assert gener["dies_descoberts_kwh"] == 14
    assert gener["cobertura_kwh_pct"] == pytest.approx(17 / 31 * 100)
    assert gener["consum_kwh_historic_mes"] == 170
    assert febrer["dies_coberts_kwh"] == 29
    assert febrer["dies_solapats_kwh"] == 0
    assert febrer["dies_descoberts_kwh"] == 0
    assert febrer["cobertura_kwh_pct"] == 100
    assert febrer["consum_kwh_historic_mes"] == 290
    assert marc["dies_coberts_kwh"] == 31
    assert marc["dies_solapats_kwh"] == 0
    assert marc["dies_descoberts_kwh"] == 0
    assert marc["cobertura_kwh_pct"] == 100
    assert marc["consum_kwh_historic_mes"] == 310
    assert (
        gener["consum_kwh_historic_mes"]
        + febrer["consum_kwh_historic_mes"]
        + marc["consum_kwh_historic_mes"]
    ) == 770
    assert not _fila_base(base, "2024-01-01")["mes_apte"]
    assert _fila_base(base, "2024-02-01")["mes_apte"]
    assert _fila_base(base, "2024-03-01")["mes_apte"]


def test_febrer_bixest_te_vint_i_nou_dies_de_cobertura():
    mensual, base = _construir_series([
        _historic_factura("F1", "2024-02-01", "2024-03-01", 290),
    ])

    febrer_mensual = _fila_mensual(mensual, "2024-02-01")
    febrer_base = _fila_base(base, "2024-02-01")
    assert febrer_mensual["dies_mes"] == 29
    assert febrer_mensual["dies_coberts_kwh"] == 29
    assert febrer_mensual["dies_solapats_kwh"] == 0
    assert febrer_mensual["dies_descoberts_kwh"] == 0
    assert febrer_mensual["cobertura_kwh_pct"] == 100
    assert febrer_mensual["consum_kwh_historic_mes"] == 290
    assert febrer_base["mes_apte"]


def test_mes_parcial_apte_mante_equivalent_mensual_extrapolat():
    mensual, base = _construir_series([
        _historic_factura("F1", "2024-01-01", "2024-01-29", 280),
    ])

    gener_mensual = _fila_mensual(mensual, "2024-01-01")
    gener_base = _fila_base(base, "2024-01-01")
    assert gener_mensual["dies_coberts_kwh"] == 28
    assert gener_mensual["cobertura_kwh_pct"] == pytest.approx(28 / 31 * 100)
    assert gener_mensual["dies_mes"] - gener_mensual["dies_coberts_kwh"] == 3
    assert gener_base["cobertura"] == pytest.approx(28 / 31)
    assert gener_base["consum_observat"] == 280
    assert gener_base["consum_mes_equivalent"] == pytest.approx(310)
    assert gener_base["mes_apte"]


def test_companyies_i_unitats_mantenen_cobertures_separades():
    historics = pd.DataFrame([
        _historic_factura("E1", "2024-01-01", "2024-02-01", 310),
        _historic_factura(
            "A1", "2024-01-01", "2024-02-01", consum_m3=31,
            companyia="Agbar",
        ),
    ])
    _, _, historic_naturgy = _historic_des_de_factures([
        _factura_raw(
            "N1", "FE-N1", "2024-01-01", "2024-02-01", 310,
            "HASH-N1", companyia="Naturgy",
            lectures=[{"consum_m3": 31, "consum_kwh": 310}],
        ),
    ])
    mensual, base = _construir_series(
        pd.concat([historics, historic_naturgy], ignore_index=True)
        .to_dict(orient="records")
    )

    naturgy_mensual = _fila_mensual(mensual, "2024-01-01", "Naturgy")
    assert naturgy_mensual["dies_coberts_m3"] == 31
    assert naturgy_mensual["dies_solapats_m3"] == 0
    assert naturgy_mensual["dies_descoberts_m3"] == 0
    assert naturgy_mensual["consum_m3_historic_mes"] == 31
    assert naturgy_mensual["dies_coberts_kwh"] == 31
    assert naturgy_mensual["dies_solapats_kwh"] == 0
    assert naturgy_mensual["dies_descoberts_kwh"] == 0
    assert naturgy_mensual["consum_kwh_historic_mes"] == 310

    files = base[base["mes"].eq(pd.Timestamp("2024-01-01"))]
    resultats = {
        (fila["companyia"], fila["unitat"]): fila
        for _, fila in files.iterrows()
    }
    assert set(resultats) == {
        ("Endesa", "kwh"),
        ("Naturgy", "kwh"),
        ("Agbar", "m3"),
    }
    assert all(fila["dies_coberts"] == 31 for fila in resultats.values())
    assert all(fila["cobertura"] == 1 for fila in resultats.values())


def test_serveis_de_la_mateixa_companyia_no_generen_fals_solapament():
    mensual, base = _construir_series([
        _historic_factura(
            "F1", "2024-01-01", "2024-02-01", 310,
            servei="Electricitat habitatge",
        ),
        _historic_factura(
            "F2", "2024-01-01", "2024-02-01", 620,
            servei="Electricitat local",
        ),
    ])

    gener = mensual[mensual["mes"].eq(pd.Timestamp("2024-01-01"))]
    assert set(gener["servei"]) == {
        "Electricitat habitatge",
        "Electricitat local",
    }
    assert gener["dies_coberts_kwh"].tolist() == [31, 31]
    assert gener["dies_solapats_kwh"].tolist() == [0, 0]
    assert gener["dies_descoberts_kwh"].tolist() == [0, 0]
    assert gener["consum_kwh_historic_mes"].sum() == 930

    gener_base = base[base["mes"].eq(pd.Timestamp("2024-01-01"))]
    assert set(gener_base["servei"]) == {
        "Electricitat habitatge",
        "Electricitat local",
    }
    assert gener_base["mes_apte"].all()
    assert gener_base["dies_solapats"].tolist() == [0, 0]

    prediccions = preveure_consum_mensual(base, "2024-02-01")
    assert set(prediccions["servei"]) == {
        "Electricitat habitatge",
        "Electricitat local",
    }
    assert len(prediccions) == 2


def test_duplicat_de_hash_conserva_el_primer_document_segons_lordre():
    documents = [
        _factura_raw("DOC-A", "FE-A", "2024-01-01", "2024-02-01", 310, "HASH"),
        _factura_raw("DOC-B", "FE-B", "2024-01-01", "2024-02-01", 620, "HASH"),
    ]

    for entrada, conservat, exclos in [
        (documents, "DOC-A", "DOC-B"),
        (documents[::-1], "DOC-B", "DOC-A"),
    ]:
        normalitzades, consums, historic = _historic_des_de_factures(entrada)
        assert set(historic["servei"]) == {"Electricitat"}
        flags = normalitzades.set_index("factura_id")["duplicat_exclos"]
        assert not flags[conservat]
        assert flags[exclos]
        aptituds = consums.set_index("factura_id")["consum_apte_model_base"]
        assert aptituds[conservat]
        assert not aptituds[exclos]
        assert historic.loc[historic["apte_historic_consum"], "factura_id"].tolist() == [conservat]


def test_duplicat_logic_es_detecta_amb_hashos_diferents():
    normalitzades = normalitzar_factures(pd.DataFrame([
        _factura_raw("DOC-A", "FE-LOGIC", "2024-01-01", "2024-02-01", 310, "HASH-A"),
        _factura_raw("DOC-B", "FE-LOGIC", "2024-01-01", "2024-02-01", 310, "HASH-B"),
    ]))

    duplicats = normalitzades.set_index("factura_id")["duplicat_exclos"]
    assert not duplicats["DOC-A"]
    assert duplicats["DOC-B"]
    motiu = normalitzades.set_index("factura_id").loc[
        "DOC-B", "motiu_duplicat"
    ]
    assert motiu.startswith("Mateix ")
    assert "factura" in motiu


def test_exclusio_manual_es_conserva_i_no_entra_al_consum():
    normalitzades, consums, historic = _historic_des_de_factures([
        _factura_raw(
            "DOC-MANUAL", "FE-MANUAL", "2024-01-01", "2024-02-01",
            310, "HASH-MANUAL", duplicat_exclos=True,
        ),
    ])

    assert normalitzades.loc[0, "duplicat_exclos"]
    assert not consums.loc[0, "consum_apte_model_base"]
    assert not historic["apte_historic_consum"].any()


def test_duplicats_i_regularitzacions_exclosos_no_contaminen_lhistoric():
    _, _, historic = _historic_des_de_factures([
        _factura_raw("DOC-OK", "FE-OK", "2024-01-01", "2024-02-01", 310, "HASH-OK"),
        _factura_raw("DOC-DUP", "FE-DUP", "2024-01-01", "2024-02-01", 620, "HASH-OK"),
        _factura_raw(
            "DOC-REG", "INV-REG", "2024-01-01", "2024-02-01",
            900, "HASH-REG", tipus_factura="regularitzacio",
        ),
    ])

    regularitzacio = historic.set_index("factura_id").loc["DOC-REG"]
    assert regularitzacio["tipus_factura_normalitzat"] == "regularitzacio"
    assert regularitzacio["motiu_exclusio_model"] == "Regularització o ajust"
    assert not regularitzacio["duplicat_exclos"]
    assert regularitzacio["fase_ocupacio"] == "ocupacio"
    assert not regularitzacio["apte_historic_consum"]

    mensual, base = _construir_series(
        historic.to_dict(orient="records")
    )
    gener = _fila_mensual(mensual, "2024-01-01")
    gener_base = _fila_base(base, "2024-01-01")
    assert gener["factures_contribuents"] == 1
    assert gener["dies_coberts_kwh"] == 31
    assert gener["consum_kwh_historic_mes"] == 310
    assert gener_base["mes_apte"]
