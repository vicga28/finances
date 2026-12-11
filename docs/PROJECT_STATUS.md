# Estat del projecte

## Full de ruta predictiu del Bloc 6 (2026-12-11)

El Bloc 6 global continua obert. La primera versió operativa de Serveis queda tancada segons DEC-054, amb l'evidència de desenvolupament i la reserva T11.2. El propietari comunica que T11.4 ha completat la primera emissió futura per a 2027. La integració visual requereix coordinació amb el Bloc 7. [Estat del Bloc 6](BLOCK_06_STATUS.md)

1. Infraestructura predictiva comuna amb objectius, dates de disponibilitat, backtesting i traçabilitat reutilitzables.
2. Primera versió operativa de Serveis completada. T11.2 aporta evidència descriptiva de sis mesos i DEC-054 conserva els baselines i la incertesa.
3. Primera versió operativa de Lloguer tancada segons DEC-057, amb l'emissió T20.1 per a 2027 i la comparació retrospectiva T21.1 comunicades pel propietari i revisades externament. Pendent puntuar emissions prospectives i coordinar la integració amb el Bloc 7.
4. Consolidació predictiva de la resta de categories de Fixe.
5. Caracterització i predicció de totes les categories d'Oci. Estudiar recurrència, freqüència i magnitud, estacionalitat, tendències, canvis estructurals, despesa esporàdica o extraordinària i despesa planificada.
6. Predicció d'ingressos.
7. Predicció financera conjunta del balanç, benefici acumulat i capacitat d'estalvi.
8. Incertesa conjunta respectant les dependències de les sèries i el suport temporal comú.
9. Pressupostos, simulació d'escenaris i suport a decisions.

Una predicció estima un resultat futur a partir de l'evidència disponible. Un pressupost fixa un pla o límit i pot incorporar despeses decidides. Un escenari simula què passaria sota hipòtesis explícites. Les transferències internes històriques d'Estalvi mantenen el tractament diferenciat en el càlcul dels fluxos i de la capacitat d'estalvi.

### FIN-B06-T18 — Auditoria i disseny de Lloguer

L'inventari del checkpoint `3ef3a9d` distingeix l'històric operatiu, el prototip `forecast.py`, el modelatge heretat i la infraestructura reutilitzable de Serveis. La proposta defineix la configuració contractual, la projecció per component, l'avaluació i la integració futura amb Fixe. Després de confirmar la font i la semàntica de registre, el primer increment proposat és el calendari d'obligacions conegudes. [Auditoria i tasques següents](LLOGUER_DISSENY_PREDICTIU.md)

### FIN-B06-T19 — Primera projecció de Lloguer

Calendari contractual mensual amb versions per vigència i disponibilitat, conciliació signada, totals parcials explícits i acumulats. La fulla privada `Llibreta_estalvis/obligacions` complementa DATA al mateix document. El motor rep les fonts injectades. El Bloc 7 coordinarà la integració posterior. [Configuració i diagnòstic](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t19--contracte-operatiu)

### FIN-B06-T20 — Candidats per a IBI i assegurança

Candidats d'import i d'ocurrència amb suport explícit per règim, projecció contractual prioritària i avaluació sintètica rolling-origin. El diagnòstic local exporta LL-07–16 en mode estimat. T21.2 i T22 recullen la selecció a partir del desenvolupament comunicat. [Estimacions i protocol](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t20--estimacions-dibi-i-assegurança)

### FIN-B06-T21.2 i T22 — Tancament de Lloguer

Calendari contractual per a hipoteca i reformes, continuïtat de quota per a Comunitat i `ultim_rebut` per a IBI i assegurança. La primera versió conserva punts i procedència, i es proposa avaluar els errors contra emissions originals arxivades. La caracterització d'incertesa és descriptiva. [Selecció, protocol prospectiu i contracte de Fixe](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t212-i-t22--selecció-i-tancament-operatiu)

### Fase següent — Inventari de la resta de Fixe

L'inventari estàtic confirma dues categories amb motor propi, `Lloguer` (hipoteca, reformes, Comunitat, IBI i assegurança de la llar) i `Serveis` (Aigua, Electricitat, Gas i WiFi). `dataframe.py` i `visavis_v8.py` deriven les categories de Fixe dels moviments. `forecast.py` conté una agrupació exploratòria per `Categoria` i `Concepte` i un pivot de categories, amb zeros de farciment de presentació. El codi disponible permet identificar les dues categories anteriors. L'existència i la composició d'altres sèries de Fixe s'han d'obtenir del diagnòstic autoritzat. [Agregació](../dataframe.py) · [Inventari exploratori](../forecast.py)

| Desenvolupament reutilitzable | Aplicació a l'inventari |
|---|---|
| `normalitzacio_moviments.py` i `conciliacio_lloguer.py` | Parseig de dates i imports, signe original i convenció de sortida, diagnòstic de moviments invàlids o potencialment duplicats. La classificació i les regles d'atribució són pròpies de cada categoria. |
| `configuracio_obligacions.py`, `historic_lloguer.py` i `previsio_lloguer.py` | Separació entre R1 del registre i disponibilitat contractual, cicles observats amb procedència, compromisos futurs amb vigència i tractament d'absències i subtotals. Les cadències i cohorts d'IBI i assegurança corresponen als seus components. |
| `previsio_serveis.py` i `avaluacio_lloguer.py` | Claus per origen i mes, inventari de suport, mètriques d'ocurrència i d'import i comparació aparellada sobre objectius i finestres complets. |
| `exportacio_diagnostics.py` i `diagnostic_lloguer.py` | Exportació ZIP local, empremtes, inventari de taules i reducció de camps d'identificació. |

El següent lliurable proposat és un diagnòstic agregat a partir d'un CSV local explícitament autoritzat. Filtreu `Tipus=Fixe` i aparteu les sèries cobertes pels motors de Lloguer i Serveis. Inventarieu per categoria i concepte, amb àlies quan calgui, i conserveu una fila de casos sense etiqueta o amb classificació ambigua. Registreu la cobertura observable i els mesos exclosos, incidències de signe, possibles duplicats i classificacions dubtoses. Deduïu zeros només de mesos complets. Per sèrie, calculeu recomptes de moviments i mesos coberts i actius, distribució agregada dels imports i separacions entre càrrecs. Senyaleu cadències repetides, canvis persistents de fase, freqüència o nivell, i càrrecs irregulars i extraordinaris candidats, amb els mesos i cicles diferents que donen suport a cada senyal. Les marques són indicis per confirmar amb el propietari abans de triar què es pot calendaritzar, estimar o tractar com a escenari.

El resultat es pot conservar com a ZIP privat amb taules agregades d'inventari, cobertura, recurrències i incidències, més manifest d'origen, tall, paràmetres i empremtes. Ometeu dies de cobrament, moviments individuals, textos lliures i referències de comptes. Reviseu l'assignació de cada sèrie abans d'estendre l'abast de Fixe al compositor. Aquesta fase defineix l'inventari descriptiu previ als predictors i conserva l'ordre del full de ruta fins a pressupostos i escenaris.

## FIN-B06-T16 — Via predictiva operativa (2026-12-10)

L'avaluació del bloc 6 prioritza els predictors físics i els baselines econòmics consolidats. Es pot executar localment amb un ZIP conjunt de mètriques i auditories. Els candidats econòmics estricte i ordinari continuen experimentals. T14.8 documenta l'execució reduïda del propietari i la disponibilitat física sota el proxy d'emissió. El propietari ha comunicat l'execució T16.3. La cobertura econòmica explicativa continua pendent. Vegeu `BLOCK_06_STATUS.md` i DEC-049.

## FIN-B06-T14.5 — Cost ordinari i evidència documental (2026-12-10)

El bloc 6 disposa d'un candidat ordinari experimental per a PVPC i gas bimestral. Es diferencien els costos estructurals i recurrents, els ajustos extraordinaris i l'import total encara pendent d'un procediment predictiu. Tempo Happy es conserva com a històric i pot aportar consum físic compatible. El baseline de registre econòmic continua operatiu.

El diagnòstic massiu classifica tot el lot i ofereix un ZIP calculat exclusivament amb el subconjunt de desenvolupament fins al 28/02/2026. El propietari ha de regenerar l'exportació per comprovar cobertura real. La definició d'estats, els criteris as-of i el protocol d'avaluació són a `TECHNICAL_DECISIONS.md`. El procediment local és a `BLOCK_06_STATUS.md`.

## Continuïtat especialitzada (2026-12-08)

El treball actiu es divideix en dues línies independents al mateix repositori: **bloc 6**, infraestructura analítica i models explicatius/predictius (`BLOCK_06_STATUS.md`), i **bloc 7**, arquitectura, migració i interfície (`BLOCK_07_STATUS.md`). Abans de reprendre una línia, llegiu el seu document d'estat; després de cada tasca completada, actualitzeu-lo. Les sessions no comparteixen automàticament `session_state` i no han de modificar en paral·lel fitxers compartits. Els documents específics són la guia de continuïtat d'aquests blocs; el registre històric d'aquest fitxer es conserva.

**Bloc 6:** el candidat d'aigua continua experimental. T16 i T09 reutilitzen el progrés, l'exportació parcial i la represa T15. El propietari ha comunicat els resultats de desenvolupament T16.3, T17.1 i T09.1. T10 exposa les prediccions de Serveis en un servei i en un diagnòstic local, amb el contracte a `SERVEIS_OPERATIUS.md`. Els benchmarks i resultats sintètics de T15 es conserven a `WORK_LOG.md`.

**Bloc 7:** la segona iteració de paritat amb `visavis_v8.py` encara no s'ha executat. La valoració favorable de l'estructura, colors i majoria de gràfics conviu amb mancances funcionals, numèriques i visuals documentades a `BLOCK_07_STATUS.md`; la migració definitiva no està aprovada.

## Blocs 6 i 7 — estat de treball (2026-12-05, actualització)

Els blocs 6 (models explicatius) i 7 (migració de l'aplicació) continuen com a desenvolupament tècnic reversible i **no es declaren completats**. `app_next` manté modes sintètic/local i no és validació amb dades personals ni aprovació de producció. La fase actual implementa la primera passada recognoscible de les pestanyes originals i queda pendent de revisió del propietari.

- **6.1 — parcial:** auditoria estàtica dels parsers, esquemes normalitzats i funcions econòmiques/temporals; la cobertura poblada no s'ha verificat amb factures reals.
- **6.2 — implementada i verificada sintèticament:** `models_explicatius.py` afegeix aptitud física, econòmica i temporal, diagnòstic de cobertura i reconstrucció conservadora de components. La base explicativa reutilitza `construir_consums_df()` quan disposa del contracte físic normalitzat; no modifica els models ni els parsers consolidats.
- **6.3 — parcial:** reconstruccions parcials de components d'electricitat i d'aigua; el gas no disposa d'esquema econòmic estructurat. Cap total parcial es presenta com a total reconstruït.
- **6.4 — candidat provisional:** estimador empíric de cost efectiu per unitat si s'aporten consum previst i factures històriques amb disponibilitat acreditada; no és tarifa contractual ni model seleccionat. Contracte de condicions WiFi preparat sense dates inventades.
- **6.5 — infraestructura inicial:** conversió d'estimacions a mes de càrrec previst sense distribuir factures ni confirmar pagaments.
- **6.6 — primer candidat connectat sintèticament:** rolling-origin d'aigua per components connectat al callback de `backtesting_explicatiu.py`; cada origen torna a filtrar/normalitzar factures i recalcula correspondències només amb els documents i moviments visibles al tall. Només es puntuen totals complets. La validació real i snapshots contemporanis continuen absents.
- **6.6 — correcció focal del calendari (2026-12-05):** l'inici futur es calcula des de la fase mensual inferida, sense desplaçar-la a `data_origen + 1 dia`. Un període que ja ha començat es conserva si encara és en curs; els períodes acabats s'avancen segons la cadència inferida. Factures emeses sense registre observat s'etiqueten com a possibles pendents, mai com a impagaments confirmats. Verificat sintèticament; no s'han repetit diagnòstics amb dades reals.
- **6.7 — diagnòstic compacte:** taules amb identificadors estables EXP-01–EXP-15, configuració completa de backtest i export Markdown local. El rang d'orígens és juliol de 2023–febrer de 2026 (32 mesos), seleccionat complet per defecte; es mantenen selectors per retard 0/1 i horitzó. Els imports documentals futurs es mostren com estimacions, sense error contra factures futures quan no hi ha una correspondència documental/outcome fiable.
- **Resultats reals de referència aportats pel propietari:** 112 documents (27 Aigua, 54 Electricitat, 31 Gas), disponibilitat acreditada 0/112 i aproximada per emissió 99/112; reconstrucció completa d'aigua 23/27 i parcial 4/27; electricitat/gas sense components suficients. No s'han recalculat aquests diagnòstics després de la correcció sintètica del calendari.
- **7.1–7.3 — auditoria i proposta documentades:** `visavis_v8.py` té lectures i una actualització de fulls durant l'execució; no s'ha executat ni modificat.
- **7.4 — prototip separat ampliat:** `app_next/` obre Demo sintètica o CSV local injectable; la font, fingerprint, esquema i període observat es mostren. Sense fallback al demo quan falta el CSV local; no és substitut aprovat.
- **7.5–7.7 — primera passada de migració implementada:** les cinc pestanyes originals ara tenen estructura i funcionalitats recognoscibles a `app_next`; la matriu granular separa paritat funcional, numèrica i visual. Persistència de límits, observacions lliures, zero-fill i estil exacte continuen pendents.

Validació Codex: proves focals i una suite transversal explícita registrades al WORK_LOG; AppTest només amb dades sintètiques. No s'han consultat Sheets/Drive, secrets ni dades reals, ni executat l'aplicació original.

**Actualitzat:** 2026-12-10
**Branca de referència:** `feature/forecasting`
**Base anterior de continuïtat:** `8685f30` — referència de FIN-B06-T15. **Checkpoint de codi T15:** `e94cbbb` (local; sense push).

## Objectiu

Aplicació personal de finances amb una interfície Streamlit per consultar ingressos i despeses, lectura i normalització de factures, integració amb Google Sheets i Google Drive i desenvolupament de prediccions. L'objectiu prioritari de la línia econòmica és predir els imports que sortiran efectivament del compte bancari cada mes. El model de costos atribuïts als períodes de consum es conserva com a perspectiva complementària.

El propietari ha identificat `visavis_v8.py` com la versió principal de la visualització. Les versions `visavis.py` i `visavis_v2.py`–`visavis_v7.py` són versions anteriors; no s'han de tractar automàticament com a fonts equivalents.

## Estat actual

Les fases **1, 1.5, 2, 3, 4.1, 5.1, 5.2 i 5.3** estan completades funcionalment. El propietari ha validat a Streamlit la caracterització individual, conjunta i acumulada dels marges; els 165 tests reportats anteriorment continuen sent la validació automatitzada. La incertesa és descriptiva dels errors històrics: no ha demostrat cobertura futura fiable i no constitueix garantia ni pressupost prudent validat. Resultats i limitacions a `WORK_LOG.md`.

| Bloc | Estat | Evidència i límits |
|---|---|---|
| Dashboard financer actual | Implementat; el propietari indica que funciona | `visavis_v8.py` mostra les finances actuals amb dades de Google Sheets. No és encara la futura interfície de prediccions i escenaris. No s'ha revalidat la interfície en aquesta tasca. |
| Lectura de factures | Hi ha suport de codi per Agbar/Aigües de Barcelona, Endesa i Naturgy | `invoice_reader.py` localitza PDFs compatibles, n'extreu text i metadades i marca possibles duplicats per hash. Alguns comentaris i missatges de `process_invoice_files()` encara esmenten només Gas/Naturgy i Electricitat/Endesa. Els PDFs sense text seleccionable queden per revisar; no s'aplica OCR automàticament. El codi no acredita una validació recent del flux complet contra Drive. |
| Base documental d'esdeveniments | Fase 1 completada | `construir_esdeveniments_factura_df()` produeix una fila per document i conserva l'import íntegre. Manté separats els camps d'identificació, classificació, dates i exclusió de duplicats; els duplicats exclosos continuen representats. Commit `534fde5f4a3036d55a0122e260890f309c2a36f1`. |
| Diagnòstic funcional d'esdeveniments | Fase 1.5 completada | `diagnosticar_esdeveniments_factura_df()` genera resums, cobertura, incidències i reconciliació individual sense correspondències ambigües. `test_invoice_reader.py` reutilitza les factures ja carregades per la pantalla. La validació reportada pel propietari no és una conciliació amb moviments bancaris. Commit `4ecc19865040c59c6c65be4576c0319a9a2e146d`. |
| Conciliació documental i selecció conservadora | Fase 2 tancada i consolidada | La conciliació proposa i selecciona parelles plausibles amb correccions manuals traçables. El propietari dona per tancada la fase amb 102/110 documents no duplicats seleccionats i cobertura prioritària 80/83 (96,4%). No s'ha verificat cada parella amb extractes bancaris. Els quatre totals AE de Naturgy s'han corregit amb l'etiqueta `IMPORTE TOTAL`; el seu sentit econòmic no està acreditat. Commits de codi i documentació `2be3d4840821db549d05e3a3c7c23c39f346bea6` i `a1207188bd14087ae671ff74fda5d2ceef761cf4`. |
| Històric mensual de pagaments | Fase 3 completada i validada funcionalment | `historic_pagaments.py` conserva el nivell individual, aplica les correccions manuals existents i construeix sèries per servei. El propietari ha validat els 58 mesos complets (18 de transició, 40 prioritaris), les correccions i els resums; totals de mesos observats i complets queden separats. La data de registre no acredita un pagament bancari. |
| Predicció mensual de pagaments | Fase 4.1 completada i validada funcionalment; baseline fixat | `prediccio_pagaments.py` separa ocurrència, import condicional, import ponderat i calendari probable. Baseline per comparacions futures: Aigua bimestral inferida + mediana 6 pagaments; Electricitat mensual + mediana 3; Gas bimestral inferida + mediana 3; WiFi mensual + últim pagament vàlid. Són referències de desenvolupament, no guanyadors òptims ni selecció de producció. |
| Backtesting de pagaments | Fases 5.1 i 5.2 completades funcionalment | `backtesting_pagaments.py` implementa rolling-origin, diagnòstics compactes, comparació aparellada i validació reservada mensual/fixa. El propietari ha validat les pantalles amb dades reals. La reserva és maig–octubre de 2026, sis mesos, petita i no completament cega; no avalua de manera independent un horitzó anual. Les dates de DATA no acrediten càrrecs bancaris. |
| Incertesa de pagaments | Fase 5.3 completada funcionalment | `incertesa_pagaments.py` calibra marges empírics globals/recents per servei, lead, retard i representació, i marges conjunts i acumulats. El propietari ha validat les taules mensuals individuals i conjuntes, les acumulades reservades i la previsió actual. Els resultats són descriptius; no acrediten cobertura futura fiable ni un pressupost prudent validat. |
| Normalització | Implementada i coberta per proves | `normalitzacio.py` normalitza factures, consums, lectures, històric mensual, dades econòmiques i esdeveniments documentals. Hi ha tractament de duplicats, exclusions i regularitzacions. |
| Històric de consums | Implementat, amb diagnòstics temporals | La cobertura i els solapaments es calculen per companyia, servei, unitat i mes. El consum atribuït conserva la suma de les factures; els solapaments invaliden el mes per a modelatge i resums estacionals. |
| Predicció de consums | Implementada com a base experimental, no validada com a producte operatiu | `prediccio_consum.py` ofereix referència recent i estacional, previsió segons disponibilitat temporal i backtesting. Les proves automatitzades reportades no substitueixen l'avaluació predictiva amb dades representatives i períodes futurs. |
| Predicció econòmica per període de consum | En desenvolupament; perspectiva complementària | `prediccio_economia.py` conté bases i backtesting d'import total, components d'Agbar i consum elèctric P1/P2/P3 d'Endesa. Aquests models no substitueixen la predicció prioritària de sortides mensuals registrades ni acrediten pagaments bancaris. |
| Pantalles d'auditoria i predicció | Eines tècniques separades | `test_invoice_reader.py` i `test_forecast_*.py` inicialitzen Streamlit i serveixen per a diagnòstic, validació i experimentació. No són el producte final de prediccions i escenaris ni funcionalitats integrades a `visavis_v8.py`; tampoc no són automàticament tests pytest. |
| Documentació de continuïtat | En manteniment | Els quatre documents de continuïtat s'actualitzen amb les fases tancades i les decisions vigents. `README.md` encara descriu una versió anterior del lector i no és una guia completa de l'estat actual. |

## Arquitectura i flux de dades

```text
Google Sheets (DATA), després d'una acció explícita de lectura
  -> normalitzacio_moviments.preparar_moviments_economics()
  -> conciliacio_economica.aplicar_correccions_manuals_moviments()
  -> historic_pagaments.construir_historic_pagaments()
       -> moviments individuals amb dates originals/corregides i traçabilitat
       -> històric mensual per servei i període
       -> resum, completesa, qualitat i incidències
  -> prediccio_pagaments.predecir_pagaments()
  -> diagnostic_moviments.py (històric i models; reutilitza la còpia local a session_state)
  -> backtesting_pagaments.py (rolling-origin i validació reservada)
  -> diagnostic_backtesting_pagaments.py (lectura i execució explícites; mateixa còpia local)

Flux actual orquestrat per pantalles Streamlit de diagnòstic
  Google Drive (PDFs)
    -> invoice_reader.process_invoice_files()
    -> DataFrame de factures retornat a la pantalla
    -> construir_esdeveniments_factura_df() -> una fila per document
    -> diagnosticar_esdeveniments_factura_df() -> resums i control documental
    -> normalitzacio.construir_taules_normalitzades()
         -> factures_norm_df
         -> consums_df -> historic_consum_df
         -> lectures_df
         -> economia_df
    -> prediccio_consum.py / prediccio_economia.py
    -> taules i diagnòstics de les pantalles

No hi ha una dependència directa entre invoice_reader.py i normalitzacio.py:
les pantalles actuals passen les dades d'un mòdul a l'altre. El diagnòstic
documental reutilitza les factures ja carregades per la pantalla; no concilia
moviments bancaris. Una arquitectura integrada de producció és una evolució
futura, encara no descrita com a flux implementat.

Google Sheets (DATA)
  -> auth.py / dataframe.py
  -> visavis_v8.py -> taules i gràfics amb plot.py / style.py
```

`dataframe.py` conté funcions que poden escriure i netejar fulls de Google Sheets. `visavis_v8.py` invoca l'actualització de dades emmagatzemades a Sheets durant l'execució. Les pantalles de factures llegeixen Drive quan s'activa el botó d'actualització. No s'han d'executar com si fossin proves aïllades sense tenir en compte aquests efectes externs.

### Responsabilitats principals

- `visavis_v8.py`: dashboard financer actual segons el propietari. La seva pestanya «Models» no constitueix la futura interfície de prediccions i escenaris.
- `invoice_reader.py`: inventari de PDFs per a Agbar/Aigües de Barcelona, Endesa i Naturgy, descàrrega en memòria, extracció de text i parseig; també inclou funcions d'auditoria i preparació de dades. El flux complet no s'ha revalidat recentment contra Drive.
- `normalitzacio.py`: contracte de normalització i construcció de taules derivades. Les pantalles actuals li passen les factures llegides; no importa directament `invoice_reader.py`.
- `prediccio_consum.py`: sèrie mensual per companyia + servei + unitat, models de referència i backtesting.
- `prediccio_economia.py`: històric econòmic, conciliacions, components específics d'Agbar, períodes P1/P2/P3 d'Endesa i prediccions d'imports.
- `auth.py`, `dataframe.py`, `forecast.py`: autenticació i fluxos de Google Sheets. Alguns camins escriuen a fulls; cal revisar-los abans d'executar-los.
- `models.py`: conté rutines amb `TimeSeriesSplit` i XGBoost. No s'ha verificat que la pantalla principal actual les utilitzi; tractar-les com a codi exploratori/antic fins a confirmar-ne l'ús.

## Full de ruta prioritzat

Les fases 1, 1.5, 2, 3, 4.1, 5.1, 5.2 i 5.3 estan completes funcionalment segons l'abast validat. La fase 6.1 d'auditoria focalitzada s'ha fet estàticament. Els blocs 6 i 7 continuen com a desenvolupament reversible de capes explicatives i de `app_next`, que és una alternativa offline; la primera passada de migració fidel de les cinc pestanyes originals està implementada i resta pendent de revisió funcional/visual del propietari. La integració a `visavis_v8.py` no forma part d'aquest canvi.

L'objectiu prioritari és anticipar els imports que sortiran efectivament del compte bancari cada mes. L'atribució de costos als períodes de consum i les prediccions de consums existents continuen com a perspectives complementàries; no s'han de confondre amb càrrecs o pagaments confirmats. La conciliació factura-moviment és complementària i no condiciona necessàriament l'ús dels moviments en els models predictius.

La política acordada declara complet el registre mensual des de gener de 2022 fins al segon mes anterior a la referència: amb referència 04/12/2026 són 58 mesos, 18 de transició (01/2022–06/2023) i 40 prioritaris (07/2023–10/2026). Novembre de 2026 és provisional i desembre parcial. En mesos complets sense moviments, el total registrat i les ocurrències són zero. Aquesta declaració prové del propietari; no és una verificació amb extractes. Completesa del registre, representativitat de la mostra i aptitud predictiva són dimensions separades. Els criteris d'ocupació dels models de consum existents no canvien.

En els 40 mesos prioritaris complets validats pel propietari, les sortides són: Aigua 858,30 € (20 mesos amb pagament i 20 sense), Electricitat 1.699,37 € (40/40 amb pagament; octubre de 2026 suma 119,15 € en dos moviments), Gas 438,78 € (19 mesos amb pagament i 21 sense) i WiFi 651,77 € (39 mesos amb pagament i 1 sense). Els ingressos associats al Gas, 153,62 € en aquest període, continuen separats. Els imports acumulats reportats per Aigua, Gas i Electricitat són 3.781,20 € i els ingressos totals associats a Gas 204,69 €; són totals d'abast general, no s'han d'igualar als totals de la finestra prioritària. Aigua presenta pagaments en mesos senars i Gas principalment en mesos parells; WiFi baixa gradualment fins a 7 € i es manté aquest nivell set mesos. Són estadístiques descriptives, no una validació predictiva.

La validació reservada reportada pel propietari cobreix maig–octubre de 2026: 100% de cobertura dels quatre serveis i sis mesos per configuració; ocurrència correcta en 23/24 casos amb cada retard i un fals positiu de Gas a l'octubre. La despesa real agregada fou 509,98 €. Amb origen fix i retard zero, la previsió acumulada de sis mesos fou 441,75 € (−68,23 €, −13,38%); l'electricitat concentra la major part de l'error. Les mètriques detallades i les altres variants són al registre de treball. És una mostra curta i no completament cega; no verifica pagaments bancaris ni permet validació anual independent.

Les pantalles `test_*.py` continuen sent eines de QA, no la interfície final. La futura integració a `visavis_v8.py` correspon a la fase 6. La revisió general de `README.md` resta fora d'aquestes fases i requereix una tasca autoritzada.

## Proper pas recomanat

Revisió funcional i visual del prototip `app_next` amb dades sintètiques o un export local triat explícitament pel propietari. La matriu `docs/APP_MIGRATION_PLAN.md` identifica individualment els elements migrats, els estats de paritat funcional/numèrica/visual i els pendents. Les diferències principals són el tractament dels períodes absents (NA, sense zero-fill), persistència externa dels límits, observacions lliures i estil exacte dels gràfics.

Els blocs 6 i 7 continuen sent desenvolupament tècnic reversible. El candidat explicatiu d'aigua i el backtest no s'han validat amb dades reals ni estan aprovats per a producció. Les apps Streamlit independents no comparteixen `session_state`; una validació amb exports reals requereix càrrega local explícita de cada font. No atribuir errors a tarifes/consum ni correspondències de caixa sense evidència.

## Bloc 6 — primera iteració econòmica d'electricitat i gas (2026-12-05)

El candidat d'aigua es manté experimental. La referència operativa continua sent la periodicitat bimestral amb mediana dels últims sis pagaments. El període setembre–novembre pot estimar el consum de setembre amb l'històric anterior a l'origen; si falta mostra apta, l'import continua absent. Una factura amb data probable de registre passada no es trasllada a un mes futur. Una factura sense data de registre estimable continua sent una incertesa explícita.

S'han afegit `components_economics.py`, extractor lateral conservador, i `diagnostic_components_economics.py`, pantalla local per a PDFs seleccionats manualment. L'extractor separa totals, imports de components, subcomponents, preus unitaris, quantitats i factors de conversió; conserva valors, etiquetes i pàgina i evita sumar total/agregat amb subcomponents. Les etiquetes i plantilles no s'han validat encara contra factures reals. No hi ha candidat complet seleccionat per electricitat o gas.

EXP-12 prioritza la cobertura absent del primer lead, els casos aparellats i els orígens recents; EXP-14 prioritza els primers períodes dels orígens recents i ofereix exportació completa; EXP-16 resumeix disponibilitat per servei, lead, cadència i motiu. EXP-15 conserva recomptes configurats, potencials, elegibles, disponibles i aparellats. Els outcomes només descriuen retrospectivament cobertura i error; no determinen aptitud d'entrenament.

## Bloc 6 — Calendari documentals i auditoria de components (2026-12-05)

La correcció del calendari evita saltar una cadència completa quan la fase inferida cau dins l'últim dia inclusiu conegut: el període nou comença l'endemà, sense solapament. La inferència usa una mostra documental temporalment elegible separada de la mostra físicament apta per entrenar consum; els duplicats exclosos, les regularitzacions i els documents futurs continuen fora d'aquesta mostra. El diagnòstic de backtesting torna a tenir per defecte els 12 leads, el retard continua seleccionable i es conserven els 32 orígens de desenvolupament.

La regressió sintètica reprodueix una factura bimestral que acaba a l'origen de fase i confirma la predicció al lead 1. No s'han recalculat mètriques reals: els valors de novembre de 2025 i les mètriques compartides pel propietari continuen sent evidència reportada pel propietari.

EXP-06 separa la cobertura de `data_carrec_prevista` de la presència de `data_carrec` extreta, sense qualificar aquesta última com a pagament real. EXP-12 mostra errors i valors real/baseline/candidat en la mateixa taula. EXP-15 declara separadament orígens configurats, elegibles temporalment, disponibles i aparellats.

L'auditoria estàtica dels parsers d'Endesa i Naturgy confirma que s'extreuen imports totals, consums i estructures de lectures; no hi ha una descomposició monetària completa dels components d'energia, potència, impostos, peatges i altres conceptes. Es proposa un parser additiu lateral amb camps monetaris, procedència, unitat/base i evidència de text localitzada, provat amb fixtures sintètiques i després amb una mostra real revisada pel propietari. No s'han modificat els parsers consolidats ni s'ha llegit cap PDF real.

## Bloc 6 — activació sintètica i validació del flux T06/T07/T08 (2026-12-09)

S'han corregit dos punts d'integració as-of: la mostra física conserva `duplicat_exclos` i `consum_valid`, i l'enriquiment documental unívoc porta fins al provider `data_carrec` i la procedència. Les fixtures positives completes de Tempo Happy, PVPC i Gas bimestral passen per la integració rolling-origin, inclouen components/bases fiscals i un outcome posterior aparellat, sense fallback ni mutació de les fonts. Es mantenen les regles de no-fuita, no parcials mensuals i no confirmació de pagaments.

El propietari comunica que la primera experimentació real de quatre escenaris va obtenir zero prediccions explicatives pures avaluades i que totes les prediccions del candidat efectivament avaluades eren fallback del baseline. Aquesta és evidència externa comunicada, no verificada per Codex; no permet afirmar millora, pitjor rendiment ni selecció de model. L'enllaç físic reportat és 38/54 per Electricitat i 7/30 per Gas, i la disponibilitat acreditada 0/112; les dades reals s'han de tornar a revisar a EXP-22/23 després de la correcció. El baseline de pagaments continua sent la referència operativa i el candidat d'aigua resta experimental/congelat.

Codex ha executat la suite analítica explícita de 18 mòduls: **316 passed, 2 warnings** (AnyIO/pytest i PyMuPDF), incloent-hi les regressions noves. No s'ha executat Streamlit, backtesting real ni cap lectura de PDFs, DATA, Drive, Sheets o secrets. Les aplicacions Streamlit separades necessiten tenir les fonts locals disponibles a la mateixa sessió; es pot reutilitzar els fitxers ja exportats i executar conjuntament `acreditada/emissió aproximada × R0/R1` sense repetir ingesta ni aportar PDFs nous.

## Recuperació de FIN-B06-T08 (2026-12-09)

`integracio_models_explicatius.py` s'ha restaurat des del blob Git no referenciat `53a5ef54b5ec9047370822bb5e2351b805d3a816` i s'hi ha reincorporat la correcció històrica de dtypes recuperada de la sessió Codex. La suite analítica explícita de 18 mòduls ha passat: **324 passed, 2 warnings**. La recuperació no reaplica els pedaços de contracte econòmic de la tasca interrompuda; el provider recuperat pot no emplenar tots els camps EXP-22 afegits durant aquella tasca. No s'ha executat backtesting real ni accedit a dades externes. Detalls i còpies: `docs/RECOVERY_LOG.md` i el manifest fora del checkout.

## Checkpoints i continuïtat (2026-12-09)

S'han creat quatre checkpoints locals a `feature/forecasting`: `b6d682c` (Bloc 6 i recuperació), `c2a62b4` (Bloc 7), `ccf55d0` (documentació compartida) i `499a419` (export local del diagnòstic de moviments). No s'han enviat al remot. `AGENTS.md` i `docs/HANDOFF.md` defineixen les instruccions per reprendre el projecte. Els checkpoints protegeixen el treball; no tanquen blocs ni equivalen a aprovació funcional.

## FIN-B06-T15 — completada dins l'abast acordat (2026-12-10)

T15/T15.6 queda tancada amb benchmarks sintètics current/legacy H1/H3/H6/H12, perfilat i validació manual de 17 proves (propietari: 7 proves d'execució/checkpoint i 10 de components; 1 warning AnyIO). Vegeu `BLOCK_06_STATUS.md`, `TECHNICAL_DECISIONS.md` i `WORK_LOG.md`. El rendiment real complet continua sense acreditar; cancel·lació és cooperativa entre orígens, Streamlit continua síncron sense cancel·lació interactiva, no hi ha paral·lelització i la comparació entre ordinadors és opcional pendent. Següent actuació: regeneració controlada de MAS-09 amb esquema actual i experimentació real reduïda.
