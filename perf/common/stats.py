"""Response-time statistics for one time window, e.g. one stage of a load shape.

Locust's own stats cover the whole run. A stress test needs them per stage ("what was p95 at 3x
users?"), so perf/common/shapes.py records every request into the window of the stage it ran in.
"""
import math
import time
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Metrics:
    """What the thresholds in perf/common/thresholds.py are checked against."""

    requests: int
    p95_ms: float
    p99_ms: float
    fail_ratio: float
    rps: float


@dataclass
class Window:
    started: float = field(default_factory=time.monotonic)
    ended: float | None = None
    response_times: list[float] = field(default_factory=list)
    failures: int = 0
    max_users: int = 0

    def add(self, response_time_ms: float, failed: bool) -> None:
        self.response_times.append(response_time_ms)
        self.failures += failed

    def close(self) -> None:
        self.ended = self.ended or time.monotonic()

    def percentile(self, q: float) -> float:
        if not self.response_times:
            return 0.0
        ordered = sorted(self.response_times)
        return ordered[max(math.ceil(q * len(ordered)) - 1, 0)]

    def metrics(self) -> Metrics:
        n = len(self.response_times)
        seconds = max((self.ended or time.monotonic()) - self.started, 1e-9)
        return Metrics(
            requests=n,
            p95_ms=self.percentile(0.95),
            p99_ms=self.percentile(0.99),
            fail_ratio=self.failures / n if n else 0.0,
            rps=n / seconds,
        )
