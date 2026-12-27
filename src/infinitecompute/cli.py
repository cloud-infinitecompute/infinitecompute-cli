"""`ic`: the Infinite Compute command line.

A thin layer over the client generated from the public API contract
(`_api/`, from openapi-v1.json; regenerate with `make generate`). Every command
prints a table, or JSON with `--json` (before or after the command's name). Errors go
to stderr with the API's message and request id; the EXIT_* constants are the exit codes.

The API key comes from INFINITECOMPUTE_API_KEY, else the OS keyring (`ic login`).
"""

from __future__ import annotations

import datetime as dt
import functools
import inspect
import json
import os
import re
import shutil
import sys
import time
import typing
import uuid
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any, NoReturn

import httpx
import typer
from dateutil.parser import isoparse

from infinitecompute import __version__, receipts
from infinitecompute._api.api.audit import list_audit_events_audit_events_get
from infinitecompute._api.api.catalog import list_images_images_get, list_server_types_server_types_get
from infinitecompute._api.api.health import health_health_get
from infinitecompute._api.api.jobs import (
    cancel_job_jobs_job_id_cancel_post,
    get_job_jobs_job_id_get,
    job_logs_jobs_job_id_logs_get,
    job_outputs_jobs_job_id_outputs_get,
    list_jobs_jobs_get,
    quote_job_jobs_quote_post,
    submit_job_jobs_post,
)
from infinitecompute._api.api.keys import me_me_get
from infinitecompute._api.api.servers import (
    close_ssh_servers_server_id_ssh_delete,
    create_server_servers_post,
    create_ssh_key_ssh_keys_post,
    delete_server_servers_server_id_delete,
    delete_ssh_key_ssh_keys_name_delete,
    get_server_servers_server_id_get,
    get_ssh_servers_server_id_ssh_get,
    list_servers_servers_get,
    list_ssh_keys_ssh_keys_get,
    open_ssh_servers_server_id_ssh_put,
    server_action_servers_server_id_actions_post,
)
from infinitecompute._api.api.usage import get_usage_usage_get
from infinitecompute._api.api.volumes import (
    attach_volume_volumes_volume_id_attach_post,
    create_volume_volumes_post,
    delete_volume_volumes_volume_id_delete,
    detach_volume_volumes_volume_id_detach_post,
    get_volume_volumes_volume_id_get,
    list_backups_volumes_volume_id_backups_get,
    list_volumes_volumes_get,
    restore_backup_backups_backup_id_restore_post,
)
from infinitecompute._api.client import AuthenticatedClient, Client
from infinitecompute._api.models import (
    BackupRestore,
    ErrorResponse,
    JobRequest,
    ServerAction,
    ServerCreate,
    SshKeyCreate,
    VolumeAttach,
    VolumeCreate,
)

DEFAULT_API_URL = "https://cloud.infinitecompute.ai/api/public/v1"
KEY_ENV = "INFINITECOMPUTE_API_KEY"
URL_ENV = "INFINITECOMPUTE_API_URL"
KEYRING_SERVICE = "infinitecompute"
KEYRING_USER = "api-key"
PAGE = 200

# Exit codes. 2 (wrong usage) is the command-line parser's own.
EXIT_FAILED = 1  # refused or failed, for any reason without a code of its own
EXIT_NOT_FOUND = 3
EXIT_CONFLICT = 4  # the resource is busy or in the wrong state
EXIT_NO_CAPACITY = 5  # no credit, no budget, no quota or no free capacity
EXIT_RATE_LIMITED = 6
EXIT_TIMEOUT = 7  # --wait gave up; the work may still finish
EXIT_NEEDS_APPROVAL = 8  # a person has to approve this first
EXIT_RESULT_UNKNOWN = 9  # the job is over, but how it ended isn't known
EXIT_BY_CODE = {
    "not_found": EXIT_NOT_FOUND,
    "conflict": EXIT_CONFLICT,
    "insufficient_credit": EXIT_NO_CAPACITY,
    "budget_exceeded": EXIT_NO_CAPACITY,
    "quota_exceeded": EXIT_NO_CAPACITY,
    "capacity_unavailable": EXIT_NO_CAPACITY,
    "rate_limited": EXIT_RATE_LIMITED,
    "approval_required": EXIT_NEEDS_APPROVAL,
}

app = typer.Typer(help="Infinite Compute from the command line.", no_args_is_help=True)
servers_app = typer.Typer(help="GPU servers.", no_args_is_help=True)
volumes_app = typer.Typer(help="Volumes.", no_args_is_help=True)
backups_app = typer.Typer(help="Volume backups.", no_args_is_help=True)
jobs_app = typer.Typer(help="Containers that run once on a GPU server.", no_args_is_help=True)
ssh_keys_app = typer.Typer(help="Your SSH keys.", no_args_is_help=True)
receipt_app = typer.Typer(help="Signed receipts of model API answers.", no_args_is_help=True)
app.add_typer(servers_app, name="servers")
app.add_typer(volumes_app, name="volumes")
app.add_typer(backups_app, name="backups")
app.add_typer(jobs_app, name="jobs")
app.add_typer(ssh_keys_app, name="ssh-keys")
app.add_typer(receipt_app, name="receipt")


class State:
    api_url: str = DEFAULT_API_URL
    as_json: bool = False
    transport: httpx.BaseTransport | None = None  # tests inject a mock transport


state = State()


def _print_version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(
    api_url: str = typer.Option(None, "--api-url", envvar=URL_ENV, help="API base URL"),
    as_json: bool = typer.Option(False, "--json", help="Print JSON instead of tables"),
    version: bool = typer.Option(
        False, "--version", help="Print the version", is_eager=True, callback=_print_version
    ),
) -> None:
    state.api_url = (api_url or DEFAULT_API_URL).rstrip("/")
    state.as_json = as_json


# --- plumbing ---------------------------------------------------------------------------


def command(group: typer.Typer, name: str | None = None, **settings: Any) -> Callable[[Any], Any]:
    """`group.command(name)`, plus a `--json` option, so it also works after the command's name."""

    def register(fn: Any) -> Any:
        hints = typing.get_type_hints(fn)
        params = [
            p.replace(annotation=hints.get(p.name, p.annotation))
            for p in inspect.signature(fn).parameters.values()
        ]
        option = inspect.Parameter(
            "json_output",
            inspect.Parameter.KEYWORD_ONLY,
            default=typer.Option(False, "--json", help="Print JSON instead of a table"),
            annotation=bool,
        )

        @functools.wraps(fn)
        def run_command(*args: Any, json_output: bool = False, **kwargs: Any) -> Any:
            state.as_json = state.as_json or json_output
            return fn(*args, **kwargs)

        run_command.__signature__ = inspect.Signature([*params, option])  # type: ignore[attr-defined]
        run_command.__annotations__ = {**hints, "json_output": bool}
        group.command(name, **settings)(run_command)
        return fn

    return register


def fail(
    message: str,
    exit_code: int = EXIT_FAILED,
    code: str = "failed",
    request_id: str | None = None,
    **more: Any,
) -> NoReturn:
    """Print the error to stderr (as JSON with --json, `more` included) and exit."""
    if state.as_json:
        error = {"code": code, "message": message, "request_id": request_id, **more}
        typer.echo(json.dumps({"error": error}, indent=2), err=True)
    else:
        typer.echo(f"error: {message}" + (f" ({code}, request {request_id})" if request_id else ""), err=True)
    raise typer.Exit(exit_code)


def done(message: str, result: dict[str, Any]) -> None:
    """The answer of a command that has no resource to show."""
    typer.echo(json.dumps(result, indent=2) if state.as_json else message)


def api_key() -> str:
    key = os.environ.get(KEY_ENV, "").strip()
    if key:
        return key
    try:
        import keyring

        key = (keyring.get_password(KEYRING_SERVICE, KEYRING_USER) or "").strip()
    except Exception:  # noqa: BLE001 - no keyring backend on this machine
        key = ""
    if not key:
        fail(f"no API key: run `ic login`, or set {KEY_ENV}", code="no_api_key")
    return key


def client(anonymous: bool = False) -> AuthenticatedClient | Client:
    headers = {"User-Agent": f"infinitecompute-cli/{__version__}"}
    timeout = httpx.Timeout(60.0)
    c: AuthenticatedClient | Client
    if anonymous:
        c = Client(base_url=state.api_url, headers=headers, timeout=timeout)
    else:
        c = AuthenticatedClient(base_url=state.api_url, token=api_key(), headers=headers, timeout=timeout)
    if state.transport is not None:
        auth = {} if anonymous else {"Authorization": f"Bearer {api_key()}"}
        c.set_httpx_client(httpx.Client(base_url=state.api_url, headers=auth, transport=state.transport))
    return c


class ApiError(Exception):
    """A request that failed. `maybe_done`: it may have been carried out all the same."""

    def __init__(
        self,
        message: str,
        code: str,
        request_id: str | None = None,
        maybe_done: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message, self.code, self.request_id = message, code, request_id
        self.maybe_done = maybe_done
        self.more = {"details": details} if details else {}

    def fail(self) -> NoReturn:
        exit_code = EXIT_BY_CODE.get(self.code, EXIT_FAILED)
        fail(self.message, exit_code, self.code, self.request_id, **self.more)


def request(fn: Any, anonymous: bool = False, **kwargs: Any) -> Any:
    """Run a generated endpoint. Raises ApiError, with the API's own code and message if it has them."""
    try:
        resp = fn.sync_detailed(client=client(anonymous), **kwargs)
    except httpx.HTTPError as e:
        never_sent = isinstance(e, httpx.ConnectError | httpx.ConnectTimeout)
        message = f"can't reach the API at {state.api_url}: {type(e).__name__}"
        raise ApiError(message, "unreachable", maybe_done=not never_sent) from None
    except ValueError:
        message = "the API answered with something that isn't JSON; try again later"
        raise ApiError(message, "bad_response", maybe_done=True) from None
    except (AttributeError, KeyError, TypeError):
        message = "the API's answer isn't one this version of ic can read"
        raise ApiError(message, "bad_response", maybe_done=True) from None
    status = int(resp.status_code)
    if status >= 400:
        try:
            err = json.loads(resp.content)["error"]
            message, code, request_id = err["message"], err["code"], err["request_id"]
        except (ValueError, KeyError, TypeError):
            raise ApiError(f"HTTP {status}", "http_error", maybe_done=status >= 500) from None
        wait = resp.headers.get("retry-after")
        if code == "rate_limited" and wait:
            message = f"{message} Try again in {wait} s."
        raise ApiError(message, code, request_id, code == "internal", err.get("details"))
    if isinstance(resp.parsed, ErrorResponse):
        raise ApiError(f"unexpected HTTP {status}", "bad_response", maybe_done=True)
    return resp.parsed


def call(fn: Any, anonymous: bool = False, **kwargs: Any) -> Any:
    """`request()`, but on an error print the API's message and exit (EXIT_BY_CODE)."""
    try:
        return request(fn, anonymous, **kwargs)
    except ApiError as e:
        e.fail()


def as_dict(obj: Any) -> Any:
    if obj is None:
        return None
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return obj


def all_pages(fn: Any, at_most: int | None = None, ask: Any = call, **kwargs: Any) -> list[dict[str, Any]]:
    """Every item of a list, or the first `at_most`. `ask` makes the requests."""
    out: list[dict[str, Any]] = []
    cursor = None
    while True:
        limit = PAGE if at_most is None else min(PAGE, at_most - len(out))
        page = ask(fn, limit=limit, cursor=cursor, **kwargs) if cursor else ask(fn, limit=limit, **kwargs)
        out.extend(as_dict(x) for x in page.data)
        cursor = page.next_cursor if isinstance(page.next_cursor, str) else None
        if not cursor or (at_most is not None and len(out) >= at_most):
            return out


def _cell(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(_cell(v) for v in value) or "-"
    if isinstance(value, dict):
        return str(value.get("name") or value.get("id") or json.dumps(value))
    return str(value)


def show(rows: Any, columns: Sequence[tuple]) -> None:
    """rows: a dict or a list of dicts; columns: (header, getter or key)."""
    if state.as_json:
        typer.echo(json.dumps(rows, indent=2, default=str))
        return
    items = rows if isinstance(rows, list) else [rows]
    if not items:
        typer.echo("(none)")
        return
    table = [[h for h, _ in columns]]
    for r in items:
        table.append([_cell(g(r) if callable(g) else r.get(g)) for _, g in columns])
    widths = [max(len(row[i]) for row in table) for i in range(len(columns))]
    for row in table:
        typer.echo("  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip())


def find_server(ref: str) -> dict[str, Any]:
    """A server by id or exact name."""
    servers = all_pages(list_servers_servers_get)
    hits = [s for s in servers if ref in (s["id"], s.get("name"))]
    if not hits:
        fail(f"no server {ref!r}", EXIT_NOT_FOUND, "not_found")
    if len(hits) > 1:
        fail(f"several servers are called {ref!r}; use its id", code="ambiguous")
    return hits[0]


STEADY = {"active", "stopped", "parked"}


def wait_for(
    get: Callable[[], dict[str, Any]], want: Iterable[str], timeout: int, before: str | None = None
) -> dict[str, Any]:
    """Poll until the status is one of `want`. An action that ends back in the status it
    started from (`before`) failed: a resume with no free GPU, for example."""
    want = set(want)
    deadline = time.monotonic() + timeout
    unchanged = 0
    moved = False
    while True:
        item = get()
        status = item.get("status")
        if status in want:
            return item
        if status == "error":
            fail(f"failed: {item.get('error_reason') or 'error'}")
        if status == before and status in STEADY:
            unchanged += 1
            if moved or unchanged >= 3:
                if status == "parked":
                    fail(
                        "the server is still parked: there may be no free GPU of its type. Try again later",
                        EXIT_NO_CAPACITY,
                        "capacity_unavailable",
                    )
                fail(f"the server went back to {status}")
        else:
            moved = True
        if time.monotonic() > deadline:
            fail(f"still {status} after {timeout} s", EXIT_TIMEOUT, "timeout")
        time.sleep(5)


# --- account -----------------------------------------------------------------------------


@command(app)
def login(
    key: str = typer.Option(..., prompt="API key", hide_input=True, help="ic_ck_... from the console"),
) -> None:
    """Check an API key and store it in the OS keyring."""
    import keyring
    from keyring.errors import KeyringError

    key = key.strip()
    os.environ[KEY_ENV] = key
    me = as_dict(call(me_me_get))
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key)
    except KeyringError:
        fail(f"the key works, but there's no keyring here to store it in: set {KEY_ENV}", code="no_keyring")
    done(f"Logged in as {me['user']['name']} (key {me['key']['prefix']}, {me['key']['scope']}).", me)


@command(app)
def logout() -> None:
    """Remove the stored API key from the OS keyring."""
    import keyring
    from keyring.errors import KeyringError

    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)
    except KeyringError:
        pass  # nothing stored, or no keyring on this machine
    done("Logged out.", {"logged_out": True})


@command(app)
def whoami() -> None:
    """The project, person and key behind your API key."""
    me = as_dict(call(me_me_get))
    show(
        me,
        [
            ("PROJECT", "project_id"),
            ("USER", lambda r: r["user"]["name"]),
            ("KEY", lambda r: r["key"]["prefix"]),
            ("SCOPE", lambda r: r["key"]["scope"]),
            ("EXPIRES", lambda r: r["key"]["expires_at"]),
        ],
    )


@command(app)
def health() -> None:
    """Is the API answering? Needs no API key."""
    show(as_dict(call(health_health_get, anonymous=True)), [("STATUS", "status"), ("VERSION", "version")])


# --- catalog -----------------------------------------------------------------------------


@command(app, "server-types")
def server_types() -> None:
    """Server types your project can launch."""
    rows = all_pages(list_server_types_server_types_get)
    show(
        rows,
        [
            ("NAME", "name"),
            ("GPU", lambda r: f"{r['gpu']['count']}x {r['gpu']['name']}" if r.get("gpu") else "CPU"),
            ("VCPUS", "vcpus"),
            ("RAM_GB", "ram_gb"),
            ("SITE", "site"),
            (
                "PRICE/H",
                lambda r: f"{r['price']['amount']} {r['price']['currency']}" if r.get("price") else None,
            ),
        ],
    )


@command(app)
def images(
    gpu: str | None = typer.Option(None, "--gpu", help="Only images for this GPU model, or none"),
) -> None:
    """Images you can launch from."""
    rows = all_pages(list_images_images_get)
    if gpu:
        rows = [r for r in rows if gpu.lower() in r.get("gpu_models", [])]
    show(
        rows,
        [
            ("NAME", "name"),
            ("ID", "id"),
            ("GPU_MODELS", "gpu_models"),
            ("MIN_DISK_GB", "min_disk_gb"),
            ("LOGIN", "login_user"),
        ],
    )


# --- SSH keys ----------------------------------------------------------------------------

KEY_COLUMNS = [("NAME", "name"), ("FINGERPRINT", "fingerprint")]


@command(ssh_keys_app, "list")
def ssh_keys_list() -> None:
    """Your SSH keys."""
    show(all_pages(list_ssh_keys_ssh_keys_get), KEY_COLUMNS)


@command(ssh_keys_app, "add")
def ssh_keys_add(
    name: str,
    public_key_file: typer.FileText = typer.Argument(..., help="Your .pub file"),
) -> None:
    """Add an SSH public key (OpenSSH format)."""
    text = public_key_file.read().strip()
    if "PRIVATE KEY" in text:
        fail("that's a private key: give the .pub file", code="private_key")
    key = call(create_ssh_key_ssh_keys_post, body=SshKeyCreate(name=name, public_key=text))
    show(as_dict(key), KEY_COLUMNS)


@command(ssh_keys_app, "delete")
def ssh_keys_delete(name: str) -> None:
    """Remove one of your SSH keys."""
    call(delete_ssh_key_ssh_keys_name_delete, name=name)
    done(f"Deleted SSH key {name}.", {"name": name, "deleted": True})


# --- servers -----------------------------------------------------------------------------

SERVER_COLUMNS = [
    ("NAME", "name"),
    ("ID", "id"),
    ("STATUS", "status"),
    ("TYPE", "server_type"),
    ("SITE", "site"),
    ("IP", lambda r: [a["ip"] for a in r.get("addresses") or []]),
]


def _server(server_id: str) -> dict[str, Any]:
    return as_dict(call(get_server_servers_server_id_get, server_id=server_id))


@command(servers_app, "list")
def servers_list() -> None:
    """The project's servers, newest first."""
    show(all_pages(list_servers_servers_get), SERVER_COLUMNS)


@command(servers_app, "show")
def servers_show(server: str) -> None:
    """One server, by name or id."""
    show(_server(find_server(server)["id"]), SERVER_COLUMNS + [("ERROR", "error_reason")])


@command(servers_app, "create")
def servers_create(
    name: str,
    server_type: str = typer.Option(..., "--type", help="A server type's name (ic server-types)"),
    image: str = typer.Option(..., "--image", help="Image name or id (ic images)"),
    ssh_key: str = typer.Option(..., "--ssh-key", help="One of your SSH keys (ic ssh-keys list)"),
    disk_gb: int | None = typer.Option(None, "--disk-gb", help="System disk size (default 50)"),
    user_data: typer.FileText | None = typer.Option(None, "--user-data", help="cloud-init file"),
    keep_disk: bool = typer.Option(False, "--keep-disk", help="Keep the system disk when deleted"),
    wait: bool = typer.Option(False, "--wait", help="Wait until the server is active"),
    timeout: int = typer.Option(1200, "--timeout", help="Seconds to wait"),
    idempotency_key: str | None = typer.Option(None, "--idempotency-key", help="Default: random"),
) -> None:
    """Launch a server. Safe to retry with the same --idempotency-key."""
    body = ServerCreate(
        name=name,
        server_type=server_type,
        image=image,
        ssh_key=ssh_key,
        delete_disk_with_server=not keep_disk,
    )
    if disk_gb is not None:
        body.disk_gb = disk_gb
    if user_data is not None:
        body.user_data = user_data.read()
    key = idempotency_key or f"ic-cli-{uuid.uuid4()}"
    created = as_dict(call(create_server_servers_post, body=body, idempotency_key=key))
    if wait:
        created = wait_for(lambda: _server(created["id"]), {"active"}, timeout)
    show(created, SERVER_COLUMNS)


def _action(
    server: str,
    action: str,
    hard: bool = False,
    wait_status: str | None = None,
    wait: bool = False,
    timeout: int = 1200,
) -> None:
    found = find_server(server)
    sid = found["id"]
    body = ServerAction(action=action)
    if hard:
        body.hard = True
    out = as_dict(call(server_action_servers_server_id_actions_post, server_id=sid, body=body))
    if wait and wait_status:
        out = wait_for(lambda: _server(sid), {wait_status}, timeout, before=found["status"])
    show(out, SERVER_COLUMNS)


WAIT = typer.Option(False, "--wait", help="Wait until it's done")
TIMEOUT = typer.Option(1200, "--timeout", help="Seconds to wait")
IDEMPOTENCY_KEY = typer.Option(None, "--idempotency-key", help="Default: random")


@command(servers_app, "start")
def servers_start(server: str, wait: bool = WAIT, timeout: int = TIMEOUT) -> None:
    """Start a stopped server."""
    _action(server, "start", wait_status="active", wait=wait, timeout=timeout)


@command(servers_app, "stop")
def servers_stop(server: str, wait: bool = WAIT, timeout: int = TIMEOUT) -> None:
    """Stop a server (it keeps its GPU and stays billed; park to release it)."""
    _action(server, "stop", wait_status="stopped", wait=wait, timeout=timeout)


@command(servers_app, "reboot")
def servers_reboot(
    server: str, hard: bool = typer.Option(False, "--hard"), wait: bool = WAIT, timeout: int = TIMEOUT
) -> None:
    """Reboot a server."""
    _action(server, "reboot", hard=hard, wait_status="active", wait=wait, timeout=timeout)


@command(servers_app, "park")
def servers_park(server: str, wait: bool = WAIT, timeout: int = TIMEOUT) -> None:
    """Park a server: frees the GPU and stops GPU billing, keeps the disk."""
    _action(server, "park", wait_status="parked", wait=wait, timeout=timeout)


@command(servers_app, "resume")
def servers_resume(server: str, wait: bool = WAIT, timeout: int = TIMEOUT) -> None:
    """Resume a parked server."""
    _action(server, "resume", wait_status="active", wait=wait, timeout=timeout)


@command(servers_app, "delete")
def servers_delete(server: str, yes: bool = typer.Option(False, "--yes", "-y", help="Don't ask")) -> None:
    """Delete a server."""
    s = find_server(server)
    if not yes:
        typer.confirm(f"Delete server {s['name']} ({s['id']})?", abort=True, err=True)
    show(as_dict(call(delete_server_servers_server_id_delete, server_id=s["id"])), SERVER_COLUMNS)


@command(app, context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def ssh(
    ctx: typer.Context,
    server: str,
    identity: str | None = typer.Option(None, "-i", help="Private key file for ssh"),
    close: bool = typer.Option(False, "--close", help="Close SSH access instead"),
    status: bool = typer.Option(False, "--status", help="Show SSH access, without opening it"),
) -> None:
    """SSH into a server: opens access if needed, then runs ssh. Extra args go to ssh."""
    sid = find_server(server)["id"]
    if close:
        closed = as_dict(call(close_ssh_servers_server_id_ssh_delete, server_id=sid))
        done("SSH access closed.", closed)
        return
    access = as_dict(call(get_ssh_servers_server_id_ssh_get, server_id=sid))
    if status:
        show(access, [("STATE", "state"), ("COMMAND", "command")])
        return
    if access.get("state") != "open":
        access = as_dict(call(open_ssh_servers_server_id_ssh_put, server_id=sid))
        typer.echo("SSH access opened; it can take up to a minute to answer.", err=True)
    argv = ["ssh", "-p", str(access["port"])]
    if identity:
        argv += ["-i", identity]
    argv += [*ctx.args, f"{access['user']}@{access['host']}"]
    if state.as_json:
        typer.echo(json.dumps({**access, "argv": argv}, indent=2))
        return
    exe = shutil.which("ssh")
    if not exe:
        fail("ssh isn't installed: " + " ".join(argv), code="no_ssh")
    os.execv(exe, argv)


# --- volumes and backups -----------------------------------------------------------------

VOLUME_COLUMNS = [
    ("NAME", "name"),
    ("ID", "id"),
    ("SIZE_GB", "size_gb"),
    ("STATUS", "status"),
    ("SITE", "site"),
    ("ATTACHED_TO", "attached_to"),
]


@command(volumes_app, "list")
def volumes_list() -> None:
    """The project's volumes."""
    show(all_pages(list_volumes_volumes_get), VOLUME_COLUMNS)


def _volume(volume_id: str) -> dict[str, Any]:
    return as_dict(call(get_volume_volumes_volume_id_get, volume_id=volume_id))


@command(volumes_app, "show")
def volumes_show(volume_id: str) -> None:
    """One volume."""
    show(_volume(volume_id), VOLUME_COLUMNS)


@command(volumes_app, "create")
def volumes_create(
    name: str,
    size_gb: int = typer.Option(..., "--size-gb"),
    site: str = typer.Option(..., "--site", help="Site id (see ic server-types)"),
    wait: bool = WAIT,
    timeout: int = TIMEOUT,
    idempotency_key: str | None = IDEMPOTENCY_KEY,
) -> None:
    """Create an empty volume at a site. Safe to retry with the same --idempotency-key."""
    body = VolumeCreate(name=name, size_gb=size_gb, site=site)
    key = idempotency_key or f"ic-cli-{uuid.uuid4()}"
    out = as_dict(call(create_volume_volumes_post, body=body, idempotency_key=key))
    if wait:
        out = wait_for(lambda: _volume(out["id"]), {"available"}, timeout)
    show(out, VOLUME_COLUMNS)


@command(volumes_app, "delete")
def volumes_delete(volume_id: str, yes: bool = typer.Option(False, "--yes", "-y")) -> None:
    """Delete a volume (detach it first)."""
    if not yes:
        typer.confirm(f"Delete volume {volume_id}?", abort=True, err=True)
    show(as_dict(call(delete_volume_volumes_volume_id_delete, volume_id=volume_id)), VOLUME_COLUMNS)


@command(volumes_app, "attach")
def volumes_attach(volume_id: str, server: str, wait: bool = WAIT, timeout: int = TIMEOUT) -> None:
    """Attach a volume to a server at the same site."""
    sid = find_server(server)["id"]
    body = VolumeAttach(server_id=sid)
    out = as_dict(call(attach_volume_volumes_volume_id_attach_post, volume_id=volume_id, body=body))
    if wait:
        out = wait_for(lambda: _volume(volume_id), {"in_use"}, timeout)
    show(out, VOLUME_COLUMNS)


@command(volumes_app, "detach")
def volumes_detach(volume_id: str, wait: bool = WAIT, timeout: int = TIMEOUT) -> None:
    """Detach a volume from its server."""
    out = as_dict(call(detach_volume_volumes_volume_id_detach_post, volume_id=volume_id))
    if wait:
        out = wait_for(lambda: _volume(volume_id), {"available"}, timeout)
    show(out, VOLUME_COLUMNS)


@command(backups_app, "list")
def backups_list(volume_id: str) -> None:
    """Backups of a volume."""
    rows = all_pages(list_backups_volumes_volume_id_backups_get, volume_id=volume_id)
    show(
        rows,
        [
            ("NAME", "name"),
            ("ID", "id"),
            ("STATUS", "status"),
            ("SIZE_GB", "size_gb"),
            ("INCREMENTAL", "incremental"),
            ("TAKEN", "data_timestamp"),
        ],
    )


@command(backups_app, "restore")
def backups_restore(
    backup_id: str,
    name: str | None = typer.Option(None, "--name", help="Name of the new volume"),
    wait: bool = WAIT,
    timeout: int = TIMEOUT,
    idempotency_key: str | None = IDEMPOTENCY_KEY,
) -> None:
    """Restore a backup into a new volume on the backup's site."""
    body = BackupRestore()
    if name:
        body.name = name
    key = idempotency_key or f"ic-cli-{uuid.uuid4()}"
    out = as_dict(
        call(
            restore_backup_backups_backup_id_restore_post,
            backup_id=backup_id,
            body=body,
            idempotency_key=key,
        )
    )
    if wait:
        out = wait_for(lambda: _volume(out["id"]), {"available"}, timeout)
    show(out, VOLUME_COLUMNS)


# --- jobs --------------------------------------------------------------------------------

JOB_COLUMNS = [
    ("ID", "id"),
    ("NAME", "name"),
    ("STATE", "state"),
    ("TYPE", "server_type"),
    ("SITE", "site"),
    ("MAX_COST", lambda r: f"{r['max_cost']} {r['currency']}"),
    ("CREATED", "created_at"),
]
JOB_DETAILS = [
    *JOB_COLUMNS,
    ("EXIT_CODE", "exit_code"),
    ("OUTPUTS_VOLUME", "outputs_volume_id"),
    ("REASON", "reason"),
]
# How a job can end other than well: the exit code, and the words for it.
JOB_ENDS = {
    "failed": (EXIT_FAILED, "failed"),
    "timed_out": (EXIT_FAILED, "ran into its time limit"),
    "cancelled": (EXIT_FAILED, "was cancelled"),
    "result_unknown": (EXIT_RESULT_UNKNOWN, "is over, but how it ended isn't known"),
}
JOB_POLL_S = 10
JOB_SILENCE_S = 600  # a wait survives this long without an answer from the API
UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def _jobs_off() -> bool:
    """Are jobs off for this project? Then even the list isn't there."""
    try:
        request(list_jobs_jobs_get, limit=1)
    except ApiError as e:
        return e.code == "not_found"
    return False


def _job_error(e: ApiError, job_id: str | None = None) -> NoReturn:
    """The API answers "not found" for jobs that are off and for a job that isn't there."""
    if e.code != "not_found":
        e.fail()
    if job_id is None or _jobs_off():
        fail("jobs aren't turned on for this project", code="jobs_off", request_id=e.request_id)
    fail(f"no job {job_id!r}", EXIT_NOT_FOUND, "not_found", e.request_id)


def _jobs_call(fn: Any, **kwargs: Any) -> Any:
    try:
        return request(fn, **kwargs)
    except ApiError as e:
        _job_error(e, kwargs.get("job_id"))


def _seconds(value: str) -> int:
    parts = re.fullmatch(r"(\d{1,9})([smhd])", value.strip())
    if parts is None:
        raise typer.BadParameter(
            f"{value!r}: use a number and a unit: 45m, 2h or 1d", param_hint="--time-limit"
        )
    return int(parts[1]) * UNITS[parts[2]]


def _duration(seconds: int) -> str:
    out = ""
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        n, seconds = divmod(seconds, size)
        out += f"{n}{unit}" if n else ""
    return out or "0s"


def _pairs(values: list[str] | None, option: str, form: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for value in values or []:
        name, equals, rest = value.partition("=")
        # The value isn't repeated: it could be a secret given by mistake.
        if not name or not equals:
            raise typer.BadParameter(f"use {form}", param_hint=option)
        if name in out:
            raise typer.BadParameter(f"{name} is given twice", param_hint=option)
        out[name] = rest
    return out


def _script(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return path.read_bytes().decode()
    except OSError as e:
        raise typer.BadParameter(f"can't read {path}: {e.strerror}", param_hint="--script") from None
    except UnicodeDecodeError:
        raise typer.BadParameter(f"{path} isn't a text file (UTF-8)", param_hint="--script") from None


def _job_request(
    name: str,
    command: list[str] | None,
    image: str,
    server_type: str,
    time_limit: str,
    budget: str | None,
    env: list[str] | None,
    script: Path | None,
    inputs: list[str] | None,
    outputs_gb: int | None,
    outputs_volume: str | None,
    disk_gb: int | None,
    ssh_key: str | None,
) -> JobRequest:
    if outputs_gb is not None and outputs_volume is not None:
        raise typer.BadParameter(
            "give the size of a new volume or a volume you have, not both", param_hint="--outputs-gb"
        )
    volumes = _pairs(inputs, "--input", "NAME=VOLUME_ID")
    body = {
        "name": name,
        "container_image": image,
        "server_type": server_type,
        "time_limit_seconds": _seconds(time_limit),
        "command": command or None,
        "budget": budget,
        "env": _pairs(env, "--env", "NAME=VALUE") or None,
        "script": _script(script),
        "inputs": [{"name": n, "volume_id": v} for n, v in volumes.items()] or None,
        "outputs_gb": outputs_gb,
        "outputs_volume_id": outputs_volume,
        "disk_gb": disk_gb,
        "ssh_key": ssh_key,
    }
    return JobRequest.from_dict({k: v for k, v in body.items() if v is not None})


def _quote_text(q: dict[str, Any]) -> str:
    money = q["currency"]
    limit = _duration(q["time_limit_seconds"]) + (" (your budget)" if q["limited_by_budget"] else "")
    return (
        f"{q['gpus']}x {q['gpu_model']} at {q['site']['name']}: {q['hourly_price']} {money} an hour, "
        f"at most {q['max_cost']} {money} for {limit}.\n{q['earliest_start']['message']}"
    )


def _submit(body: JobRequest, key: str) -> dict[str, Any]:
    """Submit once. When the answer is lost, say how to ask again without starting a second job."""
    try:
        return as_dict(request(submit_job_jobs_post, body=body, idempotency_key=key))
    except ApiError as e:
        if not e.maybe_done:
            _job_error(e)
        why, code, request_id = e.message, e.code, e.request_id
    except KeyboardInterrupt:
        why, code, request_id = "interrupted", "interrupted", None
    fail(
        f"{why}\nThe job may have been submitted all the same. To find out, repeat this command with "
        f"--yes --idempotency-key {key} (within 24 hours): that never starts a second job. "
        "Without that key it can.",
        code=code,
        request_id=request_id,
        maybe_submitted=True,
        idempotency_key=key,
    )


def _over(job: dict[str, Any]) -> bool:
    """Also true for a final state that this version doesn't know: only those have an end."""
    return job["state"] in JOB_ENDS or job["state"] == "succeeded" or bool(job.get("ended_at"))


def _progress(job: dict[str, Any]) -> str:
    out = job["state"]
    if job.get("step"):
        out += f" ({job['step']})"
    if job.get("jobs_ahead"):
        out += f", {job['jobs_ahead']} ahead"
    return out + (f": {job['reason']}" if job.get("reason") else "")


def _wait_job(job: dict[str, Any], timeout: int) -> dict[str, Any]:
    """Poll until the job is over, and say what it's doing. Short trouble doesn't end the wait."""
    job_id = job["id"]
    goes_on = f"Job {job_id} isn't affected; `ic jobs show {job_id} --wait` waits again."
    deadline = time.monotonic() + timeout
    heard = time.monotonic()
    told = None
    try:
        while not _over(job):
            now = _progress(job)
            if now != told and not state.as_json:
                typer.echo(now, err=True)
            told = now
            if time.monotonic() > deadline:
                fail(f"after {timeout} s still {now}\n{goes_on}", EXIT_TIMEOUT, "timeout", job_id=job_id)
            time.sleep(JOB_POLL_S)
            try:
                job = as_dict(request(get_job_jobs_job_id_get, job_id=job_id))
                heard = time.monotonic()
            except ApiError as e:
                passing = e.code in ("unreachable", "bad_response", "http_error", "internal", "rate_limited")
                if not passing or time.monotonic() - heard > JOB_SILENCE_S:
                    exit_code = EXIT_BY_CODE.get(e.code, EXIT_FAILED)
                    fail(f"{e.message}\n{goes_on}", exit_code, e.code, e.request_id, job_id=job_id)
    except KeyboardInterrupt:
        fail(f"stopped waiting\n{goes_on}", code="interrupted", job_id=job_id)
    return job


def _show_ended(job: dict[str, Any], fine: Iterable[str] = ("succeeded",)) -> None:
    """Show a job that is over. Unless it ended in a `fine` state, explain and exit with its code."""
    show(job, JOB_DETAILS)
    how = job["state"]
    if how in fine:
        return
    newer = f"ended as {how!r}, which this version of ic doesn't know"
    exit_code, words = JOB_ENDS.get(how, (EXIT_RESULT_UNKNOWN, newer))
    message = f"job {job['id']} {words}"
    if job.get("exit_code") is not None:
        message += f" (the container's exit code: {job['exit_code']})"
    more = {"job_id": job["id"]}
    if exit_code != EXIT_RESULT_UNKNOWN:
        message += f". {job['reason']}" if job.get("reason") else ""
    elif job.get("outputs_volume_id"):  # the reason is in what was just shown
        result = f"ic-job-logs/{job['id']}/result.json"
        volume = job["outputs_volume_id"]
        message += f"\nIf it finished, its result is in {result} on the outputs volume {volume}. "
        message += f"`ic jobs outputs {job['id']}` says how to get it."
        more |= {"result_file": result, "outputs_volume_id": volume}
    fail(message, exit_code, f"job_{how}", **more)


JOB_COMMAND = typer.Argument(None, help="The container's command, after --. Default: the image's own")
JOB_IMAGE = typer.Option(..., "--image", help="Container image anyone can pull: ghcr.io/lab/train:v1")
JOB_TYPE = typer.Option(..., "--type", help="A GPU server type's name (ic server-types)")
JOB_TIME_LIMIT = typer.Option(..., "--time-limit", help="Longest its server may exist: 45m, 2h, 1d")
JOB_BUDGET = typer.Option(None, "--budget", help="Most it may cost, e.g. 25.00; shortens the time limit")
JOB_ENV = typer.Option(None, "--env", help="NAME=VALUE, repeatable. Never secrets: they stay readable")
JOB_SCRIPT = typer.Option(None, "--script", help="A text file for the container, at /job/script")
JOB_INPUT = typer.Option(None, "--input", help="NAME=VOLUME_ID, repeatable: read-only at /inputs/NAME")
JOB_OUTPUTS_GB = typer.Option(None, "--outputs-gb", help="Size of the new volume at /outputs (default 50)")
JOB_OUTPUTS_VOLUME = typer.Option(None, "--outputs-volume", help="Use this volume for /outputs instead")
JOB_DISK_GB = typer.Option(None, "--disk-gb", help="System disk, which holds the image (default 100)")
JOB_SSH_KEY = typer.Option(None, "--ssh-key", help="One of your SSH keys, to log in while it runs")
JOB_WAIT = typer.Option(False, "--wait", help="Wait until the job is over")
JOB_TIMEOUT = typer.Option(7 * 86400, "--timeout", help="Seconds to wait")


@command(jobs_app, "quote")
def jobs_quote(
    name: str,
    command: list[str] | None = JOB_COMMAND,
    image: str = JOB_IMAGE,
    server_type: str = JOB_TYPE,
    time_limit: str = JOB_TIME_LIMIT,
    budget: str | None = JOB_BUDGET,
    env: list[str] | None = JOB_ENV,
    script: Path | None = JOB_SCRIPT,
    inputs: list[str] | None = JOB_INPUT,
    outputs_gb: int | None = JOB_OUTPUTS_GB,
    outputs_volume: str | None = JOB_OUTPUTS_VOLUME,
    disk_gb: int | None = JOB_DISK_GB,
    ssh_key: str | None = JOB_SSH_KEY,
) -> None:
    """What a job would cost at most and when it could start. Starts nothing."""
    body = _job_request(
        name, command, image, server_type, time_limit, budget, env, script, inputs,
        outputs_gb, outputs_volume, disk_gb, ssh_key,
    )  # fmt: skip
    show(
        as_dict(_jobs_call(quote_job_jobs_quote_post, body=body)),
        [
            ("MAX_COST", lambda r: f"{r['max_cost']} {r['currency']}"),
            ("PRICE/H", lambda r: f"{r['hourly_price']} {r['currency']}"),
            ("TIME_LIMIT", lambda r: _duration(r["time_limit_seconds"])),
            ("GPU", lambda r: f"{r['gpus']}x {r['gpu_model']}"),
            ("SITE", "site"),
            ("START", lambda r: r["earliest_start"]["message"]),
        ],
    )


@command(jobs_app, "run")
def jobs_run(
    name: str,
    command: list[str] | None = JOB_COMMAND,
    image: str = JOB_IMAGE,
    server_type: str = JOB_TYPE,
    time_limit: str = JOB_TIME_LIMIT,
    budget: str | None = JOB_BUDGET,
    env: list[str] | None = JOB_ENV,
    script: Path | None = JOB_SCRIPT,
    inputs: list[str] | None = JOB_INPUT,
    outputs_gb: int | None = JOB_OUTPUTS_GB,
    outputs_volume: str | None = JOB_OUTPUTS_VOLUME,
    disk_gb: int | None = JOB_DISK_GB,
    ssh_key: str | None = JOB_SSH_KEY,
    yes: bool = typer.Option(False, "--yes", "-y", help="Don't ask"),
    wait: bool = JOB_WAIT,
    timeout: int = JOB_TIMEOUT,
    idempotency_key: str | None = IDEMPOTENCY_KEY,
) -> None:
    """Run a container on a GPU server that is removed afterwards. Shows the price and asks first.

    Safe to retry with the same --idempotency-key.
    """
    body = _job_request(
        name, command, image, server_type, time_limit, budget, env, script, inputs,
        outputs_gb, outputs_volume, disk_gb, ssh_key,
    )  # fmt: skip
    if not yes:
        quote = as_dict(_jobs_call(quote_job_jobs_quote_post, body=body))
        if quote["earliest_start"]["when"] == "not_now":
            fail(quote["earliest_start"]["message"], EXIT_NO_CAPACITY, "capacity_unavailable")
        typer.echo(_quote_text(quote), err=True)
        typer.confirm(f"Submit job {name}?", abort=True, err=True)
    elif idempotency_key is None and not state.as_json:
        # A quote never stops --yes: a repeat of a job that did start has to reach the API, and
        # by then that job has the GPU or the volume, so its quote can be refused.
        try:
            typer.echo(_quote_text(as_dict(request(quote_job_jobs_quote_post, body=body))), err=True)
        except ApiError:
            pass  # the submission gets the same answer, and says it
    job = _submit(body, idempotency_key or f"ic-cli-{uuid.uuid4()}")
    if not wait:
        show(job, JOB_DETAILS)
        return
    if not state.as_json:
        typer.echo(f"Submitted job {job['id']}.", err=True)
    _show_ended(_wait_job(job, timeout))


@command(jobs_app, "list")
def jobs_list(
    job_state: str | None = typer.Option(None, "--state", help="Only jobs in this state, e.g. running"),
    limit: int = typer.Option(50, "--limit", min=1, help="Newest jobs to show"),
    everything: bool = typer.Option(False, "--all", help="Every job, however many"),
) -> None:
    """The project's jobs, newest first."""
    filters = {"state": job_state} if job_state else {}
    at_most = None if everything else limit
    show(all_pages(list_jobs_jobs_get, at_most, ask=_jobs_call, **filters), JOB_COLUMNS)


@command(jobs_app, "show")
def jobs_show(job_id: str, wait: bool = JOB_WAIT, timeout: int = JOB_TIMEOUT) -> None:
    """One job. With --wait: until it's over, and the exit code says how it ended."""
    job = as_dict(_jobs_call(get_job_jobs_job_id_get, job_id=job_id))
    if wait:
        _show_ended(_wait_job(job, timeout))
    else:
        show(job, [*JOB_DETAILS, ("STEP", "step"), ("JOBS_AHEAD", "jobs_ahead")])


@command(jobs_app, "logs")
def jobs_logs(job_id: str) -> None:
    """The end of a job's output. The complete log is on its outputs volume."""
    logs = as_dict(_jobs_call(job_logs_jobs_job_id_logs_get, job_id=job_id))
    if state.as_json:
        show(logs, [])
        return
    if logs["truncated"]:
        typer.echo(f"Lines are missing here. All of it: {logs['full_log']} on the outputs volume.", err=True)
    if not logs["text"]:
        typer.echo("No output yet.", err=True)
    typer.echo(logs["text"], nl=not logs["text"].endswith("\n") and bool(logs["text"]))


@command(jobs_app, "outputs")
def jobs_outputs(job_id: str) -> None:
    """The volume with a job's files, and how to get them."""
    out = as_dict(_jobs_call(job_outputs_jobs_job_id_outputs_get, job_id=job_id))
    show(out, [("VOLUME", "volume_id"), ("STATUS", "status"), ("SIZE_GB", "size_gb"), ("READY", "ready")])
    if not state.as_json:
        typer.echo("\n" + "\n".join(out["how_to"]))


@command(jobs_app, "cancel")
def jobs_cancel(
    job_id: str,
    yes: bool = typer.Option(False, "--yes", "-y", help="Don't ask"),
    wait: bool = JOB_WAIT,
    timeout: int = JOB_TIMEOUT,
) -> None:
    """End a job. Its server is removed and its outputs so far are kept."""
    if not yes:
        typer.confirm(f"Cancel job {job_id}?", abort=True, err=True)
    job = as_dict(_jobs_call(cancel_job_jobs_job_id_cancel_post, job_id=job_id))
    if wait:
        _show_ended(_wait_job(job, timeout), fine=("cancelled", "succeeded"))
    else:
        show(job, JOB_DETAILS)


# --- usage -------------------------------------------------------------------------------


@command(app)
def usage(month: str | None = typer.Option(None, "--month", help="YYYY-MM; default this month")) -> None:
    """GPU-hours and charges for a month."""
    u = as_dict(call(get_usage_usage_get, month=month) if month else call(get_usage_usage_get))
    if state.as_json:
        show(u, [])
        return
    show(
        u["servers"],
        [
            ("SERVER", "name"),
            ("TYPE", "server_type"),
            ("GPU", "gpu_model"),
            ("GPU_HOURS", "gpu_hours"),
            ("DELETED", "deleted"),
        ],
    )
    typer.echo(f"\nTotal {u['total_gpu_hours']} GPU-hours in {u['month']}.")
    spend = u.get("spend")
    if spend:
        typer.echo(
            f"Charges: {spend['amount']} {spend['currency']} (rated until {spend.get('rated_until')})."
        )
        if spend["lines"]:
            typer.echo("")
            show(
                spend["lines"],
                [("SKU", "sku"), ("QUANTITY", "quantity"), ("UNIT", "unit"), ("AMOUNT", "amount")],
            )


# --- audit log ---------------------------------------------------------------------------


def _time(value: str | None) -> dt.datetime | None:
    """An RFC 3339 time or a date; UTC unless it carries an offset."""
    if value is None:
        return None
    try:
        t = isoparse(value)
    except ValueError:
        raise typer.BadParameter(f"{value!r}: use 2026-10-01 or 2026-10-01T09:00:00Z") from None
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def _actor(event: dict[str, Any]) -> str | None:
    actor = event["actor"]
    return actor.get("name") or actor.get("user_id")


def _resource(event: dict[str, Any]) -> str | None:
    resource = event.get("resource") or {}
    return resource.get("name") or resource.get("id")


@command(app, "audit-events")
def audit_events(
    action: str | None = typer.Option(None, "--action", help="server.create, or server for all of them"),
    person: str | None = typer.Option(None, "--person", help="Only this user id's actions"),
    since: str | None = typer.Option(None, "--since", help="From this date or time (UTC)"),
    until: str | None = typer.Option(None, "--until", help="Before this date or time (UTC)"),
    limit: int = typer.Option(50, "--limit", min=1, help="Newest events to show"),
    everything: bool = typer.Option(False, "--all", help="Every event, however many"),
) -> None:
    """Who changed what in the project, newest first. Needs a project owner's key."""
    filters = {"action": action, "person": person, "since": _time(since), "until": _time(until)}
    rows = all_pages(
        list_audit_events_audit_events_get,
        at_most=None if everything else limit,
        **{k: v for k, v in filters.items() if v is not None},
    )
    show(
        rows,
        [
            ("TIME", "time"),
            ("PERSON", _actor),
            ("ACTION", "action"),
            ("RESOURCE", _resource),
            ("VIA", lambda r: r["actor"].get("api_key_prefix") or r["via"]),
            ("OUTCOME", lambda r: r.get("error_code") or r["outcome"]),
        ],
    )


# --- receipts ----------------------------------------------------------------------------


def _read(source: str, option: str) -> str:
    """A file's text, or stdin's for "-". Bytes that aren't text survive as characters."""
    try:
        raw = sys.stdin.buffer.read() if source == "-" else Path(source).read_bytes()
    except OSError as e:
        raise typer.BadParameter(f"can't read {source}: {e.strerror}", param_hint=option) from None
    return raw.decode("latin-1")


def _receipt_keys(source: str | None) -> tuple[list[dict[str, Any]], str]:
    """The key set and where it came from. Never sends the API key."""
    where = source or receipts.KEYS_URL
    if "://" not in where:
        return receipts.parse_keys(_read(where, "--keys")), where
    if not where.startswith("https://"):
        raise typer.BadParameter("use an https:// address or a file", param_hint="--keys")
    try:
        with httpx.Client(transport=state.transport, timeout=30.0) as c:
            resp = c.get(where, headers={"User-Agent": f"infinitecompute-cli/{__version__}"})
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        fail(f"not checked: can't get the receipt keys from {where}: {type(e).__name__}", code="unreachable")
    if resp.status_code == 404:
        fail(f"not checked: there are no receipt keys at {where}", EXIT_NOT_FOUND, "not_found")
    if resp.status_code != 200:
        fail(f"not checked: {where} answered HTTP {resp.status_code}", code="http_error")
    return receipts.parse_keys(resp.content), where


@command(receipt_app, "verify")
def receipt_verify(
    receipt: str | None = typer.Argument(None, help="The X-IC-Receipt header's value, or - for stdin"),
    file: str | None = typer.Option(None, "--file", help="Read the value from a file"),
    response: str | None = typer.Option(None, "--response", help="Output saved with curl -i; - for stdin"),
    keys: str | None = typer.Option(None, "--keys", help="Key set: a file or https:// address"),
) -> None:
    """Check a signed receipt: our statement of which site served a model API request.

    A receipt that passes is Infinite Compute's own signed statement, unchanged. It isn't independent
    proof, it says nothing about the answer's content, and for a stream it's made when the answer starts.
    """
    given = [x for x in (receipt, file, response) if x is not None]
    if len(given) != 1:
        raise typer.BadParameter("give one of: the receipt, --file or --response", param_hint="RECEIPT")
    try:
        if response is not None:
            value = receipts.from_response(_read(response, "--response"))
        elif file is not None:
            value = receipts.from_text(_read(file, "--file"))
        else:
            value = receipts.from_text(_read("-", "RECEIPT") if receipt == "-" else str(receipt))
        key_set, keys_from = _receipt_keys(keys)
        result = receipts.verify(value, key_set)
    except receipts.NoReceipt as e:
        fail(f"not checked: {e}", EXIT_NOT_FOUND, "no_receipt")
    except receipts.BadReceipt as e:
        fail(f"receipt rejected: {e}", code="receipt_rejected")
    except receipts.BadKeys as e:
        fail(f"not checked: {e}", code="bad_keys")
    except receipts.NotAResponse as e:
        raise typer.BadParameter(str(e), param_hint="--response") from None

    claims = result.claims
    proves = receipts.PROVES if keys is None else receipts.PROVES_WITH_YOUR_KEYS
    if state.as_json:
        out = {
            "valid": True,
            "receipt": claims,
            "kid": result.kid,
            "keys_from": keys_from,
            "proves": proves,
            "does_not_prove": receipts.DOES_NOT_PROVE,
        }
        typer.echo(json.dumps(out, indent=2))
        return
    try:
        signed_at = f"{dt.datetime.fromtimestamp(claims['iat'], dt.UTC):%Y-%m-%d %H:%M:%S} UTC"
    except (ValueError, OverflowError, OSError):
        signed_at = str(claims["iat"])
    rows = [
        ("Request", claims["id"]),
        ("Signed at", signed_at),
        ("Model", claims["model"]),
        ("Site", f"{claims['site']} ({claims['country']})"),
        ("Site run by", "Infinite Compute" if claims["owner"] == "own" else "a partner"),
        ("Gateway", claims["gateway"]),
        ("Content stored", "yes" if claims["stored"] else "no"),
        ("Signing key", result.kid),
        ("Keys from", keys_from),
    ]
    typer.echo("Valid receipt\n")
    for name, shown in rows:
        typer.echo(f"  {name:<15} {shown}")
    typer.echo(f"\nWhat it proves: {proves}")
    typer.echo(f"What it doesn't: {receipts.DOES_NOT_PROVE}")


def run() -> None:
    try:
        app()
    except KeyboardInterrupt:
        sys.exit(130)
