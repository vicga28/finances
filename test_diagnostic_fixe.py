import json
from hashlib import sha256
from zipfile import ZipFile

import pandas as pd
import pytest

from configuracio_obligacions import configurar_obligacions
from diagnostic_fixe import TAULES, diagnosticar_fixe, main, resoldre_alias_local
from test_previsio_lloguer import quota


REFERENCIA = "2025-03-15"
CLAU = bytes(range(32))
CATEGORIA = "Categoria sintètica nova"
QUOTA = "Concepte de mostra sense catàleg"


def moviment(mes, import_, concepte=QUOTA, categoria=CATEGORIA, tipus="Fixe", dia=12, **params):
    mes = pd.Period(mes, freq="M")
    return {
        "Any": mes.year, "Mes": mes.month, "Dia": dia, "Tipus": tipus,
        "Categoria": categoria, "Concepte": concepte, "Import": import_, **params,
    }


def mensual(inici, final, import_, **params):
    return [moviment(mes, import_, **params) for mes in pd.period_range(inici, final, freq="M")]


def diagnostic(files, **opcions):
    return diagnosticar_fixe(pd.DataFrame(files), referencia=REFERENCIA, clau_aliasos=CLAU, **opcions)


def triar(taules, nom, *, vista="R1", gra="concepte", finestra=None):
    dades = taules[nom]
    seleccionades = dades.loc[dades["vista"].eq(vista) & dades["gra"].eq(gra)]
    return seleccionades if finestra is None else seleccionades.loc[seleccionades["finestra"].eq(finestra)]


@pytest.mark.parametrize(("pas", "variable", "classificacio"), [
    (1, False, "quota_recurrent_estable"), (3, True, "despesa_periodica_variable"),
    (12, False, "quota_recurrent_estable"),
])
def test_periodicitats_finestra_i_import(pas, variable, classificacio):
    mesos = list(pd.period_range("2021-01", "2025-01", freq="M"))[::pas]
    files = [moviment(mes, (10 + 3 * (index % 2)) if variable else 40) for index, mes in enumerate(mesos)]
    taules, manifest = diagnostic(files, cobertura=("2021-01", "2025-01"))
    assert taules["FX-01_categories"]["categoria"].unique().tolist() == [CATEGORIA]
    assert QUOTA not in taules["FX-02_conceptes"].to_string()
    fx05 = triar(taules, "FX-05_frequencia_calendari").set_index("finestra")
    assert fx05.at["tota", "periodicitat_possible_mesos"] == pas
    assert fx05.at["tota", "mesos_amb_pagaments"] == len(mesos)
    assert fx05.at["tota", "n_intervals_dies"] == len(mesos) - 1
    assert set(fx05.index) == {"tota", "12m", "24m", "36m"}
    assert fx05.loc[["12m", "24m", "36m"], "mesos_finestra"].tolist() == [12, 24, 36]
    fx09 = triar(taules, "FX-09_classificacio", finestra="tota").iloc[0]
    assert fx09["classificacio"] == classificacio and fx09["quotes_contractuals_visibles"] == 0
    assert manifest["tall_nominal_R1"] == "2025-01"
    if not variable:
        fx06 = triar(taules, "FX-06_imports_estabilitat", finestra="tota").iloc[0]
        assert fx06["import_pagament_mitja_eur"] == 40
        assert fx06["import_pagament_mediana_eur"] == 40
        assert fx06["desviacio_pagament_eur"] == 0


def test_quota_contractual_exigeix_evidencia_visible():
    files = mensual("2023-01", "2025-01", 20)
    regla = quota(categoria=CATEGORIA, concepte=QUOTA, vigent_des_de="2024-01",
                  primer_mes="2024-01", ultim_mes="2028-01", disponible_des_de="2024-01-01")
    config = configurar_obligacions(pd.DataFrame([regla]), id_snapshot="sintetica", data_snapshot="2024-06-01")
    taules, _ = diagnostic(files, cobertura=("2023-01", "2025-01"), obligacions=config)
    fila = triar(taules, "FX-09_classificacio", finestra="tota").iloc[0]
    assert (fila["classificacio"], fila["font_possible"]) == ("quota_contractual", "obligacions_i_DATA")
    regla["disponible_des_de"] = "2025-03-20"
    config = configurar_obligacions(pd.DataFrame([regla]), id_snapshot="sintetica", data_snapshot="2025-04-01")
    taules, _ = diagnostic(files, cobertura=("2023-01", "2025-01"), obligacions=config)
    assert triar(taules, "FX-09_classificacio", finestra="tota")["classificacio"].iat[0] == "quota_recurrent_estable"


def test_canvis_nivell_frequencia_i_silenci_acreditat():
    files = mensual("2022-01", "2022-12", 20) + mensual("2023-01", "2023-12", 35)
    files += [moviment(mes, 35) for mes in ("2024-01", "2024-04", "2024-07")]
    taules, _ = diagnostic(files, cobertura=("2021-10", "2025-01"))
    senyals = triar(taules, "FX-07_canvis_regim", finestra="tota")
    assert {"canvi_nivell", "canvi_frequencia", "possible_inactivitat", "possible_alta"} <= set(senyals["senyal"])
    nivell = senyals.loc[senyals["senyal"].eq("canvi_nivell")].iloc[0]
    assert (str(nivell["mes_senyal"]), nivell["valor_abans"], nivell["valor_despres"]) == ("2023-01", 20, 35)
    assert triar(taules, "FX-09_classificacio", finestra="tota")["classificacio"].iat[0] == (
        "possible_inactivitat_o_canvi_regim"
    )
    sense, _ = diagnostic(files)
    assert not triar(sense, "FX-07_canvis_regim", finestra="tota")["senyal"].isin(
        ["canvi_frequencia", "possible_inactivitat", "possible_alta"]
    ).any()


def test_fase_canvia_amb_la_mateixa_cadencia():
    files = [moviment(mes, 20) for mes in ("2023-01", "2023-04", "2023-07", "2023-10",
                                          "2024-02", "2024-05", "2024-08", "2024-11")]
    taules, _ = diagnostic(files)
    fx07 = triar(taules, "FX-07_canvis_regim", finestra="tota")
    canvi = fx07.loc[fx07["senyal"].eq("canvi_fase_observada")].iloc[0]
    assert (str(canvi["mes_senyal"]), canvi["valor_abans"], canvi["valor_despres"]) == ("2024-02", 3, 4)


@pytest.mark.parametrize(("mesos", "cobertura", "esperat"), [
    ([f"{any_}-{mes}" for any_ in range(2021, 2025) for mes in ("06", "07", "08")],
     ("2021-01", "2025-01"), "despesa_estacional"),
    (["2024-02", "2024-03", "2024-05", "2024-06", "2024-09", "2024-10",
      "2024-12", "2025-01"], (None, None), "despesa_frequent_irregular"),
    (["2024-10"], (None, None), "informacio_insuficient"),
    (["2024-10"], ("2024-01", "2025-01"), "despesa_puntual_o_extraordinaria"),
])
def test_estacional_irregular_poca_mostra_i_puntual(mesos, cobertura, esperat):
    taules, _ = diagnostic([moviment(mes, 15 + i) for i, mes in enumerate(mesos)], cobertura=cobertura)
    assert triar(taules, "FX-09_classificacio", finestra="tota")["classificacio"].iat[0] == esperat


def test_cobertura_dates_signes_incidencies_i_totals():
    files = [
        moviment("2024-01", -10), moviment("2024-01", "2,50", dia=15, naturalesa="devolucio"),
        moviment("2024-03", ""), moviment("2024-04", -8), moviment("2024-04", -8),
        moviment("2024-05", -5, dia=""), moviment("2024-06", -7),
        moviment("2024-07", 0), moviment("2024-08", 3, naturalesa="ajust"),
        moviment("2024-09", -40, disponible_des_de="2025-04-01"),
        moviment("2025-02", -90),
        moviment("2025-03", -85, dia=22),
    ]
    taules, manifest = diagnostic(
        files, signe_sortida=-1, cobertura=("2024-01", "2024-12"), exclosos=["2024-06"],
        zeros_estructurals=[(CATEGORIA, QUOTA, "2024-10")],
    )
    fx03 = triar(taules, "FX-03_mensual").assign(mes=lambda f: f["mes"].astype(str)).set_index("mes")
    assert fx03.at["2024-01", "total_acreditat_eur"] == 7.5
    assert fx03.at["2024-01", "sortides_observades_eur"] == 10
    assert fx03.at["2024-01", "abonaments_observats_eur"] == 2.5
    assert fx03.at["2024-02", "estat"] == "complet_sense_moviment"
    assert fx03.at["2024-02", "total_acreditat_eur"] == 0
    assert fx03.at["2024-10", "estat"] == "zero_estructural_acreditat"
    assert fx03.at["2024-07", "estat"] == "complet_observat"
    assert fx03.at["2024-06", "estat"] == "mes_exclos"
    for mes in ("2024-03", "2024-04", "2024-05", "2024-06", "2024-09", "2025-01"):
        assert pd.isna(fx03.at[mes, "total_acreditat_eur"])
    assert fx03.at["2024-04", "subtotal_conegut_eur"] == 16
    assert fx03.at["2024-04", "n_files_ambigues"] == 2
    assert fx03.at["2024-09", "n_files_no_disponibles"] == 1
    assert "2025-02" not in fx03.index
    historia = triar(taules, "FX-03_mensual", vista="historia").assign(mes=lambda f: f["mes"].astype(str)).set_index("mes")
    assert historia.at["2025-02", "net_observat_eur"] == 90
    assert pd.isna(historia.at["2025-03", "net_observat_eur"])
    causes = set(triar(taules, "FX-08_incidencies")["incidencia"])
    assert {"import_absent", "possible_duplicat", "data_absent", "ajust_declarat", "devolucio_declarat"} <= causes
    any_ = triar(taules, "FX-04_anual").set_index("any")
    assert any_.at[2024, "net_observat_eur"] == 20.5
    assert any_.at[2024, "subtotal_mensual_acreditat_eur"] == 4.5
    assert pd.isna(any_.at[2024, "total_anual_eur"])
    assert (manifest["files_font"], manifest["n_zeros_estructurals_declarats"]) == (len(files), 1)


def test_agregacio_concorda_i_separa_tipus_i_categories():
    files = mensual("2024-01", "2024-12", 20)
    files += [moviment("2024-04", 5, "Nom desconegut"), moviment("2024-04", 5, "Concepte B", "Altra categoria")]
    files += [moviment("2024-04", 500, categoria=cat) for cat in (" lloguer ", "SERVEIS")]
    files += [moviment("2024-04", 500, tipus=tipus) for tipus in ("Estalvi", "OCI", "Income")]
    taules, manifest = diagnostic(files, cobertura=("2024-01", "2024-12"))
    cat = triar(taules, "FX-01_categories", gra="categoria", finestra="tota")
    conceptes = triar(taules, "FX-02_conceptes", finestra="tota")
    assert set(cat["categoria"]) == {CATEGORIA, "Altra categoria"}
    assert len(conceptes) == 3
    assert cat["sortides_observades_eur"].sum() == conceptes["sortides_observades_eur"].sum() == 250
    assert conceptes["pes_sortides_dins_fixe_analitzat"].sum() == pytest.approx(1)
    aniversari = taules["FX-04_anual"].query("vista == 'R1' and any == 2024")
    assert aniversari.groupby("gra")["total_anual_eur"].sum().to_dict() == {"categoria": 250, "concepte": 250}
    assert manifest["files_font_per_tipus"] == {"fixe": 16, "estalvi": 1, "oci": 1, "income": 1, "altre_o_absent": 0}


def test_extraordinari_potencial_retingut_i_ultim_import_signat():
    files = mensual("2024-01", "2024-12", 10)
    files += [moviment("2024-06", 50, dia=16), moviment("2024-12", -3, dia=23)]
    taules, _ = diagnostic(files, cobertura=("2024-01", "2025-01"))
    fx08 = triar(taules, "FX-08_incidencies")
    fila = fx08.loc[fx08["incidencia"].eq("extraordinari_potencial_per_import")].iloc[0]
    assert (str(fila["mes"]), fila["files"]) == ("2024-06", 1)
    fx06 = triar(taules, "FX-06_imports_estabilitat", finestra="tota").iloc[0]
    assert (fx06["darrer_import_observat_eur"], fx06["darrer_import_pagament_eur"]) == (-3, 10)
    assert triar(taules, "FX-04_anual").set_index("any").at[2024, "total_anual_eur"] == 167


def test_metadades_contradictories_i_data_no_atribuible():
    files = [moviment("2024-01", 20), {**moviment("2024-02", 20), "Mes": "?"}]
    taules, _ = diagnostic(files, cobertura=("2024-01", "2024-12"))
    assert triar(taules, "FX-03_mensual")["total_acreditat_eur"].isna().all()
    fx10 = triar(taules, "FX-10_cobertura_aptitud", finestra="tota")
    assert fx10.loc[fx10["causa"].eq("sense_mes_atribuible"), "recompte"].iat[0] == 1
    with pytest.raises(ValueError, match="cobertura_incompatible"):
        diagnostic(files, captura="2024-06-10", cobertura=("2024-01", "2024-06"))
    with pytest.raises(ValueError, match="registre_posterior"):
        diagnostic(files, captura="2024-01-11")
    with pytest.raises(ValueError, match="zero_estructural_en_conflicte"):
        diagnostic(files, zeros_estructurals=[(CATEGORIA, QUOTA, "2024-01")])


def test_captura_parcial_i_mesos_posteriors_conserven_absencia():
    taules, manifest = diagnostic([moviment("2024-08", 12), moviment("2024-10", 15)],
                                  captura="2024-10-20", cobertura=("2024-08", "2024-09"))
    mensuals = triar(taules, "FX-03_mensual").assign(mes=lambda f: f["mes"].astype(str)).set_index("mes")
    assert mensuals.at["2024-09", "total_acreditat_eur"] == 0
    assert mensuals.at["2024-10", "cobertura"] == "captura_parcial"
    assert mensuals.at["2024-10", "net_observat_eur"] == 15
    assert mensuals.at["2024-11", "cobertura"] == "fora_de_captura"
    assert pd.isna(mensuals.at["2024-11", "total_acreditat_eur"])
    assert manifest["vistes"]["R1"]["mesos_cobertura_declarada"] == 2


def test_zip_reproduible_privacitat_identificadors_i_esquemes(tmp_path, capsys):
    files = [
        moviment("2024-10", 20, concepte="PRIVAT-CONCEPTE-X", Obs="PRIVAT-NOTA-X"),
        moviment("2024-11", 22, categoria="=PRIVAT-RUTA", compte="PRIVAT-COMPTE-X", id_moviment="PRIVAT-ID-X"),
    ]
    font = tmp_path / "ruta-privada-font.csv"
    pd.DataFrame(files).to_csv(font, index=False)
    clau = tmp_path / "clau-binaria"
    clau.write_bytes(CLAU)
    comuns = ["--moviments", str(font), "--referencia", REFERENCIA, "--clau-alies", str(clau)]
    primer = tmp_path / "diagnostic.zip"
    segon = tmp_path / "repetit.zip"
    main([*comuns, "--sortida", str(primer)])
    main([*comuns, "--sortida", str(segon)])
    assert primer.read_bytes() == segon.read_bytes()
    with ZipFile(primer) as zip_:
        manifest = json.loads(zip_.read("manifest.json"))
        assert set(zip_.namelist()) == {"manifest.json", *(f"{nom}.csv" for nom in TAULES)}
        assert manifest["sha256_fonts"] == {"moviments": sha256(font.read_bytes()).hexdigest()}
        assert manifest["ambit_estabilitat_alies"] == "clau_privada"
        entrades = b"\n".join(zip_.read(nom) for nom in zip_.namelist())
        assert all(privat not in entrades for privat in (b"PRIVAT-", b"ruta-privada", b"2024-10-12"))
        assert CATEGORIA.encode() in entrades
        inventari = pd.read_csv(zip_.open("FX-02_conceptes.csv"))
        recuperats = [resoldre_alias_local(font, id_, clau_privada=clau) for id_ in inventari["id_concepte"].unique()]
        assert [(CATEGORIA, "PRIVAT-CONCEPTE-X")] in recuperats
    assert "PRIVAT-" not in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        main([*comuns, "--sortida", str(tmp_path / "no-es-zip.csv")])
    assert exc.value.code == 2


def test_font_sense_fixe_exporta_taules_buides_amb_esquema():
    taules, manifest = diagnostic([moviment("2024-02", 5, tipus="Estalvi")])
    assert all(taula.empty and tuple(taula.columns) == TAULES[nom] for nom, taula in taules.items())
    assert manifest["files_font_per_tipus"]["estalvi"] == 1
