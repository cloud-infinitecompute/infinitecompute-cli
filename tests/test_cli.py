"""ic against a mocked API (httpx MockTransport): requests sent and output shown."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import typer
from typer.testing import CliRunner

from infinitecompute import cli

BASE = "https://api.test/api/public/v1"
SERVER = {
    "id": "srv-1",
    "name": "train",
    "status": "active",
    "error_reason": None,
    "server_type": "gpu-x",
    "image_id": "img-1",
    "ssh_key": "laptop",
    "site": {"id": "site-a", "name": "Site A"},
    "addresses": [{"network": "net", "ip": "10.0.0.5", "version": 4}],
    "volume_ids": ["vol-boot"],
    "created_at": "2026-10-28T00:00:00Z",
    "updated_at": None,
}


class FakeApi:
    """Routes (method, path) to a handler; records every request."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], Callable[[httpx.Request], httpx.Response]] = {}
        self.seen: list[httpx.Request] = []

    def on(self, method: str, path: str, status: int = 200, body: Any = None) -> None:
        self.routes[(method, path)] = lambda req: httpx.Response(status, json=body)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        path = request.url.path.replace("/api/public/v1", "")
        handler = self.routes.get((request.method, path))
        if handler is None:
            return httpx.Response(
                404, json={"error": {"code": "not_found", "message": "Not found.", "request_id": "req-x"}}
            )
        return handler(request)

    def last(self, method: str, path: str) -> httpx.Request:
        return [r for r in self.seen if r.method == method and r.url.path.endswith(path)][-1]


@pytest.fixture
def api(monkeypatch):
    fake = FakeApi()
    monkeypatch.setenv(cli.KEY_ENV, "ic_ck_abc123def456_" + "s" * 43)
    monkeypatch.setattr(cli.state, "transport", httpx.MockTransport(fake))
    return fake


def run(*args: str):
    result = CliRunner().invoke(cli.app, ["--api-url", BASE, *args])
    return result


def page(*items: Any, nxt: Any = None) -> dict[str, Any]:
    return {"data": list(items), "next_cursor": nxt}


def test_key_is_sent_as_bearer(api):
    api.on(
        "GET",
        "/me",
        body={
            "project_id": "p1",
            "user": {"id": "u1", "name": "you"},
            "key": {"id": "k", "prefix": "ic_ck_k", "scope": "read", "expires_at": "2027-01-01T00:00:00Z"},
        },
    )
    out = run("whoami")
    assert out.exit_code == 0, out.output
    assert "ic_ck_k" in out.output
    assert api.seen[0].headers["authorization"].startswith("Bearer ic_ck_abc123def456_")


def test_no_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv(cli.KEY_ENV, raising=False)
    monkeypatch.setattr(cli, "KEYRING_SERVICE", "infinitecompute-test-nonexistent")
    out = run("whoami")
    assert out.exit_code == 1 and "ic login" in out.output


def test_api_errors_show_message_and_request_id(api):
    api.on(
        "GET",
        "/servers",
        status=403,
        body={
            "error": {
                "code": "permission_denied",
                "message": "The API isn't enabled for this project yet.",
                "request_id": "req-42",
            }
        },
    )
    out = run("servers", "list")
    assert out.exit_code == 1
    assert "isn't enabled" in out.output and "req-42" in out.output


def test_lists_follow_every_page(api):
    calls = []

    def servers(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.params.get("cursor"))
        if req.url.params.get("cursor") is None:
            return httpx.Response(200, json=page(SERVER, nxt="c2"))
        return httpx.Response(200, json=page(dict(SERVER, id="srv-2", name="eval")))

    api.routes[("GET", "/servers")] = servers
    out = run("--json", "servers", "list")
    assert out.exit_code == 0, out.output
    assert [s["id"] for s in json.loads(out.output)] == ["srv-1", "srv-2"]
    assert calls == [None, "c2"]


def test_table_output(api):
    api.on("GET", "/servers", body=page(SERVER))
    out = run("servers", "list")
    assert out.exit_code == 0
    header, row = out.output.splitlines()[:2]
    assert header.split()[:3] == ["NAME", "ID", "STATUS"]
    assert "train" in row and "Site A" in row and "10.0.0.5" in row


def test_create_sends_an_idempotency_key_and_waits(api, monkeypatch):
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    api.on("POST", "/servers", status=202, body=dict(SERVER, status="building"))
    states = iter(["building", "active"])
    api.routes[("GET", "/servers/srv-1")] = lambda req: httpx.Response(
        200, json=dict(SERVER, status=next(states))
    )
    out = run(
        "--json",
        "servers",
        "create",
        "train",
        "--type",
        "gpu-x",
        "--image",
        "img-1",
        "--ssh-key",
        "laptop",
        "--wait",
    )
    assert out.exit_code == 0, out.output
    req = api.last("POST", "/servers")
    assert req.headers["idempotency-key"].startswith("ic-cli-")
    assert json.loads(req.content) == {
        "name": "train",
        "server_type": "gpu-x",
        "image": "img-1",
        "ssh_key": "laptop",
        "delete_disk_with_server": True,
    }
    assert json.loads(out.output)["status"] == "active"


def test_create_with_options(api, tmp_path):
    ud = tmp_path / "init.yaml"
    ud.write_text("#cloud-config\n")
    api.on("POST", "/servers", status=202, body=SERVER)
    run(
        "servers",
        "create",
        "t",
        "--type",
        "x",
        "--image",
        "i",
        "--ssh-key",
        "k",
        "--disk-gb",
        "80",
        "--keep-disk",
        "--user-data",
        str(ud),
        "--idempotency-key",
        "mine",
    )
    req = api.last("POST", "/servers")
    body = json.loads(req.content)
    assert (body["disk_gb"], body["delete_disk_with_server"], body["user_data"]) == (
        80,
        False,
        "#cloud-config\n",
    )
    assert req.headers["idempotency-key"] == "mine"


@pytest.mark.parametrize(
    "command,action",
    [("start", "start"), ("stop", "stop"), ("park", "park"), ("resume", "resume"), ("reboot", "reboot")],
)
def test_actions_resolve_the_name(api, command, action):
    api.on("GET", "/servers", body=page(SERVER))
    api.on("POST", "/servers/srv-1/actions", status=202, body=dict(SERVER, status="busy"))
    out = run("servers", command, "train")
    assert out.exit_code == 0, out.output
    sent = json.loads(api.last("POST", "/actions").content)
    assert sent["action"] == action and not sent.get("hard")


def test_hard_reboot(api):
    api.on("GET", "/servers", body=page(SERVER))
    api.on("POST", "/servers/srv-1/actions", status=202, body=SERVER)
    run("servers", "reboot", "train", "--hard")
    assert json.loads(api.last("POST", "/actions").content)["hard"] is True


def test_ambiguous_name(api):
    api.on("GET", "/servers", body=page(SERVER, dict(SERVER, id="srv-2")))
    out = run("servers", "show", "train")
    assert out.exit_code == 1 and "use its id" in out.output


def test_delete_asks_unless_yes(api):
    api.on("GET", "/servers", body=page(SERVER))
    api.on("DELETE", "/servers/srv-1", status=202, body=dict(SERVER, status="deleting"))
    out = CliRunner().invoke(cli.app, ["--api-url", BASE, "servers", "delete", "train"], input="n\n")
    assert out.exit_code != 0 and not [r for r in api.seen if r.method == "DELETE"]
    assert run("servers", "delete", "train", "-y").exit_code == 0
    assert api.last("DELETE", "/servers/srv-1")


def test_ssh_opens_access_then_execs_ssh(api, monkeypatch):
    api.on("GET", "/servers", body=page(SERVER))
    api.on(
        "GET",
        "/servers/srv-1/ssh",
        body={"state": "closed", "host": None, "port": None, "user": None, "command": None},
    )
    api.on(
        "PUT",
        "/servers/srv-1/ssh",
        body={"state": "open", "host": "203.0.113.9", "port": 21000, "user": "ubuntu", "command": "ssh ..."},
    )
    ran = {}
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/usr/bin/ssh")
    monkeypatch.setattr(cli.os, "execv", lambda exe, argv: ran.update(exe=exe, argv=argv))
    out = run("ssh", "train", "-i", "~/.ssh/k", "-L", "8888:localhost:8888")
    assert out.exit_code == 0, out.output
    assert ran["argv"] == [
        "ssh",
        "-p",
        "21000",
        "-i",
        "~/.ssh/k",
        "-L",
        "8888:localhost:8888",
        "ubuntu@203.0.113.9",
    ]
    assert api.last("PUT", "/ssh")


def test_ssh_key_add_refuses_a_private_key(api, tmp_path):
    f = tmp_path / "id"
    f.write_text("-----BEGIN OPENSSH PRIVATE KEY-----\n...")
    out = run("ssh-keys", "add", "laptop", str(f))
    assert out.exit_code == 1 and "private key" in out.output and not api.seen


def test_volume_create_and_attach(api):
    vol = {
        "id": "v1",
        "name": "data",
        "size_gb": 10,
        "status": "creating",
        "site": {"id": "site-a", "name": "Site A"},
        "bootable": False,
        "attached_to": [],
        "image_id": None,
        "created_at": None,
    }
    api.on("POST", "/volumes", status=202, body=vol)
    api.on("GET", "/servers", body=page(SERVER))
    api.on("POST", "/volumes/v1/attach", status=202, body=dict(vol, status="busy"))
    assert run("volumes", "create", "data", "--size-gb", "10", "--site", "site-a").exit_code == 0
    req = api.last("POST", "/volumes")
    assert json.loads(req.content) == {"name": "data", "size_gb": 10, "site": "site-a"}
    assert req.headers["idempotency-key"]
    assert run("volumes", "attach", "v1", "train").exit_code == 0
    assert json.loads(api.last("POST", "/attach").content) == {"server_id": "srv-1"}


def test_usage(api):
    api.on(
        "GET",
        "/usage",
        body={
            "month": "2026-09",
            "start": "2026-09-01T00:00:00Z",
            "end": "2026-10-01T00:00:00Z",
            "generated_at": "2026-10-28T00:00:00Z",
            "total_gpu_hours": 10.0,
            "servers": [
                {
                    "server_id": "s",
                    "name": "train",
                    "server_type": "x",
                    "gpu_model": "GPU",
                    "gpu_count": 1,
                    "sku": "gpu:x",
                    "gpu_hours": 10.0,
                    "deleted": False,
                }
            ],
            "spend": None,
        },
    )
    out = run("usage", "--month", "2026-09")
    assert out.exit_code == 0, out.output
    assert "Total 10.0 GPU-hours in 2026-09" in out.output
    assert api.last("GET", "/usage").url.params["month"] == "2026-09"


def test_unreachable_api(monkeypatch):
    def boom(request):
        raise httpx.ConnectError("refused")

    monkeypatch.setenv(cli.KEY_ENV, "ic_ck_x")
    monkeypatch.setattr(cli.state, "transport", httpx.MockTransport(boom))
    out = run("servers", "list")
    assert out.exit_code == 1 and "can't reach" in out.output


# --- the whole contract, --json everywhere, exit codes -----------------------------------

VOLUME = {
    "id": "v1",
    "name": "data",
    "size_gb": 10,
    "status": "available",
    "site": {"id": "site-a", "name": "Site A"},
    "bootable": False,
    "attached_to": [],
    "image_id": None,
    "created_at": None,
}
EVENT = {
    "id": "e1",
    "time": "2026-10-28T00:00:00Z",
    "project_id": "p1",
    "actor": {"user_id": "u1", "name": "you@example.com", "api_key_prefix": "ic_ck_k"},
    "via": "api",
    "action": "server.create",
    "resource": {"type": "server", "id": "srv-1", "name": "train"},
    "outcome": "ok",
    "error_code": None,
    "source_ip": "203.0.113.9",
    "request_id": "req-1",
}


def error(code: str, message: str = "No.") -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "request_id": "req-9"}}


def test_every_operation_of_the_contract_has_a_command():
    contract = json.loads((Path(__file__).parent.parent / "openapi-v1.json").read_text())
    operations = {
        re.sub("_+", "_", op["operationId"]) for path in contract["paths"].values() for op in path.values()
    }
    assert len(operations) > 20
    assert {o for o in operations if not hasattr(cli, o)} == set()


def commands(group: Any, path: tuple[str, ...] = ()):
    for name, cmd in group.commands.items():
        if hasattr(cmd, "commands"):
            yield from commands(cmd, (*path, name))
        else:
            yield (*path, name), cmd


def test_every_command_takes_json():
    found = dict(commands(typer.main.get_command(cli.app)))
    assert len(found) > 20
    assert [p for p, c in found.items() if not any("--json" in o.opts for o in c.params)] == []


@pytest.mark.parametrize("args", [("--json", "servers", "list"), ("servers", "list", "--json")])
def test_json_before_or_after_the_command(api, args):
    api.on("GET", "/servers", body=page(SERVER))
    out = run(*args)
    assert out.exit_code == 0, out.output
    assert json.loads(out.stdout)[0]["id"] == "srv-1"


def test_json_does_not_stick_to_the_next_command(api):
    api.on("GET", "/servers", body=page(SERVER))
    run("servers", "list", "--json")
    assert run("servers", "list").stdout.startswith("NAME")


def test_version():
    out = CliRunner().invoke(cli.app, ["--version"])
    assert (out.exit_code, out.output.strip()) == (0, cli.__version__)


@pytest.mark.parametrize(
    "status,code,exit_code",
    [
        (400, "invalid_argument", 1),
        (401, "unauthenticated", 1),
        (404, "not_found", 3),
        (409, "conflict", 4),
        (402, "insufficient_credit", 5),
        (402, "budget_exceeded", 5),
        (422, "quota_exceeded", 5),
        (503, "capacity_unavailable", 5),
        (429, "rate_limited", 6),
        (403, "approval_required", 8),
        (500, "internal", 1),
    ],
)
def test_exit_codes(api, status, code, exit_code):
    api.on("GET", "/volumes/v1", status=status, body=error(code))
    assert run("volumes", "show", "v1").exit_code == exit_code


def test_wrong_usage_exits_2(api):
    assert run("servers", "nope").exit_code == 2
    assert run("volumes", "create", "data").exit_code == 2


def test_errors_are_json_on_stderr_with_json(api):
    api.on("GET", "/volumes/v1", status=409, body=error("conflict", "Busy."))
    out = run("volumes", "show", "v1", "--json")
    assert out.stdout == ""
    assert json.loads(out.stderr) == error("conflict", "Busy.")


def test_rate_limit_says_how_long_to_wait(api):
    api.routes[("GET", "/volumes/v1")] = lambda req: httpx.Response(
        429, json=error("rate_limited", "Too many requests."), headers={"Retry-After": "7"}
    )
    assert "Try again in 7 s." in run("volumes", "show", "v1").stderr


def test_an_error_that_is_not_the_envelope(api):
    api.routes[("GET", "/volumes/v1")] = lambda req: httpx.Response(502, text="<html>bad gateway</html>")
    out = run("volumes", "show", "v1")
    assert out.exit_code == 1 and "Traceback" not in out.output


def test_unknown_server_exits_3(api):
    api.on("GET", "/servers", body=page())
    out = run("servers", "show", "nope", "--json")
    assert out.exit_code == 3 and json.loads(out.stderr)["error"]["code"] == "not_found"


def test_health_needs_no_key(api, monkeypatch):
    monkeypatch.delenv(cli.KEY_ENV)
    monkeypatch.setattr(cli, "KEYRING_SERVICE", "infinitecompute-test-nonexistent")
    api.on("GET", "/health", body={"status": "ok", "version": "v1"})
    out = run("health")
    assert out.exit_code == 0, out.output
    assert "ok" in out.output and "authorization" not in api.seen[0].headers


# --- audit events ------------------------------------------------------------------------


def test_audit_events_filters_and_table(api):
    api.on("GET", "/audit-events", body=page(EVENT, dict(EVENT, outcome="denied", error_code="conflict")))
    out = run("audit-events", "--action", "server", "--person", "u1", "--since", "2026-10-01", "--until",
              "2026-11-01T02:00:00+02:00")  # fmt: skip
    assert out.exit_code == 0, out.output
    sent = api.last("GET", "/audit-events").url.params
    assert (sent["action"], sent["person"], sent["limit"]) == ("server", "u1", "50")
    assert sent["since"] == "2026-10-01T00:00:00+00:00"
    assert sent["until"] == "2026-11-01T02:00:00+02:00"
    header, first, second = out.output.splitlines()[:3]
    assert header.split() == ["TIME", "PERSON", "ACTION", "RESOURCE", "VIA", "OUTCOME"]
    assert first.split()[1:] == ["you@example.com", "server.create", "train", "ic_ck_k", "ok"]
    assert second.split()[-1] == "conflict"


def test_audit_events_without_filters_sends_none(api):
    api.on("GET", "/audit-events", body=page())
    assert run("audit-events").exit_code == 0
    assert dict(api.last("GET", "/audit-events").url.params) == {"limit": "50"}


def test_audit_events_limit_and_all(api):
    def events(req: httpx.Request) -> httpx.Response:
        n = int(req.url.params["limit"])
        start = int(req.url.params.get("cursor") or 0)
        left = 500 - start
        rows = [dict(EVENT, id=f"e{start + i}") for i in range(min(n, left))]
        return httpx.Response(200, json=page(*rows, nxt=str(start + n) if left > n else None))

    api.routes[("GET", "/audit-events")] = events
    ids = [e["id"] for e in json.loads(run("audit-events", "--limit", "250", "--json").stdout)]
    assert ids == [f"e{i}" for i in range(250)]
    assert [r.url.params["limit"] for r in api.seen] == ["200", "50"]
    assert len(json.loads(run("audit-events", "--all", "--json").stdout)) == 500


def test_audit_events_bad_time_is_wrong_usage(api):
    out = run("audit-events", "--since", "yesterday")
    assert out.exit_code == 2 and not api.seen


# --- volumes, backups, SSH access --------------------------------------------------------


def test_backups_list_and_restore(api, monkeypatch):
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    backup = {"id": "b1", "name": "before", "volume_id": "v1", "status": "available", "size_gb": 10}
    api.on("GET", "/volumes/v1/backups", body=page(backup))
    assert json.loads(run("backups", "list", "v1", "--json").stdout)[0]["id"] == "b1"
    api.on("POST", "/backups/b1/restore", status=202, body=dict(VOLUME, id="v2", status="creating"))
    states = iter(["creating", "available"])
    api.routes[("GET", "/volumes/v2")] = lambda req: httpx.Response(
        200, json=dict(VOLUME, id="v2", status=next(states))
    )
    out = run("backups", "restore", "b1", "--name", "copy", "--wait", "--idempotency-key", "mine", "--json")
    assert out.exit_code == 0, out.output
    assert json.loads(out.stdout)["status"] == "available"
    req = api.last("POST", "/restore")
    assert json.loads(req.content) == {"name": "copy"} and req.headers["idempotency-key"] == "mine"


def test_volume_attach_and_detach_wait(api, monkeypatch):
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    api.on("GET", "/servers", body=page(SERVER))
    api.on("POST", "/volumes/v1/attach", status=202, body=dict(VOLUME, status="busy"))
    api.on("POST", "/volumes/v1/detach", status=202, body=dict(VOLUME, status="busy"))
    states = iter(["busy", "in_use", "busy", "available"])
    api.routes[("GET", "/volumes/v1")] = lambda req: httpx.Response(
        200, json=dict(VOLUME, status=next(states))
    )
    attached = run("volumes", "attach", "v1", "train", "--wait", "--json")
    assert json.loads(attached.stdout)["status"] == "in_use"
    detached = run("volumes", "detach", "v1", "--wait", "--json")
    assert json.loads(detached.stdout)["status"] == "available"


def test_ssh_status_does_not_open_access(api):
    api.on("GET", "/servers", body=page(SERVER))
    api.on("GET", "/servers/srv-1/ssh", body={"state": "closed"})
    out = run("ssh", "train", "--status")
    assert out.exit_code == 0 and "closed" in out.output
    assert [r.method for r in api.seen] == ["GET", "GET"]


def test_delete_prompt_stays_out_of_the_json(api):
    api.on("GET", "/servers", body=page(SERVER))
    api.on("DELETE", "/servers/srv-1", status=202, body=dict(SERVER, status="deleting"))
    out = CliRunner().invoke(
        cli.app, ["--api-url", BASE, "servers", "delete", "train", "--json"], input="y\n"
    )
    # the test runner itself echoes the typed "y"
    assert "Delete server" in out.stderr and "Delete server" not in out.stdout
    assert json.loads(out.stdout.removeprefix(" y\n"))["status"] == "deleting"


# --- waiting on an action ----------------------------------------------------------------


def resume(api, monkeypatch, *states: str, timeout: str = "1200"):
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    api.on("GET", "/servers", body=page(dict(SERVER, status="parked")))
    api.on("POST", "/servers/srv-1/actions", status=202, body=dict(SERVER, status="busy"))
    seen = iter(states)
    last = states[-1]
    api.routes[("GET", "/servers/srv-1")] = lambda req: httpx.Response(
        200, json=dict(SERVER, status=next(seen, last))
    )
    return run("servers", "resume", "train", "--wait", "--timeout", timeout, "--json")


def test_resume_waits_until_active(api, monkeypatch):
    assert json.loads(resume(api, monkeypatch, "parked", "busy", "active").stdout)["status"] == "active"


@pytest.mark.parametrize("states", [("busy", "parked"), ("parked",)])
def test_resume_that_finds_no_gpu_ends(api, monkeypatch, states):
    out = resume(api, monkeypatch, *states)
    assert out.exit_code == 5
    assert json.loads(out.stderr)["error"]["code"] == "capacity_unavailable"


def test_a_wait_that_times_out_exits_7(api, monkeypatch):
    out = resume(api, monkeypatch, "busy", timeout="-1")
    assert out.exit_code == 7 and json.loads(out.stderr)["error"]["code"] == "timeout"


def test_a_state_this_version_does_not_know_neither_hangs_nor_crashes(api, monkeypatch):
    assert json.loads(resume(api, monkeypatch, "new_state", "active").stdout)["status"] == "active"
    out = resume(api, monkeypatch, "new_state", timeout="-1")
    assert out.exit_code == 7 and "still new_state" in json.loads(out.stderr)["error"]["message"]
    shown = run("servers", "show", "srv-1")
    assert shown.exit_code == 0 and "new_state" in shown.output


def test_an_action_on_a_busy_server_is_not_taken_for_a_failure(api, monkeypatch):
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    states = iter(["busy"] * 6 + ["stopped"])
    out = cli.wait_for(lambda: {"status": next(states)}, {"stopped"}, 60, before="busy")
    assert out["status"] == "stopped"


# --- the keyring -------------------------------------------------------------------------


def test_login_without_a_keyring(api, monkeypatch):
    import keyring
    from keyring.errors import NoKeyringError

    def none(*a: Any) -> None:
        raise NoKeyringError("no backend")

    monkeypatch.setattr(keyring, "set_password", none)
    monkeypatch.setattr(keyring, "delete_password", none)
    user = {"id": "u1", "name": "you"}
    key = {"id": "k", "prefix": "ic_ck_k", "scope": "read", "expires_at": "2027-01-01T00:00:00Z"}
    api.on("GET", "/me", body={"project_id": "p1", "user": user, "key": key})
    out = run("login", "--key", "ic_ck_abc")
    assert out.exit_code == 1 and cli.KEY_ENV in out.stderr and "ic_ck_abc" not in out.output
    assert json.loads(run("logout", "--json").stdout) == {"logged_out": True}
