# Project handoff

**Updated:** 2026-12-11
**Branch:** `feature/forecasting`
**Darrer treball del bloc 6** — FIN-B06-T11.3, a partir del checkpoint `cd5f947d32b7974e6a540837da23c474c77370db`.

## Current state

- **T11.2 i T11.3.** El propietari va executar la reserva de maig–octubre de 2026 amb el protocol congelat a DEC-053. `docs/BLOCK_06_STATUS.md` en recull els resultats agregats i la procedència. DEC-054 tanca la primera versió del motor amb els baselines i la política d'incertesa vigents. L'actualització mensual permet incorporar informació nova amb R1. A la reserva, la previsió fixa va tenir menys MAE conjunt. La integració visual requereix coordinació amb el Bloc 7.
- **T10.** `predir_serveis()` reutilitza els baselines de registre i el calibratge T09. R1 és la referència conservadora, amb R0 condicionada a completesa acreditada. El diagnòstic `predir` exporta OP-01–07. DEC-052 i `docs/SERVEIS_OPERATIUS.md` descriuen el contracte, l'adaptació futura a `app_next` i les comandes de T11.
- **T09.1.** El propietari comunica 64/64 unitats i coincidència d'EXP-28 amb T17.1. La via original dóna suport a alguns rangs mensuals del 80%, amb 19/48 de cobertura orientativa R1 de WiFi. Els resultats agregats, l'efecte de les correccions i la procedència consten a `docs/BLOCK_06_STATUS.md`.
- **T17.1.** El propietari comunica 128/128 unitats, coincidència de les 16 taules comunes amb T16.3, cap predicció elèctrica pura i cap millora conjunta consistent dels candidats de gas. EXP-31–34 i els agregats es documenten a `docs/BLOCK_06_STATUS.md`. L'evidència correspon a desenvolupament.
- **Full de ruta del Bloc 6.** La consolidació de Serveis és una fita dins del recorregut global. Segueixen la revisió del treball de Lloguer, Fixe, totes les categories d'Oci, ingressos, els resultats financers conjunts i la seva incertesa, pressupostos i escenaris. `docs/PROJECT_STATUS.md` recull l'ordre acordat i preserva el tractament diferenciat de les transferències internes d'Estalvi.
- **T16.1.** Els manifests de T15 i T16 conserven l'identificador, l'empremta del codi, la configuració efectiva, els temps de rellotge i de CPU de la sessió i els temps anteriors mesurats. Streamlit conserva el resum T15 després de baixar el ZIP. Les comandes de validació real i el procediment EXP-30 són a `docs/BLOCK_06_STATUS.md`. La validació de Codex és sintètica.

- **Bloc 6, T16.** L'avaluació local ofereix consum mensual, consum per interval projectat, error de calendari i cobertura as-of, amb gas en m³/kWh i contrast de règim elèctric. L'execució econòmica usa només els baselines de registre R0/R1 fins a H12. El ZIP conjunt inclou EXP-24–EXP-29 i la persistència opcional reutilitza T15. El diagnòstic focal de gas genera EXP-30 en una actuació local separada.
- **Resultats reals aportats pel propietari, T14.8.** Quatre escenaris completats, amb deu períodes físics per configuració d'emissió aproximada, cap projecció acreditada i cap estimació econòmica explicativa. Els fallbacks van igualar el baseline. MAS-09 tenia 71 documents i 3.247 files fins al tall. Les 14 línies recurrents de cadascuna de les cinc factures de gas requereixen comprovació documental.
- La via operativa prioritza els predictors físics i els baselines econòmics. Els candidats estricte, ordinari i d'aigua continuen experimentals. DEC-049 fixa la comparabilitat. Els resultats sintètics de Codex consten a `docs/WORK_LOG.md`.
- **Block 7:** `app_next` and its tests/docs are checkpointed. Functional and visual owner validation remains pending as stated in `docs/BLOCK_07_STATUS.md`; migration is not approved.
- **Git:** el checkpoint de codi T15 és `e94cbbb`. Els checkpoints T14.7 són `0cafb21` i `ca08800`. Les modificacions preexistents del bloc 7 segueixen locals. Cal revisar l'estat abans de continuar.
- **Recovery copy:** `C:\Users\gullonav\Documents\GitHub\finances-codex-recovery\FIN-COORD-REC-02-20261209`; manifest and 60-file preservation copy exist. It is on the same physical C: disk. Do not delete it or caches as a space-cleanup measure.

## Interrupted work and limitations

L'execució explicativa real completa anterior continua interrompuda per cost computacional. El diagnòstic focal de les cinc factures continua pendent. El desenvolupament acaba el 28/02/2026. T11.3 es basa en el resum de l'execució real aportat pel propietari i en revisió estàtica del repositori. Les proves sintètiques anteriors consten a `docs/WORK_LOG.md`. La reserva comparteix objectius i ha estat inspeccionada parcialment en fases anteriors, de manera que l'exactitud anual i la cobertura nominal queden obertes. L'ús de dades personals, PDFs, DATA, Drive, Sheets o secrets exigeix autorització explícita.

## Next action

El propietari farà la primera emissió futura H1–H12 amb `predir`, el registre original actualitzat, origen explícit, R1 i el calibratge congelat de T09.1, segons `docs/SERVEIS_OPERATIUS.md`. La següent fase del Bloc 6 és la revisió de Lloguer segons l'inventari i la proposta de `docs/PROJECT_STATUS.md`. EXP-30 continua disponible per a l'auditoria focal de gas.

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
