"""StagedShape: a load profile made of stages, like k6's ramping-vus executor.

Each stage moves the user count to its target over its duration. Targets are multiples of
--base-users (your normal load, "1x", default 20) and durations are shares of -t (or the shape's
default), so the same two options scale every shape. A shape ignores -u: headless Locust turns a
missing -u into 1, which a shape can't tell apart from a deliberate 1. `use_common_options` is
what lets a shape read -t; without it Locust ignores -t once a shape is in use.

The shapes themselves are in perf/shapes/, one per file. Pick one by passing its file together
with the locustfile, which is how Locust combines users and shapes:

    uv run locust -f perf/locustfiles/realworld.py,perf/shapes/stress.py --base-users 20 --headless

Without a shape file, Locust's own -u / -r / -t apply as usual.

A shape also keeps statistics per stage, so perf/common/thresholds.py can say "p95 at 3x" and gate
a stress run on its recovery stage. They are kept per process: with --processes, run without them.
"""
import logging
import math
from dataclasses import dataclass
from typing import Any, ClassVar

from locust import LoadTestShape, events
from locust.argument_parser import LocustArgumentParser

from perf.common.stats import Window

log = logging.getLogger(__name__)


@events.init_command_line_parser.add_listener
def _add_arguments(parser: LocustArgumentParser) -> None:
    parser.add_argument(
        "--base-users",
        type=int,
        default=20,
        env_var="LOCUST_BASE_USERS",
        help="Normal load (1x) of a load shape from perf/shapes/; the stages are multiples of it",
    )


@dataclass(frozen=True)
class Stage:
    name: str
    target: float  # users at the end of the stage, as a multiple of --base-users
    share: float   # share of the run's duration


class StagedShape(LoadTestShape):
    """Base of the shapes in perf/shapes/. A subclass must set:

    stages            the stages, in order; their shares must add up to 1
    default_run_time  the run's length in seconds when -t isn't given

    and may set gate_stage, the one stage the thresholds are checked on.
    """

    abstract = True
    use_common_options = True

    stages: ClassVar[tuple[Stage, ...]]
    default_run_time: ClassVar[int]
    gate_stage: ClassVar[str | None] = None  # None = check the thresholds on the whole run

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if cls.abstract:
            return
        missing = [name for name in ("stages", "default_run_time") if not hasattr(cls, name)]
        if missing:
            raise TypeError(f"{cls.__name__} must set {', '.join(missing)} (see StagedShape)")
        total_share = sum(stage.share for stage in cls.stages)
        if not math.isclose(total_share, 1):
            raise TypeError(f"{cls.__name__}: the stages' shares add up to {total_share:g}, not 1")

    def __init__(self) -> None:
        super().__init__()
        self.windows: dict[str, Window] = {}  # statistics per stage, in the order the stages ran
        self._current: Window | None = None   # the window requests go to right now
        self._plan: list[tuple[Stage, int, float]] = []  # (stage, users at its end, seconds)
        events.request.add_listener(self._record)

    def reset_time(self) -> None:
        """Locust calls this when a run starts; the web UI can start several runs in one process."""
        super().reset_time()
        self.windows, self._current, self._plan = {}, None, []

    def _make_plan(self) -> None:
        # The options are parsed after the shape is created, so the plan is made on the first tick.
        if self.runner is None or self.runner.environment.parsed_options is None:
            raise RuntimeError("the shape ticked before Locust gave it a runner and parsed options")
        options = self.runner.environment.parsed_options
        if options.num_users and options.num_users != 1:
            log.warning("-u %s is ignored: a shape's normal load is --base-users (%s)", options.num_users, options.base_users)
        users = options.base_users
        total = options.run_time or self.default_run_time
        self._plan = [(s, round(s.target * users), s.share * total) for s in self.stages]
        log.info(
            "shape %s: %s users = 1x, %.0fs: %s",
            type(self).__name__,
            users,
            total,
            ", ".join(f"{s.name} {u}u/{secs:.0f}s" for s, u, secs in self._plan),
        )

    def tick(self) -> tuple[int, float] | None:
        if not self._plan:
            self._make_plan()
        run_time = self.get_run_time()
        start, previous_users = 0.0, 0
        for stage, users, seconds in self._plan:
            if run_time < start + seconds:
                self._enter(stage)
                # Spread the change over the whole stage, so ramps are linear, as in k6.
                spawn_rate = abs(users - previous_users) / seconds or 1
                return users, spawn_rate
            start, previous_users = start + seconds, users
        self._enter(None)
        return None  # the end: Locust stops the test

    def _enter(self, stage: Stage | None) -> None:
        if self._current is not None and stage is not None and self.windows.get(stage.name) is self._current:
            self._current.max_users = max(self._current.max_users, self.get_current_user_count())
            return
        if self._current is not None:
            self._current.close()
            self._current = None
        if stage is not None:
            self._current = self.windows[stage.name] = Window(max_users=self.get_current_user_count())

    def _record(self, response_time: float, exception: BaseException | None, **_kwargs: Any) -> None:
        if self._current is not None:
            self._current.add(response_time, failed=exception is not None)

    def stage_table(self) -> str:
        lines = [f"{'stage':<12} {'users':>5} {'requests':>9} {'rps':>7} {'p95 ms':>8} {'p99 ms':>8} {'fail %':>7}"]
        for name, window in self.windows.items():
            m = window.metrics()
            lines.append(
                f"{name:<12} {window.max_users:>5} {m.requests:>9} {m.rps:>7.1f} {m.p95_ms:>8.0f} {m.p99_ms:>8.0f} {m.fail_ratio:>7.2%}"
            )
        return "\n".join(lines)
