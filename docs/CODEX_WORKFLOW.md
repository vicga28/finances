# Protocol de treball per a Codex

Aquest protocol documenta com continuar el projecte. **Les instruccions explícites del propietari per a una tasca prevalen sobre qualsevol pauta general d'aquest document.**

## Abans de començar

1. Consultar `PROJECT_STATUS.md`, `TECHNICAL_DECISIONS.md`, `WORK_LOG.md` i aquest protocol quan l'abast ho requereixi.
2. Comprovar branca, estat Git i abast autoritzat abans de canviar fitxers.
3. Inspeccionar el codi i els tests actuals; no assumir que aquesta documentació reflecteix l'última versió.
4. Comprovar si els fitxers `test_*.py` són tests pytest o aplicacions Streamlit. No executar pantalles com si fossin tests.
5. Si documentació i codi es contradiuen, informar-ne abans d'actualitzar documentació o actuar segons una suposició.

## Durant la tasca

1. Proposar i implementar canvis petits i acotats a l'abast autoritzat.
2. No modificar fitxers fora d'aquest abast.
3. No llegir, imprimir, editar ni incloure al control de versions secrets o credencials, inclòs `.streamlit/secrets.toml`.
4. Considerar efectes externs abans d'executar codi: les pantalles Streamlit poden llegir Drive i alguns fluxos escriuen a Google Sheets.
5. No modificar dependències de desplegament sense justificació i autorització expressa.
6. No fer `git add`, commit, push, merge, rebase, reset, cherry-pick o amend sense autorització expressa per a l'operació concreta.

### Consum de quota i responsabilitat de validació

1. Codex implementa funcionalitats acotades i afegeix proves de regressió per als comportaments nous i els defectes corregits.
2. Quan l'abast i l'autorització ho permetin, Codex executa primer les proves específiques de la funcionalitat o correcció i les repeteix durant les iteracions necessàries. Les proves no s'han de presentar com a executades si no s'han observat els resultats.
3. El propietari executa les suites completes i les comprovacions funcionals rutinàries, especialment quan així s'ha acordat per reduir execucions redundants.
4. Codex proporciona les ordres exactes i agrupades que el propietari necessita per validar localment; no reparteix la mateixa instrucció en missatges redundants.
5. Evitar auditories repetitives, lectures de codi alienes a l'abast i informes que repeteixin conclusions vigents. Agrupar consultes i operacions relacionades quan sigui possible.
6. L'estalvi de quota no justifica reduir el rigor dels controls de qualitat, ometre proves de regressió necessàries ni relaxar assercions.
7. Es mantenen sempre les restriccions explícites sobre fitxers autoritzats, operacions Git, secrets i serveis externs. La delegació o l'agrupació no amplia l'autorització.

## Validació

1. Executar les proves específiques de canvis nous o correccions quan la tasca ho requereixi i ho autoritzi; deixar les suites completes i les comprovacions funcionals rutinàries al propietari quan així s'hagi acordat.
2. Proporcionar ordres exactes i agrupades per a les comprovacions que pertoquen al propietari.
3. Informar només dels resultats realment observats, separant proves executades per Codex, resultats reportats pel propietari i revisió estàtica.
4. Si no es poden executar les proves necessàries, indicar-ho i no presentar la tasca com a completada tècnicament.
5. Revisar els diffs afectats i executar `git diff --check` quan l'abast ho permeti; agrupar comprovacions relacionades sense ometre'n cap.
6. No iniciar Streamlit ni accedir a serveis externs sense haver revisat possibles efectes secundaris i tenir autorització de la tasca.

### Identificació de taules de diagnòstic

1. Cada taula nova de diagnòstic mostra un identificador estable i un títol visible immediatament abans de la taula.
2. A `diagnostic_models_explicatius.py` es reserva la sèrie EXP-01–EXP-15 per als significats registrats a `TECHNICAL_DECISIONS.md`; no es reassigna un identificador a un contingut diferent.
3. Les taules encara no implementades o sense dades s'identifiquen explícitament com a pendents, absents o buides, no amb resultats substitutius.
4. Les columnes declaren unitats i la configuració de backtest inclou data de referència, orígens, horitzons, retard, política documental i final de desenvolupament.
5. Els informes descarregables reutilitzen resultats ja calculats, indiquen recompte/truncament i ometen per defecte text lliure, PDF íntegre i identificadors personals innecessaris.

## Coordinació dels blocs 6 i 7

1. Identifica cada tasca amb un identificador únic i seqüencial: `FIN-B06-Txx` per a infraestructura analítica i predicció, `FIN-B07-Txx` per a arquitectura/migració/interfície, i `FIN-COORD-Txx` per a coordinació compartida. L'informe final comença amb l'identificador de la tasca.
2. Abans de començar una tasca d'un bloc, llegeix `BLOCK_06_STATUS.md` o `BLOCK_07_STATUS.md`, respectivament, a més de les instruccions generals pertinents. Actualitza el document d'estat específic després de completar la tasca, si l'abast autoritza documentació.
3. Mantén separats els resultats de proves analítiques, proves d'`app_next` (inclòs AppTest) i suites transversals. Informa sempre dels fitxers/suites que formen cada recompte; no comparis totals de composició diferent.
4. Les taules de diagnòstic mantenen identificadors estables i exportacions compactes que reusen resultats calculats. No reassignis IDs ni regeneris backtests en canviar filtres de presentació.
5. No iniciïs tasques de l'altre bloc si falta context o autorització específica: registra el bloqueig i demana que la sessió especialitzada n'assumeixi la tasca. Els dos blocs comparteixen repositori, no necessàriament `session_state`.
6. Dues sessions no poden modificar simultàniament fitxers compartits. Abans de tocar un fitxer compartit, comprova l'estat i coordina explícitament qui n'és responsable. Les actualitzacions de `PROJECT_STATUS.md`, `WORK_LOG.md`, `TECHNICAL_DECISIONS.md` i aquest protocol també requereixen coordinació explícita.
7. Preserva els canvis locals acumulats: no els descartis, sobrescriguis ni incorporis al teu abast per inferència. Les restriccions de fitxers, Git, secrets i serveis externs continuen vigents per a cada tasca.

## En acabar

1. Informar dels fitxers modificats, canvis, proves i resultats, limitacions i riscos.
2. Actualitzar la documentació corresponent només quan la tasca estigui completada, el resultat estigui verificat i l'actualització documental formi part de l'abast autoritzat. La recomanació general de mantenir la documentació al dia no autoritza Codex a modificar-la automàticament durant una auditoria, revisió o proposta.
3. No eliminar, amagar ni sobrescriure canvis locals previs de l'usuari.
4. Aturar-se després del lliurament si el propietari ha demanat revisar abans de continuar.

## Protocol portable de seguretat i continuïtat

Aquest nucli és reutilitzable en altres repositoris: comprovar estat i espai abans d'escriure; preservar canvis previs; limitar cada tasca als fitxers autoritzats; evitar secrets i dades personals; escriure fitxers crítics amb còpia verificable i substitució segura; executar només validacions autoritzades; revisar el diff i staged abans de commit; mantenir un handoff amb estat, limitacions i següent pas. Ajustar llindars, entorns, documents i efectes externs a les instruccions de cada projecte. No accedir ni modificar altres repositoris per reutilitzar aquest protocol sense autorització.
