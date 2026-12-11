"""Composició dels punts operatius de Fixe en EUR i amb sortides positives."""

import csv
from io import StringIO
import re

from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from configuracio_obligacions import clau_etiqueta, data_iso
from normalitzacio_moviments import preparar_moviments_economics
from previsio_lloguer import PrevisioLloguer, predir_lloguer
from previsio_serveis import CAMPS_MOVIMENTS, PrevisioServeis, predir_serveis
from temporalitat_registre import limit_captura, validar_dates_captura


IMPORT_REGISTRE = re.compile(r"[+-]?[0-9]+(?:[.,][0-9]{1,2})?")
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


def _llegir_moviments(contingut):
    with StringIO(contingut.decode("utf-8-sig"), newline="") as flux:
        for separador in (",", ";"):
            flux.seek(0)
            lector = csv.reader(flux, delimiter=separador, strict=True)
            try:
                capcalera = next(lector, [])
            except csv.Error:
                continue
            if CAMPS_MOVIMENTS <= set(capcalera):
                break
        else:
            raise ValueError("Cal la capçalera del registre original de DATA")
        if len(capcalera) != len(set(capcalera)):
            raise ValueError("Cal una capçalera sense duplicitats")
        files = [fila for fila in lector if fila]
        if any(len(fila) != len(capcalera) for fila in files):
            raise ValueError("Longitud incorrecta en una fila del registre")
        return pd.DataFrame(files, columns=capcalera)


def _moviments_serveis(registre):
    imports = registre["Import"].str.strip()
    admissibles = imports.str.fullmatch(IMPORT_REGISTRE) | imports.eq("")
    # El normalitzador de Serveis distingeix text invàlid de cel·la buida.
    imports = imports.where(admissibles, "import_invalid").str.replace(",", ".", regex=False)
    return registre.rename(columns={"disponible_des_de": "data_disponibilitat"}).assign(Import=imports)


def validar_registre_fixe(moviments, captura, disponible):
    """Comprova la còpia sencera i retorna les dates usades pel motor."""
    dates = preparar_moviments_economics(moviments[["Any", "Mes", "Dia"]])["data_registre_economic"]
    camps = {"disponible_des_de", "data_disponibilitat"} & set(moviments)
    if len(camps) > 1:
        raise ValueError("Cal una sola columna de disponibilitat individual")
    disponibilitats = (
        pd.to_datetime(moviments[next(iter(camps))], errors="coerce", format="mixed")
        if camps else pd.Series(pd.NaT, index=moviments.index)
    )
    any_ = pd.to_numeric(moviments["Any"], errors="coerce")
    mes = pd.to_numeric(moviments["Mes"], errors="coerce")
    mes_registre = (any_ * 12 + mes).where(mes.between(1, 12))
    limit = limit_captura(captura, disponible)
    if limit is not None:
        limit = pd.Timestamp(limit)
        # Any i mes vàlids encara poden provar una contradicció si el dia és invàlid.
        posterior = mes_registre.gt(limit.year * 12 + limit.month).any()
        validar_dates_captura(
            limit, registre_posterior=posterior or dates.gt(limit).any(),
            disponibilitat_posterior=disponibilitats.gt(limit).any(),
        )
    return dates, disponibilitats, mes_registre


def _inventari(moviments, configuracio, origen, captura, disponible):
    """Descobreix les categories de Fixe en el registre i les obligacions visibles."""
    dates, disponibilitats, mes_registre = validar_registre_fixe(moviments, captura, disponible)
    categories = [fila.categoria for fila in configuracio.visibles(origen) if clau_etiqueta(fila.tipus) == "fixe"]
    font_visible = disponible is None or disponible <= origen
    if font_visible:
        tall = pd.Timestamp(origen)
        admissibles = (
            (dates.isna() | dates.le(tall)) & ~mes_registre.gt(tall.year * 12 + tall.month).fillna(False)
            & (disponibilitats.isna() | (disponibilitats.le(tall) & (dates.isna() | disponibilitats.ge(dates))))
        )
        fixe = moviments["Tipus"].map(clau_etiqueta).eq("fixe")
        categories.extend(moviments.loc[fixe & admissibles, "Categoria"])
    return categories, font_visible


def predir_fixe(registre, configuracio, *, origen, horitzo=12, captura=None, disponible=None,
                cobertura_des_de=None, cobertura_fins=None, signe_registre_lloguer=1, mesos_exclosos=(),
                complet=None, correccions=(), mostra=None, factures=None):
    """Executa els motors originals amb una sola còpia del registre en memòria."""
    origen, captura, disponible = map(data_iso, (origen, captura, disponible))
    if origen is None:
        raise ValueError("Cal un origen")
    categories, verificat = _inventari(registre, configuracio, origen, captura, disponible)
    comuns = dict(origen=origen, horitzo=horitzo)
    lloguer = predir_lloguer(
        registre.rename(columns={"data_disponibilitat": "disponible_des_de"}), configuracio, **comuns,
        snapshot_moviments_data_captura=captura, snapshot_moviments_disponible_des_de=disponible,
        mesos_moviments_exclosos=mesos_exclosos, cobertura_des_de=cobertura_des_de,
        cobertura_fins=cobertura_fins, signe_sortida=signe_registre_lloguer,
    )
    serveis = predir_serveis(
        _moviments_serveis(registre), **comuns,
        snapshot_data_captura=captura, snapshot_disponible_des_de=disponible, completesa=complet,
        correccions=correccions,
        font_moviments="moviments_csv", mostra_t09=mostra, factures=factures,
        font_factures="factures_estructurades", mesos_exclosos=mesos_exclosos,
    )
    return compondre_fixe(lloguer, serveis, categories_fixe=categories, inventari_verificat=verificat)
