# Auditoria estàtica i matriu funcional de migració

**Data:** 2026-12-05 · **Abast:** inspecció estàtica focalitzada de `visavis_v8.py`, `dataframe.py`, `forecast.py`, `auth.py` i `app_next`, seguida de migració a `app_next` i proves sintètiques/AppTest. `visavis_v8.py`, `forecast.py` i `auth.py` no s'han importat ni executat. No s'han consultat Sheets, Drive ni secrets ni carregat dades personals reals.

## Estat i classificació de l'evidència

- **Identificada estàticament:** llegida al codi, però no executada.
- **Implementada:** existeix al prototip.
- **Coherent internament:** agregats del prototip concorden amb les mateixes files i filtres.
- **Paritat sintètica de fórmula:** contrastada amb valors esperats calculats independentment de l'aplicació original; no és comparació contra DATA ni contra una execució original.
- **Validada amb dades reals:** només si el propietari ho informa; no s'ha fet en aquesta tasca.
- **Pendent:** no reproduïda, amb semàntica externa no verificable o deliberadament ajornada.

## Font, transformacions i filtres globals

| Peça | Contracte identificat | Efectes/limitacions |
|---|---|---|
| DATA | Files originals amb `Any`, `Mes`, `Dia`, `Tipus`, `Categoria`, `Concepte`, `Obs`, `Import`. La data es compon dels tres enters de calendari. `Import` se suma directament; el codi no inverteix signes per classe. | Són moviments registrats, no evidència per si sola d'un càrrec bancari confirmat. |
| `process_dataframe()` | Agrupa DATA primer per data/tipus/categoria; crea graella diària de zeros des de la primera data fins al final de l'any actual; agrupa a `bf` per any/mes/tipus/categoria i a `af` per any/tipus/categoria. | La graella converteix dies sense files en zeros als agregats. No conserva moviments individuals ni conceptes/observacions. |
| Actualització `bf`/`af` | `update_cached_dataframe_with_gsheet()` llegeix DATA i els fulls `bf`, `af`, `last_row`; processa files amb ordinal superior al cursor, concatena i reagrupa; escriu `bf`, `af` i cursor quan hi ha files noves. Si falten fulls, el camí de regeneració també escriu. | L'actualització incremental no refà històricament les files ja processades si es corregeixen o eliminen. `bf`/`af` són reconstruïbles des de DATA, però la memòria cau pot quedar obsoleta. `last_row` és metadada incremental, no una dada financera irrecuperable. |
| Filtres de vista | Any/mes seleccionats en un formulari global; tipus/categoria al detall mensual. Les pestanyes anual i històrica consulten altres agregats. | El monòlit calcula `bf`, `af` i predeterminats abans del filtre; el selector no és un tall d'entrenament en el codi visible. |
| Signes i nuls | Ingressos i despeses s'interpreten amb l'import original; despesa = `Oci + Fixe`, balanç = `Income - despesa`, esforç = `despesa / Income`. Imports negatius redueixen la suma; no hi ha conversió a valor absolut. | El codi original sovint suma grups buits com a zero per les graelles preomplertes. El prototip local deixa NA quan no hi ha files/imports vàlids i no declara que un mes absent sigui zero. |

## Inventari per pestanya de `visavis_v8.py`

| Pestanya | Indicadors/fórmules | Gràfics, taules i desglossaments | Controls/abast | Denominador i absències | Entrada i dependències | Estat a `app_next` |
|---|---|---|---|---|---|---|
| **Distribució mensual** | Oci i Fixe sumats per mes; variació contra mes anterior; despesa total = Oci + Fixe; balanç; previsió actual = Oci escalat per dies + Fixe; despesa diària = Oci/dia actual; parts percentuals i esforç. | Barres horitzontals d'Oci per categoria; taula de límit/import/percentatge/diferència/tendència de sis punts; detall i desglossament per concepte. | Any/mes a la barra lateral; tipus i categoria al detall; previsió quan el número de mes coincideix amb l'actual. | Percentatges sobre Oci+Fixe; esforç sobre ingressos amb fallback original al mes anterior; no s'apliquen zeros a absències locals. La previsió manté el prorrateig d'Oci i suma Fixe sense prorratejar. | Original: `bf`, `limits`, `id_cat`, helpers i Plotly. Prototip: DataFrame injectat i límits només locals de sessió. | **Migració recognoscible:** mètriques, comparació, gràfic, límits/tendència i detall filtrable. Paritat numèrica parcial per NA en lloc de zeros implícits; observacions lliures, colors i mides exactes pendents. |
| **Vista anual** | Ingressos, Oci, Fixe, despesa, balanç, esforç; comparacions anuals i mitjanes. | Sèrie mes × tipus; taula mensual; Fixe, lloguer, serveis, Oci per categoria; matriu Oci categoria × mes; ingressos per concepte. | Selector d'any; les dades d'entrenament no depenen del selector visual. | Esforç = despesa/ingrés; mitjana general divideix pel mes actual; mitjanes específiques es calculen sobre períodes observats no nuls. | Prototip calcula sobre les files locals injectades i no usa `bf`/`af`. | **Migrada en estructura i conjunts de gràfics/taules.** No hi ha zero-fill; mètriques de períodes observats poden diferir; estil i spacing original parcial. |
| **Històric** | Totals Oci/Fixe/despesa/ingressos, balanç, esforç i despesa anual mitjana segons dates extrema. | Gràfic anual per tipus; barres Fixe/Oci per categoria; lloguer/serveis; matriu Oci categoria × any amb gradient orientable. | El codi original rellegeix DATA dins la pestanya; la vista local no rellegeix. | Esforç = despesa/ingrés; durada anual entre dates extrema. Prototip protegeix durada zero i deixa períodes absents buits. | Prototip reutilitza l'snapshot local complet. | **Migrada amb els gràfics, taules i control de gradient.** Matriu i acumulat només sumen períodes observats; paritat de zeros i aspecte parcial. |
| **Models** | El codi executable només mostra el títol. La crida a `generate_cat_models(...)` és comentada. | No hi ha gràfic, taula ni mètrica activa en aquesta pestanya. | Cap control actiu. | No aplicable. | Funció de model comentada i variables calculades prèviament, però sense consum visible a la pestanya. | **Estat honestament reproduït:** pantalla indica que no hi ha càlcul actiu. El baseline consolidat viu a Prediccions, amb font explícita i fora dels filtres de visualització. No s'inventa un model de categories. |
| **Configuració** | Límits Oci i suma; botó Guardar persistent. | Inputs numèrics i total. | Categories Oci, valor inicial zero, mínim zero. | Prototip preserva zero inicial, però la configuració dura només la sessió. | No es llegeix ni modifica `limits`. | **Controls i total migrats localment; persistència externa explícitament pendent d'autorització.** |

## Dependències de `bf`, `af` i altres fulls

- **`bf`:** agregat mensual per any/tipus/categoria; s'utilitza per les mètriques mensuals/anuals, gràfiques, tendències i taules. No conserva els moviments originals ni les seves observacions.
- **`af`:** agregat anual per any/tipus/categoria; s'utilitza per gràfiques i taules històriques.
- **`last_row`:** ordinal de fila processada per actualització incremental. Necessari només pel mecanisme actual de cache, no és informació financera font.
- **`limits`:** valors manuals de pressupost per categoria. No es poden derivar de DATA; funcionalitat externa diferenciada que no s'ha de descartar.
- **Referències internes:** `dataframe.py` construeix/actualitza `bf` i `af`; `visavis_v8.py` i `forecast.py` en consumeixen. La cerca estàtica no ha trobat altres consumidors Python dels noms `bf`/`af` fora d'aquests mòduls. `forecast.py` també llegeix secrets/DATA i crida l'actualitzador durant la seva execució/importació, per tant no s'ha importat.
- **Escriptures externes:** `write_to_sheet()` crea/neteja/escriu fulls; `generate_dataframe_with_gsheet()` escriu agregats i cursor; `update_cached_dataframe_with_gsheet()` pot invocar regeneració o escriure agregats/cursor; `visavis_v8.py` desa límits. La pantalla principal carrega secrets, autentica i llegeix DATA en importar; no és segura com a biblioteca.
- **Anomalies estàtiques del monòlit:** `create_serveis()` conté `fixe_serveis_globar.sort_index()` encara que la variable observada es diu `fixe_serveis_global`; la crida a la funció es fa a nivell de mòdul, de manera que sembla un `NameError` que pot interrompre la càrrega de la pàgina. No s'ha executat per confirmar-ne l'efecte visual. A `gast_mes` mensual, el cas d'ingressos iguals a zero calcula l'esforç amb ingressos del mes anterior, probablement un error de referència temporal; no s'ha alterat.
- **Dades externes pendents:** no s'ha consultat si hi ha dependències de `bf`/`af` a fórmules, altres apps o integracions fora del repositori. No es pot autoritzar eliminar els fulls a partir d'aquesta cerca.

## Alternativa local i contracte d'arquitectura

`app_next.data.FinanceDataSnapshot` és una estructura de metadades de font i DataFrames injectats: origen, `source_version` (SHA-256 de contingut), `schema_version`, hora UTC de càrrega, rang temporal observat, moviments originals, transaccions de visualització i factures. El contenidor és frozen, però els DataFrames interns són mutables; els adaptadors entreguen còpies. El rang observat no acredita completesa. No s'escriuen dades a disc.

| Capa | Contracte |
|---|---|
| `data` | Rep bytes locals o DataFrames injectats. Valida columnes, conserva els moviments originals, marca dates/imports malformats i produeix snapshot amb esquema/versió/rang. Cap connector Google ni accés a secret a importació. |
| `domain` | Agregacions pures de DataFrames injectats, sense Streamlit ni I/O. NA es manté quan no hi ha cap import observat; no s'afegeixen mesos zero. |
| `services` | Selecció de la font completa per entrenar i adaptadors als models consolidats. No rep el DataFrame filtrat visualment com a històric de model. Resultats inclouen versió de font i s'invaliden quan canvia el fingerprint. |
| `ui` | Selecciona Demo/fitxers locals, mostra abast i errors d'esquema, aplica filtres només a la visualització i invoca serveis amb inputs explícits. No consulta serveis ni desa configuració. |

L'export de moviments és `;` amb columnes DATA; factures accepten el CSV estructurat existent. Les apps separades no comparteixen `session_state`; `app_next` llegeix els fitxers seleccionats localment. Importació de dades externes, persistència de configuració i autenticació queden fora.

## Paritat de fórmules i divergències

| Fórmula original | Alternativa pura | Evidència | Diferència explícita |
|---|---|---|---|
| `gast_mes` | `legacy_metric_reference(period="month")` | Casos amb valors positius/negatius contrastats amb suma esperada independent. | Selecció sense files és NA en lloc del 0 de `.sum()` buit/graella. |
| `gast_any`, `gast_cat`, `gast_total` | `legacy_metric_reference()` | Suma per tipus, any i categoria provada amb fixture sintètic. | No tracta imports absents com zeros. |
| `create_summary_table` | `legacy_annual_summary()` | Oci+Fixe, balanç i esforç contrastats per fórmula en anys diferents. | Esforç NA amb ingressos zero/absents; els signes originals es conserven. |
| `create_summary_yearly` | `legacy_period_summary()` | Resum mensual, esforç, períodes incomplets i canvi d'any provats amb resultats independents. | Mesos sense dades no es creen; tipus sense fila deixen mètrica NA. |
| `create_expenses_tables_yearly` | `annual_category_matrix()` | Categoria, mesos observats, total i mitjana pels mesos amb dades provats. | No reprodueix la graella zero implícita de DATA ni restringeix per defecte a id_cat d'Oci. |
| `create_expenses_table` | `concept_summary()`/`fixed_concept_breakdown()` | Agrupació per categoria/concepte i conservació de regularització/valors negatius. | Taules locals inclouen més dimensió i no depenen de cache globals. |
| Històric anual/acumulat | `annual_summary()`/`historical_accumulation()` | Sumes i acumulats esperats per fixture, inclòs canvi d'any. | No es reomplen mesos absents amb zero ni es calcula una mitjana sobre període no observat. |

Casos de prova: files negatives d'ingrés/despesa, regularització, categoria absent, mes incomplet/sense files, ingressos zero (percentatge NA), filtres de període/tipus/categoria combinats, acumulats i canvi d'any; sumes de fitxer CSV i invalidació de font també provades.

## Rendiment mesurat amb fixtures

Mesura real local de construcció CSV en memòria + càrrega/validació `load_local_snapshot()` + sis agregacions de domini sobre files sintètiques. Python 3.11.15, Windows, mateixa execució de Codex; la variació de temps no és una garantia per a l'equip del propietari ni un benchmark d'I/O real.

| Files | Importació/validació | Sis agregacions | Total |
|---:|---:|---:|---:|
| 5.000 | 0,040 s | 0,063 s | 0,103 s |
| 10.000 | 0,042 s | 0,144 s | 0,186 s |
| 25.000 | 0,135 s | 0,161 s | 0,296 s |

No s'han llegit dades reals ni Sheets/Drive. La prova cobreix CPU/CSV en memòria; latència del navegador, lectura de disc i ús de memòria no s'han mesurat.

## Matriu de funcionalitat i estat de migració

| Funcionalitat concreta | Estat al prototip | Paritat/prova | Estat amb dades reals |
|---|---|---|---|
| Resum mensual: ingressos, Oci, Fixe i balanç | Implementat; filtre de visualització explícit | Fórmules sintètiques verificades, signes preservats; percentatges amb denominador zero NA | Pendent |
| Barres i taula de categories | Implementat amb categories i concepte | Coherència interna i casos de categoria absent | Pendent |
| Taula de moviments | Implementada sense `Obs` lliure | AppTest demo/local sense errors | Pendent |
| Resum anual i mesos observats | Implementat; no omple absències | Fórmula esperada contrastada; any incomplet explícit | Pendent |
| Fixe, lloguer i serveis | Desglossament Fixe per categoria/concepte | Fixtures esperats; no afirma exactitud amb la funció original particular | Pendent |
| Històric/acumulats | Implementat sobre mesos amb moviments vàlids | Acumulat per tipus/canvi d'any verificat | Pendent |
| Baseline pagaments | Adaptador al baseline consolidat | AppTest amb moviments sintètics; independència del filtre visual | Pendent; no són pagaments confirmats |
| Factures/consums | Càrrega local i resum documental | Importació de CSV i AppTest de la pantalla; candidat explicatiu no es presenta com validat | Pendent |
| Models originals | Cap càlcul actiu identificat a la pestanya | El prototip informa l'estat | Pendent d'aprovació futura |
| Límits/configuració | No migrats | No hi ha persistència | Pendent d'esquema i autorització |

`visavis_v8.py` és monolític i té efectes de lectura/escriptura a nivell de mòdul. El prototip no és substitut de producció ni determina encara la navegació final. Escenaris, autenticació i persistència activa requereixen decisió separada.

## Bloc 7 — migració recognoscible

`app_next` presenta primer les cinc pestanyes originals (Distribució mensual, Vista anual, Històric, Models i Configuració) i després les dues àrees noves Prediccions i Factures i consums. Les mètriques i gràfics anuals/històrics es calculen sobre el DataFrame injectat; els filtres de visualització no alteren la font completa que reben els serveis predictius.

S'han restaurat la taula mensual de límits i tendència de sis punts, filtres dependents de tipus/categoria al detall, mètriques mensuals i anuals, barres per categoria/concepte/servei, matrius mensuals i històriques, i el selector d'orientació del gradient. Els límits es poden ajustar a la sessió actual però no es desen. La pestanya Models continua indicant que la crida original és comentada. La taula de moviments encara omet `Obs` lliure.

La matriu granular i els identificadors estables MON/ANN/HIS/MOD/CFG/NEW/DOM, amb estats funcionals, numèrics i visuals separats, són a `APP_MIGRATION_PLAN.md`. Les fórmules mantenen els signes i l'estructura originals, però el prototip conserva absències com a NA en lloc d'interpretar-les com zero; aquesta diferència queda marcada com a paritat numèrica parcial. La paleta i les dimensions de `plot.generate_plot`, l'exposició d'observacions i la persistència `limits` no es declaren migrades.

Les funcions pures de sèries de període i taules de límit/tendència s'han provat amb fixtures que contenen imports negatius i mesos absents. AppTest valida renderització amb demo sintètica i mode local offline. No hi ha comparació amb dades personals, execució del monòlit o revisió visual del propietari; no es declara paritat global ni disponibilitat de desplegament.
