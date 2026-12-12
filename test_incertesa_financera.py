"""Contracte sintètic de FIN-B06-T32 sense fonts privades."""

from datetime import date
from decimal import Decimal, localcontext

import pandas as pd
import pytest

from incertesa_financera import (
    ALTERNATIU, DESENVOLUPAMENT, HORITZONS, NATIU, PARCIAL, VALIDACIO,
    calibratge_i_validacio, emetre_incertesa, errors_aparellats, referencies_lloguer,
    resum_dependencia, resum_errors,
)
from previsio_financera import FontRegistre
from test_diagnostic_ingressos import moviment


def _cas(mes, h=1, *, fase=DESENVOLUPAMENT, origen=None):
    mes = pd.Period(mes, freq="M")
    return dict(origen=origen or (mes - h).start_time.date(), mes_inici=mes - h + 1, mes_final=mes,
                finestra="mensual" if h == 1 else "acumulada", horitzo=h, fase=fase)


def _cohort(mesos, h=1):
    return [dict(**_cas(m, h), error_eur=Decimal(i)) for i, m in enumerate(mesos)]


def test_lloguer_r1_preserva_concurrencia_signes_i_disponibilitat():
    def fila_lloguer(mes, import_, **camps):
        return moviment(mes, import_, concepte="Concepte sintètic", categoria="Lloguer", Tipus="Fixe", **camps)

    files = [
        fila_lloguer("2024-01", "-10.01", id_moviment="a"),
        fila_lloguer("2024-01", "-10.01", id_moviment="b"),
        fila_lloguer("2024-01", "8.02"),
        fila_lloguer("2024-12", "-24", data_disponibilitat="2025-02-02"),
        fila_lloguer("2025-01", "-36"),
    ]
    dades = pd.DataFrame(files).fillna("").to_csv(index=False).encode("utf-8")
    font = FontRegistre.des_de_csv(dades, captura="2025-04-01")
    claus = [(date(2025, 2, dia), pd.Period("2025-03")) for dia in (1, 2)]
    mensuals = {clau: {"lloguer_real_eur": Decimal("-0.113")} for clau in claus}
    cobertura = {"r1": ["2024-01", "2025-02"], "exclusions_r1": []}
    fixe = {"exclusions": [], "signe_registre": -1}

    traca, punts = referencies_lloguer(font, mensuals, cobertura, fixe, lambda *_: None)
    assert dict(punts) == {claus[0]: (Decimal(1), Decimal("-0.113")), claus[1]: (Decimal(3), Decimal("-0.113"))}
    assert traca.tall_r1.astype(str).tolist() == ["2024-12"] * 2
    assert traca.mesos_admissibles.tolist() == [12, 12]
    limitat = dict(cobertura, exclusions_r1=["2024-07"])
    traca, punts = referencies_lloguer(font, mensuals, limitat, fixe, lambda *_: None)
    assert traca.estat_punt.eq("cobertura_r1_insuficient").all()
    assert all(punt is None for punt, _ in punts.values())


def test_finestres_conjuntes_signes_decimal_i_absencies():
    cas = _cas("2025-04", 3)
    fila = dict(**cas, **{f"{p}_error_eur": None for p in ("lloguer", "fixe", "despeses", "balanc")},
                **{f"{p}_disponibilitat": "proxy_R1"
                   for p in ("ingressos", "oci", "serveis", "lloguer", "fixe", "despeses", "balanc")},
                ingressos_error_eur=Decimal("3.000000000000000000000000000000001"),
                oci_error_eur=Decimal("-1"), serveis_error_eur=Decimal("6"))
    claus = [(cas["origen"], m) for m in pd.period_range(cas["mes_inici"], cas["mes_final"])]
    lloguer = {c: (Decimal("10.11"), Decimal("11.11")) for c in claus}
    particio = dict.fromkeys(claus, True)
    with localcontext(prec=75):
        conjunt, mostres, _ = errors_aparellats([fila], particio, lloguer)
        assert conjunt.balanc_alternatiu_error_eur.item() == Decimal("1.000000000000000000000000000000001")
        assert conjunt.balanc_sense_lloguer_error_eur.item() == Decimal("-1.999999999999999999999999999999999")
        assert conjunt.fixe_alternatiu_error_eur.item() == Decimal(3)
        resum = resum_errors(mostres, {})
        balanc = resum.query("protocol == @ALTERNATIU and serie == 'balanc' and finestra == 'acumulada' "
                             "and horitzo == 3 and fase == @DESENVOLUPAMENT")
        assert balanc.casos.item() == balanc.finestres_disjuntes.item() == 1
        assert balanc["q0.50_eur"].item() == conjunt.balanc_alternatiu_error_eur.item()
        assert balanc.mae_eur.item() == balanc.rmse_eur.item() == balanc.biaix_eur.item() == conjunt.balanc_alternatiu_error_eur.item()
        sense_mes, _, _ = errors_aparellats([fila], particio, {c: lloguer[c] for c in claus[:2]})
        assert sense_mes.balanc_alternatiu_error_eur.item() is None
        assert sense_mes.balanc_sense_lloguer_error_eur.item() is not None
        sense_particio, _, _ = errors_aparellats([fila], {**particio, claus[1]: False}, lloguer)
        assert sense_particio.tres_components_puntuables.item()
        assert sense_particio.balanc_sense_lloguer_error_eur.item() is None
        assert sense_particio.balanc_alternatiu_error_eur.item() is None


def test_dependencia_partida_mostra_aparellada_i_disjunta():
    casos = []
    for i, mes in enumerate(pd.period_range("2024-01", periods=8, freq="M")):
        cas = dict(**_cas(mes), ingressos=Decimal(i), oci=Decimal(-i), serveis=Decimal(0))
        casos.extend([cas, dict(cas, origen=cas["origen"].replace(day=2), oci=Decimal(i * 100))])
    model = {(DESENVOLUPAMENT, "mensual", 1, PARCIAL, "proxy_R1"): casos}
    resultat = resum_dependencia(model).query("protocol == @PARCIAL and disponibilitat == 'proxy_R1' and "
                                              "horitzo == 1 and fase == @DESENVOLUPAMENT")
    assert set(resultat.casos) == {16}
    assert set(resultat.finestres_disjuntes) == {8}
    inversa = resultat.query("component_b == 'oci'").iloc[0]
    assert inversa.pearson == -1 and inversa.covariancia_eur2 == -6
    assert set(resultat.loc[resultat.component_b.eq("serveis"), "estat"]) == {"variancia_zero"}
    model[(DESENVOLUPAMENT, "mensual", 1, PARCIAL, "proxy_R1")] = casos[:14]
    resultat = resum_dependencia(model)
    assert resultat.pearson.isna().all()


def test_calibratge_per_fase_tall_nominal_i_solapament():
    clau = "mensual", 1, NATIU, "serveis", "proxy_R1"
    dev = _cohort(pd.period_range("2025-07", "2026-02", freq="M"))
    val = [dict(**_cas("2026-05", fase=VALIDACIO), error_eur=Decimal(8)),
           dict(**_cas("2026-06", fase=VALIDACIO), error_eur=Decimal(0))]
    acumulada = _cohort(pd.period_range("2024-03", periods=18, freq="M"), h=3)
    clau_ac = "acumulada", 3, NATIU, "serveis", "proxy_R1"
    mostres = {(DESENVOLUPAMENT, *clau): dev, (VALIDACIO, *clau): val, (DESENVOLUPAMENT, *clau_ac): acumulada}
    models, contrast = calibratge_i_validacio(mostres, date(2026, 12, 11))
    assert models[*clau, 80]["ajust_inferior_eur"] == -7
    assert models[*clau, 80]["ajust_superior_eur"] == 0
    assert models[*clau, 95]["ajust_inferior_eur"] is None
    assert models[*clau_ac, 80]["residus_elegibles"] == 18
    assert models[*clau_ac, 80]["finestres_disjuntes"] == 6
    assert models[*clau_ac, 80]["ajust_inferior_eur"] is None
    resultat = contrast.query("finestra == 'mensual' and horitzo == 1 and protocol == @NATIU and serie == 'serveis' "
                              "and disponibilitat == 'proxy_R1' and nivell_solicitat_pct == 80").iloc[0]
    assert resultat.casos_amb_error == resultat.casos_amb_rang == 2
    assert resultat.dins == resultat.per_sota == 1 and resultat.per_sobre == 0
    assert resultat.cobertura_observada == Decimal("0.5")
    models_primer, _ = calibratge_i_validacio(mostres, date(2026, 3, 31))
    assert models_primer[*clau, 80]["residus_elegibles"] == 7
    assert models_primer[*clau, 80]["ajust_inferior_eur"] is None


@pytest.mark.parametrize("punt_serveis", ["", "8.170000000000000000000000000002"])
def test_emissio_protegeix_punts_i_no_suma_rangs(punt_serveis):
    h1 = _cohort(pd.period_range("2021-01", periods=42, freq="M"))
    origen = date(2026, 12, 11)
    mostres = {(DESENVOLUPAMENT, "mensual", 1, NATIU, s, "proxy_R1"): h1 for s in ("serveis", "oci", "ingressos")}
    models, _ = calibratge_i_validacio(mostres, origen)
    operatives = {clau: dict(mes_inici=pd.Period("2027-01"), mes_final=pd.Period("2027-01"),
                            serveis_eur=punt_serveis, ingressos_eur="12.2", lloguer_eur="2", fixe_eur="8",
                            oci_eur="-1", despeses_eur="7", balanc_eur="5.2") for clau in HORITZONS}
    with localcontext(prec=50):
        resultat = emetre_incertesa(operatives, models, origen)
    assert len(resultat) == 210 and resultat.nivell_nominal_pct.isna().all()
    assert resultat.interval_inferior_eur.isna().all() and resultat.interval_superior_eur.isna().all()
    assert resultat.query("serie in ['balanc', 'despeses', 'fixe']").rang_inferior_eur.isna().all()
    h1_80 = resultat.query("finestra == 'mensual' and horitzo == 1 and nivell_solicitat_pct == 80")
    assert h1_80.query("serie == 'ingressos'").estat_incertesa.item() == "sensibilitat_protocol_alternatiu"
    serveis = h1_80.query("serie == 'serveis'").iloc[0]
    assert serveis.prediccio_puntual_eur == punt_serveis
    if punt_serveis:
        assert serveis.rang_inferior_eur == Decimal("-32.829999999999999999999999999998")
        assert serveis.estat_incertesa == "rang_empiric_orientatiu"
    else:
        assert serveis.rang_inferior_eur is None and serveis.estat_incertesa == "prediccio_absent"
