# Historial de treball

Les dates i hashes següents provenen de l'historial Git local. Els resultats de proves marcats com a **reportats pel propietari** no s'han tornat a executar durant aquesta actualització documental.

## 2026-11-30 — P1/P2/P3 d'Endesa i models descompostos d'Agbar

- `316c9a7efaf8ed9fbf8a9964b110def3df538833` — `prediccio_economia.py`: backtesting descompost del subministrament d'Agbar.
- `4dc5044e04d9a1c19df7f07d95ed8feaf6dce914` — `test_forecast_imports.py`: pantalla/diagnòstic per comparar quota i consum d'Agbar.
- `3090c8a09e04aa68039aff40bb6dfddf2274896e` — `test_prediccio_economia.py`: proves del model descompost d'Agbar.
- `82c724727a887715cc3bda681e872ab5c1959438` — `test_forecast_imports.py`: auditoria de factures d'Endesa.
- `f69f30fa253577dbd5ea920432d65dacca98aaf0` — `prediccio_economia.py`: base d'històric i cobertura P1/P2/P3.
- `63b4f2b98e81975e8bda6317761dc9ba150a143b` — `test_forecast_imports.py`: visualització de cobertura tarifària i consum mensual.
- `b5a923f82e083812d721b851a53e0244f8c0c0f8` — `test_prediccio_economia.py`: proves d'assignació mensual i exclusions P1/P2/P3.
- `23652df4a15280c3605b3d9e91e5ddfa8792f205` — `prediccio_economia.py`: ajust de tolerància de conciliació P1/P2/P3.

## 2026-12-02 — Granularitat de servei, cobertura i eines de diagnòstic

- `38dcd3333ea214895c62a51cc3477d08ce4aaae4` — `normalitzacio.py`, `prediccio_consum.py` i proves: cobertura temporal, solapaments i separació per servei/unitat.
- `206501d8da385984c175f9ef279f6f497b941e65` — `test_forecast_consum.py`, `test_invoice_reader.py`: servei visible als diagnòstics de Streamlit i agregacions etiquetades.
- `de495fa139a57a0876e32d1a5b472def62a59c8b` — `test_prediccio_economia.py`: alineació per mes en una prova de backtesting d'Agbar.

## 2026-12-03 — Mètriques de backtesting i validació estacional

- `cd43e7e22267d6c44fe51946188b7e598c30b3ea` — `normalitzacio.py`, `prediccio_consum.py`, `test_prediccio_consum.py`: exclusió estacional de mesos solapats, mètriques individuals/aparellades, filtres de finitud i RMSE estable.
- **Publicació:** el propietari va confirmar el push a `origin/feature/forecasting`; la branca local i remota van quedar sincronitzades (`0 0`) i l'arbre estava net en aquell moment.
- **Proves:** el propietari informa que les proves de normalització i predicció de consums van donar 28 passades i un avís de pytest/AnyIO no relacionat amb el codi. No es va reproduir l'execució durant la documentació.

## Informació de validació anterior

En converses anteriors es van reportar 43 i després 45 proves superades en fases de validació i integració. No hi ha una data verificable ni una única comanda associada a aquests totals; no s'han de presentar com a resultat de la versió actual sense tornar a executar les suites corresponents.

## Actualització d'aquesta documentació

- **Data:** 2026-12-03.
- **Fitxers:** `docs/PROJECT_STATUS.md`, `docs/TECHNICAL_DECISIONS.md`, `docs/WORK_LOG.md`, `docs/CODEX_WORKFLOW.md`.
- **Canvis de codi:** cap.
- **Proves:** no executades; és una tasca documental i l'últim resultat de 28 proves és reportat pel propietari.
- **Estat Git:** els documents nous resten al directori de treball fins que el propietari decideixi si vol incorporar-los.

## 2026-12-03 — Auditoria de coherència documental

- Es van contrastar els quatre documents amb el codi, els tests i l'historial Git local.
- Es van precisar el suport de codi d'Agbar, l'orquestració actual per les pantalles de diagnòstic, els objectius futurs d'escenaris i els criteris P1/P2/P3 de dues fases diferents.
- El hash `206501d8da385984c175f9ef279f6f497b941e65` i les atribucions de fitxers es van confirmar amb Git; els hashes anteriors no s'han alterat.
- **Canvis de codi:** cap. **Proves:** no executades; l'abast era documental.

## 2026-12-04 — Fases 1 i 1.5: base documental d'esdeveniments de factura

- `534fde5f4a3036d55a0122e260890f309c2a36f1` — `Add normalized invoice event records`.
- `4ecc19865040c59c6c65be4576c0319a9a2e146d` — `Add invoice event reconciliation diagnostics`.
- **Resultats de proves reportats pel propietari:** 34 de `test_prediccio_economia.py`, 11 de `test_invoice_classification.py`, 13 de `test_normalitzacio_historic_consum.py` i 15 de `test_prediccio_consum.py`; total **73 passades** i dos warnings coneguts, d'AnyIO i de la importació antiga de PyMuPDF. Codex no va executar aquestes suites completes.
- **Proves executades per Codex:** les quatre proves noves de diagnòstic de `test_prediccio_economia.py` van passar després de corregir errors detectats; no es va executar la suite completa en aquesta validació iterativa.
- **Validació funcional reportada pel propietari:** 112 documents originals i 112 esdeveniments: 27 Agbar, 54 Endesa i 31 Naturgy. Es van obtenir 112 correspondències individuals document-esdeveniment i cap cas no reconciliable. Això valida l'alineació documental interna, no una correspondència amb pagaments bancaris.
- **Imports reportats:** import documental brut 3.799,21 euros; import documental associat a duplicats exclosos 69,61 euros; import no exclòs 3.729,60 euros; diferència monetària 0 euros. No es registra ni s'infereix el nombre de documents exclosos. Els totals són imports documentals, no pagaments confirmats.
- **Qualitat reportada:** 112 imports vàlids, cap import absent ni invàlid, tant a l'entrada com als esdeveniments. Cobertura completa d'identificadors, número de factura, hash, emissió i període. Hi havia 51 dates de càrrec previst amb procedència acreditada; no es va acreditar cap data de disponibilitat ni de pagament real.
- **Classificació i incidències reportades:** 27 documents ordinaris identificats, 11 regularitzacions identificades i 74 no identificats. No es van reportar incidències estructurals ni mancances obligatòries. Les classificacions no identificades i les dates opcionals absents són limitacions, no motius automàtics d'exclusió.
- **Límits de la validació:** no es va verificar correspondència amb pagaments bancaris reals ni la completesa del registre bancari. L'absència d'una factura no s'ha d'interpretar com a import zero.
- **Canvis de codi:** cap en aquesta entrada; les fases 1 i 1.5 corresponen als dos commits indicats. **Proves en aquesta actualització documental:** no executades.

## 2026-12-04 — Tancament funcional de fase 2 i base inicial de fase 3

- **Fase 2, validació reportada pel propietari:** 102 proves passades i dues advertències conegudes. Sobre 112 documents originals (110 no duplicats), es van seleccionar 102 correspondències plausibles (92,7% global); cobertura prioritària 80/83 (96,4%): Aigua 21/21, Electricitat 41/41 i Gas 18/21. No s'han verificat aquestes parelles individualment amb extractes bancaris.
- **Naturgy:** es van corregir quatre totals abans atribuïts erròniament a `TOTAL IVA`, a favor de l'etiqueta documental `IMPORTE TOTAL`: 29,63; 39,45; 31,86 i 82,31 euros. Increment documental total: 23,96 euros. El sentit econòmic dels quatre AE continua desconegut; les coincidències de magnitud amb ingressos no són conciliacions ni pagaments confirmats. La procedència dels 31 documents és 27 `Total a pagar` i 4 `IMPORTE TOTAL`. No s'afirma una comparació individual abans/després dels imports de les 27 factures ordinàries.
- **Historial Git de fase 2:** els commits existents inclouen `a878960322fa7bd4d80accd931c10c7493308dd3` (normalització/diagnòstic de moviments), `d89b0e5160e0f11d9ebbdbdf7b2f55c2e29ba8b0` (candidats de conciliació) i `00e7fcef2d4ad6af80b986a21f0e066fd60a63e5` (selecció conservadora). El seguiment Naturgy validat ha quedat als canvis locals perquè la petició de crear el commit `Fix Naturgy invoice total extraction and provenance` va ser bloquejada per permisos d'escriptura del sandbox i rebutjada pel revisor automàtic; no es va alterar l'índex ni l'historial. El commit documental de tancament també resta pendent.
- **Fase 3, política del propietari:** registre complet des de gener de 2022. A 04/12/2026, 58 mesos complets (18 de transició, 40 prioritaris), novembre provisional i desembre parcial. En mesos complets sense moviments per servei, absència = zero registrat i zero ocurrències. Completesa és diferent de representativitat/aptitud predictiva; no canvia els filtres dels models de consum. Aquesta completesa és declarada, no verificada amb extractes, i no acredita quan s'introduí cada fila.
- **Implementació inicial Codex:** `historic_pagaments.py` reutilitza la normalització i les correccions manuals existents; conserva moviments individuals, dates originals/corregides/efectives i traçabilitat; agrega sortides, entrades, net, ocurrència, completesa i aptitud separades. `diagnostic_moviments.py` mostra l'històric a partir de la còpia ja carregada a `session_state`; no afegeix cap lectura automàtica ni escriptura a Sheets. `test_historic_pagaments.py` inclou 11 regressions.
- **Proves executades per Codex:** 11 proves específiques de `test_historic_pagaments.py` passades. La suite transversal amb els sis fitxers habituals i la nova suite: **113 passed, 2 warnings** (AnyIO i importació antiga de PyMuPDF). Els primers intents específics van trobar i permetre corregir incidències de dates corregides, qualitat i reconeixement de regularitzacions; el resultat final específic és el d'11 passades.
- **Validació de dades reals de fase 3:** no completada. La lectura només-lectura de DATA, mitjançant `auth.load_data()`, va expirar en la petició OAuth a `oauth2.googleapis.com` (read timeout de 120 s) abans de retornar el DataFrame. No s'han calculat ni simulat resums reals per servei; cal tornar a prémer «Llegir moviments de DATA» i revisar la secció de l'històric a `diagnostic_moviments.py` quan la connexió estigui disponible.
- **Documentació i estat de treball:** s'han actualitzat `PROJECT_STATUS.md`, `TECHNICAL_DECISIONS.md` i aquest registre; `CODEX_WORKFLOW.md` ja recollia el flux de validació i no ha requerit canvis. A la finalització d'aquesta tasca, els canvis de fase 2, fase 3 i documentació resten sense commit. No s'han fet push, merge, rebase ni altres operacions Git d'escriptura; l'intent de `git add` no va superar la denegació del sandbox.

## 2026-12-04 — Validació real reportada de fase 3 i inici de fase 4.1

- **Actualització posterior de l'historial Git:** els commits pendents de fase 2 i documentació s'han incorporat després d'aquell estat local: `2be3d4840821db549d05e3a3c7c23c39f346bea6` (`Fix Naturgy invoice total extraction and provenance`) i `a1207188bd14087ae671ff74fda5d2ceef761cf4` (`Document economic reconciliation and invoice validation`). No s'han creat de nou en aquesta tasca.
- **Validació de fase 3 reportada pel propietari:** 113 proves superades; data de referència 04/12/2026; 58 mesos complets per servei (18 de transició, 40 prioritaris), novembre provisional i desembre parcial. Les correccions manuals es reflecteixen. Sortides acumulades reportades d'Aigua, Gas i Electricitat: 3.781,20 euros; ingressos totals associats a Gas: 204,69 euros.
- **Estadístiques dels 40 mesos prioritaris complets, reportades pel propietari:** Aigua, 20 mesos amb pagament i 20 sense, 858,30 euros, periodicitat en mesos senars i mitjana 42,915 euros en mesos amb pagament (mediana dels sis últims 45,485 euros). Electricitat, 40 mesos amb pagament, 1.699,37 euros, mitjana mensual 42,48425 euros, mediana dels sis últims 35,33 euros; l'octubre de 2026 suma 119,15 euros en dos moviments. Gas, 19 mesos amb pagament i 21 sense, 438,78 euros de sortides i 153,62 euros d'ingressos, pagaments principalment en mesos parells, sense pagament a l'octubre i amb un moviment provisional al novembre; mediana dels sis últims mesos complets amb pagament 18,13 euros. WiFi, 39 mesos amb pagament i un sense, 651,77 euros; nivells habituals 22,90, 17,90, 10 i 7 euros, aquest darrer durant abril–octubre de 2026.
- **Semàntica del resum:** la revisió va requerir separar amb noms explícits els totals de tots els mesos observats dels totals exclusius dels mesos complets. La taula per servei/període ara exposa les dues bases; els mesos provisionals/parcials romanen fora dels estadístics de mesos complets. Els resultats descrits són agregats registrats, no imports bancaris verificats.
- **Canvis locals de fase 3:** s'han afegit totals dels mesos complets i etiquetes explícites al diagnòstic, amb una regressió d'11 proves. La lectura posterior de Google Sheets per predir en aquesta tasca ha tornat a fallar abans de retornar dades (`google.auth.exceptions.TransportError` durant OAuth); no s'han generat ni simulat prediccions reals amb aquestes estadístiques agregades.
- **Proves de fase 4.1 executades per Codex fins aquí:** 15 proves específiques de `test_prediccio_pagaments.py` passades. La suite transversal completa pendent d'executar després de l'estabilització dels models.
- **Estat Git:** `feature/forecasting` continua quatre commits per davant d'`origin/feature/forecasting`. La consolidació de fase 3 s'ha intentat amb els tres fitxers autoritzats, però `git add` ha tornat a ser denegat per no poder crear `.git/index.lock`; d'acord amb la instrucció, no s'ha intentat eludir el bloqueig. El commit separat de la documentació actualitzada de fase 3 també resta pendent. Els fitxers de fase 4 no s'han staged ni commitat.

## 2026-12-04 — Implementació inicial de fase 4.1

- **Models:** `prediccio_pagaments.py` reutilitza l'històric mensual i genera referències per servei separant probabilitat d'ocurrència, import condicionat, import esperat i valor modal del calendari. Predetermina la finestra prioritària, permet incloure la transició, usa només mesos complets segons la data de referència i conserva mesos provisionals/parcials fora de l'entrenament. Els ingressos no es prediuen.
- **Diagnòstic:** `diagnostic_moviments.py` mostra l'històric i les taules de models/prediccions, amb filtres pels quatre serveis, models d'ocurrència i d'import. Els resums separen imports de tots els mesos observats dels totals exclusius dels mesos complets. No s'ha executat Streamlit.
- **Proves executades per Codex:** els tests específics de fase 3 i 4.1: **26 passed, 1 warning** (AnyIO). Suite transversal completa: **128 passed, 2 warnings** (AnyIO i importació antiga de PyMuPDF).
- **Lectura real de DATA:** l'intent de només lectura no ha retornat dades i ha fallat durant OAuth amb `TransportError`. No s'han generat ni estimat prediccions reals; les estadístiques reportades pel propietari no s'han reutilitzat com si fossin files mensuals.
- **Política temporal:** amb la referència 04/12/2026, els tests mantenen 58 mesos complets des de gener de 2022 (18 de transició, 40 prioritaris), novembre provisional i desembre parcial. La completesa declarada no implica representativitat ni aptitud predictiva.
- **Git:** branca `feature/forecasting`, quatre commits per davant de l'origin. Els canvis de fase 3 i documentació continuen pendents de consolidació després de la denegació prèvia de `.git/index.lock`; els fitxers de fase 4.1 no s'han staged ni commitat.

## 2026-12-04 — Backtesting temporal de pagaments, fase 5.1

- **Resultats de fase 4.1 reportats pel propietari:** amb referència 04/12/2026 i entrenament fins a octubre, Aigua va tenir 6 ocurrències/12, patró bimestral senar, medianes 3/6 de 45,04/45,485 € i últim pagament 38,20 €; Gas 5/12, bimestral parell, 18,55/18,13 € i 14,51 €; Electricitat 12/12, mensual, 62,96/35,33 € i últim mes amb dos moviments de 119,15 €; WiFi 12/12, mensual, 7/7 € i nivell estable de 7 €. Amb freqüència empírica recent, els totals anuals reportats per a 2027 són 1.202,51 € (mediana 3), 871,52 € (mediana 6) i 1.815,55 € (últim pagament). Són resultats funcionals del propietari, no una avaluació de backtesting ni pagaments bancaris verificats.
- **Comprovació focalitzada:** el model estacional ja seleccionava ocurrències positives pel mes calendari de l'objectiu; s'hi ha afegit una regressió explícita per a mesos diferents. La limitació de totals era de càlcul i presentació: els totals existents agrupaven només la mateixa parella de models entre tots els serveis i la taula Streamlit oferia selectors globals. Ara hi ha agregació i selectors independents per servei, amb total només quan tots quatre serveis tenen predicció disponible.
- **Semàntica corregida:** `P(ocurrència) × mediana condicional` ara s'anomena import ponderat per probabilitat; no es descriu com a esperança matemàtica ni com a moda monetària. Probabilitat zero amb model vàlid pot donar zero ponderat/modal; prediccions per manca de dades continuen absents.
- **Backtesting:** `backtesting_pagaments.py` aplica rolling-origin sobre dates explícites, crida de nou els models a cada origen, respecta el retard i la finestra prioritària per defecte, i permet transició i finestres d'ocurrència alternatives. Avalua només objectius avui complets; distingeix horitzó i distància al darrer mes complet. Inclou mètriques d'ocurrència/import/combinació, cohorts global i recent, mostres aparellades i errors acumulats només per horitzons consecutius complets. La interfície compartida no s'ha ampliat amb el backtest mentre la consolidació Git prèvia és pendent.
- **Proves executades per Codex:** focalitzades de backtesting i predicció: **26 passed, 1 warning** (AnyIO). Suite transversal, una execució: **139 passed, 2 warnings** (AnyIO i importació antiga de PyMuPDF). El propietari havia reportat 128 proves superades per la fase 4.1.
- **Dades reals del backtest:** no calculades. El propietari va facilitar resultats reals de fase 4.1, però no hi ha valors per als orígens rolling. La lectura OAuth de DATA havia fallat amb `TransportError` en la tasca anterior; no s'han repetit intents ni s'han inferit els valors de backtest a partir de resums.
- **Límits metodològics:** no hi ha snapshots històrics de DATA ni dates d'entrada de cada fila; s'avalua amb la versió actual que inclou correccions acceptades posteriorment. Els orígens i horitzons superposats no són independents. Les mètriques de la mostra utilitzada per explorar no són validació independent; abans de triar models cal reservar un període temporal final. No s'han implementat intervals d'incertesa ni selecció automàtica definitiva.
- **Estat Git:** els canvis de fase 3/4.1 i documentació resten locals mentre es revisa l'accés d'escriptura a `.git`. Els fitxers de fase 5.1 no s'han staged ni commitat; no s'ha fet push.

## 2026-12-04 — Tancament funcional de fases 3, 4.1, 5.1 i 5.2

- **Fases funcionals reportades pel propietari:** fase 3 valida l'històric mensual; fase 4.1 valida els models inicials; fase 5.1 valida el backtesting rolling-origin; fase 5.2 valida el diagnòstic i la mostra reservada amb les dades reals ja carregades a Streamlit. Els resultats d'aquesta secció són proporcionats pel propietari, no càlculs de dades reals fets per Codex.
- **Baseline fixat per comparacions futures:** Aigua — `periodicitat_bimestral_fase_inferida` + `mediana_ultims_6_pagaments`; Electricitat — `periodicitat_mensual` + `mediana_ultims_3_pagaments`; Gas — `periodicitat_bimestral_fase_inferida` + `mediana_ultims_3_pagaments`; WiFi — `periodicitat_mensual` + `ultim_pagament_valid`. Entrenament prioritari des de juliol de 2023 i finestra d'ocurrència de 12 mesos. No es fixen imports ni fase senar/parell; continuen inferint-se a cada origen. És un baseline, no un guanyador definitiu ni necessàriament òptim.
- **Discrepància temporal resolta pel propietari:** el retard zero s'havia seleccionat voluntàriament després d'actualitzar DATA. Amb retard zero hi ha 23/21/18/12 orígens per horitzons 1/3/6/12 i primer origen març de 2024; amb retard 1, 22/20/17/11 i primer origen abril de 2024. Les configuracions representen hipòtesis diferents de disponibilitat i són vàlides separadament.
- **Mostra reservada i ocurrència:** objectius exclusius maig–octubre de 2026; cobertura 100% dels quatre serveis i sis mesos per cadascun dels retards. Ocurrència correcta en 23 de 24 casos amb retard 0 i també amb retard 1. L'únic error és un fals positiu de Gas a l'octubre.
- **MAE mensual amb reentrenament, euros (resultats del propietari):** Aigua 1,5179 (retard 0) i 1,6854 (retard 1); Electricitat 4,1767 i 4,7733; Gas 4,2567 i 4,6133; WiFi 3,6817 i 4,3400. Els retards es comparen només sobre casos aparellats en la pantalla; la comparació global de mostres diferents no permet atribuir causalment la diferència al retard.
- **Despesa real conjunta dels quatre serveis durant la reserva:** 509,98 euros. La taula següent recull MAE mensual conjunt, WAPE i suma de prediccions del propietari; la suma reentrenada és una seqüència de sis previsions mensuals, mentre que la suma d'origen fix surt d'una sola previsió d'abril.

| Mètode | Retard | MAE mensual (€) | WAPE | Suma de prediccions (€) |
|---|---:|---:|---:|---:|
| Origen fix abril | 0 | 18,251667 | 21,4734% | 441,75 |
| Origen fix abril | 1 | 18,3475 | 21,5861% | 443,475 |
| Reentrenament mensual | 0 | 20,3675 | 23,9627% | 414,935 |
| Reentrenament mensual | 1 | 20,805833 | 24,4784% | 419,075 |

- **Origen fix d'abril, retard zero:** en els tres primers mesos, despesa real 213,98 euros i prevista 234,62 (diferència +20,64; +9,65%). En sis mesos, real 509,98 i prevista 441,75 (−68,23; −13,38%). Desglossament de sis mesos: Aigua 131,61 real / 135,60 previst; Electricitat 303,31 / 193,02; Gas 33,06 / 53,13; WiFi 42,00 / 60,00.
- **Interpretació acotada:** l'electricitat concentra la major part de l'error; els imports reals registrats de setembre i octubre són 62,96 i 119,15 euros. El total d'octubre conté més d'un moviment. No s'atribueix causalment cap increment a tarifes o consum sense evidència.
- **Limitacions:** la reserva és de sis mesos, petita i no completament cega; no és una validació anual independent. La suma des d'origen fix no és una estimació robusta de l'error general a sis mesos. Els retards són simulacions perquè no hi ha snapshots antics de DATA. Les dates de DATA no acrediten càrrecs bancaris verificats.
- **Proves executades per Codex:** mòdul focal `test_backtesting_pagaments.py`: **23 passed, 1 warning** (AnyIO). Suite transversal explícita: **153 passed, 2 warnings** (AnyIO i importació antiga de PyMuPDF). La suite transversal inclou els tests focals; no se sumen com a execucions independents. No s'han repetit proves en aquesta actualització documental.
- **Estat de consolidació:** HEAD és `a1207188bd14087ae671ff74fda5d2ceef761cf4` a `feature/forecasting`, quatre commits locals per davant d'origin. No hi ha canvis staged. Els canvis de fase 3–5.2 i aquesta documentació resten locals; encara no s'han creat els commits proposats per als grups manuals.

## 2026-12-05 — Fase 5.3: caracterització empírica de la incertesa

- **Implementació:** `incertesa_pagaments.py` construeix residus real menys predicció, resums per servei/lead/retard/representació, marges mensuals i acumulats, totals conjunts per intersecció de quatre serveis, avaluació reservada i comprovació preqüencial. `diagnostic_backtesting_pagaments.py` mostra aquests resultats en una secció independent i conserva el càlcul en session state per clau de dades/configuració. No hi ha lectures externes noves automàtiques. `backtesting_pagaments.py` no ha requerit canvis perquè ja conserva els leads mensuals 1–12 en el detall.
- **Mètode:** percentils empírics lineals; central P25–P75 amb n≥12 i ampli P10–P90 amb n≥20. Són llindars heurístics, no garanties. Els acumulats s'obtenen de sumes consecutives d'un mateix origen; no se sumen marges mensuals. Els extrems empírics inferiors es limiten a zero; una referència prudent amb P90 disponible no queda per sota de la central. Els marges històrics completament per sota de la central es conserven i s'assenyalen, no es corregeixen.
- **Resultats reals de calibratge reportats pel propietari:** retard 0, lead mensual 1, global:

| Servei | Residus vàlids | MAE (€) | P10 (€) | P90 (€) |
|---|---:|---:|---:|---:|
| Aigua | 22 | 1,422273 | 0 | 4,7245 |
| Electricitat | 23 | 6,915217 | −10,096 | 14,296 |
| Gas | 23 | 6,293043 | −14,588 | 9,674 |
| WiFi | 23 | 2,355652 | −5 | 0,256 |
| Total conjunt | 22 | 9,064091 | −17,2055 | 9,637 |

- **Avaluació reservada mensual individual reportada pel propietari:** reentrenament mensual, retard 0: Aigua P25–P75 3/6 i P10–P90 4/6; Electricitat 2/6 i 4/6; Gas 4/6 i 5/6; WiFi 5/6 i 6/6. La referència prudent elèctrica fou superada en dos mesos. Mostra curta maig–octubre de 2026, ja inspeccionada a la fase 5.2; no implica cobertura futura.
- **Avaluació reservada mensual conjunta confirmada pel propietari a Streamlit:**

| Estratègia | Retard | Central dins | Ampli dins | Casos amb marge ampli | Supera prudent |
|---|---:|---:|---:|---:|---:|
| Reentrenament mensual | 0 | 1/6 | 4/6 | 6 | 2/6 |
| Reentrenament mensual | 1 | 2/6 | 4/6 | 6 | 2/6 |
| Origen fix abril | 0 | 2/6 | 3/3 | 3 de 6 disponibles | 0/3 |
| Origen fix abril | 1 | 2/6 | 2/2 | 2 de 6 disponibles | 0/2 |

Els casos d'origen fix sense marge ampli disponible no compten com a encerts ni errors; la disponibilitat és explícita al denominador.
- **Acumulat conjunt d'origen fix reportat pel propietari:**

| Horitzó | Retard | Real (€) | Prevista (€) | Marge central P25–P75 (€) |
|---:|---:|---:|---:|---:|
| 3 mesos | 0 | 213,98 | 234,62 | 203,57–236,84 |
| 3 mesos | 1 | 213,98 | 235,77 | 192,105–230,85 |
| 6 mesos | 0 | 509,98 | 441,75 | 357,0075–396,2175 |
| 6 mesos | 1 | 509,98 | 443,475 | 344,01125–386,92375 |

Una sola finestra per horitzó és massa petita per interpretar-la com a taxa robusta de cobertura.
- **Previsió central actual reportada pel propietari:** referència desembre de 2026 i retard 1; sumes ponderades anuals 2027: Aigua 272,91 €, Electricitat 755,52 €, Gas 111,30 €, WiFi 84,00 €, total 1.223,73 €. Acumulat conjunt central: 319,40 € a 3 mesos, 611,865 € a 6 i 1.223,73 € a 12. Aquests imports serveixen per contrastar la sortida dinàmica, no són constants codificades. La taula mostra també residus de calibratge disponibles i procedència; marges sense mostra suficient continuen absents.
- **Validació funcional:** el propietari i ChatGPT han verificat a Streamlit les taules mensuals conjuntes, la disponibilitat dels marges amplis d'origen fix i els acumulats conjunts per retards 0/1. Els resultats anteriors són aportats pel propietari; Codex no ha consultat ni recalculat DATA.
- **Advertiments:** el residu acumulat de desenvolupament té biaix negatiu important a llarg termini mentre la reserva mostra infraestimació de despesa. Canvis recents de nivell poden limitar la representativitat dels residus antics. Els percentils es conserven sense ajust; cap marge és interval de confiança ni té cobertura garantida. No s'ha desenvolupat escenari d'estrès ni recalibratge adaptatiu.
- **Proves executades per Codex:** `test_incertesa_pagaments.py`: **12 passed, 1 warning** (AnyIO). Suite transversal explícita (proves de classificació, normalització i predicció econòmica, conciliació, històric, predicció i backtesting de pagaments, més incertesa): **165 passed, 2 warnings** (AnyIO i importació antiga de PyMuPDF). Aquesta execució cobreix les addicions de càlcul; no s'han fet lectures de DATA/Drive ni s'ha executat Streamlit en la tasca actual.
- **Tancament i límits:** la fase 5.3 queda completada funcionalment com a caracterització empírica d'incertesa. Els marges descriuen errors històrics però no han acreditat cobertura futura fiable; no són garanties ni pressupostos prudents validats. Es mantenen els llindars heurístics i la mostra curta ja inspeccionada, el biaix acumulat, els canvis recents de nivell potencialment poc representats i l'absència de calibratge adaptatiu/correcció de biaix.
- **Proves de Codex:** `test_incertesa_pagaments.py`: 12 passed, 1 warning. Suite transversal: 165 passed, 2 warnings (AnyIO i importació antiga de PyMuPDF), executada abans d'aquest tancament documental. No s'han repetit proves ara.
- **Estat Git:** al començament d'aquesta tasca documental, `feature/forecasting` era sincronitzada amb `origin/feature/forecasting`, HEAD `ee50ff3`; ja hi havia canvis locals de fase 5.3 a `diagnostic_backtesting_pagaments.py` i els fitxers nous `incertesa_pagaments.py` i `test_incertesa_pagaments.py`. Després de documentar, aquests tres fitxers i els tres documents de continuïtat resten locals i sense stage. No s'han fet operacions Git d'escriptura.
