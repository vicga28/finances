"""Contracte mensual versionat i adaptació d'un CSV local d'obligacions."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import MappingProxyType
import unicodedata

import pandas as pd


VERSIO_ESQUEMA = 1
CAMPS_PLANTILLA = (
    "id_obligacio", "id_fila", "accio", "tipus", "categoria", "concepte",
    "disponible_des_de", "vigent_des_de", "interval_mesos", "mes_ancora",
    "primer_mes", "ultim_mes", "estat_venciment", "import_eur",
    "mes_base", "mes_carrec", "revisa",
)
_ACCIONS = {"quota", "extra", "substituir", "ajornar", "anullar"}
_CLAU = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_CENTIM = Decimal("0.01")


def text_cella(valor) -> str:
    return "" if pd.isna(valor) else str(valor).strip()


def clau_etiqueta(valor) -> str:
    return " ".join(unicodedata.normalize("NFKC", text_cella(valor)).casefold().split())


def mes_iso(valor) -> pd.Period | None:
    valor = text_cella(valor)
    if not valor:
        return None
    if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", valor) or valor.startswith("0000"):
        raise ValueError("cal un mes YYYY-MM")
    return pd.Period(valor, freq="M")


def data_iso(valor) -> date | None:
    if isinstance(valor, date) and not pd.isna(valor):
        return date(valor.year, valor.month, valor.day)
    valor = text_cella(valor)
    if not valor:
        return None
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", valor):
        raise ValueError("cal una data YYYY-MM-DD")
    return date.fromisoformat(valor)


def import_eur(valor) -> Decimal | None:
    valor = text_cella(valor)
    if not valor:
        return None
    if not re.fullmatch(r"[+-]?[0-9]+(?:[.,][0-9]+)?", valor):
        raise ValueError("cal un import decimal sense separador de milers")
    try:
        import_original = Decimal(valor.replace(",", "."))
        import_centims = import_original.quantize(_CENTIM)
    except InvalidOperation:
        raise ValueError("import fora del rang decimal") from None
    if import_original != import_centims:
        raise ValueError("l'import ha de ser exacte a cèntims")
    return import_centims


@dataclass(frozen=True)
class FilaObligacio:
    id_obligacio: str
    id_fila: str
    id_original: str
    revisa: str
    accio: str
    tipus: str
    categoria: str
    concepte: str
    disponible_des_de: date
    vigent_des_de: pd.Period | None
    interval_mesos: int | None
    mes_ancora: pd.Period | None
    primer_mes: pd.Period | None
    ultim_mes: pd.Period | None
    estat_venciment: str
    import_eur: Decimal | None
    mes_base: pd.Period | None
    mes_carrec: pd.Period | None


@dataclass(frozen=True)
class ConfiguracioObligacions:
    id_snapshot: str
    data_snapshot: date
    files: tuple[FilaObligacio, ...]
    versio_esquema: int = VERSIO_ESQUEMA

    def visibles(self, origen: date) -> tuple[FilaObligacio, ...]:
        disponibles = [fila for fila in self.files if fila.disponible_des_de <= origen]
        substituides = {fila.revisa for fila in disponibles if fila.revisa}
        return tuple(fila for fila in disponibles if fila.id_fila not in substituides)


def _llegir_fila(camps, data_snapshot, anteriors) -> FilaObligacio:
    identificador = camps["id_fila"]
    obligacio = camps["id_obligacio"]
    accio = camps["accio"] or "quota"
    revisa = camps["revisa"]
    if not _CLAU.fullmatch(identificador) or not _CLAU.fullmatch(obligacio):
        raise ValueError("calen id_obligacio i id_fila alfanumèrics (admeten punt, guió i guió baix)")
    if identificador in anteriors:
        raise ValueError("id_fila duplicat")
    if accio not in _ACCIONS:
        raise ValueError("acció desconeguda")
    disponibilitat = data_iso(camps["disponible_des_de"]) or data_snapshot
    anterior = anteriors.get(revisa)
    if revisa and (
        anterior is None or anterior.id_obligacio != obligacio
        or anterior.disponible_des_de > disponibilitat
    ):
        raise ValueError("revisa ha d'apuntar a una fila anterior de la mateixa obligació ja disponible")
    if anterior and (anterior.accio == "quota") != (accio == "quota"):
        raise ValueError("una revisió ha de conservar la naturalesa de quota o esdeveniment")
    if anterior and (anterior.accio == "extra") != (accio == "extra"):
        raise ValueError("una revisió ha de conservar la naturalesa additiva o de substitució")

    efecte = mes_iso(camps["vigent_des_de"])
    primer = mes_iso(camps["primer_mes"])
    ultim = mes_iso(camps["ultim_mes"])
    ancora = mes_iso(camps["mes_ancora"])
    base = mes_iso(camps["mes_base"])
    carrec = mes_iso(camps["mes_carrec"])
    import_fila = import_eur(camps["import_eur"])
    interval = camps["interval_mesos"]
    venciment = camps["estat_venciment"]
    if accio == "quota":
        if not camps["concepte"] or base is not None or carrec is not None:
            raise ValueError("una quota requereix concepte i usa camps de calendari ordinari")
        if interval and not re.fullmatch(r"[1-9][0-9]*(?:\.0+)?", interval):
            raise ValueError("interval_mesos ha de ser un enter positiu")
        if venciment not in {"", "confirmat", "indefinit", "desconegut"}:
            raise ValueError("estat de venciment desconegut")
        if venciment == "confirmat" and ultim is None:
            raise ValueError("un venciment confirmat requereix ultim_mes")
        if ultim is not None and venciment in {"indefinit", "desconegut"}:
            raise ValueError("ultim_mes acredita un venciment confirmat")
        if primer is not None and ultim is not None and primer > ultim:
            raise ValueError("primer_mes ha de precedir o coincidir amb ultim_mes")
        if import_fila is not None and import_fila < 0:
            raise ValueError("la quota ordinària s'expressa com una sortida positiva")
        if efecte is None and not anterior and any(
            fila.id_obligacio == obligacio and fila.accio == "quota" for fila in anteriors.values()
        ):
            raise ValueError("un canvi de quota requereix vigent_des_de")
        efecte = efecte or (anterior.vigent_des_de if anterior else pd.Period(disponibilitat, freq="M"))
        venciment = venciment or ("confirmat" if ultim is not None else "desconegut")
    else:
        if any(camps[nom] for nom in (
            "vigent_des_de", "interval_mesos", "mes_ancora", "primer_mes", "ultim_mes", "estat_venciment",
        )):
            raise ValueError("els esdeveniments usen mes_base i mes_carrec")
        if (accio == "extra") != (base is None):
            raise ValueError("les excepcions a quotes requereixen mes_base; els extres són additius")
        if accio == "ajornar" and (carrec is None or carrec <= base):
            raise ValueError("un ajornament requereix un mes_carrec posterior a mes_base")
        if accio == "anullar" and (carrec is not None or import_fila is not None):
            raise ValueError("una anul·lació només referencia mes_base")
        if accio == "substituir" and carrec is None:
            carrec = base

    return FilaObligacio(
        obligacio, identificador, anterior.id_original if anterior else identificador, revisa,
        accio, camps["tipus"] or "Fixe", camps["categoria"] or "Lloguer", camps["concepte"],
        disponibilitat, efecte, int(Decimal(interval)) if interval else None, ancora,
        primer, ultim, venciment, import_fila, base, carrec,
    )


def configurar_obligacions(files: pd.DataFrame, *, id_snapshot: str, data_snapshot) -> ConfiguracioObligacions:
    """Valida la graella de la fulla i fixa la disponibilitat de les files inicials."""
    data_snapshot = data_iso(data_snapshot)
    id_snapshot = text_cella(id_snapshot)
    if data_snapshot is None or not _CLAU.fullmatch(id_snapshot):
        raise ValueError("cal una data i un identificador de snapshot vàlids")
    if not files.columns.is_unique or set(files.columns) - set(CAMPS_PLANTILLA):
        raise ValueError("columnes duplicades o fora de l'esquema d'obligacions")
    if not {"id_fila", "id_obligacio"} <= set(files.columns):
        raise ValueError("falten les columnes id_fila i id_obligacio")

    files_per_id = {}
    revisions = set()
    files = files.reindex(columns=list(CAMPS_PLANTILLA))
    for posicio, fila in enumerate(files.itertuples(index=False, name=None), start=2):
        camps = dict(zip(CAMPS_PLANTILLA, map(text_cella, fila)))
        if not any(camps.values()):
            continue
        try:
            regla = _llegir_fila(camps, data_snapshot, files_per_id)
            if regla.revisa in revisions:
                raise ValueError("hi ha més d'una revisió de la mateixa fila; encadeneu-les")
        except ValueError as error:
            raise ValueError(f"Fila {posicio} d'obligacions: {error}") from None
        if regla.revisa:
            revisions.add(regla.revisa)
        files_per_id[regla.id_fila] = regla
    return ConfiguracioObligacions(id_snapshot, data_snapshot, tuple(files_per_id.values()))


def llegir_files_csv(fitxer) -> pd.DataFrame:
    """Adapta un flux de text CSV conservant el contingut de les cel·les."""
    lector = csv.reader(fitxer)
    capcalera = next(lector, [])
    if not capcalera or len(capcalera) != len(set(capcalera)):
        raise ValueError("cal una capçalera CSV vàlida i sense duplicitats")
    files = []
    for numero, fila in enumerate(lector, start=2):
        if fila and len(fila) != len(capcalera):
            raise ValueError(f"Longitud incorrecta a la fila CSV {numero}")
        if fila:
            files.append(fila)
    return pd.DataFrame(files, columns=capcalera)


def llegir_csv_local(cami) -> pd.DataFrame:
    """Llegeix només el fitxer indicat."""
    with Path(cami).open(encoding="utf-8-sig", newline="") as fitxer:
        return llegir_files_csv(fitxer)


def carregar_obligacions_csv(cami, *, id_snapshot: str, data_snapshot) -> ConfiguracioObligacions:
    """Adapta un CSV UTF-8 separat per comes exportat de la fulla privada."""
    return configurar_obligacions(llegir_csv_local(cami), id_snapshot=id_snapshot, data_snapshot=data_snapshot)
