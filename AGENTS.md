# Codex instructions — finances-codex

## Project and environment

This repository is a personal-finance application in Python and Streamlit. The priority is forecasting amounts that will leave the bank account; consumption-period costs are a complementary view. Use the existing Conda environment `ferms` (`C:\Users\gullonav\AppData\Local\miniconda3\envs\ferms\python.exe`). Do not install packages or create environments unless explicitly authorized.

## Read before work

Read `docs/HANDOFF.md` and this file first. For Block 6 read `docs/BLOCK_06_STATUS.md`; for Block 7 read `docs/BLOCK_07_STATUS.md`. Consult `docs/PROJECT_STATUS.md`, `docs/TECHNICAL_DECISIONS.md`, `docs/WORK_LOG.md`, `docs/CODEX_WORKFLOW.md`, and `docs/RECOVERY_LOG.md` as relevant. These documents are the project references; do not duplicate their technical contents here.

## Work protocol

- Confirm task ID, scope, current branch, initial Git status, authorized files, and available disk space before writing or running tests.
- Preserve all pre-existing changes. Do not infer permission to edit adjacent files, other blocks, secrets, or external services.
- Make focused changes with regression coverage. Run the tests authorized for the task; distinguish focused, analytical, `app_next`, and cross-cutting suites in reports. Never claim unrun checks.
- Review diffs and run `git diff --check`. After significant work, update `docs/HANDOFF.md` and the relevant status/work log only when documentation is in scope.
- Do not run a task for the other block without its context and authorization. Do not have separate sessions edit shared files concurrently; coordinate changes to shared modules and documents.

## Block boundaries

- **Block 6:** analytical infrastructure, economic components, explainable models and forecasting. Preserve temporal as-of rules, baselines, the frozen experimental water candidate, and the distinction between candidate, fallback and validated model. Do not treat the interrupted MAS-09 economic-contract patches as implemented or validated.
- **Block 7:** `app_next`, architecture, migration and interface parity. Do not modify Block 6 shared modules without coordination. A checkpoint or passing tests does not approve the final migration; owner functional/visual review remains required where documented.
- Shared changes require explicit scope and coordination. Do not change the original application, models, data pipeline, or external integrations by assumption.

## Private data and external effects

Never commit personal financial records, PDFs, movement exports, secrets, credentials, API tokens, private settings, real sensitive reports, full Codex sessions, backups, virtual environments, caches, or temporary files. Inspect code and documentation for accidental embedded data before staging; report suspicious files without displaying secret values. Do not access Drive, Sheets, DATA, or run ingestion/Streamlit paths that may access them unless explicitly authorized. Keep personal data local and avoid logging or exporting it by default.

## Git controls

- Check branch, HEAD, staged/unstaged/untracked/deleted files before and after each task.
- Stage explicit reviewed paths only. Never use `git add .` or `git add -A`.
- Before each authorized commit, inspect staged paths and diff, scan for private data, and require `git diff --cached --check` to pass.
- Commit and push only with explicit authorization. Never merge, rebase, reset, clean, gc, or prune unless explicitly authorized. Do not treat a checkpoint as feature completion.

## Disk-space guard

Check free space before any task that writes files or runs tests, and again before especially heavy tests and after them. Below 5 GB is critical; below 15 GB stop development and tests; 15–30 GB requires heightened checks; above 30 GB is normal; usual target is 40–50 GB free. If space falls below 15 GB, stop new writes and report the blocker. Never delete caches or files automatically to recover space. After a write failure, stop and verify affected file integrity before continuing.

## Safe writes and recovery

For critical files without a checkpoint, preserve a verifiable copy before extensive edits. Prefer writing to a temporary file in the same directory, validate size/hash/syntax as appropriate, then atomically replace the target. Avoid large in-place rewrites. If an operation fails for lack of space, do not retry blindly; inspect file length/hash and recover from a known source. Keep a manifest for recovery copies. A backup on the same physical disk does not protect against disk failure.

## Continuity

Keep `docs/HANDOFF.md` concise and current: branch/checkpoint, block states, completed and interrupted work, tests and provenance, constraints, blockers, next action, and source documents. New sessions should read `AGENTS.md`, `docs/HANDOFF.md`, then the relevant block status and technical decisions. Preserve uncertainty and distinguish owner-reported real results from Codex-run synthetic tests.
