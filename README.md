# ic: the Infinite Compute command line


```bash
pipx install infinitecompute
ic login                      # paste an API key from the console (Account → API keys)
ic whoami
ic server-types
ic images --gpu h100
ic ssh-keys add laptop ~/.ssh/id_ed25519.pub
ic servers create train --type <server type> --image <image> --ssh-key laptop --wait
ic ssh train                  # opens SSH access if needed, then runs ssh
ic servers park train         # frees the GPU, keeps the disk
ic servers resume train --wait
ic volumes create data --size-gb 100 --site <site id> --wait
ic volumes attach <volume id> train --wait
ic backups list <volume id>
ic backups restore <backup id> --name data-restored --wait
ic usage --month 2026-10
ic audit-events --action server --since 2026-10-01   # needs a project owner's key
ic servers delete train
```

Every command takes `--json`, before or after its name (`ic servers list --json`). `ic --help`
and `ic <command> --help` list everything. The key comes from `INFINITECOMPUTE_API_KEY` if set, else the
OS keyring (`ic login` / `ic logout`). `--api-url` or `INFINITECOMPUTE_API_URL` overrides the
API address.

## Scripting

Results go to stdout; errors and prompts go to stderr. With `--json` an error is
`{"error": {"code", "message", "request_id"}}`, with the API's own error code when the API refused.

| Exit code | Meaning |
|---|---|
| 0 | Done |
| 1 | Refused or failed, for any reason without a code below (bad request, no permission, no network) |
| 2 | Wrong usage: an unknown command or a bad or missing option |
| 3 | Not found |
| 4 | Conflict: the resource is busy or in the wrong state |
| 5 | Out of credit, over quota, or no free capacity (including a resume that found no free GPU) |
| 6 | Too many requests |
| 7 | `--wait` gave up after `--timeout` seconds; the work may still finish |

Commands that create something send an `Idempotency-Key`. Pass your own with `--idempotency-key`
to make a retry from a script safe: the same key never creates a second server, volume or restore.

## Development

The API client in `src/infinitecompute/_api/` is generated from `openapi-v1.json`, the public
API contract (`/api/public/v1/openapi.json`). Never edit it by
hand: copy the new contract in and run `make generate`. The commands live in
`src/infinitecompute/cli.py`. A test fails when an operation in the contract has no command,
or a command has no `--json`.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
make test lint
```
