"""Candidats d'Oci sobre mesos de registre visibles amb la política R1."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from decimal import Decimal
import re
from statistics import mean, median

import pandas as pd

from configuracio_obligacions import clau_etiqueta, data_iso, mes_iso, text_cella
from diagnostic_descriptiu import imports_atipics
from diagnostic_fixe import CAMPS_DATA, _mes_aproximat
from historic_lloguer import mesos_ordinari
from normalitzacio_moviments import preparar_moviments_economics
from temporalitat_registre import validar_dates_captura


ZERO = Decimal(0)
IMPORT = re.compile(r"[+-]?[0-9]+(?:[.,][0-9]+)?")
FINESTRES = (3, 6, 12)
SILENCI = 12
CADENCIES = (1, 2, 3, 6, 12)
BASE = "mitjana_12"
CALENDARI = "calendari_subscripcions"
FI_ACREDITADA = "mitjana_12_amb_fi_acreditada"
ESPECIFICS = {CALENDARI: "subscripcions", FI_ACREDITADA: "altres"}
MODELS = (
    "mitjana_3", "mitjana_6", BASE, "mitjana_historica", "mediana_12",
    "mateix_mes_any_anterior", "frequencia_magnitud_12", CALENDARI,
    "zero_inactiu", FI_ACREDITADA,
)
TIPUS_FET = {
    "extraordinari", "finalitzat", "objectiu_pressupostari", "possible_reaparicio",
    "moviment_diners", "consum",
}


@dataclass(frozen=True)
class Fila:
    numero: int
    categoria: str
    concepte: str
    mes: pd.Period
    data: object
    disponible: object
    import_eur: Decimal | None
    qualitat: bool
    naturalesa: str
    duplicat_des_de: object = None

    def signatura(self):
        return self.categoria, self.concepte, self.data, self.import_eur


@dataclass(frozen=True)
class Fet:
    tipus: str
    categoria: str
    concepte: str
    des_de: pd.Period
    fins: pd.Period
    disponible: object
    objectiu_eur: Decimal | None

    def coincideix(self, fila):
        return (
            self.categoria == fila.categoria and self.concepte == fila.concepte
            and self.des_de <= fila.mes <= self.fins
        )


def preparar(moviments, limit, signe):
    if not moviments.columns.is_unique or not CAMPS_DATA <= set(moviments):
        raise ValueError("calen les columnes de DATA sense duplicitats")
    disponibilitat = {"disponible_des_de", "data_disponibilitat"} & set(moviments)
    if len(disponibilitat) > 1:
        raise ValueError("cal una sola columna de disponibilitat individual")
    camp = next(iter(disponibilitat), "disponible_des_de")
    dates = preparar_moviments_economics(moviments[["Any", "Mes", "Dia"]])
    dies = dates[dates.attrs["columnes_diagnostiques"]["data"]]
    camps = ["Any", "Mes", "Tipus", "Categoria", "Concepte", "Import", camp, "naturalesa"]
    files, etiquetes = [], defaultdict(set)
    registres = zip(dies, moviments.reindex(columns=camps).itertuples(index=False, name=None))
    for numero, (data, fila) in enumerate(registres, start=1):
        any_, mes, tipus, categoria, concepte, raw, disponible, naturalesa = fila
        mes = data.to_period("M") if pd.notna(data) else _mes_aproximat(any_, mes)
        dia = data.date() if pd.notna(data) else None
        try:
            disponible = data_iso(disponible)
            disponibilitat_valida = disponible is None or dia is None or disponible >= dia
        except ValueError:
            disponible, disponibilitat_valida = None, False
        validar_dates_captura(
            limit, registre_posterior=(dia is not None and dia > limit)
            or (pd.notna(mes) and mes > pd.Period(limit, freq="M")),
            disponibilitat_posterior=disponible is not None and disponible > limit,
        )
        if clau_etiqueta(tipus) != "oci":
            continue
        raw = text_cella(raw)
        import_eur = Decimal(raw.replace(",", ".")) if IMPORT.fullmatch(raw) else None
        if signe == -1 and import_eur is not None:
            import_eur = import_eur.copy_negate()
        clau = clau_etiqueta(categoria)
        etiquetes[clau].add(text_cella(categoria))
        files.append(Fila(
            numero, clau, clau_etiqueta(concepte), mes, dia, disponible, import_eur,
            dia is not None and disponibilitat_valida and import_eur is not None,
            clau_etiqueta(naturalesa),
        ))
    return files, etiquetes


def llegir_evidencia(dades, limit):
    if not isinstance(dades, dict) or dades.keys() - {"fets", "cobertura_origens", "duplicats"}:
        raise ValueError("esquema d'evidència desconegut")
    fets, cobertures = [], []
    for fila in dades.get("cobertura_origens", []):
        if set(fila) != {"des_de", "fins", "disponible_des_de"}:
            raise ValueError("camps de cobertura d'orígens incorrectes")
        inici, final = mes_iso(fila["des_de"]), mes_iso(fila["fins"])
        disponible = data_iso(fila["disponible_des_de"])
        if inici is None or final is None or inici > final or disponible is None:
            raise ValueError("cobertura d'orígens incompleta")
        if final >= pd.Period(disponible, freq="M") or final >= pd.Period(limit, freq="M"):
            raise ValueError("cobertura d'orígens anterior al tancament")
        cobertures.append((inici, final, disponible))
    for fila in dades.get("fets", []):
        requerits = {"tipus", "categoria", "concepte", "des_de", "fins", "disponible_des_de"}
        if not requerits <= fila.keys() <= requerits | {"objectiu_eur"}:
            raise ValueError("camps de fet privat incorrectes")
        tipus, categoria, concepte = (clau_etiqueta(fila[camp]) for camp in ("tipus", "categoria", "concepte"))
        inici, final = mes_iso(fila["des_de"]), mes_iso(fila["fins"])
        disponible = data_iso(fila["disponible_des_de"])
        if (tipus not in TIPUS_FET or not categoria or inici is None or final is None or inici > final
                or disponible is None or not concepte and tipus not in {"objectiu_pressupostari", "possible_reaparicio"}):
            raise ValueError("fet privat incomplet o invàlid")
        objectiu = fila.get("objectiu_eur")
        if objectiu is not None:
            if tipus != "objectiu_pressupostari" or not isinstance(objectiu, str) or not IMPORT.fullmatch(objectiu):
                raise ValueError("objectiu privat fora de format")
            objectiu = Decimal(objectiu.replace(",", "."))
        fets.append(Fet(tipus, categoria, concepte, inici, final, disponible, objectiu))
    return fets, cobertures


def acreditar_duplicats(files, evidencia, empremta_font):
    if not isinstance(evidencia, dict) or set(evidencia) != {"sha256_moviments", "files"}:
        raise ValueError("calen l'empremta i les files dels duplicats acreditats")
    if evidencia["sha256_moviments"] != empremta_font.hex() or not isinstance(evidencia["files"], list):
        raise ValueError("evidència de duplicats incompatible amb el CSV")
    originals = {fila.numero: fila for fila in files}
    substitucions, conservats = {}, set()
    for fet in evidencia["files"]:
        if set(fet) != {"fila", "original", "disponible_des_de"}:
            raise ValueError("evidència de duplicat incompleta")
        n, m = fet["fila"], fet["original"]
        if type(n) is not int or type(m) is not int or n == m or n in substitucions:
            raise ValueError("referència de duplicat invàlida")
        fila, original = originals.get(n), originals.get(m)
        disponible = data_iso(fet["disponible_des_de"])
        if (fila is None or original is None or not fila.qualitat or not original.qualitat
                or fila.signatura() != original.signatura() or disponible is None
                or disponible < max(original.disponible or original.data, fila.disponible or fila.data)):
            raise ValueError("duplicat i original incompatibles")
        substitucions[n] = replace(fila, duplicat_des_de=disponible)
        conservats.add(m)
    if conservats & substitucions.keys():
        raise ValueError("l'original acreditat s'ha de conservar")
    return [substitucions.get(fila.numero, fila) for fila in files]


def agrupar(files, referencia, tall, *, puntuacio=False):
    """La reconstrucció només incorpora files que haurien estat visibles a l'origen."""
    resultat = defaultdict(lambda: defaultdict(list))
    for fila in files:
        if fila.duplicat_des_de is not None and fila.duplicat_des_de <= referencia:
            continue
        if pd.notna(fila.mes) and fila.mes > tall or fila.data is not None and fila.data > referencia:
            continue
        if not puntuacio and (
            fila.disponible is not None and fila.disponible > referencia
            or pd.isna(fila.mes) and fila.disponible is None
        ):
            continue
        mes = fila.mes if pd.notna(fila.mes) else None
        resultat[fila.categoria][mes].append(fila)
    return resultat


def coincidencies(files):
    signatures = [fila.signatura() for fila in files if fila.qualitat]
    return len(signatures) - len(set(signatures))


def resum_mes(files, cobert, ambigu=False, referencia=None, *, conservador=False):
    """Un subtotal observat i un real acreditat tenen aptituds diferents."""
    if ambigu or any(not f.qualitat or f.disponible and referencia and f.disponible > referencia for f in files):
        return None, "incidencia_registre"
    if conservador and coincidencies(files):
        return None, "possible_duplicat"
    if files:
        total = sum((f.import_eur for f in files), ZERO)
        if not cobert:
            return total, "observat_cobertura_desconeguda"
        return total, "zero_acreditat" if total == ZERO else "complet_observat"
    return (ZERO, "zero_acreditat") if cobert else (None, "sense_observacions")


def _calendari_subscripcions(per_mes, estats, tall):
    per_concepte = defaultdict(lambda: defaultdict(list))
    for mes, files in per_mes.items():
        if mes is not None:
            for fila in files:
                per_concepte[fila.concepte][mes].append(fila)
    anual = pd.period_range(tall - 11, tall, freq="M")
    cobert = all(estats.get(mes) in {"zero_acreditat", "complet_observat"} for mes in anual)
    quotes, pendents = [], Counter()
    for concepte, historic in per_concepte.items():
        pagats = [mes for mes in sorted(historic) if any(f.import_eur is not None and f.import_eur > ZERO
                                                       for f in historic[mes])]
        if cobert and not any(mes in historic for mes in anual):
            continue
        if not concepte:
            pendents["sense_etiqueta"] += 1
            continue
        if len(pagats) < 3:
            pendents["menys_de_tres_cobraments"] += 1
            continue
        penultim, ultim, darrer = pagats[-3:]
        pas = darrer.ordinal - ultim.ordinal
        mostres = (penultim, ultim, darrer)
        imports = [historic[mes][0].import_eur for mes in mostres]
        if pas not in CADENCIES or ultim.ordinal - penultim.ordinal != pas:
            pendents["cadencia_no_concloent"] += 1
        elif any(len(historic[mes]) != 1 or estats.get(mes) not in {
            "complet_observat", "zero_acreditat", "observat_cobertura_desconeguda"
        } for mes in mostres):
            pendents["mostra_ambigua"] += 1
        elif any(mes > darrer for mes in historic):
            pendents["moviments_posteriors"] += 1
        elif darrer + pas <= tall:
            pendents["venciment_passat"] += 1
        else:
            quotes.append((mesos_ordinari(pas, (darrer.month - 1) % pas), imports[-1]))
    return quotes, pendents


def _extraordinaris(per_mes, anual, fets):
    declarats, habituals, positius = [], [], []
    for mes in anual:
        for fila in per_mes.get(mes, ()):
            if not fila.qualitat:
                continue
            declarat = fila.disponible is not None and fila.naturalesa == "extraordinari"
            if declarat or any(fet.coincideix(fila) for fet in fets):
                declarats.append(fila.import_eur)
            else:
                habituals.append(fila.import_eur)
                if fila.import_eur > ZERO:
                    positius.append((pd.Timestamp(fila.data), fila.import_eur))
    return {
        "n_extraordinaris_declarats_12": len(declarats),
        "n_possibles_extraordinaris_12": sum(imports_atipics(positius).values()),
        "extraordinari_observat_12_eur": sum(declarats, ZERO) if declarats else None,
        "resta_observada_12_eur": sum(habituals, ZERO) if habituals else None,
    }


def classificar_transferencies(files, fets, real, etiqueta_snapshot_visible):
    """Separa només allò acreditat i conserva el flux complet de DATA."""
    if real is None:
        return None, None, None
    imports = defaultdict(lambda: ZERO)
    for fila in files:
        classes = {
            fet.tipus for fet in fets if fet.tipus in {"moviment_diners", "consum"} and fet.coincideix(fila)
        }
        if (etiqueta_snapshot_visible or fila.disponible is not None) and fila.naturalesa in {"moviment_diners", "consum"}:
            classes.add(fila.naturalesa)
        clau = classes.pop() if len(classes) == 1 else "indeterminat"
        imports[clau] += fila.import_eur
    return imports["moviment_diners"], imports["consum"], imports["indeterminat"]


def _complet(valors):
    valors = list(valors)
    return bool(valors) and all(valor is not None for valor in valors)


def candidats(categoria, per_mes, coberts, tall, objectius, fets, *, conservador=False):
    primer = min((mes for mes in per_mes if mes is not None), default=tall)
    mesos = pd.period_range(primer, tall, freq="M")
    resum = {mes: resum_mes(per_mes.get(mes, ()), mes in coberts, bool(per_mes.get(None)),
                            conservador=conservador) for mes in mesos}
    imports = {mes: valor for mes, (valor, _) in resum.items()}
    estats = {mes: estat for mes, (_, estat) in resum.items()}
    observats = [valor for valor in imports.values() if valor is not None]
    recents = {n: [imports.get(tall - pas) for pas in range(n)] for n in FINESTRES}
    anual = pd.period_range(tall - 11, tall, freq="M")
    sense_moviment = [mes in mesos and mes in coberts and not per_mes.get(mes)
                      and estats[mes] == "zero_acreditat" for mes in anual]
    inactiva = all(sense_moviment) and any(
        mes < anual[0] and per_mes.get(mes) and imports[mes] is not None for mes in mesos
    )
    # Una primera fila després de dotze mesos tancats buits invalida la referència zero.
    reactivacio = any(
        per_mes.get(mes) and imports.get(mes) is not None and all(
            estats.get(mes - pas) == "zero_acreditat" and not per_mes.get(mes - pas)
            for pas in range(1, SILENCI + 1)
        ) for mes in pd.period_range(tall - 2, tall, freq="M")
    )
    estat = ("inactiva" if inactiva else "possible_reactivacio" if reactivacio
             else "amb_observacions_recents" if any(per_mes.get(mes) for mes in anual)
             else "sense_observacions_recents")
    valors = {f"mitjana_{n}": mean(recents[n]) if _complet(recents[n]) else None for n in FINESTRES}
    valors["mitjana_historica"] = mean(observats) if len(observats) >= 12 else None
    valors["mediana_12"] = median(recents[12]) if _complet(recents[12]) else None
    positius = [valor for valor in recents[12] if valor is not None and valor > ZERO]
    valors["frequencia_magnitud_12"] = (
        median(positius) * len(positius) / 12
        if 2 <= len(positius) < 12 and all(estats.get(mes) in {"zero_acreditat", "complet_observat"} for mes in anual)
        and all(valor >= ZERO for valor in recents[12]) else None
    )
    valors["zero_inactiu"] = ZERO if inactiva else None
    quotes, pendents = _calendari_subscripcions(per_mes, estats, tall) if categoria == "subscripcions" else ([], {})
    fets = [fet for fet in fets if fet.categoria == categoria]
    finals = [fet for fet in fets if fet.tipus == "finalitzat"] if categoria == "altres" else []
    punts, subtotals = {}, {}
    for mes in objectius:
        calendari = None
        if categoria == "subscripcions":
            subtotals[mes] = sum((quota for fase, quota in quotes if mes.month in fase), ZERO) if quotes else None
            if not pendents and not per_mes.get(None):
                calendari = subtotals[mes]
        ajustada = None
        if finals and valors[BASE] is not None:
            retirats = [
                fila.import_eur for mes_base in anual for fila in per_mes.get(mes_base, ())
                if any(fet.fins < mes and fet.coincideix(fila) for fet in finals)
            ]
            if retirats:
                ajustada = valors[BASE] - sum(retirats, ZERO) / 12
        punts[mes] = {
            **valors, "mateix_mes_any_anterior": imports.get(mes - 12),
            CALENDARI: calendari, FI_ACREDITADA: ajustada,
        }
    cobertura = Counter(estats.values())
    return punts, subtotals, {
        "estat_categoria": estat, "mesos_historia": len(mesos), "mesos_amb_valor": len(observats),
        "mesos_complets": cobertura["complet_observat"] + cobertura["zero_acreditat"],
        "mesos_zero_acreditat": cobertura["zero_acreditat"],
        "mesos_observats_sense_cobertura": cobertura["observat_cobertura_desconeguda"],
        "mesos_sense_observacions": cobertura["sense_observacions"],
        "mesos_amb_incidencia": cobertura["incidencia_registre"] + cobertura["possible_duplicat"],
        "mesos_amb_coincidencies": sum(bool(coincidencies(files)) for files in per_mes.values()),
        "files_sense_mes": len(per_mes.get(None, ())),
        "mesos_amb_valor_12": sum(valor is not None for valor in recents[12]),
        "quotes_inferides": len(quotes), "conceptes_pendents_calendari": sum(pendents.values()),
        "motius_pendents_calendari": "|".join(f"{motiu}:{n}" for motiu, n in sorted(pendents.items())),
        **(_extraordinaris(per_mes, anual, [fet for fet in fets if fet.tipus in {"extraordinari", "finalitzat"}])
           if categoria == "altres" else {}),
        **{f"fets_{tipus}": sum(fet.tipus == tipus for fet in fets) for tipus in sorted(TIPUS_FET)},
    }
