"""Contracte sintètic de T33 amb punts arxivats i límits injectats."""

from copy import deepcopy
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from diagnostic_pressupostos import _llegir_limits
from incertesa_financera import HORITZONS
from pressupostos import ObjectiuExcedent, VersioPressupost, calcular_pressupost


ORIGEN = date(2026, 12, 12)
MESOS = list(pd.period_range("2027-01", periods=12, freq="M"))
COMPRES = "Compres"
TRANSFERENCIES = "Transferències"
EXTRAORDINARIS = "Altres"


def _dades():
    base, punts = {}, {}
    for finestra, h in HORITZONS:
        n = h if finestra == "acumulada" else 1
        base[finestra, h] = dict(origen=ORIGEN, mes_inici=MESOS[0] if n > 1 else MESOS[h - 1],
                                 mes_final=MESOS[h - 1], moneda="EUR", politica="R1", ingressos_eur=20*n,
                                 fixe_eur=15*n, oci_eur=8*n, despeses_eur=23*n, balanc_eur=-3*n)
    for mes in MESOS:
        punts[mes, COMPRES] = Decimal(7)
        punts[mes, TRANSFERENCIES] = Decimal(-2)
        punts[mes, EXTRAORDINARIS] = Decimal(3)
    return base, punts


def _fila(categoria, limit):
    return {"Categoria": categoria, "Limit": limit}


def _calcular(*, base_i_punts=None, **opcions):
    base, punts = base_i_punts if base_i_punts is not None else _dades()
    return calcular_pressupost(base, punts, [COMPRES, TRANSFERENCIES, EXTRAORDINARIS, "Lleure"],
                               origen=ORIGEN, categories_no_aplicables=["Lloguer", "Trasllat intern"], **opcions)


def test_aptitud_detecta_incidencies_i_preserva_zeros_i_precisio():
    limits = _llegir_limits(("Categoria;Limit\nCompres;0,0000\nTransferències;\nAltres;4,500000000000000001\n"
                             "Lleure;2\n lleure ;3\nLloguer;4\nInexistent;1e2\n;2\n").encode(), ",")
    resultat = _calcular(limits_actuals=limits)
    aptitud = resultat.aptitud.set_index("categoria")
    assert aptitud.estat_limit.to_dict() == {
        "": "desconegut", "Altres": "valid", "Compres": "zero", "Inexistent": "desconegut",
        "Lleure": "duplicat", "Lloguer": "no_aplicable", "Transferències": "absent",
    }
    assert aptitud.loc["Compres", "limit_eur"].as_tuple().exponent == -4
    assert aptitud.loc["Altres", "limit_eur"] == Decimal("4.500000000000000001")
    assert aptitud.loc["Transferències", "motiu_limit"] == "import_absent"
    assert aptitud.loc["Lleure", "files_configuracio"] == 2
    assert resultat.mensual.query("horitzo == 1 and categoria == 'Transferències'").limit_eur.item() is None


@pytest.mark.parametrize("literal", ["-1", "1e2", "inf", "manca"])
def test_import_incompatible_de_csv(literal):
    limits = _llegir_limits(f"Categoria,Limit\nCompres,{literal}\n".encode(), None)
    aptitud = _calcular(limits_actuals=limits).aptitud.set_index("categoria")
    assert aptitud.loc["Compres", "estat_limit"] == "incompatible"
    assert aptitud.loc["Compres", "limit_eur"] is None
    assert aptitud.loc["Altres", "motiu_limit"] == "sense_fila"


def test_pressupost_parcial_acumulats_signes_objectiu_i_base_immutable():
    dades = _dades()
    original = deepcopy(dades)
    limit = Decimal("6.0000000000000000000000000000000001")
    real = Decimal("5.0000000000000000000000000000000002")
    resultat = _calcular(
        base_i_punts=dades, limits_actuals=[_fila(COMPRES, limit), _fila(TRANSFERENCIES, "0")],
        observats={(MESOS[0], COMPRES): (real, "complet_observat"),
                   (MESOS[0], TRANSFERENCIES): (Decimal("-1"), "complet_observat")},
        objectiu=ObjectiuExcedent("acumulada", 12, Decimal("10")),
    )
    assert dades == original
    mensual = resultat.mensual.query("horitzo == 1").set_index("categoria")
    assert mensual.loc[COMPRES, "desviacio_real_eur"] == Decimal("0.9999999999999999999999999999999999")
    assert mensual.loc[COMPRES, "desviacio_prevista_eur"] == Decimal("-0.9999999999999999999999999999999999")
    assert mensual.loc[TRANSFERENCIES, "desviacio_prevista_eur"] == Decimal(2)
    assert mensual.loc[TRANSFERENCIES, "desviacio_real_eur"] == Decimal(1)
    acumulats = resultat.acumulats.query("categoria == 'Compres'").set_index("horitzo")
    assert acumulats.loc[3, "limit_eur"] == Decimal("18.0000000000000000000000000000000003")
    assert acumulats.loc[6, "previst_eur"] == Decimal(42)
    assert acumulats.loc[12, "mesos_amb_real"] == 1
    assert acumulats.loc[12, "desviacio_real_eur"] is None
    projeccio = resultat.projeccio.query("finestra == 'acumulada'").set_index("horitzo")
    assert set(projeccio.abast_pressupost) == {"oci_parcial"}
    assert not projeccio.pressupost_financer_complet.any()
    assert projeccio.loc[3, "oci_condicionat_eur"] == Decimal("21.0000000000000000000000000000000003")
    assert projeccio.loc[3, "despeses_condicionades_eur"] == Decimal("66.0000000000000000000000000000000003")
    assert projeccio.loc[12, "balanc_base_eur"] == Decimal(-36)
    assert projeccio.loc[12, "excedent_condicionat_eur"] == Decimal("-24.0000000000000000000000000000000012")
    assert projeccio.loc[12, "marge_excedent_base_eur"] == Decimal(-46)
    assert projeccio.loc[12, "ajust_global_necessari_eur"] == Decimal(46)
    assert projeccio.loc[12, "marge_excedent_condicionat_eur"] == Decimal("-34.0000000000000000000000000000000012")


def test_diferencia_entre_observat_complet_i_pressupost_actual():
    resultat = _calcular(
        limits_actuals=[_fila(COMPRES, 3)],
        observats={("2026-09", COMPRES): ("2", "complet_observat"),
                   ("2026-10", COMPRES): ("4", "observat_cobertura_desconeguda")},
    )
    hist = resultat.retrospectiu.set_index("mes_objectiu")
    assert set(hist.tipus_contrast) == {"descriptiu_pressupost_actual"}
    assert hist.loc[pd.Period("2026-09"), "desviacio_real_eur"] == 1
    assert hist.loc[pd.Period("2026-10"), "observat_eur"] == 4
    assert hist.loc[pd.Period("2026-10"), "desviacio_real_eur"] is None


def test_versions_amb_vigencia_disponibilitat_i_canvis_d_abast():
    primera = VersioPressupost((_fila(COMPRES, 4),), "2026-10", "2026-10-02", "2027-01")
    segona = VersioPressupost((_fila(COMPRES, 5), _fila(TRANSFERENCIES, 0)), "2027-02", "2026-12-01")
    tercera = VersioPressupost((_fila(EXTRAORDINARIS, 8),), "2027-03", "2027-02-01")
    resultat = _calcular(
        versions=[tercera, segona, primera],
        observats={("2026-10", COMPRES): ("2", "complet_observat"),
                   ("2026-11", COMPRES): ("5", "complet_observat"),
                   ("2027-03", TRANSFERENCIES): ("1", "complet_observat")},
    )
    mensual = resultat.mensual.query("categoria == 'Compres'").set_index("horitzo")
    assert mensual.limit_eur.iloc[:3].tolist() == [4, 5, 5]
    h3 = resultat.projeccio.query("finestra == 'acumulada' and horitzo == 3").iloc[0]
    assert h3.abast_pressupost == "abast_variable" and h3.subtotal_limits_oci_eur is None
    assert h3.diferencia_despeses_eur == -7
    assert resultat.acumulats.query("horitzo == 3 and categoria == 'Compres'").limit_eur.item() == 14
    assert resultat.retrospectiu.limit_eur.tolist() == [None, 4, None]
    assert resultat.retrospectiu.tipus_contrast.tolist() == [
        "sense_pressupost_acreditable", "versio_vigent_i_disponible", "versio_vigent_i_disponible",
    ]
    with pytest.raises(ValueError, match="mateix inici"):
        _calcular(versions=[primera, primera])


def test_finestra_amb_mes_sense_versio_conserva_el_punt_base_del_mes():
    versio = VersioPressupost((_fila(COMPRES, 4),), "2027-01", "2026-12-01", "2027-01")
    resultat = _calcular(versions=[versio])
    assert resultat.projeccio.iloc[1].oci_condicionat_eur is None
    h3 = resultat.projeccio.query("finestra == 'acumulada' and horitzo == 3").iloc[0]
    assert h3.mesos_amb_limit == 1
    assert h3.subtotal_limits_oci_eur is None
    assert h3.oci_condicionat_eur == 21


def _rang(serie, punt, estat="rang_empiric_orientatiu"):
    return dict(serie=serie, finestra="mensual", horitzo=1, nivell_solicitat_pct=80, origen=ORIGEN,
                mes_inici=MESOS[0], mes_final=MESOS[0], prediccio_puntual_eur=punt, estat_incertesa=estat,
                protocol="protocol_T32", nivell_nominal_pct=None, interval_inferior_eur=None,
                interval_superior_eur=None, rang_inferior_eur=punt - 2, rang_superior_eur=punt + 3)


def test_rangs_t32_sobre_punts_base_amb_abast_compatible():
    oci, balanc = _rang("oci", 8), _rang("balanc", -3, "sensibilitat_protocol_alternatiu")
    rangs = [oci, balanc, _rang("serveis", 1)]
    parcial = _calcular(limits_actuals=[_fila(COMPRES, 3)], incertesa=rangs)
    assert "oci_base_t32_80_inferior_eur" not in parcial.projeccio
    assert parcial.projeccio.iloc[0].balanc_base_t32_80_estat == "sensibilitat_protocol_alternatiu"
    limits = [_fila(COMPRES, 3), _fila(TRANSFERENCIES, 0), _fila(EXTRAORDINARIS, 4)]
    complet = _calcular(limits_actuals=limits, incertesa=rangs)
    assert complet.projeccio.iloc[0].oci_base_t32_80_inferior_eur == 6
    assert complet.projeccio.iloc[0].oci_condicionat_eur == 4
    assert "rang" not in complet.mensual.columns.to_list()
    with pytest.raises(ValueError, match="punt base"):
        _calcular(limits_actuals=limits, incertesa=[dict(oci, prediccio_puntual_eur=9)])
    with pytest.raises(ValueError, match="Qualificació"):
        _calcular(limits_actuals=limits, incertesa=[dict(oci, nivell_nominal_pct=80)])


def test_punt_absent_o_limit_fora_emissio_deixa_projeccio_indeterminada():
    base, punts = _dades()
    punts[MESOS[0], COMPRES] = None
    for limits in ([_fila(COMPRES, 0)], [_fila(EXTRAORDINARIS, 2)], [_fila("Lleure", 3)]):
        resultat = _calcular(base_i_punts=(base, punts), limits_actuals=limits)
        assert resultat.projeccio.iloc[0].oci_condicionat_eur is None
        assert resultat.projeccio.query("finestra == 'acumulada'").despeses_condicionades_eur.isna().all()
    base["mensual", 1]["balanc_eur"] = None
    sense_base = _calcular(base_i_punts=(base, punts), objectiu=ObjectiuExcedent("mensual", 1, Decimal(0)))
    assert sense_base.projeccio.iloc[0].ajust_global_necessari_eur is None
