"""Diagnòstic local de la resta de Fixe sobre un CSV original de DATA."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import hmac
from importlib.metadata import version
from io import StringIO
import json
from pathlib import Path
import platform
import re
import zlib

import pandas as pd

from configuracio_obligacions import (
    clau_etiqueta, configurar_obligacions, data_iso, import_eur, llegir_files_csv, mes_iso, text_cella,
)
from diagnostic_descriptiu import (
    PARAMETRES, euros, imports_atipics, perfil_imports, perfil_temps, proporcio, senyals_regim, subtotal,
)
from exportacio_diagnostics import comprovar_destinacio_zip, escriure_zip
from normalitzacio_moviments import preparar_moviments_economics
from temporalitat_registre import ContradiccioTemporal, validar_cobertura, validar_dates_captura


ROOT = Path(__file__).resolve().parent
CAMPS_DATA = {"Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Import"}
EXCLOSES = {"lloguer", "serveis"}
FINESTRES = (12, 24, 36)
# A més dels àlies de concepte, retirem etiquetes de categoria sospitoses
# de contenir una ruta, contacte, identificador o fórmula.
CATEGORIA_PRIVADA = re.compile(r"[@/:\\\x00-\x1f]|\d{5,}|^[=+\-]|(?:\d[ .-]*){7}", re.ASCII)
CLAU_SERIE = ("vista", "gra", "id_categoria", "id_concepte")
CLAU_PERFIL = (*CLAU_SERIE, "finestra", "mes_inici", "mes_fi", "abast_temporal_complet")
CAMP_MENSUAL = (
    "cobertura", "estat", "n_moviments_observats", "n_imports_valids", "n_pagaments",
    "n_files_no_disponibles", "n_files_ambigues", "sortides_observades_eur",
    "abonaments_observats_eur", "net_observat_eur", "subtotal_conegut_eur", "total_acreditat_eur",
)


@dataclass(frozen=True)
class Moviment:
    concepte: str
    data: pd.Timestamp
    mes: pd.Period
    centims: int | None
    disponible: object
    motiu_data: str
    motiu_disponibilitat: str
    motiu_import: str
    naturalesa: str


def _mes_aproximat(any_, mes):
    valors = pd.to_numeric([any_, mes], errors="coerce")
    if pd.isna(valors).any():
        return pd.NaT
    any_, mes = valors
    if 1 <= any_ <= 9999 and 1 <= mes <= 12 and float(any_).is_integer() and float(mes).is_integer():
        return pd.Period(year=int(any_), month=int(mes), freq="M")
    return pd.NaT


def _preparar(moviments, signe, captura):
    if not moviments.columns.is_unique or not CAMPS_DATA <= set(moviments):
        raise ValueError("calen les columnes de DATA sense duplicitats")
    camps_disponibilitat = {"disponible_des_de", "data_disponibilitat"} & set(moviments)
    if len(camps_disponibilitat) > 1:
        raise ValueError("cal una sola columna de disponibilitat individual")
    camp_disponible = next(iter(camps_disponibilitat), "disponible_des_de")
    camps = ["Tipus", "Categoria", "Concepte", "Any", "Mes", "Dia", "Import", camp_disponible, "naturalesa"]
    dades = moviments.reindex(columns=camps)
    preparats = preparar_moviments_economics(dades[["Any", "Mes", "Dia"]])
    derivades = preparats.attrs["columnes_diagnostiques"]
    registres, etiquetes, tipus = defaultdict(list), defaultdict(set), Counter()
    primer_mes = None
    mes_captura = pd.Period(captura, freq="M") if captura is not None else None
    for fila, data, estat_data in zip(
        dades.itertuples(index=False, name=None), preparats[derivades["data"]], preparats[derivades["estat_data"]],
    ):
        tipus_raw, categoria, concepte, any_, mes, _, import_raw, disponibilitat, naturalesa = fila
        tipus_clau = clau_etiqueta(tipus_raw)
        tipus[tipus_clau if tipus_clau in {"fixe", "oci", "income", "estalvi"} else "altre_o_absent"] += 1
        mes = data.to_period("M") if pd.notna(data) else _mes_aproximat(any_, mes)
        # La data de registre és independent de l'atribució a Fixe.
        if pd.notna(mes):
            primer_mes = mes if primer_mes is None else min(primer_mes, mes)
        motiu_disponibilitat = ""
        try:
            disponible = data_iso(disponibilitat)
        except ValueError:
            disponible, motiu_disponibilitat = None, "disponibilitat_invalida"
        if pd.notna(data) and disponible is not None and disponible < data.date():
            motiu_disponibilitat = "disponibilitat_anterior_al_registre"
        if captura is not None:
            validar_dates_captura(
                captura, registre_posterior=(pd.notna(mes) and mes > mes_captura)
                or (pd.notna(data) and data.date() > captura),
                disponibilitat_posterior=disponible is not None and disponible > captura,
            )
        clau = clau_etiqueta(categoria), clau_etiqueta(concepte)
        if tipus_clau != "fixe" or clau[0] in EXCLOSES:
            continue
        etiquetes[clau[0]].add(text_cella(categoria))
        motiu_import = ""
        try:
            quantitat = import_eur(import_raw)
            if quantitat is None:
                motiu_import = "import_absent"
        except ValueError:
            quantitat, motiu_import = None, "import_invalid"
        registres[clau].append(Moviment(
            clau[1], data, mes, int(quantitat * 100) * signe if quantitat is not None else None, disponible,
            "" if estat_data == "valid" else f"data_{estat_data}", motiu_disponibilitat, motiu_import,
            clau_etiqueta(naturalesa),
        ))
    return registres, etiquetes, tipus, primer_mes


def _visible(moviment, darrer_mes, referencia, comprovar_disponibilitat=True):
    return (
        (pd.isna(moviment.mes) or moviment.mes <= darrer_mes)
        and (pd.isna(moviment.data) or moviment.data.date() <= referencia)
        and (not comprovar_disponibilitat or moviment.disponible is None or moviment.disponible <= referencia)
    )


def _incidencies(moviments):
    signatures = Counter((fila.concepte, fila.data, fila.centims) for fila in moviments
                         if pd.notna(fila.data) and fila.centims is not None)
    incidencies = Counter()
    ambigues = 0
    for fila in moviments:
        if fila.motiu_data:
            incidencies[fila.motiu_data] += 1
        if fila.motiu_import:
            incidencies[fila.motiu_import] += 1
        if fila.motiu_disponibilitat:
            incidencies[fila.motiu_disponibilitat] += 1
        duplicat = signatures[fila.concepte, fila.data, fila.centims] > 1
        if duplicat:
            incidencies["possible_duplicat"] += 1
        ambigues += bool(duplicat or fila.motiu_data or fila.motiu_import or fila.motiu_disponibilitat)
        if fila.naturalesa in {"devolucio", "ajust", "extraordinari"}:
            incidencies[f"{fila.naturalesa}_declarat"] += 1
        if fila.centims is not None and fila.centims < 0:
            incidencies["signe_contrari_possible_abonament_o_ajust"] += 1
        if fila.centims == 0:
            incidencies["import_zero_observat"] += 1
    return incidencies, ambigues


def _mes(mes, files, excloses, estat_temporal, cobertura, zero, sense_mes, etiquetes_ambigues):
    visibles, tardes = files
    incidencies, ambigues = _incidencies(visibles)
    n_tardes = len(tardes)
    if n_tardes:
        incidencies["fila_no_disponible_a_referencia"] += n_tardes
    if etiquetes_ambigues and visibles:
        incidencies["etiqueta_absent"] += len(visibles)
    valids = [fila for fila in visibles if pd.notna(fila.data) and not fila.motiu_disponibilitat
              and fila.centims is not None]
    sortides = sum(fila.centims for fila in valids if fila.centims > 0) if valids else None
    abonaments = -sum(fila.centims for fila in valids if fila.centims < 0) if valids else None
    net = subtotal(fila.centims for fila in valids)
    complet = cobertura[0] is not None and cobertura[0] <= mes <= cobertura[1] and estat_temporal == "tancat"
    if mes in excloses:
        estat, suport = "mes_exclos", "exclosa"
        sortides = abonaments = net = None
        valids = []
    elif sense_mes or ambigues or n_tardes or etiquetes_ambigues and visibles:
        estat = "moviments_ambigus_o_incomplets"
        suport = "declarada" if complet else "desconeguda" if estat_temporal == "tancat" else estat_temporal
    elif zero and estat_temporal == "tancat":
        estat, suport = "zero_estructural_acreditat", "evidencia_estructural"
    elif complet:
        estat, suport = ("complet_observat" if visibles else "complet_sense_moviment"), "declarada"
    else:
        estat = "observat_cobertura_desconeguda" if visibles else "cobertura_desconeguda"
        suport = "desconeguda" if estat_temporal == "tancat" else estat_temporal
    total = (net or 0) if estat in {"complet_observat", "complet_sense_moviment", "zero_estructural_acreditat"} else None
    resum = {
        "mes": mes, "cobertura": suport, "estat": estat, "n_moviments_observats": len(visibles),
        "n_imports_valids": len(valids), "n_pagaments": sum(fila.centims > 0 for fila in valids),
        "n_files_no_disponibles": n_tardes, "n_files_ambigues": len(visibles) if etiquetes_ambigues else ambigues,
        "sortides_observades_eur": euros(sortides), "abonaments_observats_eur": euros(abonaments),
        "net_observat_eur": euros(net), "subtotal_conegut_eur": euros(net if net is not None else total),
        "total_acreditat_eur": euros(total), "total_cents": total, "net_cents": net, "sortides_cents": sortides,
        "abonaments_cents": abonaments,
    }
    return resum, [(fila.data, fila.centims) for fila in valids], incidencies


def _alias(secret, categoria, concepte=None):
    parts = (categoria,) if concepte is None else (categoria, concepte)
    text = json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    prefix = "CAT" if concepte is None else "CON"
    return f"{prefix}-{hmac.digest(secret, text, 'sha256').hex()[:32]}"


def _categoria(valors, alias, anonimitzar):
    if not valors or valors == {""}:
        return "(categoria absent)"
    etiqueta = min(valors, key=lambda valor: (valor.casefold(), valor))
    if anonimitzar or len(etiqueta) > 80 or CATEGORIA_PRIVADA.search(etiqueta):
        return alias
    return etiqueta


def _classificar(temps, imports, canvis, contracte, incidencies):
    motius = {canvi[0] for canvi in canvis}
    n = temps["mesos_amb_pagaments"]
    cadencia = temps["periodicitat_possible_mesos"]
    if contracte:
        descripcio = "quota_contractual", "quota_visible_a_obligacions_amb_etiquetes_coincidents"
    elif motius - {"possible_alta"}:
        descripcio = "possible_inactivitat_o_canvi_regim", "|".join(sorted(motius - {"possible_alta"}))
    elif incidencies:
        descripcio = "informacio_insuficient", "etiqueta_o_qualitat_ambigua"
    elif cadencia and imports["imports_estables"]:
        descripcio = "quota_recurrent_estable", "cadencia_repetida_i_baixa_dispersio"
    elif cadencia:
        descripcio = "despesa_periodica_variable", "cadencia_repetida_i_import_variable"
    elif temps["estacionalitat_possible"]:
        descripcio = "despesa_estacional", "mesos_de_l_any_repetits_i_concentrats"
    elif n >= 4 and temps["fraccio_mesos_amb_pagaments_tram_observat"] >= PARAMETRES["fraccio_minima_frequent"]:
        descripcio = "despesa_frequent_irregular", "diversos_mesos_amb_pagament_sense_cadencia_dominant"
    elif 1 <= n <= 2 and temps["mesos_amb_total"] >= PARAMETRES["mesos_minims_puntual"]:
        descripcio = "despesa_puntual_o_extraordinaria", "pocs_mesos_amb_pagament_i_cobertura_suficient"
    else:
        descripcio = "informacio_insuficient", "poca_mostra_o_cobertura"
    return descripcio


_INVENTARI = (
    "primer_mes_observat", "darrer_mes_observat", "n_moviments_observats", "n_files_sense_mes",
    "mesos_amb_pagaments", "sortides_observades_eur", "abonaments_observats_eur", "net_observat_eur",
    "pes_sortides_dins_fixe_analitzat", "pes_sortides_dins_categoria",
)
_ANUAL = ("any", "mesos_al_calendari", "mesos_amb_total", "moviments_observats", "sortides_observades_eur",
          "abonaments_observats_eur", "net_observat_eur", "subtotal_mensual_acreditat_eur", "total_anual_eur")
TAULES = {
    "FX-01_categories": ("categoria", *CLAU_PERFIL, *_INVENTARI),
    "FX-02_conceptes": (*CLAU_PERFIL, *_INVENTARI),
    "FX-03_mensual": (*CLAU_SERIE, "mes", *CAMP_MENSUAL),
    "FX-04_anual": (*CLAU_SERIE, *_ANUAL),
    "FX-05_frequencia_calendari": (*CLAU_PERFIL, *perfil_temps([], [])),
    "FX-06_imports_estabilitat": (*CLAU_PERFIL, *perfil_imports([], []), "darrer_mes_import_observat",
                                 "darrer_import_observat_eur", "n_imports_darrera_data"),
    "FX-07_canvis_regim": (*CLAU_PERFIL, "senyal", "mes_senyal", "valor_abans", "valor_despres",
                          "suport_abans", "suport_despres", "unitat_o_evidencia"),
    "FX-08_incidencies": (*CLAU_SERIE, "mes", "incidencia", "files"),
    "FX-09_classificacio": (*CLAU_PERFIL, "classificacio", "motiu", "font_possible",
                           "quotes_contractuals_visibles", "mesos_amb_pagaments", "mesos_amb_total",
                           "periodicitat_possible_mesos", "cv_pagament", "senyals_regim"),
    "FX-10_cobertura_aptitud": (*CLAU_PERFIL, "eix", "causa", "recompte"),
}


def _annual(mesos):
    anys = defaultdict(list)
    for fila in mesos:
        anys[fila["mes"].year].append(fila)
    for any_, files in anys.items():
        imports_acreditats = [fila["total_cents"] for fila in files if fila["total_cents"] is not None]
        yield {
            "any": any_, "mesos_al_calendari": len(files), "mesos_amb_total": len(imports_acreditats),
            "moviments_observats": sum(fila["n_moviments_observats"] for fila in files),
            "sortides_observades_eur": euros(subtotal(fila["sortides_cents"] for fila in files)),
            "abonaments_observats_eur": euros(subtotal(fila["abonaments_cents"] for fila in files)),
            "net_observat_eur": euros(subtotal(fila["net_cents"] for fila in files)),
            "subtotal_mensual_acreditat_eur": euros(subtotal(imports_acreditats)),
            "total_anual_eur": euros(sum(imports_acreditats)) if len(imports_acreditats) == 12 else None,
        }


def _quotes(configuracio, referencia):
    quotes = defaultdict(list)
    if configuracio is not None:
        for fila in configuracio.visibles(referencia):
            categoria, concepte = clau_etiqueta(fila.categoria), clau_etiqueta(fila.concepte)
            if fila.accio == "quota" and clau_etiqueta(fila.tipus) == "fixe" and categoria and concepte:
                quotes[categoria, concepte].append(fila)
    return quotes


def _perfils(taules, clau, mesos, imports_valids, sense_mes, quotes, etiquetes_ambigues):
    finestres = {"tota": mesos}
    finestres.update((f"{n}m", mesos[-n:]) for n in FINESTRES if len(mesos) >= n)
    for finestra, fines in finestres.items():
        primer, darrer = (fines[0]["mes"], fines[-1]["mes"]) if fines else (None, None)
        perfil = {**clau, "finestra": finestra, "mes_inici": primer, "mes_fi": darrer,
                  "abast_temporal_complet": bool(fines) and all(fila["total_cents"] is not None for fila in fines)}
        valids = [(data, valor) for data, valor in imports_valids
                  if primer <= data.to_period("M") <= darrer] if fines else []
        pagats = [(data, valor) for data, valor in valids if valor > 0]
        temps, imports = perfil_temps(pagats, fines), perfil_imports(pagats, fines)
        canvis = senyals_regim(pagats, fines, temps["periodicitat_possible_mesos"], temps["estacionalitat_possible"])
        observats = [fila["mes"] for fila in fines if fila["n_moviments_observats"]]
        sortides = subtotal(fila["sortides_cents"] for fila in fines)
        taula_inventari = "FX-01_categories" if clau["gra"] == "categoria" else "FX-02_conceptes"
        taules[taula_inventari].append({
            **perfil, "primer_mes_observat": min(observats, default=None), "darrer_mes_observat": max(observats, default=None),
            "n_moviments_observats": sum(fila["n_moviments_observats"] for fila in fines),
            "n_files_sense_mes": len(sense_mes), "mesos_amb_pagaments": temps["mesos_amb_pagaments"],
            "sortides_observades_eur": euros(sortides), "sortides_cents": sortides,
            "abonaments_observats_eur": euros(subtotal(fila["abonaments_cents"] for fila in fines)),
            "net_observat_eur": euros(subtotal(fila["net_cents"] for fila in fines)),
        })
        taules["FX-05_frequencia_calendari"].append({**perfil, **temps})
        ultim_dia = max((data for data, _ in valids), default=None)
        ultims = [valor for data, valor in valids if data == ultim_dia]
        taules["FX-06_imports_estabilitat"].append({
            **perfil, **imports, "darrer_mes_import_observat": ultim_dia.to_period("M") if ultim_dia is not None else None,
            "darrer_import_observat_eur": euros(ultims[0]) if len(ultims) == 1 else None,
            "n_imports_darrera_data": len(ultims),
        })
        for senyal, mes, anterior, posterior, suport_a, suport_b, unitat in canvis:
            taules["FX-07_canvis_regim"].append({
                **perfil, "senyal": senyal, "mes_senyal": mes, "valor_abans": anterior, "valor_despres": posterior,
                "suport_abans": suport_a, "suport_despres": suport_b, "unitat_o_evidencia": unitat,
            })
        if clau["gra"] == "concepte":
            n_quotes = len({fila.id_obligacio for fila in quotes if darrer is not None
                            and fila.vigent_des_de <= darrer
                            and (fila.primer_mes is None or fila.primer_mes <= darrer)
                            and (fila.ultim_mes is None or fila.ultim_mes >= primer)})
            ambigu = etiquetes_ambigues or bool(sense_mes) or any(fila["n_files_ambigues"] for fila in fines)
            classe, motiu = _classificar(temps, imports, canvis, n_quotes, ambigu)
            font = ("obligacions_i_DATA" if n_quotes else "DATA_i_revisar_obligacions"
                    if classe in {"quota_recurrent_estable", "possible_inactivitat_o_canvi_regim"} else "DATA")
            taules["FX-09_classificacio"].append({
                **perfil, "classificacio": classe, "motiu": motiu, "font_possible": font,
                "quotes_contractuals_visibles": n_quotes, "mesos_amb_pagaments": temps["mesos_amb_pagaments"],
                "mesos_amb_total": temps["mesos_amb_total"], "periodicitat_possible_mesos": temps["periodicitat_possible_mesos"],
                "cv_pagament": imports["cv_pagament"], "senyals_regim": "|".join(sorted({canvi[0] for canvi in canvis})),
            })
        per_estat = Counter(fila["estat"] for fila in fines)
        cobertura = [("mesos", estat, n) for estat, n in sorted(per_estat.items())]
        cobertura.extend([
            ("files", "sense_mes_atribuible", len(sense_mes)),
            ("files", "no_disponibles_a_referencia", sum(fila["n_files_no_disponibles"] for fila in fines)),
            ("files", "observades_sense_total_acreditat",
             sum(fila["n_moviments_observats"] for fila in fines if fila["total_cents"] is None)),
            ("mesos", "amb_total_acreditat", temps["mesos_amb_total"]),
            ("mesos", "sense_total_acreditat", len(fines) - temps["mesos_amb_total"]),
        ])
        for eix, causa, n in cobertura:
            taules["FX-10_cobertura_aptitud"].append({**perfil, "eix": eix, "causa": causa, "recompte": n})


def _serie(taules, clau, moviments, calendari, referencia, mesos_temporals, cobertura, exclosos, zeros,
           quotes, etiquetes_ambigues):
    per_mes = defaultdict(lambda: ([], []))
    for fila in moviments:
        grup = int(fila.disponible is not None and fila.disponible > referencia)
        per_mes[None if pd.isna(fila.mes) else fila.mes][grup].append(fila)
    sense_mes = per_mes[None][0]
    mesos, imports_valids = [], []
    incidencies = {None: _incidencies(sense_mes)[0]}
    if per_mes[None][1]:
        incidencies[None]["fila_no_disponible_a_referencia"] += len(per_mes[None][1])
    for mes in calendari:
        resum, valids, senyals = _mes(
            mes, per_mes[mes], exclosos, mesos_temporals[mes], cobertura, mes in zeros,
            bool(sense_mes or per_mes[None][1]), etiquetes_ambigues,
        )
        mesos.append(resum)
        imports_valids.extend(valids)
        incidencies[mes] = senyals
        taules["FX-03_mensual"].append({**clau, **resum})
    if clau["gra"] == "concepte":
        for mes, n in imports_atipics([(data, valor) for data, valor in imports_valids if valor > 0]).items():
            incidencies[mes]["extraordinari_potencial_per_import"] += n
    for mes, causes in incidencies.items():
        for causa, n in sorted(causes.items()):
            taules["FX-08_incidencies"].append({**clau, "mes": mes, "incidencia": causa, "files": n})
    for any_ in _annual(mesos):
        taules["FX-04_anual"].append({**clau, **any_})
    _perfils(taules, clau, mesos, imports_valids, sense_mes, quotes, etiquetes_ambigues)


def _pesos(taules):
    per_fixe, per_categoria = Counter(), Counter()
    for fila in taules["FX-01_categories"]:
        ambit = fila["vista"], fila["finestra"]
        gross = fila["sortides_cents"] or 0
        per_fixe[ambit] += gross
        per_categoria[(*ambit, fila["id_categoria"])] = gross
    for nom in ("FX-01_categories", "FX-02_conceptes"):
        for fila in taules[nom]:
            ambit = fila["vista"], fila["finestra"]
            gross = fila.pop("sortides_cents")
            fila["pes_sortides_dins_fixe_analitzat"] = proporcio(gross, per_fixe[ambit]) if gross is not None else None
            fila["pes_sortides_dins_categoria"] = (
                proporcio(gross, per_categoria[(*ambit, fila["id_categoria"])])
                if gross is not None and nom == "FX-02_conceptes" else None
            )


def diagnosticar_fixe(
    moviments, *, referencia, clau_aliasos, captura=None, cobertura=(None, None), exclosos=(),
    signe_sortida=1, zeros_estructurals=(), obligacions=None, anonimitzar_categories=False,
):
    """Retorna taules agregades minimitzades i metadades segures per al ZIP."""
    referencia, captura = data_iso(referencia), data_iso(captura)
    if referencia is None or type(signe_sortida) is not int or signe_sortida not in {-1, 1}:
        raise ValueError("cal una data de referència i un signe de sortida de -1 o 1")
    if not isinstance(clau_aliasos, bytes) or len(clau_aliasos) < 32:
        raise ValueError("cal una clau d'àlies privada d'almenys 32 bytes")
    inici, final = cobertura = tuple(map(mes_iso, cobertura))
    if (inici is None) != (final is None) or inici is not None and inici > final:
        raise ValueError("calen els dos extrems ordenats de la cobertura")
    validar_cobertura(final, captura)
    exclosos = {mes_iso(mes) for mes in exclosos}
    if None in exclosos:
        raise ValueError("calen mesos exclosos en format YYYY-MM")
    zeros = defaultdict(set)
    for categoria, concepte, mes in zeros_estructurals:
        clau, mes = (clau_etiqueta(categoria), clau_etiqueta(concepte)), mes_iso(mes)
        if not all(clau) or clau[0] in EXCLOSES or mes is None or mes in exclosos:
            raise ValueError("el zero estructural necessita categoria i concepte de l'abast i un mes sense exclusió")
        validar_cobertura(mes, captura)
        zeros[clau].add(mes)
    registres, etiquetes, tipus, primer_mes = _preparar(moviments, signe_sortida, captura)
    # La cobertura estructural exigeix evidència explícita i contradiu
    # qualsevol moviment registrat en aquell concepte i mes.
    for clau, mesos_zero in zeros.items():
        if any(fila.mes in mesos_zero for fila in registres[clau]):
            raise ContradiccioTemporal("zero_estructural_en_conflicte_amb_moviments")
    primer = min([mes for mes in (primer_mes, inici, *(mes for grup in zeros.values() for mes in grup))
                  if mes is not None], default=None)
    mes_ref = pd.Period(referencia, freq="M")
    mes_captura = pd.Period(captura, freq="M") if captura is not None else mes_ref
    taules = {nom: [] for nom in TAULES}
    quotes = _quotes(obligacions, referencia)
    ambits = {}
    for vista, ultim in (("historia", mes_ref), ("R1", mes_ref - 2)):
        calendari = list(pd.period_range(primer, ultim, freq="M")) if primer is not None and primer <= ultim else []
        mesos_temporals = {
            mes: ("fora_de_captura" if mes > mes_captura else
                  "mes_obert" if mes == mes_ref else "captura_parcial" if mes == mes_captura else "tancat")
            for mes in calendari
        }
        categories = defaultdict(list)
        conceptes = {}
        for clau in sorted(set(registres) | set(zeros)):
            files = [fila for fila in registres[clau] if _visible(fila, ultim, referencia, comprovar_disponibilitat=False)]
            evidencies = {mes for mes in zeros[clau] if mesos_temporals.get(mes) == "tancat"}
            if not evidencies and not any(_visible(fila, ultim, referencia) for fila in files):
                continue
            conceptes[clau] = files, evidencies
            categories[clau[0]].extend(files)
        for categoria, files in categories.items():
            alias = _alias(clau_aliasos, categoria)
            clau = dict(vista=vista, gra="categoria", id_categoria=alias, id_concepte=None,
                        categoria=_categoria(etiquetes[categoria] or {categoria}, alias, anonimitzar_categories))
            _serie(taules, clau, files, calendari, referencia, mesos_temporals, cobertura, exclosos,
                   (), (), not categoria)
        for (categoria, concepte), (files, evidencies) in conceptes.items():
            clau = dict(vista=vista, gra="concepte", id_categoria=_alias(clau_aliasos, categoria),
                        id_concepte=_alias(clau_aliasos, categoria, concepte))
            _serie(taules, clau, files, calendari, referencia, mesos_temporals, cobertura, exclosos,
                   evidencies, quotes[categoria, concepte], not categoria or not concepte)
        ambits[vista] = {
            "primer_mes": str(calendari[0]) if calendari else None, "darrer_mes": str(ultim),
            "mesos_calendari": len(calendari), "categories": len(categories), "conceptes": len(conceptes),
            "mesos_cobertura_declarada": sum(inici is not None and inici <= mes <= final
                                            and estat == "tancat" and mes not in exclosos
                                            for mes, estat in mesos_temporals.items()),
            "mesos_exclosos_al_calendari": sum(mes in exclosos for mes in calendari),
            "files_en_ambit_temporal": sum(_visible(fila, ultim, referencia) for files in registres.values() for fila in files),
        }
    _pesos(taules)
    metadades = {
        "referencia": referencia.isoformat(), "data_captura": captura.isoformat() if captura else None,
        "tall_nominal_R1": str(mes_ref - 2), "cobertura_declarada": [str(mes) if mes else None for mes in cobertura],
        "mesos_exclosos": sorted(map(str, exclosos)), "n_zeros_estructurals_declarats": sum(map(len, zeros.values())),
        "moneda": "EUR", "signe_sortida": signe_sortida, "finestres_mesos": list(FINESTRES),
        "categories_excloses": sorted(EXCLOSES), "anonimitzar_categories": anonimitzar_categories,
        "files_font": len(moviments), "files_font_per_tipus": {
            tipus_nom: tipus[tipus_nom] for tipus_nom in ("fixe", "estalvi", "oci", "income", "altre_o_absent")
        },
        "files_fixe_fora_lloguer_i_serveis": sum(map(len, registres.values())),
        "vistes": ambits, "parametres_descriptius": PARAMETRES,
    }
    return {nom: pd.DataFrame(taules[nom], columns=camps) for nom, camps in TAULES.items()}, metadades


_CODI_EXPORT = (
    "diagnostic_fixe.py", "diagnostic_descriptiu.py", "normalitzacio_moviments.py",
    "configuracio_obligacions.py", "exportacio_diagnostics.py", "temporalitat_registre.py",
)


def _llegir_font(cami, empremtes, font):
    contingut = cami.read_bytes()
    empremtes[font] = sha256(contingut).hexdigest()
    return contingut


def _csv(contingut):
    return llegir_files_csv(StringIO(contingut.decode("utf-8-sig"), newline=""))


def _secret_aliasos(contingut, clau_privada):
    # L'empremta pública de DATA és diferent de la clau derivada.
    return (Path(clau_privada).read_bytes() if clau_privada is not None
            else sha256(b"fin-b06-fixe-alies-v1\0" + contingut).digest())


def resoldre_alias_local(csv_moviments, identificador, *, clau_privada=None):
    """Resol un àlies contra la còpia privada, sense escriure la correspondència."""
    contingut = Path(csv_moviments).read_bytes()
    secret = _secret_aliasos(contingut, clau_privada)
    dades = _csv(contingut)
    noms = set()
    for tipus, categoria, concepte in dades[["Tipus", "Categoria", "Concepte"]].itertuples(index=False, name=None):
        cat = clau_etiqueta(categoria)
        if clau_etiqueta(tipus) != "fixe" or cat in EXCLOSES:
            continue
        if identificador == _alias(secret, cat):
            noms.add((text_cella(categoria), ""))
        elif identificador == _alias(secret, cat, clau_etiqueta(concepte)):
            noms.add((text_cella(categoria), text_cella(concepte)))
    return sorted(noms)


def _llegir_zeros(contingut):
    declaracions = json.loads(contingut.decode("utf-8-sig"))
    if not isinstance(declaracions, list) or any(
        not isinstance(fila, dict) or set(fila) != {"categoria", "concepte", "mes"}
        or not all(isinstance(valor, str) for valor in fila.values()) for fila in declaracions
    ):
        raise ValueError("JSON de zeros estructurals invàlid")
    return [(fila["categoria"], fila["concepte"], fila["mes"]) for fila in declaracions]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--moviments", type=Path, required=True, help="CSV local original de DATA")
    parser.add_argument("--referencia", required=True, help="YYYY-MM-DD, data de consulta")
    parser.add_argument("--data-captura", help="YYYY-MM-DD, data efectiva de captura de DATA")
    parser.add_argument("--cobertura-des-de", help="YYYY-MM, primer mes declarat complet")
    parser.add_argument("--cobertura-fins", help="YYYY-MM, últim mes declarat complet")
    parser.add_argument("--excloure-mes", action="append", default=[], metavar="YYYY-MM")
    parser.add_argument("--signe-sortida", type=int, choices=(-1, 1), default=1)
    parser.add_argument("--zeros-estructurals", type=Path, help="JSON local opcional amb zeros acreditats")
    parser.add_argument("--obligacions", type=Path, help="CSV local opcional de la configuració existent")
    parser.add_argument("--data-captura-obligacions", help="YYYY-MM-DD, necessària si es passen obligacions")
    parser.add_argument("--clau-alies", type=Path, help="Fitxer privat amb una clau aleatòria (mínim 32 bytes)")
    parser.add_argument("--anonimitzar-categories", action="store_true")
    parser.add_argument("--sortida", type=Path, required=True, help="ZIP privat fora del repositori")
    args = parser.parse_args(argv)
    try:
        destinacio = comprovar_destinacio_zip(args.sortida, ROOT)
        fonts = (args.moviments, args.zeros_estructurals, args.obligacions, args.clau_alies)
        if destinacio in {font.resolve() for font in fonts if font is not None}:
            raise ValueError("la destinació ha de ser diferent de les fonts")
        if bool(args.obligacions) != bool(args.data_captura_obligacions):
            raise ValueError("calen el CSV d'obligacions i la data de captura junts")
        empremtes = {}
        dades = _llegir_font(args.moviments, empremtes, "moviments")
        # La clau derivada és diferent de l'empremta pública. Una clau
        # privada persistent és opcional per enllaçar diferents snapshots.
        secret = _secret_aliasos(dades, args.clau_alies)
        zeros = (_llegir_zeros(_llegir_font(args.zeros_estructurals, empremtes, "zeros_estructurals"))
                 if args.zeros_estructurals is not None else ())
        obligacions = None
        if args.obligacions is not None:
            obligacions = configurar_obligacions(
                _csv(_llegir_font(args.obligacions, empremtes, "obligacions")),
                id_snapshot="diagnostic-fixe", data_snapshot=args.data_captura_obligacions,
            )
        taules, metadades = diagnosticar_fixe(
            _csv(dades), referencia=args.referencia, clau_aliasos=secret, captura=args.data_captura,
            cobertura=(args.cobertura_des_de, args.cobertura_fins), exclosos=args.excloure_mes,
            signe_sortida=args.signe_sortida, zeros_estructurals=zeros, obligacions=obligacions,
            anonimitzar_categories=args.anonimitzar_categories,
        )
        manifest = {
            "tasca": "FIN-B06-T23", "versio_export": 1, **metadades,
            "ambit_estabilitat_alies": "clau_privada" if args.clau_alies else "captura",
            "data_captura_obligacions": obligacions.data_snapshot.isoformat() if obligacions else None,
            "sha256_fonts": empremtes,
            "sha256_codi": {nom: sha256((ROOT / nom).read_bytes()).hexdigest() for nom in _CODI_EXPORT},
            "versions_entorn": {
                "python": platform.python_version(), "pandas": pd.__version__, "sistema": platform.system(),
                "numpy": version("numpy"),
                "zlib": zlib.ZLIB_RUNTIME_VERSION,
            },
        }
        escriure_zip(destinacio, taules, manifest, reproduible=True)
    except ContradiccioTemporal as error:
        parser.exit(2, f"Diagnòstic aturat. Contradicció temporal: {error}.\n")
    except (OSError, ValueError, TypeError) as error:
        parser.exit(2, f"Diagnòstic aturat. Reviseu els fitxers i els paràmetres ({type(error).__name__}).\n")
    print(f"R1. Darrer mes nominal: {metadades['tall_nominal_R1']}")
    for nom, taula in taules.items():
        print(f"{nom} — {len(taula)} files")


if __name__ == "__main__":
    main()
