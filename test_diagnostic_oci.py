import argparse
from decimal import Decimal
import json
from statistics import mean
from zipfile import ZipFile

import pandas as pd
import pytest

from diagnostic_oci import (
    COMPOSICIO_OPERATIVA, TAULA_OP01, TAULA_OP02, TAULA_OP03, TAULA_P01, TAULA_P02, TAULA_P03, TAULA_P04,
    avaluar, main,
)
from previsio_oci import predir_oci, preparar_font_oci
from temporalitat_registre import ContradiccioTemporal


def moviment(mes, import_="8.125", categoria="Categoria sintètica", concepte="Concepte sintètic privat", **camps):
    mes = pd.Period(mes, freq="M")
    return {
        "Any": mes.year, "Mes": mes.month, "Dia": 12, "Tipus": "Oci",
        "Categoria": categoria, "Concepte": concepte, "Import": import_, **camps,
    }


def mensual(inici, final, **camps):
    return [moviment(mes, **camps) for mes in pd.period_range(inici, final, freq="M")]


EMPREMTA = bytes(range(32))


def avaluacio(files, evidencia=None, models_categories=None, *, amb_resum=False, origen_operatiu=None, **opcions):
    args = argparse.Namespace(**{
        "data_captura": "2026-12-10", "referencia": "2026-12-11", "snapshot_disponible_des_de": None,
        "cobertura_des_de": "2023-01", "cobertura_fins": "2026-10",
        "cobertura_r1_des_de": "2023-01", "cobertura_r1_fins": "2026-10",
        "excloure_mes": [], "excloure_mes_r1": [], "origen_des_de": "2025-01", "origen_fins": "2026-09",
        "signe_sortida": 1, "anonimitzar_categories": False, **opcions,
    })
    taules, resum = avaluar(pd.DataFrame(files), args, EMPREMTA, evidencia, models_categories,
                           origen_operatiu=origen_operatiu)
    return (taules, resum) if amb_resum else taules


def punt(taules, model="mitjana_3", categoria="Categoria sintètica", origen="2026-04-01", h=1):
    dades = taules[TAULA_P04]
    return dades.loc[
        dades["model"].eq(model) & dades["categoria"].eq(categoria)
        & dades["origen"].astype(str).eq(origen) & dades["horitzo"].eq(h)
    ].iloc[0]


def fet(tipus, categoria="Altres", concepte="Concepte sintètic privat", des_de="2025-01",
        fins="2026-02", disponible_des_de="2026-04-15"):
    return dict(tipus=tipus, categoria=categoria, concepte=concepte, des_de=des_de, fins=fins,
                disponible_des_de=disponible_des_de)


def test_decimal_signes_i_h1_amb_tall_r1():
    valor = "7.123456789012345678901234567891"
    files = mensual("2025-01", "2026-10", import_=f"-{valor}")
    files.extend([moviment("2026-03", "-999", concepte="Addicional"), moviment("2026-05", "1.001")])
    taules = avaluacio(files, signe_sortida=-1)
    h1 = punt(taules)
    assert str(h1["mes_objectiu"]) == "2026-05"
    assert str(h1["tall_nominal_r1"]) == "2026-02"
    assert h1["prediccio_eur"] == Decimal(valor)
    assert h1["real_eur"] == Decimal("6.122456789012345678901234567891")
    assert punt(taules, "mateix_mes_any_anterior")["prediccio_eur"] == Decimal(valor)


def test_absencia_zero_i_cobertura_no_retroactiva():
    files = mensual("2025-01", "2026-02", import_="12.005")
    files = [fila for fila in files if (fila["Any"], fila["Mes"]) != (2026, 1)]
    evidencia = {"cobertura_origens": [dict(des_de="2025-01", fins="2026-02", disponible_des_de="2026-04-02")]}
    taules = avaluacio(files, evidencia, cobertura_r1_des_de=None, cobertura_r1_fins=None,
                      excloure_mes=["2026-06"])
    h1 = punt(taules)
    assert pd.isna(h1["prediccio_eur"])
    assert h1["estat_prediccio"] == "prediccio_no_disponible"
    assert h1["real_eur"] == 0 and h1["estat_real"] == "zero_acreditat"
    assert punt(taules, h=2)["cobertura_real"] == "mes_exclos"
    assert punt(taules, origen="2026-05-01")["prediccio_eur"] is None
    with_proxy = avaluacio(files)
    assert punt(with_proxy)["prediccio_eur"].quantize(Decimal("0.000001")) == Decimal("8.003333")


def test_files_tardanes_i_categories_noves_no_canvien_prediccions_anteriors():
    files = mensual("2024-01", "2026-10")
    base = avaluacio(files)
    with_new = avaluacio(files + [
        moviment("2026-01", "400", concepte="Tardà", data_disponibilitat="2026-04-02"),
        moviment("2026-05", "9", categoria="Alta sintètica"),
    ])
    assert punt(with_new)["prediccio_eur"] == punt(base)["prediccio_eur"]
    assert punt(with_new, origen="2026-05-01")["prediccio_eur"] > punt(base, origen="2026-05-01")["prediccio_eur"]
    assert punt(with_new, categoria="Alta sintètica")["estat_prediccio"] == "categoria_no_visible"
    conjunt = punt(with_new, categoria="Oci")
    assert conjunt["prediccio_eur"] == Decimal("8.125")
    assert conjunt["real_eur"] == Decimal("17.125")
    assert not conjunt["abast_comparable"]


def test_inactivitat_reactivacio_i_transferencies_no_reclassificades():
    files = [
        moviment("2024-05", categoria="Transferencies"),
        moviment("2026-05", "6.125", categoria="Transferencies", naturalesa="moviment_diners"),
        moviment("2026-05", "4", categoria="Transferencies", concepte="Un altre exemple"),
    ]
    taules = avaluacio(files)
    h1 = punt(taules, "zero_inactiu", "Transferencies")
    assert h1["prediccio_eur"] == 0
    assert h1["real_eur"] == Decimal("10.125")
    assert h1["moviment_diners_eur"] == Decimal("6.125")
    assert h1["transferencies_indeterminades_eur"] == Decimal("4")
    p01 = taules[TAULA_P01]
    juliol = p01.loc[p01["categoria"].eq("Transferencies") & p01["origen"].astype(str).eq("2026-07-01")].iloc[0]
    assert juliol["estat_categoria"] == "possible_reactivacio"
    assert pd.isna(punt(taules, "zero_inactiu", "Transferencies", "2026-07-01")["prediccio_eur"])
    sense_cobertura = avaluacio(files, cobertura_r1_des_de=None, cobertura_r1_fins=None)
    assert pd.isna(punt(sense_cobertura, "zero_inactiu", "Transferencies")["prediccio_eur"])


def test_calendari_subscripcions_suma_quotes_i_no_ignora_una_quota_ambigua():
    files = mensual("2025-01", "2026-02", categoria="Subscripcions", import_="2.035")
    files += [
        moviment(mes, valor, "Subscripcions", "Altra quota sintètica")
        for mes, valor in [("2025-08", "3"), ("2025-11", "4"), ("2026-02", "5.008")]
    ]
    taules = avaluacio(files)
    assert punt(taules, "calendari_subscripcions", "Subscripcions")["prediccio_eur"] == Decimal("7.043")
    assert punt(taules, "calendari_subscripcions", "Subscripcions", h=2)["prediccio_eur"] == Decimal("2.035")
    files.append(moviment("2026-02", "1", "Subscripcions", "Quota sense suport"))
    amb_pendent = avaluacio(files)
    parcial = punt(amb_pendent, "calendari_subscripcions", "Subscripcions")
    assert pd.isna(parcial["prediccio_eur"])
    assert parcial["subtotal_calendari_eur"] == Decimal("7.043")
    suport = amb_pendent[TAULA_P01].loc[lambda f: f["categoria"].eq("Subscripcions")
                                       & f["origen"].astype(str).eq("2026-04-01")].iloc[0]
    assert suport["quotes_inferides"] == 2 and suport["conceptes_pendents_calendari"] == 1
    assert suport["motius_pendents_calendari"] == "menys_de_tres_cobraments:1"


def test_altres_evidencia_privada_amb_disponibilitat_i_sense_esborrar_historia():
    files = mensual("2024-01", "2026-10", categoria="Altres", import_="6")
    files.append(moviment("2026-02", "120", "Altres", "Extra sintètic"))
    evidencia = {"fets": [
        fet("finalitzat", concepte="Extra sintètic"),
        {**fet("objectiu_pressupostari", concepte="", des_de="2026-05", fins="2026-10"), "objectiu_eur": "25"},
        fet("possible_reaparicio", concepte="Extra sintètic", des_de="2026-07", fins="2026-10"),
    ]}
    taules = avaluacio(files, evidencia)
    model = "mitjana_12_amb_fi_acreditada"
    assert pd.isna(punt(taules, model, "Altres")["prediccio_eur"])
    assert punt(taules, model, "Altres", "2026-05-01")["prediccio_eur"] == Decimal(6)
    assert punt(taules, "mitjana_12", "Altres", "2026-05-01")["prediccio_eur"] == Decimal(16)
    assert not punt(taules, model, "Altres")["objectiu_pressupostari_vigent"]
    assert punt(taules, model, "Altres", "2026-05-01")["objectiu_pressupostari_vigent"]
    assert not punt(taules, model, "Altres", "2026-05-01")["possible_reaparicio_vigent"]
    assert punt(taules, model, "Altres", "2026-05-01", h=2)["possible_reaparicio_vigent"]
    abril, maig = taules[TAULA_P01].loc[lambda f: f["categoria"].eq("Altres") & f["origen"].astype(str).isin(
        ["2026-04-01", "2026-05-01"]
    )].to_dict("records")
    assert abril["n_possibles_extraordinaris_12"] == 1
    assert maig["extraordinari_observat_12_eur"] == Decimal(120)
    assert maig["fets_objectiu_pressupostari"] == maig["fets_possible_reaparicio"] == 1


def test_conjunt_i_acumulats_exigeixen_suport_complet_i_cohorts_separades():
    files = mensual("2023-01", "2026-10", categoria="Mostra A", import_="6")
    files += mensual("2023-01", "2026-10", categoria="Mostra B", import_="9")
    files[-1]["Import"] = "format-invàlid"
    taules = avaluacio(files)
    assert punt(taules, "mitjana_12", "Oci")["real_eur"] == 15
    assert pd.isna(punt(taules, "mitjana_12", "Oci", h=6)["real_eur"])
    p03 = taules[TAULA_P03].query("gra == 'conjunt' and model == 'mitjana_12' and tipus_finestra == 'acumulada'")
    validacio = p03.loc[p03["fase"].str.startswith("validacio")]
    assert set(validacio["horitzo"]) == {3, 6}
    h6 = validacio.loc[validacio["horitzo"].eq(6)].iloc[0]
    assert h6["n_casos"] == 1 and h6["n_reals"] == 0 and h6["n_aparellats"] == 0
    h12 = p03.loc[p03["horitzo"].eq(12)].iloc[0]
    assert h12["fase"] == "desenvolupament" and h12["mae_eur"] == 0
    assert h12["n_reals"] == h12["n_aparellats"] > 0


def test_frequencia_i_magnitud_robusta_per_a_pics():
    files = mensual("2024-01", "2025-02") + [moviment(mes, valor) for mes, valor in [
        ("2025-04", "9"), ("2025-08", "9"), ("2025-12", "90"), ("2026-05", "9"),
    ]]
    taules = avaluacio(files)
    assert punt(taules, "frequencia_magnitud_12")["prediccio_eur"] == Decimal("2.25")
    assert punt(taules, "mitjana_12")["prediccio_eur"] == Decimal(9)
    metriques = taules[TAULA_P02].query("model == 'frequencia_magnitud_12' and horitzo == 1")
    assert metriques["n_aparellats"].sum() > 0


def test_dec058_bloqueja_contradiccions_i_la_copia_posterior_a_origen():
    files = mensual("2025-01", "2026-10")
    with pytest.raises(ContradiccioTemporal, match="registre_posterior_a_snapshot"):
        avaluacio(files + [moviment("2026-12", Dia=15)])
    with pytest.raises(ContradiccioTemporal, match="cobertura_incompatible_amb_snapshot"):
        avaluacio(files, cobertura_fins="2026-12")
    with pytest.raises(ContradiccioTemporal, match="disponibilitat_posterior_a_snapshot"):
        avaluacio(files + [moviment("2026-02", data_disponibilitat="2026-12-20")])
    taules = avaluacio(files, snapshot_disponible_des_de="2026-12-15")
    assert taules[TAULA_P01]["font_visible"].dropna().eq(False).all()
    assert taules[TAULA_P04]["prediccio_eur"].isna().all()
    assert taules[TAULA_P04]["real_eur"].isna().all()


def test_coincidencies_legitimes_conserven_reals_prediccions_i_conjunt():
    files = mensual("2024-01", "2026-10")
    files += [moviment("2026-02"), moviment("2026-05")]
    files += mensual("2024-01", "2026-10", categoria="Categoria B", import_="2.005")
    taules, resum = avaluacio(files, amb_resum=True)
    h1 = punt(taules, "mitjana_12")
    assert h1["real_eur"] == Decimal("16.250")
    assert h1["prediccio_eur"] > Decimal("8.125")
    assert h1["coincidencies_no_acreditades"] == 1
    assert punt(taules, "mitjana_12", "Oci")["real_eur"] == Decimal("18.255")
    canvis = resum["sensibilitat_coincidencies"]["resums_amb_canvis"]
    assert any(f["gra"] == "conjunt" and f["horitzo"] == 1 and
               f["principal"]["n_reals"] > f["conservador"]["n_reals"] for f in canvis)
    json.dumps(resum, allow_nan=False)


def test_duplicats_acreditats_amb_procedencia_i_disponibilitat():
    files = mensual("2024-01", "2026-10")
    files += [moviment("2026-02"), moviment("2026-05")]
    evidencia = {"duplicats": {"sha256_moviments": EMPREMTA.hex(), "files": [
        {"fila": len(files) - 1, "original": 26, "disponible_des_de": "2026-04-02"},
        {"fila": len(files), "original": 29, "disponible_des_de": "2026-10-12"},
    ]}}
    taules, resum = avaluacio(files, evidencia, amb_resum=True)
    abril = punt(taules)
    maig = punt(taules, origen="2026-05-01")
    assert abril["prediccio_eur"] > Decimal("8.125")
    assert maig["prediccio_eur"] == abril["real_eur"] == Decimal("8.125")
    assert abril["coincidencies_no_acreditades"] == 0 and resum["duplicats_declarats"] == 2
    evidencia["duplicats"]["sha256_moviments"] = "0" * 64
    with pytest.raises(ValueError, match="incompatible amb el CSV"):
        avaluacio(files, evidencia)


def test_coincidencies_no_relaxen_qualitat_cobertura_ni_disponibilitat():
    files = mensual("2025-01", "2026-10")
    files += [moviment("2026-05"), moviment("2026-05", "invàlid"), moviment("2026-06"),
              moviment("2026-07", data_disponibilitat="2026-12-10")]
    taules = avaluacio(files, excloure_mes=["2026-06"], referencia="2026-12-01")
    assert punt(taules)["estat_real"] == "incidencia_registre"
    assert punt(taules, h=2)["cobertura_real"] == "mes_exclos"
    for h in (1, 2, 3):
        assert pd.isna(punt(taules, h=h)["real_eur"])
        assert pd.isna(punt(taules, categoria="Oci", h=h)["real_eur"])


def test_composicio_explicita_i_variants_amb_base_fora_categoria():
    files = mensual("2023-01", "2026-10")
    files += mensual("2023-01", "2026-10", categoria="Subscripcions", import_="3.016")
    seleccio = {"Categoria sintètica": "mitjana_3", "Subscripcions": "calendari_subscripcions"}
    taules = avaluacio(files, models_categories=seleccio)
    composicio = punt(taules, "composicio_categories", "Oci")
    assert composicio["prediccio_eur"] == Decimal("11.141")
    assert composicio["rol_model"] == "composicio_explicita"
    assert punt(taules, "calendari_subscripcions", "Oci")["rol_model"] == "variant_amb_base_fora_categoria"
    p02 = taules[TAULA_P02].query("model == 'calendari_subscripcions'")
    assert p02["categoria"].unique().tolist() == ["Subscripcions"]
    p03 = taules[TAULA_P03].query("model == 'composicio_categories' and tipus_finestra == 'acumulada'")
    assert set(p03["horitzo"]) == {3, 6, 12}
    assert p03["n_avaluats"].gt(0).all()
    parcial = avaluacio(files, models_categories={"Subscripcions": "calendari_subscripcions"})
    assert pd.isna(punt(parcial, "composicio_categories", "Oci")["prediccio_eur"])
    with pytest.raises(ValueError, match="categoria o model"):
        avaluacio(files, models_categories={"Categoria sintètica": "calendari_subscripcions"})


@pytest.mark.parametrize("separador", [",", ";"])
def test_cli_zip_reproduible_minimitzat_i_amb_creacio_exclusiva(tmp_path, separador):
    origen = tmp_path / "font-sintetica.csv"
    pd.DataFrame(mensual("2023-01", "2026-10", import_="8,1254")).to_csv(origen, index=False, sep=separador)
    primer = tmp_path / "primer.zip"
    segon = tmp_path / "segon.zip"
    args = [
        "--moviments", str(origen), "--data-captura", "2026-12-10", "--referencia", "2026-12-11",
        "--cobertura-des-de", "2023-01", "--cobertura-fins", "2026-10",
        "--cobertura-r1-des-de", "2023-01", "--cobertura-r1-fins", "2026-10",
    ]
    main([*args, "--sortida", str(primer)])
    main([*args, "--sortida", str(segon)])
    assert primer.read_bytes() == segon.read_bytes()
    with ZipFile(primer) as zip_:
        manifest = json.loads(zip_.read("manifest.json"))
        assert manifest["politica"] == "R1"
        assert len(manifest["sha256_fonts"]["moviments"]) == 64
        assert set(zip_.namelist()) == {f"{nom}.csv" for nom in (TAULA_P01, TAULA_P02, TAULA_P03, TAULA_P04)} | {
            "manifest.json"
        }
        assert b"8.1254" in zip_.read(f"{TAULA_P04}.csv")
        export = b"".join(zip_.read(nom) for nom in zip_.namelist()).decode("utf-8-sig")
        assert "Concepte sintètic privat" not in export and str(origen) not in export
    with pytest.raises(SystemExit) as exc:
        main([*args, "--sortida", str(primer)])
    assert exc.value.code == 2 and primer.read_bytes() == segon.read_bytes()


TRIA = {
    "Altres": "mitjana_12", "Beguda": "mediana_12", "Compres": "mediana_12", "Entrades": "mitjana_12",
    "Restaurant": "mediana_12", "Subscripcions": "mateix_mes_any_anterior", "Supermercat": "mitjana_3",
    "Tabac": "mitjana_12", "Transferencies": "zero_inactiu", "Transport": "mediana_12", "Viatges": "mitjana_12",
}


def emetre(files, *, origen="2026-12-11", evidencia=None, disponible=None, **cobertura):
    font = preparar_font_oci(pd.DataFrame(files), "2026-12-10", disponible, 1, EMPREMTA, evidencia)
    return predir_oci(font, origen=origen, clau_alias=EMPREMTA, **cobertura)


def test_t27_emissio_heterogenia_r1_i_acumulats():
    files = [fila for categoria in TRIA if categoria != "Transferencies"
             for fila in mensual("2023-01", "2026-10", categoria=categoria, import_="2.125")]
    files += [moviment("2025-01", "5", "Transferencies"), moviment("2026-11", "900", "Compres"),
              moviment("2026-11", "900", "Categoria fora de R1")]
    for categoria, mes, valor in [("Beguda", "2026-10", "120"), ("Viatges", "2026-10", "120"),
                                 ("Supermercat", "2026-10", "9"), ("Subscripcions", "2026-01", "12")]:
        files.append(moviment(mes, valor, categoria, "Moviment sintètic addicional"))
    emissio = emetre(files, cobertura_r1_des_de="2023-01", cobertura_r1_fins="2026-10")
    h1 = emissio.mensual.query("horitzo == 1").set_index("categoria")
    assert h1.loc[list(TRIA), "model_efectiu"].to_dict() == TRIA
    assert h1["mes_objectiu"].astype(str).eq("2027-01").all()
    assert h1["tall_nominal_r1"].astype(str).eq("2026-10").all()
    assert h1.loc["Beguda", "prediccio_eur"] == Decimal("2.125")
    assert h1.loc["Viatges", "prediccio_eur"] == Decimal("12.125")
    assert h1.loc["Supermercat", "prediccio_eur"] == Decimal("5.125")
    assert h1.loc["Transferencies", "prediccio_eur"] == 0
    assert h1.loc["Transferencies", "estat_prediccio"] == "zero_inactiu"
    assert h1.loc["Transferencies", "mesos_suport_complets"] == 12
    assert h1.loc["Oci", "prediccio_eur"] == h1.loc["Oci", "subtotal_conegut_eur"] == Decimal("46.250")
    assert "Categoria fora de R1" not in h1.index
    subs = emissio.mensual.query("categoria == 'Subscripcions'")
    assert subs["model_efectiu"].tolist() == [TRIA["Subscripcions"]] * 10 + ["mitjana_12"] * 2
    assert subs.loc[subs["horitzo"].eq(11), "prediccio_eur"].iat[0] == Decimal("3.125")
    assert subs.loc[subs["horitzo"].eq(11), "motiu_alternativa"].iat[0] == "estacional_no_disponible"
    assert len(emissio.mensual) == 12 * 12 and len(emissio.acumulats) == 12 * 3
    acumulats = emissio.acumulats.query("gra == 'conjunt'").set_index("horitzo")
    assert acumulats["prediccio_eur"].to_dict() == {3: Decimal("114.750"), 6: Decimal("217.500"),
                                                   12: Decimal("425.000")}


def test_t27_transferencies_reactivacio_zero_estimat_i_semantica_privada():
    files = [moviment("2023-02", "8", "Transferencies"),
             moviment("2026-10", "6.125", "Transferencies", naturalesa="moviment_diners"),
             moviment("2026-10", "4", "Transferencies", "Segon moviment sintètic")]
    evidencia = {"fets": [fet("consum", "Transferencies", "Segon moviment sintètic", "2026-10", "2026-10",
                             "2026-12-12")]}
    emissio = emetre(files, evidencia=evidencia, cobertura_r1_des_de="2023-01", cobertura_r1_fins="2026-10")
    mes = emissio.mensual.query("horitzo == 1 and gra == 'categoria'").iloc[0]
    assert mes["model_efectiu"] == "mediana_12" and mes["alternativa_aplicada"]
    assert mes["motiu_alternativa"] == "inactivitat_no_acreditada"
    assert mes["estat_categoria"] == "possible_reactivacio"
    assert mes["estat_prediccio"] == "zero_estimat" and mes["prediccio_eur"] == 0
    suport = emissio.cobertura.query("gra == 'categoria'").iloc[0]
    assert suport["moviment_diners_observat_12_eur"] == Decimal("6.125")
    assert suport["transferencies_indeterminades_observades_12_eur"] == Decimal(4)
    assert suport["consum_acreditat_observat_12_eur"] == 0
    assert emissio.mensual.query("gra == 'conjunt'")["prediccio_eur"].eq(0).all()


def test_t27_absents_acumulats_parcials_i_categoria_sense_predictor():
    files = [moviment("2026-01", "7", "Subscripcions"), moviment("2026-10", "11", "Categoria nova sintètica"),
             moviment("2026-10", "2", "Transferencies")]
    emissio = emetre(files)
    h1 = emissio.mensual.query("horitzo == 1").set_index("categoria")
    assert h1.loc["Subscripcions", "prediccio_eur"] == 7
    assert h1.loc["Subscripcions", "mesos_suport_observats_sense_cobertura"] == 1
    assert h1.loc["Transferencies", "model_alternatiu_provat"] == "mediana_12"
    assert not h1.loc["Transferencies", "alternativa_aplicada"]
    assert h1.loc["Transferencies", "prediccio_eur"] is None
    assert h1.loc["Categoria nova sintètica", "estat_prediccio"] == "sense_predictor_assignat"
    assert emissio.configuracio["categories_sense_predictor"] == [h1.loc["Categoria nova sintètica", "id_categoria"]]
    assert h1.loc["Oci", "prediccio_eur"] is None and h1.loc["Oci", "subtotal_conegut_eur"] == 7
    h2 = emissio.mensual.query("horitzo == 2 and categoria == 'Subscripcions'").iloc[0]
    assert h2["model_alternatiu_provat"] == "mitjana_12" and h2["model_efectiu"] is None
    acumulat = emissio.acumulats.query("horitzo == 3").set_index("categoria")
    for categoria in ("Oci", "Subscripcions"):
        assert acumulat.loc[categoria, "prediccio_eur"] is None
        assert acumulat.loc[categoria, "subtotal_conegut_eur"] == 7
        assert acumulat.loc[categoria, "n_punts_disponibles"] == 1
    assert acumulat.loc["Oci", "n_punts_esperats"] == 9


def test_t27_cobertura_datada_disponibilitat_i_precisio_decimal():
    valor = "7.123456789012345678901234567891"
    files = mensual("2025-09", "2026-10", categoria="Viatges", import_=valor)
    files += mensual("2026-08", "2026-10", categoria="Supermercat", import_=valor)
    files.append(moviment("2026-10", "300", "Viatges", "Tardà", disponible_des_de="2026-12-02"))
    sense_font = emetre(files, origen="2026-12-09", disponible="2026-12-11")
    assert sense_font.configuracio["estat_abast"] == "font_no_disponible"
    assert len(sense_font.mensual) == 12 and sense_font.mensual["subtotal_conegut_eur"].isna().all()
    evidencia = {"cobertura_origens": [dict(des_de="2025-09", fins="2026-10", disponible_des_de="2026-12-02")]}
    primer = emetre(files, origen="2026-12-01", evidencia=evidencia)
    assert primer.configuracio["reconstruccio_amb_captura_posterior"]
    tardana = emetre(files, origen="2026-12-02", evidencia=evidencia)
    assert tardana.mensual.query("horitzo == 1 and categoria == 'Viatges'")["prediccio_eur"].iat[0] == Decimal(
        "32.123456789012345678901234567891"
    )
    despres = emetre(files[:-1], origen="2026-12-02", evidencia=evidencia)
    for emissio, mesos_complets in ((primer, 0), (despres, 12)):
        h1 = emissio.mensual.query("horitzo == 1").set_index("categoria")
        assert h1.loc["Viatges", "mesos_suport_complets"] == mesos_complets
        assert h1.loc["Viatges", "mesos_suport_observats_sense_cobertura"] == 12 - mesos_complets
        assert h1.loc["Oci", "prediccio_eur"] == Decimal("14.246913578024691357802469135782")
        h12 = emissio.acumulats.query("horitzo == 12 and gra == 'conjunt'").iloc[0]
        assert h12["prediccio_eur"] == Decimal("170.962962936296296293629629629384")
    exclosa = emetre(files, evidencia=evidencia, excloure_mes_r1=["2026-10"])
    assert exclosa.mensual["prediccio_eur"].isna().all()


def test_t27_fets_privats_es_publiquen_al_marge_del_punt_operatiu():
    files = mensual("2025-09", "2026-10", categoria="Altres", import_="2")
    files += [moviment("2026-01", "120", "Altres", "Finalitzat sintètic")]
    evidencia = {"fets": [
        fet("finalitzat", concepte="Finalitzat sintètic", disponible_des_de="2026-03-01"),
        fet("objectiu_pressupostari", concepte="", des_de="2027-01", fins="2027-01"),
        fet("possible_reaparicio", des_de="2027-02", fins="2027-02"),
    ]}
    punts = emetre(files, evidencia=evidencia).mensual.query("gra == 'categoria'").set_index("horitzo")
    assert punts["prediccio_eur"].eq(12).all() and punts["amb_fi_acreditada_eur"].eq(2).all()
    assert punts.loc[1, "objectiu_pressupostari_vigent"] and not punts.loc[2, "objectiu_pressupostari_vigent"]
    assert punts.loc[2, "possible_reaparicio_vigent"] and not punts.loc[1, "possible_reaparicio_vigent"]


def test_t27_contrast_compacte_reconstruit_amb_oci_p04():
    files = mensual("2023-01", "2026-10", categoria="Altres", import_="2")
    files += mensual("2023-01", "2026-10", categoria="Subscripcions", import_="3")
    files += mensual("2023-01", "2026-10", categoria="Supermercat", import_="4")
    files += [moviment("2023-01", "24", "Transferencies"), moviment("2025-01", "12", "Subscripcions"),
              moviment("2025-10", "12", "Supermercat"), moviment("2026-05", "12", "Transferencies"),
              moviment("2026-08", "10", "Categoria nova sintètica")]
    opcions = dict(origen_des_de="2024-01")
    complet = avaluacio(files, **opcions)
    operatiu = avaluacio(files, origen_operatiu="2026-04-01", **opcions)
    contrast = operatiu[TAULA_P03]
    p03 = complet[TAULA_P03].query("gra == 'conjunt' and model == 'mitjana_12'")
    p03 = p03.query("horitzo == 1 or tipus_finestra == 'acumulada'")
    pd.testing.assert_frame_equal(contrast.query("model == 'mitjana_12'").reset_index(drop=True),
                                  p03.reset_index(drop=True))

    def sumar_totals(valors):
        return sum(valors) if valors and all(pd.notna(v) for v in valors) else None

    reconstruits = {}
    claus = ["origen", "fase", "horitzo"]
    for (origen, fase, h), detall in complet[TAULA_P04].groupby(claus):
        conjunta = detall.query("gra == 'conjunt' and model == 'mitjana_12'").iloc[0]
        punts = []
        for categoria, grup in detall.query("gra == 'categoria'").groupby("categoria"):
            grup = grup.set_index("model")
            if grup.loc["mitjana_12", "estat_prediccio"] == "categoria_no_visible":
                continue
            model = TRIA.get(categoria)
            punt_ = grup.loc[model, "prediccio_eur"] if model else None
            if pd.isna(punt_) and categoria in {"Subscripcions", "Transferencies"}:
                alternativa = "mitjana_12" if categoria == "Subscripcions" else "mediana_12"
                punt_ = grup.loc[alternativa, "prediccio_eur"]
            punts.append(punt_)
        reconstruits[origen, fase, h] = (sumar_totals(punts), conjunta["prediccio_eur"], conjunta["real_eur"],
                                         conjunta["abast_comparable"])

    assert any(not abast and punt_ is not None and real is not None
               for punt_, _, real, abast in reconstruits.values())
    for fila in contrast.query("model == @COMPOSICIO_OPERATIVA").itertuples():
        casos = []
        for origen, fase, h in reconstruits:
            if h == 1 and fase == fila.fase:
                mesos = [reconstruits.get((origen, fase, pas)) for pas in range(1, fila.horitzo + 1)]
                if all(mes is not None for mes in mesos):
                    punts, base, reals, abast = zip(*mesos)
                    casos.append((sumar_totals(punts), sumar_totals(base), sumar_totals(reals), all(abast)))
        avaluats = [(p, b, r) for p, b, r, abast in casos if abast and p is not None and r is not None]
        aparellats = [(p - r, b - r) for p, b, r in avaluats if b is not None]
        assert fila.n_casos == len(casos)
        assert fila.n_prediccions == sum(p is not None for p, _, _, _ in casos)
        assert fila.n_reals == sum(r is not None for _, _, r, _ in casos)
        assert fila.n_avaluats == len(avaluats)
        assert fila.n_aparellats == len(aparellats)
        if aparellats:
            errors, base = zip(*aparellats)
            assert float(fila.mae_aparellat_eur) == pytest.approx(float(mean(map(abs, errors))))
            assert float(fila.mae_referencia_eur) == pytest.approx(float(mean(map(abs, base))))
            assert float(fila.biaix_aparellat_eur) == pytest.approx(float(mean(errors)))

    punts = operatiu[TAULA_OP01].query("gra == 'conjunt'").set_index("horitzo")
    fase = "validacio_temporal_inspeccionada"
    origen = punts.loc[1, "origen"]
    for h in range(1, 7):
        assert punts.loc[h, "prediccio_eur"] == reconstruits[origen, fase, h][0]
    h6 = operatiu[TAULA_OP02].query("gra == 'conjunt' and horitzo == 6").iloc[0]
    assert h6["prediccio_eur"] == sum(reconstruits[origen, fase, h][0] for h in range(1, 7))


def test_t27_cli_zip_unic_reproduible_i_sense_detall_privat(tmp_path):
    origen = tmp_path / "sintetic.csv"
    pd.DataFrame(mensual("2023-01", "2026-10", categoria="Altres", import_="7,1254")).to_csv(origen, index=False)
    args = ["--moviments", str(origen), "--data-captura", "2026-12-10", "--referencia", "2026-12-11",
            "--origen-operatiu", "2026-12-11", "--cobertura-des-de", "2023-01", "--cobertura-fins", "2026-10",
            "--cobertura-r1-des-de", "2023-01", "--cobertura-r1-fins", "2026-10", "--anonimitzar-categories"]
    primer = tmp_path / "emissio.zip"
    segon = tmp_path / "emissio-repetida.zip"
    main([*args, "--sortida", str(primer)])
    main([*args, "--sortida", str(segon)])
    assert primer.read_bytes() == segon.read_bytes()
    with ZipFile(primer) as zip_:
        assert set(zip_.namelist()) == {f"{nom}.csv" for nom in (TAULA_OP01, TAULA_OP02, TAULA_OP03, TAULA_P03)} | {
            "manifest.json"
        }
        manifest = json.loads(zip_.read("manifest.json"))
        assert manifest["tasca"] == "FIN-B06-T27"
        assert manifest["emissio_operativa"]["tall_nominal_r1"] == "2026-10"
        assert manifest["emissio_operativa"]["origen"] == "2026-12-11"
        assert manifest["emissio_operativa"]["politica"] == "R1"
        assert len(manifest["sha256_fonts"]["moviments"]) == 64
        assert b"7.1254" in zip_.read(f"{TAULA_OP01}.csv")
        assert b"Altres" not in zip_.read(f"{TAULA_OP01}.csv")
        export = b"".join(zip_.read(nom) for nom in zip_.namelist()).decode("utf-8-sig")
        assert "Concepte sintètic privat" not in export and str(origen) not in export
    with pytest.raises(SystemExit) as exc:
        main([*args, "--sortida", str(primer)])
    assert exc.value.code == 2 and primer.read_bytes() == segon.read_bytes()
