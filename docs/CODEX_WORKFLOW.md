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

## En acabar

1. Informar dels fitxers modificats, canvis, proves i resultats, limitacions i riscos.
2. Actualitzar la documentació corresponent només quan la tasca estigui completada, el resultat estigui verificat i l'actualització documental formi part de l'abast autoritzat. La recomanació general de mantenir la documentació al dia no autoritza Codex a modificar-la automàticament durant una auditoria, revisió o proposta.
3. No eliminar, amagar ni sobrescriure canvis locals previs de l'usuari.
4. Aturar-se després del lliurament si el propietari ha demanat revisar abans de continuar.
