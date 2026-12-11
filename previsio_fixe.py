"""Composició dels punts operatius de Fixe en EUR i amb sortides positives."""

from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from configuracio_obligacions import clau_etiqueta, data_iso
from previsio_lloguer import PrevisioLloguer
from previsio_serveis import PrevisioServeis


CATEGORIES = {"lloguer": "Lloguer", "serveis": "Serveis"}


@dataclass(frozen=True)
class PrevisioFixe:
    mensual: pd.DataFrame
    acumulats: pd.DataFrame
    categories_no_cobertes: tuple[str, ...]
    inventari_verificat: bool
    lloguer: PrevisioLloguer
    serveis: PrevisioServeis


def _alinear(taula, origen, mesos, *, camp_origen, camp_horitzo):
    claus = pd.MultiIndex.from_arrays(
        [taula[camp_horitzo], pd.PeriodIndex(taula["mes_objectiu"], freq="M")],
        names=["horitzo", "mes_objectiu"],
    )
    esperades = pd.MultiIndex.from_arrays([range(1, len(mesos) + 1), mesos], names=claus.names)
    if (taula[camp_origen].map(data_iso).ne(origen).any() or not claus.is_unique
            or len(claus) != len(esperades) or not esperades.isin(claus).all()):
        raise ValueError("Claus mensuals incompatibles amb l'origen i l'horitzó")
    return taula.set_axis(claus).reindex(esperades)


def _import(valor):
    if pd.isna(valor):
        return None
    quantitat = Decimal(str(valor))
    if not quantitat.is_finite():
        raise ValueError("Cal un import finit en EUR")
    return quantitat


def _sumar(valors, complet):
    coneguts = [valor for valor in valors if valor is not None]
    subtotal = sum(coneguts, Decimal("0")) if coneguts else None
    return {
        "import_eur": subtotal if complet else None,
        "subtotal_conegut_eur": subtotal,
        "estat": "complet" if complet else "parcial" if coneguts else "absent",
    }


def compondre_fixe(lloguer, serveis, *, categories_fixe, inventari_verificat):
    """Alinea emissions R1. Un inventari verificat ha de cobrir l'abast de Fixe."""
    ll, sv = lloguer.configuracio, serveis.configuracio
    origen, horitzo = data_iso(ll["origen"]), ll["horitzo"]
    # El contracte de Serveis fixa EUR i sortides positives de registre.
    # El signe configurable de Lloguer s'aplica al registre, no a la sortida.
    if (origen is None or origen != data_iso(sv["data_origen"]) or horitzo != sv["horitzo_meses"]
            or type(horitzo) is not int or not 1 <= horitzo <= 12
            or ll["politica_moviments"] != sv["politica_completesa"] or ll["politica_moviments"] != "R1"
            or ll["moneda"] != "EUR" or ll["signe_sortida"] not in (-1, 1)
            or ll["objectiu"] != "mes_previst_sortida_bancaria"):
        raise ValueError("Emissions incompatibles amb el contracte de Fixe")

    mesos = pd.period_range(pd.Period(origen, freq="M") + 1, periods=horitzo, freq="M")
    lloguer_mensual = _alinear(lloguer.conjunt, origen, mesos, camp_origen="origen", camp_horitzo="horitzo")
    serveis_mensual = _alinear(serveis.conjunt, origen, mesos, camp_origen="data_origen", camp_horitzo="horitzo_meses")
    no_cobertes = tuple(sorted({clau_etiqueta(cat) for cat in categories_fixe} - CATEGORIES.keys()))
    ambit_complet = inventari_verificat and not no_cobertes
    abast = "categories_no_cobertes" if no_cobertes else "verificat" if ambit_complet else "inventari_no_verificat"
    metadades = dict(origen=origen, politica="R1", moneda="EUR", convencio_signe="sortides_positives",
                    estat_abast=abast)

    mensual = []
    for (h, mes), llog, serv in zip(lloguer_mensual.index, lloguer_mensual.itertuples(), serveis_mensual.itertuples()):
        punt_ll, punt_sv = _import(llog.import_eur), _import(serv.prediccio_eur)
        conegut_ll = punt_ll if punt_ll is not None else _import(llog.subtotal_conegut_eur)
        conegut_sv = punt_sv if punt_sv is not None else _import(serv.import_parcial_conegut_eur)
        mensual.append({
            **metadades, "horitzo": h, "mes_objectiu": mes,
            "lloguer_eur": punt_ll, "lloguer_conegut_eur": conegut_ll, "estat_lloguer": llog.estat,
            "serveis_eur": punt_sv, "serveis_conegut_eur": conegut_sv, "estat_serveis": serv.estat,
            **_sumar((conegut_ll, conegut_sv), ambit_complet and punt_ll is not None and punt_sv is not None),
        })

    acumulats = []
    for h in (3, 6, 12):
        finestra = mensual[:h]
        acumulat = {**metadades, "horitzo": h, "mes_inici": mesos[0], "mes_final": mesos[0] + h - 1,
                    "mesos_projectats": len(finestra)}
        for categoria in CATEGORIES:
            resum = _sumar(
                (fila[f"{categoria}_conegut_eur"] for fila in finestra),
                len(finestra) == h and all(fila[f"{categoria}_eur"] is not None for fila in finestra),
            )
            acumulat.update({f"{categoria}_eur": resum["import_eur"],
                             f"{categoria}_conegut_eur": resum["subtotal_conegut_eur"],
                             f"estat_{categoria}": resum["estat"]})
        acumulat.update(_sumar(
            (fila["subtotal_conegut_eur"] for fila in finestra),
            len(finestra) == h and all(fila["estat"] == "complet" for fila in finestra),
        ))
        acumulats.append(acumulat)

    return PrevisioFixe(pd.DataFrame(mensual), pd.DataFrame(acumulats), no_cobertes, inventari_verificat,
                        lloguer, serveis)
