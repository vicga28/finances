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
