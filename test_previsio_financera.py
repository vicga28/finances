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
from avaluacio_fixe_financer import CoberturaRetrospectivaFixe, _punts_lloguer, reconstruir_fixe
from conciliacio_lloguer import normalitzar_lloguer
from diagnostic_ingressos import main as emitir_ingressos
from diagnostic_incertesa_financera import ORIGINALS, TAULA_09, TAULA_15, main as emitir_incertesa
from diagnostic_oci import main as emitir_oci
from diagnostic_pressupostos import TAULES as TAULES_T33, main as emitir_pressupostos
from diagnostic_previsio_financera import TAULA_01, TAULA_02, TAULA_03, TAULA_04, TAULA_05, TAULA_07, TAULA_08, main
from diagnostic_previsio_fixe import main as emitir_fixe
from previsio_financera import DIRECCIONS, Emissio, FontRegistre, comparar_fonts, compondre_finances
from previsio_ingressos import HIBRID, SELECCIO_INICIAL
from previsio_serveis import BASELINES_SERVEIS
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


def test_avaluacio_usa_la_interseccio_i_compta_finestres_disjuntes():
    referencia = date(2026, 2, 1)
    fonts = {c: [] for c in ("ingressos", "lloguer", "serveis", "oci")}
    for base in pd.period_range("2025-01", "2025-05", freq="M"):
        for h in range(1, 4):
            for nom, (punt, real) in zip(fonts, ((90, 100), (40, 35), (7, 9), (15, 20))):
                compatible = nom != "serveis" or base != pd.Period("2025-02", freq="M")
                fonts[nom].append(PuntAvaluacio(base.start_time.date(), base + h, base - 2, referencia,
                                               punt, real, True, "proxy_R1" if nom == "lloguer" else "acreditada",
                                               compatible))
    detall, resum = avaluar_finances(**fonts, referencia=referencia)
    acumulats = detall.query("finestra == 'acumulada'")
    assert acumulats.fixe_error_eur.dropna().tolist() == [Decimal(9)] * 4
    assert acumulats.despeses_error_eur.dropna().tolist() == [Decimal(-6)] * 4
    assert acumulats.balanc_error_eur.dropna().tolist() == [Decimal(-24)] * 4
    balanc = resum.query("finestra == 'acumulada' and serie == 'balanc' and disponibilitat == 'proxy_R1' and horitzo == 3").iloc[0]
    assert (balanc.puntuables, balanc.mesos_objectiu_diferents, balanc.finestres_disjuntes) == (4, 7, 2)
    ingressos = resum.query("finestra == 'acumulada' and serie == 'ingressos' and disponibilitat == 'proxy_R1' and horitzo == 3").iloc[0]
    assert (ingressos.puntuables, ingressos.aparellats_amb_balanc, ingressos.mae_aparellat_eur) == (0, 4, 30)


def test_proxy_lloguer_detecta_quota_nova_i_canvi_sostingut_sota_r1():
    mesos = pd.period_range("2024-01", "2024-07", freq="M")
    dades = [moviment(m, "40" if m.month < 5 else "55", concepte="Quota A", categoria="Lloguer", Tipus="Fixe")
             for m in mesos]
    dades += [moviment(m, "6", concepte="Quota B", categoria="Lloguer", Tipus="Fixe") for m in mesos[-3:]]
    despres = pd.Period("2024-10", freq="M")

    def reconstruir(tall, cobertura):
        origen = (tall + 2).start_time.date()
        files = normalitzar_lloguer(pd.DataFrame(dades), origen, tall, None, set(), 1)
        return _punts_lloguer(files, tall, cobertura, 1, [despres])

    abans, _, _ = reconstruir(mesos[3], set(mesos))
    parcial, _, _ = reconstruir(mesos[4], set(mesos))
    actual, estat, suport = reconstruir(mesos[-1], set(mesos))
    buit, _, _ = reconstruir(mesos[-1], set(mesos) - {mesos[-2]})
    assert abans[despres] == 40 and parcial[despres] is None
    assert actual[despres] == 61 and estat == "cadencia_inferida" and suport["conceptes_amb_cadencia"] == 2
    assert buit[despres] is None


def test_nova_cobertura_no_avanca_la_disponibilitat_de_files_lloguer(monkeypatch):
    mesos = pd.period_range("2024-01", "2024-08", freq="M")
    dades = [moviment(m, "40", concepte="Quota A", categoria="Lloguer", Tipus="Fixe",
                     disponible_des_de=f"{m}-12") for m in mesos]
    dades += [moviment("2024-06", "10", concepte="Nova quota", categoria="Lloguer", Tipus="Fixe",
                       disponible_des_de="2024-09-10")]
    font = FontRegistre.des_de_csv(pd.DataFrame(dades).to_csv(index=False).encode(), captura="2024-12-01")
    referencia, primer, segon = date(2024, 12, 1), date(2024, 9, 1), date(2024, 10, 1)
    octubre, novembre = map(pd.Period, ("2024-10", "2024-11"))
    cobertura = CoberturaRetrospectivaFixe((mesos[0], novembre), (pd.Period("2023-07"), novembre))
    arxivats = {primer: {octubre: (None, None, "absent")}, segon: {novembre: (None, None, "absent")}}
    monkeypatch.setattr("avaluacio_fixe_financer.predir_serveis", lambda *a, **k: pytest.fail("Cal reutilitzar Serveis"))
    lloguer, _, traca = reconstruir_fixe(font, {(primer, octubre), (segon, novembre)}, referencia,
                                         rang_lloguer=(None, None), opcions=dict(signe_registre_lloguer=1,
                                         mesos_exclosos=[], complet=None, correccions=()), cobertura=cobertura,
                                         arxivats=arxivats, alias=lambda _: "CON-sintetic",
                                         config_serveis=dict(models=BASELINES_SERVEIS, politica_completesa="R1"))
    assert [p.prediccio for p in lloguer] == [40, None]
    assert [p.real for p in lloguer] == [0, None]
    assert {p.disponibilitat for p in lloguer} == {"proxy_R1"}
    assert traca.query("serie == 'lloguer'").bloquejos_lloguer.tolist() == [
        "", "CON-sintetic:menys_de_tres_rebuts:1:2024-06",
    ]


def _convertir_arxiu_ingressos(entrada, sortida):
    # La fixture passa per l'exportador real, amb les metadades de versió de T29.2.
    with ZipFile(entrada) as src, ZipFile(sortida, "w") as dst:
        for nom in src.namelist():
            dades = src.read(nom)
            if nom == "manifest.json":
                dades = json.dumps({**json.loads(dades), "tasca": "FIN-B06-T29.2", "versio_export": 2})
            dst.writestr(nom, dades)


def test_zip_compara_motors_i_reemet_ingressos_sense_filtracio(tmp_path, monkeypatch, capsys):
    data = _movements().to_dict("records") + nomines("2023-07", "2025-01")
    data += [moviment("2024-05", "80"), moviment("2024-11", "83", naturalesa="devolucio"),
             moviment("2024-12", "9", Tipus="Estalvi")]
    data += [moviment(m, "30.25", Tipus="Oci", categoria="Compres")
             for m in pd.period_range("2023-07", "2025-01", freq="M")]
    data += [moviment("2023-10", "15", Tipus="Oci", categoria="Transferencies"),
             moviment("2024-12", "90", Tipus="Oci", categoria="Transferencies", naturalesa="moviment_diners")]
    data += [moviment(m, "40", Tipus="Fixe", categoria="Lloguer", concepte="Quota de prova")
             for m in pd.period_range("2023-07", "2025-01", freq="M")]
    data += [moviment("2024-08", "72")]
    moviments, moviments_t24, quotes = (tmp_path / nom for nom in ("data.csv", "fixe.csv", "quotes.csv"))
    registre = pd.DataFrame(data).fillna("")
    registre.to_csv(moviments, index=False)
    registre.to_csv(moviments_t24, index=False, sep=";")
    pd.DataFrame(cinc_quotes()).replace({"2027-01": "2025-01", "2027-02": "2025-02",
                                       "2027-04": "2025-04"}).to_csv(quotes, index=False)
    disponibilitat = tmp_path / "disponibilitat.json"
    disponibilitat.write_text("{}")
    fixe, oci, inc, nou_inc, conjunt = (tmp_path / f"{m}.zip" for m in ("t24", "t27", "t29", "inc", "t30"))
    emitir_fixe(["--moviments", str(moviments_t24), "--obligacions", str(quotes), "--origen", str(ORIGEN),
                 "--data-snapshot", str(ORIGEN), "--sortida", str(fixe),
                 "--disponibilitat", str(disponibilitat)])
    base = ["--moviments", str(moviments), "--data-captura", str(ORIGEN), "--referencia", str(ORIGEN),
            "--cobertura-des-de", "2023-07", "--cobertura-fins", "2024-12",
            "--cobertura-r1-des-de", "2023-07", "--cobertura-r1-fins", "2024-12",
            "--origen-des-de", "2024-10", "--origen-fins", "2024-11"]
    emitir_oci([*base, "--origen-operatiu", str(ORIGEN), "--sortida", str(oci)])
    emitir_ingressos([*base, "--origen", str(ORIGEN), "--model-nomina", SELECCIO_INICIAL, "--sortida", str(nou_inc)])
    _convertir_arxiu_ingressos(nou_inc, inc)
    ordre = ["--t24", str(fixe), "--t27", str(oci), "--t29", str(inc), "--moviments", str(moviments),
             "--moviments-t24", str(moviments_t24), "--obligacions", str(quotes), "--disponibilitat", str(disponibilitat)]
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
    calendari = tmp_path / "calendari.json"
    calendari.write_text(json.dumps({"calendaris": [{"disponible_des_de": str(ORIGEN), "vigent_des_de": "2025-03",
                                                     "mesos_addicionals": [8]}]}))
    original = conjunt.read_bytes()
    t31 = tmp_path / "t31.zip"
    main([*ordre, "--t30", str(conjunt), "--calendari-retributiu", str(calendari), "--sortida", str(t31)])
    assert conjunt.read_bytes() == original
    with ZipFile(t31) as export:
        meta = json.loads(export.read("manifest.json"))
        actual = pd.read_csv(export.open(f"{TAULA_01}.csv"), dtype=str)
        acumulats = pd.read_csv(export.open(f"{TAULA_02}.csv"), dtype=str)
        contrast = pd.read_csv(export.open(f"{TAULA_04}.csv"))
        detall_t31 = pd.read_csv(export.open(f"{TAULA_05}.csv"))
        traca = pd.read_csv(export.open(f"{TAULA_08}.csv"))
        assert meta["tasca"] == "FIN-B06-T31" and meta["avaluacio"]["balanc_puntuables_acreditats"] == 0
        assert actual.query("mes_objectiu == '2025-05'").ingressos_eur.map(Decimal).item() == 100
        assert actual.query("mes_objectiu == '2025-08'").ingressos_eur.map(Decimal).item() == 172
        sense_extra = contrast.query("ambit == 'calendari_confirmat' and mes_objectiu == '2025-05'")
        assert sense_extra.estat.eq("sense_addicional").all() and sense_extra.import_arxivat_eur.sum() == 80
        assert len(sense_extra) == 2 and sense_extra.import_nou_eur.eq(0).all()
        for camp in ("fixe_eur", "oci_eur", "despeses_eur"):
            pd.testing.assert_series_equal(actual[camp], mensual[camp])
        for fila in acumulats.itertuples():
            assert Decimal(fila.balanc_eur) == sum(map(Decimal, actual.balanc_eur.iloc[:int(fila.horitzo)]))
        camps = [c for c in detall.columns if c.startswith(("ingressos_", "oci_"))]
        pd.testing.assert_frame_equal(detall[camps], detall_t31[camps])
        assert detall_t31.balanc_error_eur.isna().all()
        assert traca.real_eur.isna().all() and traca.query("serie == 'lloguer'").prediccio_eur.isna().all()
        assert traca.query("serie == 'lloguer'").metode.eq("cadencia_observable_R1").all()
        assert set(traca.serie) == {"lloguer", "serveis"}
        assert not any(b"Quota de prova" in export.read(nom) for nom in export.namelist())
    abans_t312 = t31.read_bytes()
    t312 = tmp_path / "t312.zip"
    opcions_t312 = ["--t31", str(t31), "--moviments", str(moviments), "--disponibilitat", str(disponibilitat),
                    "--cobertura-fixada-el", "2025-02-02"]

    def no_recalcular(*args, **kwargs):
        pytest.fail("Els punts arxivats o l'absència demostrable eviten tornar a executar Serveis")

    with monkeypatch.context() as context:
        context.setattr("avaluacio_fixe_financer.predir_serveis", no_recalcular)
        main([*opcions_t312, "--cobertura-fixe-comuna", "--sortida", str(t312)])
        sense_suport = tmp_path / "sense-r1.zip"
        main([*opcions_t312, "--cobertura-fixe-reals", "2024-11", "2024-11", "--excloure-fixe-real", "2024-11",
              "--cobertura-fixe-r1", "2024-12", "2024-12", "--sortida", str(sense_suport)])
    assert t31.read_bytes() == abans_t312
    with ZipFile(t31) as vell, ZipFile(t312) as export:
        meta = json.loads(export.read("manifest.json"))
        assert meta["tasca"] == "FIN-B06-T31.2" and meta["avaluacio"]["balanc_puntuables_proxy_R1"] > 0
        assert meta["cobertura_retrospectiva_fixe"]["declarada_el"] == "2025-02-02"
        for nom in (TAULA_01, TAULA_02, TAULA_03, TAULA_04, TAULA_07):
            assert vell.read(f"{nom}.csv") == export.read(f"{nom}.csv")
        cobertura_nova = pd.read_csv(export.open(f"{TAULA_08}.csv"))
        detall_nou = pd.read_csv(export.open(f"{TAULA_05}.csv"))
        serveis = cobertura_nova.query("serie == 'serveis'")
        assert serveis.font_punt.eq("arxiu_T31").all() and serveis.disponibilitat.eq("proxy_R1").all()
        pd.testing.assert_series_equal(serveis.prediccio_eur, traca.query("serie == 'serveis'").prediccio_eur)
        pd.testing.assert_frame_equal(detall_t31[camps], detall_nou[camps])
        assert len(traca) == len(cobertura_nova)
    with ZipFile(sense_suport) as export:
        limitat = pd.read_csv(export.open(f"{TAULA_08}.csv"))
        assert len(limitat) == len(traca) and limitat.real_eur.isna().all() and limitat.prediccio_eur.isna().all()
        assert limitat.query("serie == 'serveis'").estat_punt.eq("historial_r1_sense_cobertura").all()
    t32 = tmp_path / "T32-incertesa-financera.zip"
    abans_t32 = t312.read_bytes()
    ordre_t32 = ["--t312", str(t312), "--moviments", str(moviments), "--sortida", str(t32)]
    with monkeypatch.context() as context:
        context.setattr("avaluacio_fixe_financer.predir_serveis", no_recalcular)
        context.setattr("avaluacio_fixe_financer._punts_lloguer", no_recalcular)
        emitir_incertesa(ordre_t32)
    with ZipFile(t32) as export, ZipFile(t312) as origen:
        meta = json.loads(export.read("manifest.json"))
        assert meta["tasca"] == "FIN-B06-T32" and len(export.namelist()) == 16
        assert all(export.read(f"{nom}.csv") == origen.read(f"{nom}.csv") for nom in ORIGINALS)
        alternativa = pd.read_csv(export.open(f"{TAULA_09}.csv"))
        assert set(alternativa.prediccio_eur.dropna()) == {40}
        assert alternativa.real_eur.notna().any()
        incertesa = pd.read_csv(export.open(f"{TAULA_15}.csv"), dtype=str, keep_default_na=False)
        assert len(incertesa) == 210 and incertesa.nivell_nominal_pct.eq("").all()
        for finestra, nom in (("mensual", TAULA_01), ("acumulada", TAULA_02)):
            punts = pd.read_csv(origen.open(f"{nom}.csv"), dtype=str, keep_default_na=False).set_index("horitzo")
            for fila in incertesa.loc[incertesa.finestra == finestra].itertuples():
                assert fila.prediccio_puntual_eur == punts.loc[fila.horitzo, f"{fila.serie}_eur"]
    assert t312.read_bytes() == abans_t32
    abans_t33 = {cami: cami.read_bytes() for cami in (t32, oci, moviments)}
    limits = tmp_path / "limits.csv"
    limits.write_text("Categoria,Limit\nCompres,20.125\nTransferencies,\nLloguer,2\n", encoding="utf-8")
    t33 = tmp_path / "T33-pressupostos.zip"
    ordre_t33 = ["--t32", str(t32), "--t27", str(oci), "--moviments", str(moviments), "--limits", str(limits),
                 "--decimal-limits", "."]
    with monkeypatch.context() as context:
        for motor in ("predir_oci", "predir_fixe", "predir_finances"):
            context.setattr(f"previsio_financera.{motor}", no_recalcular)
        emitir_pressupostos([*ordre_t33, "--sortida", str(t33), "--objectiu-eur", "1",
                             "--objectiu-finestra", "acumulada", "--objectiu-horitzo", "3"])
    assert all(cami.read_bytes() == bytes_abans for cami, bytes_abans in abans_t33.items())
    with ZipFile(t33) as export, ZipFile(t32) as font:
        assert set(export.namelist()) == {"manifest.json", *(f"{nom}.csv" for nom in TAULES_T33)}
        manifest_t33 = json.loads(export.read("manifest.json"))
        manifest_t32 = json.loads(font.read("manifest.json"))
        assert manifest_t33["sha256_csv_T312_verificats"] == manifest_t32["sha256_csv_T312"]
        taules = {camp: pd.read_csv(export.open(f"{nom}.csv"), dtype=str, keep_default_na=False)
                  for nom, camp in TAULES_T33.items()}
        projeccio = taules["projeccio"]
        base_t32 = pd.read_csv(font.open(f"{TAULA_01}.csv"), dtype=str, keep_default_na=False)
        for camp in ("ingressos", "fixe", "oci", "despeses", "balanc"):
            assert projeccio.query("finestra == 'mensual'")[f"{camp}_base_eur"].map(Decimal).tolist() == (
                base_t32[f"{camp}_eur"].map(Decimal).tolist())
        assert set(taules["aptitud"].estat_limit) == {"valid", "absent", "no_aplicable"}
        assert set(projeccio.abast_pressupost) == {"oci_parcial"}
        assert set(projeccio.query("finestra == 'mensual'").diferencia_despeses_eur.map(Decimal)) == {Decimal("-10.125")}
        assert set(taules["retrospectiu"].tipus_contrast) == {"descriptiu_pressupost_actual"}
        assert set(taules["retrospectiu"].query("categoria == 'Compres'").real_eur.map(Decimal)) == {Decimal("30.25")}
    with pytest.raises(SystemExit, match="2"):
        emitir_pressupostos([*ordre_t33, "--sortida", str(t33)])
    with pytest.raises(SystemExit, match="2"):
        emitir_pressupostos([*ordre_t33, "--t27", str(t32), "--sortida", str(tmp_path / "pressupost-erroni.zip")])
    assert not (tmp_path / "pressupost-erroni.zip").exists()
    with pytest.raises(SystemExit, match="2"):
        emitir_incertesa(["--t312", str(t312), "--moviments", str(moviments_t24), "--sortida", str(tmp_path / "error.zip")])
    assert not (tmp_path / "error.zip").exists()
    assert "Orígens 2/2" in capsys.readouterr().out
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
