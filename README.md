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

## Jobs

A job runs one container on a GPU server that is removed when it's over. Jobs have to be turned on for
your project; until then every `ic jobs` command says that they aren't.

```bash
ic jobs quote train --image ghcr.io/lab/train:v1 --type <server type> --time-limit 2h   # starts nothing
ic jobs run train --image ghcr.io/lab/train:v1 --type <server type> --time-limit 2h --wait -- python train.py
ic jobs list --state running
ic jobs show <job id> --wait      # wait for a job that was already submitted
ic jobs logs <job id>             # the end of its output
ic jobs outputs <job id>          # the volume with its files, and how to get them
ic jobs cancel <job id>           # keeps the outputs so far
```

`ic jobs run` shows the price, the most the server can cost and when it can start, then asks. `--yes`
doesn't ask, and `--budget 25.00` shortens the time limit so the server never costs more. The container's
own arguments go after `--`. Files written to `/outputs` are on a volume that stays until you delete it.
Never pass secrets with `--env`: put them in a file on a volume and mount it with `--input`.

With `--wait`, `ic` follows the job until it's over and exits 0 only if it succeeded. While it waits in
line you see why. A job can also end as `result_unknown` (exit code 9): it ran, but how it ended couldn't
be read. If it finished, its result is in `ic-job-logs/<job id>/result.json` on its outputs volume.

If the answer to `ic jobs run` gets lost, the job may have started. `ic` never sends it again by itself: it
prints the `--idempotency-key` to repeat the command with, which can't start a second job. In a script,
pass your own key from the start.

## Receipts

When signed receipts are turned on, a successful model API answer carries one in its `X-IC-Receipt`
header. It names the request, the model, the site that served it, the site's country and who runs it.

```bash
curl -i https://api.infinitecompute.ai/v1/chat/completions ... > answer.txt
ic receipt verify --response answer.txt
ic receipt verify <header value>       # or --file FILE, or - to read stdin
```

`ic` checks the signature against the keys at
`https://api.infinitecompute.ai/.well-known/ic-receipt-keys.json`, and needs no API key. `--keys` takes
a saved copy of that file, or another `https://` address: a receipt is only as good as the keys you check
it with. For a request that was redirected or sent through a proxy, only the final response counts.

**What a valid receipt proves:** it's Infinite Compute's signed statement of which site served the
request, and nobody changed it.

**What it doesn't prove:**
- that the statement is true. It's our word, signed, not independent proof;
- anything about the answer's content. The receipt isn't tied to the text you got;
- how a stream ended. The receipt is made when the answer starts.

A receipt that fails any check exits 1 and prints only the reason. With `--json` the error's `code` tells
a bad receipt (`receipt_rejected`) from one that couldn't be checked (`unreachable`, `http_error`,
`bad_keys`). A response with no receipt, or no published keys, exits 3.

## Scripting

Results go to stdout; errors and prompts go to stderr. With `--json` an error is
`{"error": {"code", "message", "request_id"}}`, with the API's own error code when the API refused, and its
`details` when it gives any. A job that ended badly exits 1 with the code `job_failed`, `job_timed_out` or
`job_cancelled`, and the job itself is still on stdout. A lost answer to `ic jobs run` has
`"maybe_submitted": true` and the `idempotency_key`.

| Exit code | Meaning |
|---|---|
| 0 | Done |
| 1 | Refused or failed, for any reason without a code below (bad request, no permission, no network) |
| 2 | Wrong usage: an unknown command or a bad or missing option |
| 3 | Not found |
| 4 | Conflict: the resource is busy or in the wrong state |
| 5 | Out of credit, over budget or quota, or no free capacity (including a resume that found no free GPU) |
| 6 | Too many requests |
| 7 | `--wait` gave up after `--timeout` seconds; the work may still finish |
| 8 | A person has to approve this first; the message says what to do |
| 9 | The job is over, but how it ended isn't known |

Commands that create something send an `Idempotency-Key`. Pass your own with `--idempotency-key`
to make a retry from a script safe: the same key never creates a second server, volume, restore or job.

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
