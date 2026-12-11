"""Regressions de FIN-B06-T19 amb moviments i condicions sintètics."""

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4

import pandas as pd
import pytest

from configuracio_obligacions import CAMPS_PLANTILLA, carregar_obligacions_csv, configurar_obligacions
from diagnostic_lloguer import main
from previsio_lloguer import CONCEPTES_LLOGUER, predir_lloguer


CAMPS_DATA = ["Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Import"]


def quota(identificador="hip", concepte="EVO Banc", **camps):
    return {
        "id_obligacio": identificador, "id_fila": f"{identificador}-v1", "concepte": concepte,
        "vigent_des_de": "2027-01", "interval_mesos": "1", **camps,
    }


def excepcio(identificador, accio, *, obligacio="hip", **camps):
    return {"id_obligacio": obligacio, "id_fila": identificador, "accio": accio, **camps}


def moviment(registre, import_, concepte="EVO Banc", **camps):
    any_, mes, dia = date.fromisoformat(registre).timetuple()[:3]
    return dict(zip(CAMPS_DATA, [any_, mes, dia, "Fixe", "Lloguer", concepte, import_])) | camps


def predir(files, moviments=(), *, origen="2027-01-15", **camps):
    config = configurar_obligacions(
        pd.DataFrame(files) if files else pd.DataFrame(columns=CAMPS_PLANTILLA),
        id_snapshot="sintetic-1", data_snapshot="2027-01-05",
    )
    return predir_lloguer(
        pd.DataFrame(moviments) if moviments else pd.DataFrame(columns=CAMPS_DATA),
        config, origen=origen, **camps,
    )


def punt(resultat, mes, concepte="EVO Banc"):
    taula = resultat.mensual
    return taula.loc[taula["mes_objectiu"].astype(str).eq(mes) & taula["concepte"].eq(concepte)].iloc[0]


def fila_carrec(resultat, identificador):
    taula = resultat.carrecs
    return taula.loc[taula["id_carrec"].eq(identificador)].iloc[0]


def cinc_quotes(*, ibi="12", llar="5"):
    return [
        quota(import_eur="42.10", ultim_mes="2032-05"),
        quota("reforma", "Reformes", import_eur="8.20", ultim_mes="2027-04"),
        quota("com", "Comunitat veïns", import_eur="7.30", estat_venciment="indefinit"),
        quota("ibi", "Ajuntament de Barcelona", import_eur=ibi, interval_mesos=3, mes_ancora="2027-02",
              ultim_mes="2028-02"),
        quota("llar", "Seguro hogar", import_eur=llar, interval_mesos=12, mes_ancora="2027-02",
              ultim_mes="2028-02"),
    ]


def test_mes_seguent_tall_r1_i_acumulats_igual_que_serveis():
    resultat = predir(cinc_quotes(), origen="2027-12-29")
    assert resultat.conjunt["mes_objectiu"].astype(str).tolist() == [f"2028-{i:02}" for i in range(1, 13)]
    assert str(resultat.configuracio["darrer_mes_admes"]) == "2027-10"
    assert resultat.configuracio["politica_moviments"] == "R1"
    assert resultat.configuracio["files_visibles"] == ("hip-v1", "reforma-v1", "com-v1", "ibi-v1", "llar-v1")
    assert resultat.acumulats["horitzo"].tolist() == [3, 6, 12]
    assert resultat.mensual["concepte"].unique().tolist() == list(CONCEPTES_LLOGUER)


def test_quotes_constantes_ultim_mes_inclos_i_zero_estructural():
    resultat = predir([quota(import_eur="23.45", ultim_mes="2027-04")])
    assert [punt(resultat, f"2027-0{mes}")["import_eur"] for mes in range(2, 6)] == [
        Decimal("23.45"), Decimal("23.45"), Decimal("23.45"), Decimal("0"),
    ]
    assert punt(resultat, "2027-05")["zero_estructural"]
    assert punt(resultat, "2027-05")["motius"] == ("despres_del_darrer_pagament",)


@pytest.mark.parametrize("estat", ["desconegut", "indefinit"])
def test_venciment_obert_projecta_la_quota_com_a_hipotesi(estat):
    resultat = predir([quota(import_eur=17, estat_venciment=estat)])
    final = fila_carrec(resultat, "hip:2028-01")
    assert final["estat_venciment"] == estat
    assert final["origen_import"] == "quota_vigent_projectada"
    assert final["import_eur"] == 17


def test_conceptes_incomplets_sense_configuracio_visible():
    resultat = predir([])
    assert set(resultat.mensual["estat"]) == {"absent"}
    assert resultat.conjunt["subtotal_conegut_eur"].isna().all()
    assert resultat.carrecs.empty
    assert not resultat.mensual["zero_estructural"].any()


def test_quota_parcial_inicial_i_final_fora_de_fase():
    resultat = predir([
        quota(import_eur=20, primer_mes="2027-03", ultim_mes="2027-07", interval_mesos=3,
              mes_ancora="2027-05"),
        excepcio("primera", "substituir", mes_base="2027-03", import_eur="6.20"),
        excepcio("darrera", "substituir", mes_base="2027-07", import_eur="9.60"),
    ])
    assert [punt(resultat, f"2027-0{mes}")["import_eur"] for mes in range(2, 9)] == [
        0, Decimal("6.20"), 0, 20, 0, Decimal("9.60"), 0,
    ]
    assert fila_carrec(resultat, "hip:2027-07")["id_excepcio"] == "darrera"
    assert punt(resultat, "2027-02")["motius"] == ("abans_del_primer_pagament",)


def test_canvis_visibles_per_vigencia_i_revisio_retrospectiva():
    files = [
        quota(import_eur=25, ultim_mes="2027-12"),
        quota(id_fila="hip-v2", vigent_des_de="2027-05", disponible_des_de="2027-02-10",
              import_eur=31, ultim_mes="2027-12"),
        quota(id_fila="hip-v3", vigent_des_de="2027-07", disponible_des_de="2027-02-12",
              ultim_mes="2027-12"),
        quota(id_fila="hip-v4", revisa="hip-v2", disponible_des_de="2027-04-04",
              vigent_des_de="2027-05", import_eur=32, ultim_mes="2027-12"),
    ]
    assert punt(predir(files), "2027-05")["import_eur"] == 25
    febrer = predir(files, origen="2027-02-15")
    assert punt(febrer, "2027-05")["import_eur"] == 31
    assert punt(febrer, "2027-07")["motius"] == ("import_desconegut",)
    assert fila_carrec(febrer, "hip:2027-05")["disponible_des_de"] == date(2027, 2, 10)
    assert punt(predir(files, origen="2027-04-04"), "2027-05")["import_eur"] == 32


def test_inicial_sense_disponibilitat_no_es_projecta_abans_del_snapshot():
    resultat = predir([quota(vigent_des_de="2020-01", import_eur=20)], origen="2026-12-31")
    assert punt(resultat, "2027-02")["estat"] == "absent"
    assert not resultat.configuracio["files_visibles"]


def test_ajornament_anullacio_derramas_i_liquidacio_sense_doble_comptatge():
    resultat = predir([
        quota(import_eur=30, ultim_mes="2027-04"),
        quota("com", "Comunitat veïns", import_eur=8, estat_venciment="indefinit"),
        excepcio("ajornat", "ajornar", mes_base="2027-04", mes_carrec="2027-06"),
        excepcio("cancel", "anullar", mes_base="2027-03"),
        excepcio("liquidacio", "extra", mes_carrec="2027-05", import_eur=4),
        excepcio("derrama", "extra", obligacio="com", mes_carrec="2027-03", import_eur=10),
        excepcio("extra-futur", "extra", obligacio="com", mes_carrec="2027-02", import_eur=9,
                 disponible_des_de="2027-01-30"),
    ])
    assert punt(resultat, "2027-03")["motius"] == ("quota_anullada",)
    assert punt(resultat, "2027-04")["motius"] == ("quota_reprogramada",)
    assert punt(resultat, "2027-05")["import_eur"] == 4
    assert punt(resultat, "2027-06")["import_eur"] == 30
    trasllat = fila_carrec(resultat, "hip:2027-04")
    assert str(trasllat["mes_base"]) == "2027-04"
    assert str(trasllat["mes_objectiu"]) == "2027-06"
    assert punt(resultat, "2027-03", "Comunitat veïns")["import_eur"] == 18
    assert punt(resultat, "2027-02", "Comunitat veïns")["import_eur"] == 8
    assert resultat.carrecs["id_carrec"].is_unique


def test_fraccionament_substitueix_base_i_dates_ajornades_creuen_h1():
    resultat = predir([
        quota(import_eur=40, ultim_mes="2027-03"),
        excepcio("gener-ajornat", "ajornar", mes_base="2027-01", mes_carrec="2027-02"),
        excepcio("part-1", "substituir", mes_base="2027-03", import_eur=15),
        excepcio("part-2", "extra", mes_carrec="2027-04", import_eur=25),
    ])
    assert [punt(resultat, f"2027-0{mes}")["import_eur"] for mes in range(2, 6)] == [80, 15, 25, 0]
    assert fila_carrec(resultat, "hip:2027-01")["motiu"] == "ajornar"


def test_totals_complets_parcials_trimestral_i_anual():
    complet = predir(cinc_quotes())
    assert complet.conjunt.iloc[0]["import_eur"] == Decimal("74.60")
    assert complet.conjunt.iloc[1]["import_eur"] == Decimal("57.60")
    assert complet.acumulats.iloc[0]["import_eur"] == Decimal("189.80")
    assert punt(complet, "2027-05", "Ajuntament de Barcelona")["import_eur"] == 12
    assert punt(complet, "2027-05", "Seguro hogar")["zero_estructural"]
    parcial = predir(cinc_quotes(ibi=None, llar=None))
    assert parcial.conjunt.iloc[0]["estat"] == "parcial"
    assert parcial.conjunt.iloc[0]["import_eur"] is None
    assert parcial.conjunt.iloc[0]["subtotal_conegut_eur"] == Decimal("57.60")
    assert parcial.acumulats.iloc[0]["import_eur"] is None
    assert parcial.acumulats.iloc[0]["subtotal_conegut_eur"] == Decimal("172.80")


def test_calendari_desconegut_i_rebut_confirmat_amb_excepcio():
    files = [
        quota("ibi", "Ajuntament de Barcelona", interval_mesos=None),
        excepcio("rebut", "substituir", obligacio="ibi", mes_base="2027-03", import_eur=14),
    ]
    resultat = predir(files)
    assert punt(resultat, "2027-02", "Ajuntament de Barcelona")["motius"] == ("calendari_desconegut",)
    assert punt(resultat, "2027-03", "Ajuntament de Barcelona")["import_eur"] == 14
    assert fila_carrec(resultat, "ibi:2027-03")["origen_import"] == "contractual"


def test_extra_amb_import_o_mes_pendents_i_revision_conserva_identitat():
    files = [
        *cinc_quotes(),
        excepcio("ext", "extra", obligacio="com", import_eur=9),
        excepcio("ext-v2", "extra", obligacio="com", mes_carrec="2027-04", import_eur=9,
                 disponible_des_de="2027-02-01", revisa="ext"),
        excepcio("ext-pendent", "extra", obligacio="com", mes_carrec="2027-05"),
    ]
    primer = predir(files)
    assert primer.conjunt.iloc[0]["extres_pendents"] == ("com:extra:ext",)
    assert primer.conjunt.iloc[0]["estat"] == "parcial"
    assert fila_carrec(primer, "com:extra:ext")["import_programat_eur"] == 9
    febrer = predir(files, origen="2027-02-02")
    assert fila_carrec(febrer, "com:extra:ext")["id_versio"] == "ext-v2"
    assert febrer.conjunt.iloc[2]["extres_pendents"] == ("com:extra:ext-pendent",)
    assert febrer.conjunt.iloc[0]["estat"] == "disponible"


def test_pagament_explicits_parcials_signe_data_i_exclusio_temporal():
    files = [quota(import_eur=42, ultim_mes="2027-04")]
    moviments = [
        moviment("2026-11-07", 13, id_carrec="hip:2027-02", naturalesa="parcial"),
        moviment("2026-11-08", 42, id_carrec="hip:2027-03"),
        moviment("2026-11-10", -3, id_carrec="hip:2027-03"),
        moviment("2026-11-13", "-2,50", id_carrec="hip:2027-03", naturalesa="ajust"),
        moviment("2026-12-09", 42, id_carrec="hip:2027-04"),
        moviment("2026-11-11", 29, id_carrec="hip:2027-02", naturalesa="parcial",
                 disponible_des_de="2027-02-20"),
        moviment("2027-05-01", 42, id_carrec="hip:2027-04"),
    ]
    resultat = predir(files, moviments)
    parcial = fila_carrec(resultat, "hip:2027-02")
    assert parcial["import_programat_eur"] == 42
    assert parcial["aplicat_registre_eur"] == 13
    assert punt(resultat, "2027-02")["import_eur"] == 29
    assert punt(resultat, "2027-03")["import_eur"] == 0
    assert not punt(resultat, "2027-03")["zero_estructural"]
    assert punt(resultat, "2027-04")["import_eur"] == 42
    diag = resultat.conciliacio
    assert diag["naturalesa"].tolist() == ["parcial", "ordinari", "devolucio", "ajust", "ambigu"]
    assert diag.loc[3, "import_original"] == "-2,50"
    assert diag.loc[3, "import_signat_eur"] == Decimal("-2.50")
    assert diag.loc[0, "data_registre"] == date(2026, 11, 7)
    assert diag.loc[0, "desplacament_mesos"] == -3
    assert diag.loc[4, "motiu"] == "fora_del_tall_R1"
    assert predir(files, moviments, snapshot_moviments_disponible_des_de="2027-01-30").conciliacio.empty
    assert set(predir(files, moviments, mesos_moviments_exclosos=["2026-11"]).conciliacio["motiu"]) == {
        "fora_del_tall_R1", "mes_exclos",
    }


def test_duplicats_enllacos_ambigus_i_possible_desplacament():
    files = [
        quota(import_eur=10, vigent_des_de="2026-01"),
        quota("altre", vigent_des_de="2026-01", import_eur=7),
        quota("ibi", "Ajuntament de Barcelona", vigent_des_de="2026-01", interval_mesos=12,
              mes_ancora="2026-10", import_eur=12),
    ]
    moviments = [
        moviment("2026-10-25", 10),
        moviment("2026-10-26", 10, id_moviment="duplicat", id_carrec="hip:2027-02"),
        moviment("2026-10-26", 10, id_moviment="duplicat", id_carrec="hip:2027-02"),
        moviment("2026-11-03", 12, "Ajuntament de Barcelona"),
        moviment("2026-11-05", 10, id_obligacio="hip"),
        moviment("2026-11-07", 10, id_obligacio="hip"),
        moviment("2026-11-08", 7, id_obligacio="altre"),
    ]
    resultat = predir(files, moviments)
    diag = resultat.conciliacio
    assert diag["estat"].tolist() == [
        "ambigu", "possible_duplicat", "possible_duplicat", "possible_desplacament",
        "possible_duplicat", "possible_duplicat", "candidat_univoc",
    ]
    assert diag.loc[0, "obligacions_candidates"] == ("altre", "hip")
    assert diag.loc[3, "desplacament_mesos"] == 1
    assert diag.loc[6, "naturalesa"] == "ordinari"
    assert fila_carrec(resultat, "hip:2027-02")["import_eur"] == 10


def test_extra_pagat_amb_convencio_de_sortida_negativa():
    files = [quota(import_eur=30), excepcio("ext", "extra", mes_carrec="2027-02", import_eur=8)]
    moviments = [moviment("2026-11-05", -8, id_carrec="hip:extra:ext")]
    resultat = predir(files, moviments, signe_sortida=-1)
    assert resultat.conciliacio.iloc[0]["naturalesa"] == "extraordinari"
    assert resultat.conciliacio.iloc[0]["import_signat_eur"] == -8
    assert punt(resultat, "2027-02")["import_eur"] == 30


def test_pagaments_superiors_a_quota_requereixen_revisio():
    files = [quota(import_eur=10)]
    moviments = [
        moviment("2026-11-05", 6, id_carrec="hip:2027-02", naturalesa="parcial"),
        moviment("2026-11-07", 7, id_carrec="hip:2027-02", naturalesa="parcial"),
    ]
    resultat = predir(files, moviments)
    assert set(resultat.conciliacio["motiu"]) == {"suma_dels_pagaments_superior_a_la_quota"}
    assert punt(resultat, "2027-02")["import_eur"] == 10


def test_pagament_parcial_duplicat_quan_una_fila_no_te_id():
    resultat = predir(
        [quota(import_eur=20)],
        [
            moviment("2026-11-05", 4, id_carrec="hip:2027-02", naturalesa="parcial", id_moviment="m1"),
            moviment("2026-11-05", 4, id_carrec="hip:2027-02", naturalesa="parcial"),
        ],
    )
    assert set(resultat.conciliacio["estat"]) == {"possible_duplicat"}
    assert punt(resultat, "2027-02")["import_eur"] == 20


@pytest.mark.parametrize(
    "files, missatge",
    [
        ([quota(), quota()], "id_fila duplicat"),
        ([quota(), quota(id_fila="altra")], "versions simultànies"),
        ([quota(), quota(id_fila="altra", vigent_des_de=None)], "requereix vigent_des_de"),
        ([quota(estat_venciment="confirmat")], "requereix ultim_mes"),
        ([quota(import_eur="1.001")], "exacte a cèntims"),
        ([quota(), excepcio("x1", "anullar", mes_base="2027-03"),
          excepcio("x2", "substituir", mes_base="2027-03")], "més d'una excepció"),
        ([quota(ultim_mes="2027-03"), excepcio("x", "anullar", mes_base="2027-04")], "quota base"),
    ],
)
def test_validacio_de_configuracio(files, missatge):
    with pytest.raises(ValueError, match=missatge):
        predir(files)


@pytest.mark.parametrize("h", [0, 13, 1.5, True])
def test_horitzo_invalid(h):
    with pytest.raises(ValueError, match="horitzó"):
        predir([], horitzo=h)


def test_plantilla_csv_i_diagnostic_local_sense_imports(capsys, testdir_local):
    plantilla = Path(__file__).parent / "docs" / "obligacions_plantilla.csv"
    assert not carregar_obligacions_csv(plantilla, id_snapshot="buit", data_snapshot="2027-01-01").files
    obligacions = testdir_local / "obligacions.csv"
    moviments = testdir_local / "moviments.csv"
    with obligacions.open("w", newline="", encoding="utf-8-sig") as fitxer:
        writer = csv.DictWriter(fitxer, fieldnames=CAMPS_PLANTILLA)
        writer.writeheader()
        writer.writerow(quota("alias-sintetic", "Comunitat veïns", import_eur="73,91"))
    with moviments.open("w", newline="", encoding="utf-8") as fitxer:
        writer = csv.DictWriter(fitxer, fieldnames=CAMPS_DATA)
        writer.writeheader()
        writer.writerow(moviment("2026-11-07", 19, "Comunitat veïns"))
    main([
        "--obligacions", str(obligacions), "--moviments", str(moviments),
        "--id-snapshot", "sintetic-1", "--data-snapshot", "2027-01-05", "--origen", "2027-01-15",
        "--horitzo", "1",
    ])
    sortida = capsys.readouterr().out
    assert all(f"LL-0{i}" in sortida for i in range(1, 7))
    assert all(dada not in sortida for dada in ("alias-sintetic", "73.91", "73,91", "Comunitat", "2026-11-07"))


@pytest.fixture
def testdir_local():
    # Hereta els permisos del temporal compartit també al sandbox Windows.
    carpeta = Path(gettempdir()) / f"fin-b06-t19-{uuid4().hex}"
    carpeta.mkdir()
    try:
        yield carpeta
    finally:
        for fitxer in ("obligacions.csv", "moviments.csv"):
            (carpeta / fitxer).unlink(missing_ok=True)
        carpeta.rmdir()
