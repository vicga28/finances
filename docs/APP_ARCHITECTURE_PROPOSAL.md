# Proposta d'arquitectura objectiu

Mantenir Python i Streamlit. Migrar per pàgines, separant I/O de dominis sense afegir dependències.

```text
app_next/
  app.py                 # arrencada i navegació
  data/                  # contractes, fixtures i adaptadors locals injectables
  domain/                # validació i càlculs DataFrame purs
  services/              # orquestració i adaptadors als models
  ui.py                  # presentació Streamlit provisional
  tests/                 # actualment a l'arrel del repositori
```

## Decisions

- Reutilitzar sense canvis els mòduls purs de normalització, pagaments, backtesting i incertesa quan les seves importacions siguin comprovades i l'entrada es pugui injectar.
- Encapsular `auth.load_data`, `invoice_reader` Drive i Google Sheets darrere d'adaptadors explícits; les crides només ocorren després d'una acció explícita i no durant importació. No portar ara autenticació ni escriptures.
- Extreure posteriorment funcions de `visavis_v8.py` a dominis purs després de fixar fixtures de paritat. No importar-lo per reutilitzar funcions, perquè executa codi en importació.
- Mantenir les mètriques i signes actuals fins a validar-los; mostrar dades absents diferents de zero.
- Injecció de DataFrames i invalidació de memòria cau per fingerprint/esquema; versions de sessió per evitar reaprofitar resultats antics sense compatibilitat.
- Separar vista d'històric registrat, cost per període de consum, estimació de factura, previsió de sortida i escenaris.

## Alternatives

1. Reescriure d'una vegada: descartada; risc alt de perdre semàntiques i no disposa d'una paritat contrastada.
2. Afegir pàgines directament a `visavis_v8.py`: ajornat perquè barreja secrets, I/O i UI a nivell de mòdul.
3. Prototip aïllat i migració incremental: triat; es pot provar offline i revisar abans de connectar dades.

La decisió d'arquitectura definitiva, navegació, autenticació i desplegament queda reservada al propietari.

## Contracte de dades i responsabilitats implementades

`app_next.data.contracts.FinanceDataSnapshot` és el valor d'entrada que identifica:

- `source_kind` / `source_name`: `synthetic` o `local_csv` i etiqueta llegible, sense revelar la ruta local.
- `source_version`: fingerprint SHA-256 dels fitxers/contenuts injectats. Canviar el CSV invalida els resultats dependents de sessió.
- `schema_version`: versió del contracte d'entrada (`app-next-v1` per demo, `finance-local-v1` per CSV local).
- `loaded_at_utc`, `period_start`, `period_end`: moment d'importació i rang vàlid observat; el rang no implica completesa.
- `transactions_df`, `movements_raw_df`, `invoices_df`, `validation`: transaccions aptes per a la vista, moviments originals de DATA i factures estructurades, amb recompte d'errors/absències.

Els DataFrames s'aïllen per còpia, però no són profundament immutables. Els serveis només els retornen com a còpies quan s'utilitzen per entrenar. La selecció de mes/tipus/categoria produeix `display_frame`; `movements_for_model_training(snapshot)` rep la font íntegra i no depèn d'aquest filtre visual. Les prediccions guardades a `session_state` porten `source_version` i s'esborren si canvia el fingerprint. No s'ha implementat caché persistent.

| Capa | Entrada/sortida i dependències |
|---|---|
| `data` | `load_local_snapshot(bytes movements, bytes invoices?)` reusa parsers CSV purs existents; valida columnes DATA i `import_total`, conserva files originals, dates/imports nuls o invàlids i afegeix marcadors. Cap connector de Google, secret, ruta del projecte o escriptura. |
| `domain` | Agregacions de DataFrames injectats: `legacy_metric_reference`, `legacy_annual_summary`, `legacy_period_summary`, `annual_category_matrix`, `concept_summary`, `historical_accumulation`, etc. No importa Streamlit ni accedeix a I/O. |
| `services` | `movements_for_model_training` protegeix la independència dels filtres de presentació; `forecasts.py` adapta moviments al baseline consolidat de pagaments/consum i incertesa. Imports de models consolidats són lazy quan es criden. |
| `ui.py` | Selecció Demo/fitxers locals, selecció de període visible, entrada separada d'origen/horitzó predictiu, display de qualitat i crides explícites a serveis. No inicia lectura externa ni persistència. |

## Migració funcional del dashboard (bloc 7)

La presentació usa `st.tabs` amb les cinc pestanyes de `visavis_v8.py` en el mateix ordre; Prediccions i Factures i consums es mantenen com a pestanyes noves separades. `ui.py` només compon seleccions, mètriques i gràfics a partir del snapshot. Les sèries de categories/conceptes, els resums mensuals i les matrius històriques es construeixen a `domain/finance.py`, que continua sense importar Streamlit. Els resultats predictius continuen passant per `services` i utilitzen la font completa, no el marc filtrat per la pantalla.

La configuració de pressupost és local a `session_state` i només dura la sessió; no reprodueix la lectura/escriptura del full `limits`. Cap capa nova consulta Sheets, Drive o secrets. Les funcionalitats originals encara no reproduïdes (observacions lliures, estil/spacing exacte de les gràfiques i persistència de límits) es mantenen explícites a la matriu de `APP_MIGRATION_PLAN.md`.

La equivalència numèrica es distingeix de la presència de funcionalitat: fórmules conegudes mantenen les seves operacions i signe, però el prototip no crea zeros per absència. Les mètriques amb denominador zero/absent i les sèries de mesos no observats es mostren com no disponibles; no es declara paritat exacta quan aquesta política canvia el resultat de la graella implícita de l'original.

Les dues càrregues locals són explícites via `st.file_uploader`. El CSV de moviments és l'export DATA `;` i el CSV de factures és l'export estructurat existent. No es mostren observacions lliures ni text de PDF. La pantalla de diagnòstic de models continua sent separada i les apps no comparteixen `session_state`.

## Decisions encara pendents

- `bf` i `af` són reconstruïbles des de DATA, però s'ha de comprovar si fórmules o fluxos fora del repositori depenen dels fulls. `limits` conté entrades manuals que no deriven de DATA. No s'ha d'esborrar cap full.
- Cal acordar si les sumes locals de períodes sense files són NA (com ara per no inferir zero) o zero només quan es pugui acreditar completesa del rang exportat.
- Les fórmules de share/effort són orientatives i preserven els signes originals. Les diferències amb defectes potencials del monòlit han d'aprovar-se abans de presentar-les com a reemplaç exacte.
- Configuració local persistent, importació externa, autenticació, escenaris i revisió final de navegació/disseny segueixen pendents d'autorització.
