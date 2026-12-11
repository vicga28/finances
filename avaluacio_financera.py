"""Avaluació aparellada de punts R1 sobre finestres de registre."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import localcontext

import pandas as pd

from configuracio_obligacions import data_iso
from diagnostic_ingressos import _fase
from diagnostic_oci import _errors
from previsio_financera import FINESTRES, HORITZO, _precisio, _suma
from previsio_fixe import _import


PARTIDES_AVALUACIO = ("ingressos", "lloguer", "serveis", "fixe", "oci", "despeses", "balanc")
CAMPS_DETALL = (
    "origen", "mes_inici", "mes_final", "finestra", "fase", "horitzo",
    *(f"{motor}_{camp}" for motor in PARTIDES_AVALUACIO for camp in
      ("prediccio_eur", "real_eur", "abast_comparable", "disponibilitat", "error_eur")),
    "ingressos_i_oci_puntuables",
)
CAMPS_MESURES = (
    "fase", "finestra", "horitzo", "serie", "disponibilitat", "casos", "casos_amb_suport", "puntuables",
    "amb_parella_ingressos_oci", "aparellats_amb_balanc", "mesos_objectiu_diferents", "finestres_disjuntes",
    "mesos_objectiu_diferents_aparellats", "finestres_disjuntes_aparellades",
    "mae_eur", "rmse_eur", "biaix_eur", "mae_aparellat_eur", "rmse_aparellat_eur", "biaix_aparellat_eur",
)


@dataclass(frozen=True)
class PuntAvaluacio:
    origen: date
    mes: pd.Period
    tall: pd.Period
    referencia: date
    prediccio: object
    real: object
    abast_comparable: bool
    disponibilitat: str
    compatible_balanc: bool = True


def punts_r1(detall, font, referencia, *, cobertura_proxy=False):
    """Etiqueta la reconstrucció quan la còpia o la cobertura és posterior."""
    for origen, mes, punt, real, abast in detall:
        nivell = "proxy_R1" if font.captura > origen or cobertura_proxy else "acreditada"
        yield PuntAvaluacio(origen, mes, pd.Period(origen, freq="M") - 2, data_iso(referencia),
                            punt, real, bool(abast), nivell)


def _indexar(punts, referencia):
    index = {}
    for punt in punts:
        origen = data_iso(punt.origen)
        if origen is None:
            raise ValueError("Origen d'avaluació absent")
        base = pd.Period(origen, freq="M")
        mes = pd.Period(punt.mes, freq="M")
        h = mes.ordinal - base.ordinal
        clau = origen, mes
        if (clau in index or not 1 <= h <= HORITZO or base - 2 != punt.tall or origen > referencia
                or data_iso(punt.referencia) != referencia or punt.disponibilitat not in {"acreditada", "proxy_R1"}
                or mes > pd.Period(referencia, freq="M") - 2 and _import(punt.real) is not None):
            raise ValueError("Clau o política de puntuació incompatible")
        if _fase(mes) is not None:
            index[clau] = punt
    return index


def _derivada(fila, nom, parts, signes, *, compatible=True):
    nivells = [fila[f"{p}_disponibilitat"] for p in parts]
    comparable = compatible and all(fila[f"{p}_abast_comparable"] for p in parts)
    fila[f"{nom}_abast_comparable"] = comparable
    fila[f"{nom}_disponibilitat"] = ("absent" if "absent" in nivells else
                                     "proxy_R1" if "proxy_R1" in nivells else "acreditada")
    for camp in ("prediccio", "real"):
        valors = [_import(fila[f"{p}_{camp}_eur"]) for p in parts]
        fila[f"{nom}_{camp}_eur"] = (
            _suma([v * s if v is not None else None for v, s in zip(valors, signes)]) if compatible else None
        )
    prediccio, real = fila[f"{nom}_prediccio_eur"], fila[f"{nom}_real_eur"]
    fila[f"{nom}_error_eur"] = prediccio - real if comparable and prediccio is not None and real is not None else None


def _finestra(indexs, origen, mesos, tipus):
    fila = dict(origen=origen, mes_inici=mesos[0], mes_final=mesos[-1], finestra=tipus, fase=_fase(mesos[0]),
                horitzo=mesos[-1].ordinal - pd.Period(origen, freq="M").ordinal)
    for motor, index in indexs.items():
        punts = [index.get((origen, mes)) for mes in mesos]
        complets = all(p is not None for p in punts)
        prediccio = _suma([_import(p.prediccio) for p in punts]) if complets else None
        real = _suma([_import(p.real) for p in punts]) if complets else None
        comparable = complets and all(p.abast_comparable for p in punts)
        nivell = ("absent" if not complets else "proxy_R1" if any(p.disponibilitat == "proxy_R1" for p in punts)
                  else "acreditada")
        fila.update({f"{motor}_prediccio_eur": prediccio, f"{motor}_real_eur": real,
                     f"{motor}_abast_comparable": comparable, f"{motor}_disponibilitat": nivell,
                     f"{motor}_error_eur": prediccio - real if comparable and prediccio is not None
                     and real is not None else None})
    if "fixe" not in indexs:
        serveis_compatibles = all((punt := indexs["serveis"].get((origen, mes))) is not None and punt.compatible_balanc
                                  for mes in mesos)
        _derivada(fila, "fixe", ("lloguer", "serveis"), (1, 1), compatible=serveis_compatibles)
    _derivada(fila, "despeses", ("fixe", "oci"), (1, 1))
    _derivada(fila, "balanc", ("ingressos", "despeses"), (1, -1))
    fila["ingressos_i_oci_puntuables"] = all(fila[f"{m}_error_eur"] is not None for m in ("ingressos", "oci"))
    return fila


def _suport_temporal(files):
    """Nombre de mesos únics i màxim de finestres sense mesos compartits."""
    mesos, disjuntes, darrer = set(), 0, None
    for fila in sorted(files, key=lambda f: f["mes_final"]):
        inici, final = fila["mes_inici"], fila["mes_final"]
        mesos.update(pd.period_range(inici, final, freq="M"))
        if darrer is None or inici > darrer:
            disjuntes += 1
            darrer = final
    return len(mesos), disjuntes


def avaluar_finances(*, ingressos=(), fixe=None, oci=(), lloguer=(), serveis=(), referencia):
    """Uneix punts sobre el mateix origen, objectiu, finestra i referència dels reals."""
    referencia = data_iso(referencia)
    if referencia is None:
        raise ValueError("Cal una referència de puntuació comuna")
    fonts = dict(ingressos=ingressos, oci=oci, lloguer=lloguer, serveis=serveis)
    if fixe is not None:
        if lloguer or serveis:
            raise ValueError("Cal una única font de Fixe per mostra")
        fonts["fixe"] = fixe
    indexs = {m: _indexar(punts, referencia) for m, punts in fonts.items()}
    claus = set().union(*indexs.values())
    imports = [_import(v) for index in indexs.values() for p in index.values() for v in (p.prediccio, p.real)]
    files, mostres = [], defaultdict(list)
    with localcontext() as decimal:
        decimal.prec = _precisio(imports)
        for origen, mes in sorted(claus):
            files.append(_finestra(indexs, origen, [mes], "mensual"))
        for origen in sorted({o for o, _ in claus}):
            base = pd.Period(origen, freq="M")
            for h in FINESTRES:
                mesos = [base + pas for pas in range(1, h + 1)]
                if _fase(mesos[0]) is not None and len({_fase(mes) for mes in mesos}) == 1:
                    files.append(_finestra(indexs, origen, mesos, "acumulada"))
        for fila in files:
            for serie in PARTIDES_AVALUACIO:
                mostres[fila["fase"], fila["finestra"], fila["horitzo"], serie].append(fila)
        resum = []
        for (fase, finestra, h, serie), grup in sorted(mostres.items()):
            camp = f"{serie}_error_eur"
            for nivell in ("acreditada", "proxy_R1"):
                elegibles = [f for f in grup if f[f"{serie}_disponibilitat"] == nivell]
                puntuables = [f for f in elegibles if f[camp] is not None]
                comuns = [f for f in grup if f[camp] is not None and f["balanc_error_eur"] is not None
                          and f["balanc_disponibilitat"] == nivell]
                parells = sum(f["ingressos_i_oci_puntuables"] for f in puntuables)
                mae, rmse, biaix = _errors([f[camp] for f in puntuables])
                mae_a, rmse_a, biaix_a = _errors([f[camp] for f in comuns])
                mesos, disjuntes = _suport_temporal(puntuables)
                mesos_a, disjuntes_a = _suport_temporal(comuns)
                resum.append(dict(fase=fase, finestra=finestra, horitzo=h, serie=serie, disponibilitat=nivell,
                                  casos=len(grup), casos_amb_suport=len(elegibles), puntuables=len(puntuables),
                                  amb_parella_ingressos_oci=parells, aparellats_amb_balanc=len(comuns),
                                  mesos_objectiu_diferents=mesos, finestres_disjuntes=disjuntes,
                                  mesos_objectiu_diferents_aparellats=mesos_a, finestres_disjuntes_aparellades=disjuntes_a,
                                  mae_eur=mae, rmse_eur=rmse, biaix_eur=biaix,
                                  mae_aparellat_eur=mae_a, rmse_aparellat_eur=rmse_a, biaix_aparellat_eur=biaix_a))
    return pd.DataFrame(files, columns=CAMPS_DETALL), pd.DataFrame(resum, columns=CAMPS_MESURES)
