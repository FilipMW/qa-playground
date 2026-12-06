"""Library stage: tests of the testing library in src/qa, not of the app. The app's own unit tests
belong to its developers, in its repository. These check the helpers every other test relies on
(an assertion that can't fail would make every test that uses it pass), on data built in memory,
so no app needs to run. The load-test helpers in perf/common are tested here too.
"""
import os

# Importing locust monkey-patches the whole process with gevent (sockets, ssl, threads). The
# perf tests here need none of it, and in a full `pytest -n auto` run it would leak into the API
# and Playwright tests sharing the process. This conftest loads before the test modules import locust.
os.environ.setdefault("LOCUST_SKIP_MONKEY_PATCH", "1")
