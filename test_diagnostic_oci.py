import argparse
from decimal import Decimal
import json
from zipfile import ZipFile

import pandas as pd
import pytest

from diagnostic_oci import TAULA_P01, TAULA_P02, TAULA_P03, TAULA_P04, avaluar, main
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


def avaluacio(files, evidencia=None, models_categories=None, *, amb_resum=False, **opcions):
    args = argparse.Namespace(**{
        "data_captura": "2026-12-10", "referencia": "2026-12-11", "snapshot_disponible_des_de": None,
        "cobertura_des_de": "2023-01", "cobertura_fins": "2026-10",
        "cobertura_r1_des_de": "2023-01", "cobertura_r1_fins": "2026-10",
        "excloure_mes": [], "excloure_mes_r1": [], "origen_des_de": "2025-01", "origen_fins": "2026-09",
        "signe_sortida": 1, "anonimitzar_categories": False, **opcions,
    })
    taules, resum = avaluar(pd.DataFrame(files), args, EMPREMTA, evidencia, models_categories)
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
