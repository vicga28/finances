"""Reproduccions sintètiques de calendari, imports i avaluació de T20."""

from decimal import Decimal

import pandas as pd
import pytest

from avaluacio_lloguer import avaluar_lloguer
from configuracio_obligacions import configurar_obligacions
from diagnostic_lloguer import main
from historic_lloguer import ASSEGURANCA, IBI
from test_previsio_lloguer import (
    arguments_export, cinc_quotes, excepcio, fila_carrec, llegir_taules_zip, moviment, predir, punt, quota,
    testdir_local,
)


ORIGEN = "2034-02-15"


def quotes_estimades():
    files = cinc_quotes(ibi=None, llar=None)
    for fila in files[-2:]:
        fila.update(vigent_des_de="2030-01", mes_ancora=None, ultim_mes=None)
    return files


def moviments_regulars(anys=range(2030, 2034)):
    files = []
    for any_ in anys:
        files.append(moviment(f"{any_}-01-03", "9"))
        for i, mes in enumerate((3, 6, 9, 12)):
            files.append(moviment(f"{any_}-{mes:02d}-10", str(80 + 10 * (any_ - 2030) + i), IBI))
        files.append(moviment(f"{any_}-10-17", str(200 + 20 * (any_ - 2030)), ASSEGURANCA))
    return files


def test_fase_trimestral_i_anual_inferides_i_zero_amb_procedencia():
    resultat = predir(quotes_estimades(), moviments_regulars(), origen=ORIGEN)
    assert punt(resultat, "2034-03", IBI)["import_eur"] == Decimal(110)
    assert punt(resultat, "2034-06", IBI)["import_eur"] == Decimal(111)
    assert punt(resultat, "2034-10", ASSEGURANCA)["import_eur"] == Decimal(260)
    zero = punt(resultat, "2034-04", IBI)
    assert zero["zero_estructural"]
    assert zero["origens_calendari"] == ("inferit",)
    assert zero["origen_import"] == "estimat"
    assert resultat.fases.set_index("concepte").loc[IBI, "fase_mes"] == 3
    assert resultat.acumulats["estat"].tolist() == ["disponible"] * 3
    assert resultat.mensual["import_eur"].notna().all()


def test_candidats_responen_a_canvis_d_import_sense_convertir_parcial_en_cicle():
    files = moviments_regulars() + [moviment("2034-03-11", "190", IBI)]
    resultat = predir(quotes_estimades(), files, origen="2034-05-15")
    candidats = resultat.candidats
    marcs = candidats.loc[(candidats["mes_base"].astype(str) == "2035-03") & (candidats["concepte"] == IBI)]
    assert marcs.set_index("model")["import_estimat_eur"].to_dict() == {
        "ultim_rebut": Decimal(190), "ultim_cicle": Decimal(110),
        "mediana": Decimal(110), "tendencia": Decimal("223.33"),
    }
    assert resultat.historic.cicles[IBI][-1].estat == "obert"
    prima = candidats.loc[(candidats["concepte"] == ASSEGURANCA) & (candidats["model"] == "mediana")].iloc[0]
    assert prima.import_estimat_eur == Decimal(240)


def test_canvi_d_anual_a_fraccionat_nomes_usa_el_nou_regim():
    files = moviments_regulars([2033])
    for any_ in (2031, 2032):
        files.extend([moviment(f"{any_}-01-02", "1"), moviment(f"{any_}-03-15", "980", IBI)])
    resultat = predir(quotes_estimades(), files, origen=ORIGEN)
    assert [cicle.regim for cicle in resultat.historic.cicles[IBI]] == ["12:3", "12:3", "3:3"]
    assert punt(resultat, "2034-03", IBI)["import_eur"] == Decimal(110)
    mostra = resultat.candidats.loc[resultat.candidats["concepte"].eq(IBI)].groupby("model")["n_mostra"].max()
    assert mostra["ultim_cicle"] == 1
    assert resultat.candidats.loc[resultat.candidats["model"].eq("tendencia"), "import_estimat_eur"].isna().all()
    assert punt(resultat, "2034-10", ASSEGURANCA)["estat"] == "absent"
    assert resultat.acumulats.iloc[-1]["estat"] == "parcial"


@pytest.mark.parametrize("cas,motiu", [
    ("fraccio_absent", "cicle_sense_tots_els_mesos"),
    ("desplacament", "fase_incoherent"),
    ("duplicat", "moviments_ambigus"),
    ("devolucio", "moviments_ambigus"),
])
def test_fase_ambigua_o_incompleta_deixa_carrecs_absents(cas, motiu):
    files = moviments_regulars([2033])
    if cas == "fraccio_absent":
        files.pop(4)
    elif cas == "desplacament":
        files[4]["Mes"] = 11
    elif cas == "duplicat":
        files.append(dict(files[3]))
    else:
        files.append(moviment("2033-09-11", "-2", IBI, naturalesa="devolucio"))
    resultat = predir(quotes_estimades(), files, origen=ORIGEN)
    assert punt(resultat, "2034-03", IBI)["motius"] == (motiu,)
    assert resultat.historic.cicles[IBI][0].estat in {"ambigu", "fragmentari"}
    if cas == "duplicat":
        assert sum(fila["estat_aptitud"] == "possible_duplicat" for fila in resultat.historic.moviments) == 2
        mes = resultat.historic.mesos[IBI, pd.Period("2033-09", freq="M")]
        assert mes.import_signat == Decimal(224) and mes.sortida_neta is None


def test_signe_ajustos_i_extraordinaris_explicits_queden_fora_dels_rebuts():
    files = moviments_regulars()
    for fila in files:
        fila["Import"] = "-" + fila["Import"]
    files += [
        moviment("2033-09-14", "-800", IBI, naturalesa="extraordinari"),
        moviment("2033-10-14", "7", IBI, naturalesa="devolucio"),
        moviment("2033-11-14", "-14", IBI, naturalesa="ajust"),
    ]
    resultat = predir(
        quotes_estimades(), files, origen=ORIGEN, signe_sortida=-1,
        cobertura_des_de="2030-01", cobertura_fins="2033-12",
    )
    mes = resultat.historic.mesos[IBI, pd.Period("2033-09", freq="M")]
    assert mes.candidat == Decimal(112) and mes.import_signat == Decimal(-912)
    assert mes.sortida_neta == Decimal(912)
    assert resultat.historic.mesos[IBI, pd.Period("2033-10", freq="M")].sortida_neta == Decimal(-7)
    assert punt(resultat, "2034-09", IBI)["import_eur"] == Decimal(112)


def test_fase_i_import_acreditats_prioritaris_amb_excepcions():
    files = quotes_estimades()
    files[-1].update(mes_ancora="2034-05", import_eur=85)
    files += [
        excepcio("rebut-confirmat", "substituir", obligacio="ibi", mes_base="2034-03", import_eur=151),
        excepcio("trasllat-confirmat", "ajornar", obligacio="ibi", mes_base="2034-06", mes_carrec="2034-07"),
        excepcio("anullacio", "anullar", obligacio="ibi", mes_base="2034-09"),
    ]
    moviments = moviments_regulars() + [
        moviment("2033-12-19", "12", IBI, id_carrec="ibi:2034-12", naturalesa="parcial"),
    ]
    resultat = predir(files, moviments, origen=ORIGEN)
    assert punt(resultat, "2034-05", ASSEGURANCA)["import_eur"] == Decimal(85)
    assert punt(resultat, "2034-10", ASSEGURANCA)["origens_calendari"] == ("acreditat",)
    assert punt(resultat, "2034-03", IBI)["import_eur"] == Decimal(151)
    assert resultat.carrecs["id_carrec"].is_unique
    reprogramat = fila_carrec(resultat, "ibi:2034-06")
    # Dos moviments candidats al mateix mes històric desactiven la fase.
    assert reprogramat["origen_calendari"] == "acreditat"
    assert str(reprogramat["mes_objectiu"]) == "2034-07"
    resultat_net = predir(files, moviments_regulars(), origen=ORIGEN)
    assert fila_carrec(resultat_net, "ibi:2034-06")["import_eur"] == Decimal(111)
    assert punt(resultat_net, "2034-06", IBI)["zero_estructural"]
    assert punt(resultat_net, "2034-09", IBI)["zero_estructural"]
    referenciat = moviments_regulars() + [
        moviment("2033-11-15", "30", IBI, id_carrec="ibi:2034-12", naturalesa="extraordinari"),
    ]
    assert punt(predir(files, referenciat, origen=ORIGEN), "2034-12", IBI)["import_eur"] == Decimal(113)
    files.append(excepcio("substitucio-reprogramada", "substituir", obligacio="ibi",
                          mes_base="2034-12", mes_carrec="2035-01"))
    assert fila_carrec(predir(files, origen=ORIGEN, moviments=moviments_regulars()), "ibi:2034-12")["estat"] == "absent"


def test_referencia_de_pagament_prioritaria_davant_d_import_estimat():
    files = quotes_estimades()
    files[3]["mes_ancora"] = "2034-03"
    # Una referència dins un cicle antic ambigu bloqueja el saldo estimat
    # del rebut referenciat, tot i tenir un cicle nou amb suport.
    moviments = moviments_regulars() + [
        moviment("2032-11-15", "30", IBI, id_carrec="ibi:2034-12", naturalesa="parcial"),
    ]
    resultat = predir(files, moviments, origen=ORIGEN)
    assert punt(resultat, "2034-09", IBI)["import_eur"] == Decimal(112)
    assert punt(resultat, "2034-12", IBI)["motius"] == ("pagament_referenciat_sense_quota_acreditada",)


def test_excepcio_confirmada_en_conflicte_amb_la_fase_evitar_doble_carrec():
    files = quotes_estimades() + [
        excepcio("canvi-confirmat", "substituir", obligacio="ibi", mes_base="2034-07",
                 mes_carrec="2034-06", import_eur=154),
    ]
    resultat = predir(files, moviments_regulars(), origen=ORIGEN)
    juny = punt(resultat, "2034-06", IBI)
    assert juny["estat"] == "parcial"
    assert juny["subtotal_conegut_eur"] == Decimal(154)
    assert juny["motius"] == ("fase_incompatible_amb_excepcio_confirmada", "substituir")
    assert resultat.carrecs.query("concepte == @IBI and origen_import == 'estimat'").empty


def test_r1_disponibilitat_configurada_exclusions_i_reproduccio_contractual():
    files = quotes_estimades()
    files += [excepcio("confirmacio-tardana", "substituir", obligacio="ibi", mes_base="2034-03",
                      import_eur=999, disponible_des_de="2034-02-20")]
    moviments = moviments_regulars() + [
        moviment("2033-12-21", "400", IBI, disponible_des_de="2034-02-25"),
        moviment("2034-01-21", "900", IBI),
        moviment("2034-04-04", "800", IBI),
    ]
    estimat = predir(files, moviments, origen=ORIGEN)
    assert punt(estimat, "2034-03", IBI)["import_eur"] == Decimal(110)
    assert estimat.historic.tall == pd.Period("2033-12", freq="M")
    assert not any(fila["import_signat_eur"] in (400, 900, 800) for fila in estimat.historic.moviments)
    contractual = predir(files, moviments, origen=ORIGEN, estimar=False)
    assert punt(contractual, "2034-03", IBI)["motius"] == ("calendari_desconegut",)
    assert contractual.historic is None and contractual.acumulats.iloc[-1]["estat"] == "parcial"
    exclos = predir(files, moviments, origen=ORIGEN, mesos_moviments_exclosos=["2033-09"])
    assert punt(exclos, "2034-03", IBI)["estat"] == "absent"
    snapshot = predir(files, moviments, origen=ORIGEN, snapshot_moviments_disponible_des_de="2034-03-01")
    assert snapshot.historic.mesos == {}


def test_avaluacio_temporal_aparellada_error_amb_signe_desplacament_i_finestres():
    moviments = moviments_regulars() + [
        moviment("2034-04-08", "120", IBI, naturalesa="ordinari"),
        moviment("2034-06-07", "116", IBI, naturalesa="ordinari"),
    ]
    config = configurar_obligacions(pd.DataFrame(quotes_estimades()), id_snapshot="s", data_snapshot="2030-02-01")
    resultat = avaluar_lloguer(
        pd.DataFrame(moviments), config, origens=["2034-02-01", "2034-03-01"], data_avaluacio="2034-08-03",
        cobertura_des_de="2034-01", cobertura_fins="2034-07",
    )
    detall = resultat["LL-12_avaluacio_mensual"]
    ibi = detall[(detall["concepte"] == IBI) & (detall["model"] == "ultim_rebut")
                 & (detall["origen"].astype(str) == "2034-02-01")].set_index("horitzo")
    assert ibi.loc[1, "error_eur"] == Decimal(110) and ibi.loc[1, "residual_eur"] == Decimal(-110)
    assert ibi.loc[1, "desplacament_mesos"] == 1
    assert ibi.loc[2, "error_ocurrencia"] == -1
    assert ibi.loc[4, "error_import_condicional_eur"] == Decimal(-5)
    assert ibi.loc[5, "motiu_real"] == "fora_del_tall_R1_real"
    acumulat = resultat["LL-15_acumulats_avaluacio"]
    finestra = acumulat[(acumulat["concepte"] == IBI) & (acumulat["model"] == "ultim_rebut")
                        & (acumulat["origen"].astype(str) == "2034-02-01")].set_index("horitzo")
    assert finestra.loc[3, "real_eur"] == Decimal(120)
    assert finestra.loc[6, "n_mesos_reals"] == 4 and pd.isna(finestra.loc[6, "real_eur"])
    assert pd.isna(finestra.loc[12, "residual_eur"])
    parells = resultat["LL-14_comparacions_aparellades"]
    contrast = parells.query("gra == 'mensual' and concepte == @IBI and horitzo == 1 and regim_real_observat == 'tots'")
    contrast = contrast.query("model_a == 'mediana' and model_b == 'ultim_rebut' and mesura == 'import_eur'").iloc[0]
    assert contrast.n_potencial == 2 and contrast.n_aparellat == 2
    assert contrast.MAE_a == 110 and contrast.MAE_b == 115


def test_retrospectiu_només_importa_periodicitat_i_sense_cobertura_no_puntua():
    files = quotes_estimades()
    for fila in files:
        fila.update(disponible_des_de="2034-02-01")
    files[3].update(import_eur=555, mes_ancora="2034-04")
    config = configurar_obligacions(pd.DataFrame(files), id_snapshot="s", data_snapshot="2034-02-01")
    opcions = dict(origens=["2033-02-01"], data_avaluacio="2034-03-10", horitzo=3)
    dades = pd.DataFrame(moviments_regulars())
    acreditat = avaluar_lloguer(dades, config, **opcions)["LL-12_avaluacio_mensual"]
    assert acreditat["prediccio_eur"].isna().all()
    exercici = avaluar_lloguer(
        dades, config, **opcions, escenari="periodicitat_actual_retrospectiva", referencia_periodicitat="2034-02-15",
    )
    detall = exercici["LL-12_avaluacio_mensual"]
    assert detall["real_eur"].isna().all()
    marcs = detall.query("concepte == @IBI and horitzo == 1").set_index("model")
    assert marcs.loc["ultim_rebut", "prediccio_eur"] == Decimal(100)
    assert marcs.loc["ultim_rebut", "origen_calendari"] == "inferit"
    assert pd.isna(marcs.loc["tendencia", "prediccio_eur"])
    assert not exercici["LL-14_comparacions_aparellades"]["n_aparellat"].any()


def test_real_amb_moviment_tarda_o_mes_exclos_no_es_converteix_en_zero():
    files = quotes_estimades()
    config = configurar_obligacions(pd.DataFrame(files), id_snapshot="s", data_snapshot="2030-01-02")
    moviments = moviments_regulars() + [
        moviment("2034-03-15", "120", IBI, disponible_des_de="2034-07-01"),
    ]
    taula = avaluar_lloguer(
        pd.DataFrame(moviments), config, origens=["2034-02-01"], data_avaluacio="2034-06-05",
        cobertura_des_de="2034-03", cobertura_fins="2034-04", mesos_moviments_exclosos=["2034-04"], horitzo=3,
    )["LL-12_avaluacio_mensual"]
    cas = taula.query("model == 'ultim_rebut' and concepte == @IBI").set_index("horitzo")
    assert cas.loc[1, "prediccio_eur"] == Decimal(110)
    assert cas.loc[1, "motiu_real"] == "moviment_tarda"
    assert cas.loc[2, "motiu_real"] == "mes_exclos"
    assert cas["real_eur"].isna().all()


@pytest.mark.parametrize(("registre", "disponible", "motiu"), [
    ("2033-12-11", None, "registre_posterior_a_snapshot"),
    ("2033-10-11", "2033-11-07", "disponibilitat_posterior_a_snapshot"),
])
def test_lloguer_rebutja_files_incompatibles_amb_snapshot(registre, disponible, motiu):
    with pytest.raises(ValueError, match=motiu):
        predir(
            quotes_estimades(), [moviment(registre, 120, IBI, disponible_des_de=disponible)],
            origen=ORIGEN, snapshot_moviments_disponible_des_de="2033-11-06",
        )


def test_captura_actual_permet_reconstruccio_r1_sense_acreditar_disponibilitat():
    files = quotes_estimades()
    dades = moviments_regulars() + [moviment("2034-05-02", 123, IBI)]
    with_captura = predir(files, dades, origen=ORIGEN, snapshot_moviments_data_captura="2034-06-01")
    sense_metadades = predir(files, dades, origen=ORIGEN)
    pd.testing.assert_frame_equal(with_captura.mensual, sense_metadades.mensual)
    assert with_captura.configuracio["snapshot_moviments_disponible_des_de"] is None
    with pytest.raises(ValueError, match="snapshot_disponible_abans_de_captura"):
        predir(files, dades, origen=ORIGEN, snapshot_moviments_data_captura="2034-06-01",
               snapshot_moviments_disponible_des_de="2034-05-30")


def test_cobertura_del_real_lloguer_es_independent_del_tall_i_de_la_captura():
    config = configurar_obligacions(pd.DataFrame(quotes_estimades()), id_snapshot="s", data_snapshot="2030-02-01")
    dades = pd.DataFrame(moviments_regulars())
    opcions = dict(origens=["2034-01-01"], data_avaluacio="2034-06-01",
                   cobertura_des_de="2034-02", cobertura_fins="2034-04", horitzo=3)
    with pytest.raises(ValueError, match="cobertura_incompatible_amb_snapshot"):
        avaluar_lloguer(dades, config, **opcions, snapshot_moviments_data_captura="2034-04-15")
    resultat = avaluar_lloguer(
        dades, config, **opcions, snapshot_moviments_data_captura="2034-05-01",
        snapshot_moviments_disponible_des_de="2034-06-02",
    )["LL-12_avaluacio_mensual"]
    assert resultat["real_eur"].isna().all()
    assert resultat["motiu_real"].eq("snapshot_no_disponible_a_avaluacio").all()


def test_disponibilitat_anterior_al_registre_queda_exclosa_amb_traca():
    resultat = predir(
        quotes_estimades(), [moviment("2033-12-15", 120, IBI, disponible_des_de="2033-12-14")],
        origen=ORIGEN,
    )
    assert resultat.conciliacio["motiu"].tolist() == ["disponibilitat_anterior_al_registre"]
    assert not resultat.historic.moviments[0]["import_signat_eur"]


def test_zip_t20_estable_i_privacitat(capsys, testdir_local):
    files = quotes_estimades()
    files[3].update(id_fila="privat-versio")
    moviments = moviments_regulars()
    moviments[1].update(id_moviment="privat-moviment", Obs="privat-text")
    args = arguments_export(testdir_local, files, moviments)
    args += ["--origen", ORIGEN, "--mode", "estimacions", "--avaluar-des-de", "2033-12",
             "--avaluar-fins", "2034-01", "--data-avaluacio", "2034-06-01",
             "--cobertura-des-de", "2030-01", "--cobertura-fins", "2034-04"]
    primer = testdir_local / "detall.zip"
    segon = testdir_local / "detall-repetit.zip"
    main([*args, "--sortida", str(primer)])
    main([*args, "--sortida", str(segon)])
    manifest, csvs, continguts = llegir_taules_zip(primer)
    assert primer.read_bytes() == segon.read_bytes()
    assert [nom[:5] for nom in csvs] == [f"LL-{n:02}" for n in range(1, 17)]
    assert manifest["tasca"] == "FIN-B06-T20" and manifest["versio_export"] == 2
    assert manifest["avaluacio"]["origens"] == ["2033-12-01", "2034-01-01"]
    assert "LL-16" in capsys.readouterr().out
    assert b"privat-" not in continguts
    assert b"moviments.csv" not in continguts
    assert csvs["LL-10_periodicitat_fase"][0]["id_versio"].startswith("versio-")
    assert csvs["LL-11_candidats_import"][0]["id_carrec"].startswith("carrec-")
