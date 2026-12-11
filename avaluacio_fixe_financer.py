"""Reconstrucció de Fixe sobre la població i les claus de l'avaluació financera."""

from collections import defaultdict
from decimal import Decimal
from statistics import median

import pandas as pd

from avaluacio_financera import PuntAvaluacio
from conciliacio_lloguer import duplicats_potencials_lloguer, normalitzar_lloguer
from configuracio_obligacions import clau_etiqueta, data_iso, mes_iso
from diagnostic_fixe import _mes_aproximat
from historic_lloguer import _mes_registre
from historic_pagaments import DATA_INICI_PRIORITARI, construir_historic_pagaments
from normalitzacio_moviments import SERVEIS_CANONICS
from prediccio_pagaments import BASELINES_SERVEIS
from previsio_fixe import CATEGORIES, _import, _moviments_serveis, validar_registre_fixe
from previsio_serveis import predir_serveis


ZERO = Decimal(0)
CADENCIES = (1, 2, 3, 4, 6, 12)
CAMPS_TRACA = (
    "origen", "mes_objectiu", "tall_nominal_r1", "darrer_mes_admes_serveis", "referencia_real", "serie",
    "metode", "disponibilitat", "prediccio_eur", "real_eur", "estat_punt", "estat_real", "compatible_balanc",
    "conceptes_observats", "conceptes_amb_cadencia", "conceptes_inactius", "mes_darrer_rebut_admes",
)


def _per_concepte(registres, tall):
    agrupats, sense_data = defaultdict(lambda: defaultdict(list)), set()
    for fila in registres:
        clau = clau_etiqueta(fila.concepte)
        if fila.data_registre is None:
            sense_data.add(clau)
        else:
            mes = pd.Period(fila.data_registre, freq="M")
            if mes <= tall and fila.motiu != "mes_exclos":
                agrupats[clau][mes].append(fila)
    return agrupats, sense_data


def _serie_lloguer(per_mes, fins, coberts, duplicats, signe):
    ultims = sorted(per_mes)[-1]
    if ultims <= fins - 13 and all(m in coberts for m in pd.period_range(fins - 12, fins, freq="M")):
        return "inactiu_inferit", None, None, ultims
    candidats = []
    for mes, files in sorted(per_mes.items()):
        historial = _mes_registre(mes, files, duplicats, signe, mes in coberts, False, False)
        if historial.candidat is not None:
            candidats.append((mes, historial.candidat))
        elif historial.tipus in {"ambigu", "exclos"} and mes >= fins - 12:
            return "registre_ambigu", None, None, ultims
    if len(candidats) < 3:
        return "cadencia_sense_suport", None, None, ultims
    (primer, a), (segon, b), (darrer, c) = candidats[-3:]
    pas = darrer.ordinal - segon.ordinal
    if (pas not in CADENCIES or segon - pas != primer or darrer + pas <= fins
            or any(m not in coberts for m in pd.period_range(primer, fins, freq="M"))):
        return "cadencia_sense_suport", None, None, darrer
    # Dues quotes noves concordants passen al nivell estimat. Els rebuts
    # espaiats, amb fase acreditada pel registre, usen el darrer rebut.
    valor = c if pas > 1 or b == c else median((a, b, c))
    return "cadencia_inferida", pas, valor, darrer


def _punts_lloguer(registres, tall, coberts, signe, mesos):
    agrupats, sense_data = _per_concepte(registres, tall)
    duplicats = duplicats_potencials_lloguer(registres)
    perfils = [_serie_lloguer(files, tall, coberts, duplicats, signe) for files in agrupats.values()]
    cadencies = [p for p in perfils if p[0] == "cadencia_inferida"]
    inactius = sum(p[0] == "inactiu_inferit" for p in perfils)
    motiu = ("registre_ambigu" if sense_data or "" in agrupats else
             "abast_o_cadencia_sense_suport" if not cadencies or len(cadencies) + inactius != len(perfils)
             else "cadencia_inferida")
    suport = dict(conceptes_observats=len(perfils), conceptes_amb_cadencia=len(cadencies), conceptes_inactius=inactius,
                  mes_darrer_rebut_admes=max((p[3] for p in cadencies), default=None))
    punts = {mes: sum((v for _, pas, v, darrer in cadencies if (mes.ordinal - darrer.ordinal) % pas == 0), ZERO)
             if motiu == "cadencia_inferida" else None for mes in mesos}
    return punts, motiu, suport


def _reals_lloguer(registres, tall, signe, coberts):
    agrupats, sense_data = _per_concepte(registres, tall)
    duplicats = duplicats_potencials_lloguer(registres)
    reals = {}
    for mes in coberts:
        files = [fila for grup in agrupats.values() for fila in grup.get(mes, ())]
        qualitat = not sense_data and all(f.estat == "admissible" and f.referencia_fila not in duplicats for f in files)
        if qualitat:
            reals[mes] = sum((f.import_signat_eur for f in files), ZERO) * signe
    return reals


def _reals_serveis(moviments, cobertura, referencia):
    historic = construir_historic_pagaments(moviments, data_referencia=referencia, aplicar_correccions=False)
    files = historic["moviments_individuals"]
    tipus, categoria = (files[c].map(clau_etiqueta) for c in ("Tipus", "Categoria"))
    serveis = tipus.eq("fixe") & categoria.eq("serveis")
    detectat = files["servei"].isin(SERVEIS_CANONICS)
    data = files["data_registre_efectiva"]
    mes = data.dt.to_period("M")
    aproximats = pd.Series((_mes_aproximat(a, m) for a, m in zip(files["Any"], files["Mes"])), index=files.index)
    mes = mes.where(data.notna(), aproximats)
    disponible = data.notna() & data.le(pd.Timestamp(referencia))
    if "data_disponibilitat" in files:
        data_disponible = pd.to_datetime(files["data_disponibilitat"], errors="coerce", format="mixed")
        disponible &= data_disponible.ge(data) & data_disponible.le(pd.Timestamp(referencia))
    # Un ingrés associat ja entra a Income. El predictor de Serveis suma les
    # sortides brutes; una sortida identificada en una altra categoria se solaparia.
    incompatible = serveis.ne(detectat & tipus.eq("fixe")) | (tipus.eq("fixe") & ~categoria.isin(CATEGORIES))
    imports = files["import_original"].map(lambda v: _import(v) if v not in ("", "import_invalid") else None)
    problematics = ((serveis | detectat) & (~disponible | imports.isna())) | (serveis & ~detectat)
    vals = defaultdict(list)
    for m, valor in zip(mes.loc[detectat & tipus.eq("fixe")], imports.loc[detectat & tipus.eq("fixe")]):
        if pd.notna(m) and valor is not None:
            vals[m].append(valor.copy_abs())
    reals, particio = {}, {}
    for m in cobertura:
        if m < DATA_INICI_PRIORITARI.to_period("M"):
            continue
        particio[m] = not (incompatible & (mes.eq(m) | mes.isna())).any()
        if not (problematics & (mes.eq(m) | mes.isna())).any():
            reals[m] = sum(vals[m], ZERO)
    return reals, particio


def reconstruir_fixe(font, claus, referencia, *, rang_lloguer, opcions, config_serveis):
    """Reconstrueix Serveis amb DEC-054 i una referència proxy de Lloguer sense obligacions actuals."""
    registre = font.registre
    lloguer = registre.rename(columns={"data_disponibilitat": "disponible_des_de"})
    serveis = _moviments_serveis(registre)
    signe = opcions["signe_registre_lloguer"]
    exclosos = {mes_iso(m) for m in opcions["mesos_exclosos"]}
    topall_real = min(pd.Period(referencia, freq="M") - 2, pd.Period(font.captura, freq="M") - 1)
    visible_real = font.disponible is None or font.disponible <= referencia
    coberts_ll = (set(pd.period_range(rang_lloguer[0], min(rang_lloguer[1], topall_real), freq="M")) - exclosos
                  if rang_lloguer[0] is not None and visible_real else set())
    complet = opcions["complet"]
    coberts_sv = set()
    if complet and visible_real and data_iso(complet.disponible_des_de) <= referencia:
        coberts_sv = set(pd.period_range(DATA_INICI_PRIORITARI.to_period("M"),
                                        min(mes_iso(complet.fins_mes), topall_real), freq="M"))
        coberts_sv -= exclosos | {mes_iso(m) for m in complet.mesos_exclosos}
    reals_ll = _reals_lloguer(normalitzar_lloguer(lloguer, referencia, topall_real, font.disponible, exclosos,
                                                signe, captura_snapshot=font.captura, auditar_tardans=True),
                              topall_real, signe, coberts_ll)
    reals_sv, particio = _reals_serveis(serveis, coberts_sv, referencia) if coberts_sv else ({}, {})
    dates, disponibilitats, ordinals = validar_registre_fixe(registre, font.captura, font.disponible)
    tipus = registre["Tipus"].map(clau_etiqueta)
    no_modelat = (~tipus.isin({"fixe", "oci", "income", "estalvi"})
                  | (tipus.eq("fixe") & ~registre["Categoria"].map(clau_etiqueta).isin(CATEGORIES)))
    by_origin, punts_ll, punts_sv, traca = defaultdict(set), [], [], []
    for origen, mes in claus:
        by_origin[origen].add(mes)
    contracte_sv = {c: tuple(m) for c, m in config_serveis["models"].items()}
    if contracte_sv != BASELINES_SERVEIS or config_serveis["politica_completesa"] != "R1":
        raise ValueError("Models o política de Serveis incompatibles amb l'emissió operativa")
    for origen, mesos in sorted(by_origin.items()):
        base = pd.Period(origen, freq="M")
        tall = base - 2
        fi_ll = min(tall, pd.Period(font.captura, freq="M") - 1)
        historics = normalitzar_lloguer(lloguer, origen, fi_ll, font.disponible, exclosos, signe,
                                        captura_snapshot=font.captura)
        previsio_ll, motiu_ll, suport = _punts_lloguer(historics, fi_ll, coberts_ll, signe, mesos)
        previsio_sv = predir_serveis(
            serveis, origen=origen, horitzo=max(m.ordinal - base.ordinal for m in mesos), politica="R1",
            snapshot_data_captura=font.captura, snapshot_disponible_des_de=font.disponible,
            mesos_exclosos=exclosos, completesa=complet, correccions=opcions["correccions"],
        )
        index_sv = {f.mes_objectiu.to_period("M"): f for f in previsio_sv.conjunt.itertuples()}
        data_origen = pd.Timestamp(origen)
        visible = disponibilitats.isna() | disponibilitats.le(data_origen)
        abast_origen = not (no_modelat & visible & (dates.isna() | dates.le(data_origen))
                            & ~ordinals.gt(tall.year * 12 + tall.month)).any()
        exclosos_sv = previsio_sv.configuracio["mesos_exclosos"]
        acreditada_sv = (
            (font.captura <= origen or "data_disponibilitat" in serveis)
            and (font.disponible is None or font.disponible <= origen) and not exclosos_sv
        )
        nivell_sv = "acreditada" if acreditada_sv else "proxy_R1"
        tall_efectiu_sv = previsio_sv.mensual["darrer_mes_admes_politica"].dropna().max()
        for mes in sorted(mesos):
            fila_sv = index_sv[mes]
            punt_sv = _import(fila_sv.prediccio_eur)
            objectiu_no_modelat = no_modelat & (ordinals.eq(mes.year * 12 + mes.month) | ordinals.isna())
            particio_ok = abast_origen and particio.get(mes, True) and not objectiu_no_modelat.any()
            punts_ll.append(PuntAvaluacio(origen, mes, tall, referencia, previsio_ll[mes], reals_ll.get(mes), True, "proxy_R1"))
            punts_sv.append(PuntAvaluacio(origen, mes, tall, referencia, punt_sv, reals_sv.get(mes), True,
                                          nivell_sv, particio_ok))
            for serie, metode, nivell, prediccio, reals, coberts, estat in (
                ("lloguer", "cadencia_observable_R1", "proxy_R1", previsio_ll[mes], reals_ll, coberts_ll, motiu_ll),
                ("serveis", "motor_operatiu_R1", nivell_sv, punt_sv, reals_sv, coberts_sv, "disponible" if punt_sv is not None
                 else "algun_servei_sense_punt"),
            ):
                traca.append(dict(origen=origen, mes_objectiu=mes, tall_nominal_r1=tall, referencia_real=referencia,
                                  darrer_mes_admes_serveis=tall_efectiu_sv.to_period("M") if pd.notna(tall_efectiu_sv) else None,
                                  serie=serie, metode=metode, disponibilitat=nivell, prediccio_eur=prediccio,
                                  real_eur=reals.get(mes), estat_punt=estat,
                                  estat_real="disponible" if mes in reals else "registre_ambigu" if mes in coberts
                                  else "cobertura_insuficient",
                                  compatible_balanc=particio_ok, **(suport if serie == "lloguer" else {})))
    return punts_ll, punts_sv, pd.DataFrame(traca, columns=CAMPS_TRACA)
