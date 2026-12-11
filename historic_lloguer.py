"""Evidència de registre i candidats puntuals per a IBI i assegurança."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from statistics import median

import pandas as pd

from conciliacio_lloguer import duplicats_potencials_lloguer
from configuracio_obligacions import clau_etiqueta, mes_iso


IBI = "Ajuntament de Barcelona"
ASSEGURANCA = "Seguro hogar"
INTERVALS = {IBI: (3, 12), ASSEGURANCA: (12,)}
CONCEPTES = {clau_etiqueta(nom): nom for nom in INTERVALS}
MODELS = {
    IBI: ("ultim_rebut", "ultim_cicle", "mediana", "tendencia"),
    ASSEGURANCA: ("ultim_rebut", "mediana", "tendencia"),
}
SUPORT_FASE = {3: 1, 12: 2}  # cicles consecutius
SUPORT_IMPORT = {"ultim_rebut": 1, "ultim_cicle": 1, "mediana": 3, "tendencia": 4}
CENTIM = Decimal("0.01")
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class MesRegistre:
    mes: pd.Period
    files: int
    import_signat: Decimal | None
    sortida_neta: Decimal | None
    tipus: str
    estat_cobertura: str
    candidat: Decimal | None = None


@dataclass(frozen=True)
class Cicle:
    any: int
    estat: str
    interval: int | None
    fase: int | None
    rebuts: dict[pd.Period, Decimal]
    motiu: str
    cobertura_acreditada: bool

    @property
    def regim(self):
        return f"{self.interval}:{self.fase + 1}" if self.interval is not None else "indeterminat"


@dataclass(frozen=True)
class Regim:
    fase: int | None = None
    cicles: tuple[Cicle, ...] = ()
    rebuts: tuple[tuple[pd.Period, Decimal], ...] = ()
    motiu: str = ""


def finestra_cobertura(inici, final):
    inici, final = mes_iso(inici), mes_iso(final)
    if (inici is None) != (final is None) or inici is not None and inici > final:
        raise ValueError("calen els dos extrems ordenats de la cobertura")
    return inici, final


def _mes_registre(mes, files, duplicats, signe, cobert, exclos, data_invalida):
    if exclos:
        return MesRegistre(mes, len(files), None, None, "exclos", "mes_exclos")
    if any(fila.motiu == "moviment_tarda" for fila in files):
        return MesRegistre(mes, len(files), None, None, "ambigu", "moviment_tarda")
    if any(fila.estat != "admissible" for fila in files):
        return MesRegistre(mes, len(files), None, None, "ambigu", "fila_no_admissible")
    if any(fila.referencia_fila in duplicats for fila in files):
        signat = sum((fila.import_signat_eur for fila in files), ZERO)
        return MesRegistre(mes, len(files), signat, None, "ambigu", "possible_duplicat")
    signat = sum((fila.import_signat_eur for fila in files), ZERO) if files else None
    cobertura = (
        "data_indeterminada" if data_invalida else "acreditada" if cobert else "no_acreditada"
    )
    net = (signat if signat is not None else ZERO) * signe if cobertura == "acreditada" else None
    positius = [
        fila for fila in files
        if fila.import_signat_eur * signe > 0 and fila.naturalesa in {"", "ordinari"}
    ]
    # Un ajust o una devolució coexistent pot rectificar el rebut. Cal evidència
    # separada per atribuir-los sense convertir el net en una quota ordinària.
    incidencies = any(
        fila.naturalesa == "parcial"
        or fila.naturalesa == "ordinari" and fila.import_signat_eur * signe <= 0
        or bool(positius) and (fila.naturalesa in {"ajust", "devolucio"} or
                              not fila.naturalesa and fila.import_signat_eur * signe <= 0)
        for fila in files
    )
    if len(positius) > 1 or incidencies:
        return MesRegistre(mes, len(files), signat, net, "ambigu", cobertura)
    if positius:
        fila = positius[0]
        tipus = "ordinari_declarat" if fila.naturalesa else "candidat_sense_etiqueta"
        return MesRegistre(mes, len(files), signat, net, tipus, cobertura, fila.import_signat_eur * signe)
    if not files:
        tipus = "sense_moviment"
    elif all(fila.naturalesa == "extraordinari" for fila in files):
        tipus = "extraordinari"
    else:
        tipus = "ajust_o_devolucio"
    return MesRegistre(mes, len(files), signat, net, tipus, cobertura)


def mesos_ordinari(interval, fase):
    return tuple(mes for mes in range(1, 13) if (mes - 1) % interval == fase)


def _cicle(any_, files, intervals, tall):
    rebuts = {fila.mes: fila.candidat for fila in files if fila.candidat is not None}
    mesos = {mes.month for mes in rebuts}
    cobertura = len(files) == 12 and all(fila.estat_cobertura == "acreditada" for fila in files)
    tancat = pd.Period(f"{any_:04d}-12", freq="M") <= tall
    if any(fila.tipus == "ambigu" for fila in files):
        return Cicle(any_, "ambigu", None, None, rebuts, "moviments_ambigus", cobertura)
    if len(files) == 12 and all(fila.tipus != "exclos" for fila in files):
        for interval in intervals:
            if mesos:
                fase = (min(mesos) - 1) % interval
                if mesos == set(mesos_ordinari(interval, fase)):
                    return Cicle(any_, "observat_complet", interval, fase, rebuts, "", cobertura)
    if not mesos and not tancat and all(fila.tipus != "exclos" for fila in files):
        return Cicle(any_, "obert", None, None, rebuts, "any_encara_obert", cobertura)
    if len(mesos) > 1 and not any(
        len({(mes - 1) % interval for mes in mesos}) == 1 for interval in intervals
    ):
        return Cicle(any_, "ambigu", None, None, rebuts, "fase_incoherent", cobertura)
    estat = "fragmentari" if tancat else "obert"
    return Cicle(any_, estat, None, None, rebuts, "cicle_sense_tots_els_mesos", cobertura)


class HistoricLloguer:
    """Construeix cohorts des de l'admissibilitat, independentment de la conciliació."""

    def __init__(self, registres, tall, mesos_exclosos, signe, cobertura=(None, None)):
        inici, final = cobertura
        self.tall = tall
        self.exclosos = {mes_iso(mes) for mes in mesos_exclosos}
        self.sense_data = {
            CONCEPTES[clau_etiqueta(fila.concepte)]
            for fila in registres
            if fila.data_registre is None and clau_etiqueta(fila.concepte) in CONCEPTES
        }
        per_mes = defaultdict(list)
        primer = inici
        for fila in registres:
            if fila.data_registre is None:
                continue
            mes = pd.Period(fila.data_registre, freq="M")
            if mes > tall:
                continue
            if fila.estat == "admissible":
                primer = min(primer, mes) if primer is not None else mes
            concepte = CONCEPTES.get(clau_etiqueta(fila.concepte))
            if concepte is not None:
                per_mes[concepte, mes].append(fila)
        if per_mes:
            primer_incident = min(mes for _, mes in per_mes)
            primer = min(primer, primer_incident) if primer is not None else primer_incident
        duplicats = duplicats_potencials_lloguer(registres)
        self.mesos, self.cicles, self.moviments = {}, {}, []
        rang = pd.period_range(primer, tall, freq="M") if primer is not None and primer <= tall else ()
        for concepte, intervals in INTERVALS.items():
            anual = defaultdict(list)
            for mes in rang:
                fila = _mes_registre(
                    mes, per_mes[concepte, mes], duplicats, signe,
                    inici is not None and inici <= mes <= final,
                    mes in self.exclosos, concepte in self.sense_data,
                )
                self.mesos[concepte, mes] = fila
                anual[mes.year].append(fila)
            self.cicles[concepte] = tuple(_cicle(any_, files, intervals, tall) for any_, files in anual.items())
        for fila in registres:
            concepte = CONCEPTES.get(clau_etiqueta(fila.concepte))
            if concepte is None:
                continue
            mes = pd.Period(fila.data_registre, freq="M") if fila.data_registre else None
            admissible = fila.estat == "admissible"
            mes_historic = self.mesos.get((concepte, mes))
            estat = (
                "possible_duplicat" if fila.referencia_fila in duplicats else
                self.aptitud(concepte, mes_historic) if admissible and mes_historic and fila.naturalesa in {"", "ordinari"}
                and fila.import_signat_eur * signe > 0 else
                fila.naturalesa or "ajust_o_devolucio" if admissible else "exclos"
            )
            self.moviments.append({
                "concepte": concepte, "mes_registre": mes,
                "import_signat_eur": fila.import_signat_eur if admissible else None,
                "estat_aptitud": estat, "motiu": fila.motiu,
            })

    def regim(self, concepte, interval, fase_explicita=None):
        """Tria només la cohort del règim més recent, amb suport de cicles consecutius."""
        if interval not in INTERVALS[concepte]:
            return Regim(motiu="interval_desconegut_o_no_admes")
        if concepte in self.sense_data:
            return Regim(motiu="moviments_amb_data_indeterminada")
        cicles = list(self.cicles[concepte])
        obert = cicles.pop() if cicles and cicles[-1].estat == "obert" else None
        if not cicles:
            return Regim(motiu="sense_cicles_tancats")
        darrer = cicles[-1]
        if darrer.estat != "observat_complet":
            return Regim(motiu=darrer.motiu)
        if darrer.interval != interval or fase_explicita is not None and darrer.fase != fase_explicita:
            return Regim(motiu="regim_historic_incompatible")
        if obert is not None:
            esperats = set(mesos_ordinari(interval, darrer.fase))
            if any(mes.month not in esperats for mes in obert.rebuts):
                return Regim(motiu="fase_recent_incoherent")
            for num in esperats:
                mes = pd.Period(f"{obert.any:04d}-{num:02d}", freq="M")
                fila = self.mesos.get((concepte, mes))
                if fila and (fila.tipus == "exclos" or
                             fila.estat_cobertura == "acreditada" and mes not in obert.rebuts):
                    return Regim(motiu="fraccio_recent_sense_evidencia")
        comparables = []
        for cicle in reversed(cicles):
            if cicle.regim != darrer.regim:
                break
            comparables.append(cicle)
        minim = SUPORT_FASE[interval] if fase_explicita is None else 1
        if len(comparables) < minim:
            return Regim(cicles=tuple(comparables), motiu="suport_de_fase_insuficient")
        rebuts = [
            rebut for cicle in reversed(comparables) for rebut in sorted(cicle.rebuts.items())
        ]
        if obert is not None:
            rebuts.extend(sorted(obert.rebuts.items()))
        return Regim(darrer.fase, tuple(comparables), tuple(rebuts))

    def cicle_mes(self, concepte, mes):
        return next((cicle for cicle in self.cicles[concepte] if cicle.any == mes.year), None)

    def aptitud(self, concepte, fila):
        if fila.tipus == "ordinari_declarat":
            return "ordinari_declarat"
        if fila.candidat is None:
            return fila.tipus
        cicle = self.cicle_mes(concepte, fila.mes)
        if cicle.estat == "observat_complet":
            if cicle.interval == 3 or any(
                vei.regim == cicle.regim and abs(vei.any - cicle.any) == 1 for vei in self.cicles[concepte]
            ):
                return "ordinari_inferit"
        if cicle.estat == "obert":
            for interval in INTERVALS[concepte]:
                regim = self.regim(concepte, interval)
                if any(mes == fila.mes for mes, _ in regim.rebuts):
                    return "ordinari_inferit"
        return "naturalesa_indeterminada"


def estimar_import(model, regim, mes):
    """Compara la mateixa fracció del cicle. La tendència és experimental."""
    rebuts = [(data.year, valor) for data, valor in regim.rebuts if data.month == mes.month]
    valors_cicle = [valor for cicle in regim.cicles for data, valor in cicle.rebuts.items()
                    if data.month == mes.month]
    minim = SUPORT_IMPORT[model]
    mostra = valors_cicle if model == "ultim_cicle" else rebuts
    n = len(mostra)
    if regim.fase is None or n < minim:
        return None, n, regim.motiu or "mostra_d_import_insuficient"
    if model == "ultim_cicle":
        valor = valors_cicle[0]
    elif model == "ultim_rebut":
        valor = rebuts[-1][1]
    elif model == "mediana":
        valor = median([valor for _, valor in rebuts[-minim:]])
    else:
        tram = rebuts[-minim:]
        any_darrer, darrer = tram[-1]
        if any_darrer - tram[0][0] != minim - 1 or not 1 <= mes.year - any_darrer <= 2:
            return None, n, "tendencia_fora_del_suport_temporal"
        increment = (darrer - tram[0][1]) / (minim - 1)
        valor = darrer + increment * (mes.year - any_darrer)
        if valor <= 0:
            return None, n, "tendencia_no_positiva"
    return valor.quantize(CENTIM), n, ""
