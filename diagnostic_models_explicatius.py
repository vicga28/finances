"""Pantalla local de diagnòstic de models explicatius.

No consulta Google Sheets/Drive ni secrets. Accepta un DataFrame estructurat
ja carregat a session_state o un CSV que l'usuari selecciona explícitament.
"""
import hashlib
import pandas as pd
import streamlit as st

from models_explicatius import (
    construir_base_explicativa,
    diagnosticar_cobertura_explicativa,
    carregar_factures_csv_estructurat,
    carregar_factures_json_estructurat,
    carregar_moviments_csv_estructurat,
    diagnosticar_policies_disponibilitat,
    preveure_candidat_aigua_components,
    reconstruir_components_factura,
)
from backtesting_explicatiu import fusionar_traçabilitat_calendari
from models_components_energia_gas import (
    carregar_components_mas09_zip,
    preparar_mostra_components_asof,
    projectar_parametres_fiscals_per_tram,
    vincular_components_amb_consums_fisics,
)
from backtesting_components_explicatius import (
    arrow_compatible_presentation_copy,
    assegurar_esquema_exp22_trace,
    executar_backtesting_components_energia_gas,
    executar_quatre_configuracions_components,
    resumir_aptitud_exp22,
    resumir_aptitud_cost_ordinari,
    resum_comparatiu_quatre_configuracions,
    exportar_quatre_configuracions_zip,
)
from backtesting_execution import default_checkpoint_root, new_experiment_id
from integracio_models_explicatius import (
    comprovar_preparacio_experiment_models_explicatius,
    construir_driver_provider_diagnostic,
    validar_fonts_models_explicatius,
)
from normalitzacio_moviments import preparar_moviments_economics
from normalitzacio import normalitzar_factures
from backtesting_explicatiu import (
    executar_backtesting_rolling_origin_explicatiu,
    generar_origens_desenvolupament,
    preparar_detall_exp12,
    resumir_disponibilitat_lead,
)
from informe_validacio_explicatiu import construir_informe_validacio_markdown


st.set_page_config(page_title="Diagnòstic de models explicatius", layout="wide")
st.title("Diagnòstic de models explicatius")
st.caption("La pantalla no llegeix serveis externs. No presenta cap estimació com a dada real.")

_REPORT_TABLES: dict[str, dict[str, object]] = {}


def _frame_fingerprint(frame: pd.DataFrame | None) -> str:
    if not isinstance(frame, pd.DataFrame):
        return "absent"
    digest = hashlib.sha256()
    digest.update("\x1f".join(map(str, frame.columns)).encode("utf-8"))
    try:
        hashed = pd.util.hash_pandas_object(frame, index=True)
    except TypeError:
        hashed = pd.util.hash_pandas_object(frame.astype("string"), index=True)
    digest.update(hashed.values.tobytes())
    return digest.hexdigest()


def _show_report_table(identifier: str, title: str, frame: pd.DataFrame | None,
                       *, limit: int | None = None, status: str | None = None,
                       export_exclude: tuple[str, ...] = (),
                       total_count: int | None = None, truncated: bool | None = None) -> None:
    """Mostra i registra una taula amb títol estable per a l'informe local."""
    total = (len(frame) if isinstance(frame, pd.DataFrame) else 0) if total_count is None else int(total_count)
    shown = frame.head(limit).copy(deep=True) if isinstance(frame, pd.DataFrame) and limit else (
        frame.copy(deep=True) if isinstance(frame, pd.DataFrame) else pd.DataFrame()
    )
    _REPORT_TABLES[identifier] = {
        "title": title, "frame": shown, "total": total,
        "truncated": bool((limit is not None and total > len(shown)) if truncated is None else truncated),
        "status": status or ("Taula buida" if total == 0 else "Disponible"),
        "export_exclude": export_exclude,
    }
    st.markdown(f"**{identifier} — {title}**")
    display_frame = arrow_compatible_presentation_copy(shown)
    st.write(display_frame)
    suffix = f"Files totals: {total}; mostrades: {len(shown)}"
    if _REPORT_TABLES[identifier]["truncated"]:
        suffix += f"; detall truncat al límit de {limit} files" if limit is not None else "; detall truncat, exportació completa disponible"
    if status:
        suffix += f"; {status}"
    st.caption(suffix)


source = None
source_name = None
movements_raw = None
for key in ("factures_norm_df", "invoice_test_df"):
    candidate = st.session_state.get(key)
    if isinstance(candidate, pd.DataFrame):
        source, source_name = candidate.copy(deep=True), f"session_state[{key!r}]"
        break

upload = st.file_uploader("O carrega un CSV/JSON estructurat de factures", type=["csv", "json"])
if upload is not None:
    try:
        source = (carregar_factures_json_estructurat(upload.getvalue())
                  if upload.name.casefold().endswith(".json")
                  else carregar_factures_csv_estructurat(upload.getvalue()))
        source_name = "JSON seleccionat localment" if upload.name.casefold().endswith(".json") else "CSV seleccionat localment"
    except Exception as exc:
        st.error(f"No s'ha pogut llegir el CSV: {type(exc).__name__}")
        source = None

movement_upload = st.file_uploader("CSV local opcional de moviments econòmics (DATA)", type=["csv"], key="movements_csv")
if movement_upload is not None:
    try:
        movements_raw = carregar_moviments_csv_estructurat(movement_upload.getvalue())
        expected_movement_columns = {"Any", "Mes", "Dia", "Tipus", "Categoria", "Concepte", "Import"}
        missing_movement_columns = expected_movement_columns - set(movements_raw.columns)
        if missing_movement_columns:
            raise ValueError(f"Manquen columnes d'origen DATA: {sorted(missing_movement_columns)}")
        movements = preparar_moviments_economics(movements_raw)
        required_movement_fields = {"servei_candidat", "sentit_economic", "import_amb_signe_economic", "data_registre_economic"}
        if not required_movement_fields.issubset(movements.columns):
            raise ValueError(f"Manquen camps estructurats: {sorted(required_movement_fields - set(movements.columns))}")
        st.subheader("Moviments locals, agregats de diagnòstic")
        st.caption("La data és la data registrada; no és una confirmació bancària. Les observacions lliures no es mostren.")
        valid = movements.dropna(subset=["servei_candidat", "data_registre_economic"])
        valid = valid.assign(mes_registre=valid["data_registre_economic"].dt.to_period("M").astype("string"))
        summary = valid.groupby(["servei_candidat", "mes_registre", "sentit_economic"], dropna=False).agg(
            moviments=("referencia_fila_lectura", "size"),
            import_amb_signe_economic=("import_amb_signe_economic", lambda values: values.sum(min_count=1)),
        ).reset_index()
        _show_report_table("MOV-01", "Moviments locals agregats per servei, mes i sentit", summary,
                           status="Imports de moviments registrats; no són pagaments bancaris confirmats")
        invalid_dates = sum(
            int(movements.get(f"csv_invalid_{field}", pd.Series(False, index=movements.index)).fillna(False).sum())
            for field in ("Any", "Mes", "Dia")
        )
        invalid_amounts = int(movements.get(
            "csv_invalid_Import", pd.Series(False, index=movements.index)
        ).fillna(False).sum())
        st.caption(f"Camps de data invàlids: {invalid_dates} · imports invàlids: {invalid_amounts}; aquests valors no es converteixen en zero.")
        st.caption(f"Moviments importats: {len(movements_raw)} · Sense modificació de DATA ni lectures externes.")
    except Exception as exc:
        st.error(f"No s'ha pogut preparar el CSV de moviments: {type(exc).__name__}: {exc}")

component_upload = st.file_uploader(
    "ZIP local del diagnòstic massiu de factures (només es llegeix el CSV estructurat MAS-09)",
    type=["zip"], key="component_mas09_zip",
)
components_raw = None
if component_upload is not None:
    try:
        components_raw = carregar_components_mas09_zip(component_upload.getvalue())
        st.caption(f"Components estructurats carregats: {len(components_raw)} files. No es llegeixen ni s'extreuen PDFs del ZIP.")
    except Exception as exc:
        st.error(f"No s'ha pogut llegir el CSV MAS-09 del ZIP: {type(exc).__name__}: {exc}")

if source is None:
    st.info("No hi ha cap DataFrame de factures a aquesta sessió. Carrega un CSV estructurat; aquesta pantalla no inicia cap lectura de Drive o Sheets.")
    st.stop()

st.caption(f"Origen: {source_name} · {len(source)} registres. El text íntegre dels PDF no es mostra.")
if "origen_import_total" not in source.columns:
    st.warning("L'esquema carregat no conté origen_import_total. Actualitza l'extracció/exportació abans d'interpretar la procedència dels imports.")
if any(field in source.columns for field in ("lectures", "lectures_aigua", "lectures_electricitat")):
    nested_fields = [field for field in ("lectures", "lectures_aigua", "lectures_electricitat") if field in source]
    if any(source[field].map(lambda value: isinstance(value, str) and value.strip().startswith(("[", "{"))).any()
           for field in nested_fields):
        st.warning("El CSV conté estructures niades serialitzades com a text; no s'interpreten amb eval. Recarrega el JSON estructurat per a una normalització física completa.")
normalized = normalitzar_factures(source)
base = construir_base_explicativa(normalized)
coverage = diagnosticar_cobertura_explicativa(base)
reconstruction = reconstruir_components_factura(base)
source_validation = validar_fonts_models_explicatius(source, movements_raw, components_raw, base)
_show_report_table(
    "SRC-01", "Esquemes i cobertura de les fonts seleccionades",
    source_validation,
    status="El consum físic i el calendari es deriven en memòria de les factures normalitzades; no cal un CSV manual addicional",
)

if isinstance(components_raw, pd.DataFrame):
    st.subheader("Candidats explicatius d'electricitat i gas — diagnòstic de font")
    st.caption("Les taules acrediten estructura i enllaç; no seleccionen un model ni confirmen una tarifa, factura o pagament. `emissio_aproximada` usa només data d'emissió; R0/R1 són retards de completesa dels moviments.")
    physical_link = vincular_components_amb_consums_fisics(components_raw, base)
    link_audit = physical_link["auditoria"]
    if not link_audit.empty and "servei" in components_raw:
        doc_services = components_raw.groupby("document_id", dropna=False).agg(
            servei=("servei", lambda values: next(iter(values.dropna().astype(str).unique()))
                    if values.dropna().astype(str).nunique() == 1 else "servei_ambigu")
        ).reset_index()
        link_audit = link_audit.merge(doc_services, on="document_id", how="left", validate="many_to_one")
        link_summary = link_audit.groupby(["servei", "estat_enllac"], dropna=False).agg(
            documents=("document_id", "nunique"), consums_fisics_aptos=("aptitud_consum_fisic", "sum")
        ).reset_index()
    else:
        link_summary = pd.DataFrame(columns=["servei", "estat_enllac", "documents", "consums_fisics_aptos"])
    _show_report_table("EXP-17", "Enllaç unívoc de components amb consum físic", link_summary,
                       status="Només hash/ID documental compartit; cap correspondència per import o proximitat temporal",
                       export_exclude=("hash_pdf", "document_id"))

    fiscal_projection = projectar_parametres_fiscals_per_tram(components_raw)
    if fiscal_projection.empty:
        fiscal_summary = pd.DataFrame(columns=["servei", "component_fiscal", "estat_parametres", "trams"])
    else:
        fiscal_summary = fiscal_projection.groupby(["servei", "component_fiscal", "estat_parametres"], dropna=False).agg(
            trams=("tram_id", "size"), documents=("document_id", "nunique"),
            bases_identificades=("base_imposable_eur", "count"), percentatges_identificats=("percentatge", "count"),
            quotes_documentals_identificades=("quota_eur", "count"),
        ).reset_index()
    _show_report_table("EXP-18", "Paràmetres fiscals associats per document, tram i impost", fiscal_summary,
                       status="Base i percentatge no s'afegeixen al cost; quota i rols fiscals no es barregen entre impostos",
                       export_exclude=("hash_pdf", "document_id"))

    readiness_source = components_raw.copy(deep=True)
    for field in ("regim_tarifari", "component", "servei"):
        if field not in readiness_source:
            readiness_source[field] = pd.NA
    for field in ("document_id", "unitat_preu", "data_disponibilitat"):
        if field not in readiness_source:
            readiness_source[field] = pd.NA
    readiness_source["preu_unitari"] = pd.to_numeric(readiness_source.get("preu_unitari"), errors="coerce")
    readiness_source["quantitat"] = pd.to_numeric(readiness_source.get("quantitat"), errors="coerce")
    readiness_source["valor_numeric"] = pd.to_numeric(readiness_source.get("valor_numeric"), errors="coerce")
    readiness = readiness_source.groupby(["servei", "regim_tarifari", "component"], dropna=False).agg(
        documents=("document_id", "nunique"), imports_documentals=("valor_numeric", "count"),
        tarifes_unitaries=("preu_unitari", "count"), quantitats=("quantitat", "count"),
        unitats_preu=("unitat_preu", lambda values: ", ".join(sorted(values.dropna().astype(str).unique())) if "unitat_preu" in readiness_source else ""),
        disponibilitat_acreditada=("data_disponibilitat", "count"),
    ).reset_index()
    _show_report_table("EXP-19", "Disponibilitat de drivers per règim i component", readiness,
                       status="Una tarifa observable no acredita vigència futura; Tempo Happy, PVPC i gas es mantenen separats",
                       export_exclude=("hash_pdf", "document_id"))
else:
    for identifier, title, note in (
        ("EXP-17", "Enllaç unívoc de components amb consum físic", "Pendent: carrega el ZIP local MAS-09 i una base de factures normalitzada amb hash/ID estable"),
        ("EXP-18", "Paràmetres fiscals associats per document, tram i impost", "Pendent: carrega el ZIP local MAS-09"),
        ("EXP-19", "Disponibilitat de drivers per règim i component", "Pendent: carrega el ZIP local MAS-09"),
    ):
        _show_report_table(identifier, title, pd.DataFrame(), status=note)

c1, c2, c3 = st.columns(3)
c1.metric("Documents", len(base))
c2.metric("Aptes per import documental", int(base.get("aptitud_economica", pd.Series(dtype=bool)).sum()))
c3.metric("Amb disponibilitat acreditada", int(base.get("aptitud_temporal", pd.Series(dtype=str)).eq("disponibilitat_acreditada").sum()))

st.subheader("Cobertura per servei")
_show_report_table("EXP-01", "Cobertura i aptitud per servei", coverage)
st.subheader("B. Unitats, duplicats i coherència física")
unit_rows = []
for service, group in base.groupby("servei_normalitzat", dropna=False):
    unit_rows.append({
        "servei": service, "documents": len(group),
        "duplicats_exclosos": int(group.get("duplicat_exclos", pd.Series(False, index=group.index)).map(lambda value: str(value).strip().casefold() in {"true", "1", "sí", "si", "yes"}).sum()),
        "consum_model_m3": int(group.get("consum_m3_normalitzat", pd.Series(index=group.index, dtype="object")).notna().sum()),
        "consum_model_kwh": int(group.get("consum_kwh_normalitzat", pd.Series(index=group.index, dtype="object")).notna().sum()),
        "P1P2P3_complet_i_consistent": int(group.get("p123_consistent", pd.Series(False, index=group.index)).fillna(False).sum()),
        "Happy_resta_informats": int((group.get("consum_happy_kwh", pd.Series(index=group.index, dtype="object")).notna() & group.get("consum_resto_kwh", pd.Series(index=group.index, dtype="object")).notna()).sum()),
    })
unit_summary = pd.DataFrame(unit_rows)
_show_report_table("EXP-02", "Unitats, duplicats i coherència", unit_summary)
st.caption("Gas es modela amb les magnituds de lectura consolidades en m³/kWh; el camp genèric original no es reinterpreta. P1/P2/P3 i Happy/resta es mostren com a representacions separades, mai sumades entre si.")
st.subheader("C. Classificació documental i casos revisables")
classification = base.get("classificacio_document", pd.Series(pd.NA, index=base.index)).astype("string").fillna("no_identificada").str.strip()
classification = classification.mask(classification.eq(""), "no_identificada")
classification_state = base.get("estat_classificacio_documental", pd.Series("", index=base.index)).astype("string").fillna("")
classification_summary = pd.DataFrame({
    "classificacio_document": classification,
    "estat_classificacio_documental": classification_state,
    "revisable": classification.eq("no_identificada") | classification_state.str.casefold().eq("revisar"),
})
classification_table = classification_summary.groupby(
    ["classificacio_document", "estat_classificacio_documental", "revisable"], dropna=False
).size().rename("documents").reset_index()
_show_report_table("EXP-03", "Classificació documental", classification_table)
st.subheader("Aptitud temporal per política explícita")
st.caption("Acreditada utilitza data_disponibilitat; emissio_aproximada utilitza només data_emissio. Les files no es barregen i els camps requerits absents no són aptes.")
origin_date = st.date_input("Data d'origen del diagnòstic", value=pd.Timestamp.today().date())
policy_diagnostics = diagnosticar_policies_disponibilitat(base, data_origen=pd.Timestamp(origin_date))
periods = policy_diagnostics["diagnostic_periode"]
if not periods.empty:
    temporal_summary = periods.groupby("politica_disponibilitat", dropna=False).agg(
        periodes=("periode_fi_mes", "nunique"), documents=("documents", "sum"),
        aptes=("aptes", "sum"), no_aptes=("no_aptes", "sum"),
    ).reset_index()
else:
    temporal_summary = pd.DataFrame(columns=["politica_disponibilitat", "periodes", "documents", "aptes", "no_aptes"])
_show_report_table("EXP-04", "Disponibilitat temporal: resum", temporal_summary)
_show_report_table("EXP-05", "Disponibilitat temporal: detall", periods, limit=100)
if isinstance(components_raw, pd.DataFrame):
    component_policy = st.selectbox(
        "Disponibilitat documental dels components",
        ["acreditada", "emissio_aproximada"], index=0,
        help="La segona opció és un proxy explícit per emissió; no acredita quan la tarifa es coneixia.",
    )
    component_origin = pd.Timestamp(origin_date)
    asof_rows = []
    for service in ("Electricitat", "Gas"):
        asof = preparar_mostra_components_asof(
            components_raw, servei=service, data_origen=component_origin,
            politica_disponibilitat=component_policy,
        )
        eligible = asof["mostra"].copy(deep=True)
        detail = asof["detall"].copy(deep=True)
        for field in ("regim_tarifari", "component", "unitat_preu", "divisor_temporal", "document_id"):
            if field not in eligible:
                eligible[field] = pd.NA
            if field not in detail:
                detail[field] = pd.NA
        eligible["_rate"] = pd.to_numeric(eligible.get("preu_unitari", pd.Series(pd.NA, index=eligible.index)), errors="coerce")
        eligible["_issue"] = pd.to_datetime(eligible.get("data_emissio", pd.Series(pd.NaT, index=eligible.index)), errors="coerce")
        eligible["_available"] = pd.to_datetime(eligible.get("data_disponibilitat", pd.Series(pd.NaT, index=eligible.index)), errors="coerce")
        detail["_issue"] = pd.to_datetime(detail.get("data_emissio", pd.Series(pd.NaT, index=detail.index)), errors="coerce")
        detail["_available"] = pd.to_datetime(detail.get("data_disponibilitat", pd.Series(pd.NaT, index=detail.index)), errors="coerce")
        if not eligible.empty:
            for keys, group in eligible.groupby(
                ["regim_tarifari", "component", "unitat_preu", "divisor_temporal"],
                dropna=False, sort=True,
            ):
                if not isinstance(keys, tuple):
                    keys = (keys,)
                by_document = []
                ambiguous_docs = 0
                for _, document_rows in group.groupby("document_id", dropna=True, sort=False):
                    rates = document_rows["_rate"].dropna().drop_duplicates()
                    if len(rates) == 1:
                        by_document.append(float(rates.iloc[0]))
                    elif len(rates) > 1:
                        ambiguous_docs += 1
                asof_rows.append({
                    "servei": service, "regim_tarifari": keys[0], "component": keys[1],
                    "unitat_preu": keys[2], "divisor_temporal": keys[3],
                    "documents_asof": int(group["document_id"].nunique()),
                    "documents_amb_tarifa_univoca": len(by_document),
                    "documents_amb_tarifa_ambigua_entre_trams": ambiguous_docs,
                    "tarifa_mediana_descriptiva": float(pd.Series(by_document).median()) if by_document else None,
                    "data_emissio_mes_recient": group["_issue"].max(),
                    "data_disponibilitat_mes_recient": group["_available"].max(),
                    "politica_disponibilitat": component_policy,
                })
        if not detail.empty:
            for keys, group in detail.loc[~detail["apte_asof"]].groupby(
                ["regim_tarifari", "component", "motiu_no_apte_asof"], dropna=False, sort=True
            ):
                if not isinstance(keys, tuple):
                    keys = (keys,)
                asof_rows.append({
                    "servei": service, "regim_tarifari": keys[0], "component": keys[1],
                    "unitat_preu": pd.NA, "divisor_temporal": pd.NA, "documents_asof": 0,
                    "documents_amb_tarifa_univoca": 0,
                    "documents_amb_tarifa_ambigua_entre_trams": 0,
                    "tarifa_mediana_descriptiva": None, "data_emissio_mes_recient": group["_issue"].max(),
                    "data_disponibilitat_mes_recient": group["_available"].max(),
                    "politica_disponibilitat": component_policy,
                    "motiu_no_apte_asof": keys[2],
                })
    _show_report_table(
        "EXP-20", "Drivers tarifaris disponibles a l'origen", pd.DataFrame(asof_rows),
        status="Tarifes descriptives per document, no tarifes futures vigents; imports parcials i no comparables es mantenen absents",
        export_exclude=("document_id", "hash_pdf"),
    )
    readiness_rows = []
    for service in ("Electricitat", "Gas"):
        service_components = components_raw.loc[
            components_raw.get("servei", pd.Series(index=components_raw.index, dtype="object")).astype("string").eq(service)
        ]
        service_link = link_audit.loc[link_audit.get("servei", pd.Series(index=link_audit.index, dtype="object")).astype("string").eq(service)] if "link_audit" in locals() else pd.DataFrame()
        linked_physical = int(service_link.get("aptitud_consum_fisic", pd.Series(dtype=bool)).fillna(False).sum()) if not service_link.empty else 0
        readiness_rows.append({
            "servei": service,
            "documents_components_locals": int(service_components.get("document_id", pd.Series(dtype="object")).nunique()),
            "documents_amb_consum_fisic_enllac_apte": linked_physical,
            "regim_i_tarifes_asof": "diagnostic EXP-20",
            "quantitats_futures_i_dies": "pendents del càlcul EXP-22 as-of",
            "bases_fiscals_futures": "pendents de validar la fórmula contra trams fiscals històrics",
            "mes_registre_economic_previst": "no acreditat per aquest diagnòstic",
            "estat_candidat_mensual": "preflight_fonts; no és resultat d'execució",
        })
    _show_report_table(
        "EXP-21", "Aptitud per a una previsió mensual explicativa", pd.DataFrame(readiness_rows),
        status="Preflight de fonts i enllaços; l'execució efectiva i els bloqueigs concrets es mostren a EXP-22/23 després de prémer l'acció local",
        export_exclude=("document_id", "hash_pdf"),
    )
else:
    _show_report_table("EXP-20", "Drivers tarifaris disponibles a l'origen", pd.DataFrame(),
                       status="Pendent: carrega el ZIP local MAS-09")
    _show_report_table("EXP-21", "Aptitud per a una previsió mensual explicativa", pd.DataFrame(),
                       status="Pendent: cal ZIP MAS-09 i drivers futurs explícits")
_show_report_table(
    "EXP-22", "Components i imports estimats per període/factura", pd.DataFrame(),
    status="Pendent: cap període ni quantitat futura s'assigna sense calendari i drivers explícits as-of",
)
_show_report_table(
    "EXP-23", "Backtest explicatiu electricitat/gas: mètriques i acumulats", pd.DataFrame(),
    status="Contracte T08 disponible al mòdul analític; no s'executa sense provider de drivers i dates de registre estimables",
)
st.subheader("D. Cobertura de dates i camps físics")
date_rows = []
for service, group in base.groupby("servei_normalitzat", dropna=False):
    charge_origin = group.get("origen_data_carrec_prevista", pd.Series(pd.NA, index=group.index)).astype("string")
    explicit_pdf_charge = charge_origin.str.contains("pdf", case=False, na=False)
    parsed_dates = {
        field: pd.to_datetime(group.get(field, pd.Series(pd.NaT, index=group.index)), errors="coerce")
        for field in ("data_inici", "data_fi", "data_emissio", "data_carrec_prevista",
                      "data_disponibilitat", "data_pagament_real")
    }
    date_rows.append({"servei": service, "documents": len(group),
                      "data_inici_periode": int(parsed_dates["data_inici"].notna().sum()),
                      "data_fi_periode": int(parsed_dates["data_fi"].notna().sum()),
                      "periode_complet": int((parsed_dates["data_inici"].notna() & parsed_dates["data_fi"].notna()).sum()),
                      "emissio": int(parsed_dates["data_emissio"].notna().sum()),
                      "carrec_previst": int(parsed_dates["data_carrec_prevista"].notna().sum()),
                      "data_carrec_extreta_no_verificada": int(pd.to_datetime(group.get("data_carrec", pd.Series(pd.NaT, index=group.index)), errors="coerce").notna().sum()),
                      "carrec_previst_amb_origen_pdf": int(explicit_pdf_charge.sum()),
                      "disponibilitat_acreditada": int(parsed_dates["data_disponibilitat"].notna().sum()),
                      "pagament_real": int(parsed_dates["data_pagament_real"].notna().sum()),
                      "lectura_fisica_apta": int(group["aptitud_fisica"].sum())})
date_coverage = pd.DataFrame(date_rows)
_show_report_table("EXP-06", "Cobertura de dates i aptitud", date_coverage)
st.caption("La data de càrrec prevista no és disponibilitat ni pagament real. Les polítiques acreditada i emissio_aproximada es mantenen separades.")
st.subheader("Components i reconstrucció documental")
st.caption("Subtotal parcial no equival a total reconstruït; cap component absent s'interpreta com zero.")
if not reconstruction.empty:
    reconstruction_summary = reconstruction.groupby(["servei", "estat_reconstruccio"], dropna=False).agg(
        documents=("estat_reconstruccio", "size"),
        import_parcial_total_eur=("import_reconstruit_parcial", lambda values: values.sum(min_count=1)),
        diferencies_no_nul_totals=("diferencia_documental_menys_reconstruccio", lambda values: int(values.notna().sum())),
    ).reset_index()
else:
    st.info("No hi ha documents per resumir.")
    reconstruction_summary = pd.DataFrame(columns=["servei", "estat_reconstruccio", "documents", "import_parcial_total_eur", "diferencies_no_nul_totals"])
_show_report_table("EXP-07", "Reconstrucció econòmica: resum", reconstruction_summary)

service_values = sorted(base["servei_normalitzat"].dropna().astype(str).unique())
selected_service = st.multiselect("Servei", service_values, default=service_values)
selected = base[base["servei_normalitzat"].astype(str).isin(selected_service)]
classification_series = selected.get("classificacio_document", pd.Series("no_identificada", index=selected.index)).fillna("no_identificada").astype(str)
classification_values = sorted(classification_series.unique())
selected_classification = st.multiselect("Classificació documental", classification_values, default=classification_values)
duplicate_filter = st.selectbox("Duplicats exclosos", ["Tots", "Només exclosos", "Només no exclosos"])
if "classificacio_document" in selected:
    selected = selected[classification_series.isin(selected_classification)]
if "duplicat_exclos" in selected:
    duplicate_flags = selected["duplicat_exclos"].astype("string").str.strip().str.casefold().isin({"true", "1", "sí", "si", "yes"})
    if duplicate_filter == "Només exclosos":
        selected = selected[duplicate_flags]
    elif duplicate_filter == "Només no exclosos":
        selected = selected[~duplicate_flags]
review_only = st.checkbox("Només documents amb revisió indicada", value=False)
if review_only:
    review_mask = pd.Series(False, index=selected.index)
    for field in ("estat_extraccio", "estat_classificacio_documental"):
        if field in selected:
            review_mask |= selected[field].astype("string").str.casefold().eq("revisar").fillna(False)
    selected = selected[review_mask]
reconstruction_states = sorted(reconstruction["estat_reconstruccio"].dropna().astype(str).unique())
selected_reconstruction = st.multiselect("Estat de reconstrucció", reconstruction_states, default=reconstruction_states)
reconstruction_detail = reconstruction[
    reconstruction.index.isin(selected.index)
    & reconstruction["servei"].astype(str).isin(selected["servei_normalitzat"].astype(str).unique())
    & reconstruction["estat_reconstruccio"].astype(str).isin(selected_reconstruction)
]
limit = st.number_input("Màxim de files de detall", min_value=25, max_value=500, value=100, step=25)
_show_report_table("EXP-08", "Reconstrucció econòmica: detall", reconstruction_detail,
                   limit=int(limit), export_exclude=("factura_id", "fitxer_id", "hash_pdf", "numero_factura"))
detail_fields = [
    "factura_id", "fitxer_id", "hash_pdf", "numero_factura", "companyia", "servei_normalitzat",
    "tipus_factura", "classificacio_document", "data_inici", "data_fi", "data_emissio",
    "data_disponibilitat", "data_carrec", "consum", "unitat_consum", "import_total",
    "consum_model_normalitzat", "unitat_consum_model", "consum_m3_normalitzat",
    "consum_kwh_normalitzat", "consum_p1_kwh", "consum_p2_kwh", "consum_p3_kwh",
    "import_subministrament_aigua", "import_quota_servei_aigua", "import_consum_variable_aigua",
    "import_canon_aigua", "import_clavegueram", "import_iva_aigua", "import_residus", "import_tmtr",
    "duplicat_exclos", "aptitud_fisica", "motiu_aptitud_fisica", "aptitud_economica",
    "aptitud_temporal", "motiu_aptitud_temporal",
]
detail_fields = [field for field in detail_fields if field in selected.columns]
if "data_inici" in selected:
    selected = selected.sort_values("data_inici", na_position="last")
st.subheader("Detall estructurat")
st.caption(f"Mostrant fins a {int(limit)} de {len(selected)} documents filtrats.")
invoice_detail = selected[detail_fields].sort_values(
    [field for field in ("data_emissio", "data_inici") if field in selected], na_position="last"
) if any(field in selected for field in ("data_emissio", "data_inici")) else selected[detail_fields]
_show_report_table("EXP-09", "Factures normalitzades: detall", invoice_detail,
                   limit=int(limit), export_exclude=("factura_id", "fitxer_id", "hash_pdf", "numero_factura"))

st.subheader("E–G. Conciliació disponible i backtesting explicatiu local")
st.caption("Els candidats de calendari es recalculen per origen amb les factures i moviments visibles fins al tall. Les correccions manuals econòmiques són coneixement retrospectiu, no snapshots històrics; cap selecció acredita un pagament bancari.")
st.caption("EXP-11–EXP-16 descriuen el backtest existent. EXP-21 és només un preflight; EXP-22/23 mostren els predictors i resultats efectivament calculats en prémer una acció explícita.")
if not isinstance(movements_raw, pd.DataFrame):
    st.info("Carrega l'export local de moviments per estudiar el calendari i el backtesting. Aquesta pantalla no consulta DATA.")
    _show_report_table("EXP-10", "Configuració del backtesting", pd.DataFrame(),
                       status="Pendent: no s'ha carregat el CSV de moviments")
else:
    policy = st.selectbox("Política temporal del backtest", ["acreditada", "emissio_aproximada"], index=1)
    all_origins = generar_origens_desenvolupament("2023-07-01", "2026-02-01")
    origin_count = st.slider("Orígens de desenvolupament", min_value=1, max_value=len(all_origins), value=len(all_origins))
    horizon = st.slider("Horitzó mensual", min_value=1, max_value=12, value=12)
    completeness_delay = st.selectbox("Retard de completesa dels moviments (mesos)", [0, 1], index=1)
    available_origins = all_origins[-origin_count:]
    run_config = pd.DataFrame([{
        "data_referencia": "2026-12-05",
        "origen_inici": available_origins[0].strftime("%Y-%m-%d"),
        "origen_fi": available_origins[-1].strftime("%Y-%m-%d"),
        "nombre_origens": len(available_origins),
        "orígens": ", ".join(value.strftime("%Y-%m") for value in available_origins),
        "horitzons_meses": ", ".join(str(value) for value in range(1, horizon + 1)),
        "retard_completesa_meses": completeness_delay,
        "politica_documental": policy,
        "final_desenvolupament": "2026-02-28",
        "reserva_exclosa": "2026-05 a 2026-10",
    }])
    _show_report_table("EXP-10", "Configuració del backtesting", run_config)
    cache_key = (
        _frame_fingerprint(source), _frame_fingerprint(movements_raw),
        tuple(available_origins), policy, completeness_delay, horizon,
        "2026-12-05", "2026-02-01",
    )
    cached_backtest = st.session_state.get("_explicatiu_backtest_cache")
    if cached_backtest and cached_backtest.get("key") != cache_key:
        st.session_state.pop("_explicatiu_backtest_cache", None)
        cached_backtest = None
    if st.button("Executa backtesting amb fitxers locals", type="primary"):
        def candidate(training, *, moviments_entrenament, servei, data_origen,
                      mes_objectiu, horitzo_meses, politica_disponibilitat,
                      calendar_training_df=None):
            if servei != "Aigua":
                return {"estat_prediccio": "no_disponible", "complet": False,
                        "motiu_no_disponibilitat": "candidat_de_components_només_disponible_per_Aigua"}
            return preveure_candidat_aigua_components(
                training, moviments_entrenament=moviments_entrenament,
                data_origen=data_origen, mes_objectiu=mes_objectiu,
                horitzo_meses=horitzo_meses,
                politica_disponibilitat=politica_disponibilitat,
                calendar_training_df=calendar_training_df,
            )
        try:
            backtest = executar_backtesting_rolling_origin_explicatiu(
                source, movements_raw, dates_origen=available_origins,
                data_avaluacio="2026-12-05", predictor_candidat=candidate,
                politica_disponibilitat=policy, retard_mesos_complets=completeness_delay,
                horitzo_maxim=horizon, fi_mostra_desenvolupament="2026-02-01",
            )
        except Exception as exc:
            st.error(f"No s'ha pogut calcular el diagnòstic: {type(exc).__name__}: {exc}")
            st.session_state.pop("_explicatiu_backtest_cache", None)
            cached_backtest = None
        else:
            st.session_state["_explicatiu_backtest_cache"] = {"key": cache_key, "result": backtest}
            cached_backtest = st.session_state["_explicatiu_backtest_cache"]

    if cached_backtest and cached_backtest.get("key") == cache_key:
            backtest = cached_backtest["result"]
            metrics = backtest["metriques"]
            _show_report_table(
                "EXP-11", "Comparació de models", metrics,
                status="Les mètriques d'import comparen sortides mensuals; l'import documental és resum d'estimacions, no error contra una factura futura conciliada",
            )
            detail_candidate = backtest["detall"].copy(deep=True)
            candidate_detail = detail_candidate[[field for field in (
                "servei", "data_origen", "mes_objectiu", "horitzo_meses", "n_documents_entrenament",
                "n_mesos_moviment_entrenament", "consum_previst", "import_factura_estimat_eur",
                "actual_eur", "prediccio_baseline_eur", "prediccio_candidat_eur",
                "error_baseline_eur", "error_candidat_eur", "estat_prediccio_candidat", "motiu_no_disponibilitat_candidat",
                "factures_previstes_candidat", "cas_aparellat") if field in detail_candidate]]
            candidate_detail_compact = preparar_detall_exp12(candidate_detail, limit=int(limit))
            _show_report_table("EXP-12", "Prediccions candidates: detall prioritzat", candidate_detail_compact,
                               limit=None,
                               total_count=len(candidate_detail),
                               truncated=len(candidate_detail_compact) < len(candidate_detail),
                               status="Ordenació només de presentació: primer lead no disponible, parells i orígens recents; exportació completa disponible")
            if not candidate_detail.empty:
                st.download_button(
                    "Descarregar EXP-12 complet (CSV)",
                    data=candidate_detail.to_csv(index=False).encode("utf-8-sig"),
                    file_name="EXP-12_prediccions_candidates_complet.csv",
                    mime="text/csv", key="download_exp12_full",
                )
            lead_summary = resumir_disponibilitat_lead(
                detail_candidate, backtest.get("auditoria_calendari")
            )
            _show_report_table(
                "EXP-16", "Disponibilitat per servei, lead, cadència i motiu", lead_summary,
                status="Els outcomes descriuen cobertura retrospectiva, no aptitud prospectiva; MAE zero pot limitar-se a zeros estructurals",
            )
            training_audit = backtest["auditoria_entrenament"]
            reconciliation_summary = training_audit.groupby(
                ["servei", "politica_disponibilitat"], dropna=False
            ).agg(
                orígens=("data_origen", "nunique"),
                documents_aptes=("documents_aptes_entrenament", "sum"),
                mesos_moviment_entrenament=("mesos_moviment_entrenament", "sum"),
                correspondencies_seleccionades=("correspondencies_calendari_seleccionades", "sum"),
                documents_sense_candidat=("documents_sense_candidat_calendari", "sum"),
                moviments_sense_candidat=("moviments_sense_candidat_calendari", "sum"),
                parelles_univoques=("parelles_univoces_calendari", "sum"),
            ).reset_index()
            _show_report_table(
                "EXP-13", "Conciliació i calendari econòmic", reconciliation_summary,
                status="Les parelles són evidència de calendari retrospectiva; no confirmen pagaments bancaris",
            )
            calendar_audit = backtest.get("auditoria_calendari", pd.DataFrame()).copy()
            projected_calendar = backtest.get("calendari_projectat", pd.DataFrame()).copy()
            candidate_trace = backtest.get("traçabilitat_candidat", pd.DataFrame()).copy()
            projected_calendar = fusionar_traçabilitat_calendari(projected_calendar, candidate_trace)
            if not calendar_audit.empty:
                calendar_audit["tipus_fila"] = "diagnostic_origen"
            if not projected_calendar.empty:
                projected_calendar["tipus_fila"] = "periode_projectat"
            calendar_review = pd.concat([calendar_audit, projected_calendar], ignore_index=True, sort=False)
            calendar_fields = [
                "tipus_fila", "servei", "data_origen", "estat", "documents_aptes",
                "cadencia_mesos_mediana", "cadencia_dies_mediana", "durada_dies_mediana",
                "data_ultim_periode_fi_conegut", "data_ultima_factura_emesa",
                "data_ultim_registre_economic_observat",
                "primer_inici_periodicitat_previst", "periode_facturacio_inici_previst",
                "periode_facturacio_fi_previst", "data_emissio_probable",
                "data_registre_economic_probable", "mes_registre_economic_probable",
                "import_factura_estimat_eur", "estat_import", "estat_calendari", "mostra_retard_registre",
                "retard_registre_dies_median", "factures_emeses_sense_registre_observat",
                "periodes_iniciats_abans_de_l_origen", "origen_calendari_documental",
                "origen_patro_registre", "horitzo_meses", "consum_previst",
                "components_requerits", "components_estimats", "origen_import_estimat",
                "import_registre_estimat_eur", "estat_prediccio", "motiu_no_disponibilitat",
                "pagament_confirmat",
            ]
            calendar_review = calendar_review[[field for field in calendar_fields if field in calendar_review]]
            if not calendar_review.empty:
                calendar_review["_recent_origin"] = pd.to_datetime(calendar_review.get("data_origen"), errors="coerce")
                calendar_review["_period_start_order"] = pd.to_datetime(
                    calendar_review["periode_facturacio_inici_previst"], errors="coerce"
                ) if "periode_facturacio_inici_previst" in calendar_review else pd.Series(pd.NaT, index=calendar_review.index)
                calendar_review["_first_period_priority"] = calendar_review["_period_start_order"].notna().astype(int)
                calendar_review = calendar_review.sort_values(
                    ["_recent_origin", "_first_period_priority", "_period_start_order"],
                    ascending=[False, False, True], na_position="last", kind="stable",
                ).drop(columns=["_recent_origin", "_first_period_priority", "_period_start_order"])
            _show_report_table("EXP-14", "Auditoria temporal del calendari: orígens recents primer",
                               calendar_review, limit=int(limit) if int(limit) else None,
                               status="Reutilitza imports/consums efectius del candidat sense recalcular-lo; mostra recompte global i detall exportable complet. Els pendents no confirmen impagaments")
            if not calendar_review.empty:
                st.download_button(
                    "Descarregar EXP-14 complet (CSV)",
                    data=calendar_review.to_csv(index=False).encode("utf-8-sig"),
                    file_name="EXP-14_auditoria_calendari_completa.csv",
                    mime="text/csv", key="download_exp14_full",
                )
            _show_report_table("EXP-15", "Comparació acumulada", backtest.get("resum_acumulades"),
                               status="Només són disponibles acumulats amb tots els mesos i prediccions requerits")

st.subheader("T06/T07/T08. Experiment local d'electricitat i gas")
st.caption(
    "Una execució explícita reutilitza les factures seleccionades, el CSV original de moviments i el MAS-09 del ZIP. "
    "La data d'emissió és només un escenari aproximat; R0/R1 controlen separadament la completesa dels moviments."
)
experiment_readiness = comprovar_preparacio_experiment_models_explicatius(source_validation)
required_sources_ready = bool(experiment_readiness["preparat"])
if not required_sources_ready:
    st.warning(
        "EXP-22/23 bloquejats: " + "; ".join(experiment_readiness["motius"])
        + ". SRC-01 continua disponible a l'informe per revisar esquemes i cobertura."
    )
experiment_policy = st.selectbox(
    "Escenari de disponibilitat documental per T06/T07",
    ["acreditada", "emissio_aproximada"], index=0, key="exp_components_policy",
    help="Acreditada exigeix data_disponibilitat. Emissio_aproximada filtra per data_emissio i no és un escenari estricte.",
)
experiment_delay = st.selectbox(
    "Completesa del registre econòmic",
    [0, 1], index=0, format_func=lambda value: f"R{value} — retard de {value} mes(os) complets addicional(s)",
    key="exp_components_delay",
)
experiment_origins = generar_origens_desenvolupament("2023-07-01", "2026-02-01")
experiment_config = {
    "policy": experiment_policy,
    "delay": experiment_delay,
    "origins": tuple(experiment_origins),
    "horizon": 12,
    "cutoff": "2026-02-28",
    "reserve": "2026-05-01/2026-10-31",
}
_show_report_table(
    "CFG-01", "Configuració del backtesting explicatiu d'electricitat i gas",
    pd.DataFrame([{
        "data_referencia": "2026-12-08",
        "origen_inici": experiment_origins.min(),
        "origen_fi": experiment_origins.max(),
        "nombre_origens": len(experiment_origins),
        "horitzons_mensuals": "1–12",
        "escenari_disponibilitat_factures_i_components": experiment_policy,
        "retard_completesa_moviments": f"R{experiment_delay}",
        "ultim_mes_desenvolupament": "2026-02",
        "mostra_reservada_exclosa": "2026-05–2026-10",
        "consum_fisic": "derivat en memòria de les factures normalitzades",
        "calendaris": "inferits per origen des de factures i correspondències retrospectivament seleccionades",
    }]),
    status="Cap predicció ni backtesting es calcula fins a prémer l'acció explícita",
)
experiment_key = (
    _frame_fingerprint(source), _frame_fingerprint(movements_raw),
    _frame_fingerprint(components_raw), tuple(sorted(experiment_config.items())),
)
cached_experiment = st.session_state.get("_t06_t07_backtest_cache")
if cached_experiment and cached_experiment.get("key") != experiment_key:
    st.session_state.pop("_t06_t07_backtest_cache", None)
    cached_experiment = None
if st.button(
    "Executa una passada T06/T07 de desenvolupament",
    type="primary", disabled=not required_sources_ready,
):
    with st.spinner("Preparant contextos as-of i executant el backtesting de desenvolupament..."):
        try:
            driver_provider = construir_driver_provider_diagnostic(
                movements_raw, components_raw,
                retard_mesos_complets=int(experiment_delay),
                factures_raw_df=source,
            )
            experiment_result = executar_backtesting_components_energia_gas(
                source, movements_raw, components_raw,
                driver_provider=driver_provider,
                dates_origen=experiment_origins,
                data_avaluacio="2026-12-08",
                politica_disponibilitat=experiment_policy,
                retard_mesos_complets=int(experiment_delay),
                horitzo_maxim=12,
                fi_mostra_desenvolupament="2026-02-01",
            )
        except Exception as exc:
            st.error(f"No s'ha pogut preparar T06/T07: {type(exc).__name__}: {exc}")
            st.session_state.pop("_t06_t07_backtest_cache", None)
            cached_experiment = None
        else:
            cached_experiment = {"key": experiment_key, "result": experiment_result}
            st.session_state["_t06_t07_backtest_cache"] = cached_experiment

if cached_experiment and cached_experiment.get("key") == experiment_key:
    experiment_result = cached_experiment["result"]
    exp22 = assegurar_esquema_exp22_trace(
        experiment_result.get("traçabilitat_candidat", pd.DataFrame())
    )
    exp22_fields = [
        "servei", "data_origen", "mes_objectiu", "horitzo_meses",
        "regim_tarifari", "escenari_disponibilitat", "retard_completesa_moviments",
        "periode_facturacio_inici_previst", "periode_facturacio_fi_previst",
        "mes_registre_economic_probable", "consum_previst", "unitat_consum",
        "procedencia_consum", "data_maxima_predictor", "estat_consum_fisic",
        "data_maxima_consum_asof", "data_maxima_factura_asof",
        "data_maxima_component_asof", "data_maxima_moviment_complet",
        "data_maxima_font_predictors", "documents_exclosos_asof",
        "components_exclosos_asof", "moviments_exclosos_asof",
        "font_calendari", "font_consum", "font_components", "font_moviments",
        "estat_import", "motiu_import_no_disponible", "estat_calendari",
        "causa_bloqueig_economic", "components_disponibles_asof",
        "components_enllacats_asof", "components_seleccionats_contracte",
        "components_descartats_asof", "motius_components_descartats_asof",
        "estat_regim", "regims_historics_asof", "canvi_regim_acreditat", "data_regim_asof",
        "companyia_asof", "estat_contracte", "components_requerits", "components_estimats",
        "parametres_seleccionats", "bases_fiscals_previstes", "bases_fiscals_calculades",
        "import_components_parcials_eur", "import_factura_estimat_eur",
        "estat_prediccio", "motiu_no_disponibilitat", "dies_prevists",
        "informacio_futura_exclosa", "pagament_confirmat",
    ]
    exp22 = exp22[[field for field in exp22_fields if field in exp22]]
    exp22_status = (
        "Les files sense base fiscal o assignació futura explícita queden no disponibles; "
        "no es creen imports ni zeros estructurals."
    )
    _show_report_table(
        "EXP-22", "Predictors, calendari i components per període objectiu",
        exp22, status=(
            "Estat calculat per període. Un total mensual només és complet si totes les factures previstes del mes tenen import estimat; cap import és pagament confirmat. "
            + exp22_status
        ),
        export_exclude=("document_id", "hash_pdf", "factura_id", "fitxer_id", "numero_factura"),
    )
    exp23_parts = []
    for label, frame in (
        ("metriques_individuals", experiment_result.get("metriques_candidates")),
        ("metriques_aparellades", experiment_result.get("metriques_aparellades_candidates")),
        ("errors_acumulats_3_6_12", experiment_result.get("errors_acumulats_candidates")),
    ):
        if isinstance(frame, pd.DataFrame) and not frame.empty:
            part = frame.copy(deep=True)
            part.insert(0, "tipus_resultat", label)
            exp23_parts.append(part)
    exp23 = pd.concat(exp23_parts, ignore_index=True, sort=False) if exp23_parts else pd.DataFrame()
    unavailable_reasons = experiment_result.get("detall", pd.DataFrame())
    if not unavailable_reasons.empty:
        reason_detail = unavailable_reasons.copy(deep=True)
        prediction_state = reason_detail.get(
            "estat_prediccio_candidat", pd.Series(index=reason_detail.index, dtype="object")
        )
        reason_detail = reason_detail.loc[prediction_state.isin({"no_disponible", "fallback_baseline"})].copy()
        reason_detail["causa_absencia_o_fallback"] = reason_detail.get(
            "causa_absencia_candidat", pd.Series(index=reason_detail.index, dtype="object")
        )
        if "motiu_no_disponibilitat_candidat" in reason_detail:
            reason_detail["causa_absencia_o_fallback"] = reason_detail[
                "causa_absencia_o_fallback"
            ].where(
                reason_detail["causa_absencia_o_fallback"].notna()
                & reason_detail["causa_absencia_o_fallback"].astype("string").str.strip().ne(""),
                reason_detail["motiu_no_disponibilitat_candidat"],
            )
        missing_summary = reason_detail.groupby(
            ["servei", "regim_tarifari_candidat", "politica_disponibilitat",
             "politica_completesa_moviments", "horitzo_meses", "estat_prediccio_candidat",
             "causa_absencia_o_fallback"],
            dropna=False,
        ).size().rename("casos" ).reset_index()
        if not missing_summary.empty:
            missing_summary.insert(0, "tipus_resultat", "causes_absencia_i_fallback")
            exp23 = pd.concat([exp23, missing_summary], ignore_index=True, sort=False)
    _show_report_table(
        "EXP-23", "Backtesting comparatiu, parelles i acumulats 3/6/12",
        exp23, status=(
            "Denominadors separats per casos potencials, reals disponibles, prediccions, parelles i absències. "
            "No hi ha rànquing per MAE amb cobertures diferents; candidats només de zeros estructurals s'identifiquen i no compten com a candidats complets. "
            "Els resultats no seleccionen models ni utilitzen la reserva."
        ),
        export_exclude=("document_id", "hash_pdf", "factura_id", "fitxer_id", "numero_factura"),
    )
else:
    _show_report_table(
        "EXP-23-4X", "Comparació compacta de les quatre configuracions",
        pd.DataFrame(), status="Pendent: executa explícitament els quatre escenaris",
    )

st.markdown("#### Comparació conjunta de les quatre configuracions")
st.caption("Executa les fonts locals ja carregades. Els modes ràpid i intermedi serveixen per diagnosticar, no per seleccionar models. Cada origen complet es checkpointa abans de continuar.")
include_ordinary = st.checkbox(
    "Activa el candidat ordinari experimental (PVPC i gas)",
    value=False, key="t15_include_ordinary",
    help="Calcula un cost de facturació ordinària per període i l'exporta a EXP-22.",
)
origin_start, origin_end = st.select_slider(
    "Interval d'orígens T15", options=list(experiment_origins),
    value=(experiment_origins[0], experiment_origins[-1]),
    format_func=lambda value: value.strftime("%Y-%m-%d"), key="t15_origin_range",
)
controlled_origins = experiment_origins[
    (experiment_origins >= origin_start) & (experiment_origins <= origin_end)
]
controlled_horizon = st.number_input(
    "Horitzó màxim T15 (mesos)", min_value=1, max_value=12,
    value=3, step=1, key="t15_horizon",
)
mode_labels = {
    "rapid": "Ràpid (màxim 2 minuts; un origen per defecte)",
    "intermediate": "Intermedi (màxim 15 minuts; nombre d'orígens configurable)",
    "complete": "Complet (30 minuts per defecte; es pot ampliar)",
}
execution_mode = st.selectbox(
    "Mode d'execució", options=list(mode_labels),
    format_func=lambda value: mode_labels[value], key="t15_execution_mode",
)
budget_default = {"rapid": 120, "intermediate": 300, "complete": 1800}[execution_mode]
budget_maximum = {"rapid": 120, "intermediate": 900, "complete": 7200}[execution_mode]
if "t15_budget_seconds" in st.session_state:
    st.session_state["t15_budget_seconds"] = min(
        int(st.session_state["t15_budget_seconds"]), budget_maximum
    )
if "t15_max_origins" in st.session_state:
    st.session_state["t15_max_origins"] = min(
        int(st.session_state["t15_max_origins"]), len(controlled_origins)
    )
budget_seconds = st.number_input(
    "Pressupost temporal (segons)", min_value=1, max_value=budget_maximum,
    value=min(budget_default, budget_maximum), step=30, key="t15_budget_seconds",
)
origins_limit = st.number_input(
    "Màxim d'orígens", min_value=1, max_value=len(controlled_origins),
    value=min({"rapid": 1, "intermediate": 3, "complete": len(controlled_origins)}[execution_mode],
              len(controlled_origins)),
    step=1, key="t15_max_origins",
)
checkpoint_consent = st.checkbox(
    "Autoritzo desar localment resultats estructurats fora del repositori per poder reprendre l'experiment",
    value=False, key="t15_checkpoint_consent",
)
checkpoint_root = default_checkpoint_root()
st.caption("El checkpoint conté resultats estructurats locals, no els PDF. No s'activa cap escriptura fins que confirmis aquesta opció i iniciïs l'experiment.")
resume_checkpoint = st.checkbox(
    "Reprendre l'experiment identificat a continuació",
    value=False, key="t15_resume_checkpoint",
)
experiment_id_input = st.text_input(
    "ID d'experiment (necessari per reprendre)",
    value=st.session_state.get("_t15_experiment_id", ""),
    key="t15_experiment_id_input",
)
combined_cache_key = (
    _frame_fingerprint(source), _frame_fingerprint(movements_raw),
    _frame_fingerprint(components_raw), tuple(controlled_origins.astype(str)),
    "2026-12-08", int(controlled_horizon), "2026-02-01", bool(include_ordinary),
    execution_mode, int(budget_seconds),
    int(origins_limit), bool(resume_checkpoint), experiment_id_input,
)
cached_combined = st.session_state.get("_t06_t07_backtest_quatre_cache")
if cached_combined and cached_combined.get("key") != combined_cache_key:
    st.session_state.pop("_t06_t07_backtest_quatre_cache", None)
    cached_combined = None
if st.button(
    "Executa quatre escenaris amb control T15",
    disabled=not required_sources_ready or not checkpoint_consent or (
        resume_checkpoint and not experiment_id_input.strip()
    ),
    key="run_all_t06_t15_configs",
):
    experiment_id = experiment_id_input.strip() if resume_checkpoint else new_experiment_id()
    st.session_state["_t15_experiment_id"] = experiment_id
    progress_bar = st.progress(0.0, text="Preparant l'execució controlada...")
    latest_progress = st.empty()
    try:
        def progress_update(event):
            total = max(1, int(event.get("total_units", 0)))
            completed = int(event.get("completed_units", 0))
            label = f"{event.get('scenario', '')} · {event.get('event', '')} · {event.get('origin', '')}"
            progress_bar.progress(min(1.0, completed / total), text=label.strip(" ·"))
            remaining = event.get("estimated_remaining_seconds")
            latest_progress.caption(
                f"Completats {completed}/{total}; {event.get('elapsed_seconds', 0):.0f} s "
                + (f"; estimació restant {remaining:.0f} s" if remaining is not None else
                   "; ETA encara no disponible")
            )
        combined_result = executar_quatre_configuracions_components(
            source, movements_raw, components_raw,
            dates_origen=controlled_origins,
            data_avaluacio="2026-12-08",
            horitzo_maxim=int(controlled_horizon),
            incloure_candidat_ordinari=bool(include_ordinary),
            fi_mostra_desenvolupament="2026-02-01",
            mode=execution_mode,
            budget_seconds=float(budget_seconds),
            max_origins=int(origins_limit),
            checkpoint_root=checkpoint_root,
            experiment_id=experiment_id,
            resume=bool(resume_checkpoint),
            progress_callback=progress_update,
        )
    except Exception as exc:
        st.error(f"No s'ha pogut completar l'execució controlada: {type(exc).__name__}")
        st.session_state.pop("_t06_t07_backtest_quatre_cache", None)
        cached_combined = None
    else:
        cached_combined = {"key": combined_cache_key, "result": combined_result}
        st.session_state["_t06_t07_backtest_quatre_cache"] = cached_combined

if cached_combined and cached_combined.get("key") == combined_cache_key:
    combined_results = cached_combined["result"]
    execution_info = next((result["execution_metadata"] for result in combined_results.values()
                           if "execution_metadata" in result), None)
    if execution_info:
        current = execution_info["current_session"]
        st.caption(
            f"Experiment {execution_info['experiment_id']} · "
            f"Temps de rellotge de la sessió {current['wall_seconds']:.1f} s"
        )
        with st.expander("Traçabilitat de l'execució T15"):
            st.json(execution_info)
    combined_metrics = resum_comparatiu_quatre_configuracions(combined_results)
    execution_status = pd.DataFrame([
        {
            "escenari_id": scenario,
            "estat": result.get(
                "execution_status", "error" if result.get("error_execucio") else "complete"
            ),
            "orígens_completats": len(result.get("origenes_completados", [])),
            "orígens_totals": result.get("origenes_totals", len(controlled_origins)),
            "motiu_aturada": result.get("execution_stop_reason"),
            "experiment_id": result.get("experiment_id"),
        }
        for scenario, result in combined_results.items()
    ])
    _show_report_table(
        "T15-PROGRESS", "Estat de l'experiment",
        execution_status,
        status="Un origen en curs no és checkpointat fins que acaba; el pressupost i la cancel·lació s'apliquen entre orígens.",
    )
    errors_combined = [
        {"escenari_id": scenario, **result["error_execucio"]}
        for scenario, result in combined_results.items()
        if result.get("error_execucio")
    ]
    if errors_combined:
        _show_report_table(
            "EXP-23-4X-ERRORS", "Configuracions amb errors parcials",
            pd.DataFrame(errors_combined),
            status="Els altres escenaris s'han conservat; l'error no inclou missatges, rutes ni dades privades.",
        )
    _show_report_table(
        "EXP-23-4X", "Comparació compacta de les quatre configuracions",
        combined_metrics,
        status="Una fila per servei/règim/escenari/model/horitzó; mètriques aparellades i errors acumulats romanen a l'exportació. Sense ordenació automàtica per MAE.",
        export_exclude=("document_id", "hash_pdf", "factura_id", "fitxer_id", "numero_factura"),
    )
    if include_ordinary:
        _show_report_table(
            "EXP-22-ORD", "Cobertura i bloquejos del candidat ordinari",
            resumir_aptitud_cost_ordinari(combined_results),
            status="Cost de facturació ordinària per període. El candidat estricte, el fallback i el baseline es consulten a EXP-23.",
        )
    statuses = {
        value.get("execution_status", "error" if value.get("error_execucio") else "complete")
        for value in combined_results.values()
    }
    is_complete = statuses == {"complete"} and len(combined_results) == 4
    combined_zip = exportar_quatre_configuracions_zip(
        combined_results,
        manifest={
            "tall_desenvolupament": "2026-02-28", "mostra_reservada": "2026-05/2026-10",
            "fonts_reutilitzades": True, "horitzo_maxim": int(controlled_horizon),
        },
        include_partial=not is_complete,
    )
    st.download_button(
        "Descarrega EXP-22/23 dels quatre escenaris (ZIP)" if is_complete
        else "Descarrega resultats parcials identificats (ZIP)",
        data=combined_zip,
        file_name="T06_T08_quatre_configuracions.zip" if is_complete
        else "T06_T08_quatre_configuracions_parcial.zip",
        mime="application/zip",
        on_click="ignore",
        key="download_t06_t08_four_configurations" if is_complete
        else "download_t06_t08_partial_configurations",
    )
    if not is_complete:
        st.warning("L'exportació inclou estats parcials per escenari; no s'ha presentat com un backtest complet.")
    combined_trace = pd.concat([
        assegurar_esquema_exp22_trace(result.get("traçabilitat_candidat"))
        for result in combined_results.values()
        if isinstance(result.get("traçabilitat_candidat"), pd.DataFrame)
    ], ignore_index=True, sort=False)
    if not combined_trace.empty:
        readiness_actual = resumir_aptitud_exp22(combined_trace)
        readiness_actual["estat_candidat_mensual"] = "executat; consultar EXP-22/23"
        _show_report_table("EXP-21", "Aptitud i resultat de l'execució T08", readiness_actual,
                           status="Comptes per origen i servei; el preflight no substitueix els motius concrets d'EXP-22")
else:
    _show_report_table(
        "EXP-22", "Predictors, calendari i components per període objectiu",
        pd.DataFrame(), status="Pendent: cal executar explícitament l'experiment local T06/T07",
    )
    _show_report_table(
        "EXP-23", "Backtesting comparatiu, parelles i acumulats 3/6/12",
        pd.DataFrame(), status="Pendent: cap backtest real s'executa en carregar la pantalla",
    )

st.markdown("### Informe descarregable")
for identifier, title in (
    ("EXP-11", "Comparació de models"), ("EXP-12", "Prediccions candidates: detall"),
    ("EXP-13", "Conciliació i calendari econòmic"),
    ("EXP-14", "Auditoria temporal del calendari"), ("EXP-15", "Comparació acumulada"),
    ("EXP-16", "Disponibilitat per servei, lead, cadència i motiu"),
    ("EXP-17", "Enllaç unívoc de components amb consum físic"),
    ("EXP-18", "Paràmetres fiscals per document, tram i impost"),
    ("EXP-19", "Disponibilitat de drivers per règim i component"),
    ("EXP-20", "Drivers tarifaris disponibles a l'origen"),
    ("EXP-21", "Aptitud per a una previsió mensual explicativa"),
    ("EXP-22", "Components i imports estimats per període/factura"),
    ("EXP-23", "Backtest explicatiu electricitat/gas: mètriques i acumulats"),
):
    if identifier not in _REPORT_TABLES:
        _show_report_table(identifier, title, pd.DataFrame(), status="Pendent: cal executar el backtesting local")
if "MOV-01" not in _REPORT_TABLES:
    _show_report_table("MOV-01", "Moviments locals agregats per servei, mes i sentit",
                       pd.DataFrame(), status="Pendent: carrega el CSV local de moviments")
st.download_button(
    "Descarregar informe de validació",
    data=construir_informe_validacio_markdown(_REPORT_TABLES),
    file_name="informe_validacio_models_explicatius.md",
    mime="text/markdown",
)
