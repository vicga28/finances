"""Proves sintètiques de l'alineament, l'abast i l'emissió privada de Fixe."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO
import json
from zipfile import ZipFile

import pandas as pd
import pytest

from configuracio_obligacions import configurar_obligacions
from diagnostic_lloguer import main as emitir_lloguer
from diagnostic_previsio_fixe import _contrastar, _inventari, _llegir_moviments, _moviments_serveis, main
from diagnostic_previsio_operativa import main as emitir_serveis
from normalitzacio_moviments import preparar_moviments_economics
from previsio_fixe import compondre_fixe
from previsio_lloguer import predir_lloguer
from previsio_serveis import predir_serveis
from test_previsio_lloguer import cinc_quotes
from test_previsio_serveis import _movement, _movements


ORIGEN = "2025-02-01"


@pytest.fixture(scope="module")
def fonts():
    quotes = pd.DataFrame(cinc_quotes()).replace({"2027-01": "2025-01", "2027-02": "2025-02",
                                                  "2027-04": "2025-04"})
    return _movements(), quotes


@pytest.fixture(scope="module")
def resultats(fonts):
    registre, quotes = fonts
    config = configurar_obligacions(quotes, id_snapshot="sintetic", data_snapshot=ORIGEN)
    return predir_lloguer(registre, config, origen=ORIGEN), predir_serveis(registre, origen=ORIGEN)


def compondre(resultats, categories=("Lloguer", "Serveis"), verificat=True):
    return compondre_fixe(*resultats, categories_fixe=categories, inventari_verificat=verificat)


def test_alinea_i_suma_les_emissions_sense_modificar_les_sortides(resultats):
    lloguer, serveis = resultats
    detalls = (lloguer.mensual.copy(), serveis.mensual.copy(), serveis.intervals.copy())
    serveis_desordenats = replace(serveis, conjunt=serveis.conjunt.iloc[::-1])
    fixe = compondre((lloguer, serveis_desordenats))
    assert fixe.lloguer is lloguer
    assert fixe.serveis is serveis_desordenats
    assert list(fixe.mensual.mes_objectiu.astype(str)) == list(pd.period_range("2025-03", periods=12, freq="M").astype(str))
    assert fixe.mensual.estat.eq("complet").all()
    assert fixe.mensual.lloguer_eur.tolist() == lloguer.conjunt.import_eur.tolist()
    assert fixe.mensual.serveis_eur.tolist() == [Decimal(str(v)) for v in serveis.conjunt.prediccio_eur]
    assert fixe.mensual.import_eur.tolist() == [
        ll + Decimal(str(sv)) for ll, sv in zip(lloguer.conjunt.import_eur, serveis.conjunt.prediccio_eur)
    ]
    for finestra in fixe.acumulats.itertuples():
        assert finestra.import_eur == sum(fixe.mensual.import_eur.iloc[:finestra.horitzo])
        assert finestra.import_eur == finestra.lloguer_eur + finestra.serveis_eur
    for taula, original in zip((lloguer.mensual, serveis.mensual, serveis.intervals), detalls):
        pd.testing.assert_frame_equal(taula, original)


@pytest.mark.parametrize("camp,valor", [
    ("data_origen", pd.Timestamp("2025-02-02")),
    ("mes_objectiu", pd.Timestamp("2025-03-01")),
    ("horitzo_meses", 1),
])
def test_rebutja_files_desalineades(resultats, camp, valor):
    lloguer, serveis = resultats
    with pytest.raises(ValueError, match="Claus mensuals"):
        compondre((lloguer, replace(serveis, conjunt=serveis.conjunt.assign(**{camp: valor}))))


@pytest.mark.parametrize("camp,valor", [
    ("data_origen", "2025-02-02"), ("politica_completesa", "R0"), ("horitzo_meses", 6),
])
def test_rebutja_emissions_incompatibles(resultats, camp, valor):
    lloguer, serveis = resultats
    with pytest.raises(ValueError, match="Emissions incompatibles"):
        compondre((lloguer, replace(serveis, configuracio={**serveis.configuracio, camp: valor})))


def test_zero_absencia_i_subtotal_conegut(resultats):
    lloguer, serveis = resultats
    ll = lloguer.conjunt.copy()
    ll.loc[:3, ["import_eur", "subtotal_conegut_eur", "estat"]] = [
        [Decimal("0"), Decimal("0"), "zero_estructural"],
        [None, Decimal("3.01"), "parcial"],
        [None, None, "absent"],
        [Decimal("0"), Decimal("0"), "zero_estructural"],
    ]
    sv = serveis.conjunt.astype({"prediccio_eur": object, "import_parcial_conegut_eur": object})
    sv.loc[:3, ["prediccio_eur", "import_parcial_conegut_eur", "estat"]] = [
        [None, None, "absent"], [None, 4.12, "parcial"], [None, None, "absent"], [0, None, "complet"],
    ]
    fixe = compondre((replace(lloguer, conjunt=ll), replace(serveis, conjunt=sv)))
    assert fixe.mensual.estat.iloc[:4].tolist() == ["parcial", "parcial", "absent", "complet"]
    assert fixe.mensual.import_eur.iloc[:4].tolist() == [None, None, None, Decimal("0")]
    assert fixe.mensual.subtotal_conegut_eur.iloc[:4].tolist() == [Decimal("0"), Decimal("7.13"), None, Decimal("0")]
    assert fixe.mensual.estat_lloguer.iat[0] == "zero_estructural"
    assert fixe.acumulats.import_eur.isna().all()
    assert fixe.acumulats.subtotal_conegut_eur.iat[0] == Decimal("7.13")


def test_nova_categoria_i_inventari_sense_verificar(resultats):
    base = compondre(resultats)
    fixe = compondre(resultats, [" LLOGUER ", "Serveis", "Altres fixes", "altres fixes", ""])
    assert fixe.categories_no_cobertes == ("", "altres fixes")
    assert fixe.mensual.import_eur.isna().all()
    assert fixe.acumulats.import_eur.isna().all()
    pd.testing.assert_series_equal(fixe.mensual.subtotal_conegut_eur, base.mensual.subtotal_conegut_eur)
    no_verificat = compondre(resultats, verificat=False)
    assert no_verificat.mensual.estat_abast.eq("inventari_no_verificat").all()
    assert no_verificat.mensual.import_eur.isna().all()


def test_inventari_aplica_visibilitat_i_detecta_noves_categories(fonts):
    registre, quotes = fonts
    config = configurar_obligacions(quotes, id_snapshot="sintetic", data_snapshot=ORIGEN)
    nova = _movement("2025-01", "Quota", 13)
    registre = pd.DataFrame([
        {**nova, "Categoria": "visible", "data_disponibilitat": "2025-01-21"},
        {**nova, "Categoria": "tardana", "data_disponibilitat": "2025-02-02"},
        {**nova, "Categoria": "futura", "Mes": 3, "Dia": 40},
        {**nova, "Categoria": "impossible", "data_disponibilitat": "2025-01-02"},
    ])
    categories, verificat = _inventari(registre, config, date.fromisoformat(ORIGEN), date(2025, 3, 10), None)
    assert set(categories) == {"Lloguer", "visible"}
    assert verificat


def test_horitzo_curt_conserva_subtotals_de_finestres(fonts):
    registre, quotes = fonts
    config = configurar_obligacions(quotes, id_snapshot="sintetic", data_snapshot=ORIGEN)
    fixe = compondre((predir_lloguer(registre, config, origen=ORIGEN, horitzo=3),
                     predir_serveis(registre, origen=ORIGEN, horitzo=3)))
    assert fixe.acumulats.estat.tolist() == ["complet", "parcial", "parcial"]
    assert fixe.acumulats.mesos_projectats.tolist() == [3, 3, 3]
    assert fixe.acumulats.subtotal_conegut_eur.nunique() == 1


def test_cli_equivalencia_dialects_i_imports_positius(tmp_path, fonts):
    registre, quotes = fonts
    registre = pd.concat([registre, pd.DataFrame([
        {**_movement("2024-12", "EVO Banc", -42), "Categoria": "Lloguer"},
    ])], ignore_index=True)
    registre["Import"] = registre["Import"].where(registre["Import"].lt(0), registre["Import"] + 0.25)
    registre["data_disponibilitat"] = pd.to_datetime(registre[["Any", "Mes", "Dia"]].set_axis(
        ["year", "month", "day"], axis=1,
    )).dt.strftime("%Y-%m-%d")
    obligacions = tmp_path / "obligacions.csv"
    quotes.to_csv(obligacions, index=False)
    comuns = ["--origen", ORIGEN, "--horitzo", "12", "--obligacions", str(obligacions), "--data-snapshot", ORIGEN]
    original = tmp_path / "lloguer.csv"
    registre.rename(columns={"data_disponibilitat": "disponible_des_de"}).to_csv(
        original, index=False, sep=",", decimal=",",
    )
    lloguer_solitari = tmp_path / "lloguer.zip"
    emitir_lloguer(["--moviments", str(original), "--id-snapshot", "sintetic", "--mode", "estimacions",
                    "--sortida", str(lloguer_solitari), "--signe-sortida", "-1", *comuns])
    with ZipFile(lloguer_solitari) as arxiu:
        taules_lloguer = {nom: arxiu.read(nom) for nom in arxiu.namelist() if nom.startswith("LL-")}
    assert len(taules_lloguer) == 16

    referencia = None
    for index, (separador, decimal) in enumerate([(",", ","), (";", ","), (",", "."), (";", ".")]):
        font, sortida = tmp_path / f"data-{index}.csv", tmp_path / f"fixe-{index}.zip"
        registre.to_csv(font, index=False, sep=separador, decimal=decimal)
        main(["--moviments", str(font), "--sortida", str(sortida), "--signe-registre-lloguer", "-1", *comuns])
        with ZipFile(sortida) as arxiu:
            mensual = pd.read_csv(arxiu.open("OP-01_prediccions_servei.csv"))
            entrenament = mensual.groupby("servei")["n_observacions_entrenament_import"].max()
            assert len(entrenament) == 4 and entrenament.gt(0).all(), entrenament.to_dict()
            assert mensual.prediccio_eur.gt(0).sum() == 36
            assert mensual.tipus_prediccio.eq("zero_estructural").sum() == 12
            assert pd.read_csv(arxiu.open("FXP-01_mensual.csv")).estat.eq("complet").all()
            assert {nom: arxiu.read(nom) for nom in taules_lloguer} == taules_lloguer
            taules = {nom: arxiu.read(nom) for nom in arxiu.namelist() if nom.startswith(("OP-", "FXP-"))}
            if referencia is None:
                referencia = taules
            else:
                assert taules == referencia


@pytest.mark.parametrize("separador", [",", ";"])
def test_imports_conserven_original_signe_i_distingeixen_absents_d_invalids(separador):
    valids = ["-21,05", "+18.99", "0,00", "1000", " -10 "]
    absents = ["", "  "]
    invalids = ["1,234", "1.234", "1.234,56", "1,234.56", "1 234,56", "4e2", "NaN", "inf", "error"]
    originals = [*valids, *absents, *invalids]
    data = pd.DataFrame([_movement("2024-12", "Aigua", import_) for import_ in originals]).assign(
        disponible_des_de="2024-12-07",
    )
    registre = _llegir_moviments(data.to_csv(index=False, sep=separador).encode("utf-8-sig"))
    serveis = _moviments_serveis(registre)
    preparats = preparar_moviments_economics(serveis)
    camps = preparats.attrs["columnes_diagnostiques"]
    assert registre["Import"].tolist() == originals
    assert serveis["data_disponibilitat"].equals(registre["disponible_des_de"])
    assert serveis["Dia"].equals(registre["Dia"])
    assert preparats[camps["import"]].iloc[:len(valids)].tolist() == [-21.05, 18.99, 0, 1000, -10]
    assert preparats[camps["estat_import"]].tolist() == [
        *["valid"] * len(valids), *["absent"] * len(absents), *["invalid"] * len(invalids),
    ]
    assert preparats[camps["import"]].iloc[len(valids):].isna().all()


def test_cli_reprodueix_i_preserva_les_emissions_arxivades(tmp_path, fonts):
    registre, quotes = fonts
    registre_ll, registre_sv, obligacions, disponibilitat, ll, sv, conjunt = [
        tmp_path / nom for nom in ("data-coma.csv", "data-punt-i-coma.csv", "obligacions.csv", "data.json",
                                   "ll.zip", "sv.zip", "fixe.zip")
    ]
    registre.to_csv(registre_ll, index=False)
    registre.to_csv(registre_sv, index=False, sep=";")
    quotes.to_csv(obligacions, index=False)
    disponibilitat.write_text(json.dumps({"snapshot_data_captura": ORIGEN}))
    comuns = ["--origen", ORIGEN, "--horitzo", "3"]
    args_ll = ["--obligacions", str(obligacions), "--data-snapshot", ORIGEN]
    emitir_lloguer(["--moviments", str(registre_ll), "--id-snapshot", "sintetic", "--mode", "estimacions",
                    "--sortida", str(ll), *args_ll, *comuns])
    emitir_serveis(["predir", "--moviments", str(registre_sv), "--sortida", str(sv), *comuns])
    antigues = {cami: cami.read_bytes() for cami in (ll, sv)}
    args = ["--moviments", str(registre_sv), "--disponibilitat", str(disponibilitat), "--referencia-lloguer",
            str(ll), "--referencia-serveis", str(sv), *args_ll, *comuns]
    main([*args, "--sortida", str(conjunt)])
    with ZipFile(conjunt) as zip_fixe:
        manifest = json.loads(zip_fixe.read("manifest.json"))
        for categoria in ("lloguer", "serveis"):
            assert manifest["contrast"][categoria]["estat"] == "coincident"
        assert manifest["inventari_verificat"]
        contingut = pd.read_csv(zip_fixe.open("FXP-01_mensual.csv"))
        assert contingut.estat.eq("complet").all()
        assert not any("limit" in camp for camp in contingut)
        taules_ll = {nom[:-4]: pd.read_csv(BytesIO(zip_fixe.read(nom)), float_precision="round_trip")
                     for nom in ("LL-02_previsio_concepte.csv", "LL-03_totals_mensuals.csv")}
        taules_ll["LL-03_totals_mensuals"].loc[0, "import_eur"] += 1
        files, resum = _contrastar("lloguer", antigues[ll], taules_ll, date.fromisoformat(ORIGEN))
        assert resum["estat"] == "cal_revisio"
        assert [fila["diferencia_eur"] for fila in files if fila["estat"] == "diferencia_material"] == [Decimal("1")]
    main([*args, "--sortida", str(tmp_path / "repeticio.zip")])
    assert (tmp_path / "repeticio.zip").read_bytes() == conjunt.read_bytes()
    with pytest.raises(SystemExit) as error:
        main([*args, "--sortida", str(ll)])
    assert error.value.code == 2
    assert all(cami.read_bytes() == contingut for cami, contingut in antigues.items())

    nova = {**_movement("2025-01", "Quota", 13), "Categoria": "Altres fixes"}
    pd.concat([registre, pd.DataFrame([nova])], ignore_index=True).to_csv(registre_ll, index=False)
    nova_sortida = tmp_path / "nova-categoria.zip"
    main(["--moviments", str(registre_ll), "--sortida", str(nova_sortida), *args_ll, *comuns])
    with ZipFile(nova_sortida) as arxiu:
        mensual = pd.read_csv(arxiu.open("FXP-01_mensual.csv"))
        assert mensual.import_eur.isna().all() and mensual.subtotal_conegut_eur.notna().all()
        assert pd.read_csv(arxiu.open("FXP-03_categories_no_cobertes.csv")).categoria.tolist() == ["altres fixes"]

    disponibilitat.write_text(json.dumps({"snapshot_data_captura": "2024-12-30"}))
    amb_error = tmp_path / "impossible.zip"
    with pytest.raises(SystemExit) as error:
        main([*args, "--sortida", str(amb_error)])
    assert error.value.code == 2
    assert not amb_error.exists()

    disponibilitat.write_text(json.dumps({"snapshot_data_captura": ORIGEN}))
    with pytest.raises(SystemExit) as error:
        main([*args, "--sortida", str(amb_error), "--cobertura-des-de", "2024-01", "--cobertura-fins", "2025-02"])
    assert error.value.code == 2
    assert not amb_error.exists()
