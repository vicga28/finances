"""Mètriques descriptives per a sèries de moviments registrats."""

from collections import Counter, defaultdict
from statistics import median, pstdev


PARAMETRES = {
    "intervals_repetits_minim": 2, "proporcio_interval_modal": 0.75,
    "dispersio_relativa_estable": 0.05, "canvi_nivell_relatiu": 0.25,
    "canvi_frequencia_absolut": 0.4, "mesos_canvi_frequencia": 6,
    "pagaments_canvi_nivell": 3, "mesos_silenci_minim": 6, "mesos_alta_minim": 3,
    "mesos_estacionalitat": 24, "anys_estacionalitat": 2, "concentracio_estacional": 0.8,
    "minim_mostra_atipics": 5, "llindar_mad_atipic": 4, "factor_atipic": 2,
    "fraccio_minima_frequent": 0.25, "mesos_minims_puntual": 12,
}


def euros(centims):
    return None if centims is None else centims / 100


def proporcio(numerador, denominador):
    return numerador / denominador if denominador else None


def subtotal(valors):
    presents = [valor for valor in valors if valor is not None]
    return sum(presents) if presents else None


def perfil_temps(pagaments, mesos):
    """Cadència sobre mesos amb sortida i intervals sobre dates distintes."""
    actius = sorted({data.to_period("M") for data, _ in pagaments})
    dates = sorted({data for data, _ in pagaments})
    intervals_dies = [(final - inici).days for inici, final in zip(dates, dates[1:])]
    intervals_mesos = [final.ordinal - inici.ordinal for inici, final in zip(actius, actius[1:])]
    comptatges = Counter(intervals_mesos)
    cadencia = min(comptatges, key=lambda gap: (-comptatges[gap], gap)) if comptatges else None
    suport = comptatges[cadencia]
    regularitat = proporcio(suport, len(intervals_mesos))
    cadencia_apta = (
        cadencia if suport >= PARAMETRES["intervals_repetits_minim"]
        and regularitat >= PARAMETRES["proporcio_interval_modal"] else None
    )
    coneguts = {fila["mes"] for fila in mesos if fila["total_cents"] is not None}
    intervals_coberts = sum(
        all(inici + pas in coneguts for pas in range(1, final.ordinal - inici.ordinal))
        for inici, final in zip(actius, actius[1:])
    )
    # Donem el mateix pes a cada mes actiu, independentment de l'import i del
    # nombre de càrrecs. Demanem repetició del patró en anys diferents.
    per_mes = defaultdict(set)
    for mes in actius:
        per_mes[mes.month].add(mes.year)
    estacionals = sorted(num for num, anys in per_mes.items() if len(anys) >= PARAMETRES["anys_estacionalitat"])
    concentracio_estacional = proporcio(sum(mes.month in estacionals for mes in actius), len(actius))
    estacional = (
        len(mesos) >= PARAMETRES["mesos_estacionalitat"] and 1 <= len(estacionals) <= 6
        and concentracio_estacional >= PARAMETRES["concentracio_estacional"]
    )
    distribucio = Counter(mes.month for mes in actius)
    tram_actiu = actius[-1].ordinal - actius[0].ordinal + 1 if actius else 0
    return {
        "n_pagaments": len(pagaments), "mesos_amb_pagaments": len(actius),
        "mesos_amb_total": len(coneguts), "mesos_finestra": len(mesos),
        "pagaments_per_mes_calendari": proporcio(len(pagaments), len(mesos)),
        "fraccio_mesos_amb_pagaments_observats": proporcio(len(actius), len(mesos)),
        "fraccio_mesos_amb_pagaments_tram_observat": proporcio(len(actius), tram_actiu),
        "fraccio_mesos_complets_amb_pagaments": proporcio(len(set(actius) & coneguts), len(coneguts)),
        "n_intervals_dies": len(intervals_dies), "interval_min_dies": min(intervals_dies, default=None),
        "interval_median_dies": median(intervals_dies) if intervals_dies else None,
        "interval_max_dies": max(intervals_dies, default=None),
        "n_intervals_mesos": len(intervals_mesos), "intervals_sense_buits_indeterminats": intervals_coberts,
        "interval_modal_mesos": cadencia, "suport_interval_modal": suport,
        "fraccio_interval_modal": regularitat, "periodicitat_possible_mesos": cadencia_apta,
        "mesos_any_actius": "|".join(f"{mes:02d}:{distribucio[mes]}" for mes in sorted(distribucio)),
        "mesos_any_repetits": "|".join(f"{mes:02d}" for mes in estacionals),
        "concentracio_mes_any_principal": proporcio(max(distribucio.values(), default=0), len(actius)),
        "concentracio_estacional": concentracio_estacional, "estacionalitat_possible": estacional,
    }


def _pendent_mensual(mesos):
    punts = [(fila["mes"].ordinal, fila["total_cents"]) for fila in mesos if fila["total_cents"] is not None]
    if len(punts) < 3:
        return None
    mitjana_x = sum(x for x, _ in punts) / len(punts)
    mitjana_y = sum(y for _, y in punts) / len(punts)
    num = sum((x - mitjana_x) * (y - mitjana_y) for x, y in punts)
    den = sum((x - mitjana_x) ** 2 for x, _ in punts)
    return euros(num / den)


def perfil_imports(pagaments, mesos):
    valors = [valor for _, valor in pagaments]
    mitjana = proporcio(sum(valors), len(valors))
    dispersio = pstdev(valors) if len(valors) >= 2 else None
    centre = median(valors) if valors else None
    ultim_dia = max((data for data, _ in pagaments), default=None)
    ultims = [valor for data, valor in pagaments if data == ultim_dia]
    cv = proporcio(dispersio, mitjana) if dispersio is not None else None
    per_mes = Counter()
    per_mes_any = Counter()
    for data, valor in pagaments:
        per_mes[data.to_period("M")] += valor
        per_mes_any[data.month] += valor
    return {
        "import_pagament_mitja_eur": euros(mitjana), "import_pagament_mediana_eur": euros(centre),
        "desviacio_pagament_eur": euros(dispersio), "cv_pagament": cv,
        "mad_pagament_eur": euros(median(abs(valor - centre) for valor in valors)) if valors else None,
        "import_pagament_minim_eur": euros(min(valors, default=None)),
        "import_pagament_maxim_eur": euros(max(valors, default=None)),
        "darrer_mes_pagament": ultim_dia.to_period("M") if ultim_dia is not None else None,
        "darrer_import_pagament_eur": euros(ultims[0]) if len(ultims) == 1 else None,
        "n_pagaments_darrera_data": len(ultims),
        "imports_estables": cv <= PARAMETRES["dispersio_relativa_estable"] if len(valors) >= 3 else None,
        "pes_sortides_mes_calendari_principal": proporcio(max(per_mes.values(), default=0), sum(valors)),
        "pes_sortides_mes_any_principal": proporcio(max(per_mes_any.values(), default=0), sum(valors)),
        "pendent_total_mensual_eur_per_mes": _pendent_mensual(mesos),
        "mesos_suport_pendent": sum(fila["total_cents"] is not None for fila in mesos),
    }


def imports_atipics(pagaments):
    """Assenyala imports alts relatius a la cohort. Conserva tots els valors."""
    if len(pagaments) < PARAMETRES["minim_mostra_atipics"]:
        return Counter()
    centre = median(valor for _, valor in pagaments)
    mad = median(abs(valor - centre) for _, valor in pagaments)
    llindar = max(PARAMETRES["factor_atipic"] * centre, centre + PARAMETRES["llindar_mad_atipic"] * mad)
    return Counter(data.to_period("M") for data, valor in pagaments if valor > llindar)


def senyals_regim(pagaments, mesos, periodicitat, estacional):
    """Compara cohorts adjacents i identifica silencis amb cobertura acreditada."""
    canvis = []
    per_mes = defaultdict(list)
    for data, valor in pagaments:
        per_mes[data.to_period("M")].append(valor)
    pagats = sorted(per_mes)
    if not pagats:
        return canvis
    buits = {fila["mes"] for fila in mesos if fila["estat"] == "complet_sense_moviment"}
    alta = PARAMETRES["mesos_alta_minim"]
    if all(pagats[0] - offset in buits for offset in range(1, alta + 1)):
        canvis.append(("possible_alta", pagats[0], None, None, alta, len(pagats), "mesos_buits_previs"))
    cua = 0
    for fila in reversed(mesos):
        if fila["mes"] not in buits:
            break
        cua += 1
    if len(pagats) >= 3 and cua >= max(PARAMETRES["mesos_silenci_minim"], 2 * (periodicitat or 1)):
        canvis.append(("possible_inactivitat", pagats[-1] + 1, None, None, len(pagats), cua, "mesos_buits_consecutius"))

    n = PARAMETRES["pagaments_canvi_nivell"]
    # Un càrrec excepcional aïllat no ha de simular un canvi persistent.
    valors = [median(per_mes[mes]) for mes in pagats]
    for pos in range(n, len(valors) - n + 1):
        abans, despres = valors[pos - n:pos], valors[pos:pos + n]
        base, nou = median(abans), median(despres)
        if abs(nou - base) / base < PARAMETRES["canvi_nivell_relatiu"]:
            continue
        if max(abans) < min(despres) or max(despres) < min(abans):
            canvis.append(("canvi_nivell", pagats[pos], euros(base), euros(nou), n, n, "eur_mediana_pagament_mes"))

    n = PARAMETRES["intervals_repetits_minim"] + 1
    for pos in range(n, len(pagats) - n + 1):
        abans, despres = pagats[pos - n:pos], pagats[pos:pos + n]
        intervals_a = {final.ordinal - inici.ordinal for inici, final in zip(abans, abans[1:])}
        intervals_b = {final.ordinal - inici.ordinal for inici, final in zip(despres, despres[1:])}
        if len(intervals_a) != 1 or len(intervals_b) != 1:
            continue
        anterior, posterior = min(intervals_a), min(intervals_b)
        tall = despres[0].ordinal - abans[-1].ordinal
        if tall > 2 * max(anterior, posterior):
            continue
        if anterior != posterior:
            if not estacional:
                canvis.append(("canvi_cadencia_observada", despres[0], anterior, posterior, n, n, "interval_mesos"))
        elif anterior > 1 and tall % anterior:
            canvis.append(("canvi_fase_observada", despres[0], anterior, tall, n, n, "cadencia_i_interval_de_transicio_mesos"))

    n = PARAMETRES["mesos_canvi_frequencia"]
    # Una comparació de finestres necessita totals vàlids en tots els mesos.
    # Conservem el punt més fort de cada grup de finestres solapades.
    candidats = {}
    for pos in range(n, len(mesos) - n + 1):
        abans, despres = mesos[pos - n:pos], mesos[pos:pos + n]
        if any(fila["total_cents"] is None for fila in (*abans, *despres)):
            continue
        base = sum(fila["mes"] in per_mes for fila in abans) / n
        nou = sum(fila["mes"] in per_mes for fila in despres) / n
        if abs(nou - base) >= PARAMETRES["canvi_frequencia_absolut"]:
            candidats[pos] = base, nou
    grups = []
    for pos, (base, nou) in candidats.items():
        if estacional and any(candidats.get(pos + delta) == (base, nou) for delta in (-12, 12)):
            continue
        if not grups or pos - grups[-1][-1][0] > 1:
            grups.append([])
        grups[-1].append((pos, base, nou))
    for grup in grups:
        pos, base, nou = max(grup, key=lambda valor: abs(valor[2] - valor[1]))
        canvis.append(("canvi_frequencia", mesos[pos]["mes"], base, nou, n, n, "fraccio_mesos_actius"))
    return canvis
