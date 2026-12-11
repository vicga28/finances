import argparse
from decimal import Decimal, localcontext
import json
from zipfile import ZipFile

import pandas as pd
import pytest

from diagnostic_ingressos import TAULA_APTITUD, TAULA_METRIQUES, TAULA_MENSUAL, avaluar_i_emetre, main
from previsio_ingressos import (
    BASE, ESTACIONAL, HIBRID, SELECCIO_INICIAL, ZERO_RESIDUAL, llegir_canvis, llegir_configuracio_retributiva,
    predir_ingressos, preparar_font_ingressos,
)
from temporalitat_registre import ContradiccioTemporal


def moviment(mes, valor="100", concepte="Font sintètica", categoria="Nomina", **camps):
    mes = pd.Period(mes, freq="M")
    return {"Any": mes.year, "Mes": mes.month, "Dia": 10, "Tipus": "Income", "Categoria": categoria,
            "Concepte": concepte, "Import": valor, **camps}


def mensual(inici, final, **camps):
    return [moviment(mes, **camps) for mes in pd.period_range(inici, final, freq="M")]


def font(files, **opcions):
    return preparar_font_ingressos(pd.DataFrame(files), data_captura="2026-12-10", **opcions)


def punt(mensual, mes, categoria="Nomina"):
    return mensual.loc[mensual.mes_objectiu.astype(str).eq(mes) & mensual.categoria.eq(categoria)].iloc[0]


def cas(taula, model, h=1, **filtres):
    files = taula.loc[taula.model.eq(model) & taula.horitzo.eq(h)]
    for camp, valor in filtres.items():
        files = files.loc[files[camp].astype(str).eq(valor)]
    return files.iloc[0]


def avaluar(files, **opcions):
    args = argparse.Namespace(**{
        "origen": "2026-12-11", "referencia": "2026-12-11",
        "cobertura_des_de": "2023-01", "cobertura_fins": "2026-10",
        "cobertura_r1_des_de": "2023-01", "cobertura_r1_fins": "2026-10",
        "excloure_mes": [], "excloure_mes_r1": [], "origen_des_de": "2024-01",
        "origen_fins": "2026-09", "model_nomina": SELECCIO_INICIAL, **opcions,
    })
    return avaluar_i_emetre(font(files), args, bytes(range(32)))


def test_canvi_de_font_i_liquidacio_de_la_font_anterior():
    files = mensual("2022-01", "2024-02", concepte="Font anterior", valor="80")
    files += mensual("2024-03", "2024-08", concepte="Font següent", valor="115")
    files += [moviment("2024-08", "700", "Font anterior")]
    preparada = font(files)
    abans, _ = predir_ingressos(preparada, origen="2024-04-01")
    pendent, _ = predir_ingressos(preparada, origen="2024-05-01")
    despres, _ = predir_ingressos(preparada, origen="2024-10-01")
    assert punt(abans, "2024-05").prediccio_eur == 80
    assert punt(pendent, "2024-06").aptitud == "font_salarial_pendent"
    assert punt(pendent, "2024-06").prediccio_eur is None
    assert punt(despres, "2024-11").prediccio_eur == 115
    assert str(punt(despres, "2024-11").inici_regim_salarial) == "2024-03"
    estacional, _ = predir_ingressos(preparada, origen="2024-10-01", model_nomina=ESTACIONAL)
    assert punt(estacional, "2024-11").prediccio_eur is None


def test_font_explicita_agrupa_conceptes_variables():
    files = [moviment(mes, concepte=f"Concepte {mes}", font_salarial="Font de prova")
             for mes in pd.period_range("2026-01", "2026-10", freq="M")]
    resultat, _ = predir_ingressos(font(files), origen="2026-12-11")
    assert punt(resultat, "2027-01").prediccio_eur == 100


def test_pagues_complements_i_regularitzacions_amb_mesos_inferits():
    files = mensual("2024-01", "2026-10")
    for any_ in (2024, 2025, 2026):
        files += [moviment(f"{any_}-04", "25", "Complement sintètic"),
                  moviment(f"{any_}-06", "85")]
        if any_ < 2026:
            files.append(moviment(f"{any_}-12", "80"))
    files += [moviment("2025-02", "150"), moviment("2026-04", "300", naturalesa="regularització"),
              moviment("2026-06", "-12", naturalesa="regularització"),
              moviment("2026-09", "900"), moviment("2026-10", "15", naturalesa="devolució")]
    resultat, acumulats = predir_ingressos(font(files), origen="2026-12-11")
    febrer, abril, juny, desembre = (punt(resultat, f"2027-{mes}") for mes in ("02", "04", "06", "12"))
    assert febrer.prediccio_eur == 100 and febrer.puntual_projectat_eur == 0
    assert abril.prediccio_eur == 125 and abril.n_complement == 3 and abril.paga_inferida_eur == 0
    assert juny.prediccio_eur == 185 and juny.n_paga == 3
    assert desembre.prediccio_eur == 180 and desembre.n_paga == 2
    assert acumulats.loc[acumulats.horitzo.eq(12), "prediccio_eur"].item() == 1390


def test_no_extrapola_dos_pics_anuals_de_magnitud_incompatible():
    files = mensual("2024-01", "2026-10")
    files += [moviment("2024-04", "28"), moviment("2025-04", "55"), moviment("2026-04", "600")]
    resultat, _ = predir_ingressos(font(files), origen="2026-12-11")
    assert punt(resultat, "2027-04").complement_inferit_eur == 0


def test_calendari_retributiu_prioritari_vigent_i_disponible_amb_puntual_acreditat():
    files = mensual("2024-01", "2026-10")
    files += [moviment("2025-03", "80"), moviment("2026-03", "80"), moviment("2026-07", "25"),
              moviment("2026-08", "80"), moviment("2025-12", "70"), moviment("2026-07", "200", naturalesa="regularitzacio")]
    preparada = font(files)
    configuracio = llegir_configuracio_retributiva({
        "calendaris": [{"disponible_des_de": "2026-12-05", "vigent_des_de": "2027-03", "vigent_fins": "2027-10",
                        "mesos_addicionals": [7]},
                       {"disponible_des_de": "2026-12-07", "vigent_des_de": "2027-05", "vigent_fins": "2027-06",
                        "mesos_addicionals": []}],
        "puntuals": [{"disponible_des_de": "2026-12-08", "data_efectiva": "2027-08-20", "import_net_eur": "55"}],
    })
    original, _ = predir_ingressos(preparada, origen="2026-12-04")
    abans, _ = predir_ingressos(preparada, origen="2026-12-04", configuracio=configuracio)
    pd.testing.assert_frame_equal(original, abans)
    emissio, _ = predir_ingressos(preparada, origen="2026-12-05", configuracio=configuracio)
    vigent, _ = predir_ingressos(preparada, origen="2026-12-08", configuracio=configuracio)
    assert punt(original, "2027-03").prediccio_eur == 180
    assert punt(vigent, "2027-03").prediccio_eur == 100
    assert punt(vigent, "2027-03").ordinari_observat_eur == 100
    assert punt(vigent, "2027-07").prediccio_eur == 125
    assert str(punt(vigent, "2027-07").mes_referencia_calendari) == "2026-07"
    assert punt(emissio, "2027-08").prediccio_eur == 100
    assert punt(vigent, "2027-08").prediccio_eur == 155
    assert punt(vigent, "2027-08").puntual_projectat_eur == 55
    assert pd.isna(punt(vigent, "2027-12").calendari_confirmat)
    assert any(f.mes == pd.Period("2026-03") and f.import_eur == 80 and f.naturalesa == "" for f in preparada.files)


def test_acumulats_sumen_els_punts_proporcionals_amb_precisio_completa():
    files = mensual("2024-01", "2026-05", valor="101") + mensual("2026-06", "2026-10", valor="123")
    files += [moviment(f"{any_}-{mes:02}", "22") for any_ in (2024, 2025) for mes in (1, 4, 7, 11)]
    preparada = font(files)
    mensuals, acumulats = predir_ingressos(preparada, origen="2026-12-11")
    punts = mensuals.loc[mensuals.gra.eq("conjunt"), "prediccio_eur"].tolist()
    with localcontext() as ctx:
        ctx.prec = preparada.precisio
        arrodonit_abans = sum(punts)
    with localcontext() as ctx:
        ctx.prec = 100
        assert arrodonit_abans != sum(punts)
        for fila in acumulats.itertuples():
            assert fila.prediccio_eur == fila.subtotal_conegut_eur == sum(punts[:fila.horitzo])


def test_hibrid_usa_un_exces_admissible_i_prioritza_recurrencia_i_canvis_acreditats():
    files = mensual("2024-01", "2026-10")
    files += [moviment("2024-04", "80"), moviment("2025-04", "100"),
              moviment("2024-07", "25", "Complement sintètic"),
              moviment("2024-04", "42", naturalesa="regularització"),
              moviment("2024-08", "80", naturalesa="extraordinari_puntual")]
    canvis = llegir_canvis([{"disponible_des_de": "2025-02-15", "data_efectiva": "2025-04-01",
                            "increment_mensual_net_eur": "15"}])
    preparada = font(files)
    original, _ = predir_ingressos(preparada, origen="2025-03-01", canvis=canvis, model_nomina=SELECCIO_INICIAL)
    nou, _ = predir_ingressos(preparada, origen="2025-03-01", canvis=canvis)
    assert punt(original, "2025-04").prediccio_eur == 115
    abans = punt(nou, "2025-04")
    assert abans.prediccio_eur == 195 and abans.ajust_acreditat_eur == 15
    assert abans.paga_inferida_eur == abans.import_estacional_provisional_eur == 80
    assert abans.n_paga == 1 and abans.suport_paga == "estacional_provisional"
    assert str(abans.mes_referencia_provisional) == "2024-04"
    complement = punt(nou, "2025-07")
    assert complement.complement_inferit_eur == 25 and complement.n_complement == 1
    puntual = punt(nou, "2025-08")
    assert puntual.prediccio_eur == 115 and puntual.suport_paga == "sense_evidencia_suficient"
    despres, _ = predir_ingressos(preparada, origen="2026-03-01", model_nomina=HIBRID)
    consolidat = punt(despres, "2026-04")
    assert consolidat.prediccio_eur == 190 and consolidat.n_paga == 2
    assert consolidat.suport_paga == "recurrencia_inferida"
    assert pd.isna(consolidat.import_estacional_provisional_eur)


def test_hibrid_no_barreja_fonts_salarials():
    files = mensual("2024-01", "2024-09", concepte="Font anterior")
    files += [moviment("2024-07", "80", "Font anterior")]
    files += mensual("2024-10", "2026-10", concepte="Font vigent")
    resultat, _ = predir_ingressos(font(files), origen="2025-06-01", model_nomina=HIBRID)
    juliol = punt(resultat, "2025-07")
    assert str(juliol.inici_regim_salarial) == "2024-10"
    assert juliol.prediccio_eur == 100 and pd.isna(juliol.mes_referencia_provisional)


def test_hibrid_respecta_tall_r1_disponibilitat_i_exclusions():
    files = mensual("2024-01", "2026-10")
    files += [moviment("2024-10", "80", data_disponibilitat="2025-08-02")]
    preparada = font(files)
    for origen in ("2024-11-01", "2025-08-01"):
        resultat, _ = predir_ingressos(preparada, origen=origen, model_nomina=HIBRID)
        assert punt(resultat, "2025-10").prediccio_eur == 100
    resultat, _ = predir_ingressos(preparada, origen="2025-08-02", model_nomina=HIBRID)
    assert punt(resultat, "2025-10").prediccio_eur == 180
    exclos, _ = predir_ingressos(preparada, origen="2025-08-02", model_nomina=HIBRID, excloure_mes_r1=["2024-10"])
    assert punt(exclos, "2025-10").prediccio_eur == 100
    # Una observació ja disponible encara pot estar fora del tall nominal R1.
    immediata = font(files[:-1] + [moviment("2024-10", "80")])
    fora_tall, _ = predir_ingressos(immediata, origen="2024-11-01", model_nomina=HIBRID)
    assert punt(fora_tall, "2025-10").prediccio_eur == 100


def test_hibrid_quantifica_biaix_atribuible_als_components_en_mostres_aparellades():
    files = mensual("2024-01", "2026-10")
    for any_ in (2024, 2025):
        files += [moviment(f"{any_}-04", "80"), moviment(f"{any_}-07", "90"), moviment(f"{any_}-10", "75")]
    taula = avaluar(files, origen_des_de="2025-02", origen_fins="2025-02")[TAULA_METRIQUES]
    camps = dict(categoria="Nomina", finestra="acumulada", fase="desenvolupament")
    for h, omes in ((3, 80), (6, 170), (12, 245)):
        base = cas(taula, HIBRID, h, model_referencia=BASE, suport_recurrencia_origen="tots", **camps)
        parell = cas(taula, HIBRID, h, model_referencia=SELECCIO_INICIAL,
                     suport_recurrencia_origen="sense_recurrencia_inferida", **camps)
        assert parell.n_aparellats == base.n_aparellats == parell.n_aparellats_amb_estacional_provisional == 1
        assert parell.biaix_referencia_eur == -omes and parell.biaix_aparellat_eur == 0
        assert parell.delta_biaix_eur == omes and parell.delta_mae_eur == -omes
    abril = cas(taula, HIBRID, 2, model_referencia=SELECCIO_INICIAL, suport_recurrencia_origen="tots",
                categoria="Nomina", finestra="mensual", fase="desenvolupament")
    assert abril.delta_biaix_eur == 80
    altra = avaluar(files, origen_des_de="2026-03", origen_fins="2026-04")[TAULA_METRIQUES]
    validacio = altra.loc[altra.model.eq(HIBRID)]
    assert "amb_recurrencia_inferida" in set(validacio.suport_recurrencia_origen)
    assert set(validacio.fase) == {"validacio_temporal_inspeccionada"}
    claus = ["finestra", "fase", "gra", "id_categoria", "inici_regim_salarial", "horitzo", "model",
             "model_referencia", "suport_recurrencia_origen"]
    assert not validacio.duplicated(claus).any()


def test_canvi_sostingut_i_medianes_del_regim_vigent():
    files = mensual("2025-01", "2026-04")
    files += mensual("2026-05", "2026-10", valor="123")
    preparada = font(files)
    incipient, _ = predir_ingressos(preparada, origen="2026-08-01")
    confirmat, _ = predir_ingressos(preparada, origen="2026-09-01")
    sis, _ = predir_ingressos(preparada, origen="2026-12-11", model_nomina="estructura_mediana_6")
    assert punt(incipient, "2026-09").prediccio_eur == 100
    assert punt(confirmat, "2026-10").prediccio_eur == 123
    assert punt(sis, "2027-01").prediccio_eur == 123
    assert punt(sis, "2027-01").n_ordinari == 6


def test_canvi_acreditat_as_of_data_efectiva_i_sense_doble_comput():
    canvis = llegir_canvis([{"disponible_des_de": "2026-04-08", "data_efectiva": "2026-06-15",
                            "increment_mensual_net_eur": "18"}])
    files = mensual("2025-01", "2026-05")
    files += [moviment("2026-06", "110")]
    files += mensual("2026-07", "2026-10", valor="118")
    preparada = font(files)
    abans, _ = predir_ingressos(preparada, origen="2026-04-07", canvis=canvis)
    conegut, _ = predir_ingressos(preparada, origen="2026-04-08", canvis=canvis)
    visible, _ = predir_ingressos(preparada, origen="2026-11-11", canvis=canvis)
    assert punt(abans, "2026-07").prediccio_eur == 100
    assert punt(conegut, "2026-06").prediccio_eur == 100
    assert punt(conegut, "2026-07").ajust_acreditat_eur == 18
    assert punt(visible, "2026-12").prediccio_eur == 118


def test_zero_residual_naturalesa_acreditada_i_noves_fonts():
    files = mensual("2024-01", "2026-10")
    files += [moviment("2026-03", "12", "Concepte de devolució", "Altres", naturalesa="devolució"),
              moviment("2026-05", "9", "Compensació etiquetada", "Altres", naturalesa="compensació"),
              moviment("2026-08", "7", "Font residual", "Altres", naturalesa="ingrés genuí"),
              moviment("2026-09", "7", "Font residual", "Altres"),
              moviment("2026-10", "7", "Font residual", "Altres"),
              moviment("2026-10", "3", "Moviment etiquetat", "Transferencia", naturalesa="moviment_diners"),
              moviment("2026-10", "4", "Dada nova", "Categoria nova sintètica")]
    preparada = font(files)
    abans, _ = predir_ingressos(preparada, origen="2026-09-01")
    despres, acumulats = predir_ingressos(preparada, origen="2026-12-11")
    zero = punt(abans, "2026-10", "Altres")
    assert zero.prediccio_eur == 0 and zero.model_efectiu == ZERO_RESIDUAL
    assert zero.procedencia == "hipotesi_residual"
    assert punt(despres, "2027-01", "Altres").aptitud == "possible_font_recurrent"
    assert punt(despres, "2027-01", "Transferencia").prediccio_eur == 0
    assert punt(despres, "2027-01", "Categoria sense tractament").prediccio_eur is None
    total = punt(despres, "2027-01", "Income")
    assert total.prediccio_eur is None and total.subtotal_conegut_eur == 100 and total.n_punts_absents == 2
    assert acumulats.n_mesos_complets.tolist() == [0, 0, 0]
    assert acumulats.subtotal_conegut_eur.tolist() == [300, 600, 1200]
    p04 = avaluar(files)[TAULA_APTITUD]
    altre = p04.loc[p04.tipus_origen.eq("emissio") & p04.categoria.eq("Altres")].iloc[0]
    assert altre.n_devolucio == 1 and altre.devolucio_observat_eur == 12
    assert altre.n_compensacio == 1 and altre.n_ingres_genui == 1 and altre.n_indeterminada == 2


def test_retard_individual_i_tall_r1():
    files = mensual("2024-01", "2026-10")
    files += [moviment("2026-02", "10", categoria="Ticketswap", data_disponibilitat="2026-04-02"),
              moviment("2026-03", "10", categoria="Altres")]
    preparada = font(files)
    abans, _ = predir_ingressos(preparada, origen="2026-04-01")
    despres, _ = predir_ingressos(preparada, origen="2026-04-02")
    assert set(abans.categoria) == {"Income", "Nomina"}
    assert set(despres.categoria) == {"Income", "Nomina", "Ticketswap"}
    assert str(punt(despres, "2026-05").tall_nominal_r1) == "2026-02"
    assert punt(despres, "2026-05").prediccio_eur == 100
    tardana = avaluar(files, referencia="2026-04-01", cobertura_fins="2026-02",
                      origen_des_de="2026-01", origen_fins="2026-01")[TAULA_METRIQUES]
    assert "Ticketswap" in set(tardana.categoria)
    assert not tardana.loc[tardana.categoria.eq("Ticketswap"), "n_reals"].any()


def test_snapshot_no_disponible_i_contradiccions_temporals():
    files = mensual("2025-01", "2026-10")
    preparada = font(files, snapshot_disponible_des_de="2026-12-12")
    resultat, _ = predir_ingressos(preparada, origen="2026-12-11",
                                   cobertura_r1_des_de="2025-01", cobertura_r1_fins="2026-10")
    assert punt(resultat, "2027-01").aptitud == "font_no_disponible"
    assert punt(resultat, "2027-01").mesos_coberts_12 == 0
    assert punt(resultat, "2027-01", "Income").estat_prediccio == "absent"
    with pytest.raises(ContradiccioTemporal, match="cobertura"):
        predir_ingressos(preparada, origen="2026-12-11", cobertura_r1_des_de="2026-01", cobertura_r1_fins="2026-12")
    with pytest.raises(ContradiccioTemporal, match="registre"):
        font(files + [moviment("2027-01", Tipus="Oci")])
    with pytest.raises(ContradiccioTemporal, match="disponibilitat"):
        font(files + [moviment("2026-01", data_disponibilitat="2026-12-11")])


def test_decimal_signat_i_entrada_preservada():
    valor = "101.123456789012345678901234567891"
    files = mensual("2025-01", "2026-10", valor=f"-{valor}")
    originals = pd.DataFrame(files)
    preparada = preparar_font_ingressos(originals, data_captura="2026-12-10", signe_ingres=-1)
    resultat, _ = predir_ingressos(preparada, origen="2026-12-11")
    assert punt(resultat, "2027-01").prediccio_eur == Decimal(valor)
    pd.testing.assert_frame_equal(originals, pd.DataFrame(files))


def test_avaluacio_temporal_aparellada_i_validacio_sense_h12():
    files = mensual("2023-01", "2026-10")
    files += [moviment("2025-04", "24", "Residual puntual", "Ticketswap"),
              moviment("2026-05", "20", "Residual puntual", "Ticketswap")]
    taula = avaluar(files)[TAULA_METRIQUES]
    fases = {"desenvolupament", "validacio_temporal_inspeccionada"}
    assert set(taula.fase) == fases
    validacio = taula.loc[taula.fase.ne("desenvolupament")]
    assert set(validacio.loc[validacio.finestra.eq("acumulada"), "horitzo"]) == {3, 6}
    criteris = {"categoria": "Nomina", "fase": "desenvolupament", "finestra": "acumulada",
                "inici_regim_salarial": "2023-01"}
    for h in (3, 6, 12):
        fila = cas(taula, SELECCIO_INICIAL, h, **criteris)
        assert fila.n_aparellats >= 1
        assert fila.mae_eur == fila.rmse_eur == fila.biaix_eur == fila.delta_mae_eur == 0
    residual = cas(taula, ZERO_RESIDUAL, categoria="Ticketswap", fase="validacio_temporal_inspeccionada",
                   finestra="mensual")
    assert residual.n_aparellats == residual.n_avaluats == 6
    assert residual.biaix_eur < 0 and residual.rmse_eur > residual.mae_eur > 0
    assert residual.model_referencia == BASE


def test_puntuacio_separa_cobertura_real_ambits_i_origen():
    files = mensual("2023-01", "2026-10")
    files += [moviment("2026-05", "3", categoria="Categoria nova sintètica")]
    criteris = {"categoria": "Income", "fase": "validacio_temporal_inspeccionada", "finestra": "mensual"}
    sense_declaracio = avaluar(files, cobertura_des_de=None, cobertura_fins=None)[TAULA_METRIQUES]
    sense_reals = cas(sense_declaracio, SELECCIO_INICIAL, **criteris)
    assert sense_reals.n_prediccions > 0 and sense_reals.n_reals == 0
    taula = avaluar(files, excloure_mes=["2026-08"])[TAULA_METRIQUES]
    total = cas(taula, SELECCIO_INICIAL, **criteris)
    assert total.n_casos == 6 and total.n_prediccions == 3 and total.n_reals == 5
    assert total.n_avaluats == 2


@pytest.mark.parametrize("separador,import_", [(",", "100.25"), (";", "100,25")])
def test_zip_reproduible_privacitat_i_creacio_exclusiva(tmp_path, separador, import_):
    files = mensual("2024-01", "2026-10", valor=import_, concepte="Concepte confidencial sintètic")
    files += [moviment("2026-10", "8", "Una altra dada sintètica", "Categoria confidencial sintètica")]
    csv = tmp_path / "font-sintetica.csv"
    pd.DataFrame(files).to_csv(csv, sep=separador, index=False, encoding="utf-8-sig")
    config = ["--moviments", str(csv), "--data-captura", "2026-12-10", "--origen", "2026-12-11",
              "--referencia", "2026-12-11", "--cobertura-des-de", "2024-01", "--cobertura-fins", "2026-10"]
    primer, segon = tmp_path / "primer.zip", tmp_path / "segon.zip"
    main(config + ["--sortida", str(primer)])
    main(config + ["--sortida", str(segon)])
    assert primer.read_bytes() == segon.read_bytes()
    with ZipFile(primer) as zip_:
        manifest = json.loads(zip_.read("manifest.json"))
        assert manifest["tasca"] == "FIN-B06-T30" and len(manifest["taules"]) == 4
        assert manifest["comparadors_hibrid"] == [BASE, SELECCIO_INICIAL]
        assert manifest["parametres"]["model_nomina"] == manifest["model_nomina_operatiu"] == HIBRID
        files = "\n".join(zip_.read(nom).decode("utf-8-sig") for nom in zip_.namelist())
        assert "Concepte confidencial" not in files and "Categoria confidencial" not in files
        assert str(csv) not in files
        assert "100.25" in zip_.read(f"{TAULA_MENSUAL}.csv").decode("utf-8-sig")
    with pytest.raises(SystemExit) as error:
        main(config + ["--sortida", str(primer)])
    assert error.value.code == 2 and primer.read_bytes() == segon.read_bytes()
