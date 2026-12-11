"""Composició financera R1 sobre emissions de registre en EUR."""

from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from hashlib import sha256

import pandas as pd

from configuracio_obligacions import clau_etiqueta, data_iso
from normalitzacio_moviments import preparar_moviments_economics
from previsio_fixe import (
    CATEGORIES, IMPORT_REGISTRE, _alinear, _import, _llegir_moviments, predir_fixe, validar_registre_fixe,
)
from previsio_ingressos import (
    HIBRID, IMPORT, NOMINA, RESIDUALS, _clau, calcular_origen, comprovar_origen, emetre, preparar_font_ingressos,
)
from previsio_oci import SELECCIO_OPERATIVA, predir_oci, preparar_font_oci


HORITZO = 12
FINESTRES = (3, 6, 12)
DIRECCIONS = {"fixe": "sortides_positives", "oci": "sortides_positives", "ingressos": "ingressos_positius"}
PARTIDES = ("ingressos", "lloguer", "serveis", "fixe", "oci", "despeses")
ZERO = Decimal(0)
DISPONIBILITAT = {"disponible_des_de", "data_disponibilitat"}


@dataclass(frozen=True)
class FontRegistre:
    sha256: str
    registre: pd.DataFrame
    captura: date | None
    disponible: date | None

    @classmethod
    def des_de_csv(cls, contingut, *, captura=None, disponible=None):
        captura, disponible = data_iso(captura), data_iso(disponible)
        registre = _llegir_moviments(contingut)
        validar_registre_fixe(registre, captura, disponible)
        for moneda in {"Moneda", "moneda"} & set(registre):
            if not registre[moneda].str.strip().str.upper().isin({"", "EUR"}).all():
                raise ValueError("Moneda del registre incompatible amb EUR")
        return cls(sha256(contingut).hexdigest(), registre, captura, disponible)


def _data_registre(fila):
    parts = [Decimal(fila.pop(camp).strip()) for camp in ("Any", "Mes", "Dia")]
    if any(v != int(v) for v in parts):
        raise ValueError("Data de registre invàlida")
    return date(*(int(v) for v in parts))


def _moviments_comparables(registre):
    disponibilitats = DISPONIBILITAT & set(registre)
    if len(disponibilitats) > 1:
        raise ValueError("Disponibilitat individual ambigua")
    camp_data = next(iter(disponibilitats), None)
    comptador = Counter()
    for fila in registre.to_dict("records"):
        dia = _data_registre(fila)
        valor = fila.pop("Import").strip()
        if valor and not IMPORT.fullmatch(valor):
            raise ValueError("Import no interpretable")
        import_eur = Decimal(valor.replace(",", ".")) if valor else None
        servei = clau_etiqueta(fila["Tipus"]) == "fixe" and clau_etiqueta(fila["Categoria"]) == "serveis"
        import_serveis_valid = not servei or not valor or bool(IMPORT_REGISTRE.fullmatch(valor))
        # La presència de la columna afecta el contracte de Serveis, fins i tot si és buida.
        disponible = data_iso(fila.pop(camp_data)) if camp_data else None
        comptador[dia, import_eur, disponible, import_serveis_valid, tuple(sorted(fila.items()))] += 1
    return camp_data is not None, comptador


def comparar_fonts(empremta_a, empremta_b, *, font_a=None, font_b=None):
    """Compara bytes o multiconjunts del registre sense retornar valors de files."""
    for empremta, font in ((empremta_a, font_a), (empremta_b, font_b)):
        if font is not None and font.sha256 != empremta:
            raise ValueError("La còpia aportada no correspon al manifest")
    if empremta_a and empremta_a == empremta_b:
        return {"estat": "identitat_binaria"}
    if font_a is None or font_b is None:
        return {"estat": "no_verificable", "motiu": "falta_la_copia_original"}
    try:
        temporal_a, files_a = _moviments_comparables(font_a.registre)
        temporal_b, files_b = _moviments_comparables(font_b.registre)
    except (ValueError, ArithmeticError, OverflowError):
        return {"estat": "no_verificable", "motiu": "registre_ambigu"}
    noms_a = set(font_a.registre) - DISPONIBILITAT
    noms_b = set(font_b.registre) - DISPONIBILITAT
    en_a, en_b = sum((files_a - files_b).values()), sum((files_b - files_a).values())
    diferents = temporal_a != temporal_b or noms_a != noms_b or bool(en_a or en_b)
    camps_diferents = []
    if en_a or en_b:
        def projeta(comptador, camp):
            recompte = Counter()
            for clau, n in comptador.items():
                valor = clau[camp] if isinstance(camp, int) else dict(clau[-1]).get(camp)
                recompte[valor] += n
            return recompte

        camps = {0: "data", 1: "import", 2: "disponibilitat_individual", 3: "format_import_serveis",
                 **{nom: nom for nom in sorted(noms_a | noms_b) if nom not in {"Any", "Mes", "Dia", "Import"}}}
        camps_diferents = [nom for clau, nom in camps.items() if projeta(files_a, clau) != projeta(files_b, clau)]
    return {
        "estat": "fonts_diferents" if diferents else "equivalencia_semantica_acreditada",
        "files_nomes_a": en_a, "files_nomes_b": en_b,
        "esquema_compatible": temporal_a == temporal_b and noms_a == noms_b,
        "camps_amb_distribucio_diferent": camps_diferents,
    }


@dataclass(frozen=True)
class Emissio:
    motor: str
    font: FontRegistre
    origen: date
    mensual: pd.DataFrame
    convencio_signe: str
    politica: str = "R1"
    moneda: str = "EUR"


@dataclass(frozen=True)
class PrevisioFinancera:
    mensual: pd.DataFrame
    acumulats: pd.DataFrame
    abast: pd.DataFrame
    compatibilitat: dict


@dataclass(frozen=True)
class EmissionsFinanceres:
    previsio: PrevisioFinancera
    fixe: object
    oci: object
    ingressos: pd.DataFrame
    acumulats_ingressos: pd.DataFrame
    context_ingressos: object
    font_oci: object
    font_ingressos: object


def _precisio(valors):
    valors = [v for v in valors if v is not None]
    enters = max((max(0, v.adjusted() + 1) for v in valors if v), default=0)
    decimals = max((-v.as_tuple().exponent for v in valors), default=0)
    return max(40, enters + max(0, decimals) + len(str(len(valors))) + 4)


def _suma(valors, *, completa=True):
    coneguts = [v for v in valors if v is not None]
    if coneguts and (not completa or len(coneguts) == len(valors)):
        return sum(coneguts, ZERO)
    return None


def _abast(font, origen):
    registre = font.registre
    columnes = DISPONIBILITAT & set(registre)
    if len(columnes) > 1:
        raise ValueError("Disponibilitat individual ambigua")
    camps = ["Tipus", "Categoria", "Any", "Mes", "Dia"]
    dates = preparar_moviments_economics(registre[camps[-3:]])["data_registre_economic"]
    camps.extend(columnes)
    talls = {"fixe": set(CATEGORIES), "oci": set(SELECCIO_OPERATIVA), "income": {NOMINA, *RESIDUALS}}
    files = Counter()
    if font.disponible is not None and font.disponible > origen:
        return files
    for data, (tipus, categoria, any_, mes, _, *disponible) in zip(dates, registre[camps].itertuples(index=False, name=None)):
        try:
            mes_registre = pd.Period(year=int(any_), month=int(mes), freq="M") if 1 <= int(mes) <= 12 else None
        except (ValueError, TypeError):
            mes_registre = None
        if ((mes_registre is not None and mes_registre > pd.Period(origen, freq="M"))
                or (pd.notna(data) and data.date() > origen)):
            continue
        try:
            primera = data_iso(disponible[0]) if disponible else None
        except ValueError:
            primera = None  # Una fila amb data invàlida encara pot alertar d'un abast desconegut.
        if primera is not None and primera > origen:
            continue
        tipus = clau_etiqueta(tipus)
        categoria = _clau(categoria) if tipus == "income" else clau_etiqueta(categoria)
        if tipus == "estalvi":
            estat = "transferencia_propia_exclosa"
        elif tipus not in talls:
            estat = "tipus_no_cobert"
        elif categoria not in talls[tipus]:
            estat = "categoria_no_coberta"
        else:
            continue
        files[tipus, categoria, estat] += 1
    return files


def _imports(taula, camp, conegut):
    def llegir(valor):
        return None if isinstance(valor, str) and not valor.strip() else _import(valor)

    totals = [llegir(v) for v in taula[camp]]
    subtotals = [llegir(v) for v in taula[conegut]]
    if any(p is not None and v is not None and p != v for p, v in zip(totals, subtotals)):
        raise ValueError("Import complet i subtotal discrepants")
    return [(p, p if p is not None else v) for p, v in zip(totals, subtotals)]


def _indicadors(fila, abast_complet):
    ingressos, despeses = fila["ingressos_eur"], fila["despeses_eur"]
    balanc = ingressos - despeses if abast_complet and ingressos is not None and despeses is not None else None
    excedent = max(ZERO, balanc) if balanc is not None else None
    fila.update(
        balanc_eur=balanc,
        capacitat_estalvi_estimada_eur=excedent,
        taxa_estalvi=excedent / ingressos if excedent is not None and ingressos > ZERO else None,
        estat="complet" if balanc is not None else
        "parcial" if any(fila[f"{p}_conegut_eur"] is not None for p in PARTIDES) else "absent",
    )
    return fila


def compondre_finances(fixe, oci, ingressos):
    """Combina emissions independents amb fonts acreditades i contracte compatible."""
    origen = data_iso(fixe.origen)
    if origen is None or fixe.font.captura is None:
        raise ValueError("Cal un origen i la captura del registre")
    mesos = pd.period_range(pd.Period(origen, freq="M") + 1, periods=HORITZO, freq="M")
    compatibilitat, alineades = {}, {}
    for motor, emissio in zip(DIRECCIONS, (fixe, oci, ingressos)):
        if (emissio.motor != motor or data_iso(emissio.origen) != origen or emissio.politica != "R1"
                or emissio.moneda != "EUR" or emissio.convencio_signe != DIRECCIONS[motor]
                or emissio.font.captura != fixe.font.captura or emissio.font.disponible != fixe.font.disponible):
            raise ValueError("Contracte temporal, moneda o signes incompatibles")
        compatibilitat[motor] = comparar_fonts(
            fixe.font.sha256, emissio.font.sha256, font_a=fixe.font, font_b=emissio.font)
        if compatibilitat[motor]["estat"] not in {"identitat_binaria", "equivalencia_semantica_acreditada"}:
            raise ValueError("Fonts del registre incompatibles")
        taula = emissio.mensual
        if motor != "fixe":
            if (taula["tall_nominal_r1"].astype(str).ne(str(mesos[0] - 3)).any()
                    or ("politica" in taula and taula["politica"].ne("R1").any())):
                raise ValueError("Tall R1 incompatible")
        elif (taula["politica"].ne("R1").any() or taula["moneda"].ne("EUR").any()
              or taula["convencio_signe"].ne(DIRECCIONS[motor]).any()):
            raise ValueError("Contracte de Fixe incompatible")
        if "gra" in taula:
            taula = taula.loc[taula.gra.eq("conjunt")]
        taula = taula.assign(horitzo=pd.to_numeric(taula["horitzo"]))
        alineades[motor] = _alinear(taula, origen, mesos, camp_origen="origen", camp_horitzo="horitzo")

    abast = _abast(fixe.font, origen)
    no_coberts = {t for t, _, estat in abast if estat != "transferencia_propia_exclosa"}
    visible = fixe.font.disponible is None or fixe.font.disponible <= origen
    files_abast = [dict(tipus=t, categoria=c, estat=e, files=n) for (t, c, e), n in sorted(abast.items())]
    fix = alineades["fixe"]
    parelles = {
        "ingressos": _imports(alineades["ingressos"], "prediccio_eur", "subtotal_conegut_eur"),
        "lloguer": _imports(fix, "lloguer_eur", "lloguer_conegut_eur"),
        "serveis": _imports(fix, "serveis_eur", "serveis_conegut_eur"),
        "fixe": _imports(fix, "import_eur", "subtotal_conegut_eur"),
        "oci": _imports(alineades["oci"], "prediccio_eur", "subtotal_conegut_eur"),
    }
    mensual, acumulats = [], []
    meta = dict(origen=origen, politica="R1", moneda="EUR")
    with localcontext() as decimal:
        decimal.prec = _precisio([v for serie in parelles.values() for parell in serie for v in parell])
        for h, mes in enumerate(mesos, 1):
            fila = dict(meta, horitzo=h, mes_objectiu=mes)
            for partida, serie in parelles.items():
                valor, conegut = serie[h - 1]
                tipus = "income" if partida == "ingressos" else partida
                fila[f"{partida}_eur"] = valor if visible and tipus not in no_coberts else None
                fila[f"{partida}_conegut_eur"] = conegut if visible else None
            for sufix in ("_eur", "_conegut_eur"):
                puntuals = [fila[f"{p}{sufix}"] for p in ("lloguer", "serveis")]
                fix_mes = fila[f"fixe{sufix}"]
                if fix_mes is not None and fix_mes != _suma(puntuals, completa=sufix == "_eur"):
                    raise ValueError("Fixe no quadra amb Lloguer i Serveis")
                ev = [fila[f"{p}{sufix}"] for p in ("fixe", "oci")]
                fila[f"despeses{sufix}"] = _suma(ev, completa=sufix == "_eur")
            mensual.append(_indicadors(fila, visible and not no_coberts))
            saldos = [m["balanc_eur"] for m in mensual]
            fila["balanc_acumulat_eur"] = _suma(saldos)
            if h in FINESTRES:
                finestra = dict(meta, horitzo=h, mes_inici=mesos[0], mes_final=mes)
                for partida in PARTIDES:
                    for sufix in ("_eur", "_conegut_eur"):
                        camp = f"{partida}{sufix}"
                        finestra[camp] = _suma([m[camp] for m in mensual], completa=sufix == "_eur")
                acumulats.append(_indicadors(finestra, visible and not no_coberts))
    return PrevisioFinancera(pd.DataFrame(mensual), pd.DataFrame(acumulats),
                            pd.DataFrame(files_abast, columns=["tipus", "categoria", "estat", "files"]),
                            compatibilitat)


def predir_finances(font, obligacions, *, origen, opcions_fixe=None, opcions_oci=None, opcions_ingressos=None,
                    signe_oci=1, signe_ingressos=1, evidencia_oci=None, canvis=()):
    """Prepara els motors sobre un registre compartit i publica l'emissió R1."""
    origen = data_iso(origen)
    registre = font.registre
    empremta = bytes.fromhex(font.sha256)
    dades_font = dict(data_captura=font.captura, snapshot_disponible_des_de=font.disponible)
    font_oci = preparar_font_oci(registre, **dades_font, signe=signe_oci, empremta=empremta, evidencia=evidencia_oci)
    font_inc = preparar_font_ingressos(registre, **dades_font, signe_ingres=signe_ingressos)
    fixe = predir_fixe(registre, obligacions, origen=origen, captura=font.captura, disponible=font.disponible,
                      **(opcions_fixe or {}))
    oci = predir_oci(font_oci, origen=origen, clau_alias=empremta, **(opcions_oci or {}))
    orig, rang, exclosos = comprovar_origen(font_inc, origen, model_nomina=HIBRID, **{
        "cobertura_r1_des_de": None, "cobertura_r1_fins": None, "excloure_mes_r1": (), **(opcions_ingressos or {}),
    })
    with localcontext() as decimal:
        decimal.prec = font_inc.precisio
        context = calcular_origen(font_inc, orig, rang, exclosos, canvis, HIBRID)
        mensual, acumulats = emetre(context, HIBRID)
    taules = (fixe.mensual, oci.mensual, mensual)
    emissions = [Emissio(m, font, origen, t, DIRECCIONS[m]) for m, t in zip(DIRECCIONS, taules)]
    return EmissionsFinanceres(compondre_finances(*emissions), fixe, oci, mensual, acumulats, context,
                               font_oci, font_inc)
