"""`ic jobs` against a mocked API: what is sent, what is shown, and how every end is told."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from test_cli import BASE, api, error, page, run  # noqa: F401 - api is a fixture
from typer.testing import CliRunner

from infinitecompute import cli

JOB: dict[str, Any] = {
    "id": "job_a",
    "name": "train",
    "state": "queued",
    "reason": None,
    "exit_code": None,
    "step": None,
    "jobs_ahead": None,
    "container_image": "ghcr.io/lab/train:v1",
    "command": [],
    "env_names": [],
    "server_type": "gpu-x",
    "site": {"id": "site-a", "name": "Site A"},
    "gpu_model": "h100",
    "gpus": 1,
    "time_limit_seconds": 5400,
    "currency": "USD",
    "hourly_price": "2.50",
    "max_cost": "3.75",
    "server_id": None,
    "outputs_volume_id": "vol-1",
    "created_at": "2027-01-04T12:00:00Z",
    "started_at": None,
    "deadline": None,
    "ended_at": None,
}
QUOTE = {
    "currency": "USD",
    "hourly_price": "2.50",
    "max_cost": "3.75",
    "time_limit_seconds": 5400,
    "limited_by_budget": False,
    "server_type": "gpu-x",
    "gpu_model": "h100",
    "gpus": 1,
    "site": {"id": "site-a", "name": "Site A"},
    "earliest_start": {"when": "now", "at": None, "jobs_ahead": 0, "message": "A GPU is free."},
}
SPEC = ("train", "--image", "ghcr.io/lab/train:v1", "--type", "gpu-x", "--time-limit", "90m")
END = "2027-01-04T13:00:00Z"


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)


def on(api, *states: dict[str, Any]) -> None:  # noqa: F811
    """The API takes a job, which then goes through these states."""
    api.on("POST", "/jobs/quote", body=QUOTE)
    api.on("POST", "/jobs", status=202, body=JOB)
    seen, last = iter(states), states[-1] if states else {}
    api.routes[("GET", "/jobs/job_a")] = lambda req: httpx.Response(200, json=JOB | next(seen, last))


def answer(*args: str, text: str):
    return CliRunner().invoke(cli.app, ["--api-url", BASE, "jobs", "run", *args], input=text)


def posts(api) -> list[httpx.Request]:  # noqa: F811
    return [r for r in api.seen if r.method == "POST" and r.url.path.endswith("/jobs")]


# --- asking and submitting -----------------------------------------------------------------


def test_run_shows_the_price_and_asks(api):  # noqa: F811
    on(api)
    out = answer(*SPEC, text="y\n")
    assert out.exit_code == 0, out.output
    assert "2.50 USD an hour, at most 3.75 USD for 1h30m" in out.stderr and "A GPU is free." in out.stderr
    assert "job_a" in out.stdout and len(posts(api)) == 1


@pytest.mark.parametrize("text", ["n\n", "\n", ""])
def test_without_a_yes_nothing_is_submitted(api, text):  # noqa: F811
    on(api)
    assert answer(*SPEC, text=text).exit_code == 1 and not posts(api)


def test_no_question_when_no_server_is_free(api):  # noqa: F811
    on(api)
    start = {"when": "not_now", "at": None, "jobs_ahead": None, "message": "No server is free."}
    api.on("POST", "/jobs/quote", body=QUOTE | {"earliest_start": start})
    out = answer(*SPEC, text="y\n")
    assert out.exit_code == 5 and "No server is free." in out.stderr and not posts(api)


def test_yes_shows_the_price_and_a_refused_quote_does_not_stop_it(api):  # noqa: F811
    on(api)
    out = run("jobs", "run", *SPEC, "--yes")
    assert out.exit_code == 0 and "at most 3.75 USD" in out.stderr
    api.on("POST", "/jobs/quote", status=409, body=error("conflict", "The volume is in use."))
    out = run("jobs", "run", *SPEC, "--yes", "--idempotency-key", "k")
    assert out.exit_code == 0 and posts(api)[-1].headers["Idempotency-Key"] == "k"


def test_everything_that_can_be_asked_for_is_sent(api, tmp_path):  # noqa: F811
    on(api)
    script = tmp_path / "t.py"
    script.write_text("print('é')\n")
    more = ["--env", "A=1=2", "--env", "B=", "--script", str(script), "--input", "data=vol-9"]
    more += ["--outputs-gb", "20", "--disk-gb", "80", "--ssh-key", "laptop", "--budget", "3.00"]
    out = run("jobs", "run", *SPEC, *more, "-y", "--json", "--", "python", "/job/script", "--wait")
    assert out.exit_code == 0, out.output
    assert json.loads(posts(api)[0].content) == {
        "name": "train",
        "container_image": "ghcr.io/lab/train:v1",
        "server_type": "gpu-x",
        "time_limit_seconds": 5400,
        "command": ["python", "/job/script", "--wait"],
        "env": {"A": "1=2", "B": ""},
        "script": "print('é')\n",
        "inputs": [{"name": "data", "volume_id": "vol-9"}],
        "outputs_gb": 20,
        "disk_gb": 80,
        "ssh_key": "laptop",
        "budget": "3.00",
    }


@pytest.mark.parametrize(
    "more",
    [
        ("--time-limit", "90"),
        ("--time-limit", "soon"),
        ("--env", "hunter2"),
        ("--env", "A=1", "--env", "A=2"),
        ("--input", "vol-1"),
        ("--script", "/nowhere/t.py"),
        ("--outputs-gb", "5", "--outputs-volume", "vol-1"),
    ],
)
def test_wrong_usage_is_told_before_anything_is_sent(api, more):  # noqa: F811
    out = run("jobs", "run", *SPEC, *more, "--yes")
    assert out.exit_code == 2 and not api.seen and "hunter2" not in out.output


def test_quote_starts_nothing(api):  # noqa: F811
    on(api)
    out = run("jobs", "quote", *SPEC)
    assert out.exit_code == 0 and "3.75 USD" in out.stdout and "1h30m" in out.stdout and not posts(api)
    assert json.loads(run("jobs", "quote", *SPEC, "--json").stdout) == QUOTE


# --- an answer that got lost ----------------------------------------------------------------


def lost(req: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("no answer")


def interrupted(req: httpx.Request) -> httpx.Response:
    raise KeyboardInterrupt


@pytest.mark.parametrize(
    "handler",
    [
        lost,
        interrupted,
        lambda req: httpx.Response(504, text="<html>gateway</html>"),
        lambda req: httpx.Response(520, text="<html>unknown</html>"),
        lambda req: httpx.Response(500, json=error("internal")),
        lambda req: httpx.Response(202, json={"id": "job_a"}),
        lambda req: httpx.Response(202, text=""),
        lambda req: httpx.Response(200, json=error("internal")),
    ],
)
def test_a_lost_answer_is_never_sent_again_and_tells_the_key(api, handler):  # noqa: F811
    on(api)
    api.routes[("POST", "/jobs")] = handler
    out = run("jobs", "run", *SPEC, "--yes", "--json")
    (sent,) = posts(api)
    told = json.loads(out.stderr)["error"]
    assert out.exit_code == 1 and out.stdout == "" and told["maybe_submitted"] is True
    assert told["idempotency_key"] == sent.headers["Idempotency-Key"]
    plain = run("jobs", "run", *SPEC, "--yes", "--idempotency-key", "my-key")
    assert "--yes --idempotency-key my-key" in plain.stderr and "Traceback" not in plain.output


@pytest.mark.parametrize(
    "handler, exit_code",
    [
        (lambda req: httpx.Response(402, json=error("budget_exceeded")), 5),
        (lambda req: httpx.Response(403, json=error("approval_required")), 8),
        (lambda req: httpx.Response(503, json=error("capacity_unavailable")), 5),
    ],
)
def test_a_refusal_is_not_called_lost(api, handler, exit_code):  # noqa: F811
    on(api)
    api.routes[("POST", "/jobs")] = handler
    out = run("jobs", "run", *SPEC, "--yes", "--json")
    assert out.exit_code == exit_code and "maybe_submitted" not in out.stderr


def test_an_unreachable_api_got_nothing(api):  # noqa: F811
    def refused(req):
        raise httpx.ConnectError("refused")

    api.routes[("POST", "/jobs")] = refused
    assert "maybe_submitted" not in run("jobs", "run", *SPEC, "--yes", "--json").stderr


def test_the_details_of_a_refusal_are_passed_on(api):  # noqa: F811
    on(api)
    body = error("budget_exceeded", "Used up.")
    body["error"]["details"] = {"limit": "budget_total", "next": ["raise_limit"]}
    api.on("POST", "/jobs", status=402, body=body)
    assert json.loads(run("jobs", "run", *SPEC, "-y", "--json").stderr) == body


# --- waiting ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "end, exit_code, code",
    [
        ({"state": "succeeded", "exit_code": 0}, 0, None),
        ({"state": "failed", "exit_code": 3}, 1, "job_failed"),
        ({"state": "timed_out"}, 1, "job_timed_out"),
        ({"state": "cancelled"}, 1, "job_cancelled"),
        ({"state": "result_unknown", "reason": "The server went silent."}, 9, "job_result_unknown"),
        ({"state": "something_new"}, 9, "job_something_new"),
    ],
)
def test_waiting_ends_on_every_final_state(api, end, exit_code, code):  # noqa: F811
    on(api, {}, {"state": "running", "step": "running"}, end | {"ended_at": END})
    out = run("jobs", "run", *SPEC, "--yes", "--wait", "--json")
    assert out.exit_code == exit_code, out.output
    assert json.loads(out.stdout)["state"] == end["state"]
    if code is None:
        assert out.stderr == ""
        return
    told = json.loads(out.stderr)["error"]
    assert (told["code"], told["job_id"]) == (code, "job_a")
    assert ("result_file" in told) == (exit_code == 9)


def test_an_unknown_result_says_where_it_may_be(api):  # noqa: F811
    on(api, {"state": "result_unknown", "reason": "Its server was deleted.", "ended_at": END})
    out = run("jobs", "show", "job_a", "--wait")
    assert out.exit_code == 9 and "Its server was deleted." in out.stdout
    assert "ic-job-logs/job_a/result.json on the outputs volume vol-1" in out.stderr
    gone = {"state": "result_unknown", "ended_at": END, "outputs_volume_id": None}
    on(api, gone)
    assert "result.json" not in run("jobs", "show", "job_a", "--wait").stderr


def test_a_waiting_job_shows_its_reason(api):  # noqa: F811
    waiting = {"jobs_ahead": 2, "reason": "The quota is full."}
    on(api, waiting, waiting, {"state": "succeeded", "ended_at": END})
    out = run("jobs", "run", *SPEC, "--yes", "--wait")
    assert out.stderr.count("queued, 2 ahead: The quota is full.") == 1
    on(api, waiting)
    assert "The quota is full." in run("jobs", "show", "job_a").stdout


def test_a_state_that_is_new_but_not_final_ends_at_the_timeout(api):  # noqa: F811
    on(api, {"state": "something_new"})
    out = run("jobs", "show", "job_a", "--wait", "--timeout", "-1", "--json")
    told = json.loads(out.stderr)["error"]
    assert out.exit_code == 7 and told["code"] == "timeout" and "something_new" in told["message"]


def test_short_trouble_does_not_end_the_wait(api):  # noqa: F811
    done = httpx.Response(200, json=JOB | {"state": "succeeded", "ended_at": END})
    answers = [httpx.Response(200, json=JOB), lost, httpx.Response(502, text="x"), done]

    def next_answer(req):
        a = answers.pop(0)
        return a(req) if callable(a) else a

    api.routes[("GET", "/jobs/job_a")] = next_answer
    assert run("jobs", "show", "job_a", "--wait").exit_code == 0 and not answers


@pytest.mark.parametrize("handler", [lost, interrupted])
def test_a_wait_that_is_cut_off_says_that_the_job_goes_on(api, monkeypatch, handler):  # noqa: F811
    monkeypatch.setattr(cli, "JOB_SILENCE_S", -1)
    on(api)
    api.routes[("GET", "/jobs/job_a")] = handler
    out = run("jobs", "run", *SPEC, "--yes", "--wait", "--json")
    told = json.loads(out.stderr)["error"]
    assert out.exit_code == 1 and told["job_id"] == "job_a" and "isn't affected" in told["message"]


# --- the other commands -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        ("quote", *SPEC),
        ("run", *SPEC),
        ("run", *SPEC, "--yes"),
        ("list",),
        ("show", "job_a"),
        ("logs", "job_a"),
        ("outputs", "job_a"),
        ("cancel", "job_a", "--yes"),
    ],
)
def test_jobs_that_are_off_are_said_to_be_off(api, args):  # noqa: F811
    out = run("jobs", *args, "--json")  # nothing is routed: every answer is 404
    assert out.exit_code == 1 and json.loads(out.stderr)["error"]["code"] == "jobs_off"
    assert "aren't turned on for this project" in out.stderr


def test_a_job_that_is_not_there_is_not_taken_for_jobs_being_off(api):  # noqa: F811
    api.on("GET", "/jobs", body=page())
    for name in ("show", "logs", "outputs"):
        out = run("jobs", name, "job_b", "--json")
        assert out.exit_code == 3 and "job_b" in json.loads(out.stderr)["error"]["message"]


def test_list(api):  # noqa: F811
    api.on("GET", "/jobs", body=page(JOB))
    assert "job_a" in run("jobs", "list", "--state", "queued").stdout
    query = api.last("GET", "/jobs").url.params
    assert (query["state"], query["limit"]) == ("queued", "50")


@pytest.mark.parametrize("text", ["loss 0.5\n", "loss 0.5"])
def test_logs(api, text):  # noqa: F811
    logs = {"job_id": "job_a", "text": text, "truncated": True, "full_log": "ic-job-logs/job_a/job.log"}
    api.on("GET", "/jobs/job_a/logs", body=logs)
    out = run("jobs", "logs", "job_a")
    assert out.stdout == "loss 0.5\n" and "ic-job-logs/job_a/job.log" in out.stderr
    assert json.loads(run("jobs", "logs", "job_a", "--json").stdout) == logs
    api.on("GET", "/jobs/job_a/logs", body=logs | {"text": "", "truncated": False})
    out = run("jobs", "logs", "job_a")
    assert out.stdout == "" and "No output yet." in out.stderr


def test_outputs(api):  # noqa: F811
    body = {"job_id": "job_a", "volume_id": "vol-1", "status": "available", "size_gb": 50}
    api.on("GET", "/jobs/job_a/outputs", body=body | {"ready": True, "how_to": ["Attach the volume."]})
    out = run("jobs", "outputs", "job_a")
    assert "vol-1" in out.stdout and "Attach the volume." in out.stdout


def test_cancel_asks_and_waits(api):  # noqa: F811
    on(api, {"state": "cancelled", "ended_at": END})
    api.on("POST", "/jobs/job_a/cancel", status=202, body=JOB | {"state": "stopping"})
    command = ["--api-url", BASE, "jobs", "cancel", "job_a"]
    assert CliRunner().invoke(cli.app, command, input="n\n").exit_code == 1 and not api.seen
    out = run("jobs", "cancel", "job_a", "-y", "--wait", "--json")
    assert out.exit_code == 0 and json.loads(out.stdout)["state"] == "cancelled"
