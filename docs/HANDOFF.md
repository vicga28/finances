# Project handoff

**Updated:** 2026-12-09
**Branch:** `feature/forecasting`
**Latest local checkpoint:** `499a419` — `Checkpoint local transaction diagnostics export` (four recovery/protection checkpoints are local; none pushed).

## Current state

- **Block 6:** the recovered `integracio_models_explicatius.py` is tracked. Recovery validation: 324 analytical tests, 2 dependency warnings; 44 focused tests passed. Four real configurations had been run before the disk incident, but their results do not establish pure predictive-model performance. MAS-09 economic contract remains pending; explainable models have not yet produced pure predictions in the reported real run. Interrupted economic-contract patches are preserved externally but unvalidated and must not be presented as implemented.
- **Block 7:** `app_next` and its tests/docs are checkpointed. Functional and visual owner validation remains pending as stated in `docs/BLOCK_07_STATUS.md`; migration is not approved.
- **Git:** latest checkpoint is `499a419`; branch was 4 commits ahead of `origin/feature/forecasting`, 0 behind. No push. Tree was clean after the four checkpoints. Recheck status before work.
- **Recovery copy:** `C:\Users\gullonav\Documents\GitHub\finances-codex-recovery\FIN-COORD-REC-02-20261209`; manifest and 60-file preservation copy exist. It is on the same physical C: disk. Do not delete it or caches as a space-cleanup measure.

**Latest code work (uncommitted):** FIN-B06-T06/T07/T08 now adapts MAS-09 `|` contracts and explicitly compatible currency/denominator units in `integracio_models_explicatius.py`; tests drive the producer `_build_mas09_mas10` through ZIP/CSV import for Tempo Happy, PVPC and bimonthly Gas. Focused integration/backtest: 29 passed; full 18-module analytical suite: 325 passed, 2 warnings. Review `git status` before continuing; no checkpoint for this task has yet been created.

## Last completed work

FIN-COORD-REC-03 created local checkpoints for Block 6/recovery, Block 7, shared documentation, and the movement-diagnostic export. The recovered module is 69,297 bytes with Git blob hash `0e22c230151caa55493b117e072434baa9a0904e`. No tests were rerun during checkpointing; four EOF blank lines were normalized to satisfy staged whitespace checks.

## Interrupted work and limitations

The earlier interrupted task intended extra economic-contract fields in the integration provider and diagnostics. Four applied patches and one unexecuted corrective patch are in the recovery archive. They were not reapplied because one introduced recursion and provider compatibility is incomplete. Review that archive and current code before deciding whether to implement any of them.

Historical real-data reports are owner-reported, not independently revalidated in the recovery task. Do not access personal data, PDFs, DATA, Drive, Sheets, or secrets unless a later task explicitly authorizes it. Do not infer bank-payment confirmation from invoice dates or model forecasts.

## Next action

No Block 7 development is authorized by this handoff. For Block 6 continuation, first review the current uncommitted MAS-09 integration diff and validate it against the acceptance criteria in the task; no real-data backtesting has been run. Read `AGENTS.md`, this file, the applicable block status and `TECHNICAL_DECISIONS.md`; confirm Git status and disk space before work. Do not reapply preserved patches blindly.

## References

- `AGENTS.md` — repository-wide safety and work protocol.
- `docs/PROJECT_STATUS.md` — overall roadmap and status.
- `docs/BLOCK_06_STATUS.md`, `docs/BLOCK_07_STATUS.md` — block-specific state.
- `docs/TECHNICAL_DECISIONS.md` — authoritative methodology decisions.
- `docs/WORK_LOG.md` — dated implementation and validation history.
- `docs/CODEX_WORKFLOW.md` — coordination, diagnostics, and validation workflow.
- `docs/RECOVERY_LOG.md` — module recovery evidence and limitations.
