"""Contracte sintètic de FIN-B06-T30 i regressions amb els tres motors."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import StringIO
import json
from zipfile import ZipFile

import pandas as pd
import pytest

from avaluacio_financera import PuntAvaluacio, avaluar_finances
from diagnostic_ingressos import main as emitir_ingressos
from diagnostic_oci import main as emitir_oci
from diagnostic_previsio_financera import TAULA_01, TAULA_03, TAULA_05, TAULA_07, main
from diagnostic_previsio_fixe import main as emitir_fixe
from previsio_financera import DIRECCIONS, Emissio, FontRegistre, comparar_fonts, compondre_finances
from previsio_ingressos import HIBRID, SELECCIO_INICIAL
from test_diagnostic_ingressos import mensual as nomines, moviment
from test_previsio_lloguer import cinc_quotes
from test_previsio_serveis import _movements


ORIGEN = date(2025, 2, 1)


def registre(files, **opcions):
    contingut = pd.DataFrame(files).to_csv(index=False, **opcions).encode("utf-8-sig")
    return FontRegistre.des_de_csv(contingut, captura=ORIGEN)


def emissions(font):
    mesos = pd.period_range("2025-03", periods=12, freq="M")
    comuns = dict(origen=ORIGEN, mes_objectiu=mesos, horitzo=range(1, 13))
    ll, sv, oci = Decimal("1.11"), Decimal("2.22"), Decimal("-0.05")
    ingressos = Decimal("100.000000000000000000000000000000001")
    fixa = pd.DataFrame(dict(comuns, moneda="EUR", politica="R1", convencio_signe="sortides_positives",
                            lloguer_eur=ll, lloguer_conegut_eur=ll, serveis_eur=sv, serveis_conegut_eur=sv,
                            import_eur=ll + sv, subtotal_conegut_eur=ll + sv))
    taules = (fixa, *[pd.DataFrame(dict(comuns, tall_nominal_r1="2024-12", prediccio_eur=v, subtotal_conegut_eur=v))
                      for v in (oci, ingressos)])
    return [Emissio(m, font, ORIGEN, t, s) for (m, s), t in zip(DIRECCIONS.items(), taules)]


def test_composicio_signes_decimals_i_estalvi():
    files = [moviment("2024-12"), moviment("2024-12", Tipus="Estalvi", categoria="Trasllat intern")]
    font = registre(files)
    individual = emissions(font)
    conjunta = compondre_finances(*individual)
    assert conjunta.mensual.estat.eq("complet").all()
    assert conjunta.mensual.despeses_eur.iat[0] == Decimal("3.28")
    assert conjunta.mensual.balanc_eur.iat[0] == Decimal("96.720000000000000000000000000000001")
    assert conjunta.mensual.balanc_acumulat_eur.iat[11] == Decimal("1160.640000000000000000000000000000012")
    assert conjunta.acumulats.capacitat_estalvi_estimada_eur.tolist() == conjunta.acumulats.balanc_eur.tolist()
    assert conjunta.acumulats.horitzo.tolist() == [3, 6, 12]
    assert conjunta.abast.estat.tolist() == ["transferencia_propia_exclosa"]
    assert font.registre.Tipus.tolist() == ["Income", "Estalvi"]
    baix = individual[2].mensual.assign(prediccio_eur=Decimal("1"), subtotal_conegut_eur=Decimal("1"))
    negativa = compondre_finances(*individual[:2], replace(individual[2], mensual=baix)).mensual
    assert negativa.balanc_eur.iat[0] == Decimal("-2.28")
    assert negativa.capacitat_estalvi_estimada_eur.iat[0] == negativa.taxa_estalvi.iat[0] == 0


def test_una_absencia_no_es_zero_i_conserva_subtotals():
    fixa, oci, inc = emissions(registre([moviment("2024-12")]))
    oci.mensual.loc[0, ["prediccio_eur", "subtotal_conegut_eur"]] = None
    csv = pd.read_csv(StringIO(oci.mensual.to_csv(index=False)), dtype=str, keep_default_na=False)
    oci = replace(oci, mensual=csv)
    resultat = compondre_finances(fixa, oci, inc)
    assert resultat.mensual.estat.tolist() == ["parcial", *(["complet"] * 11)]
    assert resultat.mensual.despeses_eur.iat[0] is None
    assert resultat.mensual.despeses_conegut_eur.iat[0] == Decimal("3.33")
    assert resultat.mensual.balanc_acumulat_eur.isna().all()
    assert resultat.acumulats.despeses_eur.isna().all()
    assert resultat.acumulats.despeses_conegut_eur.iat[0] == Decimal("9.89")


def test_categories_i_tipus_desconeguts_bloquegen_totals():
    files = [moviment("2024-12", Tipus="Nou"), moviment("2025-01", Tipus="Oci", categoria="Nova"),
             moviment("2025-02", Tipus="Postorigen")]
    contingut = pd.DataFrame(files).to_csv(index=False).encode()
    font = FontRegistre.des_de_csv(contingut, captura="2025-02-20")
    conjunt = compondre_finances(*emissions(font))
    assert set(conjunt.abast.estat) == {"categoria_no_coberta", "tipus_no_cobert"}
    assert "postorigen" not in conjunt.abast.tipus.tolist()
    assert conjunt.mensual.oci_eur.isna().all() and conjunt.mensual.balanc_eur.isna().all()
    assert conjunt.mensual.oci_conegut_eur.iat[0] == Decimal("-0.05")
    with pytest.raises(ValueError):
        FontRegistre.des_de_csv(pd.DataFrame(files).assign(Moneda="USD").to_csv(index=False).encode(), captura=ORIGEN)


def test_empremta_semantica_i_multiplicitat_temporal():
    primera = moviment("2024-12", "8.12345", disponible_des_de="2024-12-11")
    a = registre([primera, primera, moviment("2024-10")])
    segona = {**primera, "Import": "8,123450", "disponible_des_de": "2024-12-11"}
    files = [moviment("2024-10"), segona, segona]
    b = registre(files, sep=";")
    assert comparar_fonts(a.sha256, a.sha256)["estat"] == "identitat_binaria"
    assert comparar_fonts(a.sha256, b.sha256)["estat"] == "no_verificable"
    assert comparar_fonts(a.sha256, b.sha256, font_a=a, font_b=b)["estat"] == "equivalencia_semantica_acreditada"
    diferent = registre(files[:-1], sep=";")
    resultat = comparar_fonts(a.sha256, diferent.sha256, font_a=a, font_b=diferent)
    assert resultat["estat"] == "fonts_diferents" and resultat["files_nomes_a"] == 1
    canvi = registre([*files[:-1], {**segona, "disponible_des_de": "2024-12-12"}], sep=";")
    assert comparar_fonts(a.sha256, canvi.sha256, font_a=a, font_b=canvi)["estat"] == "fonts_diferents"
    fixe, oci, inc = emissions(a)
    resultat = compondre_finances(fixe, replace(oci, font=b), inc)
    assert resultat.compatibilitat["oci"]["estat"] == "equivalencia_semantica_acreditada"
    with pytest.raises(ValueError, match="Fonts del registre"):
        compondre_finances(fixe, oci, replace(inc, font=canvi))


@pytest.mark.parametrize("camp,valor", [("origen", date(2025, 2, 2)), ("politica", "R0"), ("moneda", "USD"),
                                        ("convencio_signe", "sortides_negatives")])
def test_rebutja_incompatibilitat_de_contracte(camp, valor):
    fixe, oci, inc = emissions(registre([moviment("2024-12")]))
    with pytest.raises(ValueError, match="incompatibles"):
        compondre_finances(fixe, replace(oci, **{camp: valor}), inc)


def test_rebutja_tall_i_mes_no_corresponents():
    fixe, oci, inc = emissions(registre([moviment("2024-12")]))
    with pytest.raises(ValueError, match="Tall R1"):
        compondre_finances(fixe, replace(oci, mensual=oci.mensual.assign(tall_nominal_r1="2025-01")), inc)
    with pytest.raises(ValueError, match="Claus mensuals"):
        compondre_finances(fixe, replace(oci, mensual=oci.mensual.assign(mes_objectiu="2025-03")), inc)


def test_avaluacio_aparellada_biaix_i_finestres_separades():
    referencia = date(2026, 12, 1)

    def mostra(p, r, niv="acreditada"):
        return [
            PuntAvaluacio(date(2026, 4, 1), pd.Period(f"2026-{mes:02}"), pd.Period("2026-02"),
                          referencia, p, r, True, niv) for mes in range(5, 11)
        ]

    inc, fixe, oci = mostra(100, 91), mostra(60, 53), mostra(20, 15, "proxy_R1")
    detall, resum = avaluar_finances(ingressos=inc, fixe=fixe[:-1], oci=oci, referencia=referencia)
    assert detall.balanc_error_eur.iloc[:5].tolist() == [Decimal("-3")] * 5
    assert detall.balanc_error_eur.iat[5] is None
    assert detall.query("finestra == 'acumulada' and horitzo == 3").balanc_error_eur.item() == -9
    assert pd.isna(detall.query("finestra == 'acumulada' and horitzo == 6").balanc_error_eur.item())
    grup = resum.query("serie == 'balanc' and disponibilitat == 'proxy_R1' and horitzo == 1").iloc[0]
    assert grup.mae_eur == 3 and grup.biaix_eur == -3 and grup.puntuables == 1
    assert resum.query("serie == 'balanc' and disponibilitat == 'acreditada'").puntuables.sum() == 0
    assert set(detall.fase) == {"validacio_temporal_inspeccionada"}
    buit, mesures_buides = avaluar_finances(referencia=referencia)
    assert buit.empty and "balanc_error_eur" in buit
    assert mesures_buides.empty and "puntuables" in mesures_buides
    with pytest.raises(ValueError, match="Clau o política"):
        avaluar_finances(ingressos=[replace(inc[0], tall=pd.Period("2026-03"))], referencia=referencia)


def _convertir_arxiu_ingressos(entrada, sortida):
    # La fixture passa per l'exportador real, amb les metadades de versió de T29.2.
    with ZipFile(entrada) as src, ZipFile(sortida, "w") as dst:
        for nom in src.namelist():
            dades = src.read(nom)
            if nom == "manifest.json":
                dades = json.dumps({**json.loads(dades), "tasca": "FIN-B06-T29.2", "versio_export": 2})
            dst.writestr(nom, dades)


def test_zip_compara_motors_i_reemet_ingressos_sense_filtracio(tmp_path):
    data = _movements().to_dict("records") + nomines("2023-07", "2025-01")
    data += [moviment("2024-05", "80"), moviment("2024-11", "83", naturalesa="devolucio"),
             moviment("2024-12", "9", Tipus="Estalvi")]
    data += [moviment(m, "30.25", Tipus="Oci", categoria="Compres")
             for m in pd.period_range("2023-07", "2025-01")]
    data += [moviment("2023-10", "15", Tipus="Oci", categoria="Transferencies"),
             moviment("2024-12", "90", Tipus="Oci", categoria="Transferencies", naturalesa="moviment_diners")]
    moviments, moviments_t24, quotes = (tmp_path / nom for nom in ("data.csv", "fixe.csv", "quotes.csv"))
    registre = pd.DataFrame(data).fillna("")
    registre.to_csv(moviments, index=False)
    registre.to_csv(moviments_t24, index=False, sep=";")
    pd.DataFrame(cinc_quotes()).replace({"2027-01": "2025-01", "2027-02": "2025-02",
                                       "2027-04": "2025-04"}).to_csv(quotes, index=False)
    fixe, oci, inc, nou_inc, conjunt = (tmp_path / f"{m}.zip" for m in ("t24", "t27", "t29", "inc", "t30"))
    emitir_fixe(["--moviments", str(moviments_t24), "--obligacions", str(quotes), "--origen", str(ORIGEN),
                 "--data-snapshot", str(ORIGEN), "--sortida", str(fixe),
                 "--cobertura-des-de", "2023-07", "--cobertura-fins", "2024-12"])
    base = ["--moviments", str(moviments), "--data-captura", str(ORIGEN), "--referencia", str(ORIGEN),
            "--cobertura-des-de", "2023-07", "--cobertura-fins", "2024-12",
            "--cobertura-r1-des-de", "2023-07", "--cobertura-r1-fins", "2024-12",
            "--origen-des-de", "2024-10", "--origen-fins", "2024-11"]
    emitir_oci([*base, "--origen-operatiu", str(ORIGEN), "--sortida", str(oci)])
    emitir_ingressos([*base, "--origen", str(ORIGEN), "--model-nomina", SELECCIO_INICIAL, "--sortida", str(nou_inc)])
    _convertir_arxiu_ingressos(nou_inc, inc)
    ordre = ["--t24", str(fixe), "--t27", str(oci), "--t29", str(inc), "--moviments", str(moviments),
             "--moviments-t24", str(moviments_t24), "--obligacions", str(quotes)]
    main([*ordre, "--sortida", str(conjunt)])
    with ZipFile(conjunt) as export:
        manifest = json.loads(export.read("manifest.json"))
        mensual = pd.read_csv(export.open(f"{TAULA_01}.csv"), dtype=str)
        cobertura = pd.read_csv(export.open(f"{TAULA_03}.csv"))
        inc = pd.read_csv(export.open(f"{TAULA_07}.csv"), dtype=str)
        detall = pd.read_csv(export.open(f"{TAULA_05}.csv"))
        assert manifest["model_nomina"] == HIBRID and manifest["mesos_complets"] == 12
        assert manifest["referencies"]["fixe"]["estat"] == "equivalencia_semantica_acreditada"
        assert manifest["referencies"]["oci"]["estat"] == "identitat_binaria"
        assert [x["files_import_diferent"] for x in manifest["compatibilitat_arxius"]][:2] == [0, 0]
        assert manifest["compatibilitat_arxius"][2]["files_import_diferent"] > 0
        assert cobertura.moviment_diners_observat_12_eur.dropna().tolist() == [90.0]
        assert cobertura.devolucio_observat_eur.dropna().tolist() == [83.0]
        assert inc.query("mes_objectiu == '2025-05'").mes_referencia_provisional.item() == "2024-05"
        assert detall.balanc_error_eur.isna().all() and set(detall.ingressos_disponibilitat) == {"proxy_R1"}
        assert detall.ingressos_real_eur.isna().any()
        # A l'origen d'octubre encara són invisibles la nòmina i la devolució de novembre.
        assert detall.query("origen == '2024-10-01' and mes_final == '2024-11'").ingressos_prediccio_eur.item() == 100
        for fila in mensual.itertuples():
            assert Decimal(fila.balanc_eur) == Decimal(fila.ingressos_eur) - Decimal(fila.despeses_eur)
        assert len(export.namelist()) == 8
        assert not any(b"Font sint" in export.read(nom) for nom in export.namelist())
    with pytest.raises(SystemExit, match="2"):
        main([*ordre, "--sortida", str(conjunt)])
    sense_copia = tmp_path / "sense-copia.zip"
    i = ordre.index("--moviments-t24")
    main([*ordre[:i], *ordre[i + 2:], "--sortida", str(sense_copia)])
    with ZipFile(sense_copia) as export:
        manifest = json.loads(export.read("manifest.json"))
        assert manifest["referencies"]["fixe"]["estat"] == "no_verificable"
        assert manifest["compatibilitat_arxius"][0]["aptitud_contrast"] == "comparacio_descriptiva"
        assert manifest["cobertura_i_exclusions"]["fixe"]["rang_aplicat"] == [None, None]
