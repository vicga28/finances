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


MOTORS = ("ingressos", "fixe", "oci")
SERIES = (*MOTORS, "balanc")
CAMPS_DETALL = (
    "origen", "mes_inici", "mes_final", "finestra", "fase", "horitzo",
    *(f"{motor}_{camp}" for motor in MOTORS for camp in
      ("prediccio_eur", "real_eur", "abast_comparable", "disponibilitat", "error_eur")),
    "ingressos_i_oci_puntuables", "balanc_disponibilitat", "balanc_prediccio_eur", "balanc_real_eur", "balanc_error_eur",
)
CAMPS_MESURES = (
    "fase", "finestra", "horitzo", "serie", "disponibilitat", "casos", "casos_amb_suport", "puntuables",
    "amb_parella_ingressos_oci", "aparellats_amb_balanc", "mae_eur", "rmse_eur", "biaix_eur",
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
        if (clau in index or not 1 <= h <= HORITZO or base - 2 != punt.tall
                or data_iso(punt.referencia) != referencia or punt.disponibilitat not in {"acreditada", "proxy_R1"}
                or mes > pd.Period(referencia, freq="M") - 2 and _import(punt.real) is not None):
            raise ValueError("Clau o política de puntuació incompatible")
        if _fase(mes) is not None:
            index[clau] = punt
    return index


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
    errors_complets = all(fila[f"{motor}_error_eur"] is not None for motor in MOTORS)
    fila["ingressos_i_oci_puntuables"] = all(fila[f"{m}_error_eur"] is not None for m in ("ingressos", "oci"))
    fila["balanc_disponibilitat"] = (
        "absent" if not errors_complets else "proxy_R1"
        if any(fila[f"{motor}_disponibilitat"] == "proxy_R1" for motor in MOTORS) else "acreditada")
    for nom in ("prediccio", "real", "error"):
        camp = f"{nom}_eur"
        fila[f"balanc_{camp}"] = (
            fila[f"ingressos_{camp}"] - fila[f"fixe_{camp}"] - fila[f"oci_{camp}"] if errors_complets else None
        )
    return fila


def avaluar_finances(*, ingressos=(), fixe=(), oci=(), referencia):
    """Uneix detall verificat. Un error de balanç exigeix els tres errors del mateix cas."""
    referencia = data_iso(referencia)
    if referencia is None:
        raise ValueError("Cal una referència de puntuació comuna")
    indexs = {m: _indexar(punts, referencia) for m, punts in zip(MOTORS, (ingressos, fixe, oci))}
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
            for serie in SERIES:
                mostres[fila["fase"], fila["finestra"], fila["horitzo"], serie].append(fila)
        resum = []
        for (fase, finestra, h, serie), grup in sorted(mostres.items()):
            camp = f"{serie}_error_eur"
            for nivell in ("acreditada", "proxy_R1"):
                elegibles = [f for f in grup if f[f"{serie}_disponibilitat"] == nivell]
                errors = [f[camp] for f in elegibles if f[camp] is not None]
                comuns = sum(f[camp] is not None and f["balanc_error_eur"] is not None
                             and f["balanc_disponibilitat"] == nivell for f in elegibles)
                parells = sum(f[camp] is not None and f["ingressos_i_oci_puntuables"] for f in elegibles)
                mae, rmse, biaix = _errors(errors)
                resum.append(dict(fase=fase, finestra=finestra, horitzo=h, serie=serie, disponibilitat=nivell,
                                  casos=len(grup), casos_amb_suport=len(elegibles), puntuables=len(errors),
                                  amb_parella_ingressos_oci=parells, aparellats_amb_balanc=comuns,
                                  mae_eur=mae, rmse_eur=rmse, biaix_eur=biaix))
    return pd.DataFrame(files, columns=CAMPS_DETALL), pd.DataFrame(resum, columns=CAMPS_MESURES)
