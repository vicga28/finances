# Project handoff

**Updated:** 2026-12-11
**Branch:** `feature/forecasting`
**Darrer treball del bloc 6** — FIN-B06-T17, a partir de `1dcddae`.

## Current state

- **T17.** L'avaluació operativa optativa incorpora una mediana elèctrica per vigència acreditada i dues medianes estacionals de moviments bimestrals de gas. EXP-31–EXP-34 recullen cobertura pura i amb fallback, mètriques aparellades, acumulats individuals i conjunts i la causa de l'arrencada sense baselines el 2023. Validació sintètica de Codex amb 32 proves focals i 386 de la suite analítica. El resultat complet T16.3 és comunicat pel propietari i es documenta a `docs/BLOCK_06_STATUS.md`.
- **T16.1.** Els manifests de T15 i T16 conserven l'identificador, l'empremta del codi, la configuració efectiva, els temps de rellotge i de CPU de la sessió i els temps anteriors mesurats. Streamlit conserva el resum T15 després de baixar el ZIP. Les comandes de validació real i el procediment EXP-30 són a `docs/BLOCK_06_STATUS.md`. La validació de Codex és sintètica.

- **Bloc 6, T16.** L'avaluació local ofereix consum mensual, consum per interval projectat, error de calendari i cobertura as-of, amb gas en m³/kWh i contrast de règim elèctric. L'execució econòmica usa només els baselines de registre R0/R1 fins a H12. El ZIP conjunt inclou EXP-24–EXP-29 i la persistència opcional reutilitza T15. El diagnòstic focal de gas genera EXP-30 en una actuació local separada.
- **Resultats reals aportats pel propietari, T14.8.** Quatre escenaris completats, amb deu períodes físics per configuració d'emissió aproximada, cap projecció acreditada i cap estimació econòmica explicativa. Els fallbacks van igualar el baseline. MAS-09 tenia 71 documents i 3.247 files fins al tall. Les 14 línies recurrents de cadascuna de les cinc factures de gas requereixen comprovació documental.
- La via operativa prioritza els predictors físics i els baselines econòmics. Els candidats estricte, ordinari i d'aigua continuen experimentals. DEC-049 fixa la comparabilitat. Els resultats sintètics de Codex consten a `docs/WORK_LOG.md`.
- **Block 7:** `app_next` and its tests/docs are checkpointed. Functional and visual owner validation remains pending as stated in `docs/BLOCK_07_STATUS.md`; migration is not approved.
- **Git:** el checkpoint de codi T15 és `e94cbbb`. Els checkpoints T14.7 són `0cafb21` i `ca08800`. Les modificacions preexistents del bloc 7 segueixen locals. Cal revisar l'estat abans de continuar.
- **Recovery copy:** `C:\Users\gullonav\Documents\GitHub\finances-codex-recovery\FIN-COORD-REC-02-20261209`; manifest and 60-file preservation copy exist. It is on the same physical C: disk. Do not delete it or caches as a space-cleanup measure.

## Interrupted work and limitations

L'execució explicativa real completa anterior continua interrompuda per cost computacional. L'avaluació real T17, el diagnòstic de les cinc factures, la selecció de models i el calibratge continuen pendents. El tall és el 28/02/2026. La reserva continua fora del desenvolupament. L'ús de dades personals, PDFs, DATA, Drive, Sheets o secrets exigeix autorització explícita.

## Next action

Executar localment FIN-B06-T17 amb les mateixes fonts explícites de T16.3 i la comanda de `docs/BLOCK_06_STATUS.md`. Revisar cobertura, errors aparellats i totals comuns abans de decidir si algun candidat mereix validació addicional. EXP-30 permet comprovar independentment la causa de les línies de gas.

## References

- `AGENTS.md` — repository-wide safety and work protocol.
- `docs/PROJECT_STATUS.md` — overall roadmap and status.
- `docs/BLOCK_06_STATUS.md`, `docs/BLOCK_07_STATUS.md` — block-specific state.
- `docs/TECHNICAL_DECISIONS.md` — authoritative methodology decisions.
- `docs/WORK_LOG.md` — dated implementation and validation history.
- `docs/CODEX_WORKFLOW.md` — coordination, diagnostics, and validation workflow.
- `docs/RECOVERY_LOG.md` — module recovery evidence and limitations.

## FIN-B06-T15 — tancament (2026-12-10)

T15 i T15.6 es consideren completades dins l'abast sintètic i d'execució acordat. Benchmarks current/legacy H1/H3/H6/H12: wall/CPU/RSS respectivament current 7.97/1.92/224.15, 16.24/9.06/224.20, 25.38/16.86/224.57, 31.71/20.41/224.59; legacy 14.55/9.80/223.43, 17.84/12.50/223.22, 22.90/14.50/223.94, 33.34/22.20/224.57. Current H3 amb tres orígens: 39.69 s (11.23/11.08/11.42 s per origen). La clau de caché manté horitzó perquè els resultats projectats en depenen. No s'ha justificat optimització addicional ni paral·lelització.

El propietari confirma 17 proves locals de T15, amb un avís d'AnyIO. T15 verifica integritat, represa i exportació parcial. El pressupost s'aplica entre orígens i el rendiment de l'experiment real complet segueix pendent.
