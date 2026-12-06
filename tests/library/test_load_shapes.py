"""StagedShape (perf/common/shapes.py), driven tick by tick with a stub runner: no Locust run needed.

A wrong stage boundary or ramp would otherwise only show up as an odd stage table after a full
load test, if anyone read it.
"""
import re
from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest
from locust import events

from perf.common.shapes import Stage, StagedShape


class UpHoldDown(StagedShape):
    default_run_time = 100
    stages = (
        Stage("up", target=1, share=0.2),     # 0-20 s with the default run time
        Stage("hold", target=2, share=0.6),   # 20-80 s
        Stage("down", target=0, share=0.2),   # 80-100 s
    )


type MakeShape = Callable[..., UpHoldDown]


@pytest.fixture
def make_shape() -> Iterator[MakeShape]:
    """make_shape(base_users=10, run_time=None, num_users=1): a shape with a stub runner. Each one
    listens on Locust's global request event, so the listeners are removed after the test."""
    shapes: list[UpHoldDown] = []

    def make(base_users: int = 10, run_time: int | None = None, num_users: int = 1) -> UpHoldDown:
        shape = UpHoldDown()
        options = SimpleNamespace(base_users=base_users, run_time=run_time, num_users=num_users)
        shape.runner = SimpleNamespace(environment=SimpleNamespace(parsed_options=options), user_count=0)
        shapes.append(shape)
        return shape

    yield make
    for shape in shapes:
        events.request.remove_listener(shape._record)


def tick_at(shape: StagedShape, seconds: float) -> tuple[int, float] | None:
    shape.get_run_time = lambda: seconds
    return shape.tick()


def test_a_ramp_spreads_the_change_over_its_stage(make_shape: MakeShape) -> None:
    assert tick_at(make_shape(), 5) == (10, 0.5)  # 0 -> 10 users over 20 s


def test_a_stage_starts_exactly_at_its_boundary(make_shape: MakeShape) -> None:
    assert tick_at(make_shape(), 20) == (20, 10 / 60)  # hold: 10 -> 20 users over 60 s


def test_targets_are_multiples_of_base_users(make_shape: MakeShape) -> None:
    assert tick_at(make_shape(base_users=3), 30) == (6, 3 / 60)


def test_run_time_scales_every_stage(make_shape: MakeShape) -> None:
    assert tick_at(make_shape(run_time=200), 30) == (10, 10 / 40)  # "up" now lasts 40 s


def test_the_default_run_time_applies_without_t(make_shape: MakeShape) -> None:
    assert tick_at(make_shape(), 99) == (0, 20 / 20)  # still "down", which ends at 100 s


def test_the_shape_ends_after_the_last_stage(make_shape: MakeShape) -> None:
    assert tick_at(make_shape(), 100) is None


def test_each_stage_gets_its_own_window_and_the_last_one_closes(make_shape: MakeShape) -> None:
    shape = make_shape()
    for seconds in (5, 25, 85, 100):
        tick_at(shape, seconds)

    assert list(shape.windows) == ["up", "hold", "down"]
    assert all(window.ended is not None for window in shape.windows.values())


def test_u_is_ignored_with_a_warning(make_shape: MakeShape, caplog: pytest.LogCaptureFixture) -> None:
    result = tick_at(make_shape(base_users=10, num_users=50), 5)

    assert result == (10, 0.5)  # --base-users, not -u
    assert "-u 50 is ignored: a shape's normal load is --base-users (10)" in caplog.messages


def test_a_shape_without_a_default_run_time_fails_when_defined() -> None:
    with pytest.raises(TypeError, match="NoRunTime must set default_run_time"):

        class NoRunTime(StagedShape):
            stages = (Stage("only", target=1, share=1),)


def test_a_shape_whose_shares_dont_add_up_to_1_fails_when_defined() -> None:
    with pytest.raises(TypeError, match=re.escape("TooLong: the stages' shares add up to 1.1, not 1")):

        class TooLong(StagedShape):
            default_run_time = 10
            stages = (Stage("up", target=1, share=0.5), Stage("hold", target=1, share=0.6))
