"""The pass/fail gate of a load test: k6-style thresholds, plus crashes of the test code.

k6 has `thresholds: { http_req_duration: ['p(95)<500'] }` built in. Locust doesn't,
so this module adds command-line options and sets a non-zero exit code when a limit is
exceeded. A non-zero exit code is what fails the Jenkins stage.

Import it in a locustfile:   from perf.common import thresholds  # noqa: F401
Then run with, for example:  --p95-ms 300 --max-fail-ratio 0.01

What the limits are checked against depends on the shape (perf/shapes/):
  no shape, or load   the whole run
  stress              the "recovery" stage; every stage is also checked, to name the breaking point

Exit codes: 0 passed, 1 a threshold failed (or the run stopped early), 2 something crashed: a
task raised (a KeyError on an unexpected response, a bug), or an event listener or one of
Locust's own greenlets (stats printer, CSV writer, run-time timer) had an unhandled exception.
Locust counts those, but would let passing thresholds hide them. With several reasons, the
highest wins; fail_run() applies that rule for anyone else who ends a run (the seeding does).
"""
import logging
from argparse import Namespace
from typing import Any

import locust.log
from locust import events
from locust.argument_parser import LocustArgumentParser
from locust.env import Environment

from perf.common.shapes import StagedShape
from perf.common.stats import Metrics

log = logging.getLogger("thresholds")

THRESHOLD_FAILED = 1
TEST_CODE_CRASHED = 2


@events.init_command_line_parser.add_listener
def _add_arguments(parser: LocustArgumentParser) -> None:
    group = parser.add_argument_group("Thresholds (fail the run when exceeded)")
    group.add_argument("--p95-ms", type=float, default=0, help="Max 95th percentile response time, ms (0 = off)")
    group.add_argument("--p99-ms", type=float, default=0, help="Max 99th percentile response time, ms (0 = off)")
    group.add_argument("--max-fail-ratio", type=float, default=-1, help="Max ratio of failed requests, 0..1 (-1 = off)")
    group.add_argument("--min-rps", type=float, default=0, help="Min average requests per second (0 = off)")


def evaluate(m: Metrics, opts: Namespace) -> list[tuple[str, float, float, bool]]:
    """(name, actual, limit, passed) for every threshold that was given."""
    results = []
    if opts.p95_ms:
        results.append(("p95 ms", m.p95_ms, opts.p95_ms, m.p95_ms <= opts.p95_ms))
    if opts.p99_ms:
        results.append(("p99 ms", m.p99_ms, opts.p99_ms, m.p99_ms <= opts.p99_ms))
    if opts.max_fail_ratio >= 0:
        results.append(("fail ratio", m.fail_ratio, opts.max_fail_ratio, m.fail_ratio <= opts.max_fail_ratio))
    if opts.min_rps:
        results.append(("avg rps", m.rps, opts.min_rps, m.rps >= opts.min_rps))
    return results


def fail_run(environment: Environment, code: int) -> None:
    """Raises the exit code to `code`; never lowers one that a worse problem already set."""
    environment.process_exit_code = max(environment.process_exit_code or 0, code)


def _check_crashes(environment: Environment) -> None:
    """Fails the run if something crashed: a task (Locust's Exceptions table), or an event
    listener or Locust greenlet (Locust's unhandled-exception flag)."""
    exceptions = list(environment.runner.exceptions.values()) if environment.runner else []
    for row in exceptions:
        # Locust keeps str(exception) and the stack, not the exception's type: for a KeyError the
        # message is just the key, so the stack's last line (the code that raised) says the rest.
        log.error("test code crashed %s time(s) with %r, in:\n%s", row["count"], row["msg"], row["traceback"].rstrip())
    if locust.log.unhandled_greenlet_exception:
        log.error("an unhandled exception in an event listener or in one of Locust's own greenlets: see its traceback above")
    if exceptions or locust.log.unhandled_greenlet_exception:
        fail_run(environment, TEST_CODE_CRASHED)


@events.quitting.add_listener
def _decide_exit_code(environment: Environment, **_kwargs: Any) -> None:
    _check_crashes(environment)

    opts = environment.parsed_options
    total = environment.stats.total
    if opts is None or total.num_requests == 0:
        return

    shape = environment.shape_class if isinstance(environment.shape_class, StagedShape) else None
    if shape:
        for line in shape.stage_table().splitlines():
            log.info("%s", line)
        broken = [name for name, w in shape.windows.items() if not all(p for *_, p in evaluate(w.metrics(), opts))]
        log.info("breaking point: %s", f"stage {broken[0]!r}" if broken else "none, every stage met the thresholds")

    if shape and shape.gate_stage:
        window = shape.windows.get(shape.gate_stage)
        if window is None:
            log.error("the run ended before the %r stage, so there is nothing to check", shape.gate_stage)
            fail_run(environment, THRESHOLD_FAILED)
            return
        measured, label = window.metrics(), f"stage {shape.gate_stage!r}"
    else:
        measured = Metrics(
            requests=total.num_requests,
            p95_ms=total.get_response_time_percentile(0.95),
            p99_ms=total.get_response_time_percentile(0.99),
            fail_ratio=total.fail_ratio,
            rps=total.total_rps,
        )
        label = "whole run"

    results = evaluate(measured, opts)
    for name, actual, limit, passed in results:
        log.info("threshold %-10s actual=%-10.3f limit=%-10.3f %s (%s)", name, actual, limit, "PASS" if passed else "FAIL", label)

    if not results:
        return  # no thresholds given: keep Locust's default (exit 1 if any request failed)

    # Thresholds given: they decide the exit code, like in k6. A few failures allowed by
    # --max-fail-ratio shouldn't fail the build. A code already set (a crash, a failed seed)
    # stays: passing thresholds don't make a broken run green.
    if all(passed for *_, passed in results):
        if environment.process_exit_code is None:
            environment.process_exit_code = 0
    else:
        log.error("One or more thresholds failed")
        fail_run(environment, THRESHOLD_FAILED)
