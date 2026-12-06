"""Load: ramp up to normal load (--base-users), hold it, ramp down. The thresholds apply to the whole run.

    uv run locust -f perf/locustfiles/realworld.py,perf/shapes/load.py --base-users 20 -t 1m --headless
"""
from perf.common.shapes import Stage, StagedShape


class LoadShape(StagedShape):
    default_run_time = 60
    stages = (
        Stage("ramp-up", target=1, share=0.2),
        Stage("steady", target=1, share=0.7),
        Stage("ramp-down", target=0, share=0.1),
    )
