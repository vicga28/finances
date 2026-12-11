"""Calendari contractual mensual de Lloguer, amb entrades injectades."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, fields, replace
from datetime import date
from decimal import Decimal

import pandas as pd

from configuracio_obligacions import (
    ConfiguracioObligacions, FilaObligacio, clau_etiqueta, data_iso,
)
from conciliacio_lloguer import CAMPS_CONCILIACIO, conciliar_lloguer, normalitzar_lloguer


CONCEPTES_LLOGUER = (
    "EVO Banc", "Reformes", "Comunitat veïns", "Ajuntament de Barcelona", "Seguro hogar",
)
_CONCEPTES_CANONICS = {clau_etiqueta(concepte): concepte for concepte in CONCEPTES_LLOGUER}
ZERO = Decimal("0.00")
HORITZONS_ACUMULATS = (3, 6, 12)


@dataclass(frozen=True)
class Carrec:
    id_obligacio: str
    concepte: str
    id_carrec: str
    mes_objectiu: pd.Period | None
    mes_base: pd.Period | None
    naturalesa: str
    import_eur: Decimal | None
    estat: str
    origen_import: str
    motiu: str
    id_versio: str
    id_excepcio: str = ""
    estat_venciment: str = ""
    vigent_des_de: pd.Period | None = None
    disponible_des_de: date | None = None
    import_programat_eur: Decimal | None = None
    aplicat_registre_eur: Decimal = ZERO


@dataclass(frozen=True)
class PrevisioLloguer:
    carrecs: pd.DataFrame
    obligacions: pd.DataFrame
    mensual: pd.DataFrame
    conjunt: pd.DataFrame
    acumulats: pd.DataFrame
    conciliacio: pd.DataFrame
    configuracio: dict


def _concepte(fila: FilaObligacio) -> str:
    return _CONCEPTES_CANONICS.get(clau_etiqueta(fila.concepte), fila.concepte)


def _calendari(fila: FilaObligacio, mes: pd.Period) -> tuple[str, str]:
    if fila.primer_mes is not None and mes < fila.primer_mes:
        return "zero_estructural", "abans_del_primer_pagament"
    if fila.ultim_mes is not None and mes > fila.ultim_mes:
        return "zero_estructural", "despres_del_darrer_pagament"
    if mes not in (fila.primer_mes, fila.ultim_mes):
        ancora = fila.mes_ancora or fila.primer_mes
        interval = fila.interval_mesos
        if interval is None or (interval > 1 and ancora is None):
            return "absent", "calendari_desconegut"
        if interval > 1 and (mes.ordinal - ancora.ordinal) % interval:
            return "zero_estructural", "fora_de_fase"
    if fila.import_eur is None:
        return "absent", "import_desconegut"
    return "disponible", ""


def _quota_mes(versions, mes) -> Carrec:
    vigents = [fila for fila in versions if fila.vigent_des_de <= mes]
    fila = vigents[-1] if vigents else versions[0]
    estat, motiu = _calendari(fila, mes)
    if not vigents and motiu != "abans_del_primer_pagament":
        estat, motiu = "absent", "sense_versio_vigent"
    concepte = _concepte(fila)
    origen = "contractual"
    if concepte == "Comunitat veïns" or fila.estat_venciment != "confirmat":
        # Una cadència oberta amb l'import actual és una hipòtesi de continuïtat.
        origen = "quota_vigent_projectada"
    if mes in (fila.primer_mes, fila.ultim_mes):
        origen = "contractual"
    import_quota = ZERO if estat == "zero_estructural" else fila.import_eur if estat == "disponible" else None
    return Carrec(
        fila.id_obligacio, concepte, f"{fila.id_obligacio}:{mes}", mes, mes,
        "ordinari", import_quota, estat,
        origen if estat == "disponible" else "contractual" if estat == "zero_estructural" else "absent",
        motiu, fila.id_fila, estat_venciment=fila.estat_venciment,
        vigent_des_de=fila.vigent_des_de, disponible_des_de=fila.disponible_des_de,
        import_programat_eur=import_quota,
    )


def _aplicar_excepcio(quota, fila):
    if quota.estat == "zero_estructural":
        raise ValueError(f"L'excepció {fila.id_fila} ha d'apuntar a un mes amb quota base")
    if fila.accio == "anullar":
        import_final = ZERO
        estat, motiu = "zero_estructural", "quota_anullada"
    else:
        import_final = fila.import_eur
        if fila.accio == "ajornar" and import_final is None:
            import_final = quota.import_eur
        estat, motiu = ("absent", "import_desconegut") if import_final is None else ("disponible", fila.accio)
    origen = "absent" if import_final is None else "contractual"
    if fila.accio == "ajornar" and fila.import_eur is None and import_final is not None:
        origen = quota.origen_import
    return replace(
        quota, mes_objectiu=fila.mes_carrec or quota.mes_base, import_eur=import_final,
        import_programat_eur=import_final, estat=estat, motiu=motiu,
        origen_import=origen, id_excepcio=fila.id_fila,
        disponible_des_de=max(quota.disponible_des_de, fila.disponible_des_de),
    )


def _extra(fila, versions):
    quota = _quota_mes(versions, fila.mes_carrec) if versions and fila.mes_carrec else None
    concepte = _concepte(fila) if fila.concepte else quota.concepte if quota else ""
    conceptes = {_concepte(versio) for versio in versions}
    if not concepte and len(conceptes) == 1:
        concepte = next(iter(conceptes))
    if not concepte:
        raise ValueError(f"Cal un concepte inequívoc per a l'extra {fila.id_fila}")
    motiu = "mes_extra_desconegut" if fila.mes_carrec is None else ""
    if fila.import_eur is None and not motiu:
        motiu = "import_extra_desconegut"
    return Carrec(
        fila.id_obligacio, concepte, f"{fila.id_obligacio}:extra:{fila.id_original}",
        fila.mes_carrec, None, "extraordinari", fila.import_eur if not motiu else None,
        "absent" if motiu else "disponible", "absent" if motiu else "contractual",
        motiu, fila.id_fila, disponible_des_de=fila.disponible_des_de,
        import_programat_eur=fila.import_eur,
    )


def _construir_calendari(files, mesos):
    versions = defaultdict(list)
    excepcions = {}
    extres = []
    for fila in files:
        if fila.accio == "quota":
            versions[fila.id_obligacio].append(fila)
        elif fila.accio == "extra":
            extres.append(fila)
        else:
            clau = fila.id_obligacio, fila.mes_base
            if clau in excepcions:
                raise ValueError(f"Hi ha més d'una excepció visible per a {clau[0]} i {clau[1]}")
            excepcions[clau] = fila
    for identificador, grup in versions.items():
        grup.sort(key=lambda fila: fila.vigent_des_de)
        if len({fila.vigent_des_de for fila in grup}) != len(grup):
            raise ValueError(f"Hi ha versions simultànies per a {identificador}")

    calendari = []
    for (identificador, mes_base), fila in excepcions.items():
        if identificador not in versions:
            raise ValueError(f"L'excepció {fila.id_fila} requereix una quota visible")
        base = _quota_mes(versions[identificador], mes_base)
        if fila.concepte and clau_etiqueta(fila.concepte) != clau_etiqueta(base.concepte):
            raise ValueError(f"El concepte de l'excepció {fila.id_fila} ha de coincidir amb la quota base")
        modificat = _aplicar_excepcio(base, fila)
        calendari.append(modificat)
        if modificat.mes_objectiu != mes_base:
            # El mateix càrrec es projecta al destí. L'origen conserva una traça de la supressió.
            calendari.append(replace(
                base, id_carrec=f"{base.id_carrec}:retirat", import_eur=ZERO,
                import_programat_eur=ZERO, estat="zero_estructural", origen_import="contractual",
                motiu="quota_reprogramada", id_excepcio=fila.id_fila,
                disponible_des_de=modificat.disponible_des_de,
            ))
    for identificador, grup in versions.items():
        calendari.extend(
            _quota_mes(grup, mes) for mes in sorted(mesos) if (identificador, mes) not in excepcions
        )
    calendari.extend(_extra(fila, versions.get(fila.id_obligacio)) for fila in extres)
    return calendari, versions


def _agregar(imports, estats, origens, motius):
    imports, estats = tuple(imports), tuple(estats)
    coneguts = [import_ for import_ in imports if import_ is not None]
    subtotal = sum(coneguts, ZERO) if coneguts else None
    complet = bool(estats) and all(estat in {"disponible", "zero_estructural"} for estat in estats)
    estructural = complet and all(estat == "zero_estructural" for estat in estats)
    origens = tuple(sorted(set(origens) - {"absent"}))
    return {
        "import_eur": subtotal if complet else None,
        "subtotal_conegut_eur": subtotal,
        "estat": ("zero_estructural" if estructural else "disponible") if complet
        else ("parcial" if coneguts else "absent"),
        "zero_estructural": estructural,
        "origen_import": origens[0] if len(origens) == 1 else "mixt" if origens else "absent",
        "origens_import": origens,
        "motius": tuple(sorted(set(motius) - {""})),
    }


def _resum_carrec(carrecs):
    return _agregar(
        (carrec.import_eur for carrec in carrecs), (carrec.estat for carrec in carrecs),
        (carrec.origen_import for carrec in carrecs), (carrec.motiu for carrec in carrecs),
    )


def _resum_agregat(files):
    return _agregar(
        (fila["subtotal_conegut_eur"] for fila in files), (fila["estat"] for fila in files),
        (origen for fila in files for origen in fila["origens_import"]),
        (motiu for fila in files for motiu in fila["motius"]),
    )


def _resums(horitzons, carrecs, versions):
    per_mes = defaultdict(list)
    sense_mes = []
    extres_per_mes = defaultdict(set)
    for carrec in carrecs:
        if carrec.mes_objectiu is None:
            sense_mes.append(carrec)
        else:
            per_mes[carrec.mes_objectiu].append(carrec)
            if carrec.naturalesa == "extraordinari" and carrec.estat == "absent":
                extres_per_mes[carrec.mes_objectiu].add(carrec.id_carrec)
    obligacions, mensual, conjunt = [], [], []
    for h, mes in enumerate(horitzons, start=1):
        temps = {"horitzo": h, "mes_objectiu": mes}
        grups = defaultdict(list)
        for carrec in per_mes[mes] + sense_mes:
            grups[carrec.id_obligacio, carrec.concepte].append(carrec)
        conceptes = {concepte: [] for concepte in CONCEPTES_LLOGUER}
        for (identificador, concepte), grup in sorted(grups.items()):
            fila = {
                **temps, "id_obligacio": identificador, "concepte": concepte,
                **_resum_carrec(grup),
                "versions": tuple(sorted({carrec.id_versio for carrec in grup})),
                "excepcions": tuple(sorted({carrec.id_excepcio for carrec in grup if carrec.id_excepcio})),
            }
            obligacions.append(fila)
            conceptes.setdefault(concepte, []).append(fila)

        per_concepte = []
        for concepte, files in conceptes.items():
            resum = _resum_agregat(files)
            te_quota = any(
                identificador in versions and any(carrec.naturalesa == "ordinari" for carrec in grup)
                for (identificador, etiqueta), grup in grups.items() if etiqueta == concepte
            )
            if concepte in CONCEPTES_LLOGUER and not te_quota:
                resum.update(
                    import_eur=None, zero_estructural=False,
                    estat="absent" if resum["subtotal_conegut_eur"] is None else "parcial",
                    motius=tuple(sorted(set(resum["motius"]) | {"sense_quota_configurada"})),
                )
            per_concepte.append({**temps, "concepte": concepte, **resum})
        mensual.extend(per_concepte)
        conjunt.append({
            **temps, **_resum_agregat(per_concepte),
            "extres_pendents": tuple(sorted(extres_per_mes[mes] | {carrec.id_carrec for carrec in sense_mes})),
            "abast_extraordinaris": "nomes_compromisos_coneguts",
        })

    acumulats = [
        {
            "horitzo": h, "mes_inici": horitzons[0], "mes_final": horitzons[h - 1],
            **_resum_agregat(conjunt[:h]),
            "extres_pendents": tuple(sorted({ident for fila in conjunt[:h] for ident in fila["extres_pendents"]})),
            "abast_extraordinaris": "nomes_compromisos_coneguts",
        }
        for h in HORITZONS_ACUMULATS if h <= len(horitzons)
    ]
    return obligacions, mensual, conjunt, acumulats


_CAMPS_AGREGAT = tuple(_agregar((), (), (), ()))


def _taula(files, camps, metadades):
    taula = pd.DataFrame(files, columns=camps)
    return taula.assign(**metadades)


def predir_lloguer(
    moviments: pd.DataFrame,
    configuracio: ConfiguracioObligacions,
    *,
    origen,
    horitzo: int = 12,
    snapshot_moviments_disponible_des_de=None,
    mesos_moviments_exclosos=(),
    signe_sortida: int = 1,
) -> PrevisioLloguer:
    """Projecta H1–H12 en EUR i aplica R1 exclusivament a moviments."""
    data_origen = data_iso(origen)
    if data_origen is None or type(horitzo) is not int or not 1 <= horitzo <= 12:
        raise ValueError("cal un origen vàlid i un horitzó enter entre 1 i 12")
    mes_origen = pd.Period(data_origen, freq="M")
    horitzons = [mes_origen + h for h in range(1, horitzo + 1)]
    tall = mes_origen - 2
    mesos_moviments_exclosos = tuple(mesos_moviments_exclosos)
    registres = normalitzar_lloguer(
        moviments, data_origen, tall, snapshot_moviments_disponible_des_de,
        mesos_moviments_exclosos, signe_sortida,
    )
    files = [
        fila for fila in configuracio.visibles(data_origen)
        if clau_etiqueta(fila.tipus) == "fixe" and clau_etiqueta(fila.categoria) == "lloguer"
    ]
    mesos = set(horitzons)
    for registre in registres:
        if registre.estat == "admissible":
            mes = pd.Period(registre.data_registre, freq="M")
            mesos.update((mes - 1, mes, mes + 1))
    calendari, versions = _construir_calendari(files, mesos)
    diagnostic, aplicats = conciliar_lloguer(registres, calendari, signe_sortida)
    projeccio = []
    for carrec in calendari:
        if carrec.mes_objectiu is not None and carrec.mes_objectiu not in horitzons:
            continue
        pagat = aplicats.get(carrec.id_carrec, ZERO)
        if pagat:
            carrec = replace(
                carrec, import_eur=carrec.import_eur - pagat,
                aplicat_registre_eur=pagat, motiu="pagament_registrat",
            )
        projeccio.append(carrec)
    projeccio.sort(key=lambda carrec: (carrec.mes_objectiu is None, carrec.mes_objectiu, carrec.id_carrec))
    obligacions, mensual, conjunt, acumulats = _resums(horitzons, projeccio, versions)
    metadades = {
        "origen": data_origen, "id_snapshot": configuracio.id_snapshot,
        "versio_esquema": configuracio.versio_esquema,
    }
    return PrevisioLloguer(
        carrecs=_taula(
            [vars(carrec) for carrec in projeccio], [camp.name for camp in fields(Carrec)], metadades,
        ),
        obligacions=_taula(
            obligacions, ("horitzo", "mes_objectiu", "id_obligacio", "concepte",
                          *_CAMPS_AGREGAT, "versions", "excepcions"), metadades,
        ),
        mensual=_taula(mensual, ("horitzo", "mes_objectiu", "concepte", *_CAMPS_AGREGAT), metadades),
        conjunt=_taula(
            conjunt, ("horitzo", "mes_objectiu", *_CAMPS_AGREGAT, "extres_pendents", "abast_extraordinaris"),
            metadades,
        ),
        acumulats=_taula(
            acumulats, ("horitzo", "mes_inici", "mes_final", *_CAMPS_AGREGAT,
                        "extres_pendents", "abast_extraordinaris"), metadades,
        ),
        conciliacio=_taula(diagnostic, CAMPS_CONCILIACIO, metadades),
        configuracio={
            **metadades, "data_snapshot": configuracio.data_snapshot,
            "files_visibles": tuple(fila.id_fila for fila in files),
            "horitzo": horitzo, "politica_moviments": "R1", "darrer_mes_admes": tall,
            "snapshot_moviments_disponible_des_de": data_iso(snapshot_moviments_disponible_des_de),
            "mesos_moviments_exclosos": tuple(mesos_moviments_exclosos),
            "signe_sortida": signe_sortida, "moneda": "EUR",
            "objectiu": "mes_previst_carrec_contractual",
        },
    )
