# Project handoff

**Updated:** 2026-12-10
**Branch:** `feature/forecasting`
**Latest Block 6 work** — FIN-B06-T14.7. Referència de partida `4938141`. Checkpoints previs `0cafb21` (evidència i diagnòstic) i `ca08800` (candidat ordinari).

## Current state

- **Bloc 6, T14.7.** MAS-09 reconeix el terme fix TUR multilínia i delimita el detall PVPC a partir de les seves seccions. La fixture Naturgy acredita 19,75 € de cost ordinari documental. La fixture PVPC concilia els dos subtotals, amb els trams sense etiqueta encara pendents. T15 admet activació explícita de l'ordinari, interval d'orígens i horitzó reduït. EXP-22-ORD i el ZIP mostren cobertura i causes per escenari, servei, règim i origen. La represa valida també l'activació. L'auditoria T14.6 correspon als resultats reals anteriors i la cobertura posterior a l'adaptació continua pendent.
- **Block 6:** FIN-B06-T15 is implemented and synthetically validated. A same-configuration synthetic R1 benchmark fell from 19.86 s to 7.97 s for one origin/horizon (about 2.49× faster); cProfile showed about 2.53× overhead on the current run. The current/legacy schema benchmarks used 94 invoices, 5,137 movements and 3,243 MAS-09 rows. Exact output comparison against the original `8685f30` function matched nine DataFrame tables for two synthetic origins. The 18-module analytical suite passed 330 tests/2 warnings; four focused modules passed 50/2 warnings, and the 7 checkpoint-control tests passed separately after the final disk-guard change.
- T15 provides live origin progress, sequential modes/budgets, atomic external JSON checkpoints, checksum/source/code/config validation on resume, explicit partial ZIPs, and programmatic cancellation. Cancellation and budgets apply between origins; a running origin can exceed the requested budget. The synchronous Streamlit UI does not expose a click-to-cancel button. No real full validation was rerun. The earlier real run remains **interrupted, neither passed nor functionally failed**; no model selection or payment confirmation follows from synthetic diagnostics.
- **Block 7:** `app_next` and its tests/docs are checkpointed. Functional and visual owner validation remains pending as stated in `docs/BLOCK_07_STATUS.md`; migration is not approved.
- **Git:** the T15 code checkpoint is `e94cbbb`; T15 documentation is recorded in the project status/decision/log files. No push. Pre-existing Block 7 modifications are excluded and remain local. Recheck status before further work.
- **Recovery copy:** `C:\Users\gullonav\Documents\GitHub\finances-codex-recovery\FIN-COORD-REC-02-20261209`; manifest and 60-file preservation copy exist. It is on the same physical C: disk. Do not delete it or caches as a space-cleanup measure.

**Prior real diagnostic:** A reduced three-origin run completed with no runtime errors and no complete explanatory total. The prior full run was interrupted for computational cost, with no intermediate export. The owner reported that 29 of 31 traces under the emission proxy were blocked by indeterminate conditionals in the reduced sample.

## Last completed work

DEC-047 defineix el candidat ordinari i DEC-048 registra l'adaptació T14.7. La regressió recorre el PDF sintètic, el ZIP MAS-09, el provider, un backtest de dos orígens, l'exportació parcial i la represa. Els recomptes de proves de Codex són a `docs/WORK_LOG.md`. Els checkpoints de recuperació i el hash del mòdul de FIN-COORD-REC-03 es conserven a `docs/RECOVERY_LOG.md`.

## Interrupted work and limitations

The legacy MAS-09 work is now synthetically validated, but conditional components in the legacy export can remain indeterminate; no full explanatory totals were produced in the reduced real run. Synthetic benchmark fixtures are not evidence of real component completeness, payment matching, or model performance. Historical real-data reports are owner-reported, not independently revalidated here. Do not access personal data, PDFs, DATA, Drive, Sheets, or secrets unless a later task explicitly authorizes it. Do not infer bank-payment confirmation from invoice dates or model forecasts.

## Next action

El propietari pot regenerar MAS-09 i fer la primera passada real amb els passos de FIN-B06-T14.7 a `docs/BLOCK_06_STATUS.md`. Comença amb un màxim de tres orígens, horitzó de tres mesos i 300 segons compartits entre els quatre escenaris. Cal quantificar la cobertura documental, física i econòmica abans d'avaluar errors. El tall de desenvolupament és el 28/02/2026 i els ZIP i checkpoints es desen en privat fora del repositori.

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

El propietari confirma validació local manual amb Python 3.11.15/pytest 9.2.0: 17 proves passades (7 execution + 10 components), 1 warning conegut d'AnyIO, sense fallades ni errors de teardown. Proves de checkpoint cobreixen integritat/hash, rebuig d'identitat incompatible, cancel·lació entre orígens, represa i exportació ZIP final; no és cancel·lació immediata dins un origen. Limitacions: Streamlit síncron sense cancel·lació interactiva; pressupost entre orígens; paral·lelització absent; rendiment real complet no acreditat; comparació entre ordinadors pendent/opcional.

Següent: regeneració controlada de MAS-09 amb esquema actual i després experimentació real reduïda, amb tall i reserva vigents i checkpoints consentits. No executar encara backtest complet.
