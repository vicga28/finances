"""Previsió R1 d'Income sobre el registre original de DATA."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from statistics import mean, median
import re
import unicodedata

import pandas as pd

from configuracio_obligacions import clau_etiqueta, data_iso, mes_iso, text_cella
from diagnostic_fixe import CAMPS_DATA, _mes_aproximat
from historic_lloguer import finestra_cobertura
from normalitzacio_moviments import preparar_moviments_economics
from temporalitat_registre import limit_captura, validar_cobertura, validar_dates_captura


ZERO = Decimal(0)
IMPORT = re.compile(r"[+-]?[0-9]+(?:[.,][0-9]+)?")
NOMINA = "nomina"
RESIDUALS = {"altres": "Altres", "transferencia": "Transferencia", "ticketswap": "Ticketswap"}
NATURALESES = ("ingres_genui", "devolucio", "compensacio", "moviment_diners", "indeterminada")
PUNTUALS = {"regularitzacio", "extraordinari_puntual"}
NO_ORDINARIS = PUNTUALS | {"devolucio", "compensacio", "moviment_diners"}
BASE = "mitjana_12"
ESTACIONAL = "mateix_mes_any_anterior"
SELECCIO_INICIAL = "estructura_mediana_3"
HIBRID = "estructura_mediana_3_estacional"
SELECCIO_OPERATIVA = HIBRID
ESTRUCTURALS = {SELECCIO_INICIAL: 3, "estructura_mediana_6": 6, HIBRID: 3}
MODELS = (BASE, ESTACIONAL, *ESTRUCTURALS)
ZERO_RESIDUAL = "zero_hipotesi"
TOTAL = "income"
FINESTRES = (3, 6, 12)
DESCOMPOSICIO = (
    "ordinari_observat_eur", "ajust_acreditat_eur", "paga_inferida_eur", "complement_inferit_eur",
    "puntual_projectat_eur", "n_ordinari", "n_paga", "n_complement",
    "suport_paga", "suport_complement", "mes_referencia_provisional", "import_estacional_provisional_eur",
    "calendari_confirmat", "mes_referencia_calendari",
)


def _clau(valor):
    return "".join(c for c in unicodedata.normalize("NFD", clau_etiqueta(valor))
                   if not unicodedata.combining(c))


def _import(valor):
    text = text_cella(valor)
    return Decimal(text.replace(",", ".")) if IMPORT.fullmatch(text) else None


@dataclass(frozen=True)
class Fila:
    categoria: str
    concepte: str
    font: str
    explicita: bool
    mes: pd.Period | None
    dia: date | None
    disponible: date | None
    import_eur: Decimal | None
    valida: bool
    naturalesa: str


@dataclass(frozen=True)
class FontIngressos:
    files: tuple[Fila, ...]
    captura: date
    disponible: date | None
    precisio: int


def preparar_font_ingressos(moviments, *, data_captura, snapshot_disponible_des_de=None, signe_ingres=1):
    """Conserva el flux signat i valida la còpia abans de seleccionar Income."""
    disponible = data_iso(snapshot_disponible_des_de)
    captura = limit_captura(data_iso(data_captura), disponible)
    if captura is None or signe_ingres not in (-1, 1):
        raise ValueError("calen la captura i el signe dels ingressos")
    if not moviments.columns.is_unique or not CAMPS_DATA <= set(moviments):
        raise ValueError("calen les columnes de DATA sense duplicitats")
    camps_data = {"disponible_des_de", "data_disponibilitat"} & set(moviments)
    if len(camps_data) > 1:
        raise ValueError("cal una sola columna de disponibilitat individual")
    camp_data = next(iter(camps_data), "disponible_des_de")
    dates = preparar_moviments_economics(moviments[["Any", "Mes", "Dia"]])["data_registre_economic"]
    camps = ["Any", "Mes", "Tipus", "Categoria", "Concepte", "Import", camp_data, "naturalesa", "font_salarial"]
    files = []
    for data, fila in zip(dates, moviments.reindex(columns=camps).itertuples(index=False, name=None)):
        any_, mes, tipus, categoria, concepte, raw, data_disponible, naturalesa, font = fila
        dia = data.date() if pd.notna(data) else None
        mes = data.to_period("M") if dia is not None else _mes_aproximat(any_, mes)
        mes = mes if pd.notna(mes) else None
        try:
            data_disponible = data_iso(data_disponible)
            temporal = data_disponible is None or dia is not None and dia <= data_disponible
        except ValueError:
            data_disponible, temporal = None, False
        validar_dates_captura(
            captura,
            registre_posterior=(dia is not None and dia > captura)
            or (mes is not None and mes > pd.Period(captura, freq="M")),
            disponibilitat_posterior=data_disponible is not None and data_disponible > captura,
        )
        if clau_etiqueta(tipus) != TOTAL:
            continue
        valor = _import(raw)
        if signe_ingres == -1 and valor is not None:
            valor = valor.copy_negate()
        concepte, font = clau_etiqueta(concepte), clau_etiqueta(font)
        files.append(Fila(_clau(categoria), concepte, font or concepte, bool(font), mes, dia,
                          data_disponible, valor, dia is not None and temporal and valor is not None,
                          _clau(naturalesa).replace(" ", "_")))
    imports = [fila.import_eur for fila in files if fila.import_eur is not None]
    enters = max((valor.adjusted() + 1 for valor in imports if valor), default=0)
    decimals = max((-valor.as_tuple().exponent for valor in imports), default=0)
    precisio = max(34, enters + decimals + len(str(len(files))) + 24)
    return FontIngressos(tuple(files), captura, disponible, precisio)


@dataclass(frozen=True)
class Canvi:
    disponible: date
    efectiu: date
    increment: Decimal

    @property
    def mes(self):
        return pd.Period(self.efectiu, freq="M") + int(self.efectiu.day > 1)


def llegir_canvis(dades):
    """Els imports acreditats són deltes del nivell ordinari mensual net."""
    camps = {"disponible_des_de", "data_efectiva", "increment_mensual_net_eur"}
    if not isinstance(dades, list):
        raise ValueError("cal una llista de canvis retributius")
    canvis = []
    for fila in dades:
        if not isinstance(fila, dict) or set(fila) != camps:
            raise ValueError("camps de canvi retributiu incorrectes")
        disponible, efectiu = data_iso(fila["disponible_des_de"]), data_iso(fila["data_efectiva"])
        increment = _import(fila["increment_mensual_net_eur"])
        if disponible is None or efectiu is None or increment is None or increment == ZERO:
            raise ValueError("canvi retributiu incomplet")
        canvis.append(Canvi(disponible, efectiu, increment))
    if len({canvi.efectiu for canvi in canvis}) != len(canvis):
        raise ValueError("cal un únic delta net per data efectiva")
    return tuple(sorted(canvis, key=lambda canvi: canvi.efectiu))


@dataclass(frozen=True)
class CalendariRetributiu:
    disponible: date
    inici: pd.Period
    fi: pd.Period | None
    mesos: frozenset[int]


@dataclass(frozen=True)
class PagamentPuntual:
    disponible: date
    efectiu: date
    import_eur: Decimal


@dataclass(frozen=True)
class ConfiguracioRetributiva:
    calendaris: tuple[CalendariRetributiu, ...] = ()
    puntuals: tuple[PagamentPuntual, ...] = ()


def llegir_configuracio_retributiva(dades):
    """Llegeix fets acreditats d'emissió sense ajustar l'històric."""
    if not isinstance(dades, dict) or dades.keys() - {"calendaris", "puntuals"}:
        raise ValueError("Camps desconeguts de configuració retributiva")
    calendaris, puntuals = [], []
    camps = {"disponible_des_de", "vigent_des_de", "mesos_addicionals"}
    for fila in dades.get("calendaris", []):
        if not isinstance(fila, dict) or not camps <= fila.keys() <= camps | {"vigent_fins"}:
            raise ValueError("Camps de calendari retributiu incorrectes")
        disponible = data_iso(fila["disponible_des_de"])
        inici, fi = mes_iso(fila["vigent_des_de"]), mes_iso(fila.get("vigent_fins"))
        mesos = fila["mesos_addicionals"]
        if (disponible is None or inici is None or fi is not None and fi < inici
                or not isinstance(mesos, list) or any(type(m) is not int or not 1 <= m <= 12 for m in mesos)
                or len(set(mesos)) != len(mesos)):
            raise ValueError("Vigència, disponibilitat o mesos de calendari incorrectes")
        if any(c.disponible == disponible and (c.fi is None or inici <= c.fi)
               and (fi is None or c.inici <= fi) for c in calendaris):
            raise ValueError("Calendaris amb la mateixa disponibilitat i vigències sobreposades")
        calendaris.append(CalendariRetributiu(disponible, inici, fi, frozenset(mesos)))
    for fila in dades.get("puntuals", []):
        if not isinstance(fila, dict) or fila.keys() != {"disponible_des_de", "data_efectiva", "import_net_eur"}:
            raise ValueError("Camps de pagament puntual incorrectes")
        disponible, efectiu = data_iso(fila["disponible_des_de"]), data_iso(fila["data_efectiva"])
        import_puntual = _import(fila["import_net_eur"])
        if disponible is None or efectiu is None or import_puntual is None or import_puntual <= ZERO:
            raise ValueError("Pagament puntual incomplet")
        puntuals.append(PagamentPuntual(disponible, efectiu, import_puntual))
    if len({p.efectiu for p in puntuals}) != len(puntuals):
        raise ValueError("Cal un únic import puntual net per data efectiva")
    return ConfiguracioRetributiva(tuple(calendaris), tuple(puntuals))


def agrupar_ingressos(font, referencia, tall, *, exclosos=(), puntuacio=False):
    grups = defaultdict(lambda: defaultdict(list))
    if font.disponible is not None and font.disponible > referencia:
        return grups
    for fila in font.files:
        if fila.mes in exclosos or fila.mes is not None and fila.mes > tall:
            continue
        if not puntuacio and (fila.disponible and fila.disponible > referencia
                             or fila.mes is None and fila.disponible is None):
            continue
        grups[fila.categoria][fila.mes].append(fila)
    return grups


def _compatible(files, referencia=None):
    return all(fila.valida and (referencia is None or fila.disponible is None
                              or fila.disponible <= referencia) for fila in files)


def _fonts_positives(files):
    totals = defaultdict(Decimal)
    for fila in files:
        if fila.import_eur > ZERO and fila.naturalesa not in NO_ORDINARIS:
            totals[fila.font] += fila.import_eur
    return totals


def _regim(per_mes):
    """Una substitució en dos mesos consecutius obre un règim independent."""
    activa, inici, pendent = None, None, None
    anteriors = set()
    for mes in sorted(m for m in per_mes if m is not None):
        files = per_mes[mes]
        if not _compatible(files):
            continue
        totals = _fonts_positives(files)
        if not totals:
            continue
        explicites = {fila.font for fila in files if fila.explicita and fila.font in totals}
        opcions = explicites or totals.keys()
        principal = activa if not explicites and activa in totals else max(opcions, key=lambda f: (totals[f], f))
        if principal == activa:
            pendent = None
        elif pendent == (principal, mes - 1):
            if activa is not None:
                anteriors.add(activa)
            activa, inici, pendent = principal, mes - 1, None
        else:
            pendent = (principal, mes)
    return activa, inici, anteriors - {activa}, pendent


def _massa_canvi(mostra, nivell):
    if len(mostra) < 3 or mostra[-1][0] - 2 != mostra[0][0]:
        return False
    valors = [valor for _, valor in mostra]
    nou = median(valors)
    return max(valors) - min(valors) <= nou * Decimal(".05") and abs(nou - nivell) >= nivell * Decimal(".08")


def _nivells(principals):
    """Separa el nivell ordinari d'excessos mensuals i identifica esglaons sostinguts."""
    if not principals:
        return {}, {}, None
    nivell = median([valor for _, valor in principals[:6]])
    ordinaris, nivells, canvi = {}, {}, None
    for index, (mes, valor) in enumerate(principals):
        finestra = principals[max(0, index - 2):index + 1]
        if _massa_canvi(finestra, nivell):
            nivell = median([v for _, v in finestra])
            canvi = finestra[0][0]
            for m, v in finestra:
                ordinaris[m] = nivells[m] = v
        if abs(valor - nivell) <= nivell * Decimal(".12"):
            ordinaris[mes] = valor
            recents = [v for m, v in sorted(ordinaris.items()) if m >= mes - 5 and (canvi is None or m >= canvi)]
            nivell = median(recents[-3:])
        nivells[mes] = ordinaris.get(mes, nivell)
    return ordinaris, nivells, canvi


def _recurrencia(observacions, tall):
    """Exigeix dos anys propers amb magnitud comparable i deixa fora els pics."""
    recurrents = {}
    for (mes_calendari, component), mostres in observacions.items():
        # Es parteix de l'observació més recent. Un pic aïllat no elimina la parella anterior.
        for index, (mes, ratio) in enumerate(mostres):
            grup = [(m, r) for m, r in mostres[:index]
                    if mes - 36 <= m < mes and max(r, ratio) <= min(r, ratio) * Decimal("1.5")]
            if grup and mes >= tall - 18:
                recurrents[mes_calendari, component] = (median([r for _, r in grup] + [ratio]),
                                                        {m for m, _ in grup} | {mes})
    return recurrents


@dataclass(frozen=True)
class PerfilNomina:
    font: str | None
    inici: pd.Period | None
    estat: str
    totals: dict
    ordinaris: dict
    recurrents: dict
    excessos: dict
    canvi: pd.Period | None
    mesos_amb_exces: int
    n_puntuals: int


def _perfil_nomina(per_mes, tall, canvis):
    activa, inici, anteriors, pendent = _regim(per_mes)
    if activa is None or pendent is not None or per_mes.get(None):
        estat = "font_salarial_pendent" if pendent is not None or activa is None else "registre_ambigu"
        return PerfilNomina(activa, inici, estat, {}, {}, {}, {}, None, 0, 0)
    totals, principals, components = {}, [], {}
    parcials = {canvi.mes - 1 for canvi in canvis if canvi.efectiu.day > 1}
    for mes in sorted(m for m in per_mes if m is not None and m >= inici):
        files = per_mes[mes]
        if not _compatible(files):
            continue
        propies = [f for f in files if f.font == activa or not f.explicita and f.font not in anteriors]
        principal = sum((f.import_eur for f in propies if f.font == activa and f.naturalesa not in NO_ORDINARIS), ZERO)
        if principal <= ZERO:
            continue
        totals[mes] = sum((f.import_eur for f in propies), ZERO)
        if mes in parcials:
            continue
        principals.append((mes, principal))
        components[mes] = sum((f.import_eur for f in propies if f.font != activa and f.naturalesa not in NO_ORDINARIS), ZERO)

    ordinaris, nivells, canvi = _nivells(principals)
    observacions = defaultdict(list)
    excessos = {}
    puntuals = set()
    for mes, principal in principals:
        ratio = (principal + components[mes] - nivells[mes]) / nivells[mes]
        if Decimal(".05") <= ratio <= Decimal("1.5"):
            component = "paga" if ratio >= Decimal(".6") else "complement"
            observacions[mes.month, component].append((mes, ratio))
            excessos[mes] = component, ratio
        elif ratio != ZERO:
            puntuals.add(mes)
        if totals[mes] != principal + components[mes]:
            puntuals.add(mes)
    recurrents = _recurrencia(observacions, tall)
    for clau, mostres in observacions.items():
        _, mesos_recurrents = recurrents.get(clau, (None, set()))
        puntuals.update(mes for mes, _ in mostres if mes not in mesos_recurrents)
    ordinaris = {mes: v for mes, v in ordinaris.items() if canvi is None or mes >= canvi}
    estat = "font_salarial_vigent" if ordinaris and max(ordinaris) >= tall - 3 else "nivell_ordinari_sense_suport_recent"
    return PerfilNomina(activa, inici, estat, totals, ordinaris, recurrents, excessos, canvi,
                        sum(map(len, observacions.values())), len(puntuals))


def _punt_nomina(perfil, model, mes, tall, canvis, calendari=None, puntual=ZERO):
    if perfil.estat != "font_salarial_vigent":
        return None, {}
    if model == ESTACIONAL:
        return perfil.totals.get(mes - 12) if mes - 12 <= tall else None, {}
    if model == BASE:
        anual = [perfil.totals.get(m) for m in pd.period_range(tall - 11, tall, freq="M")]
        return mean(anual) if all(v is not None for v in anual) else None, {}

    n = ESTRUCTURALS[model]
    recents = sorted(perfil.ordinaris.items())[-n:]
    if len(recents) < n:
        return None, {}
    base = median([valor for _, valor in recents])
    ordinari = median([valor + sum((c.increment for c in canvis if observat < c.mes <= mes), ZERO)
                       for observat, valor in recents])
    if ordinari <= ZERO:
        return None, {}
    paga, mesos_paga = perfil.recurrents.get((mes.month, "paga"), (ZERO, ()))
    complement, mesos_complement = perfil.recurrents.get((mes.month, "complement"), (ZERO, ()))
    detall = {
        "ordinari_observat_eur": base, "ajust_acreditat_eur": ordinari - base,
        "paga_inferida_eur": paga * base, "complement_inferit_eur": complement * base,
        "puntual_projectat_eur": ZERO, "n_ordinari": n,
        "n_paga": len(mesos_paga), "n_complement": len(mesos_complement),
        "suport_paga": "recurrencia_inferida" if mesos_paga else "sense_evidencia_suficient",
        "suport_complement": "recurrencia_inferida" if mesos_complement else "sense_evidencia_suficient",
    }
    anterior = mes - 12
    # Cada excés mensual és un únic senyal. Una recurrència ja inferida té prioritat.
    if calendari is not None and mes.month not in calendari.mesos:
        detall.update(calendari_confirmat="sense_addicional", paga_inferida_eur=ZERO, complement_inferit_eur=ZERO,
                      n_paga=0, n_complement=0, suport_paga="exclos_per_calendari",
                      suport_complement="exclos_per_calendari")
    elif calendari is not None:
        detall["calendari_confirmat"] = "addicional"
        if not (mesos_paga or mesos_complement):
            referencies = [m for m in perfil.excessos if m.month == mes.month and tall - 18 <= m <= tall]
            if not referencies:
                detall.update(calendari_confirmat="addicional_sense_import", puntual_projectat_eur=puntual)
                return None, detall
            referencia = max(referencies)
            component, ratio = perfil.excessos[referencia]
            camp_import = "paga_inferida_eur" if component == "paga" else "complement_inferit_eur"
            detall.update({camp_import: ratio * base, f"n_{component}": 1,
                           f"suport_{component}": "calendari_confirmat_import_observat",
                           "mes_referencia_calendari": referencia})
    elif model == HIBRID and not (mesos_paga or mesos_complement) and anterior <= tall:
        provisional = perfil.excessos.get(anterior)
        if provisional is not None:
            component, ratio = provisional
            import_provisional = ratio * base
            camp_import = "paga_inferida_eur" if component == "paga" else "complement_inferit_eur"
            detall.update({
                camp_import: import_provisional,
                f"n_{component}": 1, f"suport_{component}": "estacional_provisional",
                "mes_referencia_provisional": anterior, "import_estacional_provisional_eur": import_provisional,
            })
    valor = ordinari + detall["paga_inferida_eur"] + detall["complement_inferit_eur"]
    detall["puntual_projectat_eur"] = puntual
    return (valor + puntual if puntual else valor), detall


def _recurrencia_residual(per_mes, tall):
    conceptes = defaultdict(set)
    for mes, files in per_mes.items():
        if mes is not None and tall - 5 <= mes <= tall and _compatible(files):
            for fila in files:
                if fila.concepte and fila.import_eur > ZERO and fila.naturalesa not in NO_ORDINARIS:
                    conceptes[fila.concepte].add(mes)
    return sum(len(mesos) >= 3 and sum(m >= tall - 2 for m in mesos) >= 2 for mesos in conceptes.values())


def _sumar(valors):
    valors = list(valors)
    return sum(valors, ZERO) if valors and all(v is not None for v in valors) else None


def _resum(valors):
    disponibles = [valor for valor in valors if valor is not None]
    subtotal = sum(disponibles, ZERO) if disponibles else None
    complet = bool(valors) and len(disponibles) == len(valors)
    return {
        "prediccio_eur": subtotal if complet else None, "subtotal_conegut_eur": subtotal,
        "estat_prediccio": "complet" if complet else "parcial" if disponibles else "absent",
        "n_punts_esperats": len(valors), "n_punts_disponibles": len(disponibles),
        "n_punts_absents": len(valors) - len(disponibles),
    }


def precisio_suma(valors):
    valors = [v for v in valors if v is not None]
    enters = max((max(0, v.adjusted() + 1) for v in valors if v), default=0)
    decimals = max((-v.as_tuple().exponent for v in valors), default=0)
    return max(40, enters + max(0, decimals) + len(str(len(valors))) + 4)


def _resum_real(files, cobert, ambigu=False, referencia=None):
    if not cobert or ambigu or not _compatible(files, referencia):
        return None
    return sum((fila.import_eur for fila in files), ZERO)


@dataclass(frozen=True)
class OrigenIngressos:
    origen: date
    tall: pd.Period
    perfil: PerfilNomina
    categories: dict
    punts: dict
    detall_nomina: dict
    mesos_amb_estacional_provisional: set
    aptitud: dict


def calcular_origen(font, origen, rang, exclosos, canvis, model_nomina, configuracio=ConfiguracioRetributiva()):
    periode = pd.Period(origen, freq="M")
    tall = periode - 2
    coberts = (set(pd.period_range(rang[0], min(rang[1], tall), freq="M")) - exclosos
               if rang[0] is not None else set())
    grups = agrupar_ingressos(font, origen, tall, exclosos=exclosos)
    grups.setdefault(NOMINA, {})
    canvis = [canvi for canvi in canvis if canvi.disponible <= origen]
    calendaris = [c for c in configuracio.calendaris if c.disponible <= origen]
    puntuals = defaultdict(Decimal)
    for pagament in configuracio.puntuals:
        if pagament.disponible <= origen:
            puntuals[pd.Period(pagament.efectiu, freq="M")] += pagament.import_eur
    perfil = _perfil_nomina(grups[NOMINA], tall, canvis)
    mesos = pd.period_range(periode + 1, periods=12, freq="M")
    anual = pd.period_range(tall - 11, tall, freq="M")
    punts, detall, aptitud = {}, {}, {}
    mesos_amb_estacional_provisional = set()
    font_visible = font.disponible is None or font.disponible <= origen
    for cat, per_mes in sorted(grups.items()):
        noves = _recurrencia_residual(per_mes, tall) if cat != NOMINA else 0
        ambigua = any(not _compatible(files) for mes, files in per_mes.items() if mes is None or mes >= tall - 5)
        estat = perfil.estat if cat == NOMINA else (
            "categoria_sense_tractament" if cat not in RESIDUALS else "possible_font_recurrent" if noves
            else "registre_ambigu" if ambigua else "residual_no_recurrent")
        if not font_visible:
            estat = "font_no_disponible"
        base_residual = None
        if cat != NOMINA:
            referencies = [_resum_real(per_mes.get(m, ()), m in coberts, bool(per_mes.get(None))) for m in anual]
            if all(v is not None for v in referencies):
                base_residual = mean(referencies)
        punts[cat] = {}
        for mes in mesos:
            if cat == NOMINA:
                calendari = max((c for c in calendaris if c.inici <= mes and (c.fi is None or mes <= c.fi)),
                                key=lambda c: c.disponible, default=None)
                candidats = {model: _punt_nomina(perfil, model, mes, tall, canvis) for model in MODELS if model != HIBRID}
                candidats[HIBRID] = _punt_nomina(perfil, HIBRID, mes, tall, canvis, calendari, puntuals[mes])
                punts[cat][mes] = {model: valor for model, (valor, _) in candidats.items()}
                detall[mes] = candidats[model_nomina][1]
                if candidats[HIBRID][1].get("mes_referencia_provisional") is not None:
                    mesos_amb_estacional_provisional.add(mes)
            else:
                punts[cat][mes] = {
                    ZERO_RESIDUAL: ZERO if estat == "residual_no_recurrent" else None,
                    BASE: base_residual if font_visible else None,
                }
        naturaleses, imports = Counter(), defaultdict(Decimal)
        for files in per_mes.values():
            for fila in files:
                if fila.valida:
                    naturalesa = fila.naturalesa if fila.naturalesa in NATURALESES else "indeterminada"
                    naturaleses[naturalesa] += 1
                    imports[naturalesa] += fila.import_eur
        aptitud[cat] = {
            "aptitud": estat, "font_visible": font_visible, "mesos_coberts_12": len(coberts.intersection(anual))
            if font_visible else 0,
            "mesos_observats": sum(m is not None and _compatible(fs) for m, fs in per_mes.items()),
            "fonts_residuals_possiblement_recurrents": noves,
            **{f"n_{naturalesa}": naturaleses[naturalesa] for naturalesa in NATURALESES},
            **{f"{naturalesa}_observat_eur": imports[naturalesa] if naturaleses[naturalesa] else None
               for naturalesa in NATURALESES},
        }
    return OrigenIngressos(origen, tall, perfil, grups, punts, detall, mesos_amb_estacional_provisional, aptitud)


def comprovar_origen(font, origen, cobertura_r1_des_de, cobertura_r1_fins, excloure_mes_r1, model_nomina):
    origen = data_iso(origen)
    if origen is None or model_nomina not in MODELS:
        raise ValueError("cal data d'origen explícita i un candidat vàlid")
    rang = finestra_cobertura(cobertura_r1_des_de, cobertura_r1_fins)
    validar_cobertura(rang[1], font.captura)
    exclosos = {mes_iso(mes) for mes in excloure_mes_r1}
    if None in exclosos:
        raise ValueError("cal un mes d'exclusió")
    return origen, rang, exclosos


def _etiqueta(cat):
    return {NOMINA: "Nomina", **RESIDUALS}.get(cat, "Categoria sense tractament")


def predir_ingressos(font, *, origen, cobertura_r1_des_de=None, cobertura_r1_fins=None,
                     excloure_mes_r1=(), canvis=(), model_nomina=SELECCIO_OPERATIVA,
                     configuracio=ConfiguracioRetributiva()):
    """Emet punts, totals i acumulats H3/H6/H12 sense fitxers ni Streamlit."""
    origen, rang, exclosos = comprovar_origen(font, origen, cobertura_r1_des_de, cobertura_r1_fins,
                                             excloure_mes_r1, model_nomina)
    with localcontext() as ctx:
        ctx.prec = font.precisio
        context = calcular_origen(font, origen, rang, exclosos, canvis, model_nomina, configuracio)
        return emetre(context, model_nomina)


def emetre(context, model_nomina):
    mensual, acumulats = [], []
    per_mes = []
    perfil = context.perfil
    for h, mes in enumerate(context.detall_nomina, 1):
        punts = []
        for cat, models in context.punts.items():
            seleccionat = model_nomina if cat == NOMINA else ZERO_RESIDUAL if cat in RESIDUALS else None
            valor = models[mes].get(seleccionat)
            punts.append(valor)
            estat = context.aptitud[cat]["aptitud"]
            mensual.append({
                "gra": "categoria", "clau": cat, "categoria": _etiqueta(cat), "origen": context.origen,
                "tall_nominal_r1": context.tall, "mes_objectiu": mes, "horitzo": h,
                "model_assignat": seleccionat, "model_efectiu": seleccionat if valor is not None else None,
                "procedencia": ("DATA_R1_estructura_estacional" if seleccionat == HIBRID
                                else "DATA_R1_recurrencia_inferida" if cat == NOMINA and seleccionat in ESTRUCTURALS
                                else "DATA_R1_referencia_observada" if cat == NOMINA
                                else "hipotesi_residual" if seleccionat else None),
                "aptitud": estat if valor is not None or estat != "font_salarial_vigent"
                else "suport_insuficient_del_candidat",
                "inici_regim_salarial": perfil.inici if cat == NOMINA else None,
                "mesos_coberts_12": context.aptitud[cat]["mesos_coberts_12"],
                "font_visible": context.aptitud[cat]["font_visible"],
                **_resum([valor]),
                **{camp: context.detall_nomina[mes].get(camp) if cat == NOMINA else None for camp in DESCOMPOSICIO},
            })
        total_mes = _resum(punts)
        per_mes.append(total_mes)
        mensual.append({
            "gra": "conjunt", "clau": TOTAL, "categoria": "Income", "origen": context.origen,
            "tall_nominal_r1": context.tall, "mes_objectiu": mes, "horitzo": h,
            "model_assignat": model_nomina, "model_efectiu": "suma_categories" if total_mes["prediccio_eur"] is not None else None,
            "procedencia": "composicio_categories", **total_mes,
        })
        if h in FINESTRES:
            subtotals = [m["subtotal_conegut_eur"] for m in per_mes]
            n_complets = sum(m["prediccio_eur"] is not None for m in per_mes)
            esperats, disponibles, absents = (sum(m[camp] for m in per_mes) for camp in
                                              ("n_punts_esperats", "n_punts_disponibles", "n_punts_absents"))
            with localcontext() as ctx:
                ctx.prec = precisio_suma(subtotals)
                resum = _resum(subtotals)
            acumulats.append({
                "origen": context.origen, "mes_fi": mes, "horitzo": h,
                "n_mesos_complets": n_complets, **resum,
                "prediccio_eur": resum["subtotal_conegut_eur"] if n_complets == h else None,
                "estat_prediccio": "complet" if n_complets == h else "parcial" if disponibles else "absent",
                "n_punts_esperats": esperats, "n_punts_disponibles": disponibles, "n_punts_absents": absents,
            })
    return pd.DataFrame(mensual), pd.DataFrame(acumulats)
