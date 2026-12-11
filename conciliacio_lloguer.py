"""Diagnòstic signat de moviments i aplicació de pagaments acreditats."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pandas as pd

from configuracio_obligacions import clau_etiqueta, data_iso, import_eur, mes_iso, text_cella
from normalitzacio_moviments import preparar_moviments_economics
from temporalitat_registre import limit_captura, validar_dates_captura


_CAMPS_DATA = ("Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Import")
_CAMPS_EVIDENCIA = ("id_moviment", "id_obligacio", "id_carrec", "naturalesa", "disponible_des_de")
_NATURELESES = {"ordinari", "extraordinari", "parcial", "devolucio", "ajust"}
CAMPS_CONCILIACIO = (
    "referencia_fila", "id_moviment", "concepte", "data_registre", "disponible_des_de",
    "import_original", "import_signat_eur", "naturalesa", "estat", "motiu",
    "obligacions_candidates", "carrecs_candidats", "id_carrec", "mes_previst",
    "desplacament_mesos", "aplicat_eur",
)


@dataclass(frozen=True)
class Registre:
    referencia_fila: int
    id_moviment: str
    id_obligacio: str
    id_carrec: str
    concepte: str
    data_registre: date | None
    disponible_des_de: date | None
    import_original: object
    import_signat_eur: Decimal | None
    naturalesa: str
    estat: str
    motiu: str


def _estat_moviment(registre, disponible, mes_registre, tall, exclosos, import_signat, naturalesa):
    if registre is None:
        return "exclos", "data_registre_invalida"
    if disponible is None:
        return "exclos", "disponibilitat_invalida"
    if mes_registre > tall:
        return "exclos", "fora_del_tall_R1"
    if mes_registre in exclosos:
        return "exclos", "mes_exclos"
    if import_signat is None:
        return "exclos", "import_absent_o_invalid"
    if naturalesa and naturalesa not in _NATURELESES:
        return "exclos", "naturalesa_desconeguda"
    return "admissible", ""


def normalitzar_lloguer(
    moviments, origen, tall, disponible_snapshot, mesos_exclosos, signe_sortida, *,
    captura_snapshot=None, auditar_tardans=False,
):
    """Reutilitza el parseig del registre i conserva el valor i signe originals."""
    if type(signe_sortida) is not int or signe_sortida not in {-1, 1}:
        raise ValueError("signe_sortida ha de ser 1 o -1")
    if not moviments.columns.is_unique or not set(_CAMPS_DATA) <= set(moviments.columns):
        raise ValueError("calen les columnes de DATA sense duplicitats")
    disponible_snapshot = data_iso(disponible_snapshot)
    limit = limit_captura(data_iso(captura_snapshot), disponible_snapshot)
    if disponible_snapshot is not None and disponible_snapshot > origen:
        return []
    exclosos = {mes_iso(valor) for valor in mesos_exclosos}
    dades = moviments.reindex(columns=[*_CAMPS_DATA, *_CAMPS_EVIDENCIA]).copy()
    dades["referencia_fila"] = range(1, len(dades) + 1)
    dades = dades.loc[
        dades["Tipus"].map(clau_etiqueta).eq("fixe") & dades["Categoria"].map(clau_etiqueta).eq("lloguer")
    ]
    preparats = preparar_moviments_economics(dades)
    dates = preparats[preparats.attrs["columnes_diagnostiques"]["data"]]
    registres = []
    for data_registre, fila in zip(dates, dades.itertuples(index=False)):
        registre = None if pd.isna(data_registre) else data_registre.date()
        try:
            disponible = data_iso(fila.disponible_des_de) or date.min
        except ValueError:
            disponible = None
        if limit is not None:
            validar_dates_captura(
                limit, registre_posterior=registre is not None and registre > limit,
                disponibilitat_posterior=disponible is not None and disponible > limit,
            )
        if registre is not None and registre > origen:
            continue
        if disponible is not None and disponible > origen:
            # Només per invalidar la completesa del real en l'avaluació. Cap
            # import, identificador o naturalesa tardans entra a la mostra.
            if auditar_tardans and registre is not None and pd.Period(registre, freq="M") <= tall:
                registres.append(Registre(
                    fila.referencia_fila, "", "", "", text_cella(fila.Concepte), registre,
                    None, None, None, "", "exclos", "moviment_tarda",
                ))
            continue
        try:
            # El valor directe conserva la precisió a cèntims i admet decimals amb coma.
            import_signat = import_eur(fila.Import)
        except ValueError:
            import_signat = None
        naturalesa = clau_etiqueta(fila.naturalesa)
        mes_registre = pd.Period(registre, freq="M") if registre is not None else None
        estat, motiu = _estat_moviment(registre, disponible, mes_registre, tall, exclosos, import_signat, naturalesa)
        if registre is not None and disponible is not None and date.min < disponible < registre:
            estat, motiu = "exclos", "disponibilitat_anterior_al_registre"
        registres.append(Registre(
            fila.referencia_fila, text_cella(fila.id_moviment), text_cella(fila.id_obligacio),
            text_cella(fila.id_carrec), text_cella(fila.Concepte), registre,
            None if disponible == date.min else disponible, fila.Import, import_signat,
            naturalesa, estat, motiu,
        ))
    return registres


def _empremta_moviment(registre):
    return (
        registre.data_registre, clau_etiqueta(registre.concepte), registre.import_signat_eur,
    )


def duplicats_potencials_lloguer(registres):
    admissibles = [registre for registre in registres if registre.estat == "admissible"]
    ids = Counter(registre.id_moviment for registre in admissibles if registre.id_moviment)
    empremtes = Counter(_empremta_moviment(registre) for registre in admissibles)
    sense_id = {_empremta_moviment(registre) for registre in admissibles if not registre.id_moviment}
    return {
        registre.referencia_fila for registre in admissibles
        if ids[registre.id_moviment] > 1 or (
            _empremta_moviment(registre) in sense_id and empremtes[_empremta_moviment(registre)] > 1
        )
    }


def _diagnostic(registre, estat, motiu, *, naturalesa="ambigu", obligacions=(), candidats=(), carrec=None):
    mes_previst = carrec.mes_objectiu if carrec else None
    mes_registre = pd.Period(registre.data_registre, freq="M") if registre.data_registre else None
    diferencia = None if mes_previst is None else mes_registre.ordinal - mes_previst.ordinal
    return {
        "referencia_fila": registre.referencia_fila, "id_moviment": registre.id_moviment,
        "concepte": registre.concepte, "data_registre": registre.data_registre,
        "disponible_des_de": registre.disponible_des_de,
        "import_original": registre.import_original, "import_signat_eur": registre.import_signat_eur,
        "naturalesa": naturalesa, "estat": estat, "motiu": motiu,
        "obligacions_candidates": tuple(sorted(obligacions)),
        "carrecs_candidats": tuple(sorted(candidat.id_carrec for candidat in candidats)),
        "id_carrec": carrec.id_carrec if carrec else "", "mes_previst": mes_previst,
        "desplacament_mesos": diferencia, "aplicat_eur": Decimal("0.00"),
    }


def _enllac_explicit(registre, per_id, sentit, obligacions):
    carrec = per_id.get(registre.id_carrec)
    if carrec is None or carrec.id_obligacio not in obligacions:
        return _diagnostic(registre, "ambigu", "referencia_no_verificada", obligacions=obligacions), None
    naturalesa = registre.naturalesa or carrec.naturalesa
    if naturalesa in {"ajust", "devolucio"} or sentit < 0 and not registre.naturalesa:
        return _diagnostic(
            registre, "informat", "sense_aplicacio_a_la_quota",
            naturalesa=registre.naturalesa or "devolucio", obligacions=obligacions, carrec=carrec,
        ), None
    if sentit <= 0 or carrec.import_eur is None or carrec.import_eur <= 0:
        motiu = "sentit_o_import_no_conciliable"
    elif naturalesa == "parcial" and sentit >= carrec.import_eur:
        motiu = "parcial_no_inferior_a_la_quota"
    elif naturalesa != "parcial" and (naturalesa != carrec.naturalesa or sentit != carrec.import_eur):
        motiu = "naturalesa_o_import_discrepant"
    else:
        return _diagnostic(
            registre, "enllac_explicit", "", naturalesa=naturalesa, obligacions=obligacions, carrec=carrec,
        ), carrec
    return _diagnostic(
        registre, "ambigu", motiu, naturalesa=naturalesa, obligacions=obligacions, candidats=(carrec,),
    ), None


def _suggerir(registre, calendari, mes, sentit, obligacions):
    if registre.naturalesa in {"ajust", "devolucio", "parcial"} or sentit < 0 and not registre.naturalesa:
        return _diagnostic(
            registre, "informat", "sense_referencia_acreditada",
            naturalesa=registre.naturalesa or "devolucio", obligacions=obligacions,
        )
    if len(obligacions) != 1:
        motiu = "mes_d_una_obligacio_possible" if obligacions else "sense_obligacio_visible"
        return _diagnostic(registre, "ambigu", motiu, obligacions=obligacions)
    candidats = [
        carrec for carrec in calendari
        if carrec.estat == "disponible" and carrec.import_eur == sentit and sentit > 0
        and (not registre.naturalesa or carrec.naturalesa == registre.naturalesa)
        and carrec.mes_objectiu is not None and abs(carrec.mes_objectiu.ordinal - mes.ordinal) <= 1
    ]
    mateix_mes = [carrec for carrec in candidats if carrec.mes_objectiu == mes]
    if len(mateix_mes) == 1:
        return _diagnostic(
            registre, "candidat_univoc", "mateix_mes_i_import", naturalesa=mateix_mes[0].naturalesa,
            obligacions=obligacions, candidats=mateix_mes, carrec=mateix_mes[0],
        )
    if not mateix_mes and len(candidats) == 1:
        return _diagnostic(
            registre, "possible_desplacament", "coincidencia_en_mes_adjacent",
            obligacions=obligacions, candidats=candidats, carrec=candidats[0],
        )
    motiu = "diversos_carrecs_possibles" if candidats else "sense_coincidencia"
    return _diagnostic(registre, "ambigu", motiu, obligacions=obligacions, candidats=mateix_mes or candidats)


def conciliar_lloguer(registres, calendari, signe_sortida=1):
    """Les coincidències són diagnòstiques. Només s'apliquen pagaments amb referència."""
    per_id = {carrec.id_carrec: carrec for carrec in calendari if carrec.estat != "zero_estructural"}
    per_concepte = defaultdict(list)
    for carrec in calendari:
        per_concepte[clau_etiqueta(carrec.concepte)].append(carrec)
    duplicats = duplicats_potencials_lloguer(registres)
    resultats, enllacos = [], defaultdict(list)
    for registre in registres:
        mes = pd.Period(registre.data_registre, freq="M") if registre.data_registre else None
        possibles = per_concepte[clau_etiqueta(registre.concepte)]
        if registre.id_obligacio:
            possibles = [carrec for carrec in possibles if carrec.id_obligacio == registre.id_obligacio]
        obligacions = {carrec.id_obligacio for carrec in possibles}
        if registre.estat != "admissible":
            resultat = _diagnostic(registre, registre.estat, registre.motiu)
        elif registre.referencia_fila in duplicats:
            resultat = _diagnostic(
                registre, "possible_duplicat", "referencia_o_fila_repetida", obligacions=obligacions,
            )
        elif registre.id_carrec:
            sentit = registre.import_signat_eur * signe_sortida
            resultat, carrec = _enllac_explicit(registre, per_id, sentit, obligacions)
            if carrec:
                enllacos[carrec.id_carrec].append((resultat, sentit))
        else:
            resultat = _suggerir(registre, possibles, mes, registre.import_signat_eur * signe_sortida, obligacions)
        resultats.append(resultat)

    suggerits = Counter(fila["id_carrec"] for fila in resultats if fila["estat"] == "candidat_univoc")
    for fila in resultats:
        if fila["estat"] == "candidat_univoc" and (suggerits[fila["id_carrec"]] > 1 or fila["id_carrec"] in enllacos):
            fila.update(estat="possible_duplicat", motiu="mes_d_un_moviment_per_carrec", id_carrec="")

    aplicats = {}
    for identificador, grup in enllacos.items():
        total = sum(sentit for _, sentit in grup)
        if total > per_id[identificador].import_eur:
            for resultat, _ in grup:
                resultat.update(estat="ambigu", motiu="suma_dels_pagaments_superior_a_la_quota")
        else:
            aplicats[identificador] = total
            for resultat, sentit in grup:
                resultat["aplicat_eur"] = sentit
    return resultats, aplicats
