"""Stress: step past normal load (1x, 2x, 3x, 4x of --base-users), then back to 1x.

The thresholds apply to the "recovery" stage only. Being slow at 4x is what a stress test is
for; still being slow once the load is back to normal is the bug. The report also names the
breaking point: the first stage that missed a threshold.

    uv run locust -f perf/locustfiles/realworld.py,perf/shapes/stress.py --base-users 20 -t 4m --headless
"""
from perf.common.shapes import Stage, StagedShape


class StressShape(StagedShape):
    default_run_time = 240
    gate_stage = "recovery"
    stages = (
        Stage("ramp-up", target=1, share=0.10),
        Stage("1x", target=1, share=0.10),
        Stage("to 2x", target=2, share=0.05),
        Stage("2x", target=2, share=0.15),
        Stage("to 3x", target=3, share=0.05),
        Stage("3x", target=3, share=0.15),
        Stage("to 4x", target=4, share=0.05),
        Stage("4x", target=4, share=0.15),
        Stage("back to 1x", target=1, share=0.05),
        Stage("recovery", target=1, share=0.15),
    )
