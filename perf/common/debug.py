"""Debug mode for the load tests: follow each simulated user, request by request.

Switch it on with DEBUG_MODE=true in .env or the environment (read by the qa settings,
src/qa/utils/config.py). Then:
  - every request is logged with the user that sent it, its status and time, and the start of
    the body when it failed;
  - the journeys log their decisions (TracedUser.trace): why a journey stopped, what a user skipped;
  - a crash in a task is logged with that user's last request, whose response usually explains it.

Everything goes to this module's logger at DEBUG, so Locust's own debug output stays off.
It is meant for a few users, or for one: `uv run python perf/locustfiles/realworld.py` runs a
single user in-process (Locust's run_single_user), where VS Code breakpoints work too.
"""
import itertools
import logging
from functools import cached_property
from typing import Any

from locust import events

from qa.utils.config import get_settings

log = logging.getLogger(__name__)

MANY_USERS = 5  # above this, the debug output gets too long to follow
BODY_EXCERPT = 300

_numbers = itertools.count(1)
_last_request: dict[str, str] = {}  # user label -> that user's last request, for the crash report


class TracedUser:
    """Mixin for User classes: names each simulated user (Reader-3) and sends the name with every
    request (Locust's request context), so debug lines say whose action they were."""

    @cached_property
    def label(self) -> str:
        return f"{type(self).__name__}-{next(_numbers)}"

    def context(self) -> dict[str, Any]:
        return {"user": self.label}

    def trace(self, message: str, *args: object) -> None:
        """Logs one of this user's actions or decisions, in debug mode.

        `message` is a lazy %-format string, like logging's: trace("follows %s", author).
        Write a literal percent sign as %%, or the line fails to format.
        """
        log.debug("[%s] " + message, self.label, *args)


def _describe(request_type: str, name: str, response: Any, response_time: float) -> str:
    return f"{request_type} {name} -> {getattr(response, 'status_code', None)} in {response_time:.0f} ms"


def _excerpt(response: Any) -> str:
    return (getattr(response, "text", None) or "")[:BODY_EXCERPT]


def _log_request(
    request_type: str,
    name: str,
    response_time: float,
    response: Any,
    context: dict[str, Any],
    exception: BaseException | None,
    **_kwargs: Any,
) -> None:
    user = context.get("user", "-")
    line = _describe(request_type, name, response, response_time)
    _last_request[user] = f"{line}; body: {_excerpt(response)}"
    if exception is None:
        log.debug("[%s] %s", user, line)
    else:
        log.debug("[%s] %s FAILED: %s; body: %s", user, line, exception, _excerpt(response))


def _log_crash(user_instance: Any, exception: BaseException, **_kwargs: Any) -> None:
    # Locust passes the TaskSet that ran the task; for tasks written on a User, its .user is the User.
    label = getattr(getattr(user_instance, "user", user_instance), "label", "-")
    log.error("[%s] crashed with %r; its last request: %s", label, exception, _last_request.get(label, "none yet"))


def _warn_many_users(user_count: int, **_kwargs: Any) -> None:
    if user_count > MANY_USERS:
        log.warning("debug mode with %s users: too many to follow; use a few, or run_single_user", user_count)
        events.spawning_complete.remove_listener(_warn_many_users)  # once is enough


def _announce(**_kwargs: Any) -> None:
    log.warning("debug mode is on (DEBUG_MODE): every request and decision is logged")


if get_settings().debug_mode:
    log.setLevel(logging.DEBUG)
    events.init.add_listener(_announce)
    events.request.add_listener(_log_request)
    events.user_error.add_listener(_log_crash)
    events.spawning_complete.add_listener(_warn_many_users)
