"""Debug mode of the load tests (perf/common/debug.py): its listeners, called directly with stub
Locust objects, so no run and no DEBUG_MODE are needed.
"""
import logging
from types import SimpleNamespace

import pytest

from perf.common.debug import TracedUser, _log_crash, _log_request

LOGGER = "perf.common.debug"  # each test sets it to DEBUG itself: pytest gives every test phase
# its own capture handler, so a level set in a fixture's setup is gone by the time the test runs


class Visitor(TracedUser):
    pass


def request(user: str, *, status: int = 200, body: str = "{}", exception: BaseException | None = None) -> None:
    """Fires the request listener the way Locust does after a request by `user`."""
    _log_request(
        request_type="GET",
        name="articles:open",
        response_time=42.4,
        response=SimpleNamespace(status_code=status, text=body),
        context={"user": user},
        exception=exception,
    )


def test_each_user_gets_its_own_label_in_the_request_context() -> None:
    first, second = Visitor(), Visitor()

    assert first.context() == {"user": first.label}
    assert first.label != second.label
    assert first.label.startswith("Visitor-")


def test_a_request_is_logged_with_its_user_status_and_time(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    request("Reader-1")

    assert caplog.messages == ["[Reader-1] GET articles:open -> 200 in 42 ms"]


def test_a_failed_request_is_logged_with_the_reason_and_the_body(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    request("Reader-1", status=500, body="Internal Server Error", exception=RuntimeError("expected 200, got 500"))

    assert caplog.messages == [
        "[Reader-1] GET articles:open -> 500 in 42 ms FAILED: expected 200, got 500; body: Internal Server Error"
    ]


def test_a_crash_is_logged_with_the_users_last_request(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    user = Visitor()
    request(user.label, body='{"articles": []}')
    caplog.clear()

    _log_crash(user_instance=SimpleNamespace(user=user), exception=KeyError("article"), tb=None)

    last_request = 'GET articles:open -> 200 in 42 ms; body: {"articles": []}'
    assert caplog.messages == [f"[{user.label}] crashed with KeyError('article'); its last request: {last_request}"]
