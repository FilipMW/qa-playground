"""Load test for perf-lab (http://localhost:8001), the service whose latency you control.

Calibration: the latency is injected, so the right answer is known in advance. Check that Locust agrees.
  uv run locust -f perf/locustfiles/perflab.py --headless -u 50 -r 10 -t 30s --p95-ms 400 --max-fail-ratio 0.05

k6 equivalent, roughly:
  export const options = { vus: 50, duration: '30s', thresholds: {...} }
  export default function () { http.get(...); sleep(0.5) }
"""
from locust import FastHttpUser, between, task

from perf.common import thresholds  # noqa: F401  (registers the --p95-ms / --max-fail-ratio options)
from perf.common.debug import TracedUser


# FastHttpUser: faster client than HttpUser, so one process makes more load. TracedUser: DEBUG_MODE logging.
class PerfLabUser(TracedUser, FastHttpUser):
    host = "http://localhost:8001"  # the default; --host overrides it
    wait_time = between(0.2, 0.8)  # think time, like k6's sleep()

    # @task(weight): how often each task runs compared with the others.
    @task(5)
    def fast(self) -> None:
        self.client.get("/fast")

    @task(3)
    def slow(self) -> None:
        # `name` groups all URLs with different query values into one stats row, like a k6 tag.
        self.client.get("/slow?ms=200&jitter=50", name="/slow")

    @task(1)
    def flaky(self) -> None:
        self.client.get("/flaky?fail_rate=0.02", name="/flaky")

    @task(1)
    def create_and_read(self) -> None:
        # catch_response lets you decide pass/fail yourself, like k6's check().
        with self.client.post("/items", json={"name": "x"}, catch_response=True) as resp:
            if resp.status_code != 201:
                resp.failure(f"unexpected status {resp.status_code}")
                return
            item_id = resp.json()["id"]
        self.client.get(f"/items/{item_id}", name="/items/[id]")
