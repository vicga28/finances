# Project handoff

**Updated:** 2026-12-10
**Branch:** `feature/forecasting`
**Latest Block 6 code checkpoint:** `e94cbbb` — `Optimize explainable backtest execution` (local only; no push).

## Current state

- **Block 6:** FIN-B06-T15 is implemented and synthetically validated. A same-configuration synthetic R1 benchmark fell from 19.86 s to 7.97 s for one origin/horizon (about 2.49× faster); cProfile showed about 2.53× overhead on the current run. The current/legacy schema benchmarks used 94 invoices, 5,137 movements and 3,243 MAS-09 rows. Exact output comparison against the original `8685f30` function matched nine DataFrame tables for two synthetic origins. The 18-module analytical suite passed 330 tests/2 warnings; four focused modules passed 50/2 warnings, and the 7 checkpoint-control tests passed separately after the final disk-guard change.
- T15 provides live origin progress, sequential modes/budgets, atomic external JSON checkpoints, checksum/source/code/config validation on resume, explicit partial ZIPs, and programmatic cancellation. Cancellation and budgets apply between origins; a running origin can exceed the requested budget. The synchronous Streamlit UI does not expose a click-to-cancel button. No real full validation was rerun. The earlier real run remains **interrupted, neither passed nor functionally failed**; no model selection or payment confirmation follows from synthetic diagnostics.
- **Block 7:** `app_next` and its tests/docs are checkpointed. Functional and visual owner validation remains pending as stated in `docs/BLOCK_07_STATUS.md`; migration is not approved.
- **Git:** the T15 code checkpoint is `e94cbbb`; T15 documentation is recorded in the project status/decision/log files. No push. Pre-existing Block 7 modifications are excluded and remain local. Recheck status before further work.
- **Recovery copy:** `C:\Users\gullonav\Documents\GitHub\finances-codex-recovery\FIN-COORD-REC-02-20261209`; manifest and 60-file preservation copy exist. It is on the same physical C: disk. Do not delete it or caches as a space-cleanup measure.

**Latest code work:** MAS-09 contract adapters and legacy compatibility are protected by earlier Block 6 checkpoints; the current code checkpoint `e94cbbb` adds synthetic benchmarking, sequential precomputation, bounded provider caching, and controlled per-origin execution/checkpoints. The current 18-module analytic suite is 330 passed/2 warnings; focused T15 modules passed. A reduced three-origin real diagnostic completed with no runtime errors but no complete explanatory total; the prior full run was interrupted for computational cost, with no intermediate export. No new real run has occurred in T15.

## Last completed work

FIN-B06-T15 code and regressions are checkpointed at `e94cbbb`. The checkpoint contains ten reviewed Block 6 code/test/benchmark paths; the pre-existing Block 7 changes remain excluded. The docs describe the prior real run as interrupted, not passed or functionally failed. The earlier FIN-COORD-REC-03 recovery checkpoints and module hash remain in `docs/RECOVERY_LOG.md`/`docs/WORK_LOG.md`.

## Interrupted work and limitations

The legacy MAS-09 work is now synthetically validated, but conditional components in the legacy export can remain indeterminate; no full explanatory totals were produced in the reduced real run. Synthetic benchmark fixtures are not evidence of real component completeness, payment matching, or model performance. Historical real-data reports are owner-reported, not independently revalidated here. Do not access personal data, PDFs, DATA, Drive, Sheets, or secrets unless a later task explicitly authorizes it. Do not infer bank-payment confirmation from invoice dates or model forecasts.

## Next action

Prepare a controlled local validation using owner-selected local sources, starting with the rapid/intermediate mode and an explicit checkpoint consent. Observe the actual progress, per-origin duration and saved checkpoint; validate resumption before considering a longer run. Keep the 2026-02-28 development cutoff, exclude the May–October 2026 reserve, and do not select models or calibrate uncertainty. Treat structured checkpoint output as private and keep it outside the repository. Do not modify Block 7 or its unstaged local work.

## References

- `AGENTS.md` — repository-wide safety and work protocol.
- `docs/PROJECT_STATUS.md` — overall roadmap and status.
- `docs/BLOCK_06_STATUS.md`, `docs/BLOCK_07_STATUS.md` — block-specific state.
- `docs/TECHNICAL_DECISIONS.md` — authoritative methodology decisions.
- `docs/WORK_LOG.md` — dated implementation and validation history.
- `docs/CODEX_WORKFLOW.md` — coordination, diagnostics, and validation workflow.
- `docs/RECOVERY_LOG.md` — module recovery evidence and limitations.
