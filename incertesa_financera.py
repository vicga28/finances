"""Errors aparellats i incertesa del flux financer, sobre l'avaluació T31.2."""

from collections import defaultdict
from decimal import Decimal, localcontext
from itertools import combinations, product

import pandas as pd

from avaluacio_financera import CAMPS_DETALL, PARTIDES_AVALUACIO, _suport_temporal
from avaluacio_fixe_financer import _reals_lloguer
from conciliacio_lloguer import normalitzar_lloguer
from configuracio_obligacions import data_iso, mes_iso
from diagnostic_ingressos import _fase
from diagnostic_oci import _errors
from incertesa_predictiva import POLITICA_INTERVALS, _interval, _suport_sense_solapament
from previsio_financera import FINESTRES, HORITZO, _precisio, _suma
from previsio_fixe import _import
from temporalitat_registre import validar_cobertura


NATIU = "T31.2"
PARCIAL = "T31.2_parcial"
ALTERNATIU = "T32_lloguer_mitjana_12_R1"
DESENVOLUPAMENT = "desenvolupament"
VALIDACIO = "validacio_temporal_inspeccionada"
NIVELLS = ("acreditada", "proxy_R1")
HORITZONS = tuple(("mensual", h) for h in range(1, HORITZO + 1)) + tuple(("acumulada", h) for h in FINESTRES)
PARTIDES_ALTERNATIVES = ("lloguer", "fixe", "despeses", "balanc")
PARCIALS = ("despeses_sense_lloguer", "balanc_sense_lloguer")
SERIES = {NATIU: PARTIDES_AVALUACIO, PARCIAL: PARCIALS, ALTERNATIU: PARTIDES_ALTERNATIVES}
COMPONENTS = ("ingressos", "oci", "serveis")
MINIM_DEPENDENCIA = POLITICA_INTERVALS[80]["minim_orientatiu"]
CLAU = ("origen", "mes_inici", "mes_final", "finestra", "fase", "horitzo")
CLAU_GRUP = ("fase", "finestra", "horitzo", "protocol", "serie", "disponibilitat")
QUANTILS = ("0", "0.025", "0.10", "0.25", "0.50", "0.75", "0.90", "0.975", "1")
METRIQUES = ("mae_eur", "rmse_eur", "biaix_eur")


def _valor(valor):
    return _import(valor or None)


def _boolea(valor):
    if valor not in {"True", "False"}:
        raise ValueError("Indicador de compatibilitat invàlid")
    return valor == "True"


def llegir_mostra(detall, mesures, traca, referencia):
    """Comprova la clau comuna, l'abast i els denominadors arxivats."""
    finestres, mensuals, grups = {}, {}, defaultdict(list)
    if not set(CAMPS_DETALL) <= set(detall.columns):
        raise ValueError("Falten columnes a FIN-P05")
    for fila in detall.to_dict("records"):
        origen, inici, final = data_iso(fila["origen"]), mes_iso(fila["mes_inici"]), mes_iso(fila["mes_final"])
        h, finestra, fase = int(fila["horitzo"]), fila["finestra"], fila["fase"]
        base = pd.Period(origen, freq="M")
        inici_esperat = final if finestra == "mensual" else base + 1
        if (origen is None or origen > referencia or inici is None or final is None or (finestra, h) not in HORITZONS
                or final != base + h or inici != inici_esperat or fase not in {DESENVOLUPAMENT, VALIDACIO}
                or {_fase(m) for m in pd.period_range(inici, final, freq="M")} != {fase}):
            raise ValueError("Finestra incompatible a FIN-P05")
        clau = origen, finestra, h
        if clau in finestres:
            raise ValueError("Finestra duplicada a FIN-P05")
        fila.update(origen=origen, mes_inici=inici, mes_final=final, horitzo=h)
        for serie in PARTIDES_AVALUACIO:
            camps = [f"{serie}_{camp}_eur" for camp in ("prediccio", "real", "error")]
            punt, real, error = (_valor(fila[camp]) for camp in camps)
            fila.update(zip(camps, (punt, real, error)))
            nivell = fila[f"{serie}_disponibilitat"]
            comparable = _boolea(fila[f"{serie}_abast_comparable"])
            if (nivell not in {*NIVELLS, "absent"} or (real is not None and final > pd.Period(referencia, freq="M") - 2)
                    or (error is not None) != (comparable and punt is not None and real is not None)
                    or error is not None and nivell == "absent"):
                raise ValueError("Puntuació incompatible a FIN-P05")
            if error is not None:
                with localcontext() as decimal:
                    decimal.prec = _precisio((punt, real, error))
                    if punt - real != error:
                        raise ValueError("Signe o precisió incompatible a FIN-P05")
        finestres[clau] = fila
        grups[fase, finestra, h].append(fila)
        if finestra == "mensual":
            mensuals[origen, final] = fila

    arxivades = {}
    for fila in mesures.to_dict("records"):
        fase, finestra, h = fila["fase"], fila["finestra"], int(fila["horitzo"])
        serie, nivell = fila["serie"], fila["disponibilitat"]
        clau = fase, finestra, h, NATIU, serie, nivell
        if clau in arxivades or serie not in PARTIDES_AVALUACIO or nivell not in NIVELLS:
            raise ValueError("Clau incompatible a FIN-P06")
        grup = grups[fase, finestra, h]
        puntuables = [f for f in grup if f[f"{serie}_disponibilitat"] == nivell and f[f"{serie}_error_eur"] is not None]
        mesos, disjuntes = _suport_temporal(puntuables)
        if (not grup or tuple(int(fila[c]) for c in ("casos", "puntuables", "mesos_objectiu_diferents",
                                                   "finestres_disjuntes")) != (len(grup), len(puntuables), mesos, disjuntes)):
            raise ValueError("El suport de FIN-P06 difereix de FIN-P05")
        arxivades[clau] = tuple(_valor(fila[camp]) for camp in METRIQUES)
    if len(arxivades) != len(grups) * len(PARTIDES_AVALUACIO) * len(NIVELLS):
        raise ValueError("FIN-P06 no cobreix totes les agrupacions de FIN-P05")

    particio, vistes = {}, set()
    metodes = {"lloguer": "cadencia_observable_R1", "serveis": "motor_operatiu_R1"}
    for fila in traca.itertuples(index=False):
        origen, mes, serie = data_iso(fila.origen), mes_iso(fila.mes_objectiu), fila.serie
        clau = origen, mes
        mensual = mensuals[clau]
        compatible = _boolea(fila.compatible_balanc)
        if ((*clau, serie) in vistes or fila.metode != metodes[serie] or data_iso(fila.referencia_real) != referencia
                or mes_iso(fila.tall_nominal_r1) != pd.Period(origen, freq="M") - 2
                or mensual[f"{serie}_disponibilitat"] != fila.disponibilitat
                or mensual[f"{serie}_prediccio_eur"] != _valor(fila.prediccio_eur)
                or mensual[f"{serie}_real_eur"] != _valor(fila.real_eur)
                or clau in particio and particio[clau] != compatible):
            raise ValueError("Traça FIN-P08 incompatible amb FIN-P05")
        vistes.add((*clau, serie))
        particio[clau] = compatible
    if set(particio) != set(mensuals) or len(vistes) != 2 * len(mensuals):
        raise ValueError("Cobertura incompatible a FIN-P08")
    return list(finestres.values()), mensuals, arxivades, particio


def referencies_lloguer(font, mensuals, cobertura, fixe, progres):
    """Una mitjana signada per origen, sobre dotze mesos consecutius admissibles R1."""
    inici, fi = map(mes_iso, cobertura["r1"])
    exclosos = {mes_iso(m) for m in fixe["exclusions"] + cobertura["exclusions_r1"]}
    if inici is None or fi is None or inici > fi or None in exclosos:
        raise ValueError("Cobertura R1 de Lloguer invàlida")
    validar_cobertura(fi, font.captura)
    coberts = set(pd.period_range(inici, fi, freq="M")) - exclosos
    signe = fixe["signe_registre"]
    cap = pd.Period(font.captura, freq="M") - 1
    preparats = normalitzar_lloguer(
        font.registre.rename(columns={"data_disponibilitat": "disponible_des_de"}),
        max(font.captura, font.disponible or font.captura), cap, font.disponible, exclosos, signe,
        captura_snapshot=font.captura,
    )
    index = [(pd.Period(f.data_registre, freq="M") if f.data_registre else None, f) for f in preparats]
    origens = defaultdict(list)
    for origen, mes in sorted(mensuals):
        origens[origen].append(mes)
    files, punts = [], {}
    progres("referencia_lloguer", 0, len(origens))
    with localcontext() as decimal:
        decimal.prec = _precisio([f.import_signat_eur for f in preparats])
        for n, (origen, mesos) in enumerate(origens.items(), 1):
            tall = pd.Period(origen, freq="M") - 2
            tram = set(pd.period_range(tall - 11, tall, freq="M"))
            visibles = font.disponible is None or font.disponible <= origen
            coberts_origen = {m for m in tram & coberts if m <= cap} if visibles else set()
            registres = [f for mes, f in index if (f.disponible_des_de is None or f.disponible_des_de <= origen)
                         and (mes is None or mes <= tall and mes in coberts)]
            reals_asof = _reals_lloguer(registres, min(tall, cap), signe, coberts_origen)
            estat = ("snapshot_no_disponible" if not visibles else
                     "cobertura_r1_insuficient" if len(coberts_origen) != 12 else
                     "qualitat_r1_insuficient" if len(reals_asof) != 12 else "disponible")
            punt = _suma(reals_asof.values()) / 12 if estat == "disponible" else None
            for mes in mesos:
                real = mensuals[origen, mes]["lloguer_real_eur"]
                punts[origen, mes] = punt, real
                files.append(dict(origen=origen, mes_objectiu=mes, tall_r1=tall, entrenament_des_de=tall - 11,
                                  entrenament_fins=tall, mesos_declarats=len(coberts_origen), mesos_admissibles=len(reals_asof),
                                  estat_punt=estat, protocol=ALTERNATIU, disponibilitat="proxy_R1",
                                  prediccio_eur=punt, real_eur=real))
            progres("referencia_lloguer", n, len(origens))
    camps = ("origen", "mes_objectiu", "tall_r1", "entrenament_des_de", "entrenament_fins", "mesos_declarats",
             "mesos_admissibles", "estat_punt", "protocol", "disponibilitat", "prediccio_eur", "real_eur")
    return pd.DataFrame(files, columns=camps), punts


def _nivell(fila, parts):
    return "proxy_R1" if any(fila[f"{p}_disponibilitat"] == "proxy_R1" for p in parts) else "acreditada"


def errors_aparellats(finestres, particio, lloguer):
    mostres, panells, files = defaultdict(list), defaultdict(list), []
    for fila in finestres:
        claus = [(fila["origen"], m) for m in pd.period_range(fila["mes_inici"], fila["mes_final"], freq="M")]
        compatible = all(particio.get(clau, False) for clau in claus)
        cas = {k: fila[k] for k in CLAU}
        grup = tuple(cas[k] for k in CLAU_GRUP[:3])
        pred, real = (_suma([lloguer.get(c, (None, None))[i] for c in claus]) for i in (0, 1))
        e_ll = pred - real if pred is not None and real is not None else None
        errors = {p: fila[f"{p}_error_eur"] for p in PARTIDES_AVALUACIO}
        e_ing, e_oci, e_sv = (errors[p] for p in COMPONENTS)
        tres = all(e is not None for e in (e_ing, e_oci, e_sv))
        parcial = e_oci + e_sv if tres and compatible else None
        e_fix = e_ll + e_sv if compatible and e_ll is not None and e_sv is not None else None
        e_des = e_fix + e_oci if e_fix is not None and e_oci is not None else None
        balanc = e_ing - e_des if e_des is not None and e_ing is not None else None

        def afegir(protocol, serie, nivell, error):
            if error is not None:
                mostres[*grup, protocol, serie, nivell].append({**cas, "error_eur": error})

        for p, error in errors.items():
            afegir(NATIU, p, fila[f"{p}_disponibilitat"], error)
        nivell = _nivell(fila, COMPONENTS)
        if parcial is not None:
            panells[*grup, PARCIAL, nivell].append({**cas, **errors})
            afegir(PARCIAL, PARCIALS[0], nivell, parcial)
            afegir(PARCIAL, PARCIALS[1], nivell, e_ing - parcial)
        if balanc is not None:
            panells[*grup, ALTERNATIU, "proxy_R1"].append({**cas, **errors, "lloguer": e_ll})
        for p, error in zip(PARTIDES_ALTERNATIVES, (e_ll, e_fix, e_des, balanc)):
            afegir(ALTERNATIU, p, "proxy_R1", error)
        files.append(dict(**cas, particio_compatible=compatible, tres_components_puntuables=tres,
                          disponibilitat_parcial=nivell if parcial is not None else "absent",
                          despeses_sense_lloguer_error_eur=parcial,
                          balanc_sense_lloguer_error_eur=e_ing - parcial if parcial is not None else None,
                          lloguer_alternatiu_prediccio_eur=pred, lloguer_real_eur=real, lloguer_alternatiu_error_eur=e_ll,
                          fixe_alternatiu_error_eur=e_fix, despeses_alternatives_error_eur=e_des,
                          balanc_alternatiu_error_eur=balanc))
    return pd.DataFrame(files, columns=[
        *CLAU, "particio_compatible", "tres_components_puntuables", "disponibilitat_parcial",
        "despeses_sense_lloguer_error_eur", "balanc_sense_lloguer_error_eur",
        "lloguer_alternatiu_prediccio_eur", "lloguer_real_eur", "lloguer_alternatiu_error_eur",
        "fixe_alternatiu_error_eur", "despeses_alternatives_error_eur", "balanc_alternatiu_error_eur",
    ]), mostres, panells


def _claus_grup():
    for fase, (finestra, h), (protocol, series) in product((DESENVOLUPAMENT, VALIDACIO), HORITZONS, SERIES.items()):
        for serie, nivell in product(series, ("proxy_R1",) if protocol == ALTERNATIU else NIVELLS):
            yield fase, finestra, h, protocol, serie, nivell


def _quantil(valors, q):
    pos = (len(valors) - 1) * Decimal(q)
    i = int(pos)
    return valors[i] + (pos - i) * (valors[min(i + 1, len(valors) - 1)] - valors[i])


def resum_errors(mostres, arxivades):
    files = []
    for clau in _claus_grup():
        casos = mostres.get(clau, ())
        valors = sorted(f["error_eur"] for f in casos)
        mesos, disjuntes = _suport_temporal(casos)
        metriques = arxivades[clau] if clau in arxivades else _errors(valors)
        files.append(dict(zip(CLAU_GRUP, clau), casos=len(casos), mesos_objectiu_diferents=mesos,
                          finestres_disjuntes=disjuntes, errors_negatius=sum(v < 0 for v in valors),
                          errors_zero=sum(v == 0 for v in valors), errors_positius=sum(v > 0 for v in valors),
                          **dict(zip(METRIQUES, metriques)), **{f"q{q}_eur": _quantil(valors, q) if valors else None
                                                              for q in QUANTILS}))
    return pd.DataFrame(files)


def _disjuntes(casos, h):
    if not casos:
        return []
    index = pd.DataFrame([(pd.Timestamp(c["origen"]), c["mes_inici"].start_time, c["mes_final"].start_time)
                          for c in casos], columns=["origen", "inici", "fi"]).assign(horitzo=h)
    return [casos[i] for i in _suport_sense_solapament(index, h).index]


def resum_dependencia(panells):
    files = []
    for fase, (finestra, h), protocol in product((DESENVOLUPAMENT, VALIDACIO), HORITZONS, (PARCIAL, ALTERNATIU)):
        parts = COMPONENTS if protocol == PARCIAL else (*COMPONENTS, "lloguer")
        for nivell in NIVELLS if protocol == PARCIAL else ("proxy_R1",):
            casos = panells.get((fase, finestra, h, protocol, nivell), ())
            suport = _disjuntes(casos, h)
            n = len(suport)
            mesos, _ = _suport_temporal(casos)
            for a, b in combinations(parts, 2):
                cov = pearson = None
                estat = "mostra_insuficient"
                if n >= MINIM_DEPENDENCIA:
                    x, y = ([f[p] for f in suport] for p in (a, b))
                    sx, sy = sum(x), sum(y)
                    dx, dy = ([v * n - s for v in vals] for vals, s in ((x, sx), (y, sy)))
                    productes = sum(u * v for u, v in zip(dx, dy))
                    cov = productes / (n * n * (n - 1))
                    escala = (sum(u * u for u in dx) * sum(v * v for v in dy)).sqrt()
                    pearson = productes / escala if escala else None
                    estat = "descriptiva" if escala else "variancia_zero"
                files.append(dict(fase=fase, finestra=finestra, horitzo=h, protocol=protocol, disponibilitat=nivell,
                                  component_a=a, component_b=b, casos=len(casos), mesos_objectiu_diferents=mesos,
                                  finestres_disjuntes=n, estat=estat, covariancia_eur2=cov, pearson=pearson))
    return pd.DataFrame(files)


def _es_alternatiu(protocol, serie):
    return protocol == ALTERNATIU or serie in {"ingressos", "lloguer", "fixe", "despeses", "balanc", PARCIALS[1]}


def _calibrar(mostra, origen, h):
    tall = pd.Period(origen, freq="M") - 2
    elegibles = [f for f in mostra if f["origen"] < origen and f["mes_final"] <= tall]
    suport = _disjuntes(elegibles, h)
    errors = pd.DataFrame({"residu_eur": [f["error_eur"].copy_negate() for f in suport]})
    # T31.2 no exporta les dates d'admissibilitat efectiva dels reals.
    # El tall R1 nominal permet la descripció, amb aptitud nominal desactivada.
    claus = "|".join(f"{f['origen']}/{f['mes_inici']}/{f['mes_final']}" for f in suport)
    models = {}
    for nivell in POLITICA_INTERVALS:
        _, estat, metode, _, _, inferior, superior = _interval(
            [("horitzo_exacte", False, elegibles, errors)], nivell
        )
        models[nivell] = dict(estat_calibratge=estat, metode=metode, residus_elegibles=len(elegibles),
                              finestres_disjuntes=len(suport), ajust_inferior_eur=inferior, ajust_superior_eur=superior,
                              claus_suport=claus)
    return models


def calibratge_i_validacio(mostres, origen):
    files, validacio = {}, []
    for fase, finestra, h, protocol, serie, disponibilitat in _claus_grup():
        if fase != DESENVOLUPAMENT:
            continue
        clau = fase, finestra, h, protocol, serie, disponibilitat
        mostra = mostres.get(clau, ())
        inspeccio = mostres.get((VALIDACIO, *clau[1:]), ())
        models = {data: _calibrar(mostra, data, h) for data in {origen, *(c["origen"] for c in inspeccio)}}
        for nivell in POLITICA_INTERVALS:
            meta = dict(zip(CLAU_GRUP[1:], clau[1:]), nivell_solicitat_pct=nivell,
                        representativitat="protocol_alternatiu" if _es_alternatiu(protocol, serie) else
                        "proxy_R1" if disponibilitat == "proxy_R1" else "disponibilitat_acreditada",
                        nivell_nominal_pct=None)

            files[finestra, h, protocol, serie, disponibilitat, nivell] = dict(
                **meta, origen=origen, cohort_calibratge=DESENVOLUPAMENT, **models[origen][nivell]
            )
            puntuats = []
            for cas in inspeccio:
                model = models[cas["origen"]][nivell]
                baix, alt = model["ajust_inferior_eur"], model["ajust_superior_eur"]
                if baix is not None:
                    residu = cas["error_eur"].copy_negate()
                    puntuats.append(dict(**cas, dins=baix <= residu <= alt, sota=residu < baix, sobre=residu > alt))
            dins = sum(f["dins"] for f in puntuats)
            disjuntes = _disjuntes(puntuats, h)
            dins_disjuntes = sum(f["dins"] for f in disjuntes)
            validacio.append(dict(
                **meta, fase=VALIDACIO, casos_amb_error=len(inspeccio), casos_amb_rang=len(puntuats),
                casos_sense_rang=len(inspeccio) - len(puntuats),
                dins=dins, per_sota=sum(f["sota"] for f in puntuats), per_sobre=sum(f["sobre"] for f in puntuats),
                mesos_objectiu_diferents=_suport_temporal(puntuats)[0], finestres_disjuntes=len(disjuntes),
                dins_disjuntes=dins_disjuntes, cobertura_observada=Decimal(dins) / len(puntuats) if puntuats else None,
                cobertura_observada_disjuntes=Decimal(dins_disjuntes) / len(disjuntes) if disjuntes else None,
            ))
    return files, pd.DataFrame(validacio)


def emetre_incertesa(operatives, calibratge, origen):
    files = []
    for finestra, h in HORITZONS:
        fila = operatives[finestra, h]
        for serie, nivell in product(PARTIDES_AVALUACIO, POLITICA_INTERVALS):
            protocol = ALTERNATIU if serie in PARTIDES_ALTERNATIVES else NATIU
            nivells = ("proxy_R1",) if protocol == ALTERNATIU else NIVELLS
            candidats = [calibratge[finestra, h, protocol, serie, d, nivell] for d in nivells]
            model = next((f for f in candidats if f["ajust_inferior_eur"] is not None),
                         max(candidats, key=lambda f: f["finestres_disjuntes"]))
            literal = fila[f"{serie}_eur"]
            punt, ajust = _valor(literal), model["ajust_inferior_eur"]
            estat, baix, alt = "informacio_insuficient", None, None
            if punt is None:
                estat = "prediccio_absent"
            elif ajust is not None:
                estat = ("sensibilitat_protocol_alternatiu" if _es_alternatiu(protocol, serie)
                         else "rang_empiric_orientatiu")
                baix, alt = punt + ajust, punt + model["ajust_superior_eur"]
            files.append(dict(
                origen=origen, finestra=finestra, horitzo=h, mes_inici=fila["mes_inici"], mes_final=fila["mes_final"],
                serie=serie, prediccio_puntual_eur=literal, font_punt="FIN-P01" if finestra == "mensual" else "FIN-P02",
                protocol=protocol, disponibilitat=model["disponibilitat"], representativitat=model["representativitat"],
                nivell_solicitat_pct=nivell, nivell_nominal_pct=None, estat_incertesa=estat, metode=model["metode"],
                residus_elegibles=model["residus_elegibles"], finestres_disjuntes=model["finestres_disjuntes"],
                interval_inferior_eur=None, interval_superior_eur=None, rang_inferior_eur=baix, rang_superior_eur=alt,
            ))
    return pd.DataFrame(files)
