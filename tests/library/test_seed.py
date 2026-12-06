"""The load test's seeding (perf/common/seed.py), with a fake ConduitApi: no server needed.

What matters is how a failed seed ends the run: a load test against an empty site would pass on
meaningless numbers, so a failure has to stop it with a non-zero exit code.
"""
from types import SimpleNamespace
from typing import Any, Self

import gevent
import httpx
import pytest

from perf.common import seed
from perf.common.seed import seed_articles
from qa.api.conduit import UserAccount
from qa.models.conduit import ArticleInCreate

REQUEST = httpx.Request("POST", "http://test/api/users")


class Runner:
    """The part of Locust's runner the seeding uses."""

    def __init__(self) -> None:
        self.quit_called = False

    def quit(self) -> None:
        self.quit_called = True


def environment(runner: Runner | None) -> SimpleNamespace:
    return SimpleNamespace(host="http://test", runner=runner, process_exit_code=None)


def use_api(monkeypatch: pytest.MonkeyPatch, *, register_error: Exception | None = None, create_status: int = 201) -> None:
    """Replaces ConduitApi in perf.common.seed with a fake that answers as told."""

    class FakeApi:
        def __init__(self, base_url: str, **_kwargs: Any) -> None:
            self.base_url = base_url

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_exc: object) -> None:
            return None

        def register(self, account: UserAccount) -> httpx.Response:
            if register_error is not None:
                raise register_error
            user = {"username": account.username, "email": account.email, "token": "jwt"}
            return httpx.Response(201, json={"user": user}, request=REQUEST)

        def create_article(self, _article: ArticleInCreate) -> httpx.Response:
            return httpx.Response(create_status, json={"errors": {"body": ["no"]}}, request=REQUEST)

    monkeypatch.setattr(seed, "ConduitApi", FakeApi)


def test_an_unreachable_api_stops_the_run_with_exit_code_1(monkeypatch: pytest.MonkeyPatch) -> None:
    use_api(monkeypatch, register_error=httpx.ConnectError("connection refused"))
    runner = Runner()
    env = environment(runner)

    seed_articles(env, count=3)
    gevent.sleep(0)  # the quit is scheduled for after runner.start() returns: let it run

    assert runner.quit_called
    assert env.process_exit_code == 1


def test_the_runner_quits_only_after_the_seeding_returns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Quitting inside runner.start() would leave Locust waiting for -t before it exits."""
    use_api(monkeypatch, register_error=httpx.ConnectError("connection refused"))
    runner = Runner()

    seed_articles(environment(runner), count=3)
    quit_during_the_call = runner.quit_called
    gevent.sleep(0)

    assert (quit_during_the_call, runner.quit_called) == (False, True)


def test_a_rejected_article_stops_the_run_with_exit_code_1(monkeypatch: pytest.MonkeyPatch) -> None:
    use_api(monkeypatch, create_status=500)
    runner = Runner()
    env = environment(runner)

    seed_articles(env, count=3)
    gevent.sleep(0)

    assert runner.quit_called
    assert env.process_exit_code == 1


def test_without_a_runner_a_failed_seed_ends_the_process(monkeypatch: pytest.MonkeyPatch) -> None:
    use_api(monkeypatch, register_error=httpx.ConnectError("connection refused"))
    env = environment(runner=None)  # run_single_user

    with pytest.raises(SystemExit) as exit_info:
        seed_articles(env, count=3)

    assert exit_info.value.code == 1
    assert env.process_exit_code == 1


def test_a_successful_seed_leaves_the_run_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    use_api(monkeypatch)
    runner = Runner()
    env = environment(runner)

    seed_articles(env, count=0)  # only the author's sign-up: a full article response isn't needed here
    gevent.sleep(0)

    assert not runner.quit_called
    assert env.process_exit_code is None
