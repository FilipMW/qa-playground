"""Load tests, laid out the way Locust's docs suggest: locustfiles beside a package of shared code.

  locustfiles/   one locustfile per system under test: the User classes and their tasks
  shapes/        load profiles (load, stress), one LoadTestShape per file: -f <locustfile>,<shape>
  common/        shared code the locustfiles import:
    conduit.py     ConduitUser, a base User with one method per RealWorld request
    shapes.py      StagedShape, the base of the shapes, with statistics per stage
    thresholds.py  k6-style pass/fail limits as command-line options
    stats.py       response-time statistics for one stage
    seed.py        the articles a RealWorld run needs before it starts
    debug.py       DEBUG_MODE: every request and decision, per simulated user
"""
