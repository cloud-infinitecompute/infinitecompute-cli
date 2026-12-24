# Changelog

## Unreleased

### Added
- `ic jobs`: `quote`, `run`, `list`, `show`, `logs`, `outputs` and `cancel`, for projects with jobs turned on. `run` shows the price and asks first; `--wait` follows a job to its end. Exit code 9: the job is over, but how it ended isn't known.
- `ic receipt verify`: checks the signed receipt in a model API answer's `X-IC-Receipt` header, from the value, a file, stdin or a response saved with `curl -i`. Adds `cryptography` as a dependency.
- `ic audit-events`: who changed what in the project, with `--action`, `--person`, `--since`, `--until`, `--limit` and `--all`.
- `ic volumes show`, `ic health`, and `ic ssh SERVER --status` (shows SSH access without opening it).
- `--wait` and `--timeout` on `ic volumes create`, `attach` and `detach`, and on `ic backups restore`.
- `--idempotency-key` on `ic volumes create` and `ic backups restore`.
- `--json` also works after the command's name, and covers `login`, `logout`, `ssh-keys delete` and `ssh --close`.
- `ic usage` lists the charges by SKU.

### Changed
- Exit codes tell failures apart: 3 not found, 4 conflict, 5 no credit, budget, quota or capacity, 6 too many requests, 7 `--wait` timed out, 8 needs a person's approval. They were all 1 before. Everything else is still 1, and wrong usage is still 2.
- With `--json`, errors are JSON on stderr, with the API's `details` when it gives any.
- Confirmation prompts go to stderr, so they never mix with the output.
- `--wait` stops when an action falls back to where it started, such as a resume with no free GPU, instead of waiting for the whole timeout.

### Fixed
- An error answer in a form `ic` doesn't know no longer crashes it.
- The package now says it needs Python 3.11. It claimed 3.10, where it never started.
- `ic --version` printed "Missing command".
- `ic login` and `ic logout` no longer crash on a machine without a keyring.

## 0.1.0

First public release.
