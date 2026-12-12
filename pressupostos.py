"""Comparació pressupostària mensual i projecció condicionada sobre punts injectats."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext

import pandas as pd

from configuracio_obligacions import clau_etiqueta, data_iso, mes_iso
from incertesa_financera import HORITZONS
from previsio_financera import FINESTRES, HORITZO, _precisio, _suma
from previsio_oci import COMPLET


ZERO = Decimal(0)
LIMITS_VALIDS = {"valid", "zero"}
HIPOTESI = "minim_entre_punt_oci_i_limit_per_categoria_i_mes"
ESTATS_AMB_RANG = {"rang_empiric_orientatiu", "sensibilitat_protocol_alternatiu"}
CAMPS_BASE = ("ingressos", "fixe", "oci", "despeses", "balanc")
CAMPS_COMPARACIO = (
    "mes_objectiu", "categoria", "mode_pressupost", "versio_vigent_des_de", "estat_limit",
    "limit_eur", "observat_eur", "estat_real", "real_eur", "desviacio_real_eur",
)


@dataclass(frozen=True)
class VersioPressupost:
    files: tuple
    vigent_des_de: str
    disponible_des_de: str
    vigent_fins: str | None = None


@dataclass(frozen=True)
class ObjectiuExcedent:
    finestra: str
    horitzo: int
    import_eur: Decimal


@dataclass(frozen=True)
class ResultatPressupost:
    aptitud: pd.DataFrame
    mensual: pd.DataFrame
    acumulats: pd.DataFrame
    projeccio: pd.DataFrame
    retrospectiu: pd.DataFrame


def _import(valor):
    if valor is None or pd.isna(valor) or isinstance(valor, str) and not valor.strip():
        return None
    try:
        import_eur = Decimal(str(valor))
    except InvalidOperation:
        raise ValueError("Cal un import decimal") from None
    if not import_eur.is_finite():
        raise ValueError("Cal un import finit")
    return import_eur


def _diferencia(a, b):
    return a - b if a is not None and b is not None else None


def _etiquetes(categories):
    valors = defaultdict(set)
    for etiqueta in categories:
        if clau := clau_etiqueta(etiqueta):
            valors[clau].add(etiqueta)
    return {clau: min(noms, key=lambda nom: (nom.casefold(), nom)) for clau, noms in valors.items()}


def _aptitud(files, categories, no_aplicables):
    entrades = defaultdict(list)
    for fila in files:
        entrades[clau_etiqueta(fila["Categoria"])].append(fila)
    resultats = {}
    for clau in sorted(entrades.keys() | categories.keys()):
        grup = entrades[clau]
        etiqueta = grup[0]["Categoria"] if grup else categories[clau]
        estat, motiu, limit = "absent", "sense_fila", None
        if len(grup) > 1:
            estat, motiu = "duplicat", "mes_d_una_fila_per_categoria"
        elif not clau:
            estat, motiu = "desconegut", "etiqueta_buida"
        elif clau not in categories:
            estat, motiu = (("no_aplicable", "fora_d_oci") if clau in no_aplicables
                            else ("desconegut", "categoria_fora_del_cataleg"))
        elif grup:
            try:
                valor = _import(grup[0]["Limit"])
                if grup[0].get("estat_import") == "invalid" or valor is not None and valor < ZERO:
                    raise ValueError
            except ValueError:
                estat, motiu = "incompatible", "import_invalid_o_negatiu"
            else:
                if valor is None:
                    motiu = "import_absent"
                else:
                    estat, motiu, limit = ("zero" if valor == ZERO else "valid"), "", valor
        resultats[clau] = dict(
            categoria=categories.get(clau, etiqueta), etiqueta_configuracio=etiqueta if grup else None,
            abast_categoria="oci" if clau in categories else "fora_d_oci" if clau in no_aplicables else "desconegut",
            files_configuracio=len(grup), estat_limit=estat, motiu_limit=motiu, limit_eur=limit,
        )
    return resultats


def _preparar_limits(actuals, versions, categories, no_aplicables, emeses):
    if actuals is not None and versions:
        raise ValueError("Trieu una configuració actual o un historial de versions")
    inventari = []
    origen_actual = "pressupost_actual_sense_vigencia"
    if actuals is not None:
        inventari.append((None, None, None, origen_actual, _aptitud(actuals, categories, no_aplicables)))
    elif not versions:
        inventari.append((None, None, None, "sense_configuracio", _aptitud((), categories, no_aplicables)))
    for versio in versions:
        inici, final = mes_iso(versio.vigent_des_de), mes_iso(versio.vigent_fins)
        disponible = data_iso(versio.disponible_des_de)
        if inici is None or disponible is None or final is not None and final < inici:
            raise ValueError("Vigència o disponibilitat de versió incompatible")
        inventari.append((inici, final, disponible, "versio_datada", _aptitud(versio.files, categories, no_aplicables)))
    if len({inici for inici, *_ in inventari}) != len(inventari):
        raise ValueError("Dues versions amb el mateix inici de vigència")
    inventari.sort(key=lambda entrada: entrada[0])

    def seleccionar(mes, referencia):
        for inici, final, disponible, mode, limits in reversed(inventari):
            if inici is None:
                return mode, None, limits
            if inici <= mes and disponible <= referencia:
                if final is None or mes <= final:
                    return mode, inici, limits
                break
        return "sense_versio_vigent_disponible", None, {}

    aptitud = [
        dict(vigent_des_de=inici, vigent_fins=final, disponible_des_de=disponible,
             mode_pressupost=mode, categoria_en_emissio=clau in emeses, **fila)
        for inici, final, disponible, mode, limits in inventari for clau, fila in limits.items()
    ]
    return seleccionar, aptitud


def _comparacio(mes, clau, etiqueta, configuracio, observats):
    mode, versio, limits = configuracio
    limit = limits.get(clau, {})
    observat, estat_real = observats.get((mes, clau), (None, "sense_observacions"))
    real = observat if estat_real in COMPLET else None
    topall = limit.get("limit_eur")
    return dict(mes_objectiu=mes, categoria=etiqueta, mode_pressupost=mode, versio_vigent_des_de=versio,
                estat_limit=limit.get("estat_limit", "absent"), limit_eur=topall, observat_eur=observat,
                estat_real=estat_real, real_eur=real, desviacio_real_eur=_diferencia(topall, real))


def _acumular(files, h):
    finestra = files[:h]
    camps = ("previst_eur", "real_eur", "limit_eur")
    sumes = {camp: _suma([fila[camp] for fila in finestra]) for camp in camps}
    limit = sumes["limit_eur"]
    return dict(horitzo=h, mes_inici=finestra[0]["mes_objectiu"], mes_final=finestra[-1]["mes_objectiu"],
                categoria=finestra[0]["categoria"], mesos_amb_limit=sum(f["limit_eur"] is not None for f in finestra),
                mesos_amb_real=sum(f["real_eur"] is not None for f in finestra), **sumes,
                desviacio_real_eur=_diferencia(limit, sumes["real_eur"]),
                desviacio_prevista_eur=_diferencia(limit, sumes["previst_eur"]))


def _projeccio(clau, fila_base, mensuals, emeses):
    finestra, h = clau
    cobertures = [{c for c, f in mes.items() if f["estat_limit"] in LIMITS_VALIDS} for mes in mensuals]
    cobertes = set().union(*cobertures)
    estable = all(c == cobertures[0] for c in cobertures)
    parelles = [(mes[c]["previst_eur"], mes[c]["limit_eur"]) for mes, cobertura in zip(mensuals, cobertures)
                for c in sorted(cobertura)]
    subtotal = _suma([limit for _, limit in parelles]) if estable else None
    ambit = ("sense_limits" if not cobertes else "abast_variable" if not estable
             else "oci_complet" if cobertes == emeses else "oci_parcial")
    base = {p: fila_base[p] for p in CAMPS_BASE}
    diferencia_despeses = None
    punts_complets = all(
        mes[c]["previst_eur"] is not None for mes, cobertura in zip(mensuals, cobertures) for c in emeses | cobertura
    )
    if cobertes and base["oci"] is not None and punts_complets:
        diferencia_despeses = sum((min(punt, limit) - punt for punt, limit in parelles), ZERO)

    def condicionar(partida, signe):
        return (base[partida] + signe * diferencia_despeses
                if base[partida] is not None and diferencia_despeses is not None else None)

    oci, despeses, balanc = (condicionar(p, signe) for p, signe in (("oci", 1), ("despeses", 1), ("balanc", -1)))
    return dict(
        finestra=finestra, horitzo=h, mes_inici=fila_base["mes_inici"], mes_final=fila_base["mes_final"],
        abast_pressupost=ambit, categories_oci_en_emissio=len(emeses),
        categories_oci_amb_limit=len(cobertes & emeses), categories_amb_limit_fora_emissio=len(cobertes - emeses),
        mesos_amb_limit=sum(bool(c) for c in cobertures), **{f"{p}_base_eur": v for p, v in base.items()},
        subtotal_limits_oci_eur=subtotal, pressupost_financer_complet=False,
        hipotesi=HIPOTESI if cobertes else None, oci_condicionat_eur=oci, despeses_condicionades_eur=despeses,
        excedent_condicionat_eur=balanc, diferencia_despeses_eur=_diferencia(despeses, base["despeses"]),
        diferencia_excedent_eur=_diferencia(balanc, base["balanc"]),
    )


def _afegir_incertesa(resultat, rangs):
    for serie in ("oci", "balanc"):
        compatible = serie == "balanc" or resultat["abast_pressupost"] == "oci_complet"
        if not compatible:
            continue
        for nivell, fila in rangs.get((resultat["finestra"], resultat["horitzo"], serie), {}).items():
            prefix = f"{serie}_base_t32_{nivell}"
            if (mes_iso(fila["mes_inici"]) != resultat["mes_inici"]
                    or mes_iso(fila["mes_final"]) != resultat["mes_final"]
                    or _import(fila["prediccio_puntual_eur"]) != resultat[f"{serie}_base_eur"]):
                raise ValueError("Finestra o punt base incompatible amb FIN-P15")
            estat = fila["estat_incertesa"]
            if estat in ESTATS_AMB_RANG | {"informacio_insuficient", "prediccio_absent"}:
                resultat[f"{prefix}_estat"] = estat
                resultat[f"{prefix}_protocol"] = fila["protocol"]
                for camp in ("disponibilitat", "representativitat", "residus_elegibles", "finestres_disjuntes"):
                    resultat[f"{prefix}_{camp}"] = fila.get(camp)
                if estat in ESTATS_AMB_RANG:
                    baix, alt = (_import(fila[f"rang_{extrem}_eur"]) for extrem in ("inferior", "superior"))
                    if baix is None or alt is None or baix > alt or resultat[f"{serie}_base_eur"] is None:
                        raise ValueError("Rang incompatible a FIN-P15")
                    resultat.update({f"{prefix}_inferior_eur": baix, f"{prefix}_superior_eur": alt})


def calcular_pressupost(operatives, punts_oci, categories_oci, *, origen, limits_actuals=None,
                        versions=(), categories_no_aplicables=(), observats=(), incertesa=(), objectiu=None):
    """Compara imports EUR signats. Les desviacions són límit menys despesa.

    Operatives té claus (finestra, horitzó) de FIN-P01/P02 i punts_oci té claus
    (mes, categoria), amb imports absents explícits. Observats injecta els parells
    (import, estat de resum_mes d'Oci) per clau. Incertesa admet files de FIN-P15.
    """
    origen = data_iso(origen)
    if origen is None or set(operatives) != set(HORITZONS):
        raise ValueError("Cal el contracte operatiu complet H1–H12")
    mesos = list(pd.period_range(pd.Period(origen, freq="M") + 1, periods=HORITZO, freq="M"))
    base = {}
    for (finestra, h), fila in operatives.items():
        inici = mes_iso(fila["mes_inici"] if finestra == "acumulada" else fila.get("mes_inici", fila.get("mes_objectiu")))
        final = mes_iso(fila["mes_final"] if finestra == "acumulada" else fila.get("mes_final", fila.get("mes_objectiu")))
        if (data_iso(fila["origen"]) != origen or (fila["moneda"], fila["politica"]) != ("EUR", "R1")
                or final != mesos[h - 1] or inici != (mesos[0] if finestra == "acumulada" else final)):
            raise ValueError("Contracte temporal, moneda o política incompatible")
        base[finestra, h] = dict(mes_inici=inici, mes_final=final, **{c: _import(fila[f"{c}_eur"]) for c in CAMPS_BASE})

    categories = _etiquetes(categories_oci)
    punts = {}
    for (mes, categoria), valor in punts_oci.items():
        clau = mes_iso(mes), clau_etiqueta(categoria)
        if clau in punts or clau[0] not in mesos or clau[1] not in categories:
            raise ValueError("Clau de previsió d'Oci incompatible o duplicada")
        punts[clau] = _import(valor)
    emeses = {c for _, c in punts}
    if set(punts) != {(m, c) for m in mesos for c in emeses}:
        raise ValueError("Cal explicitar els punts absents d'Oci")
    reals = {}
    for (mes, categoria), (valor, estat) in dict(observats).items():
        clau = mes_iso(mes), clau_etiqueta(categoria)
        if clau in reals or clau[0] is None or clau[1] not in categories:
            raise ValueError("Clau de real d'Oci incompatible o duplicada")
        reals[clau] = _import(valor), estat
    seleccionar, aptitud = _preparar_limits(limits_actuals, tuple(versions), categories,
                                            _etiquetes(categories_no_aplicables), emeses)
    rangs = defaultdict(dict)
    for fila in incertesa:
        serie = fila["serie"]
        if serie not in {"oci", "balanc"}:
            continue
        finestra, h, nivell = fila["finestra"], int(fila["horitzo"]), int(fila["nivell_solicitat_pct"])
        grup = rangs[finestra, h, serie]
        if (data_iso(fila["origen"]) != origen or (finestra, h) not in base or nivell not in {80, 95} or nivell in grup
                or any(_import(fila[c]) is not None for c in ("nivell_nominal_pct", "interval_inferior_eur",
                                                              "interval_superior_eur"))):
            raise ValueError("Qualificació o clau incompatible a FIN-P15")
        grup[nivell] = fila
    meta = dict(origen=origen, moneda="EUR")
    if objectiu is not None:
        clau_objectiu = objectiu.finestra, objectiu.horitzo
        import_objectiu = _import(objectiu.import_eur)
        if clau_objectiu not in base or import_objectiu is None or import_objectiu < ZERO:
            raise ValueError("Objectiu d'excedent incompatible")
    else:
        clau_objectiu, import_objectiu = None, None

    imports = [*punts.values(), import_objectiu, *(v for v, _ in reals.values()),
               *(f["limit_eur"] for f in aptitud), *(f[c] for f in base.values() for c in CAMPS_BASE)]
    mensuals, modes, projeccions, retrospectius = [], [], [], []
    with localcontext() as decimal:
        decimal.prec = _precisio(imports)
        for h, mes in enumerate(mesos, start=1):
            configuracio = seleccionar(mes, origen)
            modes.append(configuracio[0])
            mensual = {}
            for clau, etiqueta in categories.items():
                fila = _comparacio(mes, clau, etiqueta, configuracio, reals)
                punt = punts.get((mes, clau))
                mensual[clau] = dict(**meta, horitzo=h, **fila, previst_eur=punt,
                                     estat_punt="disponible" if punt is not None else
                                     "punt_absent" if clau in emeses else "fora_emissio",
                                     desviacio_prevista_eur=_diferencia(fila["limit_eur"], punt))
            mensuals.append(mensual)
        for clau in HORITZONS:
            finestra, h = clau
            grup = mensuals[:h] if finestra == "acumulada" else mensuals[h - 1:h]
            modes_finestra = set(modes[:h] if finestra == "acumulada" else modes[h - 1:h])
            resultat = dict(**meta, mode_pressupost=next(iter(modes_finestra)) if len(modes_finestra) == 1 else "mixt",
                            **_projeccio(clau, base[clau], grup, emeses))
            resultat.update(objectiu_excedent_eur=None, marge_excedent_base_eur=None,
                            ajust_global_necessari_eur=None, marge_excedent_condicionat_eur=None)
            if clau == clau_objectiu:
                marge = _diferencia(resultat["balanc_base_eur"], import_objectiu)
                resultat.update(objectiu_excedent_eur=import_objectiu, marge_excedent_base_eur=marge,
                                ajust_global_necessari_eur=max(ZERO, -marge) if marge is not None else None,
                                marge_excedent_condicionat_eur=_diferencia(resultat["excedent_condicionat_eur"], import_objectiu))
            _afegir_incertesa(resultat, rangs)
            projeccions.append(resultat)
        acumulats = [dict(**meta, **_acumular([mes[clau] for mes in mensuals], h))
                     for h in FINESTRES for clau in categories]
        for mes, clau in sorted(reals):
            configuracio = seleccionar(mes, mes.start_time.date())
            fila = _comparacio(mes, clau, categories[clau], configuracio, reals)
            contrast = ("descriptiu_pressupost_actual" if configuracio[0] == "pressupost_actual_sense_vigencia"
                        else "versio_vigent_i_disponible" if configuracio[0] == "versio_datada"
                        else "sense_pressupost_acreditable")
            retrospectius.append(dict(moneda="EUR", **fila, tipus_contrast=contrast))
    return ResultatPressupost(
        pd.DataFrame(aptitud, columns=["vigent_des_de", "vigent_fins", "disponible_des_de", "mode_pressupost",
                    "categoria_en_emissio", "categoria", "etiqueta_configuracio", "abast_categoria",
                    "files_configuracio", "estat_limit", "motiu_limit", "limit_eur"]),
        pd.DataFrame([fila for mes in mensuals for fila in mes.values()], columns=[
            *meta, "horitzo", *CAMPS_COMPARACIO, "previst_eur", "estat_punt", "desviacio_prevista_eur",
        ]),
        pd.DataFrame(acumulats, columns=[
            *meta, "horitzo", "mes_inici", "mes_final", "categoria", "mesos_amb_limit", "mesos_amb_real", "previst_eur",
            "real_eur", "limit_eur", "desviacio_real_eur", "desviacio_prevista_eur",
        ]),
        pd.DataFrame(projeccions),
        pd.DataFrame(retrospectius, columns=["moneda", *CAMPS_COMPARACIO, "tipus_contrast"]),
    )
