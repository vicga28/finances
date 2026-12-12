# Project handoff

**Updated:** 2026-12-12
**Branch:** `feature/forecasting`
**Darrer treball del bloc 6** — FIN-B06-T33, a partir del checkpoint `5a77a32`.

## Current state

- **T33.** Motor pressupostari i diagnòstic sintètic verificable sobre T32 i T27. `limits` conserva la cobertura mensual d'Oci. La projecció condicionada i la comparació descriptiva amb el pressupost actual es publiquen a PRE-P01–05. Queda pendent l'execució privada. [Contracte i ordre local](PREVISIO_FINANCERA.md#t33--modelització-pressupostària)
- **T32.** Primera versió de la incertesa financera tancada amb la revisió externa comunicada pel propietari. Vuit CSV originals idèntics, 210 registres FIN-P15 i zero intervals nominals. Les finestres disjuntes i la representativitat dels protocols limiten l'evidència. [Resultats i procedència](BLOCK_06_STATUS.md#fin-b06-t32--incertesa-financera-conjunta)
- **T31.1–T31.2.** Previsió puntual tancada segons la revisió externa comunicada pel propietari. T31.2 confirma l'equivalència de les cinc taules operatives i la cobertura retrospectiva proxy de Fixe. Hi ha zero casos de balanç complet puntuable amb el protocol estricte. La puntuació prospectiva continua oberta. [Resultats comunicats](BLOCK_06_STATUS.md#fin-b06-t312--cobertura-retrospectiva-de-fixe)
- **T30.1.** El propietari comunica la revisió externa de la primera emissió conjunta, amb equivalència del DATA de Fixe, 12/12 mesos i 3/3 acumulats complets. Queden tancades la primera versió operativa d'Ingressos i la integració financera puntual. [Controls i procedència](BLOCK_06_STATUS.md#fin-b06-t31--avaluació-financera-i-reemissió)
- **Proves T30 de Codex amb `ferms`.** 66 focals i 481 de la suite analítica pertinent. [Composició i resultats](WORK_LOG.md#2026-12-11--fin-b06-t30--previsió-financera-conjunta)
- **T24.3.** El propietari comunica 60/60 punts de Lloguer, 48/48 de Serveis, 12/12 totals mensuals i 3/3 acumulats complets, zero categories sense motor, 216/216 comparacions coincidents i les 16 taules de Lloguer idèntiques a T20.1. Primera versió operativa de Fixe tancada. L'acreditació històrica de disponibilitat i l'interval conjunt continuen oberts. [Controls i procedència](FIXE_OPERATIU.md#lectura-i-validació)
- **T27.1.** Primera versió operativa d'Oci tancada. El propietari confirma 132/132 punts, 12/12 totals, 3/3 acumulats, zero categories sense predictor i coincidència d'empremta i contrast. El biaix positiu de desenvolupament, la validació inspeccionada, el solapament de finestres i l'interval conjunt continuen limitant l'evidència. [Tancament d'Oci](OCI_PREDICTIU.md#fin-b06-t271--tancament-operatiu)
- **T24.** Compositor R1 de Lloguer i Serveis amb total o subtotal mensual, acumulats H3/H6/H12, alerta de categories sense motor, traça independent i contrast amb els ZIPs originals. [Ordre PowerShell i criteris](FIXE_OPERATIU.md)
- **T23.1.** El propietari confirma que Lloguer i Serveis cobreixen el 100% de Fixe a l'històric fins a octubre de 2026 i als darrers 12 mesos admissibles. T23 queda com a infraestructura descriptiva reutilitzable i es tanca l'ampliació de FX-01–10 per a Fixe. [Diagnòstic descriptiu](FIXE_DIAGNOSTIC.md)
- **T22.1.** Captura, disponibilitat i cobertura del registre es validen per separat. Els resultats previs es conserven com a emissions arxivades i la suficiència de les seves metadades continua sense verificació. 78 proves focals i de compatibilitat de Codex amb `ferms`. [DEC-058](TECHNICAL_DECISIONS.md#dec-058--coherència-temporal-del-registre-fin-b06-t221)
- **T21.2 i T22.** Primera versió operativa de Lloguer tancada sota DEC-057. Hipoteca i reformes per calendari contractual, Comunitat per quota vigent, IBI i assegurança amb `ultim_rebut` comparable. T20.1 per a 2027 i T21.1 retrospectiva són execucions privades comunicades pel propietari i revisades externament. La puntuació prospectiva i l'evidència per a intervals nominals queden obertes. [Models, protocol i contracte de Fixe](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t212-i-t22--selecció-i-tancament-operatiu)
- **Proves T22 de Codex amb `ferms`.** 50 focals de Lloguer i 407 de la suite analítica del Bloc 6 amb regressions de Serveis, totes amb codi 0. [Composició i resultats](WORK_LOG.md#2026-12-11--fin-b06-t212-i-t22--tancament-operatiu-de-lloguer)
- **T20.** El mode estimat exporta LL-01–16 amb inferència de fase i import R1. El mode contractual reprodueix LL-01–06. [Comandes i taules](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t20--estimacions-dibi-i-assegurança)
- **T19.2b.** El propietari va crear la fulla privada i va executar el primer diagnòstic contractual. La revisió externa confirma claus úniques, tall R1 i subtotals parcials per imports pendents d'IBI i assegurança. [Resultats agregats i procedència](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t192b--primer-diagnòstic-contractual-amb-fonts-privades)
- **T19.2a.** `diagnostic_lloguer.py --sortida` desa LL-01–06 i el manifest amb empremtes i àlies. L'exportador atòmic és compartit amb Serveis. 34 proves focals de Lloguer i 16 de normalització i Serveis superades amb dades sintètiques. [Procediment i taules exportades](LLOGUER_DISSENY_PREDICTIU.md#diagnòstic-local)
- **T19.** Motor de projecció de Lloguer H1–H12 amb configuració versionada, conciliació signada i totals parcials. 30 proves focals sintètiques de Codex superades. DEC-055 estableix l'esquema de la futura fulla `Llibreta_estalvis/obligacions`. El diagnòstic local accepta els CSV injectats i la futura integració amb `app_next` correspon al Bloc 7. [Contracte operatiu de Lloguer](LLOGUER_DISSENY_PREDICTIU.md#fin-b06-t19--contracte-operatiu)
- **T18.** Inici de Lloguer amb auditoria estàtica i disseny. El primer increment proposat és el calendari contractual amb vigència i disponibilitat as-of, abans d'estimar quotes desconegudes. Es mantenen agrupades les confirmacions amb el propietari. [Auditoria i disseny de Lloguer](LLOGUER_DISSENY_PREDICTIU.md)
- **T11.4.** Primera emissió operativa de Serveis per a 2027 completada segons el propietari. Origen 11/12/2026, R1, registre original, H1–H12, tall a octubre de 2026 i EXP-36 de T09 compatible. La primera versió de Serveis continua tancada. [Controls d'emissió](BLOCK_06_STATUS.md#fin-b06-t114--primera-emissió-operativa-de-serveis)
- **T11.2 i T11.3.** El propietari va executar la reserva de maig–octubre de 2026 amb el protocol congelat a DEC-053. `docs/BLOCK_06_STATUS.md` en recull els resultats agregats i la procedència. DEC-054 tanca la primera versió del motor amb els baselines i la política d'incertesa vigents. L'actualització mensual permet incorporar informació nova amb R1. A la reserva, la previsió fixa va tenir menys MAE conjunt. La integració visual requereix coordinació amb el Bloc 7.
- **T10.** `predir_serveis()` reutilitza els baselines de registre i el calibratge T09. R1 és la referència conservadora, amb R0 condicionada a completesa acreditada. El diagnòstic `predir` exporta OP-01–07. DEC-052 i `docs/SERVEIS_OPERATIUS.md` descriuen el contracte, l'adaptació futura a `app_next` i les comandes de T11.
- **T09.1.** El propietari comunica 64/64 unitats i coincidència d'EXP-28 amb T17.1. La via original dóna suport a alguns rangs mensuals del 80%, amb 19/48 de cobertura orientativa R1 de WiFi. Els resultats agregats, l'efecte de les correccions i la procedència consten a `docs/BLOCK_06_STATUS.md`.
- **T17.1.** El propietari comunica 128/128 unitats, coincidència de les 16 taules comunes amb T16.3, cap predicció elèctrica pura i cap millora conjunta consistent dels candidats de gas. EXP-31–34 i els agregats es documenten a `docs/BLOCK_06_STATUS.md`. L'evidència correspon a desenvolupament.
- **Full de ruta del Bloc 6.** Després d'Oci segueixen ingressos, els resultats financers conjunts i la seva incertesa, pressupostos i escenaris. [Estat del projecte](PROJECT_STATUS.md)
- **T16.1.** Els manifests de T15 i T16 conserven l'identificador, l'empremta del codi, la configuració efectiva, els temps de rellotge i de CPU de la sessió i els temps anteriors mesurats. Streamlit conserva el resum T15 després de baixar el ZIP. Les comandes de validació real i el procediment EXP-30 són a `docs/BLOCK_06_STATUS.md`. La validació de Codex és sintètica.

- **Bloc 6, T16.** L'avaluació local ofereix consum mensual, consum per interval projectat, error de calendari i cobertura as-of, amb gas en m³/kWh i contrast de règim elèctric. L'execució econòmica usa només els baselines de registre R0/R1 fins a H12. El ZIP conjunt inclou EXP-24–EXP-29 i la persistència opcional reutilitza T15. El diagnòstic focal de gas genera EXP-30 en una actuació local separada.
- **Resultats reals aportats pel propietari, T14.8.** Quatre escenaris completats, amb deu períodes físics per configuració d'emissió aproximada, cap projecció acreditada i cap estimació econòmica explicativa. Els fallbacks van igualar el baseline. MAS-09 tenia 71 documents i 3.247 files fins al tall. Les 14 línies recurrents de cadascuna de les cinc factures de gas requereixen comprovació documental.
- La via operativa prioritza els predictors físics i els baselines econòmics. Els candidats estricte, ordinari i d'aigua continuen experimentals. DEC-049 fixa la comparabilitat. Els resultats sintètics de Codex consten a `docs/WORK_LOG.md`.
- **Block 7:** `app_next` and its tests/docs are checkpointed. Functional and visual owner validation remains pending as stated in `docs/BLOCK_07_STATUS.md`; migration is not approved.
- **Git:** el checkpoint de codi T15 és `e94cbbb`. Els checkpoints T14.7 són `0cafb21` i `ca08800`. Les modificacions preexistents del bloc 7 segueixen locals. Cal revisar l'estat abans de continuar.
- **Recovery copy:** `C:\Users\gullonav\Documents\GitHub\finances-codex-recovery\FIN-COORD-REC-02-20261209`; manifest and 60-file preservation copy exist. It is on the same physical C: disk. Do not delete it or caches as a space-cleanup measure.

## Interrupted work and limitations

L'execució explicativa real completa anterior continua interrompuda per cost computacional. El diagnòstic focal de les cinc factures continua pendent. El desenvolupament de Serveis acaba el 28/02/2026. T11.3 i T11.4 es documenten a partir de resums aportats pel propietari. T18 és una revisió estàtica, sense execució de proves. Les proves sintètiques anteriors consten a `docs/WORK_LOG.md`. La reserva comparteix objectius i ha estat inspeccionada parcialment en fases anteriors, de manera que l'exactitud anual i la cobertura nominal queden obertes. L'ús de dades personals, PDFs, DATA, Drive, Sheets o secrets exigeix autorització explícita.

## Next action

Executar T33 en local amb els ZIP arxivats, DATA original i l'exportació de `limits`. Revisar l'aptitud dels límits, la cobertura pressupostada i la projecció condicionada. Conservar les emissions operatives per a la puntuació prospectiva. [Ordre T33](PREVISIO_FINANCERA.md#ordre-powershell-de-t33)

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
