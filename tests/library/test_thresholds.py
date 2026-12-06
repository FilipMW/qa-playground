"""The threshold gate (perf/common/thresholds.py) on stub Locust results: no Locust run needed.

The exit code it sets is what passes or fails the Jenkins performance stage.
"""
from argparse import Namespace
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import locust.log
import pytest
from locust import events

from perf.common.shapes import Stage, StagedShape
from perf.common.stats import Window
from perf.common.thresholds import _decide_exit_code


class GatedShape(StagedShape):
    default_run_time = 10
    gate_stage = "recovery"
    stages = (Stage("peak", target=2, share=0.5), Stage("recovery", target=1, share=0.5))


@pytest.fixture(autouse=True)
def no_crashed_greenlets(monkeypatch: pytest.MonkeyPatch) -> None:
    """The gate reads Locust's process-wide unhandled-exception flag: start every test with it
    off, whatever ran in this process before."""
    monkeypatch.setattr(locust.log, "unhandled_greenlet_exception", False)


@pytest.fixture
def gated_shape() -> Iterator[GatedShape]:
    shape = GatedShape()
    yield shape
    events.request.remove_listener(shape._record)  # a shape listens on Locust's global events


class Totals:
    """The parts of Locust's stats.total the gate reads: every request took `ms`."""

    def __init__(self, ms: float, requests: int = 100) -> None:
        self.ms, self.num_requests, self.fail_ratio, self.total_rps = ms, requests, 0.0, 10.0

    def get_response_time_percentile(self, _q: float) -> float:
        return self.ms


def environment(
    ms: float,
    *,
    p95_ms: float = 0,
    shape: StagedShape | None = None,
    exit_code: int | None = None,
    requests: int = 100,
    exceptions: dict[int, dict[str, Any]] | None = None,
) -> SimpleNamespace:
    """A stub of the parts of Locust's Environment the gate reads."""
    return SimpleNamespace(
        parsed_options=Namespace(p95_ms=p95_ms, p99_ms=0, max_fail_ratio=-1, min_rps=0),
        stats=SimpleNamespace(total=Totals(ms, requests)),
        runner=SimpleNamespace(exceptions=exceptions or {}),
        shape_class=shape,
        process_exit_code=exit_code,
    )


# What Locust's runner keeps for an exception raised in a task.
KEY_ERROR = {1: {"count": 3, "msg": "'article'", "traceback": '  File "realworld.py", line 1\n    data["article"]\n', "nodes": {"local"}}}


def window_of(ms: float) -> Window:
    window = Window()
    window.add(ms, failed=False)
    return window


def test_without_thresholds_the_exit_code_is_left_to_locust() -> None:
    env = environment(ms=900)

    _decide_exit_code(env)

    assert env.process_exit_code is None


def test_passing_thresholds_exit_with_0() -> None:
    env = environment(ms=100, p95_ms=500)

    _decide_exit_code(env)

    assert env.process_exit_code == 0


def test_a_failed_threshold_exits_with_1() -> None:
    env = environment(ms=900, p95_ms=500)

    _decide_exit_code(env)

    assert env.process_exit_code == 1


def test_passing_thresholds_keep_an_exit_code_set_before() -> None:
    env = environment(ms=100, p95_ms=500, exit_code=1)  # e.g. a failed seed

    _decide_exit_code(env)

    assert env.process_exit_code == 1


def test_a_gated_shape_checks_only_its_gate_stage(gated_shape: GatedShape) -> None:
    gated_shape.windows = {"peak": window_of(900), "recovery": window_of(100)}
    env = environment(ms=900, p95_ms=500, shape=gated_shape)  # the whole run is slow, recovery isn't

    _decide_exit_code(env)

    assert env.process_exit_code == 0


def test_a_run_that_ends_before_the_gate_stage_exits_with_1(gated_shape: GatedShape) -> None:
    gated_shape.windows = {"peak": window_of(100)}
    env = environment(ms=100, p95_ms=500, shape=gated_shape)

    _decide_exit_code(env)

    assert env.process_exit_code == 1


def test_a_crash_in_a_task_exits_with_2_even_when_the_thresholds_pass() -> None:
    env = environment(ms=100, p95_ms=500, exceptions=KEY_ERROR)

    _decide_exit_code(env)

    assert env.process_exit_code == 2


def test_a_crash_outranks_a_failed_threshold() -> None:
    env = environment(ms=900, p95_ms=500, exceptions=KEY_ERROR)

    _decide_exit_code(env)

    assert env.process_exit_code == 2


def test_a_crash_fails_a_run_that_sent_no_requests() -> None:
    env = environment(ms=0, requests=0, exceptions=KEY_ERROR)

    _decide_exit_code(env)

    assert env.process_exit_code == 2


def test_a_crashed_event_listener_exits_with_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(locust.log, "unhandled_greenlet_exception", True)
    env = environment(ms=100, p95_ms=500)

    _decide_exit_code(env)

    assert env.process_exit_code == 2
